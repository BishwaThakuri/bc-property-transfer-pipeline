import argparse
import hashlib
import json
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from pipeline import METRICS, check_release, load_snapshot, snapshot_values

ROOT = Path(__file__).resolve().parent
HISTORY = "snapshots.json"
SOURCE_ROOT = "https://catalogue.data.gov.bc.ca/dataset"
# Keep these entries aligned with the year pair. See "Add a reporting year" in README.md.
SOURCES = {
    "provincial_monthly_2025.csv": (
        "d17afae5-9b6f-4bff-89bc-c10f4d43bf05", "d4bba18b-235d-4993-8011-2b8349fb7f89"
    ),
    "regional_district_monthly_2025.csv": (
        "d17afae5-9b6f-4bff-89bc-c10f4d43bf05", "5b6233eb-b689-4d17-9d6e-0f270a440275"
    ),
    "provincial_monthly_2026.csv": (
        "44681fcc-d4c4-4295-b52b-dd70225b3720", "9728b50c-5d3a-44c5-b753-c356e91ff4dd"
    ),
    "regional_district_monthly_2026.csv": (
        "44681fcc-d4c4-4295-b52b-dd70225b3720", "dac4f181-3ef9-45c5-80b1-a77d4abca86c"
    ),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def read_history(directory: Path) -> list[dict]:
    path = directory / HISTORY
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))["snapshots"]


def write_json(path: Path, value: dict) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as file:
        json.dump(value, file, ensure_ascii=False, indent=2)
        file.write("\n")


def download(url: str) -> bytes:
    limit = 8 * 1024 * 1024
    with urlopen(url, timeout=30) as response:
        content = response.read(limit + 1)
    if len(content) > limit:
        raise ValueError("Source CSV exceeds 8 MB")
    return content


def revisions_between(previous: dict, current: dict) -> list[dict]:
    revisions = []
    for year, month, geography in sorted(previous.keys() & current.keys()):
        key = year, month, geography
        for metric, before, after in zip(METRICS, previous[key], current[key]):
            if before != after:
                revisions.append({
                    "year": year,
                    "month": month,
                    "geography": geography,
                    "metric": metric,
                    "before": before,
                    "after": after,
                })
    return revisions


def run_refresh(
    live: Path,
    output: Path,
    report_path: Path,
    *,
    fetch=download,
    simulate_failure: bool = False,
) -> bool:
    """Write a release only after all checks pass. Leave the live files untouched."""
    report = {
        "started_at": utc_now(),
        "mode": "test-failure" if simulate_failure else "refresh",
        "status": "failed",
        "sources": [],
    }
    try:
        if output.resolve().is_relative_to(live.resolve()) or output.exists():
            raise ValueError("Use a new release directory outside the published data directory")
        history = read_history(live)
        with closing(load_snapshot(live)) as database:
            previous = snapshot_values(database)

        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=output.parent) as temporary:
            candidate = Path(temporary) / "snapshot"
            candidate.mkdir()
            for filename, (dataset, resource) in SOURCES.items():
                url = f"{SOURCE_ROOT}/{dataset}/resource/{resource}/download/{filename}"
                if simulate_failure:
                    content = (live / filename).read_bytes()
                else:
                    content = fetch(url)
                if simulate_failure and filename == "provincial_monthly_2026.csv":
                    content = content.replace(b"n_res_trans,", b"removed_count,", 1)
                (candidate / filename).write_bytes(content)
                report["sources"].append({
                    "file": filename,
                    "url": url,
                    "retrieved_at": utc_now(),
                    "sha256": hashlib.sha256(content).hexdigest(),
                })

            with closing(load_snapshot(candidate)) as database:
                report["checks"] = check_release(database, previous)
                current = snapshot_values(database)

            if simulate_failure:
                raise ValueError("The invalid fixture passed validation unexpectedly")

            identity = "|".join(source["sha256"] for source in report["sources"])
            snapshot_id = hashlib.sha256(identity.encode("ascii")).hexdigest()
            report["snapshot_id"] = snapshot_id
            revisions = revisions_between(previous, current)
            report["revised_values"] = len(revisions)
            report["new_records"] = len(current.keys() - previous.keys())
            same_files = all(
                (candidate / name).read_bytes() == (live / name).read_bytes() for name in SOURCES
            )
            if history and history[-1]["id"] == snapshot_id and same_files:
                report["status"] = "unchanged"
            else:
                history.append({
                    "id": snapshot_id,
                    "retrieved_at": report["sources"][-1]["retrieved_at"],
                    "sources": report["sources"],
                    "checks": report["checks"],
                    "new_records": report["new_records"],
                    "revisions": revisions,
                })
                write_json(candidate / HISTORY, {"snapshots": history})
                candidate.rename(output)
                report["status"] = "ready"
    except (OSError, ValueError, KeyError) as error:
        report["error"] = str(error)
    finally:
        report["finished_at"] = utc_now()
        report_path.parent.mkdir(parents=True, exist_ok=True)
        write_json(report_path, report)

    return report["status"] != "failed"


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate a B.C. property transfer snapshot.")
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build" / "release")
    parser.add_argument("--report", type=Path, default=ROOT / "build" / "refresh-report.json")
    parser.add_argument("--simulate-failure", action="store_true")
    options = parser.parse_args()
    success = run_refresh(
        options.data_dir, options.output_dir, options.report,
        simulate_failure=options.simulate_failure,
    )
    print(options.report.read_text(encoding="utf-8"))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
