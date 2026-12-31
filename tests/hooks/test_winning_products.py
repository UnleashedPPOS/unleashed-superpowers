"""winning-products: no buyers is never a green light, and too few views is never a verdict."""
import contextlib
import http.client
import io
import json
import os
import socket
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

    def test_a_dropped_or_slow_connection_is_said_and_the_rest_carry_on(self):
        for error in (market.urllib.error.URLError("offline"), socket.timeout("slow")):
            with self.subTest(error=error):
                self.one_bad_phrase(error)

    def one_bad_phrase(self, error):
        def fake(path):
            if "keywords=bad" in path:
                raise error
            return {"count": 0, "results": []}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(market, "etsy", fake), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = market.main(["rivals", "bad", "good", "--save", d])
        self.assertEqual(code, 1)
        self.assertIn("NOT CHECKED   bad", out.getvalue())
        self.assertIn("NO PROOF      good", out.getvalue())


class Fetch(unittest.TestCase):
    def reply(self, *steps):
        steps = list(steps)

        def fake(req, timeout):
            self.asked.append(req)
            step = steps.pop(0)
            if isinstance(step, Exception):
                raise step
            return contextlib.closing(io.BytesIO(step))
        self.asked = []
        return mock.patch.object(market.urllib.request, "urlopen", fake)

    def busy(self, code):
        return market.urllib.error.HTTPError("u", code, "", {}, None)

    def test_tries_again_when_slow_or_busy(self):
        with self.reply(socket.timeout(), self.busy(429), b'{"count": 7}'), mock.patch.object(market.time, "sleep"):
            self.assertEqual(market.get("https://x.test"), {"count": 7})

    def test_does_not_hammer_a_refusal(self):
        with self.reply(self.busy(403), b"{}"), mock.patch.object(market.time, "sleep"):
            with self.assertRaises(market.urllib.error.HTTPError):
                market.get("https://x.test")
        self.assertEqual(len(self.asked), 1)

    def test_a_cut_off_reply_or_a_web_page_is_retried_then_said(self):
        with self.reply(http.client.IncompleteRead(b"{"), b"<html>", b'{"count": 7}'), mock.patch.object(market.time, "sleep"):
            self.assertEqual(market.get("https://x.test"), {"count": 7})
        with self.reply(*[b"<html>"] * 4), mock.patch.object(market.time, "sleep"):
            with self.assertRaises(OSError):
                market.get("https://x.test")

    def test_a_badly_saved_key_is_never_printed(self):
        def ask(key):
            with self.reply(b"{}"), mock.patch.dict(os.environ, {"ETSY_API_KEY": key, "ETSY_SHARED_SECRET": "b\n"}):
                market.etsy("shops/1")
            return self.asked[0].get_header("X-api-key")
        self.assertEqual(ask("hush\n"), "hush:b")
        for bad in ("hu\nsh", "hu sh", "hush\u2019"):
            with self.assertRaises(SystemExit) as e:
                ask(bad)
            self.assertNotIn("hu", str(e.exception).replace("character", ""))

    def test_an_error_sent_as_a_normal_reply_is_an_error(self):
        with self.reply(b'{"error": "gone"}'), mock.patch.dict(os.environ, {"ETSY_API_KEY": "a", "ETSY_SHARED_SECRET": "b"}):
            with self.assertRaisesRegex(OSError, "gone"):
                market.etsy("shops/1")

    def test_sends_the_key(self):
        with self.reply(b"{}"), mock.patch.dict(os.environ, {"ETSY_API_KEY": "a", "ETSY_SHARED_SECRET": "b"}):
            market.etsy("shops/1")
        self.assertEqual(self.asked[0].get_header("X-api-key"), "a:b")


