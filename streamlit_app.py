from calendar import month_name
from contextlib import closing
from pathlib import Path

import pandas as pd
import streamlit as st

from pipeline import PROVINCE, YEARS, load_snapshot, period_comparison, reconcile

DATA = Path(__file__).with_name("data")
PRIOR, CURRENT = map(str, YEARS)

st.set_page_config(page_title="BC Property Transfers", layout="wide")


@st.cache_data
def load_dashboard():
    with closing(load_snapshot(DATA)) as database:
        names = database.execute("""
            SELECT geography FROM transfers
            GROUP BY geography
            HAVING COUNT(DISTINCT year) = 2
            ORDER BY geography
        """).fetchall()
        geographies = [PROVINCE] + [name for (name,) in names if name != PROVINCE]
        comparisons = {
            name: period_comparison(database, name) for name in geographies
        }
        return comparisons, reconcile(database)


st.title("BC Property Transfers")
st.markdown("Compare monthly residential property registrations across British Columbia.")

try:
    comparisons, checks = load_dashboard()
except (OSError, ValueError) as error:
    st.error(f"The data did not pass the import checks. {error}")
    st.stop()

geography = st.selectbox("Geography", list(comparisons))
months = pd.DataFrame(
    comparisons[geography], columns=["Month", PRIOR, CURRENT]
).set_index("Month")
if months.empty:
    st.warning("This geography has no months in both years.")
    st.stop()

last_month = month_name[int(months.index.max())]
st.subheader(f"{geography} · January to {last_month}")
current_count, prior_count = int(months[CURRENT].sum()), int(months[PRIOR].sum())
current_metric, prior_metric, change_metric = st.columns(3)
current_metric.metric(f"{CURRENT} registrations", f"{current_count:,}")
prior_metric.metric(f"{PRIOR} registrations", f"{prior_count:,}")
change = f"{(current_count / prior_count - 1):+.1%}" if prior_count else "Unavailable"
change_metric.metric("Change from prior year", change)

st.line_chart(months, x_label="Registration month", y_label="Residential registrations")
st.caption("The chart shows the months available in both years.")
with st.expander("Monthly data"):
    monthly_table = months.rename(index=lambda month: month_name[month])
    st.dataframe(monthly_table, use_container_width=True)

st.subheader("Data quality")
quality = pd.DataFrame(
    checks,
    columns=["Year", "Month", "Provincial total", "District total", "Difference", "Districts"],
)
passed = quality["Difference"].eq(0) & quality["Districts"].gt(0)
if passed.all():
    st.success(f"Regional district totals match the provincial totals for all {len(checks)} months.")
else:
    st.warning(f"{int((~passed).sum())} months need review before reporting.")
with st.expander("Monthly reconciliation"):
    st.dataframe(quality, hide_index=True, use_container_width=True)

with st.expander("How the ETL pipeline works"):
    methodology = Path(__file__).with_name("docs") / "etl-pipeline.md"
    st.markdown(methodology.read_text(encoding="utf-8"))

st.caption("Source: B.C. Property Transfer Tax data. Snapshot retrieved December 6, 2026.")
st.markdown(
    "[2025 dataset](https://catalogue.data.gov.bc.ca/dataset/property-transfer-tax-data-2025)"
    " · [2026 dataset](https://catalogue.data.gov.bc.ca/dataset/property-transfer-tax-data-2026)"
    " · [Open Government Licence](https://pub.data.gov.bc.ca/license/OGL-vbc2.0.pdf)"
)
