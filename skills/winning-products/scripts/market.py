#!/usr/bin/env python3
"""Evidence before design: what people type, what already sells, what it earns, how ours are doing.

  market.py phrases "gift for beekeeper" ...          free, no key: Google + Amazon UK suggestions
  market.py rivals "beekeeper mug" ...  --save DIR    Etsy listings for a phrase, with recent buyer reviews
  market.py margin --price 15.99 --cost 3.69 --post 3.96 [--charged 0] [--floor 4] [--vat-registered]
  market.py results --shop ID --save DIR [--sold LISTING=N ...]

rivals and results need ETSY_API_KEY (keystring) and ETSY_SHARED_SECRET in the environment.
Every number is public data. A verdict here is a reason to look closer, never proof that something will sell.
"""
import argparse
import datetime as dt
import html
import http.client
import json
import os
import pathlib
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://openapi.etsy.com/v3/application/"
DAY = 86400

# Starting rules, not measured truths. Change them when our own sales say otherwise.
PROOF_SHOPS = 3        # different shops with a review on this kind of listing in the last year
CROWDED = 1000         # listings for the phrase
SETTLE_DAYS = 30       # too new to judge before this
UNSEEN = 10            # views after SETTLE_DAYS: buyers are not finding it
JUDGE_VIEWS = 150      # at 2 buyers in 100, no sale in 150 views happens about 1 time in 20
DROP_VIEWS = 300       # at 1 buyer in 100, the same
WINNER_SALES = 3


