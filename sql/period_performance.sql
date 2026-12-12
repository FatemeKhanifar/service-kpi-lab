-- Run after validating and loading one row per request into #events.
WITH utc_events AS (
    SELECT event_id, service, status, latency_ms,
           CONVERT(date, SWITCHOFFSET(observed_at, '+00:00')) AS day
    FROM #events
), expanded AS (
    SELECT e.event_id, e.service, e.status, e.latency_ms, p.grain, p.period_start
    FROM utc_events e CROSS APPLY (VALUES
        ('Day',e.day),
        ('Week',DATEADD(day,-((DATEDIFF(day,CONVERT(date,'19000101'),e.day)%7+7)%7),e.day)),
        ('Month',DATEFROMPARTS(YEAR(e.day),MONTH(e.day),1))
    ) p(grain,period_start)
), ranked AS (
    SELECT *,
           ROW_NUMBER() OVER (PARTITION BY service,grain,period_start ORDER BY latency_ms,event_id) AS latency_rank,
           COUNT_BIG(*) OVER (PARTITION BY service,grain,period_start) AS samples
    FROM expanded
), metrics AS (
    SELECT grain,period_start,service,COUNT_BIG(*) AS requests,
           SUM(CASE WHEN status>=400 THEN 1 ELSE 0 END) AS errors,
           SUM(CASE WHEN status>=500 THEN 1 ELSE 0 END) AS server_errors,
           MAX(CASE WHEN latency_rank=(95*samples+99)/100 THEN latency_ms END) AS p95_ms
    FROM ranked GROUP BY grain,period_start,service
), daily_baseline AS (
    SELECT service,period_start, SUM(errors) OVER (PARTITION BY service ORDER BY period_start ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) AS baseline_errors,
           SUM(requests) OVER (PARTITION BY service ORDER BY period_start ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) AS baseline_requests,
           COUNT(*) OVER (PARTITION BY service ORDER BY period_start ROWS BETWEEN 3 PRECEDING AND 1 PRECEDING) AS baseline_days
    FROM metrics WHERE grain='Day'
)
SELECT m.grain,m.period_start,m.service,m.requests,m.errors,m.server_errors,m.p95_ms,
       CAST(1.0*m.errors/m.requests AS decimal(12,9)) AS error_rate,
       CAST(1.0*b.baseline_errors/NULLIF(b.baseline_requests,0) AS decimal(12,9)) AS baseline_rate,
       CASE WHEN m.grain='Day' AND m.requests>=20 AND b.baseline_days=3 AND b.baseline_requests>=60
                  AND 1.0*m.errors/m.requests - 1.0*b.baseline_errors/b.baseline_requests >= 0.05
            THEN 1 ELSE 0 END AS error_spike
FROM metrics m LEFT JOIN daily_baseline b ON m.grain='Day' AND m.service=b.service AND m.period_start=b.period_start
ORDER BY m.grain,m.period_start,m.service;
