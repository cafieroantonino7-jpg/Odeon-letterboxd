from __future__ import annotations

import html as html_lib
import json
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

OUTPUT_FILE = Path("movies.json")
RELEASE_DATES_URL = "https://www.odeon.co.uk/odeon-scene/film-release-dates/"

CINEMA_URLS: dict[str, str] = {
    "Swiss Cottage": "https://www.odeon.co.uk/cinemas/swiss-cottage/",
    "Acton": "https://www.odeon.co.uk/cinemas/acton/",
    "Uxbridge": "https://www.odeon.co.uk/cinemas/uxbridge/",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-GB,en;q=0.9",
}

NOISE = {
    "odeon", "films", "cinemas", "book now", "showtimes", "all films",
    "now showing", "coming soon", "limitless", "offers", "myodeon",
}


def clean_title(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html_lib.unescape(text)
    text = re.sub(r"\s+", " ", text).strip(" \t\r\n-*•|:")
    text = re.sub(r"\b(New|U|PG|12A|15|18|IMAX|iSense|Dolby|3D|2D)\b$", "", text, flags=re.I).strip()
    return text


def is_noise_title(title: str) -> bool:
    low = clean_title(title).lower()
    if not low or len(low) < 2 or len(low) > 75 or low in NOISE:
        return True
    if low.startswith("odeon luxe ") or low.startswith("odeon "):
        return True
    if re.match(r"^(today|tomorrow)\b", low):
        return True
    return False


def slugify(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def parse_rating_from_html(body: str) -> str:
    patterns = [
        r'<meta\s+name=["\']twitter:data2["\']\s+content=["\']([0-9.]+)\s+out\s+of\s+5["\']',
        r'<meta\s+content=["\']([0-9.]+)\s+out\s+of\s+5["\']\s+name=["\']twitter:data2["\']',
        r'"ratingValue"\s*:\s*([0-9]+(?:\.[0-9]+)?)',
    ]
    for pat in patterns:
        m = re.search(pat, body, flags=re.I)
        if m:
            return f"{m.group(1).strip()} / 5"
    return ""


def fetch_letterboxd(page: Any, title: str, existing_url: str = "") -> tuple[str, str]:
    slug = slugify(title)
    candidates = [u for u in [
        existing_url,
        f"https://letterboxd.com/film/{slug}/",
        f"https://letterboxd.com/film/{slug}-2027/",
        f"https://letterboxd.com/film/{slug}-2026/",
    ] if u]

    # Try fast HTTP first
    for url in candidates:
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=12) as resp:
                final_url = resp.geturl()
                body = resp.read().decode("utf-8", errors="ignore")
            rating = parse_rating_from_html(body)
            if rating:
                return rating, final_url
        except Exception:
            pass

    # Fallback to Playwright for film page or search
    search_url = f"https://letterboxd.com/search/films/{urllib.parse.quote(title)}/"
    try:
        page.goto(search_url, wait_until="domcontentloaded", timeout=20000)
        page.wait_for_timeout(1500)
        href = page.evaluate(
            """() => {
                const el = document.querySelector('[data-target-link^="/film/"], a[href*="/film/"]');
                return el ? (el.getAttribute('data-target-link') || el.getAttribute('href') || '') : '';
            }"""
        )
        if href:
            film_url = href if href.startswith("http") else "https://letterboxd.com" + href
            page.goto(film_url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(1500)
            rating = parse_rating_from_html(page.content())
            return rating, page.url
    except Exception:
        pass

    return "", candidates[0] if candidates else ""


def scrape_odeon(page: Any) -> tuple[dict[str, set[str]], dict[str, str]]:
    showing_cinemas: dict[str, set[str]] = {}
    january_releases: dict[str, str] = {}

    # 1. Today's films per cinema
    for cinema, url in CINEMA_URLS.items():
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(3500)
            titles = page.evaluate(
                """() => {
                    const out = new Set();
                    document.querySelectorAll('a[href*="/films/"], h2, h3').forEach(el => {
                        const t = (el.innerText || '').trim();
                        if (t) out.add(t);
                    });
                    return Array.from(out);
                }"""
            )
            for raw in titles:
                title = clean_title(raw)
                if not is_noise_title(title):
                    showing_cinemas.setdefault(title, set()).add(cinema)
        except Exception as exc:
            print(f"[WARN] {cinema} failed: {exc}")

    # 2. January 2027 releases from ODEON's release dates page
    try:
        page.goto(RELEASE_DATES_URL, wait_until="domcontentloaded", timeout=30000)
        page.wait_for_timeout(2500)
        rows = page.evaluate(
            """() => {
                const items = [];
                document.querySelectorAll('table tr').forEach(tr => {
                    const cells = Array.from(tr.querySelectorAll('td, th')).map(c => c.innerText.trim());
                    if (cells.length >= 2) items.push(cells);
                });
                return items;
            }"""
        )
        for cells in rows:
            date_str = cells[0]
            if "january 2027" in date_str.lower() or re.search(r"\bjan(uary)?\s+2027\b|\b\d{1,2}\s+january\s+2027\b", date_str, re.I):
                for cell in cells[1:]:
                    title = clean_title(cell)
                    if not is_noise_title(title):
                        january_releases[title] = date_str
    except Exception as exc:
        print(f"[WARN] January releases failed: {exc}")

    return showing_cinemas, january_releases


def main() -> None:
    existing_by_key: dict[str, dict[str, Any]] = {}
    if OUTPUT_FILE.exists():
        try:
            loaded = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                for item in loaded:
                    if isinstance(item, dict) and item.get("title"):
                        existing_by_key[clean_title(item["title"]).lower()] = item
        except Exception:
            pass

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(user_agent=HEADERS["User-Agent"], locale="en-GB")
        page = context.new_page()

        showing_cinemas, january_releases = scrape_odeon(page)

        all_titles: dict[str, dict[str, Any]] = {}

        for title, cinemas in showing_cinemas.items():
            key = title.lower()
            all_titles[key] = {
                "title": title,
                "status": "OUT NOW",
                "release_date": "",
                "cinemas": sorted(cinemas),
                "odeon_url": CINEMA_URLS[sorted(cinemas)[0]],
            }

        for title, date_str in january_releases.items():
            key = title.lower()
            if key in all_titles:
                all_titles[key]["release_date"] = date_str
            else:
                all_titles[key] = {
                    "title": title,
                    "status": "JAN 2027",
                    "release_date": date_str,
                    "cinemas": list(CINEMA_URLS.keys()),
                    "odeon_url": RELEASE_DATES_URL,
                }

        results: list[dict[str, Any]] = []
        for key in sorted(all_titles.keys()):
            entry = all_titles[key]
            prev = existing_by_key.get(key, {})
            rating, lb_url = fetch_letterboxd(page, entry["title"], prev.get("letterboxd_url", ""))
            results.append({
                "title": entry["title"],
                "status": entry["status"],
                "rating": rating or prev.get("rating", ""),
                "release_date": entry["release_date"] or prev.get("release_date", ""),
                "showing_info": entry["release_date"] if entry["status"] == "JAN 2027" else "Today",
                "cinemas": entry["cinemas"],
                "letterboxd_url": lb_url,
                "odeon_url": entry["odeon_url"],
            })

        browser.close()

    # Keep previous data if ODEON returned nothing at all
    if not results and existing_by_key:
        print("[WARN] No films scraped; keeping existing movies.json")
        return

    payload = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "movies": results,
    }
    # Write list for backwards compatibility with index.html
    OUTPUT_FILE.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Saved {len(results)} films to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
