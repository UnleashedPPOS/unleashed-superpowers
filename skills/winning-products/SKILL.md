---
name: winning-products
description: "Find, choose, design and test products to sell, on proof that people already pay, not on what sounds clever. Use on \"find winning products\", \"what should we sell\", \"what's selling\", \"product research\", \"niche research\", \"new designs\", \"more listings\", \"Etsy ideas\", \"print on demand\", \"why is nothing selling\", \"how's the shop doing\", \"which products should we drop\", or before making any design, listing, download, calendar, mug, shirt or poster for sale. SKIP: checking finished art and photos (listing-qa), client websites, apps and services, pricing our own software."
---

# Winning products

This comes from a shop that did it backwards: dozens of designs were made in one go from search suggestions and expert guesses, checked beautifully, and put on sale. Weeks later nothing had sold and most listings had never been opened. The most-viewed items were for jobs where hardly any rival had a buyer either. **Nothing in this skill has been proven by a sale of our own yet.** It is the order that would have caught those mistakes. When real sales disagree with a rule here, change the rule.

Three things are easy to mix up. **People type it** (suggestions) is not **people buy it** (recent buyer reviews on rivals), and neither is **people will find ours** (views).

The commands below start `market.py`; run it as `python3 "<folder this SKILL.md is in>/scripts/market.py" ...`, with the full path each time. `rivals` and `results` need `ETSY_API_KEY` and `ETSY_SHARED_SECRET` in the environment; run them through your secrets tool, never by typing a key. Save everything to a lasting folder, never a temp one.

## When this fires
- Someone wants new products, designs or listings, or asks what to sell.
- A shop has gone quiet, or someone asks how it is doing: start at Pass 6.

## Pass 1: look at what we already know
1. Read the saved research and the last `results` for this shop. Update them; do not start again.
2. Existing shop: run Pass 6 first. **If most listings have not been seen, more listings are not the answer.** Fix being found before making anything new.
3. Check no other chat is adding to the same shop.

## Pass 2: find candidates, wide
1. Start from things people already pay for. A gap with no sellers usually means no buyers.
2. `market.py phrases "<seed>" ...` for the words buyers type. Seeds: who it is for, the occasion, the hobby, the job, the pet. It proves a phrase exists, not how often it is typed.
3. Add what suggestions cannot show: the marketplace's own search report (Etsy: Shop Manager, Stats, Marketplace Insights; 15 free searches a week when last checked), Google Trends, Pinterest Trends, and recent buyer reviews saying what they wished for.
4. Aim for 20 or more phrases before choosing. Say which sources you could not open.

## Pass 3: prove people pay
`market.py rivals "<phrase>" ... --save <folder>` reads the first 100 Etsy results and counts reviews from the last year on the 20 most viewed.

| It says | Do |
|---|---|
| NO PROOF | Under 3 shops had a buyer review. Drop it, or try the words a buyer would really use once. Do not design it because it is funny. |
| CROWDED | People buy, and 1,000 or more listings compete. Go narrower (breed, relative, place, hobby) and run it again, or name what a buyer can SEE is better about ours. |
| WORTH A LOOK | Buyers and room. Carry on. |

1. Open the three best rivals. Write down price with postage, first photo, what buyers praise and moan about. If the site blocks you, say so; do not guess.
2. Read the titles it prints. Reviews on a different kind of product, or on foreign-language listings, do not count: if fewer than 3 of the five printed are really yours, open the saved file and count shops yourself.
3. Reviews undercount sales, and foreign listings are mixed in. Treat it as a filter, not a forecast.

## Pass 4: score it, then pick few
A candidate goes on only if every line is yes, with the proof beside it.

