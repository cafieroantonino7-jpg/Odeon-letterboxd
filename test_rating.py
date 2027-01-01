import re
import urllib.request

url = "https://letterboxd.com/film/wall-e/"
req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})

with urllib.request.urlopen(req, timeout=15) as response:
    html = response.read().decode("utf-8", errors="ignore")

match = re.search(r'name="twitter:data2" content="([^"]+)"', html)
if match:
    print("Rating:", match.group(1))
else:
    print("Rating tag not found (Letterboxd may have changed or blocked the request).")
