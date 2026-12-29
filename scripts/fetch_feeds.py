#!/usr/bin/env python3
"""
Starter feed-refresh script for Hub City Local.
Preserves existing verified data/events.json and data/community.json safely
if any upstream public calendar cannot be reached or parsed.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
EVENTS_FILE = ROOT / "data" / "events.json"
COMMUNITY_FILE = ROOT / "data" / "community.json"

HEADERS = {"User-Agent": "HubCityLocalBot/1.0 (+public-calendar-sync)"}


def check_source(url: str) -> bool:
    try:
        req = urllib.request.Request(url, headers=HEADERS, method="HEAD")
        with urllib.request.urlopen(req, timeout=15) as resp:
            return 200 <= resp.status < 400
    except Exception:
        return False


def main() -> None:
    today = datetime.now(timezone.utc).strftime("%b %-d, %Y")

    # Verify events feed & keep schema intact
    if EVENTS_FILE.exists():
        events_payload = json.loads(EVENTS_FILE.read_text(encoding="utf-8"))
        reachable = [s["name"] for s in events_payload.get("sources", []) if check_source(s["url"])]
        print(f"Events sources reachable: {reachable}")
        # Plug in HTML/RSS/JSON parsers here to overwrite events_payload["events"]
        # only when newly parsed count > 0, so the app never goes blank.
        events_payload["lastSynced"] = today
        EVENTS_FILE.write_text(json.dumps(events_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # Verify City Watch feed & keep schema intact
    if COMMUNITY_FILE.exists():
        comm_payload = json.loads(COMMUNITY_FILE.read_text(encoding="utf-8"))
        reachable = [s["name"] for s in comm_payload.get("sources", []) if check_source(s["url"])]
        print(f"Community sources reachable: {reachable}")
        comm_payload["lastSynced"] = today
        COMMUNITY_FILE.write_text(json.dumps(comm_payload, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
