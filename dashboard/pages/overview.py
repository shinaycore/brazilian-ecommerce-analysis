"""Overview: KPIs with month-over-month change, the monthly trend with event markers, top categories, and when people
order. Everything follows the global filters."""
import dash
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, State, callback, dcc, html

from dashboard import data
from dashboard.components import chart_card, icon, kpi_card, loading, page_header
from dashboard.theme import BAD, SEQUENTIAL, SERIES, SURFACE, alpha, mode_of, style

dash.register_page(__name__, path="/overview", name="Overview", order=1, icon="chart-line",
                   title="Overview · Olist analytics",
                   description="Olist revenue, orders and average order value by month, the top product categories and when customers shop.")

METRICS = {"revenue": "Revenue (R$)", "orders": "Orders", "aov": "Average order value (R$)"}

layout = html.Div([
    page_header("Overview", "Sales, orders and customers for the selected filters", "chart-line",
                right=dmc.Text(id="ov-filter-text", size="sm", c="dimmed")),
    loading(html.Div(id="ov-kpis"), min_height=150),
    dmc.Grid([
        dmc.GridCol(chart_card(
            "Monthly trend", "ov-trend", "ov-trend-insight", height=360, csv_id="ov-trend-csv",
            controls=dmc.SegmentedControl(id="ov-metric", value="revenue", size="xs",
                                          data=[{"value": k, "label": v.split(" (")[0]} for k, v in METRICS.items()]),
        ), span=12),
        dmc.GridCol(chart_card("Top categories by revenue", "ov-categories", "ov-categories-insight", height=380),
                    span={"base": 12, "lg": 6}),
        dmc.GridCol(chart_card("When customers order", "ov-heatmap", "ov-heatmap-insight", height=380,
                               note="Orders by weekday and hour of purchase (Brasília time)."),
                    span={"base": 12, "lg": 6}),
    ], gap="lg", mt="lg"),
])


def monthly(df: pd.DataFrame) -> pd.DataFrame:
    m = df.groupby("purchase_month").agg(revenue=("revenue", "sum"), orders=("revenue", "size"),
                                         customers=("customer_key", "nunique"))
    m["aov"] = m["revenue"] / m["orders"]
    return m


@callback(Output("ov-kpis", "children"), Output("ov-filter-text", "children"), Input("filters", "data"))
def kpis(f):
    df = data.filter_orders(f)
    start, end = data.month_bounds(f)
    all_months = monthly(data.filter_orders(f, use_dates=False))  # same states/categories, every month
    last, prev = end, end - pd.DateOffset(months=1)

    def mom(col):
        if last in all_months.index and prev in all_months.index and all_months.loc[prev, col]:
            return 100 * (all_months.loc[last, col] / all_months.loc[prev, col] - 1)
        return None

    def rate_change(series_fn):
        a, b = series_fn(last), series_fn(prev)
        return None if a is None or b is None else (a - b)

    month_df = lambda m: data.filter_orders({**(f or data.DEFAULT_FILTERS), "start": f"{m:%Y-%m}", "end": f"{m:%Y-%m}"})
    review = lambda m: (lambda d: d["review_score"].mean() if len(d) else None)(month_df(m))
    on_time = lambda m: (lambda d: 100 * (1 - d["is_late"].mean()) if len(d) else None)(month_df(m))
    mom_label = f"{last:%b %Y} vs {prev:%b %Y}"

    if df.empty:
        return dmc.Alert("No orders match these filters.", color="yellow", icon=icon("filter-off")), data.describe_filters(f)
    revenue, n = df["revenue"].sum(), len(df)
    review_delta, on_time_delta = rate_change(review), rate_change(on_time)
    cards = [
        kpi_card("Revenue", revenue, f"R$ {revenue / 1e6:.2f}M" if revenue >= 1e6 else f"R$ {revenue / 1e3:.1f}k",
                 "brl", "currency-real", mom("revenue"), mom_label),
        kpi_card("Orders", n, f"{n:,}", "int", "package", mom("orders"), mom_label),
        kpi_card("Avg order value", revenue / n, f"R$ {revenue / n:,.0f}", "brl", "receipt", mom("aov"), mom_label),
        kpi_card("Customers", df["customer_key"].nunique(), f"{df['customer_key'].nunique():,}", "int", "users",
                 mom("customers"), mom_label),
        kpi_card("Average review", df["review_score"].mean(), f"{df['review_score'].mean():.2f}", "dec2", "star",
                 review_delta, mom_label if review_delta is not None else "out of 5", delta_fmt="{:+.2f}★"),
        kpi_card("Delivered on time", 100 * (1 - df["is_late"].mean()), f"{100 * (1 - df['is_late'].mean()):.1f}%",
                 "pct", "clock-check", on_time_delta,
                 mom_label if on_time_delta is not None else "of delivered orders", delta_fmt="{:+.1f} pts"),
    ]
    grid = dmc.SimpleGrid(cards, cols={"base": 2, "md": 3, "xl": 6}, spacing="md")
    if end == data.WINDOW_END:
        # The data ends in early September 2018: orders placed late in August were often still in transit, so they
        # are missing from "delivered orders". Far-away states are hit hardest (longer deliveries).
        grid = html.Div([grid, dmc.Text(
            [icon("alert-triangle", 13), " August 2018 is incomplete: orders placed late in the month were often "
             "still in transit when the data ends, so month-over-month changes for August understate it, most of "
             "all for distant states."], size="xs", c="dimmed", mt="xs")])
    return grid, data.describe_filters(f)


