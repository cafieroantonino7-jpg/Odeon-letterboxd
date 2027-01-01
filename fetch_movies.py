from __future__ import annotations

import html as html_lib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

OUTPUT_FILE = Path("movies.json")

CINEMAS: dict[str, str] = {
    "Swiss Cottage": "https://www.odeon.co.uk/cinemas/swiss-cottage/",
    "Acton": "https://www.odeon.co.uk/cinemas/acton/",
    "Uxbridge": "https://www.odeon.co.uk/cinemas/uxbridge/",
}

NOISE_TITLES = {
    "odeon",
    "odeon luxe swiss cottage",
    "odeon swiss cottage",
    "odeon luxe acton",
    "odeon acton",
    "odeon luxe uxbridge",
    "odeon uxbridge",
    "films",
    "cinemas",
    "food & drink",
    "experiences",
    "offers",
    "myodeon",
    "limitless",
    "book now",
    "see all times",
    "view all times",
    "showtimes",
    "all films",
    "now showing",
    "coming soon",
    "today",
    "tomorrow",
    "this week",
}

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-GB,en;q=0.9",
}


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.strip().lower())
    return slug.strip("-")


def clean_title(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = html_lib.unescape(text)
    text = re.sub(r"\s+", " ", text).strip(" \t\r\n-*•|:")
    text = re.sub(
        r"\b(New|U|PG|12A|15|18|IMAX|iSense|Dolby|3D|2D)\b$",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    return text


def is_noise_title(title: str) -> bool:
    key = clean_title(title).lower()
    if not key or len(key) < 2 or len(key) > 70 or key in NOISE_TITLES:
        return True
    if "·" in key and "film" in key:
        return True
    if re.match(
        r"^(questions about|support |today\b|tomorrow\b|(mon|tue|wed|thu|fri|sat|sun)\w*\s+\d)",
        key,
    ):
        return True
    return False


def load_existing() -> dict[str, dict]:
    if not OUTPUT_FILE.exists():
        return {}
    try:
        data = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}

    if not isinstance(data, list):
        return {}

    cleaned: dict[str, dict] = {}
    for item in data:
        if not isinstance(item, dict):
            continue
        title = clean_title(item.get("title", ""))
        if not title or is_noise_title(title):
            continue
        entry = dict(item)
        entry["title"] = title
        entry["cinemas"] = sorted(
            {c for c in (item.get("cinemas") or []) if c in CINEMAS}
        )
        cleaned[title.lower()] = entry
    return cleaned


def fetch_html(url: str) -> tuple[str, str]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        final_url = resp.geturl()
        body = resp.read().decode("utf-8", errors="ignore")
    return final_url, body


def parse_rating_from_html(body: str) -> str:
    patterns = [
        r'<meta\s+name=["\']twitter:data2["\']\s+content=["\']([0-9.]+)\s+out\s+of\s+5["\']',
        r'<meta\s+content=["\']([0-9.]+)\s+out\s+of\s+5["\']\s+name=["\']twitter:data2["\']',
        r'"ratingValue"\s*:\s*([0-9]+(?:\.[0-9]+)?)',
        r'data-rating=["\']([0-9]+(?:\.[0-9]+)?)["\']',
    ]
    for pattern in patterns:
        match = re.search(pattern, body, flags=re.IGNORECASE)
        if match:
            return f"{match.group(1).strip()} / 5"
    return ""


def fetch_letterboxd_rating(title: str, url: str) -> tuple[str, str]:
    try:
        final_url, body = fetch_html(url)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"[DEBUG] {title}: FETCH ERROR {exc} ({url})")
        return "", url

    rating = parse_rating_from_html(body)
    if rating:
        print(f"[DEBUG] {title}: {rating} ({final_url})")
        return rating, final_url

    print(f"[DEBUG] {title}: NO RATING TAG ({final_url})")
    return "", final_url


def search_letterboxd_film_url(title: str) -> str:
    for query_text in (f"{title} 2027", f"{title} 2026", title):
        query = urllib.parse.quote(query_text)
        search_url = f"https://letterboxd.com/search/films/{query}/"
        try:
            _, body = fetch_html(search_url)
        except (urllib.error.URLError, TimeoutError, OSError):
            continue

        match = re.search(r'data-target-link="(/film/[^"]+)"', body)
        if match:
            return "https://letterboxd.com" + match.group(1)
    return ""


