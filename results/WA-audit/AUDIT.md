# W-A hand audit

600 sampled pages, 600 judged from blind cards. Truth compares what the reviewer read on the reopened page (15 Dec) with the markup W-A recorded (14 Dec).

| Stratum | True (1) | False (0) | Changed | Unreadable | Not judged |
|---|---:|---:|---:|---:|---:|
| P1_flagged | 107 | 8 | 3 | 16 | 0 |
| P1_unflagged | 1 | 50 | 0 | 17 | 0 |
| P2_flagged | 43 | 47 | 9 | 34 | 0 |
| P2_unflagged | 0 | 38 | 0 | 28 | 0 |
| P3_flagged | 41 | 74 | 0 | 18 | 0 |
| P3_unflagged | 0 | 56 | 0 | 10 | 0 |

| Outcome | Precision | Wilson 95% | Missed in unflagged | Recall (weighted) | Raw rate | Corrected |
|---|---:|---|---:|---:|---:|---:|
| P1 | 93.0% (107/115) | 86.9% to 96.4% | 1/51 | 99.9% | 94.1% | 87.5% |
| P2 | 47.8% (43/90) | 37.8% to 58.0% | 0/38 | 100.0% | 5.6% | 2.7% |
| P3 | 35.7% (41/115) | 27.5% to 44.7% | 0/56 | 100.0% | 3.2% | 1.1% |

Recall weights the unflagged miss rate by the panel's unflagged count and precision by its flagged count. Corrected = raw rate x precision (protocol). Changed and unreadable pages are left out.

## Coverage

532 of the 600 sampled pages reopened (4 workers, US residential exits in Iowa, Texas and New York). 68 failed (50
timeouts, 18 connection errors) and could not be retried: the proxy plan reached its limit ("466 Limit Reached").
Reviewers marked a further 23 readable fetches not readable (age gates, bot or sign-in walls, region gates, blank
renders, collection pages). Failed fetches by stratum: P1 flagged 8, P1 unflagged 11, P2 flagged 12, P2 unflagged 26,
P3 flagged 6, P3 unflagged 7, so P2 recall rests on 38 judged pages.

## What the frozen rules get wrong

**P1 (sale reference price missing from markup): precision 93%.** Five of the eight false flags are pages whose
"was" price equals the current price (a strike drawn on the current price, or a one-time price struck beside a
subscription option). One page in the unflagged stratum was a real miss.

**P2 (price mismatch): precision 48%.** The 47 false flags fall into three groups:

| Cause | Pages | What W-A read as the shopper price |
|---|---:|---|
| Subscribe and save preselected | 15 | the subscription price; markup and reviewer have the one-time price |
| Coupon or members price drawn in the product block | 4 | a "with code" or members-only price |
| Another amount, or one the reviewer could not find on 15 Dec | 28 | a related product, a bundle or multi-pack, a per-box or per-year amount, the struck price; a few may be an auto-applied discount or an overnight change |

The subscription group is a judgement call. A shopper who does nothing is shown the subscription price, while the
markup an agent reads carries the one-time price. The reviewer instructions (written before any page was judged)
use the one-time price, so these count as false flags here. Counted as real mismatches instead, P2 precision is
64.4% (58/90, Wilson 54.1% to 73.6%).

**P3 (stock mismatch): precision 36%.** Two W-A stock signals cause most false flags:

| W-A signal | False | True |
|---|---:|---:|
| sold-out wording found, no cart control found | 42 | 20 |
| "unavailable" wording found while the cart control is active | 17 | 0 |
| markup out of stock, cart control active | 4 | 14 |

The sold-out wording usually belongs to one size or to a related product; the "unavailable" wording to shipping,
delivery or a single variant. Pages where no size is chosen yet were judged in stock when the sizes shown are
available (two batch 02 rows adjudicated to match batches 03 and 05).

## Corrected rates

Per the protocol, corrected rate = raw rate x audited precision: P1 87.5%, P2 2.7%, P3 1.1% (table above). The
frozen rules stay as they are for W-A; any rule change is a protocol deviation and needs a fresh audit sample to
measure its precision.

## User check

A 50-page subsample (`analysis/audit_review.py`, seed 20261205, about 8 per stratum, readable pages only) is drawn
for the user to check the reviewers' readings against the screenshots. Result: pending.
