The pipeline uses Python and SQL to turn public B.C. Property Transfer Tax CSVs into a Streamlit dashboard.

1. **Extract and ingest.** Download the provincial and regional district CSVs for 2025 and 2026. Keep each original file in Git so a reviewer can reproduce the results from the same snapshot.
2. **Transform and validate.** In Python, select the year, month, geography, and residential registration count. Check required columns, integer counts, duplicate keys, and missing months so import errors do not affect the report.
3. **Load into SQLite.** Insert the validated records into a table with one row per geography, year, and month. Use those three fields as the primary key to prevent duplicate counts.
4. **Compare and reconcile with SQL.** Join the two years on geography and month to compare the same reporting periods. Sum district counts by month and compare each sum with the published provincial total.
5. **Publish and verify.** Streamlit shows the monthly comparison and reconciliation results. Run the Python tests before pushing changes to GitHub `main`, which Streamlit Community Cloud uses to update the live app.

### Example

The 2025 file covers January through December. The 2026 snapshot covers January through October. SQL uses January through October for both years. The provincial total fell from **86,218 registrations in 2025** to **77,460 in 2026**, a **10.2% decrease**.

### Refresh and data lineage

The current pipeline reads four CSVs from the repository and rebuilds the SQLite table in memory. To refresh the source data, download the new files, run the validation and reconciliation checks, and commit the verified snapshot to GitHub.