def discover_by_cinema_playwright() -> dict[str, set[str]]:
    movie_cinemas: dict[str, set[str]] = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=HEADERS["User-Agent"],
            locale="en-GB",
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()

        for cinema_name, url in CINEMAS.items():
            print(f"[DISCOVER] {cinema_name}: {url}")
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(4000)

                for label in ("Accept All", "Accept all", "Reject All"):
                    btn = page.get_by_role("button", name=label)
                    if btn.count() > 0:
                        try:
                            btn.first.click(timeout=2000)
                            page.wait_for_timeout(1000)
                            break
                        except Exception:
                            pass

                raw_titles = page.evaluate(
                    """() => {
                        const found = new Set();
                        const selectors = [
                            'a[href*="/films/"]',
                            '[class*="film"] h2',
                            '[class*="film"] h3',
                            '[class*="movie"] h2',
                            '[class*="movie"] h3',
                            '.v-film-list-item h3'
                        ];
                        for (const sel of selectors) {
                            document.querySelectorAll(sel).forEach(el => {
                                const text = (el.innerText || el.textContent || "").trim();
                                if (text) found.add(text);
                            });
                        }
                        return Array.from(found);
                    }"""
                )

                added = 0
                for raw in raw_titles:
                    title = clean_title(raw)
                    if is_noise_title(title):
                        continue
                    existing_key = next(
                        (t for t in movie_cinemas if t.lower() == title.lower()),
                        title,
                    )
                    before = len(movie_cinemas.get(existing_key, set()))
                    movie_cinemas.setdefault(existing_key, set()).add(cinema_name)
                    if len(movie_cinemas[existing_key]) > before:
                        added += 1

                print(f"[DISCOVER] {cinema_name}: +{added} titles (title={page.title()!r})")
            except Exception as exc:
                print(f"[DISCOVER] {cinema_name}: ERROR {exc}")

        browser.close()

    return movie_cinemas


def main() -> None:
    existing = load_existing()
    discovered = discover_by_cinema_playwright()

    # Replace per-cinema sets ONLY for cinemas that returned at least 1 title;
    # preserve existing cinema mappings for any cinema that was blocked/empty.
    merged: dict[str, dict] = {k: dict(v) for k, v in existing.items()}

    discovered_cinemas_with_hits = set()
    for title, cinemas_set in discovered.items():
        if cinemas_set:
            discovered_cinemas_with_hits.update(cinemas_set)

    if discovered_cinemas_with_hits:
        for entry in merged.values():
            entry["cinemas"] = [
                c for c in entry.get("cinemas", [])
                if c not in discovered_cinemas_with_hits
            ]

        for title, cinemas_set in discovered.items():
            if is_noise_title(title):
                continue
            key = title.lower()
            entry = merged.setdefault(
                key,
                {
                    "title": title,
                    "rating": "",
                    "release_date": "",
                    "showing_info": "",
                    "cinemas": [],
                    "letterboxd_url": "",
                    "odeon_url": "",
                },
            )
            entry["title"] = title
            current = set(entry.get("cinemas") or [])
            current.update(cinemas_set)
            entry["cinemas"] = sorted(current)
    else:
        print("[WARN] Playwright found 0 titles; preserving existing movies.json.")

    results: list[dict] = []
    for key in sorted(merged.keys()):
        prev = merged[key]
        title = prev["title"]
        cinemas = sorted({c for c in (prev.get("cinemas") or []) if c in CINEMAS})
        slug = slugify(title)

        candidates = (
            [prev["letterboxd_url"]]
            if prev.get("letterboxd_url")
            else [
                f"https://letterboxd.com/film/{slug}/",
                f"https://letterboxd.com/film/{slug}-2027/",
                f"https://letterboxd.com/film/{slug}-2026/",
            ]
        )

        fetched_rating = ""
        lb_url = candidates[0]
        for candidate in candidates:
            rating, final_url = fetch_letterboxd_rating(title, candidate)
            lb_url = final_url
            if rating:
                fetched_rating = rating
                break

        if not fetched_rating:
            searched_url = search_letterboxd_film_url(title)
            if searched_url:
                rating, final_url = fetch_letterboxd_rating(title, searched_url)
                lb_url = final_url
                fetched_rating = rating

        default_odeon_url = (
            CINEMAS[cinemas[0]] if cinemas else CINEMAS["Swiss Cottage"]
        )

        results.append(
            {
                "title": title,
                "rating": fetched_rating or prev.get("rating", ""),
                "release_date": prev.get("release_date", ""),
                "showing_info": prev.get("showing_info", ""),
                "cinemas": cinemas,
                "letterboxd_url": lb_url,
                "odeon_url": prev.get("odeon_url") or default_odeon_url,
            }
        )

    OUTPUT_FILE.write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
