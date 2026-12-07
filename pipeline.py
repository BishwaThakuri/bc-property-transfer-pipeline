import csv
import sqlite3
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path

PROVINCE = "British Columbia"
# See "Add a reporting year" in README.md before changing the year pair.
YEARS = (2025, 2026)
METRICS = {
    "count": "All residential registrations",
    "n_res_1fam": "Single-family residential",
    "n_res_strata": "Strata residential",
    "n_res_fam": "Multi-family residential",
    "n_res_strata_rental": "Strata rental residential",
    "n_res_acreage_trans": "Residential acreage",
    "n_fth": "First-time buyer registrations",
    "n_nbh": "Newly built home registrations",
    "md_FMV": "Median declared property value",
}


def load_snapshot(directory: Path) -> sqlite3.Connection:
    """Load the published counts into a new database."""
    database = sqlite3.connect(":memory:")
    auxiliary = ", ".join(f"{metric} INTEGER CHECK ({metric} >= 0)" for metric in tuple(METRICS)[1:])
    try:
        database.execute(f"""
            CREATE TABLE transfers (
                year INTEGER NOT NULL,
                month INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
                geography TEXT NOT NULL,
                count INTEGER NOT NULL CHECK (count >= 0),
                {auxiliary},
                PRIMARY KEY (year, month, geography)
            )
        """)
        for year in YEARS:
            with database:
                load_csv(database, directory / f"provincial_monthly_{year}.csv", year)
                load_csv(
                    database,
                    directory / f"regional_district_monthly_{year}.csv",
                    year,
                    regional=True,
                )
        return database
    except BaseException:
        database.close()
        raise


def optional_count(value: str) -> int | None:
    """Keep suppressed or blank counts distinct from zero."""
    value = value.strip().lower()
    if value in {"", "nr"}:
        return None
    count = int(value)
    if count < 0:
        raise ValueError("Negative count")
    return count


def optional_median(value: str, market_count: int) -> int | None:
    """Store the published monthly median as integer cents."""
    value = value.strip().lower()
    if value in {"", "nr"} or market_count == 0:
        return None
    try:
        cents = Decimal(value) * 100
    except InvalidOperation as error:
        raise ValueError("Invalid declared value") from error
    if not cents.is_finite() or cents < 0 or cents != cents.to_integral_value():
        raise ValueError("Invalid declared value")
    return int(cents)


def load_csv(
    database: sqlite3.Connection, source: Path, year: int, *, regional: bool = False
) -> None:
    auxiliary = tuple(METRICS)[1:]
    required = {"Year", "Month", "n_res_trans", "tot_mkt_trans", *auxiliary}
    if regional:
        required.add("RegionalDistrict")

    records = {}
    months_by_geography = {}
    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        fields = reader.fieldnames or []
        if len(fields) != len(set(fields)):
            raise ValueError(f"{source.name}: Duplicate columns")
        if missing := required.difference(fields):
            raise ValueError(f"{source.name}: Missing columns {', '.join(sorted(missing))}")
        for row in reader:
            try:
                row_year = int(row["Year"])
                month = int(row["Month"])
                count = int(row["n_res_trans"])
                geography = row["RegionalDistrict"].strip() if regional else PROVINCE
                market_count = int(row["tot_mkt_trans"])
                other_counts = tuple(
                    optional_median(row[metric], market_count)
                    if metric == "md_FMV" else optional_count(row[metric])
                    for metric in auxiliary
                )
            except (TypeError, ValueError, AttributeError) as error:
                raise ValueError(f"{source.name}:{reader.line_num}: Invalid record") from error
            if row_year != year:
                raise ValueError(f"{source.name}:{reader.line_num}: Unexpected source year")
            if not 1 <= month <= 12 or not 0 <= count <= market_count or not geography:
                raise ValueError(f"{source.name}:{reader.line_num}: Invalid month, count, or geography")
            key = (year, month, geography)
            if key in records:
                raise ValueError(f"{source.name}:{reader.line_num}: Duplicate record {key}")
            records[key] = (count, *other_counts)
            months_by_geography.setdefault(geography, set()).add(month)

    if not records:
        raise ValueError(f"{source.name}: Missing records")
    for geography, months in months_by_geography.items():
        if months != set(range(1, max(months) + 1)):
            raise ValueError(f"{source.name}: Missing months for {geography}")

    parameters = ", ".join("?" for _ in range(3 + len(METRICS)))
    try:
        database.executemany(
            f"INSERT INTO transfers VALUES ({parameters})",
            ((*key, *values) for key, values in records.items()),
        )
    except sqlite3.IntegrityError as error:
        raise ValueError(f"{source.name}: Duplicate or invalid record in the snapshot") from error


