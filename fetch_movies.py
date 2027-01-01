import html as html_lib
import json
import re
import urllib.request

SOURCE_URL = "https://www.londonnet.co.uk/cinema/odeon-swiss-cottage/"
ODEON_URL = "https://www.odeon.co.uk/cinemas/swiss-cottage/"
HEADERS = {"User-Agent": "Mozilla/5.0"}

def fetch_page(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="ignore")

def get_swiss_cottage_movies():
    page = fetch_page(SOURCE_URL)

    # Extract film headings and nearby schedule text from LondonNet's HTML
    # Looks for links/headings inside the cinema listings section
    matches = re.findall(
        r'<a[^>]+href="[^"]*/film/[^"]*"[^>]*>(.*?)</a>',
        page,
        flags=re.IGNORECASE | re.DOTALL,
    )

    seen = set()
    movies = []
    for raw_title in matches:
        clean_title = html_lib.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
        if not clean_title or len(clean_title) < 2:
            continue
        key = clean_title.lower()
        if key in seen:
            continue
        seen.add(key)

        # Grab a small window after the title to pull day hints (e.g. "Mon 19:30", "Tue 13:00")
        idx = page.find(raw_title)
        snippet = re.sub(r"<[^>]+>", " ", page[idx:idx + 350]) if idx != -1 else ""
        day_match = re.search(
            r"\b((?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?:\s*[-/]\s*(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun))?\s+\d{2}:\d{2})\b",
            snippet,
        )
        showing_info = f"From {day_match.group(1)}" if day_match else "Check showtimes"

        movies.append({"title": clean_title, "showing_info": showing_info})

    return movies

def get_letterboxd_rating(title):
    base_slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    candidates = [base_slug, f"{base_slug}-2026", f"{base_slug}-2027", f"{base_slug}-2025"]

    for slug in candidates:
        lb_url = f"https://letterboxd.com/film/{slug}/"
        try:
            page = fetch_page(lb_url)
            match = re.search(r'name="twitter:data2" content="([^"]+)"', page)
            if match:
                return match.group(1), lb_url
        except Exception:
            continue

    return "Not found", f"https://letterboxd.com/search/{base_slug}/"

print("Checking live Swiss Cottage listings...")
live_movies = get_swiss_cottage_movies()
print(f"Found {len(live_movies)} films automatically!\n")

results = []
for item in live_movies:
    title = item["title"]
    rating, lb_url = get_letterboxd_rating(title)
    print(f"{title} ({item['showing_info']}) -> {rating}")
    results.append({
        "title": title,
        "rating": rating,
        "showing_info": item["showing_info"],
        "letterboxd_url": lb_url,
        "odeon_url": ODEON_URL,
    })

with open("movies.json", "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2)

print("\nSaved automatic results to movies.json!")
