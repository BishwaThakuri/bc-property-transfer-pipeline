import json
import shutil
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from pipeline import PROVINCE, check_release, load_snapshot, period_comparison, regional_changes
from refresh import run_refresh

DATA = Path(__file__).resolve().parents[1] / "data"


class AnalysisTests(TestCase):
    def test_regional_changes_reconcile_to_the_provincial_change(self):
        with closing(load_snapshot(DATA)) as database:
            regional = regional_changes(database)
            provincial = period_comparison(database, PROVINCE)
            self.assertEqual(len(regional), 30)
            self.assertEqual(sum(row[3] for row in regional), sum(new - old for _, old, new in provincial))
            self.assertEqual([row[3] for row in regional], sorted(row[3] for row in regional))

    def test_metrics_keep_suppression_distinct_from_zero(self):
        with TemporaryDirectory() as directory:
            copy = Path(directory)
            shutil.copytree(DATA, copy, dirs_exist_ok=True)
            source = copy / "provincial_monthly_2026.csv"
            rows = source.read_text(encoding="utf-8-sig").splitlines()
            column = rows[0].split(",").index("n_fth")
            january = rows[1].split(",")
            january[column] = "nr"
            rows[1] = ",".join(january)
            source.write_text("\n".join(rows) + "\n", encoding="utf-8")
            with closing(load_snapshot(copy)) as database:
                january, *_ = period_comparison(database, PROVINCE, "n_fth")
                self.assertEqual(january[0], 1)
                self.assertGreater(january[1], 0)
                self.assertIsNone(january[2])

    def test_missing_district_fails_even_when_totals_reconcile(self):
        with closing(load_snapshot(DATA)) as database:
            target = database.execute(
                "SELECT year, month, geography FROM transfers WHERE count = 0 LIMIT 1"
            ).fetchone()
            self.assertIsNotNone(target)
            database.execute(
                "DELETE FROM transfers WHERE year = ? AND month = ? AND geography = ?", target
            )
            with self.assertRaisesRegex(ValueError, "Coverage"):
                check_release(database)


class RefreshTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.live = self.root / "live"
        self.output = self.root / "release"
        self.report = self.root / "report.json"
        self.sources = {path.name: path.read_bytes() for path in DATA.glob("*.csv")}
        self.live.mkdir()
        for name, content in self.sources.items():
            (self.live / name).write_bytes(content)

    def fetch(self, url: str) -> bytes:
        return self.sources[url.rsplit("/", 1)[-1]]

    def run_candidate(self, **options):
        result = run_refresh(self.live, self.output, self.report, fetch=self.fetch, **options)
        return result, json.loads(self.report.read_text(encoding="utf-8"))

    def test_success_records_lineage_and_repeat_skips_publication(self):
        result, report = self.run_candidate()
        self.assertTrue(result)
        self.assertEqual(report["status"], "ready")
        with closing(load_snapshot(self.live)) as database:
            self.assertEqual(report["checks"]["reconciled_months"], check_release(database)["reconciled_months"])
        manifest = json.loads((self.output / "snapshots.json").read_text(encoding="utf-8"))
        source = manifest["snapshots"][-1]["sources"][0]
        self.assertEqual(len(source["sha256"]), 64)
        self.assertTrue(source["url"].startswith("https://catalogue.data.gov.bc.ca/"))
        self.assertTrue(source["retrieved_at"].endswith("Z"))
        shutil.copytree(self.output, self.live, dirs_exist_ok=True)
        self.output = self.root / "unchanged"
        result, report = self.run_candidate()
        self.assertTrue(result)
        self.assertEqual(report["status"], "unchanged")
        self.assertFalse(self.output.exists())

    def test_controlled_failure_keeps_last_good_files(self):
        before = {path.name: path.read_bytes() for path in self.live.iterdir()}
        result, report = self.run_candidate(simulate_failure=True)
        self.assertFalse(result)
        self.assertEqual(report["status"], "failed")
        self.assertIn("Missing columns", report["error"])
        self.assertFalse(self.output.exists())
        self.assertEqual({path.name: path.read_bytes() for path in self.live.iterdir()}, before)

    def test_revised_metric_records_before_and_after(self):
        self.assertTrue(self.run_candidate()[0])
        shutil.copytree(self.output, self.live, dirs_exist_ok=True)
        self.output = self.root / "revision"
        name = "provincial_monthly_2026.csv"
        rows = self.sources[name].decode("utf-8-sig").splitlines()
        index = rows[0].split(",").index("n_fth")
        row = rows[1].split(",")
        before = int(row[index])
        row[index] = str(before + 1)
        rows[1] = ",".join(row)
        self.sources[name] = ("\n".join(rows) + "\n").encode()
        result, report = self.run_candidate()
        self.assertTrue(result)
        self.assertEqual(report["revised_values"], 1)
        history = json.loads((self.output / "snapshots.json").read_text(encoding="utf-8"))
        change, = history["snapshots"][-1]["revisions"]
        self.assertEqual((change["metric"], change["before"], change["after"]), ("n_fth", before, before + 1))
