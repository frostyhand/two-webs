-- Two Webs shop frame: US top-100k origins (CrUX country_us 202610) that HTTP Archive
-- (2026-11-01, desktop, root pages) detects as running an Ecommerce technology.
WITH us AS (
  SELECT origin, MIN(experimental.popularity.rank) AS us_rank
  FROM `chrome-ux-report.country_us.202610`
  WHERE experimental.popularity.rank <= 100000
  GROUP BY origin
),
ha AS (
  SELECT RTRIM(page, '/') AS origin,
         ARRAY_AGG(DISTINCT t.technology IGNORE NULLS) AS ecommerce_tech
  FROM `httparchive.crawl.pages`, UNNEST(technologies) t
  WHERE date = '2026-11-01' AND client = 'desktop' AND is_root_page
    AND 'Ecommerce' IN UNNEST(t.categories)
  GROUP BY origin
)
SELECT us.origin, us.us_rank, ARRAY_TO_STRING(ha.ecommerce_tech, '|') AS ecommerce_tech
FROM us JOIN ha USING (origin)
ORDER BY us.us_rank, us.origin