@callback(Output("ov-trend", "figure"), Output("ov-trend-insight", "children"),
          Input("filters", "data"), Input("ov-metric", "value"), Input("theme-toggle", "computedColorScheme"))
def trend(f, metric, scheme):
    mode = mode_of(scheme)
    m = monthly(data.filter_orders(f))
    fig = go.Figure()
    if m.empty:
        return style(fig, scheme), "No orders match these filters."
    y = m[metric]
    fig.add_trace(go.Scatter(
        x=m.index, y=y, mode="lines+markers", line=dict(color=SERIES[mode][0], width=2.5),
        marker=dict(size=7, color=SERIES[mode][0], line=dict(width=2, color=SURFACE[mode]["card"])),
        fill="tozeroy", fillcolor=alpha(SERIES[mode][0], 0.12), name=METRICS[metric],
        hovertemplate="%{x|%b %Y}<br>" + METRICS[metric] + ": %{y:,.0f}<extra></extra>",
    ))
    # Events found in the notebooks, shown only if they fall inside the selected period
    if pd.Timestamp("2017-11-01") in m.index:
        fig.add_annotation(x=pd.Timestamp("2017-11-01"), y=y.loc[pd.Timestamp("2017-11-01")], text="Black Friday",
                           showarrow=True, arrowhead=0, ax=0, ay=-34, font=dict(size=11, color=SURFACE[mode]["muted"]),
                           arrowcolor=SURFACE[mode]["muted"])
    if pd.Timestamp("2018-02-01") in m.index or pd.Timestamp("2018-03-01") in m.index:
        fig.add_vrect(x0="2018-01-17", x1="2018-03-15", fillcolor=BAD[mode], opacity=0.08, line_width=0,
                      annotation_text="delivery crisis", annotation_position="top left",
                      annotation_font=dict(size=11, color=BAD[mode]))
    fig.update_layout(showlegend=False, hovermode="x unified", yaxis=dict(title=None, rangemode="tozero"),
                      xaxis=dict(rangeslider=dict(visible=True, thickness=0.07, bgcolor=SURFACE[mode]["card_2"]),
                                 tickformat="%b\n%Y"))
    peak = y.idxmax()
    first3, last3 = y.head(3).mean(), y.tail(3).mean()
    unit = "R$ " if metric != "orders" else ""
    insight = [f"Peak: ", html.Strong(f"{peak:%b %Y} ({unit}{y.max():,.0f})"), ". "]
    if len(y) >= 6:
        insight += ["Last 3 months vs first 3: ", html.Strong(f"{100 * (last3 / first3 - 1):+.0f}%"), "."]
    # uirevision: keep the user's slider window when only the theme or metric changes; reset it when filters change
    fig.update_layout(uirevision=str(f))
    return style(fig, scheme, animate=False), insight


