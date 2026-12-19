# Two Webs: protocol v1 (FROZEN 10 Dec 2026)

Status: v0 drafted and reframed 5 Dec 2026. Frozen as v1 on 10 Dec 2026, before any main wave, after the novelty check, the venue check, the pilot (run 47485061155), its hand audit (`results/PILOT/AUDIT.md`) and the re-run with fixed rules (PILOT2, run 47490936138). "Changes from v0" lists what the pilot changed. Every change after freezing goes in the deviations log at the end, with its date and reason.

## Question
Shopping agents act on the machine channel of a product page: schema.org markup, platform JSON and whatever the server sends to a client that says it is an agent. Shoppers, and US consumer protection law, act on the human channel: the page as drawn. How often, in which direction, at what dollar cost, for how long and why do the two channels disagree on US shops? Does the content change with who asks?

## Framing (after the 5 Dec novelty check)
Lead claim is the divergence measurement on commerce terms with dollar harm and platform attribution. The identity arm (RQ5) is a price-level extension of Parallax (arXiv 2611.38549), not a first cloaking measurement. The machine channel matters for agents that use catalogs, feeds, protocol endpoints and markup extraction; browsing agents may read the page instead.

## Research questions
- RQ1 Prevalence of divergence for price, reference ("was") price, availability, shipping and return window.
- RQ2 Direction and dollar harm to the shopper whose agent acts on the machine channel.
- RQ3 Persistence across waves.
- RQ4 Cause: platform or theme default versus merchant-specific.
- RQ5 Identity-conditioned content: default browser vs honestly declared agent UA vs Web Bot Auth signed request.

## Panel
1. Frame: Chrome UX Report `country_us.202610`, origins ranked in the top 100k.
2. Shops: origins whose HTTP Archive 2026-11-01 desktop crawl lists an `Ecommerce` technology (platform label kept).
3. Product pages: up to 4 per shop sampled from the shop's own sitemaps; US paths only.
4. Size: the whole frame, since the pilot yielded about 1.2 pages per shop (`results/PILOT/NOTES.md`). After adult, non-shop and age-gated filters (`study/frame.py`, including its hand-checked host lists) the frame is 18,767 origins; expected ~22k pages. Platform labels from HTTP Archive kept for stratified reporting.
4a. Fixed page panel: W-A discovers up to 4 product pages per shop. The merged W-A page list is committed as `data/panel-WA.csv` and W-B and W-C re-measure exactly those pages (workflow `panel` input), so persistence (RQ3) compares the same pages. Pages that disappear are recorded as gone, not replaced.
5. Sub-panel: the 1,367 Black Friday Price Truth pages, followed as a longitudinal pilot.

## Channels per page per wave
- R: raw HTTP fetch, research UA `AgenticWebCensus` (honest, with opt-out URL).
- H: headless Chrome, default UA. Shown values read by a fixed script.
- A: headless Chrome, research UA.
- J: platform JSON when public (e.g. Shopify `/products/<handle>.json`).
- C: the shop's UCP catalog endpoint when it publishes one (read only, never checkout).
- S (exploratory): raw fetch signed with Web Bot Auth (RFC 9421) using the author's published key directory.
Never a vendor agent UA. robots.txt for the research token applies to every channel. No CAPTCHA solving; walls are "not measured".

## Fields and verdicts
Price, reference price, currency, availability, shipping cost/threshold, return window days. Verdicts extend Black Friday Price Truth (`match`, `match_rounded`, `match_variant`, `markup_higher`, `markup_lower`, `no_markup`, `not_measured`) to every field.

## Comparator rules (fixed by the pilot audit)
1. Shown price: read the price nearest the product title; skip tables and related, upsell, bundle, tier and coupon blocks; skip per-unit amounts ("/ea", "/day", "each", "per") and coupon-conditioned amounts ("with code", "use code"); drop a price read far from the title in type under 20px.
2. Reference ("was") price: only a struck price near the product title counts.
3. Platform JSON: the shown price is compared with every variant price, not the minimum.
4. Stock: compared only when all markup offers agree (all in stock or all out); sold-out wording near the title (`unavailable_text`, e.g. "not available in United States", "vote to restock", "product unavailable") counts as out of stock whatever the add-to-cart control shows; otherwise the add-to-cart control nearest the title decides.
5. A page with no readable shown value for a field gets `not_measured` for that field, never a mismatch.

## Outcomes and analysis plan (fixed before W-A)
Primary outcomes, each a share of pages with a verdict for that field in W-A (`not_measured` excluded from the denominator, and its count reported):
- P1: sale pages (struck reference price shown near the title) whose markup carries no reference price.
- P2: pages whose markup price differs from the shown price (`markup_higher` or `markup_lower`), with the signed dollar difference.
- P3: pages whose markup availability differs from the shown availability.