- **Paid for:** Pass 3 passed, on the narrow phrase.
- **Better:** one sentence, "I'd pick this over <named rival> because <something seen before paying>".
- **Money:** `market.py margin --price P --cost C --post D --charged <postage the buyer pays> --floor <4 for small items, 6 for clothes>` says OK. Use the printer's live cost, not a remembered one, **with VAT in it**: if the printer adds VAT at checkout, multiply cost and postage by 1.2 first. Not sure which: work it out both ways and go only if both say OK. The fees are Etsy UK, December 2026, with VAT on them (`--vat-registered` takes that off) and without Offsite Ads: check them.
- **In time:** live at least 6 weeks before the date, with the printer's last order day checked. Too late: save it for next year. (Christmas designs that go up a week before the cut-off are wasted.)
- **Allowed:** no characters, film or song lines, brands, clubs or real people, and check the phrase itself is not a registered mark. Check the shop's current AI rules; they change.
- **Sellable today:** in stock where the buyer lives, in every size shown. Hand-made or personalised orders have a named person to do them.

Then make **at most 5 products for one buyer**, not 50 for everyone. Five for one group share photos, words and visitors, and teach something. Five strangers teach nothing.

## Pass 5: design, judge, list
1. One idea per product, readable at thumbnail size in two seconds. Put it in a picture beside the three real rivals at the same size. If it does not stand out, redo it before anything else.
2. Personal beats clever: a name, year, breed or place where the order can really be handled.
3. **Buyer judges.** Two fresh agents who cannot see each other, then a third who has seen no verdict. Each looks for five seconds, compares with the real rivals and their prices, then says SELL or not. All three must say SELL. They are AI: a yes means worth trying, never that it sells.
4. Finished art, mockups and photos go through `listing-qa` where installed; otherwise look at every file on the real product colour: nothing cut off, blurred, unreadable or misleading about size.
5. Title starts with the exact phrase from Pass 3. Use all the tags, no repeats. First photo says what it is without reading.
6. The owner approves spending and presses publish.

## Pass 6: get it seen, then read the result
Listing is not marketing. Before publishing, name one place this buyer already gathers and who will post there. If nobody will, say plainly that the shop is relying on search alone.

`market.py results --shop <id> --save <folder>` every two weeks. It keeps each reading, shows what gained, and sorts listings:

| It says | Meaning |
|---|---|
| TOO NEW | Under 30 days. Wait. |
| NOT FOUND | Under 10 views after 30 days. A search or demand problem, not a design one. Re-run Pass 3 on its phrase, then change words and first photo, or let it expire. |
| TOO FEW VIEWS | Under 150. **No sale here says nothing about the product.** Even when 2 in 100 visitors buy, 150 views end with no sale about 1 time in 20. |
| SEEN, NOT BOUGHT | 150 or more. Change ONE thing: first photo, price or postage. |
| DROP | 300 views, no sale. Let it expire, make no more like it. |
| SALES UNKNOWN | The shop has sales but this listing's are not known. Look up the orders and run again with `--sold <listing id>=<number> ...` for each one that sold, including any since taken down. Once they add up to the shop's total, the rest count as 0. |
| FIRST SALE / WINNER | One sale: two close versions. Three: 5 to 10 versions (other relatives, breeds, jobs, products). |

The cut-offs are starting guesses from arithmetic, not measurements. For a proper test of old against new, use `learning-loop`; it needs far more traffic than a new shop has.

## Pass 7: save it
Update the research note with date, phrases tried and verdicts, **including the ones that failed**, and what is unverified. Append finished work to the shop's done log. Follow `research-memory`.

## Anti-pattern flags
- "Low competition, so it's a gem." Ask for the buyers first.
- "It's the most viewed." On 15 views, that is noise.
- An expert panel of AIs ranking themes. Fine for ideas; it is not evidence.
- "List everything, it's only 16p." The cost is the attention and photos taken from the five that could work.
- Doubling the listings when the ones there have no views.

## Integration with other skills
`research-memory` before and after; `listing-qa` for art and photos; `learning-loop` for real tests; `council` when the choice is about money or brand.
