from calendar import month_name
from contextlib import closing
from pathlib import Path

import pandas as pd
import streamlit as st

from dashboard_charts import comparison_chart, district_chart, extreme_districts
from dashboard_metrics import UNREPORTED, buyer_share, district_label, geography_options, period_share
from pipeline import METRICS, PROVINCE, YEARS, load_snapshot, period_comparison, reconcile, regional_changes
from refresh import read_history

DATA = Path(__file__).with_name("data")
PRIOR, CURRENT = map(str, YEARS)
YEAR_LABELS = [PRIOR, CURRENT]
MEDIAN = "md_FMV"
BUYER_SHARE = "buyer_share"
BUYER_COUNT = "n_fth"
SHARE_LABEL = "First-time buyer share"
REGIONAL_COUNT = "Change in registrations"
REGIONAL_PERCENT = "Change (%)"
ACTION_RUNS = "https://github.com/BishwaThakuri/bc-property-transfer-pipeline/actions/workflows/property-data.yml"

st.set_page_config(page_title="BC Property Transfers", layout="wide")


@st.cache_data
def load_dashboard(data_version: str) -> tuple:
    with closing(load_snapshot(DATA)) as database:
        names = database.execute("""
            SELECT geography FROM transfers
            GROUP BY geography
            HAVING COUNT(DISTINCT year) = 2
        """).fetchall()
        geographies = geography_options(name for (name,) in names)
        comparisons = {
            name: {metric: period_comparison(database, name, metric) for metric in METRICS}
            for name in geographies
        }
        return comparisons, reconcile(database), regional_changes(database)


def display_value(value, metric: str) -> str:
    if pd.isna(value):
        return "Unavailable"
    if metric == BUYER_SHARE:
        return f"{value:.1%}"
    if metric == MEDIAN:
        return f"${value:,.2f}"
    return f"{int(value):,}"


def period_label(rows: list[tuple]) -> str:
    first, last = int(rows[0][0]), int(rows[-1][0])
    return month_name[first] if first == last else f"{month_name[first]} to {month_name[last]}"


def year_frame(rows):
    return pd.DataFrame(rows, columns=["Month", PRIOR, CURRENT]).set_index("Month").astype(float)


def difference_label(prior, current, metric: str) -> str:
    if pd.isna(prior) or pd.isna(current):
        return "Unavailable"
    if metric == BUYER_SHARE:
        return f"{(current - prior) * 100:+.1f} pp"
    if metric == MEDIAN:
        return f"{'-' if current < prior else '+'}${abs(current - prior):,.2f}"
    return f"{int(current - prior):+,}"


def metric_data(comparison: dict, metric: str) -> tuple:
    numerator = comparison[BUYER_COUNT] if metric == BUYER_SHARE else comparison[metric]
    months = year_frame(numerator)
    counts = None
    if metric == MEDIAN:
        months /= 100
        summary = months.iloc[-1]
    elif metric == BUYER_SHARE:
        totals = year_frame(comparison["count"])
        counts = pd.DataFrame(index=months.index)
        summary = {}
        for year in YEAR_LABELS:
            values = [None if pd.isna(value) else int(value) for value in months[year]]
            bases = [None if pd.isna(value) else int(value) for value in totals[year]]
            summary[year] = period_share(values, bases)
            counts[f"{year} buyer count"] = months[year]
            counts[f"{year} residential count"] = totals[year]
            months[year] = [buyer_share(value, base) for value, base in zip(values, bases)]
    else:
        summary = months.sum(min_count=len(months))
    return months, summary, counts


