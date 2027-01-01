# ODEON × Letterboxd

Unified film tracker for **ODEON Luxe Swiss Cottage**, **ODEON Luxe Acton**, and **ODEON Luxe Uxbridge**, paired with Letterboxd ratings and a cinema filter UI.

## Files
- `.github/workflows/update.yml` — Scheduled (06:00 UTC) and manual Playwright scraper + GitHub Actions auto-commit.
- `fetch_movies.py` — Scrapes official `odeon.co.uk/cinemas/...` pages via Playwright, preserves existing `movies.json` data if a cinema blocks requests, and enriches ratings from Letterboxd.
- `index.html` — Static frontend with `ALL` / `Swiss Cottage` / `Acton` / `Uxbridge` dropdown filter, search, and location pills.
- `movies.json` — Per-cinema film store consumed by `index.html`.

## Local Run
```bash
pip install playwright
playwright install chromium
python3 fetch_movies.py
