"""Generate, validate and report on synthetic digital-service telemetry."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
import sqlite3

FIELDS = ('event_id', 'observed_at', 'service', 'status', 'latency_ms')
REPORT = Path(__file__).with_name('report.sql')
SERVICES = ('catalog', 'checkout')


def make_demo(path: Path) -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(FIELDS)
        for day in range(7):
            for service in SERVICES:
                for index in range(100):
                    timestamp = start + timedelta(days=day, minutes=index * 10)
                    incident = day == 3 and service == 'checkout' and index < 12
                    status = 503 if incident else 400 if index == 0 else 200
                    latency = 650 + index if incident else 80 + (index * 17) % 120
                    writer.writerow((f'{day}-{service}-{index}', timestamp.isoformat(), service, status, latency))


def read_event(row: dict[str, str], line: int) -> tuple:
    try:
        if None in row or not all(row.get(field, '').strip() for field in FIELDS):
            raise ValueError('missing or surplus fields')
        event_id, observed_at, service = (row[field].strip() for field in FIELDS[:3])
        timestamp = datetime.fromisoformat(observed_at)
        if timestamp.utcoffset() is None:
            raise ValueError('timestamp needs a timezone')
        status, latency = int(row['status']), int(row['latency_ms'])
        if not 100 <= status <= 599 or latency < 0:
            raise ValueError('status or latency outside valid range')
        return event_id, timestamp.astimezone(timezone.utc).isoformat(), service, status, latency
    except (ValueError, AttributeError, OverflowError) as error:
        raise ValueError(f'line {line}: {error}') from error


def analyze(path: Path) -> tuple[list[str], list[tuple]]:
    with path.open(encoding='utf-8-sig', newline='') as stream, sqlite3.connect(':memory:') as db:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError(f'expected CSV header: {", ".join(FIELDS)}')
        db.execute('CREATE TABLE events (event_id TEXT PRIMARY KEY, observed_at TEXT, service TEXT, status INTEGER, latency_ms INTEGER)')
        for line, row in enumerate(reader, 2):
            event = read_event(row, line)
            try:
                db.execute('INSERT INTO events VALUES (?, ?, ?, ?, ?)', event)
            except sqlite3.IntegrityError as error:
                raise ValueError(f'line {line}: duplicate event_id') from error
        result = db.execute(REPORT.read_text(encoding='utf-8'))
        rows = result.fetchall()
        if not rows:
            raise ValueError('CSV does not contain events')
        return [col[0] for col in result.description], rows


def render_report(columns: list[str], rows: list[tuple]) -> str:
    headers = ''.join(f'<th scope="col">{escape(col)}</th>' for col in columns)
    body = ''.join(
        '<tr class="' + escape(str(row[-1]), quote=True) + '">' +
        ''.join(f'<td>{escape(str(value))}</td>' for value in row) + '</tr>'
        for row in rows
    )
    flagged = sum(row[-1] == 'review' for row in rows)
    return f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Service performance report</title>
<style>
body{{font:16px system-ui;color:#172734;background:#f4f7f8;margin:0}}
main{{max-width:980px;margin:3rem auto;padding:0 1.25rem}}
section{{overflow:auto}}table{{border-collapse:collapse;width:100%;background:white}}
th,td{{text-align:left;padding:.65rem .8rem;border-bottom:1px solid #e0e7eb;white-space:nowrap}}
th{{background:#163b49;color:white}}.review{{background:#fff0d4;font-weight:650}}
p{{line-height:1.55}}
</style>
<main><h1>Service performance report</h1>
<p>{len(rows)} service-day rows, {flagged} flagged for review. Dates are UTC.</p>
<p>Error rate counts HTTP 4xx and 5xx responses. Review thresholds are 5% errors or 500 ms p95, with a minimum of 20 requests.</p>
<section><table><thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table></section>
</main></html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--generate-demo', action='store_true', help='generate labeled synthetic input, failing if it exists')
    args = parser.parse_args()
    try:
        if args.generate_demo:
            if args.input.exists():
                raise ValueError('demo input already exists')
            args.input.parent.mkdir(parents=True, exist_ok=True)
            make_demo(args.input)
        columns, rows = analyze(args.input)
        args.out.mkdir(parents=True, exist_ok=True)
        with (args.out / 'daily_kpis.csv').open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(columns)
            writer.writerows(rows)
        report = render_report(columns, rows)
        if args.generate_demo:
            report = report.replace('<h1>Service performance report</h1>', '<h1>Service performance report</h1><p>Synthetic demonstration data.</p>')
        (args.out / 'index.html').write_text(report, encoding='utf-8')
    except (ValueError, OSError, csv.Error) as error:
        parser.exit(2, f'Error: {error}\n')


if __name__ == '__main__':
    main()
