-- SQL showcase: CTEs and window functions on the synthetic field-sales schema in schema.sql.
-- Each query starts with "-- name:" so the tests can run it by name and check it against an independent calculation.
-- Portable on purpose: no TOP or LIMIT, no date arithmetic, no string concatenation, so it runs on SQL Server and SQLite.


-- name: latest_audit
-- Each store's most recent audit and its distribution (share of the core range on the shelf).
-- ROW_NUMBER numbers each store's audited visits newest first; keeping number 1 is the portable "latest row per group".
WITH audited AS (
    SELECT v.visit_id,
           v.store_id,
           v.visit_date,
           ROW_NUMBER() OVER (PARTITION BY v.store_id
                              ORDER BY v.visit_date DESC, v.visit_id DESC) AS recency   -- visit_id breaks same-day ties
    FROM visits AS v
    WHERE EXISTS (SELECT 1 FROM audit_lines AS l WHERE l.visit_id = v.visit_id)
)
SELECT a.store_id,
       a.visit_date                                  AS last_audit,
       ROUND(100.0 * SUM(l.in_stock) / COUNT(*), 1)  AS distribution_pct                  -- 100.0 avoids integer division
FROM audited AS a
JOIN audit_lines AS l ON l.visit_id = a.visit_id
WHERE a.recency = 1
GROUP BY a.store_id, a.visit_date
ORDER BY a.store_id;


-- name: call_completion
-- Call completion per rep: completed calls over all planned calls (Complete + Incomplete + Not Made), ranked.
-- Conditional aggregation counts one status inside a GROUP BY; RANK runs over the aggregated rows, so ties share a rank.
SELECT rep_id,
       SUM(CASE WHEN status = 'Complete' THEN 1 ELSE 0 END)                                AS completed,
       COUNT(*)                                                                            AS planned,
       ROUND(100.0 * SUM(CASE WHEN status = 'Complete' THEN 1 ELSE 0 END) / COUNT(*), 1)   AS completion_pct,
       RANK() OVER (ORDER BY 1.0 * SUM(CASE WHEN status = 'Complete' THEN 1 ELSE 0 END) / COUNT(*) DESC) AS completion_rank
FROM visits
GROUP BY rep_id
ORDER BY completion_rank, rep_id;


-- name: weekly_change
-- Distribution by region and week, with the change on the week before.
-- LAG reads the previous row within each region; the first week has no previous row, so its change is NULL.
WITH weekly AS (
    SELECT s.region,
           v.week_no,
           100.0 * SUM(l.in_stock) / COUNT(*) AS distribution_pct
    FROM audit_lines AS l
    JOIN visits AS v ON v.visit_id = l.visit_id
    JOIN stores AS s ON s.store_id = v.store_id
    GROUP BY s.region, v.week_no
)
SELECT region,
       week_no,
       ROUND(distribution_pct, 1)                                                              AS distribution_pct,
       ROUND(distribution_pct - LAG(distribution_pct) OVER (PARTITION BY region ORDER BY week_no), 1) AS change_on_last_week
FROM weekly
ORDER BY region, week_no;


