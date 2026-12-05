# Two Webs: protocol v0 (DRAFT, not frozen)

Status: draft written 5 Dec 2026; reframed the same day after the novelty check. It is frozen (v1) only after a novelty check, a venue check and a 200-page pilot. Every change after freezing goes in the deviations log at the end.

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
4. Size: the whole frame (18,908 origins after adult and non-shop filters), since the pilot yielded about 1.2 pages per shop (results/PILOT/NOTES.md); expected ~23k pages. Platform labels from HTTP Archive kept for stratified reporting.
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

## Ground truth
Hand audit: Black Friday W0 audit (57 real mismatches on 31 stores) plus a new stratified sample of about 400 flagged and 200 unflagged pages, screenshots kept. Precision and recall with Wilson 95% intervals. The user reviews a 50-page subsample.

## Waves
W-A mid Dec 2026, W-B 26 to 29 Dec (post-Christmas sales), W-C mid Jan 2027. US GitHub runners that check their own location.

## Harm model
Dollar difference per page, signed from the shopper's side; mapped to the rule each class would breach if shown to a human (FTC Act s5, 16 CFR 233, CA SB 478, CA BPC return-policy posting). Exploit model: bait price in markup, other price on render.

## Exclusions (no overlap with other papers)
This study measures what shops serve. It does not count agent-protocol deployment, test signature verifiers, or run AI agents; those questions belong to separate studies.

## Naming
A shop is named only for a hand-verified mismatch that is still live within 48 h of submission, after a right-of-reply note.

## Deviations log
(none yet)