Rule flags are not findings until audited: each primary rate is reported raw and corrected by the audited precision (ground truth below). Intervals: Wilson 95% at page level, plus a site-level cluster bootstrap (2,000 resamples, seed 20261205) because a shop contributes up to 4 pages. Platform results are reported only for platforms with at least 30 measured pages. Secondary: platform JSON vs shown (J), persistence of each W-A mismatch in W-B and W-C (RQ3), platform vs merchant attribution (RQ4). RQ5 (identity) and channel S are exploratory: shown with re-reads, never as headline rates.

## Ground truth
Hand audit: Black Friday W0 audit (57 real mismatches on 31 stores) plus a new stratified sample of about 400 flagged and 200 unflagged pages, screenshots kept. Precision and recall with Wilson 95% intervals. The user reviews a 50-page subsample.

## Waves
W-A mid Dec 2026, W-B 26 to 29 Dec (post-Christmas sales), W-C mid Jan 2027. US GitHub runners that check their own location. W-A runs as two dispatches, WA1 and WA2, on `data/frame-part-1.csv` and `data/frame-part-2.csv` (the frame shuffled with seed 20261205 and split in two), 20 shards each, so each runner handles about 470 shops inside the time limit. WA3 rediscovers the shops from WA1 and WA2 shards that ran on Amazon runners (deviation 1).

## Harm model
Dollar difference per page, signed from the shopper's side; mapped to the rule each class would breach if shown to a human (FTC Act s5, 16 CFR 233, CA SB 478, CA BPC return-policy posting). Exploit model: bait price in markup, other price on render.

## Exclusions (no overlap with other papers)
This study measures what shops serve. It does not count agent-protocol deployment, test signature verifiers, or run AI agents; those questions belong to separate studies.

## Naming
A shop is named only for a hand-verified mismatch that is still live within 48 h of submission, after a right-of-reply note.

## Changes from v0 (made before freezing)
- Panel: whole frame instead of a sample (pilot yield 1.2 pages per shop).
- Comparator rules 1 to 5 above (pilot hand audit: 12 of 12 rule flags were false alarms; PILOT2 after the fixes: 0 price flags of 80).
- Frame: age-gated shops (cannabis, vape, tobacco, kratom) excluded, since their gates cannot be passed from a datacenter. The host pattern was tightened on 10 Dec so it no longer drops shops such as kennethcole.com or budk.com, with 3 hand-checked keeps and 3 hand-checked removals; 141 origins removed in total (18,908 to 18,767).
- Fixed page panel for W-B and W-C (4a) and the two-part W-A dispatch.

## Deviations log
1. Runner network (14 Dec 2026, after W-A, before any analysis of P1 to P3). GitHub assigned WA1 and WA2 shards to two kinds of runner: 20 shards on Amazon networks (AS16509, AS14618) and 20 on Microsoft (AS8075). Shops walled discovery for 56% of shops from Amazon runners against 19% from Microsoft runners (0.36 against 1.81 panel pages per shop), while page-level verdicts agreed (markup and shown price differ on 8.4% and 7.1% of measured pages). Left alone, the panel would over-represent shops that happened to draw a Microsoft runner, and W-B and W-C walls would change with the runner a shard draws. Change: every wave now requires the runner network AS8075 (workflow input `network`, checked by `study/vantage.py`; a shard on another network stops before measuring and is rerun). The 9,385 shops from the 20 Amazon shards (`data/frame-rediscover.csv`) are rediscovered and measured as WA3 on Microsoft runners. `data/panel-WA.csv` is the WA1 and WA2 pages from Microsoft shards plus the WA3 pages; W-A results for those shops are read from the same runs. The Amazon-shard results are kept unchanged and reported as an exploratory comparison: because shops were assigned to shards at random, the wall rates by network compare like with like.

## Decisions after the W-A audit (19 Dec 2026, before W-B)
These change nothing in collection or in the rules; they settle how the audit result is used.
- The comparator rules stay frozen for W-B and W-C, so all three waves apply the same rules and persistence (RQ3) compares like with like. Low precision on P2 and P3 is handled as planned: every rate is reported raw and corrected by the audited precision. A rule change would need a fresh audit sample and is not made.
- P2 primary follows the reviewer rule written before judging (the one-time price is the shown price). Counting a preselected subscribe-and-save price as the shown price is reported as a sensitivity analysis (P2 precision 64.4% instead of 47.8%).
