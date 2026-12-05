# Pilot (5 Dec 2026, run 47485061155)

89 shops (stratified sample of the 18,908-origin frame, `data/pilot-shops.csv`), 4 shards on US runners (Iowa, Arizona, Oregon x2).

## Yield and cost (replaces the guesses in notes/feasibility.md)
- Discovery: 43 measured, 25 walled, 20 no product URLs, 1 unreachable (48% of shops yield pages).
- 108 product pages on 40 sites, about 1.2 pages per sampled shop.
- Runner time: 3 to 5 minutes per shard, about 15 runner-minutes for 108 pages (~8 s/page including discovery).
- Consequence: ~20k pages needs essentially the whole frame (18,908 shops -> ~23k pages, ~50 runner-hours per wave, ~2.5 h wall time on 20 shards). Protocol amended: the panel is the whole frame, not a sample.

## First signal (rule-based, NOT hand audited)
- Price measured on 80 pages; machine and human channel disagree on 7 (all markup higher than shown).
  Two shops show a uniform ~5% lower price than both markup and Shopify JSON (likely an automatic discount drawn on the page only).
- Sale shown on 35 pages; the struck "was" price is in the markup on 1 (34 unmarked), matching the Black Friday panel finding.
- Shopify JSON vs shown: 5 of 31 differ.
- Markup says out of stock while the page sells: 3 pages.
- Agent UA vs default UA: shown price differs on 3 pages, walled for default only on 2. Needs re-reads before it means anything (could be timing).

## Known comparator errors to fix before freezing
- Unit prices read as the shown price (wuffes.com: "$0.60" per chew vs $45 product): add per-unit context ("per", "/ea", "each", "per chew/count/oz") to the exclusion rules.
- Cannabis and tobacco shops are in the frame (starbudscolorado.com): decide whether to exclude age-restricted categories.
