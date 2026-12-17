"""Customers: how many come back (cohorts, order counts) and who they are (RFM segments, with a customer table).

Cohorts are rebuilt from the filtered orders, so they follow the filters. RFM segments come from the v_rfm view
(scored on each customer's whole history); the filters choose which customers are shown: those with a matching order.
"""
import dash
import dash_ag_grid as dag
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, State, callback, dcc, html

from dashboard import data
from dashboard.components import chart_card, icon, kpi_card, loading, no_data, page_header
from dashboard.theme import SEQUENTIAL, SERIES, SURFACE, mode_of, style

dash.register_page(__name__, path="/customers", name="Customers", order=2, icon="users",
                   title="Customers · Olist analytics",
                   description="Olist repeat purchases, monthly cohort retention and RFM customer segments, with a searchable table of customers.")

# From the SQL rules in v_rfm (sql/03_analysis_views.sql), most valuable first
SEGMENTS = {
    "Champions": "2+ orders, bought recently",
    "Loyal": "2+ orders, not recently",
    "New big spenders": "1 recent order, high spend",
    "New customers": "1 recent order",
    "Needs attention": "1 order, middling recency",
    "Lost big spenders": "1 old order, high spend",
    "Lost": "1 old order",
}
MAX_MONTHS = 12  # cohort columns shown: months 1-12 after the first order

layout = html.Div([
    page_header("Customers", "Do customers come back, and who are they?", "users",
                right=dmc.Text(id="cu-filter-text", size="sm", c="dimmed")),
    loading(html.Div(id="cu-kpis"), min_height=110),
    dmc.Grid([
        dmc.GridCol(chart_card(
            "Monthly cohorts: share of customers who order again", "cu-cohorts", "cu-cohorts-insight", height=430,
            csv_id="cu-cohorts-csv",
            note="Each row is the month of a customer's first matching order; each column, months after it. "
                 "The first month (100%) is left out so the small numbers are visible.",
        ), span=12),
        dmc.GridCol(chart_card("Orders per customer", "cu-repeat", "cu-repeat-insight", height=300),
                    span={"base": 12, "lg": 5}),
        dmc.GridCol(chart_card(
            "RFM segments", "cu-rfm", "cu-rfm-insight", height=300,
            note="Recency, frequency and monetary scores (1-5) from the v_rfm SQL view. Click a segment to list "
                 "its customers below.",
        ), span={"base": 12, "lg": 7}),
        dmc.GridCol(dmc.Card([
            dmc.Group([
                dmc.Text(id="cu-table-title", fw=650),
                dmc.Text(id="cu-table-caption", size="sm", c="dimmed"),
            ], justify="space-between"),
            dag.AgGrid(
                id="cu-table", className="gruv-grid", style={"height": 380, "marginTop": 12},
                columnDefs=[
                    {"field": "customer", "headerName": "Customer #", "cellClass": "num", "maxWidth": 140},
                    {"field": "segment", "headerName": "Segment", "minWidth": 170},
                    {"field": "rfm_code", "headerName": "R F M", "cellClass": "num", "maxWidth": 110},
                    {"field": "frequency", "headerName": "Orders", "type": "rightAligned", "cellClass": "num",
                     "maxWidth": 110},
                    {"field": "monetary", "headerName": "Spend (R$)", "type": "rightAligned", "cellClass": "num",
                     "valueFormatter": {"function": "d3.format(',.2f')(params.value)"}},
                    {"field": "first_purchase", "headerName": "First order"},
                    {"field": "last_purchase", "headerName": "Last order"},
                    {"field": "recency_days", "headerName": "Days since last", "minWidth": 150, "type": "rightAligned",
                     "cellClass": "num"},
                ],
                defaultColDef={"sortable": True, "filter": True, "resizable": True, "flex": 1, "minWidth": 100},
                dashGridOptions={"pagination": True, "paginationPageSize": 50, "animateRows": True},
                csvExportParams={"fileName": "olist_customers.csv"},
            ),
            dmc.Group([
                dmc.Text("Customer numbers are anonymous keys made by the export, not Olist IDs.", size="xs",
                         c="dimmed"),
                dmc.Button("Download table", id="cu-table-csv", leftSection=icon("download", 14), size="xs",
                           variant="subtle", color="gray"),
            ], justify="space-between", mt="xs"),
        ], className="card-hover fade-in"), span=12),
    ], gap="lg", mt="lg"),
    dcc.Store(id="cu-segment"),
])


def cohorts(df: pd.DataFrame) -> pd.DataFrame:
    """Retention table: rows = first-order month, columns = months since then, values = % of the cohort active."""
    first = df.groupby("customer_key")["purchase_month"].transform("min")
    k = (df["purchase_month"].dt.year - first.dt.year) * 12 + (df["purchase_month"].dt.month - first.dt.month)
    active = (pd.DataFrame({"cohort": first, "k": k, "customer": df["customer_key"]})
              .groupby(["cohort", "k"])["customer"].nunique().unstack(fill_value=0))
    return 100 * active.div(active[0], axis=0)