@callback(Output("ov-trend-csv-file", "data"), Input("ov-trend-csv", "n_clicks"), State("filters", "data"),
          prevent_initial_call=True)
def trend_csv(_, f):
    m = monthly(data.filter_orders(f)).round(2)
    m.index = m.index.strftime("%Y-%m")
    return dcc.send_data_frame(m.to_csv, "olist_monthly.csv", index_label="month")


@callback(Output("ov-categories", "figure"), Output("ov-categories-insight", "children"),
          Input("filters", "data"), Input("theme-toggle", "computedColorScheme"))
def categories(f, scheme):
    mode = mode_of(scheme)
    df = data.filter_orders(f)
    rev = df.groupby("main_category", observed=True)["revenue"].sum().sort_values(ascending=False)
    fig = go.Figure()
    if rev.empty:
        return style(fig, scheme), "No orders match these filters."
    share = 100 * rev / rev.sum()
    top = rev.head(10)[::-1]
    fig.add_trace(go.Bar(
        x=top.values, y=[c.replace("_", " ") for c in top.index], orientation="h",
        marker=dict(color=SERIES[mode][0], cornerradius=4),
        text=[f"{s:.1f}%" for s in share.head(10)[::-1]], textposition="outside", cliponaxis=False,
        textfont=dict(color=SURFACE[mode]["muted"], size=11),
        hovertemplate="%{y}<br>R$ %{x:,.0f}<extra></extra>",
    ))
    fig.update_layout(xaxis=dict(showticklabels=False, showgrid=False), yaxis=dict(showgrid=False),
                      margin=dict(r=48), bargap=0.35)
    top3 = share.head(3).sum()
    n80 = int((share.cumsum() < 80).sum() + 1)
    insight = ["Top 3 categories: ", html.Strong(f"{top3:.0f}% of revenue"), "; ",
               html.Strong(f"{n80} of {len(rev)}"), " categories make 80%."]
    return style(fig, scheme), insight


@callback(Output("ov-heatmap", "figure"), Output("ov-heatmap-insight", "children"),
          Input("filters", "data"), Input("theme-toggle", "computedColorScheme"))
def heatmap(f, scheme):
    mode = mode_of(scheme)
    df = data.filter_orders(f)
    fig = go.Figure()
    if df.empty:
        return style(fig, scheme), "No orders match these filters."
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    grid = (pd.crosstab(df["purchase_ts"].dt.day_of_week, df["purchase_ts"].dt.hour)
              .reindex(index=range(7), columns=range(24), fill_value=0))
    share = 100 * grid / grid.values.sum()
    fig.add_trace(go.Heatmap(
        z=share.values, x=[f"{h:02d}" for h in range(24)], y=days, xgap=2, ygap=2,
        colorscale=[[i / 3, c] for i, c in enumerate(SEQUENTIAL[mode])], showscale=False,
        hovertemplate="%{y} %{x}:00<br>%{z:.2f}% of orders<extra></extra>",
    ))
    fig.update_layout(yaxis=dict(autorange="reversed", showgrid=False), xaxis=dict(showgrid=False, dtick=3))
    busiest = np.unravel_index(np.argmax(grid.values), grid.shape)
    by_day = grid.sum(axis=1)
    insight = ["Busiest hour: ", html.Strong(f"{days[busiest[0]]} {busiest[1]:02d}:00"), "; quietest day: ",
               html.Strong(days[int(by_day.idxmin())]), f" ({100 * by_day.min() / by_day.sum():.0f}% of orders)."]
    return style(fig, scheme), insight