def show_series(comparison: dict, geography: str, metric: str) -> None:
    rows = comparison[BUYER_COUNT] if metric == BUYER_SHARE else comparison[metric]
    if not rows:
        st.warning("This geography has no months in both years.")
        return
    months, summary, counts = metric_data(comparison, metric)
    label = SHARE_LABEL if metric == BUYER_SHARE else METRICS[metric]
    place = district_label(geography)
    period = period_label(rows)
    prior, current = (summary[year] for year in YEAR_LABELS)

    st.subheader(f"{label} · {place}")
    st.caption(f"Comparison period: {period} in both {PRIOR} and {CURRENT}")
    if metric == "count" and pd.notna(prior) and pd.notna(current):
        delta = int(current - prior)
        if delta:
            direction = "more" if delta > 0 else "fewer"
            rate = f" ({abs(delta / prior):.1%})" if prior else ""
            st.markdown(
                f"{place} recorded **{abs(delta):,} {direction} residential registrations**{rate} "
                f"from {period} {CURRENT} than in the same months of {PRIOR}."
            )
        else:
            st.markdown(f"{place} recorded the same number of registrations in both periods.")
    elif pd.notna(prior) and pd.notna(current):
        date = month_name[rows[-1][0]] if metric == MEDIAN else period
        prior_text, current_text = (
            display_value(value, metric).replace("$", "CAD ") for value in (prior, current)
        )
        st.markdown(
            f"For {date}, {label.lower()} was **{current_text} in {CURRENT}** "
            f"and **{prior_text} in {PRIOR}**."
        )
    else:
        st.info("A comparison is unavailable for this period because a required value is missing.")

    first, second, third = st.columns(3)
    suffix = f" · {month_name[rows[-1][0]]}" if metric == MEDIAN else ""
    first.metric(f"{CURRENT}{suffix}", display_value(current, metric))
    second.metric(f"{PRIOR}{suffix}", display_value(prior, metric))
    change = difference_label(prior, current, metric)
    if metric not in {BUYER_SHARE, MEDIAN} and pd.notna(prior) and pd.notna(current) and prior > 0:
        change = f"{change} ({(current / prior - 1):+.1%})"
    third.metric("Change from prior year", change)

    if counts is not None:
        period_counts = counts.sum(min_count=len(counts))
        st.caption(
            f"{CURRENT}: {display_value(period_counts[f'{CURRENT} buyer count'], 'count')} first-time "
            f"buyer registrations out of {display_value(period_counts[f'{CURRENT} residential count'], 'count')} "
            f"residential registrations. {PRIOR}: "
            f"{display_value(period_counts[f'{PRIOR} buyer count'], 'count')} out of "
            f"{display_value(period_counts[f'{PRIOR} residential count'], 'count')}. "
            "The difference between two shares uses percentage points (pp)."
        )

    formatted = months.apply(lambda column: column.map(lambda number: display_value(number, metric)))
    formatted["Change"] = [difference_label(a, b, metric) for a, b in months.itertuples(index=False, name=None)]
    axis_format = ".0%" if metric == BUYER_SHARE else "$,.0f" if metric == MEDIAN else ",d"
    chart_label = f"{label} (CAD)" if metric == MEDIAN else label
    st.altair_chart(
        comparison_chart(months, YEAR_LABELS, chart_label, formatted, axis_format),
        use_container_width=True,
    )
    st.caption(
        "How to read the chart: each point shows one registration month. Both lines cover the same months."
    )
    if months.isna().values.any():
        st.caption("A gap in the chart shows an unavailable value. The table identifies the month.")

    st.markdown("**Monthly comparison**")
    table = months.copy()
    table["Change"] = table[CURRENT] - table[PRIOR]
    config = {}
    if metric == BUYER_SHARE:
        table["Change"] *= 100
        table = table.rename(columns={"Change": "Change (pp)"})
        table = table.join(counts)
        config["Change (pp)"] = st.column_config.NumberColumn(format="%+.1f")
        config.update({year: st.column_config.NumberColumn(format="percent") for year in YEAR_LABELS})
    elif metric == MEDIAN:
        config = {column: st.column_config.NumberColumn(format="dollar") for column in table}
    else:
        table = table.astype("Int64")
        config = {column: st.column_config.NumberColumn(format="localized") for column in table}
    if months.isna().values.any():
        table["Data status"] = months.isna().any(axis=1).map({True: "Unavailable", False: "Reported"})
    table = table.rename(index=lambda month: month_name[month])
    table.index.name = "Registration month"
    st.dataframe(table, use_container_width=True, column_config=config)


