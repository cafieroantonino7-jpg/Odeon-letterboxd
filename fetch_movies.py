import json
import re
import urllib.error
import urllib.parse
import urllib.request

OUTPUT_FILE = "movies.json"
ODEON_URL = "https://www.odeon.co.uk/cinemas/swiss-cottage/"

TITLES = [
    "Club Kid",
    "Dune: Part Three",
    "Sense and Sensibility",
    "Werwulf",
    "Avengers: Doomsday",
    "Jumanji: Open World",
    "Forgotten Island",
]

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-GB,en;q=0.9",
}


def slugify(title: str) -> str:
    slug = title.strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    return slug.strip("-")


def load_existing() -> dict[str, dict]:
    try:
        with open(OUTPUT_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

    if isinstance(data, list):
        return {
            item.get("title", "").strip().lower(): item
            for item in data
            if isinstance(item, dict) and item.get("title")
        }
    return {}


def fetch_html(url: str) -> tuple[str, str]:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        final_url = resp.geturl()
        html = resp.read().decode("utf-8", errors="ignore")
    return final_url, html


def parse_rating_from_html(html: str) -> str:
    patterns = [
        r'<meta\s+name=["\']twitter:data2["\']\s+content=["\']([0-9.]+)\s+out\s+of\s+5["\']',
        r'<meta\s+content=["\']([0-9.]+)\s+out\s+of\s+5["\']\s+name=["\']twitter:data2["\']',
        r'"ratingValue"\s*:\s*([0-9]+(?:\.[0-9]+)?)',
        r'data-rating=["\']([0-9]+(?:\.[0-9]+)?)["\']',
    ]
    for pattern in patterns:
        match = re.search(pattern, html, flags=re.IGNORECASE)
        if match:
            val = match.group(1).strip()
            return f"{val} / 5"
    return ""


def fetch_letterboxd_rating(title: str, url: str) -> tuple[str, str]:
    try:
        final_url, html = fetch_html(url)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"[DEBUG] {title}: FETCH ERROR {exc} ({url})")
        return "", url

    rating = parse_rating_from_html(html)
    if rating:
        print(f"[DEBUG] {title}: {rating} ({final_url})")
        return rating, final_url

    print(f"[DEBUG] {title}: NO RATING TAG (final_url={final_url})")
    return "", final_url


def search_letterboxd_film_url(title: str) -> str:
    for query_text in (f"{title} 2026", f"{title} 2027", title):
        query = urllib.parse.quote(query_text)
        search_url = f"https://letterboxd.com/search/films/{query}/"
        try:
            _, html = fetch_html(search_url)
        except (urllib.error.URLError, TimeoutError, OSError):
            continue

        match = re.search(r'data-target-link="(/film/[^"]+)"', html)
        if match:
            return "https://letterboxd.com" + match.group(1)
    return ""

LISTING_SOURCES = [
    "https://www.londonnet.co.uk/cinema/odeon-swiss-cottage/",
    "https://www.movienco.co.uk/listings/odeon-swiss-cottage/",
]

NOISE_TITLES = {
    "odeon luxe swiss cottage",
    "odeon swiss cottage",
    "cinema times",
    "films",
    "more",
    "search",
    "top 3 films",
    "this week",
    "today",
    "tomorrow",
}


def clean_title(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw)
    text = re.sub(r"\s+", " ", text).strip(" \t\r\n-*•|:")
    # Strip trailing age ratings or "New" tags if a listing includes them
    text = re.sub(r"\b(New|U|PG|12A|15|18)\b$", "", text).strip()
    return text


def discover_titles(existing: dict[str, dict]) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()

    # 1. Keep everything already in movies.json so nothing disappears on a bad run
    for item in existing.values():
        title = (item.get("title") or "").strip()
        key = title.lower()
        if title and key not in seen:
            seen.add(key)
            ordered.append(title)

    # 2. Pull newly added Swiss Cottage films from fallback listings
    for url in LISTING_SOURCES:
        try:
            _, html = fetch_html(url)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            print(f"[DISCOVER] skip {url}: {exc}")
            continue

        candidates = re.findall(
            r'(?:<li[^>]*class="[^"]*(?:film|movie)[^"]*"[^>]*>.*?</li>|<h[234][^>]*>.*?</h[234]>|<a[^>]*href="/films/[^"]+"[^>]*>.*?</a>)',
            html,
            flags=re.IGNORECASE | re.DOTALL,
        )

        added = 0
        for raw in candidates:
            title = clean_title(raw)
            key = title.lower()
            if (
                not title
                or len(title) > 70
                or key in seen
                or key in NOISE_TITLES
                or re.fullmatch(r"(mon|tue|wed|thu|fri|sat|sun)\b.*", key)
            ):
                continue
            seen.add(key)
            ordered.append(title)
            added += 1

        print(f"[DISCOVER] {url}: +{added} new titles")

    # 3. Seed fallback only if both movies.json and live listings were empty
    if not ordered:
        ordered = list(TITLES)

    return ordered

def main() -> None:
    existing = load_existing()
    titles = discover_titles(existing)
    results = []

    for title in titles:
        key = title.strip().lower()
        prev = existing.get(key, {})

        prev_url = prev.get("letterboxd_url", "")
        slug = slugify(title)

        if prev_url and "the-forgotten-island-2012" not in prev_url:
            candidates = [prev_url]
        else:
            candidates = [
                f"https://letterboxd.com/film/{slug}/",
                f"https://letterboxd.com/film/{slug}-2026/",
                f"https://letterboxd.com/film/{slug}-2027/",
            ]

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

        results.append(
            {
                "title": title,
                "rating": fetched_rating or prev.get("rating", ""),
                "release_date": prev.get("release_date", ""),
                "showing_info": prev.get("showing_info", ""),
                "letterboxd_url": lb_url,
                "odeon_url": prev.get("odeon_url") or ODEON_URL,
            }
        )

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    main()
