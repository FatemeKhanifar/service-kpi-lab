-- #events contains one validated row per request.
WITH events_utc AS (
    SELECT event_id, service, status, latency_ms,
           CONVERT(date, SWITCHOFFSET(observed_at, '+00:00')) AS day
    FROM #events
), ranked AS (
    SELECT day, service, status, latency_ms,
           ROW_NUMBER() OVER (PARTITION BY service, day ORDER BY latency_ms, event_id) AS latency_rank,
           COUNT_BIG(*) OVER (PARTITION BY service, day) AS samples
    FROM events_utc
), daily AS (
    SELECT day, service, COUNT_BIG(*) AS requests,
           SUM(CONVERT(bigint, CASE WHEN status >= 400 THEN 1 ELSE 0 END)) AS errors,
           SUM(CONVERT(bigint, CASE WHEN status >= 500 THEN 1 ELSE 0 END)) AS server_errors,
           MAX(CASE WHEN latency_rank = (95 * samples + 99) / 100 THEN latency_ms END) AS p95_ms
    FROM ranked GROUP BY day, service
)
SELECT CONVERT(char(10), day, 23) AS day, service, requests, errors, server_errors,
       CAST(100.0 * errors / requests AS decimal(5,2)) AS error_pct, p95_ms,
       CASE WHEN requests < 20 THEN 'low_sample'
            WHEN 100 * errors >= 5 * requests OR p95_ms >= 500 THEN 'review'
            ELSE 'normal' END AS review_status
FROM daily ORDER BY day, service;
