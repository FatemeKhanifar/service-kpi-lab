import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab import FIELDS, analyze, make_demo, render_report


class ServiceKpiTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'events.csv'

    def write(self, rows):
        with self.path.open('w', encoding='utf-8', newline='') as stream:
            writer = csv.writer(stream)
            writer.writerow(FIELDS)
            writer.writerows(rows)

    def test_demo_captures_ground_truth(self):
        make_demo(self.path)
        _, rows = analyze(self.path)
        self.assertEqual(len(rows), 14)
        flagged = [row for row in rows if row[-1] == 'review']
        self.assertEqual(flagged, [('2026-01-04', 'checkout', 100, 12, 12, 12.0, 656, 'review')])
        self.assertEqual(sum(r[2] for r in rows), 1400)

    def test_timezone_normalizes_before_aggregation(self):
        self.write([('a', '2026-01-02T00:10:00+01:00', 'catalog', 503, 650)])
        _, rows = analyze(self.path)
        self.assertEqual(rows[0], ('2026-01-01', 'catalog', 1, 1, 1, 100.0, 650, 'low_sample'))

    def test_p95_nearest_rank_and_boundary(self):
        self.write([(i, '2026-01-01T00:00:00Z', 'catalog', 200, i * 10) for i in range(20)])
        _, rows = analyze(self.path)
        self.assertEqual(rows[0][-2:], (180, 'normal'))

    def test_duplicate_rejected(self):
        event = ('repeat', '2026-01-01T00:00:00Z', 'catalog', 200, 80)
        self.write([event, event])
        with self.assertRaisesRegex(ValueError, 'line 3: duplicate'):
            analyze(self.path)

    def test_invalid_rows_and_empty_input(self):
        for row in [('a', '2026-01-01T00:00:00', 'catalog', 200, 80),
                    ('a', '2026-01-01T00:00:00Z', 'catalog', 700, 80),
                    ('a', '2026-01-01T00:00:00Z', 'catalog', 200, -1), ('a',)]:
            with self.subTest(row=row):
                self.write([row])
                with self.assertRaisesRegex(ValueError, 'line 2'):
                    analyze(self.path)
        self.write([])
        with self.assertRaisesRegex(ValueError, 'does not contain events'):
            analyze(self.path)

    def test_escapes_report_cells(self):
        self.assertIn('&lt;script&gt;', render_report(['name'], [('<script>', 'normal')]))


if __name__ == '__main__':
    unittest.main()
