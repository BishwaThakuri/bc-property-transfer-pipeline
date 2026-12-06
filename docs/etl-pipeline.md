The pipeline prepares B.C. property registration data for the Streamlit dashboard.

### Extract, transform, and load

1. **Extract.** Download the provincial and regional district CSV files. Keep each published snapshot in Git so reviewers can use the same data.
2. **Transform.** Use Python to set the geography, reporting month, registration counts, and published median value. Record suppressed values as unavailable.
3. **Validate.** Check for missing columns, invalid values, duplicate records, and missing months. These checks stop invalid data from entering SQLite.
4. **Load.** Write the valid records to a SQLite table in memory. The primary key permits one record per geography, year, and month.

### Compare, reconcile, and publish

1. **Compare.** Use SQL to match each geography and month across the two years. The query includes only months with data in both years.
2. **Reconcile.** Add the regional district counts for each month. Compare that sum with the published provincial count to find differences.
3. **Publish.** Publish a new snapshot only after the checks pass. Git retains earlier files and the pipeline records revisions to published values.
4. **Display.** Show district names in the app. Keep the original district codes and unassigned records in the data for reconciliation.

### Read the new measures

- **First-time buyer share.** Divide first-time buyer registrations by all residential registrations for the same geography and period. Use the sum of each count for a multi-month comparison.
- **Newly built home registrations.** Use the count of registered purchases of newly built Class 1 residential properties by individuals.
- **Median declared property value.** Use the published median for each month and geography. This field covers all market transactions. Store the value in cents.

### Refresh the data

1. Open the [Property data pipeline workflow](https://github.com/BishwaThakuri/bc-property-transfer-pipeline/actions/workflows/property-data.yml).
2. Select **Run workflow** on the `main` branch.
3. Select `refresh` to check the current source files.
4. Open the validation report to see the source files and check results.

A failed check leaves the last published snapshot in place. An unchanged run records its results and leaves the published files in place.
