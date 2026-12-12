WITH ranked AS (
    SELECT *, date(observed_at) AS day,
           row_number() OVER (
               PARTITION BY service, date(observed_at)
               ORDER BY latency_ms, event_id
           ) AS latency_rank,
           count(*) OVER (PARTITION BY service, date(observed_at)) AS samples
    FROM events
), daily AS (
    SELECT day, service, count(*) AS requests,
           sum(status >= 400) AS errors,
           sum(status >= 500) AS server_errors,
           max(CASE WHEN latency_rank = (95 * samples + 99) / 100
                    THEN latency_ms END) AS p95_ms
    FROM ranked GROUP BY day, service
)
SELECT day, service, requests, errors, server_errors,
       round(100.0 * errors / requests, 2) AS error_pct, p95_ms,
       CASE WHEN requests < 20 THEN 'low_sample'
            WHEN 100 * errors >= 5 * requests OR p95_ms >= 500 THEN 'review'
            ELSE 'normal' END AS review_status
FROM daily ORDER BY day, service;
