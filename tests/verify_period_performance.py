"""Verify SQL Server period KPIs against the bundled synthetic event fixture."""
from argparse import ArgumentParser
from collections import defaultdict
from contextlib import closing
import csv
from datetime import date, datetime, timedelta
from pathlib import Path

import pyodbc

def verify(server):
    repo = Path(__file__).resolve().parents[1]
    with (repo / "demo/events.csv").open(newline="", encoding="utf-8") as file:
        events = list(csv.DictReader(file))
    settings = ("DRIVER={ODBC Driver 18 for SQL Server};Trusted_Connection=yes;TrustServerCertificate=yes;"
                f"SERVER={{{server.replace('}', '}}')}}};DATABASE=master;")
    with closing(pyodbc.connect(settings)) as conn:
        c = conn.cursor()
        c.execute("SET NOCOUNT ON; CREATE TABLE #events (event_id varchar(40) PRIMARY KEY, observed_at datetimeoffset NOT NULL, service varchar(40) NOT NULL, status int NOT NULL, latency_ms int NOT NULL)")
        c.executemany("INSERT #events VALUES (?,?,?,?,?)", [tuple(r[k] for k in ("event_id","observed_at","service","status","latency_ms")) for r in events])
        c.execute((repo / "sql/period_performance.sql").read_text())
        rows = [list(row) for row in c.fetchall()]
    groups = defaultdict(list)
    for r in events:
        day = datetime.fromisoformat(r["observed_at"]).date()
        for grain, period in (("Day", day), ("Week",day-timedelta(days=day.weekday())), ("Month",day.replace(day=1))):
            groups[grain,period,r["service"]].append((int(r["status"]),int(r["latency_ms"])))
    if len(groups) != len(rows) or len(rows) != 20:
        raise ValueError(f"Expected 20 service-periods, got {len(rows)}")
    for grain, period, team, n, errors, server_errors, p95, rate, baseline, spike in rows:
        event_group = groups[grain,period,team]
        expected = (len(event_group), sum(status >= 400 for status, _ in event_group),
                    sum(status >= 500 for status, _ in event_group),
                    sorted(ms for _, ms in event_group)[(95*n+99)//100-1])
        if (n, errors, server_errors, p95) != expected:
            raise ValueError(f"Period KPI mismatch for {grain} {period} {team}")
    if [row[:3] for row in rows if row[-1]] != [["Day", date(2026, 1, 4), "checkout"]]:
        raise ValueError("Expected the planted checkout anomaly and no other spikes")

    print("Service: daily, weekly and monthly SQL results matched event calculations across 20 service-periods; checkout anomaly verified.")



if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--server", default=r".\SQLEXPRESS")
    verify(parser.parse_args().server)
