from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pipeline import METRICS, load_snapshot, period_comparison, reconcile

DATA = Path(__file__).resolve().parents[1] / "data"


def fixture_csv(rows: list[tuple]) -> str:
    header = "Year,Month,n_res_trans,tot_mkt_trans," + ",".join(tuple(METRICS)[1:])
    lines = [",".join(map(str, (*row, row[2], *([0] * (len(METRICS) - 1))))) for row in rows]
    return "\n".join([header, *lines]) + "\n"


class PipelineTests(TestCase):
    def test_provincial_comparison_uses_matching_months(self):
        with closing(load_snapshot(DATA)) as database:
            comparison = period_comparison(database, "British Columbia")
            self.assertEqual([row[0] for row in comparison], list(range(1, len(comparison) + 1)))
            latest_common = database.execute("""
                SELECT MIN(last_month) FROM (
                    SELECT MAX(month) AS last_month FROM transfers
                    WHERE geography = 'British Columbia' GROUP BY year
                )
            """).fetchone()[0]
            self.assertEqual(len(comparison), latest_common)

    def test_regional_totals_reconcile_for_every_published_month(self):
        with closing(load_snapshot(DATA)) as database:
            checks = reconcile(database)
            months = database.execute(
                "SELECT COUNT(*) FROM transfers WHERE geography = 'British Columbia'"
            ).fetchone()[0]
            self.assertEqual(len(checks), months)
            self.assertTrue(all(row[4] == 0 and row[5] > 0 for row in checks))

    def test_duplicate_provincial_month_fails(self):
        with TemporaryDirectory() as path:
            data = Path(path)
            (data / "provincial_monthly_2025.csv").write_text(
                fixture_csv([(2025, 1, 4), (2025, 1, 4)]), encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                load_snapshot(data)

    def test_bad_source_year_and_missing_month_fail(self):
        with TemporaryDirectory() as path:
            data = Path(path)
            source = data / "provincial_monthly_2025.csv"
            for rows, error in (
                ([(2025, 1, 4), (2025, 3, 5)], "Missing"),
                ([(2024, 1, 4)], "year"),
            ):
                with self.subTest(error=error):
                    source.write_text(fixture_csv(rows), encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, error):
                        load_snapshot(data)
