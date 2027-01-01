import unittest

import fetch_movies


class TestRatingAndTitleHelpers(unittest.TestCase):
    def test_clean_title_strips_tags_entities_and_suffixes(self) -> None:
        self.assertEqual(
            fetch_movies.clean_title("  <span>Dune: Part Three</span> IMAX "),
            "Dune: Part Three",
        )
        self.assertEqual(
            fetch_movies.clean_title("Avengers &amp; Friends 12A"),
            "Avengers & Friends",
        )
        self.assertEqual(
            fetch_movies.clean_title("  -  The Odyssey  | "),
            "The Odyssey",
        )

    def test_is_noise_title_filters_ui_and_keeps_films(self) -> None:
        self.assertTrue(fetch_movies.is_noise_title("ODEON"))
        self.assertTrue(fetch_movies.is_noise_title("Book Now"))
        self.assertTrue(fetch_movies.is_noise_title("Today 18:30"))
        self.assertTrue(fetch_movies.is_noise_title("A"))
        self.assertFalse(fetch_movies.is_noise_title("Dune: Part Three"))
        self.assertFalse(fetch_movies.is_noise_title("Sentimental Value"))

    def test_parse_rating_from_html_meta_and_jsonld(self) -> None:
        meta_html = '<meta name="twitter:data2" content="4.25 out of 5" />'
        self.assertEqual(fetch_movies.parse_rating_from_html(meta_html), "4.25 / 5")

        reversed_meta_html = '<meta content="3.8 out of 5" name="twitter:data2">'
        self.assertEqual(
            fetch_movies.parse_rating_from_html(reversed_meta_html),
            "3.8 / 5",
        )

        jsonld_html = '<script type="application/ld+json">{"ratingValue": 4.1}</script>'
        self.assertEqual(fetch_movies.parse_rating_from_html(jsonld_html), "4.1 / 5")

        self.assertEqual(fetch_movies.parse_rating_from_html("<div>No score</div>"), "")


if __name__ == "__main__":
    unittest.main()
