# BC Property Transfers

This independent portfolio project compares residential property registrations from B.C. Property Transfer Tax data. It matches the reporting months across years and checks that regional district counts add up to the provincial count.

[Open the dashboard](https://bc-property-transfers.streamlit.app/)

## Run the app

```sh
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

## Check the data

```sh
python -m unittest discover -s tests
python pipeline.py
```

## ETL pipeline

Python ingests and validates the source CSVs. SQLite compares matching periods and reconciles district totals. Streamlit shows provincial totals, regional changes, and data revisions. Use the district filter to compare property types, newly built homes, first-time buyer counts and shares, or monthly median declared property values.

Read the [ETL steps and the reason for each check](docs/etl-pipeline.md).

## Refresh and publication

The [GitHub Actions workflow](https://github.com/BishwaThakuri/bc-property-transfer-pipeline/actions/workflows/property-data.yml) tests changes and checks for new data each Tuesday at 16:37 UTC. To run it on demand, select **Run workflow** on `main` and choose `refresh`.

The job downloads candidate files outside the published data directory. It checks the schema, coverage, and reconciliation totals before it can push a new snapshot. A failed check leaves the published files in place. Each refresh run saves a JSON report as an artifact.

Choose `test-failure` to check the publication guard. The job removes a required column from an isolated copy of a source file. The expected result is a failed run with an error in the validation report.

A successful refresh records each source URL, retrieval time, and SHA-256 checksum. The report counts new rows and records before-and-after values for changes to the tracked measures. An unchanged refresh saves a report and skips the data commit. Git history retains earlier versions of the raw data.

## Data sources

The published files in `data/` contain provincial and regional district snapshots for 2025 and 2026. The app uses `n_res_trans` for residential registrations and tracks the property type and first-time home buyer fields listed in the source dictionary. It keeps suppressed values separate from zero.

- [2025 B.C. Property Transfer Tax data](https://catalogue.data.gov.bc.ca/dataset/property-transfer-tax-data-2025)
- [2026 B.C. Property Transfer Tax data](https://catalogue.data.gov.bc.ca/dataset/property-transfer-tax-data-2026)
- [B.C. Property Transfer Tax data dictionary](https://catalogue.data.gov.bc.ca/dataset/0dfa98dd-a89a-4244-bc9f-1875d105a613/resource/16bf3cde-f8a5-42eb-bb1d-1efcfb7a4215/download/data-dictionary-2026.pdf)

Contains information licensed under the [Open Government Licence – British Columbia](https://pub.data.gov.bc.ca/license/OGL-vbc2.0.pdf).

## Deployment

Streamlit Community Cloud runs `streamlit_app.py` from the `main` branch. Each push of verified code or data updates the live app.
