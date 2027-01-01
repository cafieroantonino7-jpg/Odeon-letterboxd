import json
import re
import unittest
from pathlib import Path

MOVIES_PATH = Path("movies.json")

REQUIRED_FIELDS = {
    "title",
    "rating",
    "showing_info",
    "letterboxd_url",
    "odeon_url",
}


class TestMoviesJson(unittest.TestCase):
    def setUp(self) -> None:
        self.assertTrue(MOVIES_PATH.exists(), "movies.json is missing")
        raw = MOVIES_PATH.read_text(encoding="utf-8")
        self.data = json.loads(raw)
        self.assertIsInstance(self.data, list, "movies.json must be a JSON array")
        self.assertGreater(len(self.data), 0, "movies.json must not be empty")

    def test_entries_have_expected_fields_and_types(self) -> None:
        for i, item in enumerate(self.data):
            with self.subTest(index=i, title=item.get("title") if isinstance(item, dict) else None):
                self.assertIsInstance(item, dict, "Each entry must be an object")
                missing = REQUIRED_FIELDS - set(item.keys())
                self.assertFalse(missing, f"Missing fields: {sorted(missing)}")

                for field in REQUIRED_FIELDS:
                    self.assertIsInstance(item[field], str, f"{field} must be a string")

                self.assertTrue(item["title"].strip(), "title must not be blank")
                self.assertTrue(item["letterboxd_url"].startswith("https://"), "Invalid letterboxd_url")
                self.assertTrue(item["odeon_url"].startswith("https://"), "Invalid odeon_url")

    def test_rating_format_when_present(self) -> None:
        for item in self.data:
            rating = item["rating"].strip()
            if not rating:
                continue
            with self.subTest(title=item["title"], rating=rating):
                match = re.search(r"([0-9]+(?:\.[0-9]+)?)", rating)
                self.assertIsNotNone(match, f"Could not parse numeric score from {rating!r}")
                score = float(match.group(1))
                self.assertGreaterEqual(score, 0.0)
                self.assertLessEqual(score, 5.0)


if __name__ == "__main__":
    unittest.main()
