# W-A hand audit: method

Each of the 600 sampled pages (`sample.csv`, drawn by `analysis/audit_sample.py`, seed 20261205) was reopened on
15 Dec 2026, one day after W-A measured it, in a real Chrome with the default user agent from a US residential exit
(`study/handcheck.py`). `handcheck.jsonl` keeps the visible text; `screens/NNN.png` the top of the page (local only).

## Blind reading

Reviewers work from cards (`analysis/audit_cards.py`) that show the URL, the product title, the page text around
the title and the screenshot. Cards carry no stratum, flag, markup value or W-A reading, and their order is shuffled
(seed 20261205), so a batch says nothing about the flags. Reviewers follow `REVIEWER.md` and report only what a
shopper sees, one row per page, in `judged/batch-NN.csv`:

| Column | Meaning |
|---|---|
| readable | yes, or no when the page is blocked, a wall, an error, a region gate, empty, or not a single product |
| reason | why not readable |
| price | what a shopper pays for the product's default selection, before shipping, tax, coupons, subscription, quantity tiers or per-unit prices |
| reference_price | a struck, "was", "regular" or "compare at" price shown for that selection; blank if none |
| stock | in (can be added to cart), out (sold out or unavailable), unclear |
| note | anything that explains a hard call |

## Scoring

`analysis/audit_score.py` compares the reviewer's reading with the markup W-A recorded and writes `scored.csv` and
`AUDIT.md`. Truth for the page's stratum outcome:

- **P1:** 1 when the page shows a reference price above the price and no markup strike price equals it; 0 when there
  is no reference price or the markup carries it.
- **P2:** 1 when the price differs from the markup headline price by a cent or more; 0 when equal.
- **P3:** 1 when the page shows out of stock while the markup is all in stock, or in while all out; 0 when they agree.
  Stock "unclear" is not judged.

The markup side is taken as W-A recorded it. Pages are labelled `changed` and left out when the page has moved since
14 Dec in a way the audit cannot pin on the rule: for P2, a price unlike both W-A's reading and the markup; for P1, a
flagged sale that has ended with the price moved. A page whose price now equals the markup counts as a false flag,
even though the page may have changed overnight; this errs toward lower precision.

## Measures

Precision = true / judged among flagged pages, with Wilson 95% intervals. Recall weights the miss rate in the
unflagged stratum by the panel's unflagged count against precision times the flagged count. Corrected rate = raw rate
x precision (protocol, "Analysis plan"). The user reviews a 50-page subsample of the cards against the screenshots.
