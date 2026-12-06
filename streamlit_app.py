from calendar import month_name
from contextlib import closing
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from pipeline import METRICS, PROVINCE, YEARS, load_snapshot, period_comparison, reconcile, regional_changes
from refresh import read_history

DATA = Path(__file__).with_name("data")
PRIOR, CURRENT = map(str, YEARS)
ACTION_RUNS = "https://github.com/BishwaThakuri/bc-property-transfer-pipeline/actions/workflows/property-data.yml"

st.set_page_config(page_title="BC Property Transfers", layout="wide")


@st.cache_data
def load_dashboard(data_version: str) -> tuple:
    with closing(load_snapshot(DATA)) as database:
        names = database.execute("""
            SELECT geography FROM transfers
            GROUP BY geography
            HAVING COUNT(DISTINCT year) = 2
            ORDER BY geography
        """).fetchall()
        geographies = [PROVINCE] + [name for (name,) in names if name != PROVINCE]
        comparisons = {
            name: {metric: period_comparison(database, name, metric) for metric in METRICS}
            for name in geographies
        }
        return comparisons, reconcile(database), regional_changes(database)


def display_count(number) -> str:
    return "Unavailable" if pd.isna(number) else f"{int(number):,}"


def series_frame(rows: list[tuple]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["Month", PRIOR, CURRENT]).set_index("Month").astype(float)


def period_label(rows: list[tuple]) -> str:
    first, last = int(rows[0][0]), int(rows[-1][0])
    return month_name[first] if first == last else f"{month_name[first]} to {month_name[last]}"


def show_series(rows: list[tuple], geography: str, label: str, *, properties: bool = False) -> None:
    if not rows:
        st.warning("This geography has no months in both years.")
        return
    months = series_frame(rows)
    st.subheader(f"{geography} · {period_label(rows)}")
    prior_count, current_count = months.sum(min_count=len(months))
    first, second, third = st.columns(3)
    first.metric(f"{CURRENT} registrations", display_count(current_count))
    second.metric(f"{PRIOR} registrations", display_count(prior_count))
    change = "Unavailable"
    if pd.notna(prior_count) and pd.notna(current_count) and prior_count > 0:
        change = f"{(current_count / prior_count - 1):+.1%}"
    third.metric("Change from prior year", change)
    st.line_chart(months, x_label="Registration month", y_label=label)
    if properties:
        st.caption("Unavailable counts remain blank in the chart. Period totals require all months to have a count.")
    else:
        st.caption("The chart shows the months available in both years.")
    with st.expander("Monthly data"):
        monthly_table = months.rename(index=lambda month: month_name[month]).apply(
            lambda column: column.map(display_count)
        )
        st.dataframe(monthly_table, use_container_width=True)


def show_regional(rows: list[tuple], provincial: list[tuple]) -> None:
    st.subheader("District contributions to the provincial change")
    if not provincial or not rows:
        st.info("District comparisons require a shared reporting period.")
        return
    frame = pd.DataFrame(rows, columns=["District", PRIOR, CURRENT, "Change"])
    frame["Change (%)"] = frame["Change"] / frame[PRIOR].where(frame[PRIOR] != 0) * 100
    provincial_change = sum(current - prior for _, prior, current in provincial)
    districts_change = int(frame["Change"].sum())
    direction = "more" if provincial_change >= 0 else "fewer"
    if provincial_change:
        st.caption(
            f"{period_label(provincial)} · B.C. recorded {abs(provincial_change):,} {direction} "
            f"registrations in {CURRENT} than in {PRIOR}."
        )
    else:
        st.caption(f"{period_label(provincial)} · The provincial total was the same in both years.")
    if districts_change == provincial_change:
        st.write(f"The combined change across {len(frame)} districts matches the provincial change.")
    else:
        st.warning("The districts with a complete comparison do not add up to the provincial change.")
    chart = alt.Chart(frame).mark_bar().encode(
        x=alt.X("Change:Q", title=f"Registration change from {PRIOR} to {CURRENT}"),
        y=alt.Y("District:N", sort="x", title=None),
        color=alt.condition(alt.datum.Change < 0, alt.value("#516C91"), alt.value("#087A67")),
        tooltip=["District", "Change", alt.Tooltip("Change (%):Q", format=".1f")],
    ).properties(height=max(240, len(frame) * 19))
    st.altair_chart(chart, use_container_width=True)
    st.dataframe(
        frame, hide_index=True, use_container_width=True,
        column_config={"Change (%)": st.column_config.NumberColumn(format="%.1f%%")},
    )


