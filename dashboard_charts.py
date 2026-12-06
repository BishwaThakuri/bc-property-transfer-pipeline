from calendar import month_abbr

import altair as alt
import pandas as pd


def comparison_chart(
    months: pd.DataFrame,
    years: list[str],
    title: str,
    formatted: pd.DataFrame,
    axis_format: str,
) -> alt.Chart:
    """Plot monthly values with direct year labels and the comparison in each tooltip."""
    points = months[years].copy()
    points["Month"] = [month_abbr[int(month)] for month in points.index]
    tips = formatted.copy()
    tips.insert(0, "Month", points["Month"])
    tooltip_columns = list(tips.columns)
    tips = tips.rename(columns={year: f"{year} tooltip" for year in years})
    points = points.join(tips.drop(columns="Month"))
    columns = [f"{column} tooltip" if column in years else column for column in tooltip_columns]
    long = points.melt(id_vars=columns, value_vars=years, var_name="Year", value_name="Value")
    long["Segment"] = long.groupby("Year", sort=False)["Value"].transform(lambda values: values.isna().cumsum())
    month_order = points["Month"].tolist()
    colors = alt.Scale(domain=years, range=["#516C91", "#087A67"])
    base = alt.Chart(long).encode(
        x=alt.X("Month:O", sort=month_order, axis=alt.Axis(title="Registration month", labelAngle=0)),
        y=alt.Y("Value:Q", axis=alt.Axis(title=title, format=axis_format)),
        color=alt.Color("Year:N", scale=colors, legend=None),
    )
    tooltip = [alt.Tooltip(f"{column}:N", title=label) for column, label in zip(columns, tooltip_columns)]
    lines = base.mark_line(point=True).encode(
        strokeDash=alt.StrokeDash(
            "Year:N", scale=alt.Scale(domain=years, range=[[6, 4], [1, 0]]), legend=None
        ),
        tooltip=tooltip,
        detail="Segment:N",
    )
    endpoints = long.dropna(subset=["Value"]).groupby("Year", sort=False).tail(1)
    label_offset = alt.ExprRef(expr=f"datum.Year === '{years[0]}' ? 11 : -11")
    labels = alt.Chart(endpoints).mark_text(align="right", dx=-5, dy=label_offset).encode(
        x=alt.X("Month:O", sort=month_order),
        y="Value:Q",
        text="Year:N",
        color=alt.Color("Year:N", scale=colors, legend=None),
    )
    return (lines + labels).properties(height=320)


def extreme_districts(frame: pd.DataFrame, measure: str) -> pd.DataFrame:
    decreases = frame.loc[frame[measure] < 0].nsmallest(5, measure)
    increases = frame.loc[frame[measure] > 0].nlargest(5, measure)
    return pd.concat([decreases, increases]).sort_values(measure)


def district_chart(frame: pd.DataFrame, measure: str, axis_format: str, years: list[str]) -> alt.Chart:
    x = alt.X(field=measure, type="quantitative", axis=alt.Axis(title=measure, format=axis_format))
    y = alt.Y("District:N", sort=frame["District"].tolist(), title=None)
    bars = alt.Chart(frame).mark_bar().encode(
        x=x,
        y=y,
        color=alt.condition(
            alt.datum[measure] < 0, alt.value("#516C91"), alt.value("#087A67")
        ),
        tooltip=[
            alt.Tooltip("District:N"),
            *[alt.Tooltip(f"{year} registrations:Q", format=",d") for year in years],
            alt.Tooltip("Change in registrations:Q", format="+,d"),
            alt.Tooltip("Change (%):Q", format="+.1%"),
        ],
    )
    return bars.properties(height=max(150, len(frame) * 31))
