from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pipeline import load_snapshot, period_comparison, reconcile

DATA = Path(__file__).resolve().parents[1] / "data"


class PipelineTests(TestCase):
    def test_provincial_comparison_uses_matching_months(self):
        comparison = period_comparison(load_snapshot(DATA), "British Columbia")
        self.assertEqual([row[0] for row in comparison], list(range(1, 11)))
        self.assertEqual(sum(row[1] for row in comparison), 86218)
        self.assertEqual(sum(row[2] for row in comparison), 77460)

    def test_regional_totals_reconcile_for_every_published_month(self):
        checks = reconcile(load_snapshot(DATA))
        self.assertEqual(len(checks), 22)
        self.assertTrue(all(row[4] == 0 and row[5] > 0 for row in checks))

    def test_duplicate_provincial_month_fails(self):
        with TemporaryDirectory() as path:
            data = Path(path)
            (data / "provincial_monthly_2025.csv").write_text(
                "Year,Month,n_res_trans\n2025,1,4\n2025,1,4\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                load_snapshot(data)

    def test_bad_source_year_and_missing_month_fail(self):
        with TemporaryDirectory() as path:
            data = Path(path)
            source = data / "provincial_monthly_2025.csv"
            for rows, error in (
                ("2025,1,4\n2025,3,5\n", "Missing"),
                ("2024,1,4\n", "year"),
            ):
                with self.subTest(error=error):
                    source.write_text("Year,Month,n_res_trans\n" + rows, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, error):
                        load_snapshot(data)
