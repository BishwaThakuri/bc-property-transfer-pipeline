# BC Property Transfers

This independent portfolio project compares residential property registrations from B.C. Property Transfer Tax data. It matches the reporting months across years and checks that regional district counts add up to the provincial count.

[Open the dashboard](https://bc-property-transfers.streamlit.app/) · [Controlled failure case study](#controlled-failure-case-study)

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

### Controlled failure case study

The test removed the required `n_res_trans` column name from a temporary copy of `provincial_monthly_2026.csv`. The refresh returned the error `Missing columns n_res_trans`. GitHub Actions saved the validation report and skipped the publication step.

The dashboard kept snapshot `c421e0308afc`. That snapshot has 682 records and 22 reconciled months through October 2026. The provincial January to October comparison remained at 77,460 registrations in 2026 and 86,218 in 2025. [Successful refresh](https://github.com/BishwaThakuri/bc-property-transfer-pipeline/actions/runs/47688087267) · [Controlled failure run](https://github.com/BishwaThakuri/bc-property-transfer-pipeline/actions/runs/47688176368) · [Published snapshot](https://github.com/BishwaThakuri/bc-property-transfer-pipeline/blob/2ed98d5f296517dc0f20a58c315ca5e9e813b595/data/snapshots.json)

## Add a reporting year

Update the year pair on a branch after B.C. publishes both the provincial and regional district monthly CSVs for the new year.

1. Get the two CSV resources from the B.C. Data Catalogue. Save them in `data/` with the same filename pattern as the current files.
2. Set the new year pair in [`pipeline.py`](pipeline.py). Update the four source entries and the controlled failure filename in [`refresh.py`](refresh.py).
3. Update the dataset links in [`streamlit_app.py`](streamlit_app.py) and in this README. Update the year-specific test fixtures and checks in [`tests/`](tests/).
4. Run the unit tests and `python pipeline.py`. Confirm that the district counts cover the same months as the province.
5. Run `python refresh.py --output-dir build/year-rollover --report build/year-rollover-report.json`. If all checks pass, copy the verified CSVs and `snapshots.json` from `build/year-rollover/` to `data/`.
6. Open Streamlit locally. Confirm that the app compares the same months and shows the new snapshot in **Data quality**. Publish the code and snapshot in the same commit.

## Data sources

The published files in `data/` contain provincial and regional district snapshots for 2025 and 2026. The app uses `n_res_trans` for residential registrations and tracks the property type and first-time home buyer fields listed in the source dictionary. It keeps suppressed values separate from zero.

- [2025 B.C. Property Transfer Tax data](https://catalogue.data.gov.bc.ca/dataset/property-transfer-tax-data-2025)
- [2026 B.C. Property Transfer Tax data](https://catalogue.data.gov.bc.ca/dataset/property-transfer-tax-data-2026)
- [B.C. Property Transfer Tax data dictionary](https://catalogue.data.gov.bc.ca/dataset/0dfa98dd-a89a-4244-bc9f-1875d105a613/resource/16bf3cde-f8a5-42eb-bb1d-1efcfb7a4215/download/data-dictionary-2026.pdf)

Contains information licensed under the [Open Government Licence – British Columbia](https://pub.data.gov.bc.ca/license/OGL-vbc2.0.pdf).

## Deployment

Streamlit Community Cloud runs `streamlit_app.py` from the `main` branch. Each push of verified code or data updates the live app.
