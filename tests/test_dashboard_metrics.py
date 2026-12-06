import csv
import shutil
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from dashboard_metrics import buyer_share, district_label, geography_options, period_share
from pipeline import PROVINCE, load_snapshot, period_comparison

DATA = Path(__file__).resolve().parents[1] / "data"


class DashboardMetricTests(TestCase):
    def test_names_remove_only_the_official_prefix(self):
        self.assertEqual(district_label("01 - Alberni-Clayoquot"), "Alberni-Clayoquot")
        self.assertEqual(district_label("23 - qathet"), "qathet")
        self.assertEqual(district_label("Unknown"), "District not reported")
        self.assertEqual(
            geography_options(["28 - Thompson-Nicola", "Unknown", PROVINCE, "01 - Alberni-Clayoquot"]),
            [PROVINCE, "01 - Alberni-Clayoquot", "28 - Thompson-Nicola"],
        )

    def test_buyer_share_distinguishes_zero_and_unavailable_values(self):
        self.assertEqual(buyer_share(0, 20), 0)
        self.assertEqual(buyer_share(4, 20), 0.2)
        self.assertIsNone(buyer_share(0, 0))
        self.assertIsNone(buyer_share(None, 20))

    def test_period_share_uses_total_counts(self):
        self.assertEqual(period_share([6, 3], [10, 20]), 0.3)
        self.assertIsNone(period_share([6, None], [10, 20]))
        self.assertIsNone(period_share([6], [10, 20]))

    def test_currency_uses_exact_cents_and_handles_months_without_transactions(self):
        with TemporaryDirectory() as directory:
            data = Path(directory)
            shutil.copytree(DATA, data, dirs_exist_ok=True)
            source = data / "provincial_monthly_2026.csv"
            with source.open(encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                fields = reader.fieldnames
                rows = list(reader)
            rows[0]["md_FMV"] = "749900.15"
            rows[0]["n_nbh"] = "660"
            rows[1]["tot_mkt_trans"] = "0"
            rows[1]["n_res_trans"] = "0"
            rows[1]["md_FMV"] = "0.00"
            with source.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader()
                writer.writerows(rows)
            with closing(load_snapshot(data)) as database:
                median = period_comparison(database, PROVINCE, "md_FMV")
                self.assertEqual(median[0][2], 74990015)
                self.assertIsNone(median[1][2])
                self.assertEqual(period_comparison(database, PROVINCE, "n_nbh")[0][2], 660)