class Money(unittest.TestCase):
    def test_known_figures(self):
        # worked by hand from printer and marketplace prices, December 2026
        self.assertAlmostEqual(market.margin(15.99, 3.69, 3.96), 5.80, places=2)
        self.assertAlmostEqual(market.margin(15.99, 3.69, 3.96, vat=0), 6.22, places=2)
        self.assertAlmostEqual(market.margin(21.99, 7.29, 3.19, charged=3.49), 11.21, places=2)

    def test_too_thin_fails(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = market.main(["margin", "--price", "10", "--cost", "5", "--post", "4"])
        self.assertEqual(code, 1)
        self.assertIn("TOO THIN", out.getvalue())

    def test_command_line_options_count(self):
        def run(*extra):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                code = market.main(["margin", "--price", "13.70", "--cost", "3.69", "--post", "3.96", *extra])
            return code, out.getvalue().split()[0]
        self.assertEqual(run(), (1, "£3.81"))  # under the £4 floor
        self.assertEqual(run("--floor", "3"), (0, "£3.81"))
        self.assertEqual(run("--vat-registered"), (0, "£4.19"))
        self.assertEqual(run("--charged", "2"), (0, "£5.55"))


class Results(unittest.TestCase):
    def test_every_step(self):
        for age, views, sold, want in (
            (29, 500, 0, "TOO NEW"), (30, 9, 0, "NOT FOUND"), (30, 10, 0, "TOO FEW VIEWS"),
            (90, 149, 0, "TOO FEW VIEWS"), (90, 150, 0, "SEEN, NOT BOUGHT"), (90, 299, 0, "SEEN, NOT BOUGHT"),
            (90, 300, 0, "DROP"), (90, 300, None, "SALES UNKNOWN"),
            (90, 8, None, "SALES UNKNOWN"), (90, 100, None, "SALES UNKNOWN"), (5, 8, None, "TOO NEW"), (2, 3, 1, "FIRST SALE"), (90, 900, 3, "WINNER"),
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

    def test_once_every_sale_is_placed_the_rest_sold_nothing(self):
        with self.shop(2, [listing(1, 400), listing(2, 400)]):
            some, every = market.results(5, {1: 1}, now=NOW), market.results(5, {1: 2}, now=NOW)
        self.assertEqual([x["sold"] for x in some["rows"]], [1, None])
        self.assertEqual([x["sold"] for x in every["rows"]], [2, 0])

    def test_too_many_sales_are_refused_and_an_unknown_listing_is_said(self):
        with self.shop(2, [listing(1, 400), listing(2, 400)]), tempfile.TemporaryDirectory() as d, \
                contextlib.redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit):
                market.results(5, {1: 3}, now=NOW)
            market.main(["results", "--shop", "5", "--save", d, "--sold", "77=2"])
        self.assertIn("--sold 77 not among", out.getvalue())

    def test_no_reply_is_said_and_a_bad_sold_is_refused(self):
        def down(path):
            raise socket.timeout("slow")
        with tempfile.TemporaryDirectory() as d, mock.patch.object(market, "etsy", down), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(market.main(["results", "--shop", "5", "--save", d]), 1)
            with self.assertRaises(SystemExit):
                market.main(["results", "--shop", "5", "--save", d, "--sold", "12"])
        self.assertIn("NOT CHECKED", out.getvalue())

    def test_reads_both_ends_and_counts_the_unseen(self):
        def fake(path):
            if "/listings/" in path:
                return {"results": [listing(1, 0)] if "sort_order=asc" in path else [listing(2, 5), listing(3, 0)]}
            return {"transaction_sold_count": 0, "listing_active_count": 3}
        with mock.patch.object(market, "etsy", fake):
            r = market.results(5, now=NOW)
        self.assertEqual((r["read"], r["never_viewed"], r["views"]), (3, 2, 5))

    def test_sold_on_the_command_line_counts(self):
        with tempfile.TemporaryDirectory() as d, self.shop(3, [listing(1, 9)]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            market.main(["results", "--shop", "5", "--save", d, "--sold", "1=3"])
        self.assertIn("WINNER (1)", out.getvalue())

    def test_history_is_kept_and_missing_listings_are_said(self):
        with tempfile.TemporaryDirectory() as d:
            for views in (3, 6, 8):
                with self.shop(0, [listing(1, views)], active=9), contextlib.redirect_stdout(io.StringIO()) as out, \
                        mock.patch.object(market.time, "time", return_value=NOW + views):
                    market.main(["results", "--shop", "5", "--save", d])
            self.assertEqual(len(os.listdir(d)), 3)
            with open(os.path.join(d, sorted(os.listdir(d))[-1])) as f:
                self.assertEqual(json.load(f)["views"], 8)
        self.assertIn("+2 item 1", out.getvalue())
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