def period_comparison(
    database: sqlite3.Connection, geography: str, metric: str = "count"
) -> list[tuple]:
    """Return only months present in both years."""
    if metric not in METRICS:
        raise ValueError(f"Unknown metric: {metric}")
    return database.execute(f"""
        SELECT prior.month, prior.{metric}, current.{metric}
        FROM transfers AS prior
        JOIN transfers AS current
          ON current.geography = prior.geography AND current.month = prior.month
        WHERE prior.year = ? AND current.year = ? AND prior.geography = ?
        ORDER BY prior.month
    """, (*YEARS, geography)).fetchall()


def regional_changes(database: sqlite3.Connection) -> list[tuple]:
    """Rank districts that cover the same months as the provincial comparison."""
    months = period_comparison(database, PROVINCE)
    if not months:
        return []
    return database.execute("""
        SELECT prior.geography, SUM(prior.count), SUM(current.count),
               SUM(current.count - prior.count) AS change
        FROM transfers AS prior
        JOIN transfers AS current USING (geography, month)
        WHERE prior.year = ? AND current.year = ? AND prior.geography <> ?
          AND prior.month BETWEEN ? AND ?
        GROUP BY prior.geography
        HAVING COUNT(*) = ?
        ORDER BY change, prior.geography
    """, (*YEARS, PROVINCE, months[0][0], months[-1][0], len(months))).fetchall()


def reconcile(database: sqlite3.Connection) -> list[tuple]:
    """Report the difference between district and provincial totals for each month."""
    return database.execute("""
        WITH regional AS (
            SELECT year, month, SUM(count) AS total, COUNT(*) AS districts
            FROM transfers
            WHERE geography <> ?
            GROUP BY year, month
        )
        SELECT province.year, province.month, province.count, regional.total,
               province.count - regional.total, COALESCE(regional.districts, 0)
        FROM transfers AS province
        LEFT JOIN regional USING (year, month)
        WHERE province.geography = ?
        ORDER BY province.year, province.month
    """, (PROVINCE, PROVINCE)).fetchall()


def snapshot_values(database: sqlite3.Connection) -> dict:
    return {
        (year, month, geography): values
        for year, month, geography, *values in database.execute("SELECT * FROM transfers")
    }


def check_release(database: sqlite3.Connection, previous: dict | None = None) -> dict:
    """Reject missing coverage or inconsistent totals before publication."""
    values = snapshot_values(database)
    if previous is not None and (omitted := previous.keys() - values.keys()):
        year, month, geography = min(omitted)
        raise ValueError(f"Coverage decreased: {geography}, {year}-{month:02d}")
    for year in YEARS:
        months = {month for y, month, name in values if y == year and name == PROVINCE}
        districts = {name for y, _, name in values if y == year and name != PROVINCE}
        for geography in sorted(districts):
            observed = {month for y, month, name in values if y == year and name == geography}
            if observed != months:
                raise ValueError(f"Coverage differs from the province: {geography}, {year}")

    checks = reconcile(database)
    for year, month, provincial, district, difference, count in checks:
        if difference != 0 or not count:
            raise ValueError(
                f"Reconciliation failed for {year}-{month:02d}: province={provincial}, districts={district}"
            )
    year, month, *_ = checks[-1]
    return {
        "records": len(values),
        "reconciled_months": len(checks),
        "latest_period": f"{year}-{month:02d}",
    }


if __name__ == "__main__":
    with closing(load_snapshot(Path(__file__).with_name("data"))) as database:
        for year, month, provincial, district, difference, count in reconcile(database):
            status = "PASS" if count and difference == 0 else "FAIL"
            print(f"{year}-{month:02d} {status} province={provincial} districts={district}")
        try:
            check_release(database)
        except ValueError as error:
            raise SystemExit(str(error)) from error
