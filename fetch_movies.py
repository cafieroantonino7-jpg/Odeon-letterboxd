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


def main() -> None:
    existing = load_existing()
    results = []

    for title in TITLES:
        key = title.strip().lower()
        prev = existing.get(key, {})
        lb_url = prev.get("letterboxd_url") or slugify(title)
        fetched_rating = fetch_letterboxd_rating(title, lb_url)

        results.append({
            "title": title,
            "rating": fetched_rating or prev.get("rating", ""),
            "showing_info": prev.get("showing_info", ""),
            "letterboxd_url": lb_url,
            "odeon_url": prev.get("odeon_url") or ODEON_URL,
        })

    MOVIES_PATH.write_text(
        json.dumps(results, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
