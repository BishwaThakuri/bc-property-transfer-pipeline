The pipeline prepares B.C. property registration data for the Streamlit dashboard.

### Extract, transform, and load

1. **Extract.** Download the provincial and regional district CSV files. Keep the original files in Git so reviewers can use the same data.
2. **Transform.** Use Python to set the year, month, geography, and residential registration count for each record.
3. **Validate.** Check for missing columns, invalid values, duplicate records, and missing months. These checks stop invalid data from entering SQLite.
4. **Load.** Write the valid records to a SQLite table in memory. The primary key permits one record per geography, year, and month.

### Compare, reconcile, and publish

1. **Compare.** Use SQL to match each geography and month across the two years. The query includes only months with data in both years.
2. **Reconcile.** Add the regional district counts for each month. Compare that sum with the published provincial count to find differences.
3. **Display.** Show the counts and the reconciliation results in Streamlit. Users can select a geography to see its monthly counts.

### Example

The 2025 data covers January through December. The 2026 data covers January through October. SQL compares January through October in both years. The provincial count decreased from **86,218 in 2025** to **77,460 in 2026**. The decrease was **10.2%**.

### Refresh the data

1. Download the new CSV files from the B.C. Data Catalogue.
2. Run the validation, reconciliation, and automated tests.
3. If the checks pass, commit the new files and push them to GitHub `main`. Streamlit Community Cloud updates the app after the push.
