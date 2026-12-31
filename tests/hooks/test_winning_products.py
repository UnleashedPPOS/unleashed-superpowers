"""winning-products: no buyers is never a green light, and too few views is never a verdict."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "skills", "winning-products", "scripts"))
import market  # noqa: E402

NOW = 1_800_000_000


def listing(n, views=0, age=40, shop=None, currency="GBP"):
    return {"listing_id": n, "shop_id": shop or n, "title": f"item {n}", "views": views, "num_favorers": 0,
            "price": {"amount": 1599, "divisor": 100, "currency_code": currency},
            "original_creation_timestamp": NOW - age * market.DAY}


class Rivals(unittest.TestCase):
    def rows(self, *shops):
        return [{"shop": s, "reviews_year": 2} for s in shops] + [{"shop": 99, "reviews_year": 0}]

    def test_needs_different_shops(self):
        self.assertEqual(market.judge_rivals(19, self.rows(1, 1, 1, 1))[0], "NO PROOF")
        self.assertEqual(market.judge_rivals(19, self.rows(1, 2))[0], "NO PROOF")
        self.assertEqual(market.judge_rivals(19, self.rows(1, 2, 3))[0], "WORTH A LOOK")

    def test_big_market_without_buyers_is_not_crowded(self):
        self.assertEqual(market.judge_rivals(50_000, self.rows())[0], "NO PROOF")
        self.assertEqual(market.judge_rivals(999, self.rows(1, 2, 3))[0], "WORTH A LOOK")
        self.assertEqual(market.judge_rivals(1000, self.rows(1, 2, 3))[0], "CROWDED")

    def test_checks_the_most_viewed_and_only_the_last_year(self):
        asked = []

        def fake(path):
            asked.append(path)
            if "/reviews" in path:
                return {"count": 1}
            return {"count": 40, "results": [listing(n, views=n, currency="USD" if n % 2 else "GBP") for n in range(1, 41)]}
        with mock.patch.object(market, "etsy", fake):
            r = market.rivals("canal boat & mug", now=NOW)
        self.assertEqual({x["id"] for x in r["rows"]}, set(range(21, 41)))
        self.assertIn("canal%20boat%20%26%20mug", asked[0])
        self.assertTrue(all(f"min_created={NOW - 365 * market.DAY}" in a for a in asked[1:]))
        self.assertEqual((r["middle_price_gbp"], r["verdict"]), (15.99, "WORTH A LOOK"))


    def test_a_dropped_connection_is_said_and_the_rest_carry_on(self):
        def fake(path):
            if "keywords=bad" in path:
                raise market.urllib.error.URLError("offline")
            return {"count": 0, "results": []}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(market, "etsy", fake), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = market.main(["rivals", "bad", "good", "--save", d])
        self.assertEqual(code, 1)
        self.assertIn("NOT CHECKED   bad", out.getvalue())
        self.assertIn("NO PROOF      good", out.getvalue())


class Money(unittest.TestCase):
    def test_known_figures(self):
        # worked by hand from printer and marketplace prices, December 2026
        self.assertAlmostEqual(market.margin(15.99, 3.69, 3.96), 6.22, places=2)
        self.assertAlmostEqual(market.margin(21.99, 7.29, 3.19, charged=3.49), 11.84, places=2)

    def test_too_thin_fails(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = market.main(["margin", "--price", "10", "--cost", "5", "--post", "4"])
        self.assertEqual(code, 1)
        self.assertIn("TOO THIN", out.getvalue())


class Results(unittest.TestCase):
    def test_every_step(self):
        for age, views, sold, want in (
            (29, 500, 0, "TOO NEW"), (30, 9, 0, "NOT FOUND"), (30, 10, 0, "TOO FEW VIEWS"),
            (90, 149, 0, "TOO FEW VIEWS"), (90, 150, 0, "SEEN, NOT BOUGHT"), (90, 299, 0, "SEEN, NOT BOUGHT"),
            (90, 300, 0, "DROP"), (90, 300, None, "SALES UNKNOWN"), (2, 3, 1, "FIRST SALE"), (90, 900, 3, "WINNER"),
        ):
            self.assertEqual(market.judge_listing(age, views, sold), want, (age, views, sold))
        self.assertEqual(set(market.NEXT), {"WINNER", "FIRST SALE", "TOO NEW", "NOT FOUND", "TOO FEW VIEWS",
                                            "SALES UNKNOWN", "SEEN, NOT BOUGHT", "DROP"})

    def test_cut_offs_match_what_the_skill_says(self):
        self.assertLess(0.98 ** market.JUDGE_VIEWS, 0.05)
        self.assertLess(0.99 ** market.DROP_VIEWS, 0.05)

    def shop(self, sales, listings, active=None):
        def fake(path):
            if "/listings/" in path:
                return {"results": listings}
            return {"transaction_sold_count": sales, "review_count": 0, "listing_active_count": active or len(listings)}
        return mock.patch.object(market, "etsy", fake)

    def test_a_shop_with_sales_never_calls_an_unknown_listing_a_failure(self):
        with self.shop(4, [listing(1, 400), listing(2, 400)]):
            r = market.results(5, {2: 0}, now=NOW)
        self.assertEqual({x["id"]: x["verdict"] for x in r["rows"]}, {1: "SALES UNKNOWN", 2: "DROP"})

    def test_history_is_kept_and_missing_listings_are_said(self):
        with tempfile.TemporaryDirectory() as d:
            for views in (3, 8):
                with self.shop(0, [listing(1, views)], active=9), contextlib.redirect_stdout(io.StringIO()) as out, \
                        mock.patch.object(market.time, "time", return_value=NOW + views):
                    market.main(["results", "--shop", "5", "--save", d])
            self.assertEqual(len(os.listdir(d)), 2)
            with open(os.path.join(d, sorted(os.listdir(d))[-1])) as f:
                self.assertEqual(json.load(f)["views"], 8)
        self.assertIn("+5 item 1", out.getvalue())
        self.assertIn("8 live listings were not returned", out.getvalue())


class Phrases(unittest.TestCase):
    def test_one_source_down_is_said_not_hidden(self):
        def fake(url, headers=None):
            if "google" in url:
                raise TimeoutError
            return {"suggestions": [{"value": "bee mug"}]}
        with mock.patch.object(market, "get", fake):
            r = market.phrases(["bee"])
        self.assertEqual(r["bee"], {"google": "FAILED: TimeoutError", "amazon_uk": ["bee mug"]})


if __name__ == "__main__":
    unittest.main()
