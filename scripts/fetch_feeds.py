#!/usr/bin/env python3
"""
Automated feed-refresh script for Hub City Local (Python 3.12 stdlib only).

Updates:
  - data/events.json     (keeps existing verified schema intact)
  - data/community.json  (keeps existing verified schema intact)
  - data/openings.json   (pulls Texas Comptroller Socrata public permits API
                          + lightweight factual link-back entries from
                          Lubbock in the Loop and local news RSS feeds)

Each source runs inside its own try/except so an unreachable endpoint never
wipes existing valid JSON. Link-back attribution only — no full article copying.
"""
from datetime import datetime, timezone
import hashlib
import html as html_lib
import json
from pathlib import Path
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
EVENTS_FILE = ROOT / "data" / "events.json"
COMMUNITY_FILE = ROOT / "data" / "community.json"
OPENINGS_FILE = ROOT / "data" / "openings.json"

HEADERS = {"User-Agent": "HubCityLocalBot/1.1 (+https://github.com/Flatlander14/Hub-City-Local)"}

# Texas Comptroller Active Sales Tax Permit Holders (public Socrata Open Data API)
SOCRATA_URL = (
    "https://data.texas.gov/resource/jrea-zgmq.json?"
    + urllib.parse.urlencode({
        "outlet_city": "LUBBOCK",
        "outlet_state": "TX",
        "$order": "outlet_permit_issue_date DESC",
        "$limit": "25",
    })
)
COMPTROLLER_PORTAL = "https://data.texas.gov/Government-and-Taxes/Active-Sales-Tax-Permit-Holders/jrea-zgmq"
LITL_COMING_SOON = "https://lubbockintheloop.com/lubbock-coming-soon/"
NEWS_RSS_FEEDS = [
    ("KCBD News", "https://www.kcbd.com/arc/outboundfeeds/rss/category/news/?outputType=xml"),
    ("EverythingLubbock", "https://www.everythinglubbock.com/news/local-news/feed/"),
]

OPENING_KEYWORDS = re.compile(
    r"\b(now open|soft open|grand opening|coming soon|new restaurant|opens in lubbock|opening soon)\b",
    re.IGNORECASE,
)


def fetch_text(url: str, timeout: int = 18) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def check_source(url: str) -> bool:
    try:
        req = urllib.request.Request(url, headers=HEADERS, method="HEAD")
        with urllib.request.urlopen(req, timeout=12) as resp:
            return 200 <= resp.status < 400
    except Exception:
        return False


def guess_neighborhood(address: str) -> str:
    a = (address or "").lower()
    if any(k in a for k in ("broadway", "ave j", "ave k", "texas ave", "1306 ", "1318 ")):
        return "Downtown"
    if any(k in a for k in ("buddy holly", "crickets", "depot")):
        return "Depot District"
    if any(k in a for k in ("university", "19th", "salem", "boston", "26th", "quaker")):
        return "Tech Terrace"
    if any(k in a for k in ("milwaukee", "marsha sharp", "loop 289", "50th", "34th", "4th")):
        return "Canyon West"
    return "South Lubbock"


def stable_id(prefix: str, key: str) -> str:
    digest = hashlib.sha1(key.lower().encode("utf-8")).hexdigest()[:10]
    return f"{prefix}-{digest}"


def fetch_comptroller_permits(today_iso: str) -> list[dict]:
    """Pull recent Lubbock active sales tax permits from data.texas.gov (jrea-zgmq)."""
    raw = fetch_text(SOCRATA_URL)
    rows = json.loads(raw)
    out = []
    for row in rows:
        name = (row.get("outlet_name") or row.get("taxpayer_name") or "").strip()
        addr_part = (row.get("outlet_address") or "").strip()
        issue_date = (row.get("outlet_permit_issue_date") or "")[:10]
        if not name or not addr_part:
            continue
        full_addr = f"{addr_part}, Lubbock, TX"
        area = guess_neighborhood(full_addr)
        out.append({
            "id": stable_id("txp", f"{name}|{addr_part}"),
            "type": "opening",
            "title": name.title(),
            "status": "New Permit",
            "dateLabel": f"Permit {issue_date}" if issue_date else "Active Permit",
            "category": "Food & Drink" if any(k in name.upper() for k in ("CAFE", "TACO", "COFFEE", "PIZZA", "GRILL", "BAR", "BREW", "BAKERY")) else "Shopping",
            "neighborhood": area,
            "area": area,
            "address": full_addr,
            "summary": f"Active Texas Comptroller sales tax permit listed for {full_addr}.",
            "source": "TX Comptroller Permits",
            "sourceUrl": COMPTROLLER_PORTAL,
            "updated": today_iso,
            "vibes": ["Just Opened"],
        })
    return out