-- name: running_visits
-- Completed calls per rep per week, and the running total to date.
-- The explicit ROWS frame makes the running sum row by row (the default RANGE frame can lump ties together).
WITH per_week AS (
    SELECT rep_id,
           week_no,
           SUM(CASE WHEN status = 'Complete' THEN 1 ELSE 0 END) AS completed
    FROM visits
    GROUP BY rep_id, week_no
)
SELECT rep_id,
       week_no,
       completed,
       SUM(completed) OVER (PARTITION BY rep_id ORDER BY week_no
                            ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS completed_to_date
FROM per_week
ORDER BY rep_id, week_no;


-- name: store_quartiles
-- Stores ranked within their region on latest distribution, and split into quartiles (1 = best).
-- DENSE_RANK leaves no gaps after ties; NTILE(4) deals rows into four groups as evenly as it can.
WITH audited AS (
    SELECT v.visit_id,
           v.store_id,
           ROW_NUMBER() OVER (PARTITION BY v.store_id ORDER BY v.visit_date DESC, v.visit_id DESC) AS recency
    FROM visits AS v
    WHERE EXISTS (SELECT 1 FROM audit_lines AS l WHERE l.visit_id = v.visit_id)
),
latest AS (
    SELECT a.store_id,
           100.0 * SUM(l.in_stock) / COUNT(*) AS distribution_pct
    FROM audited AS a
    JOIN audit_lines AS l ON l.visit_id = a.visit_id
    WHERE a.recency = 1
    GROUP BY a.store_id
)
SELECT s.region,
       s.store_id,
       ROUND(t.distribution_pct, 1)                                                                     AS distribution_pct,
       DENSE_RANK() OVER (PARTITION BY s.region ORDER BY t.distribution_pct DESC)                       AS rank_in_region,
       NTILE(4)     OVER (PARTITION BY s.region ORDER BY t.distribution_pct DESC, s.store_id)           AS quartile
FROM latest AS t
JOIN stores AS s ON s.store_id = t.store_id
ORDER BY s.region, quartile, rank_in_region, s.store_id;


-- name: visit_streaks
-- Each store's longest run of consecutive weeks with a completed call (gaps and islands).
-- Within a run, week_no and ROW_NUMBER rise together, so their difference is constant: that difference labels the run.
WITH weeks AS (
    SELECT DISTINCT store_id, week_no
    FROM visits
    WHERE status = 'Complete'
),
islands AS (
    SELECT store_id,
           week_no,
           week_no - ROW_NUMBER() OVER (PARTITION BY store_id ORDER BY week_no) AS island
    FROM weeks
),
runs AS (
    SELECT store_id, island, COUNT(*) AS weeks_in_a_row, MIN(week_no) AS from_week, MAX(week_no) AS to_week
    FROM islands
    GROUP BY store_id, island
),
ranked AS (
    SELECT store_id, weeks_in_a_row, from_week, to_week,
           ROW_NUMBER() OVER (PARTITION BY store_id ORDER BY weeks_in_a_row DESC, from_week) AS pick   -- earliest wins a tie
    FROM runs
)
SELECT store_id, weeks_in_a_row, from_week, to_week
FROM ranked
WHERE pick = 1
ORDER BY weeks_in_a_row DESC, store_id;


-- name: gap_closure
-- Gap closure between each store's last two audits: of the products missing at the earlier audit, the share back on
-- the shelf at the latest one. Conditional MAX pivots the two audits into two columns, one row per store and product.
WITH audited AS (
    SELECT v.visit_id,
           v.store_id,
           ROW_NUMBER() OVER (PARTITION BY v.store_id ORDER BY v.visit_date DESC, v.visit_id DESC) AS recency
    FROM visits AS v
    WHERE EXISTS (SELECT 1 FROM audit_lines AS l WHERE l.visit_id = v.visit_id)
),
last_two AS (
    SELECT a.store_id,
           l.product_id,
           MAX(CASE WHEN a.recency = 2 THEN l.in_stock END) AS earlier,
           MAX(CASE WHEN a.recency = 1 THEN l.in_stock END) AS latest
    FROM audited AS a
    JOIN audit_lines AS l ON l.visit_id = a.visit_id
    WHERE a.recency <= 2
    GROUP BY a.store_id, l.product_id
)
SELECT store_id,
       SUM(CASE WHEN earlier = 0 AND latest = 1 THEN 1 ELSE 0 END) AS gaps_closed,
       SUM(CASE WHEN earlier = 0 AND latest = 0 THEN 1 ELSE 0 END) AS gaps_still_open,
       ROUND(100.0 * SUM(CASE WHEN earlier = 0 AND latest = 1 THEN 1 ELSE 0 END)
             / NULLIF(SUM(CASE WHEN earlier = 0 AND latest IS NOT NULL THEN 1 ELSE 0 END), 0), 1) AS gap_closure_pct
FROM last_two
WHERE earlier IS NOT NULL                                                   -- stores audited only once have no "earlier"
GROUP BY store_id
ORDER BY store_id;


-- name: pilot_lead
-- Pilot lead: the pilot team's average change in distribution from each store's first audit to its latest, minus the
-- comparison team's. Stores audited only once are left out, because they have no change to measure.
WITH audited AS (
    SELECT v.visit_id,
           v.store_id,
           ROW_NUMBER() OVER (PARTITION BY v.store_id ORDER BY v.visit_date, v.visit_id)           AS first_rank,
           ROW_NUMBER() OVER (PARTITION BY v.store_id ORDER BY v.visit_date DESC, v.visit_id DESC) AS last_rank
    FROM visits AS v
    WHERE EXISTS (SELECT 1 FROM audit_lines AS l WHERE l.visit_id = v.visit_id)
),
store_change AS (
    SELECT a.store_id,
           100.0 * SUM(CASE WHEN a.last_rank = 1 THEN l.in_stock END)  / SUM(CASE WHEN a.last_rank = 1 THEN 1 END)
         - 100.0 * SUM(CASE WHEN a.first_rank = 1 THEN l.in_stock END) / SUM(CASE WHEN a.first_rank = 1 THEN 1 END) AS change_points
    FROM audited AS a
    JOIN audit_lines AS l ON l.visit_id = a.visit_id
    WHERE a.first_rank = 1 OR a.last_rank = 1
    GROUP BY a.store_id
    HAVING COUNT(DISTINCT a.visit_id) = 2
),
by_team AS (
    SELECT r.team, COUNT(*) AS stores, AVG(c.change_points) AS change_points
    FROM store_change AS c
    JOIN stores AS s ON s.store_id = c.store_id
    JOIN reps AS r ON r.rep_id = s.rep_id
    GROUP BY r.team
)
SELECT ROUND(MAX(CASE WHEN team = 'pilot' THEN change_points END)
           - MAX(CASE WHEN team = 'comparison' THEN change_points END), 1) AS pilot_lead_points,
       MAX(CASE WHEN team = 'pilot' THEN stores END)                     AS pilot_stores,
       MAX(CASE WHEN team = 'comparison' THEN stores END)                AS comparison_stores
FROM by_team;