def show_quality(checks: list[tuple], history: list[dict]) -> None:
    st.subheader("Monthly reconciliation")
    quality = pd.DataFrame(
        checks,
        columns=["Year", "Month", "Provincial total", "District total", "Difference", "Districts"],
    )
    passed = quality["Difference"].eq(0) & quality["Districts"].gt(0)
    if passed.all():
        st.success(f"Regional district totals match the provincial totals for all {len(checks)} months.")
    else:
        st.warning(f"{int((~passed).sum())} months need review before reporting.")
    with st.expander("Reconciliation results"):
        st.dataframe(quality, hide_index=True, use_container_width=True)

    st.subheader("Source snapshots and revisions")
    st.markdown(f"[Open refresh runs and validation reports]({ACTION_RUNS})")
    if not history:
        st.info("The dashboard uses the December 6, 2026 baseline. The first refresh will record its file checksums.")
        return
    labels = {
        index: f"{snapshot['retrieved_at']} · {snapshot['id'][:12]}"
        for index, snapshot in enumerate(history)
    }
    index = st.selectbox("Published snapshot", list(reversed(labels)), format_func=labels.get)
    snapshot = history[index]
    status = snapshot["checks"]
    st.write(
        f"{status['records']:,} records · {status['reconciled_months']} reconciled months · "
        f"Data through {status['latest_period']}."
    )
    files = pd.DataFrame(snapshot["sources"]).rename(columns={
        "file": "File", "url": "Source URL", "retrieved_at": "Retrieved (UTC)", "sha256": "SHA-256"
    })
    with st.expander("Source files and checksums"):
        st.dataframe(
            files, hide_index=True, use_container_width=True,
            column_config={"Source URL": st.column_config.LinkColumn()},
        )
    revisions = pd.DataFrame(snapshot["revisions"])
    if revisions.empty:
        st.write(f"{snapshot['new_records']} new records and no changes to prior published values.")
    else:
        st.write(f"{snapshot['new_records']} new records and {len(revisions)} revised values.")
        revisions["metric"] = revisions["metric"].map(METRICS)
        for column in ("before", "after"):
            revisions[column] = revisions[column].map(display_count)
        st.dataframe(
            revisions.rename(columns={
                "year": "Year", "month": "Month", "geography": "Geography", "metric": "Metric",
                "before": "Previous count", "after": "New count",
            }),
            hide_index=True, use_container_width=True,
        )


st.title("BC Property Transfers")
st.markdown("Compare monthly residential property registrations across British Columbia.")

try:
    history = read_history(DATA)
    version = history[-1]["id"] if history else "baseline"
    comparisons, checks, ranked_districts = load_dashboard(version)
except (OSError, ValueError, KeyError) as error:
    st.error(f"The data did not pass the import checks. {error}")
    st.stop()

latest = history[-1]["retrieved_at"].replace("T", " ").replace("Z", " UTC") if history else "December 6, 2026"
st.caption(f"Latest published snapshot · {latest}")
geography = st.selectbox("Geography", list(comparisons))
overview, regional, properties, quality = st.tabs([
    "Overview", "Regional change", "Property types and buyers", "Data quality and revisions"
])

with overview:
    show_series(comparisons[geography]["count"], geography, "Residential registrations")
with regional:
    show_regional(ranked_districts, comparisons[PROVINCE]["count"])
    if geography != PROVINCE:
        show_series(comparisons[geography]["count"], geography, "Residential registrations")
with properties:
    metric = st.selectbox("Property or buyer measure", list(METRICS)[1:], format_func=METRICS.get)
    show_series(comparisons[geography][metric], geography, METRICS[metric], properties=True)
    st.caption("Property categories are individual source measures. Registration month is the reporting period.")
with quality:
    show_quality(checks, history)
    with st.expander("How the ETL pipeline works"):
        methodology = Path(__file__).with_name("docs") / "etl-pipeline.md"
        st.markdown(methodology.read_text(encoding="utf-8"))

st.markdown(
    "[2025 dataset](https://catalogue.data.gov.bc.ca/dataset/property-transfer-tax-data-2025)"
    " · [2026 dataset](https://catalogue.data.gov.bc.ca/dataset/property-transfer-tax-data-2026)"
    " · [Data dictionary](https://catalogue.data.gov.bc.ca/dataset/0dfa98dd-a89a-4244-bc9f-1875d105a613/"
    "resource/16bf3cde-f8a5-42eb-bb1d-1efcfb7a4215/download/data-dictionary-2026.pdf)"
    " · [Open Government Licence](https://pub.data.gov.bc.ca/license/OGL-vbc2.0.pdf)"
)
