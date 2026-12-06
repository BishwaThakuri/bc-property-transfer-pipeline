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

The project uses Python for data ingestion and validation, SQL for data transformation and reconciliation, and Streamlit for reporting. Read the [ETL steps and the reason for each check](docs/etl-pipeline.md).

The snapshot contains 682 rows. The regional district totals reconcile to the published provincial totals for all 22 reporting months.

## Data sources

The four CSV files in `data/` are the official provincial and regional district monthly snapshots downloaded on December 6, 2026. The 2025 snapshot covers January to December. The 2026 snapshot covers January to October. The app uses `n_res_trans`, the count of registered transactions involving Class 1 residential properties.

- [2025 B.C. Property Transfer Tax data](https://catalogue.data.gov.bc.ca/dataset/property-transfer-tax-data-2025)
- [2026 B.C. Property Transfer Tax data](https://catalogue.data.gov.bc.ca/dataset/property-transfer-tax-data-2026)
- [B.C. Property Transfer Tax data dictionary](https://catalogue.data.gov.bc.ca/dataset/0dfa98dd-a89a-4244-bc9f-1875d105a613/resource/16bf3cde-f8a5-42eb-bb1d-1efcfb7a4215/download/data-dictionary-2026.pdf)

Contains information licensed under the [Open Government Licence – British Columbia](https://pub.data.gov.bc.ca/license/OGL-vbc2.0.pdf).

## Deployment

In Streamlit Community Cloud, select this GitHub repository, branch `main`, and entry point `streamlit_app.py`. Streamlit detects changes pushed to the deployment branch and updates the app.