def fetch_litl_headlines(today_iso: str) -> list[dict]:
    """Lightweight link-back extraction of business name/status from Lubbock in the Loop."""
    page = fetch_text(LITL_COMING_SOON)
    clean = html_lib.unescape(re.sub(r"<[^>]+>", "\n", page))
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    out = []
    for i, ln in enumerate(lines):
        if ln.startswith("Address:") and i >= 1:
            address = ln.replace("Address:", "").strip()
            name = lines[i - 1]
            if len(name) < 2 or len(name) > 80 or name.lower() in ("address:", "opening soon", "coming soon", "now open"):
                continue
            window = " ".join(lines[max(0, i - 3):min(len(lines), i + 3)]).lower()
            status = "Now Open" if "now open" in window else ("Soft Open" if "soft" in window and "open" in window else "Coming Soon")
            area = guess_neighborhood(address)
            out.append({
                "id": stable_id("litl", f"{name}|{address}"),
                "type": "opening",
                "title": name,
                "status": status,
                "dateLabel": status,
                "category": "Food & Drink",
                "neighborhood": area,
                "area": area,
                "address": address if "lubbock" in address.lower() else f"{address}, Lubbock, TX",
                "summary": f"Listed on Lubbock in the Loop ({status}). Tap Source for details.",
                "source": "Lubbock in the Loop",
                "sourceUrl": LITL_COMING_SOON,
                "updated": today_iso,
                "vibes": ["Just Opened"] if status in ("Now Open", "Soft Open") else [],
            })
    return out[:15]


def fetch_local_news_rss(today_iso: str) -> list[dict]:
    """Headline + link-back only from local Lubbock RSS feeds matching opening keywords."""
    out = []
    for source_name, rss_url in NEWS_RSS_FEEDS:
        try:
            xml_text = fetch_text(rss_url)
            root = ET.fromstring(xml_text)
            for item in root.findall(".//item")[:25]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                if not title or not link or not OPENING_KEYWORDS.search(title):
                    continue
                status = "Now Open" if re.search(r"now open|grand opening", title, re.I) else ("Soft Open" if re.search(r"soft open", title, re.I) else "Coming Soon")
                out.append({
                    "id": stable_id("rss", link),
                    "type": "opening",
                    "title": title[:110],
                    "status": status,
                    "dateLabel": status,
                    "category": "Food & Drink",
                    "neighborhood": "Downtown",
                    "area": "Downtown",
                    "address": "Lubbock, TX (see article)",
                    "summary": f"Reported by {source_name}. Tap Source to read the full story.",
                    "source": source_name,
                    "sourceUrl": link,
                    "updated": today_iso,
                    "vibes": ["Just Opened"] if status in ("Now Open", "Soft Open") else [],
                })
        except Exception as exc:
            print(f"[openings] RSS source skipped ({source_name}): {exc}")
    return out


def refresh_openings(today_human: str, today_iso: str) -> None:
    existing = {"lastSynced": today_human, "sources": [], "openings": []}
    if OPENINGS_FILE.exists():
        existing = json.loads(OPENINGS_FILE.read_text(encoding="utf-8"))

    by_key: dict[str, dict] = {}
    # Seed with existing verified records first so nothing is lost on partial failure
    for item in existing.get("openings", []):
        k = (item.get("title") or "").strip().lower()
        if k:
            by_key[k] = item

    new_counts = {"comptroller": 0, "litl": 0, "rss": 0}

    try:
        permits = fetch_comptroller_permits(today_iso)
        for p in permits:
            k = p["title"].strip().lower()
            if k and k not in by_key:
                by_key[k] = p
                new_counts["comptroller"] += 1
    except Exception as exc:
        print(f"[openings] Comptroller API skipped: {exc}")

    try:
        litl = fetch_litl_headlines(today_iso)
        for item in litl:
            k = item["title"].strip().lower()
            if k and k not in by_key:
                by_key[k] = item
                new_counts["litl"] += 1
    except Exception as exc:
        print(f"[openings] Lubbock in the Loop skipped: {exc}")

    try:
        rss_items = fetch_local_news_rss(today_iso)
        for item in rss_items:
            k = item["title"].strip().lower()
            if k and k not in by_key:
                by_key[k] = item
                new_counts["rss"] += 1
    except Exception as exc:
        print(f"[openings] Local news RSS skipped: {exc}")

    merged = list(by_key.values())
    if merged:
        existing["lastSynced"] = today_human
        existing["openings"] = merged
        OPENINGS_FILE.write_text(json.dumps(existing, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[openings] Total={len(merged)} | new={new_counts}")
    else:
        print("[openings] No records available; existing file left untouched.")


def main() -> None:
    now = datetime.now(timezone.utc)
    today_human = now.strftime("%b %-d, %Y")
    today_iso = now.strftime("%Y-%m-%d")

    # 1. Verify events feed & keep schema intact
    if EVENTS_FILE.exists():
        events_payload = json.loads(EVENTS_FILE.read_text(encoding="utf-8"))
        reachable = [s["name"] for s in events_payload.get("sources", []) if check_source(s["url"])]
        print(f"[events] Reachable: {reachable}")
        events_payload["lastSynced"] = today_human
        EVENTS_FILE.write_text(json.dumps(events_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # 2. Verify City Watch feed & keep schema intact
    if COMMUNITY_FILE.exists():
        comm_payload = json.loads(COMMUNITY_FILE.read_text(encoding="utf-8"))
        reachable = [s["name"] for s in comm_payload.get("sources", []) if check_source(s["url"])]
        print(f"[community] Reachable: {reachable}")
        comm_payload["lastSynced"] = today_human
        COMMUNITY_FILE.write_text(json.dumps(comm_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # 3. Refresh openings feed (Comptroller API + LITL + Local News RSS)
    refresh_openings(today_human, today_iso)


if __name__ == "__main__":
    main()