def show_regional(rows: list[tuple], provincial: list[tuple]) -> None:
    st.subheader("Province-wide ranking")
    if not provincial or not rows:
        st.info("District comparisons require a shared reporting period.")
        return
    before_label, after_label = (f"{year} registrations" for year in YEAR_LABELS)
    frame = pd.DataFrame(rows, columns=["Official district", before_label, after_label, REGIONAL_COUNT])
    frame["District"] = frame["Official district"].map(district_label)
    frame[REGIONAL_PERCENT] = frame[REGIONAL_COUNT] / frame[before_label].where(frame[before_label] != 0)
    district_rows = frame[frame["Official district"] != UNREPORTED]
    provincial_change = sum(current - prior for _, prior, current in provincial)
    district_change = int(frame[REGIONAL_COUNT].sum())
    st.caption(
        f"{period_label(provincial)} · {CURRENT} minus {PRIOR} · "
        f"Provincial change: {provincial_change:+,} registrations"
    )
    if provincial_change and not district_rows.empty:
        ranked = district_rows.sort_values(REGIONAL_COUNT, ascending=provincial_change < 0)
        district = ranked.iloc[0]
        contribution = int(district[REGIONAL_COUNT])
        if contribution * provincial_change > 0:
            direction = "decrease" if contribution < 0 else "increase"
            st.markdown(
                f"**{district['District']}** recorded {abs(contribution):,} "
                f"{'fewer' if contribution < 0 else 'more'} registrations. "
                f"That accounts for **{contribution / provincial_change:.0%}** "
                f"of the net provincial {direction}."
            )
    if district_change != provincial_change:
        st.warning("The regions with a complete comparison do not add up to the provincial change.")

    measure = st.radio("Rank districts by", [REGIONAL_COUNT, REGIONAL_PERCENT], horizontal=True)
    selected = extreme_districts(district_rows, measure)
    if selected.empty:
        st.info("There are no reported increases or decreases for this measure.")
    else:
        st.altair_chart(
            district_chart(selected, measure, ".0%" if measure == REGIONAL_PERCENT else ",d", YEAR_LABELS),
            use_container_width=True,
        )
        st.caption(
            "How to read the chart: bars to the left show decreases. Bars to the right show increases. "
            "The chart shows up to five districts in each direction."
        )

    st.markdown("**District comparison**")
    search = st.text_input("Search districts", placeholder="For example, Alberni-Clayoquot")
    visible = frame[frame["District"].str.contains(search.strip(), case=False, regex=False)]
    columns = ["District", before_label, after_label, REGIONAL_COUNT, REGIONAL_PERCENT]
    st.dataframe(
        visible[columns], hide_index=True, use_container_width=True,
        column_config={
            **{column: st.column_config.NumberColumn(format="localized") for column in columns[1:-1]},
            REGIONAL_PERCENT: st.column_config.NumberColumn(format="percent"),
        },
    )
    st.caption(
        "Percentage change uses the prior-year count. A blank percentage means the prior count was zero. "
        "District not reported is included in the table and reconciliation."
    )


def show_quality(checks: list[tuple], history: list[dict]) -> None:
    st.subheader("Monthly reconciliation")
    quality = pd.DataFrame(
        checks,
        columns=["Year", "Month", "Provincial total", "District total", "Difference", "Districts"],
    )
    passed = quality["Difference"].eq(0) & quality["Districts"].gt(0)
    if passed.all():
        st.success(f"The regional counts add up to the provincial total for all {len(checks)} months.")
    else:
        st.warning(f"{int((~passed).sum())} months need review before reporting.")
    with st.expander("Reconciliation results"):
        st.dataframe(quality, hide_index=True, use_container_width=True)

    st.subheader("Source snapshots and revisions")
    st.markdown(f"[Open refresh runs and validation reports]({ACTION_RUNS})")
    if not history:
        st.info("The dashboard uses the December 6, 2026 baseline. The first refresh records its checksums.")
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
    records = snapshot["revisions"]
    if not records:
        st.write(f"{snapshot['new_records']} new records and no changes to prior published values.")
    else:
        st.write(f"{snapshot['new_records']} new records and {len(records)} revised values.")
        table = []
        for row in records:
            metric = row["metric"]
            before, after = row["before"], row["after"]
            if metric == MEDIAN:
                before = None if before is None else before / 100
                after = None if after is None else after / 100
            table.append({
                "Year": row["year"], "Month": month_name[row["month"]],
                "Geography": district_label(row["geography"]), "Measure": METRICS.get(metric, metric),
                "Previous value": display_value(before, metric), "New value": display_value(after, metric),
            })
        st.dataframe(table, hide_index=True, use_container_width=True)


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
year, month = checks[-1][:2]
st.caption(f"Data through {month_name[month]} {year} · Published snapshot {latest}")
geography = st.selectbox(
    "Geography", list(comparisons), format_func=district_label,
    help="Changes the detail views. The regional ranking covers all named districts in B.C.",
)
overview, regional, properties, quality = st.tabs([
    "Overview", "Regional change", "Property types and buyers", "Data quality"
])

with overview:
    show_series(comparisons[geography], geography, "count")
with regional:
    if geography != PROVINCE:
        show_series(comparisons[geography], geography, "count")
    show_regional(ranked_districts, comparisons[PROVINCE]["count"])
with properties:
    measures = {**METRICS, BUYER_SHARE: SHARE_LABEL}
    measures[MEDIAN] = f"{METRICS[MEDIAN]} (all market transactions)"
    metric = st.selectbox("Property or buyer measure", list(measures)[1:], format_func=measures.get)
    if metric == MEDIAN:
        st.caption(
            "This measure uses the median of declared fair market values for all market transactions. "
            "The summary cards use the last month in the shared reporting period."
        )
    show_series(comparisons[geography], geography, metric)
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