def customers_in(f) -> pd.DataFrame:
    """RFM rows for customers with at least one order matching the filters."""
    keys = data.filter_orders(f)["customer_key"].unique()
    rfm = data.load("rfm")
    return rfm[rfm["customer_key"].isin(keys)]


@callback(Output("cu-kpis", "children"), Output("cu-filter-text", "children"), Input("filters", "data"))
def kpis(f):
    df = data.filter_orders(f)
    if df.empty:
        return dmc.Alert("No orders match these filters.", color="yellow", icon=icon("filter-off")), data.describe_filters(f)
    per_customer = df.groupby("customer_key").agg(orders=("revenue", "size"), revenue=("revenue", "sum"))
    n = len(per_customer)
    repeat = 100 * (per_customer["orders"] > 1).mean()
    cards = [
        kpi_card("Customers", n, f"{n:,}", "int", "users", delta_label="with a matching order"),
        kpi_card("Repeat customers", repeat, f"{repeat:.1f}%", "pct", "repeat", delta_label="2+ orders in the period"),
        kpi_card("Orders per customer", per_customer["orders"].mean(), f"{per_customer['orders'].mean():.2f}",
                 "dec2", "shopping-cart", delta_label="average"),
        kpi_card("Revenue per customer", per_customer["revenue"].mean(), f"R$ {per_customer['revenue'].mean():,.0f}",
                 "brl", "currency-real", delta_label="average"),
    ]
    return dmc.SimpleGrid(cards, cols={"base": 2, "md": 4}, spacing="md"), data.describe_filters(f)


@callback(Output("cu-cohorts", "figure"), Output("cu-cohorts-insight", "children"),
          Input("filters", "data"), Input("theme-toggle", "computedColorScheme"))
def cohort_heatmap(f, scheme):
    mode = mode_of(scheme)
    df = data.filter_orders(f)
    if df.empty:
        return no_data(go.Figure(), scheme), "No orders match these filters."
    table = cohorts(df)
    cols = [c for c in table.columns if 1 <= c <= MAX_MONTHS]
    if not cols:
        return no_data(go.Figure(), scheme, "Pick a longer period to see customers come back."), ""
    z = table[cols].copy()
    # Months that haven't happened yet for a cohort are blank, not 0%
    last_month = df["purchase_month"].max()
    for cohort in z.index:
        months_seen = (last_month.year - cohort.year) * 12 + (last_month.month - cohort.month)
        z.loc[cohort, [c for c in cols if c > months_seen]] = np.nan
    text = z.map(lambda v: "" if pd.isna(v) else f"{v:.1f}")
    fig = go.Figure(go.Heatmap(
        z=z.values, x=[f"+{c}" for c in cols], y=[f"{c:%b %Y}" for c in z.index], xgap=2, ygap=2,
        text=text.values, texttemplate="%{text}", textfont=dict(size=10),
        colorscale=[[i / 3, c] for i, c in enumerate(SEQUENTIAL[mode])], zmin=0, showscale=False,
        hovertemplate="First order %{y}<br>%{x} months: %{z:.2f}% ordered again<extra></extra>",
    ))
    fig.update_layout(yaxis=dict(autorange="reversed", showgrid=False, title=None),
                      xaxis=dict(showgrid=False, side="top", title=None))
    month1 = z[1].mean() if 1 in z.columns else 0  # z is blank where the month hasn't happened yet
    any_return = 100 * (df.groupby("customer_key")["purchase_month"].nunique() > 1).mean()
    insight = ["On average ", html.Strong(f"{month1:.2f}%"), " of a cohort orders again the next month, and only ",
               html.Strong(f"{any_return:.1f}%"), " of customers order in more than one month."]
    return style(fig, scheme), insight


@callback(Output("cu-cohorts-csv-file", "data"), Input("cu-cohorts-csv", "n_clicks"), State("filters", "data"),
          prevent_initial_call=True)
def cohort_csv(_, f):
    table = cohorts(data.filter_orders(f)).round(2)
    table.index = table.index.strftime("%Y-%m")
    table.columns = [f"month_{c}" for c in table.columns]
    return dcc.send_data_frame(table.to_csv, "olist_cohorts.csv", index_label="first_order_month")


@callback(Output("cu-repeat", "figure"), Output("cu-repeat-insight", "children"),
          Input("filters", "data"), Input("theme-toggle", "computedColorScheme"))
