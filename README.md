# Service KPI Lab

A reproducible SQL reporting exercise for a digital service analyst. The case asks whether a catalog or checkout service should be investigated on any observed UTC day. The bundled demo is synthetic, created with AI assistance for portfolio practice. It contains no production logs or customer records.

## Run

Requires Python 3.10+ and SQLite 3.25+ (via Python's standard library). No third-party dependencies. From the project root:

```bash
python -m unittest discover -s tests -v
python lab.py /tmp/new-synthetic-events.csv --generate-demo --out /tmp/service-report
```

Open `/tmp/service-report/index.html`. The bundled `demo/index.html` lets reviewers inspect the output immediately. For another file, omit `--generate-demo`. The CSV header is `event_id,observed_at,service,status,latency_ms`. Use ISO 8601 timestamps with explicit offsets. Event IDs must be unique. Imports fail on invalid data before emitting reports.

## SQL Server cross-check

Run the following from the project root using PowerShell and Windows integrated authentication. The check loads the synthetic fixture into a session-scoped table and compares every KPI with the SQLite reference CSV.

~~~powershell
.\tests\Compare-SqlServer.ps1 -Server '.\SQLEXPRESS'
~~~

SQL Server 2025 matched all 14 service-days and 1,400 input events. The dashboard output is the HTML report.

[Persian interview guide](docs/INTERVIEW_GUIDE_FA.md)

## Design

```mermaid
flowchart TD
    CSV["CSV events"] --> Validate["Validate IDs, fields and timestamps"]
    Validate -->|Clean rows| DB["SQLite at event grain"]
    Validate -->|Invalid row| Error["Line-number error"]
    DB --> KPI["UTC service-day KPI query"]
    KPI --> Export["BI-ready CSV and HTML report"]
```

| Metric | Definition |
|---|---|
| Requests | Count of unique event rows by service and UTC day |
| Error rate | HTTP 4xx and 5xx divided by all requests |
| Server errors | Count of HTTP 5xx only |
| p95 latency | Value at rank ceil(0.95 × N) within the group |
| Review flag | At least 20 requests and either errors ≥ 5% or p95 ≥ 500 ms |

Ranking occurs before aggregation. The original, unrounded error ratio drives the review flag. A low-volume group receives a separate label. Missing service-days do not appear in the report.

## Verified demo

1,400 synthetic events produce 14 service-day rows. The planted checkout incident on 2026-01-04 produces 12 errors out of 100 requests, p95 of 656 ms, and the sole review flag. Six automated tests cover the incident, time zones, percentile rank, duplicates, malformed inputs and output escaping. This fixture verifies the calculation against known input. The thresholds are illustrative and the report lacks live ingestion, service baselines and alert delivery.

## Defend it in an interview

Compute the percentile by hand on 20 values. Explain why averaging daily error percentages gives misleading totals under unequal traffic. Change one event from HTTP 400 to 503 and predict which columns change. Then create a three-row input that crosses midnight UTC and show how the report groups it.

## Attribution and release

The prototype, tests and SQL Server comparison were developed with AI assistance for portfolio practice.

## Power BI and period reporting

Open [ServicePerformance.pbip](powerbi/ServicePerformance.pbip) in standard Power BI Desktop and refresh. The native report has Daily, Weekly and Monthly pages with service filters, traffic and error cards, and P95 trends. It embeds period summaries from the synthetic demo. Weeks begin Monday UTC. The first and last weeks and the month are partial in the seven-day fixture.

P95 is recalculated from request rows for each service-period. It is shown only when one service and period are in context, since rolling up percentiles would misrepresent latency. Error rate divides summed errors by summed requests. A daily spike needs at least 20 requests, three prior observed service-days and 60 baseline requests. It flags an increase of at least five percentage points over the prior weighted error rate. The heuristic is sensitive to missing days and is meant for investigation.

For SQL Server reconciliation, install `pyodbc==5.5.0` and run `python tests/verify_period_performance.py`. Independent event calculations matched 20 service-periods. A temporary Power BI tabular model refreshed and ran [verify.dax](powerbi/verify.dax). It returned 1,400 requests and 25 errors at all three grains, plus a single checkout flag on 4 January 2026 with a 12% error rate and 656 ms P95. The authored visual layout passed Microsoft schema validation and opened in Power BI Desktop 2.160.1233.0. After refresh, the Daily canvas displayed 1,400 requests, 25 HTTP errors, and one flagged service-day. The report exposed all three period tabs.

## Power BI Desktop screenshots

The refreshed project shows 1,400 requests and 25 errors at all three grains. The Daily page shows one flagged service-day. Percentile and rate columns are grouped side by side so the bar heights represent each service separately.

[Daily](docs/screenshots/daily.jpg) · [Weekly](docs/screenshots/weekly.jpg) · [Monthly](docs/screenshots/monthly.jpg)
