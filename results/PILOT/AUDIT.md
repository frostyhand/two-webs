# Pilot hand audit (5 Dec 2026)

25 pages opened in a real Chrome (default UA) from a US residential exit (Pennsylvania), screenshot and visible text kept
(`study/handcheck.py`; screenshots are local only). 12 pages flagged by the rules plus 13 drawn at random (seed 20261205)
from matched and sale pages.

## The 12 flagged pages: 0 confirmed

| # | Site | Flag | What the page really shows | Cause |
|---|---|---|---|---|
| 0-2 | lollicupstore.com | markup higher (5%) | $20.25 single-unit price struck beside "As low as $18.23"; $19.24 is the Buy 3+ cell of a quantity-discount table | volume-tier table read as the price |
| 3 | 316publishing.com | markup $59.98 vs $27.99 | $59.98 (was $75.98); $27.99 belongs to a related product | related-products price |
| 4 | f150leds.com | JSON lower | $59 for the selected configuration; JSON $29 is the cheapest variant | `.js` price is the minimum variant |
| 5-6 | letanneur.us | markup out, page in | markup lists variants with mixed stock; the shown variant matches | variant order |
| 7-9 | ornatehome.com | markup higher / agent differs | $649.00 (was $1,749.00); $616.55 is the price "with code EXTRA5", drawn by a widget | coupon-code price; not UA-conditioned |
| 10 | starbudscolorado.com | markup out, page in | cannabis dispensary | age-gated shop; now excluded from the frame |
| 11 | wuffes.com | markup $45 vs $0.60 | subscription preselected at $36 (was $45), "Buy Once For $45.00"; $0.60 is a per-day price | per-unit price |

## The 13 spot checks
- Price: correct on all 11 readable pages; 2 Wuffes pages show only per-day prices (no verdict, correct).
- Sale price unmarked in markup: confirmed where checked (muckbootcompany.com $39.99 struck $50.00; addmotor.com $2,899 struck $3,099; luvme $119.90 "with coupon" struck $139.90, coupon-conditioned).
- **Missed by the rules, real:** addmotor.com Arisetan II eTrike: markup says InStock, the page says "This product is currently not available in United States. Please purchase another product." (stock divergence; wording not in the sold-out list).

## Rule changes made after the audit (before any main wave)
1. Shown price: skip tables and related/upsell/bundle/tier/coupon blocks; skip per-unit ("/ea", "/day", "each", "per") and coupon-conditioned ("with code", "use code") amounts; prefer the price near the product title.
2. "Was" price: only struck prices near the product title count.
3. Shopify JSON: compare the shown price with every variant price, not the minimum.
4. Stock: compare only when all markup offers agree (all in or all out); more sold-out wording ("not available in United States", "vote to restock", "product unavailable"); the add-to-cart control nearest the title decides.
5. Frame: age-gated shops (cannabis, vape, tobacco, kratom) excluded.

Pilot precision for price flags was 0 of 7, so the rules are re-run on the same pilot (PILOT2) and audited again before the protocol is frozen.

## Re-run with the fixed rules (PILOT2, run 47490936138, same 89 shops)
- 135 pages on 41 sites (discovery picks slightly different pages run to run).
- Every audited false alarm is cleared or no longer sampled: lollicup tier tables, 316publishing related item, letanneur variants (now `variants_mixed`), wuffes per-day prices (now no verdict), starbuds (excluded from the frame for main waves).
- Two lollicup pages still fell back to a small, far-away price; a further rule drops any shown price read far from the title in under 20px type. After it, price flags = 0 of 80 measured pages. Cost: 5 pages that matched before now have no shown price, so recall drops a little.
- Sale pages: 24 of 24 (after the far-small rule) with a struck "was" price near the title carry no reference price in markup.
- The addmotor "not available in United States" page still reads as in stock, because its add-to-cart button stays enabled. A new `unavailable_text` signal now counts as out of stock regardless of the button; it needs a crawl to test.

Reading: on this pilot, real price gaps between markup and page are rare (0 confirmed of about 80). The Black Friday panel found 57 real ones in 986 pages (5.8%), so the main panel needs its full size to measure the rate. The sale-price gap (struck price missing from markup) is large and consistent.