def repeat_bars(f, scheme):
    mode = mode_of(scheme)
    df = data.filter_orders(f)
    if df.empty:
        return no_data(go.Figure(), scheme), "No orders match these filters."
    n_orders = df.groupby("customer_key").size()
    buckets = pd.cut(n_orders, [0, 1, 2, 3, np.inf], labels=["1 order", "2 orders", "3 orders", "4+ orders"])
    counts = buckets.value_counts().reindex(["1 order", "2 orders", "3 orders", "4+ orders"])
    share = 100 * counts / counts.sum()
    fig = go.Figure(go.Bar(
        x=counts.index, y=share.values, marker=dict(color=SERIES[mode][0], cornerradius=4),
        text=[f"{s:.1f}%" if s >= 0.1 else f"{s:.2f}%" for s in share], textposition="outside", cliponaxis=False,
        textfont=dict(color=SURFACE[mode]["muted"]), customdata=counts.values,
        hovertemplate="%{x}: %{customdata:,} customers (%{y:.2f}%)<extra></extra>",
    ))
    fig.update_layout(yaxis=dict(type="log", dtick=1, title="% of customers (log scale)", ticksuffix="%"),
                      bargap=0.4)
    repeat_revenue = 100 * df[df["customer_key"].isin(n_orders[n_orders > 1].index)]["revenue"].sum() / df["revenue"].sum()
    insight = [html.Strong(f"{share.iloc[0]:.1f}%"), " of customers ordered once. Repeat customers bring ",
               html.Strong(f"{repeat_revenue:.1f}%"), " of revenue."]
    return style(fig, scheme), insight


@callback(Output("cu-rfm", "figure"), Output("cu-rfm-insight", "children"),
          Input("filters", "data"), Input("cu-segment", "data"), Input("theme-toggle", "computedColorScheme"))
def rfm_treemap(f, selected, scheme):
    mode = mode_of(scheme)
    rfm = customers_in(f)
    if rfm.empty:
        return no_data(go.Figure(), scheme), "No orders match these filters."
    seg = (rfm.groupby("segment").agg(customers=("customer_key", "size"), spend=("monetary", "mean"))
              .reindex(list(SEGMENTS)).dropna())
    share = 100 * seg["customers"] / seg["customers"].sum()
    # One hue for a magnitude (average spend): 4 steps of the sequential ramp, not 7 different hues. In light mode
    # the ramp runs light -> dark, in dark mode dark -> light; tiles at the pale end get dark text, the others light.
    step = pd.qcut(seg["spend"].rank(method="first"), 4, labels=False) if len(seg) >= 4 else pd.Series(3, seg.index)
    ramp = SEQUENTIAL[mode]
    pale = {0, 1} if mode == "light" else {2, 3}
    fig = go.Figure(go.Treemap(
        labels=seg.index, parents=[""] * len(seg), values=seg["customers"],
        customdata=np.column_stack([share, seg["spend"], [SEGMENTS[s] for s in seg.index]]),
        texttemplate="<b>%{label}</b><br>%{customdata[0]:.1f}% · R$ %{customdata[1]:,.0f}",
        hovertemplate="<b>%{label}</b><br>%{customdata[2]}<br>%{value:,} customers (%{customdata[0]:.1f}%)"
                      "<br>Average spend R$ %{customdata[1]:,.0f}<extra></extra>",
        marker=dict(colors=[ramp[i] for i in step],
                    line=dict(width=[4 if s == selected else 2 for s in seg.index],
                              color=[SURFACE[mode]["accent"] if s == selected else SURFACE[mode]["card"]
                                     for s in seg.index]),
                    cornerradius=6),
        insidetextfont=dict(size=13, color=["#282828" if i in pale else "#fbf1c7" for i in step]),
        tiling=dict(pad=2), sort=False, root=dict(color="rgba(0,0,0,0)"), pathbar=dict(visible=False),
    ))
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0))
    big = seg.loc[[s for s in ("Lost big spenders", "New big spenders") if s in seg.index], "customers"].sum()
    loyal = seg.loc[[s for s in ("Champions", "Loyal") if s in seg.index], "customers"].sum()
    insight = ["Only ", html.Strong(f"{100 * loyal / seg['customers'].sum():.1f}%"), " have 2+ orders; ",
               html.Strong(f"{100 * big / seg['customers'].sum():.0f}%"), " are one-time big spenders worth winning back."]
    return style(fig, scheme, animate=False), insight


@callback(Output("cu-segment", "data"), Input("cu-rfm", "clickData"), State("cu-segment", "data"),
          prevent_initial_call=True)
def pick_segment(click, current):
    if not click:
        return dash.no_update
    label = click["points"][0].get("label")
    return None if label == current else label  # a second click on the same segment clears it


@callback(Output("cu-table", "rowData"), Output("cu-table-title", "children"), Output("cu-table-caption", "children"),
          Input("filters", "data"), Input("cu-segment", "data"))
def customer_table(f, segment):
    rfm = customers_in(f)
    if segment:
        rfm = rfm[rfm["segment"] == segment]
    top = rfm.sort_values("monetary", ascending=False).head(1000)
    rows = top.assign(customer=top["customer_key"],
                      first_purchase=top["first_purchase"].astype(str), last_purchase=top["last_purchase"].astype(str))
    title = f"{segment} customers" if segment else "Top customers by spend"
    caption = (f"{len(rfm):,} customers{' in this segment' if segment else ''}"
               f"{'; showing the top 1,000' if len(rfm) > 1000 else ''}. Click a segment above to filter.")
    cols = ["customer", "segment", "rfm_code", "frequency", "monetary", "first_purchase", "last_purchase",
            "recency_days"]
    return rows[cols].to_dict("records"), title, caption


@callback(Output("cu-table", "exportDataAsCsv"), Input("cu-table-csv", "n_clicks"), prevent_initial_call=True)
def table_csv(_):
    return True
