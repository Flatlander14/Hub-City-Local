# Hub City Local — Static Deploy Bundle

Ready-to-deploy mobile-first Lubbock, TX discovery hub (4 tabs, City Watch spotlight, **43 verified upcoming events**, **10 verified City Watch items**, Push Alerts toggles, Request Quote & Submit modals, and localStorage persistence).

## Folder Structure
- `index.html` — Standalone app (loads `./data/events.json` & `./data/community.json` automatically, with seamless fallback to embedded `INITIAL_EVENTS` / `INITIAL_COMMUNITY`).
- `data/events.json` — Seed feed of 43 verified upcoming Lubbock events.
- `data/community.json` — Seed feed of 10 verified City Watch items.
- `manifest.json` — PWA Web App Manifest for **Add to Home Screen** on iOS and Android.
- `.github/workflows/fetch-events.yml` — Daily GitHub Actions refresh job (`12:00 UTC`).
- `scripts/fetch_feeds.py` — Starter sync script that preserves existing JSON safely.

## Option A — Netlify Drop (Fastest)
1. Unzip `hub-city-local-deploy.zip`.
2. Open Netlify Drop in your browser.
3. Drag and drop the unzipped folder containing `index.html`, `manifest.json`, and `data/`.
4. Open the generated live URL on your phone to test and share.

## Option B — GitHub Pages + Daily Auto-Refresh
1. Create a new GitHub repository and upload all files from this bundle (including the hidden `.github/workflows/fetch-events.yml` folder).
2. In your repo go to **Settings → Pages → Build and deployment**, choose **Deploy from a branch**, select `main` and `/ (root)`, then click **Save**.
3. Go to **Actions** and enable workflows so `Refresh Hub City Local Feeds` runs daily at **12:00 UTC** (you can also click **Run workflow** manually anytime).
4. Visit your GitHub Pages URL — the app automatically fetches `./data/events.json` and `./data/community.json` on load.

## Add to Home Screen (PWA Ready)
Because `manifest.json` and mobile viewport/theme tags are already wired in `index.html`:
- **iOS Safari:** Tap **Share → Add to Home Screen**.
- **Android Chrome:** Tap the **⋮ menu → Add to Home screen / Install app**.