def get(url, headers=None, tries=4):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers or {"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503) or n == tries - 1:
                raise
        except OSError:  # no connection, or a slow reply (socket.timeout is not a TimeoutError before Python 3.10)
            if n == tries - 1:
                raise
        except (http.client.HTTPException, ValueError) as e:  # cut off midway, or a web page instead of data
            if n == tries - 1:
                raise OSError(f"unreadable reply ({type(e).__name__})") from None
        time.sleep(2 ** n)


def etsy(path):
    try:
        key = ":".join(os.environ[k].strip() for k in ("ETSY_API_KEY", "ETSY_SHARED_SECRET"))
    except KeyError as e:
        sys.exit(f"missing {e.args[0]} in the environment")
    if not re.fullmatch(r"[!-~]+", key):  # Python's own error for this would print the key
        sys.exit("ETSY_API_KEY or ETSY_SHARED_SECRET holds a space, line break or odd character: save it again")
    d = get(API + path, {"x-api-key": key})
    if "error" in d:
        raise OSError(f"Etsy said: {d['error']}")
    return d


def save(folder, name, data):
    folder = pathlib.Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(json.dumps(data, indent=1))
    return path


# ---------------------------------------------------------------- phrases

def phrases(seeds):
    def one(seed):
        q = urllib.parse.quote(seed)
        out = {}
        for name, url, pick in (
            ("google", f"https://suggestqueries.google.com/complete/search?client=firefox&hl=en-GB&gl=uk&q={q}", lambda d: d[1]),
            ("amazon_uk", f"https://completion.amazon.co.uk/api/2017/suggestions?mid=A1F83G8C2ARO7P&alias=aps&prefix={q}",
             lambda d: [s.get("value") for s in d.get("suggestions", [])]),
        ):
            try:
                out[name] = pick(get(url))
            except Exception as e:  # one source down must not hide the other
                out[name] = f"FAILED: {type(e).__name__}"
        return seed, out
    with ThreadPoolExecutor(3) as pool:
        return dict(pool.map(one, seeds))


# ---------------------------------------------------------------- rivals

def judge_rivals(count, rows):
    """rows: one per listing looked at, with shop and reviews_year."""
    shops = {r["shop"] for r in rows if r["reviews_year"]}
    if len(shops) < PROOF_SHOPS:
        return "NO PROOF", f"only {len(shops)} of the shops looked at had a buyer review on such a listing this year"
    if count >= CROWDED:
        return "CROWDED", f"{count} listings: go narrower, or have something a buyer can see is better"
    return "WORTH A LOOK", f"{len(shops)} shops with buyers this year, {count} listings"


def rivals(phrase, look=20, now=None):
    """Reads the first 100 results and checks buyer reviews on the most viewed: a page nobody opens has no buyers."""
    now = now or time.time()
    d = etsy(f"listings/active?limit=100&sort_on=score&keywords={urllib.parse.quote(phrase)}")
    since = int(now - 365 * DAY)

    def one(l):
        rev = etsy(f"listings/{l['listing_id']}/reviews?limit=1&min_created={since}")
        p = l["price"]
        made = l.get("original_creation_timestamp") or l.get("created_timestamp") or now
        return {"id": l["listing_id"], "shop": l["shop_id"], "title": html.unescape(l["title"])[:80], "url": l.get("url"),
                "price": round(p["amount"] / p["divisor"], 2), "currency": p["currency_code"],
                "views": l.get("views") or 0, "favourites": l.get("num_favorers") or 0,
                "age_days": int((now - made) / DAY), "reviews_year": rev["count"]}
    with ThreadPoolExecutor(6) as pool:
        rows = list(pool.map(one, sorted(d["results"], key=lambda l: -(l.get("views") or 0))[:look]))
    verdict, why = judge_rivals(d["count"], rows)
    gbp = [r["price"] for r in rows if r["currency"] == "GBP"]
    return {"phrase": phrase, "checked": dt.date.fromtimestamp(now).isoformat(), "listings": d["count"],
            "looked_at": len(rows), "verdict": verdict, "why": why,
            "middle_price_gbp": statistics.median(gbp) if gbp else None,
            "priced_in_gbp": len(gbp), "rows": rows}


# ---------------------------------------------------------------- margin

def margin(price, cost, post, charged=0.0, pct=10.98, fixed=0.36, vat=20):
    """Etsy UK fees: 6.5% + 4% + 0.48% of everything the buyer pays, 20p a payment and 16p a listing, plus VAT
    on those fees unless the seller is VAT-registered. Leaves out Offsite Ads (12-15% of sales they bring)."""
    paid = price + charged
    return round(paid - (paid * pct / 100 + fixed) * (1 + vat / 100) - cost - post, 2)


# ---------------------------------------------------------------- results

def judge_listing(age, views, sold):
    """sold is None when we do not know."""
    if sold:
        return "WINNER" if sold >= WINNER_SALES else "FIRST SALE"
    if age < SETTLE_DAYS:
        return "TOO NEW"
    if sold is None:  # it may be the one that sold
        return "SALES UNKNOWN"
    if views < UNSEEN:
        return "NOT FOUND"
    if views < JUDGE_VIEWS:
        return "TOO FEW VIEWS"
    return "DROP" if views >= DROP_VIEWS else "SEEN, NOT BOUGHT"


NEXT = {
    "WINNER": "make 5 to 10 versions of it",
    "FIRST SALE": "leave it alone, make 2 close versions",
    "TOO NEW": "wait",
    "NOT FOUND": "search words or demand problem: re-check the phrase, then change title, tags and photo 1, or let it expire",
    "TOO FEW VIEWS": "says nothing about the design yet: get it seen",
    "SALES UNKNOWN": "look up its orders, then pass --sold ID=N for each that sold",
    "SEEN, NOT BOUGHT": "change ONE of photo 1, price or postage",
    "DROP": "let it expire; do not make more like it",
}


def results(shop_id, sold=None, now=None):
    now = now or time.time()
    sold = sold or {}
    shop = etsy(f"shops/{shop_id}")
    found = {}
    for order in ("asc", "desc"):  # reading without a shop login stops at 100 each way
        page = etsy(f"shops/{shop_id}/listings/active?limit=100&sort_on=created&sort_order={order}")
        found.update({l["listing_id"]: l for l in page["results"]})
    total = shop.get("transaction_sold_count") or 0
    if sum(sold.values()) > total:
        sys.exit(f"--sold adds up to {sum(sold.values())}, but the shop has made {total} sales: check the numbers")
    rest = 0 if sum(sold.values()) == total else None  # every sale accounted for: the others sold nothing
    rows = []
    for l in found.values():
        n = sold.get(l["listing_id"], rest)
        age = int((now - (l.get("original_creation_timestamp") or l["created_timestamp"])) / DAY)
        views = l.get("views") or 0
        rows.append({"id": l["listing_id"], "title": html.unescape(l["title"])[:70], "age_days": age, "views": views,
                     "favourites": l.get("num_favorers") or 0, "sold": n, "verdict": judge_listing(age, views, n)})
    rows.sort(key=lambda r: -r["views"])
    return {"at": dt.datetime.fromtimestamp(now).isoformat(timespec="seconds"), "shop": shop_id, "sales": total,
            "reviews": shop.get("review_count") or 0, "active": shop.get("listing_active_count"),
            "read": len(rows), "views": sum(r["views"] for r in rows),
            "never_viewed": sum(not r["views"] for r in rows), "rows": rows}


def compare(old, new):
    was = {r["id"]: r["views"] for r in old["rows"]}
    gained = sorted(((r["views"] - was[r["id"]], r["title"]) for r in new["rows"] if r["id"] in was), reverse=True)
    return [(n, t) for n, t in gained if n > 0][:5]


# ---------------------------------------------------------------- command line

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("phrases"); p.add_argument("seeds", nargs="+")
    p = sub.add_parser("rivals"); p.add_argument("phrases", nargs="+"); p.add_argument("--save", required=True)
    p = sub.add_parser("margin")
    for a in ("price", "cost", "post"):
        p.add_argument(f"--{a}", type=float, required=True)
    p.add_argument("--charged", type=float, default=0.0, help="postage the buyer pays")
    p.add_argument("--floor", type=float, default=4.0)
    p.add_argument("--vat-registered", action="store_true", help="no VAT on Etsy's fees")
    p = sub.add_parser("results"); p.add_argument("--shop", type=int, required=True); p.add_argument("--save", required=True)
    p.add_argument("--sold", nargs="*", default=[], metavar="LISTING=N")
    a = ap.parse_args(argv)

    if a.cmd == "phrases":
        print(json.dumps(phrases(a.seeds), indent=1, ensure_ascii=False))
    elif a.cmd == "rivals":
        failed = 0
        for phrase in a.phrases:
            try:
                r = rivals(phrase)
            except OSError as e:  # one dropped line must not lose the rest
                failed = 1
                print(f"NOT CHECKED   {phrase}: {e}")
                continue
            slug = "".join(c if c.isalnum() else "-" for c in phrase.lower())
            path = save(a.save, f"rivals-{slug}-{r['checked']}.json", r)
            price = f"£{r['middle_price_gbp']:.2f} (from {r['priced_in_gbp']} of {r['looked_at']})" if r["middle_price_gbp"] else "no GBP prices"
            print(f"{r['verdict']:13} {phrase}: {r['why']}; middle price {price}")
            for x in sorted(r["rows"], key=lambda x: -x["reviews_year"])[:5]:
                print(f"              {x['reviews_year']} reviews this year, {x['views']} views, "
                      f"{x['price']} {x['currency']}: {x['title']}")
            print(f"              saved {path}")
        return failed
    elif a.cmd == "margin":
        m = margin(a.price, a.cost, a.post, a.charged, vat=0 if a.vat_registered else 20)
        print(f"£{m:.2f} left per sale: {'OK' if m >= a.floor else f'TOO THIN (floor £{a.floor:.2f})'}")
        return 0 if m >= a.floor else 1
    else:
        if not all(re.fullmatch(r"\d+=\d+", s) for s in a.sold):
            ap.error("--sold takes LISTING=N, for example --sold 123456=1")
        sold = {int(k): int(v) for k, v in (s.split("=") for s in a.sold)}
        try:
            r = results(a.shop, sold)
        except OSError as e:
            print(f"NOT CHECKED   shop {a.shop}: {e}")
            return 1
        folder = pathlib.Path(a.save).expanduser()
        before = sorted(folder.glob(f"results-{a.shop}-*.json"))
        path = save(folder, f"results-{a.shop}-{r['at'].replace(':', '')}.json", r)
        print(f"{r['sales']} sales, {r['reviews']} reviews, {r['active']} live ({r['read']} read), "
              f"{r['views']} views, {r['never_viewed']} never viewed")
        if r["active"] and r["read"] < r["active"]:
            print(f"NOTE: {r['active'] - r['read']} live listings were not returned, so they are missing below")
        gone = [str(i) for i in sold if i not in {x["id"] for x in r["rows"]}]
        if gone:
            print(f"NOTE: --sold {', '.join(gone)} not among the listings read: taken down, or a mistyped number")
        groups = {}
        for x in r["rows"]:
            groups.setdefault(x["verdict"], []).append(x)
        for v in NEXT:
            if v in groups:
                print(f"\n{v} ({len(groups[v])}): {NEXT[v]}")
                for x in groups[v][:5]:
                    print(f"  {x['views']:4} views, {x['age_days']} days, {x['id']} {x['title']}")
        if before:
            old = json.loads(before[-1].read_text())
            print(f"\nMost gained since {old['at'][:10]}: " +
                  ("; ".join(f"+{n} {t[:45]}" for n, t in compare(old, r)) or "nothing"))
        print(f"\nsaved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
