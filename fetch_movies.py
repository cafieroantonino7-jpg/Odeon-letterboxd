import json
import re
import urllib.error
import urllib.request
from pathlib import Path

ODEON_URL = "https://www.odeon.co.uk/cinemas/swiss-cottage/"
MOVIES_PATH = Path("movies.json")

TITLES = [
    "Club Kid",
    "Dune: Part Three",
    "Sense and Sensibility",
    "Forgotten Island",
    "Werwulf",
    "Avengers: Doomsday",
    "Jumanji: Open World",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; OdeonLetterboxd/1.0)",
    "Accept-Language": "en-GB,en;q=0.9",
}


def slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return f"https://letterboxd.com/film/{slug}/"


def load_existing() -> dict[str, dict]:
    if not MOVIES_PATH.exists():
        return {}
    try:
        data = json.loads(MOVIES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, list):
        return {}
    return {
        item.get("title", "").strip().lower(): item
        for item in data
        if isinstance(item, dict) and item.get("title")
    }


def fetch_letterboxd_rating(title: str, url: str) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            status = getattr(resp, "status", resp.getcode())
            final_url = resp.geturl()
            html = resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as exc:
        print(f"[DEBUG] {title}: HTTP {exc.code} ({url})")
        return ""
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"[DEBUG] {title}: NETWORK ERROR {exc} ({url})")
        return ""

    twitter_match = re.search(
        r'name="twitter:data2"\s+content="([0-9.]+)\s+out\s+of\s+5"', html
    )
    if twitter_match:
        print(f"[DEBUG] {title}: HTTP {status} -> twitter:data2={twitter_match.group(1)!r} ({final_url})")
        raw_score = twitter_match.group(1)
    else:
        jsonld_match = re.search(r'"ratingValue"\s*:\s*([0-9.]+)', html)
        if jsonld_match:
            print(f"[DEBUG] {title}: HTTP {status} -> ratingValue={jsonld_match.group(1)!r} ({final_url})")
            raw_score = jsonld_match.group(1)
        else:
            has_title = "<title>" in html
            print(f"[DEBUG] {title}: HTTP {status} -> NO RATING TAG (has_title={has_title}, final_url={final_url})")
            return ""

    try:
        return f"{float(raw_score):.2f} / 5"
    except ValueError:
        print(f"[DEBUG] {title}: PARSE ERROR for {raw_score!r}")
        return ""

def check_odeon_listings(titles: list[str]) -> set[str]:
    req = urllib.request.Request(ODEON_URL, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            status = getattr(resp, "status", resp.getcode())
            html = resp.read().decode("utf-8", errors="ignore")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"[ODEON] check failed: {exc}")
        return set()

    text = re.sub(r"<[^>]+>", " ", html)
    text = re.sub(r"\s+", " ", text).lower()

    found = {t for t in titles if t.strip().lower() in text}
    print(f"[ODEON] HTTP {status} -> matched {len(found)}/{len(titles)} titles")
    for t in titles:
        mark = "YES" if t in found else "NO"
        print(f"[ODEON]   {mark}: {t}")
    return found

def main() -> None:
    existing = load_existing()
    odeon_matches = check_odeon_listings(TITLES)
    results = []

    for title in TITLES:
        key = title.strip().lower()
                prev_url = prev.get("letterboxd_url", "")
        if prev_url and "the-forgotten-island-2012" not in prev_url:
            lb_url = prev_url
            fetched_rating = fetch_letterboxd_rating(title, lb_url)
        else:
            slug = slugify(title)
            candidates = [
                f"https://letterboxd.com/film/{slug}/",
                f"https://letterboxd.com/film/{slug}-2026/",
                f"https://letterboxd.com/film/{slug}-2027/",
            ]
            lb_url = candidates[0]
            fetched_rating = ""
            for candidate in candidates:
                rating = fetch_letterboxd_rating(title, candidate)
                if rating:
                    lb_url = candidate
                    fetched_rating = rating
                    break

            if not fetched_rating:
                query = urllib.parse.quote(f"{title} 2026")
                search_url = f"https://letterboxd.com/search/films/{query}/"
                try:
                    req = urllib.request.Request(search_url, headers=HEADERS)
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        search_html = resp.read().decode("utf-8", errors="ignore")
                    match = re.search(r'data-target-link="(/film/[^"]+)"', search_html)
                    if match:
                        found_url = "https://letterboxd.com" + match.group(1)
                        rating = fetch_letterboxd_rating(title, found_url)
                        if rating:
                            lb_url = found_url
                            fetched_rating = rating
                except Exception as exc:
                    print(f"[DEBUG] {title}: SEARCH ERROR {exc}")


        results.append({
            "title": title,
            "rating": fetched_rating or prev.get("rating", ""),
            "showing_info": showing_info,
            "letterboxd_url": lb_url,
            "odeon_url": prev.get("odeon_url") or ODEON_URL,
        })

    MOVIES_PATH.write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
