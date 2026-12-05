# Feasibility (5 Dec 2026)

All estimates are BigQuery dry runs in a BigQuery sandbox project (free tier, 1 TB of query per month, no billing). Nothing was executed.

| Query | Purpose | Bytes processed (dry run) |
|---|---|---:|
| `chrome-ux-report.country_us.202610`, origins with rank <= 100k | US popularity frame | 0.17 GB |
| `httparchive.crawl.pages` 2026-11-01 desktop, rank <= 100k, technologies with category `Ecommerce` | Shop + platform label (Shopify, WooCommerce, Magento, BigCommerce, ...) | 26.7 GB |
| same table, `custom_metrics.structured_data` filter | Product markup at crawl time (upper bound) | 264.7 GB |

Decision: use only the first two queries (about 27 GB). Product markup is detected by our own crawl, which is needed anyway, so the 265 GB query is skipped.

## Crawl cost

Per page per wave: raw fetch (agent UA), browser with agent UA, browser with default UA, platform JSON where public, and an exploratory Web Bot Auth signed fetch. Rough cost about 12 s of runner time per page.

| Pages | Runner time per wave | Fits private free tier (2,000 to 3,000 min/month)? |
|---:|---:|---|
| 20,000 | about 67 h | No. Needs a public repo (standard runners are free and unmetered for public repos) |
| 8,000 | about 27 h | No |
| 2,500 | about 8 h | Only one wave a month |

So the full design runs from this public repo. The fallback is a 2,500-page panel with one wave per month on the private tier. The pilot (200 pages) will replace these guesses with measured times.

## Overlap check with existing public work
Black Friday Price Truth (github.com/frostyhand/black-friday-price-truth) already published a 1,367-page panel with three views (raw, browser with agent UA, browser default UA). Two Webs must cite it as the pilot and present the new panel, new fields (sale, stock, shipping, returns, platform JSON), the harm model and the signed-identity arm as the contribution.
