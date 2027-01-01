# Odeon × Letterboxd (Swiss Cottage)

A small GitHub Pages app that pairs [ODEON Luxe Swiss Cottage](https://www.odeon.co.uk/cinemas/swiss-cottage/) films with Letterboxd ratings, sort controls, and release/showing dates.

## Files
- `index.html` — Static page that loads `movies.json` and renders rating badges and showing dates.
- `movies.json` — Film list, ratings, `showing_info` dates, and Letterboxd/Odeon links.
- `fetch_movies.py` — Fetches available Letterboxd ratings and merges them with existing `movies.json` entries so saved ratings and `showing_info` are preserved.
- `.github/workflows/update.yml` — Scheduled daily GitHub Actions job (`07:00 UTC`) plus manual `workflow_dispatch`.

## Updating Dates
Edit `showing_info` in `movies.json` (for example, `"Friday 1st January"`), commit to `main`, and let GitHub Pages redeploy.
