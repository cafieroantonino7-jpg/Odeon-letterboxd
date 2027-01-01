import json
import urllib.error
import urllib.request

SOURCE_URL = "https://www.londonnet.co.uk/cinema/odeon-swiss-cottage/"
ODEON_URL = "https://www.odeon.co.uk/cinemas/swiss-cottage/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0 Safari/537.36",
    "Accept-Language": "en-GB,en;q=0.9",
}

def load_existing_movies():
    try:
        with open("movies.json", "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []

def main():
    req = urllib.request.Request(SOURCE_URL, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            _ = resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        print(f"Listings fetch blocked ({e.code}); keeping existing movies.json.")
        existing = load_existing_movies()
        with open("movies.json", "w", encoding="utf-8") as f:
            json.dump(existing, f, indent=2)
        return

if __name__ == "__main__":
    main()
