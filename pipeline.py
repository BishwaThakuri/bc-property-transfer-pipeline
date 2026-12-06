import csv
import sqlite3
from contextlib import closing
from pathlib import Path

PROVINCE = "British Columbia"
YEARS = (2025, 2026)


def load_snapshot(directory: Path) -> sqlite3.Connection:
    """Load the published counts into a new, validated database."""
    database = sqlite3.connect(":memory:")
    try:
        database.execute("""
            CREATE TABLE transfers (
                year INTEGER NOT NULL,
                month INTEGER NOT NULL CHECK (month BETWEEN 1 AND 12),
                geography TEXT NOT NULL,
                count INTEGER NOT NULL CHECK (count >= 0),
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


def load_csv(
    database: sqlite3.Connection, source: Path, year: int, *, regional: bool = False
) -> None:
    required = {"Year", "Month", "n_res_trans"}
    if regional:
        required.add("RegionalDistrict")

    records = {}
    months_by_geography = {}
    with source.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if missing := required.difference(reader.fieldnames or ()):
            raise ValueError(f"{source.name}: Missing columns {', '.join(sorted(missing))}")
        for row in reader:
            try:
                row_year = int(row["Year"])
                month = int(row["Month"])
                count = int(row["n_res_trans"])
                geography = row["RegionalDistrict"].strip() if regional else PROVINCE
            except (TypeError, ValueError, AttributeError) as error:
                raise ValueError(f"{source.name}:{reader.line_num}: Invalid record") from error
            if row_year != year:
                raise ValueError(f"{source.name}:{reader.line_num}: Unexpected source year")
            if not 1 <= month <= 12 or count < 0 or not geography:
                raise ValueError(f"{source.name}:{reader.line_num}: Invalid month, count, or geography")
            key = (year, month, geography)
            if key in records:
                raise ValueError(f"{source.name}:{reader.line_num}: Duplicate record {key}")
            records[key] = count
            months_by_geography.setdefault(geography, set()).add(month)

    if not records:
        raise ValueError(f"{source.name}: Missing records")
    for geography, months in months_by_geography.items():
        if months != set(range(1, max(months) + 1)):
            raise ValueError(f"{source.name}: Missing months for {geography}")

    try:
        database.executemany(
            "INSERT INTO transfers VALUES (?, ?, ?, ?)",
            ((*key, count) for key, count in records.items()),
        )
    except sqlite3.IntegrityError as error:
        raise ValueError(f"{source.name}: Duplicate record in the snapshot") from error


def period_comparison(database: sqlite3.Connection, geography: str) -> list[tuple]:
    """Return only months present in both years."""
    return database.execute("""
        SELECT prior.month, prior.count, current.count
        FROM transfers AS prior
        JOIN transfers AS current
          ON current.geography = prior.geography AND current.month = prior.month
        WHERE prior.year = ? AND current.year = ? AND prior.geography = ?
        ORDER BY prior.month
    """, (*YEARS, geography)).fetchall()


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


if __name__ == "__main__":
    with closing(load_snapshot(Path(__file__).with_name("data"))) as database:
        for year, month, provincial, district, difference, count in reconcile(database):
            status = "PASS" if count and difference == 0 else "FAIL"
            print(f"{year}-{month:02d} {status} province={provincial} districts={district}")
        if any(difference != 0 for _, _, _, _, difference, _ in reconcile(database)):
            raise SystemExit(1)
