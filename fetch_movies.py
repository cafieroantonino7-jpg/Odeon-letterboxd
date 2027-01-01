import json
import re
import urllib.request

ODEON_URL = "https://www.odeon.co.uk/cinemas/swiss-cottage/"
HEADERS = {"User-Agent": "Mozilla/5.0"}

# Current Swiss Cottage lineup
TITLES = [
    "Avengers: Doomsday",
    "Dune: Part Three",
    "Jumanji: Open World",
    "Forgotten Island",
    "Werwulf",
    "Sense and Sensibility",
    "Club Kid",
]

def get_letterboxd_rating(title):
    base_slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    # Try plain slug first, then year-tagged slugs (common on Letterboxd)
    candidates = [base_slug, f"{base_slug}-2026", f"{base_slug}-2027", f"{base_slug}-2025"]

    for slug in candidates:
        lb_url = f"https://letterboxd.com/film/{slug}/"
        try:
            req = urllib.request.Request(lb_url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=15) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            match = re.search(r'name="twitter:data2" content="([^"]+)"', html)
            if match:
                return match.group(1), lb_url
        except Exception:
            continue

    return "Not found", f"https://letterboxd.com/search/{base_slug}/"

results = []
for title in TITLES:
    rating, lb_url = get_letterboxd_rating(title)
    print(f"{title} -> {rating} ({lb_url})")
    results.append({
        "title": title,
        "rating": rating,
        "letterboxd_url": lb_url,
        "odeon_url": ODEON_URL,
    })

with open("movies.json", "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print("\nSaved all films to movies.json!")
