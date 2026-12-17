"""Geography: where customers are, how that changes month by month, and how far parcels travel.

The map always shows every state (the state filter would otherwise blank it); clicking a state adds it to the sidebar
filter, which the rest of the dashboard follows. Date and category filters apply as usual.
"""
import dash
import dash_ag_grid as dag
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, State, callback, html

from dashboard import data
from dashboard.components import (GRAPH_CONFIG, EMPTY_FIGURE, chart_card, csv_button, icon, loading, no_data,
                                  page_header)
from dashboard.theme import SEQUENTIAL, SERIES, SURFACE, alpha, mode_of, style

dash.register_page(__name__, path="/geography", name="Geography", order=4, icon="map-2",
                   title="Geography · Olist analytics",
                   description="Olist orders, revenue and delivery by Brazilian state on an animated map, and where sellers ship from.")

METRICS = {  # key: (label, format for hover, minimum orders for the value to be shown)
    "orders": ("Orders", "{:,.0f}", 1),
    "revenue": ("Revenue (R$)", "R$ {:,.0f}", 1),
    "late": ("Late deliveries (%)", "{:.1f}%", 20),
    "review": ("Average review", "{:.2f}", 20),
}
LOG_METRICS = {"orders", "revenue"}  # counts span 40 to 40,000: coloured on a log scale, or SP washes out the rest
TOP_ROUTES = 12

layout = html.Div([
    page_header("Geography", "Where customers are, and how far their parcels travel", "map-2",
                right=dmc.Text(id="geo-filter-text", size="sm", c="dimmed")),
    dmc.Grid([
        dmc.GridCol(dmc.Card([
            dmc.Group([
                dmc.Text("Customers by state", fw=650),
                dmc.Group([
                    dmc.SegmentedControl(id="geo-metric", value="orders", size="xs",
                                         data=[{"value": k, "label": v[0].split(" (")[0]} for k, v in METRICS.items()]),
                    dmc.SegmentedControl(id="geo-mode", value="total", size="xs",
                                         data=[{"value": "total", "label": "Whole period"},
                                               {"value": "monthly", "label": "Month by month"}]),
                    csv_button("geo-map", "olist_states_map"),
                ], gap="xs"),
            ], justify="space-between"),
            loading([
                dmc.Text(id="geo-map-insight", size="sm", c="dimmed", mt=2),
                dash.dcc.Graph(id="geo-map", figure=EMPTY_FIGURE, config=GRAPH_CONFIG, style={"height": 560}),
            ]),
            dmc.Text([icon("hand-click", 13, style={"verticalAlign": "-2px"}),
                      " Click a state to add it to the filters (click again to remove it). Orders and revenue are "
                      "coloured on a log scale; states with too few orders for a rate are left grey."],
                     size="xs", c="dimmed", mt="xs"),
        ], className="card-hover fade-in"), span={"base": 12, "xl": 7}),
        dmc.GridCol(chart_card(
            "Top seller → customer routes between states", "geo-flows", "geo-flows-insight", height=560,
            note="Lines join state centres (the average customer location); width = orders. Routes within a state "
                 "are not drawn.",
        ), span={"base": 12, "xl": 5}),
        dmc.GridCol(dmc.Card([
            dmc.Group([dmc.Text("States", fw=650), dmc.Text(id="geo-table-caption", size="sm", c="dimmed")],
                      justify="space-between"),
            dag.AgGrid(
                id="geo-table", className="gruv-grid", style={"height": 420, "marginTop": 12},
                columnDefs=[
                    {"field": "state", "headerName": "State", "maxWidth": 90, "pinned": "left"},
                    {"field": "name", "headerName": "Name", "minWidth": 160},
                    {"field": "orders", "headerName": "Orders", "type": "rightAligned", "cellClass": "num",
                     "valueFormatter": {"function": "d3.format(',')(params.value)"}},
                    {"field": "revenue", "headerName": "Revenue (R$)", "type": "rightAligned", "cellClass": "num",
                     "valueFormatter": {"function": "d3.format(',.0f')(params.value)"}, "sort": "desc"},
                    {"field": "aov", "headerName": "Per order (R$)", "type": "rightAligned", "cellClass": "num",
                     "valueFormatter": {"function": "d3.format(',.0f')(params.value)"}},
                    {"field": "freight_ratio", "headerName": "Freight / price", "type": "rightAligned",
                     "cellClass": "num", "valueFormatter": {"function": "d3.format('.0%')(params.value)"}},
                    {"field": "delivery_days", "headerName": "Delivery days", "type": "rightAligned",
                     "cellClass": "num", "valueFormatter": {"function": "d3.format('.1f')(params.value)"}},
                    {"field": "late", "headerName": "Late", "type": "rightAligned", "cellClass": "num",
                     "valueFormatter": {"function": "d3.format('.1%')(params.value)"}},
                    {"field": "review", "headerName": "Avg review", "type": "rightAligned", "cellClass": "num",
                     "valueFormatter": {"function": "d3.format('.2f')(params.value)"}},
                ],
                defaultColDef={"sortable": True, "resizable": True, "flex": 1, "minWidth": 110},
                dashGridOptions={"animateRows": True},
            ),
        ], className="card-hover fade-in"), span=12),
    ], gap="lg"),
])


def by_state(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("customer_state", observed=True).agg(
        orders=("revenue", "size"), revenue=("revenue", "sum"), late=("is_late", "mean"),
        review=("review_score", "mean"), delivery_days=("delivery_days", "mean"),
        freight=("freight", "sum"))
    g["aov"] = g["revenue"] / g["orders"]
    g["freight_ratio"] = g["freight"] / g["revenue"]
    g.index = g.index.astype(str)
    return g


def metric_values(g: pd.DataFrame, metric: str) -> pd.Series:
    v = g[metric] * (100 if metric == "late" else 1)
    return v.where(g["orders"] >= METRICS[metric][2])  # too few orders for a rate -> blank (grey)


def to_z(values: pd.Series, metric: str) -> pd.Series:
    """The number that sets the colour: log10 for counts, the value itself for rates."""
    return np.log10(values.clip(lower=1)) if metric in LOG_METRICS else values


def colorbar_ticks(zrange, metric: str) -> dict:
    """For log-coloured counts, label the colour bar with real numbers (10, 100, 1k ...)."""
    if metric not in LOG_METRICS:
        return {}
    powers = [p for p in range(0, 9) if zrange[0] - 0.01 <= p <= zrange[1] + 0.01]
    names = {0: "1", 1: "10", 2: "100", 3: "1k", 4: "10k", 5: "100k", 6: "1M", 7: "10M", 8: "100M"}
    return dict(tickvals=powers, ticktext=[names[p] for p in powers])


def base_layer(mode: str) -> go.Choropleth:
    """Every state in a neutral fill, drawn under the data so blank states still show their borders."""
    geo = data.brazil_states()
    ids = [f["id"] for f in geo["features"]]
    return go.Choropleth(
        geojson=geo, locations=ids, z=[0] * len(ids), showscale=False, hoverinfo="skip",
        colorscale=[[0, SURFACE[mode]["card_2"]], [1, SURFACE[mode]["card_2"]]],
        marker_line=dict(color=SURFACE[mode]["border"], width=0.6),
    )


def data_layer(values: pd.Series, g: pd.DataFrame, metric: str, mode: str, zrange, selected: list,
               with_borders: bool = True) -> go.Choropleth:
    """with_borders=False for animation frames: a frame only updates what it contains, so the borders (79 KB) are
    sent once with the first trace instead of once per month."""
    label, fmt, _ = METRICS[metric]
    names = data.state_names()
    hover = [f"<b>{names.get(s, s)} ({s})</b><br>{label}: " + ("–" if pd.isna(v) else fmt.format(v)) +
             f"<br>{g.loc[s, 'orders']:,} orders" for s, v in values.items()]
    ramp = SEQUENTIAL[mode]
    return go.Choropleth(
        geojson=data.brazil_states() if with_borders else None, locations=values.index,
        z=to_z(values, metric).values, zmin=zrange[0], zmax=zrange[1], customdata=values.values,
        colorscale=[[i / 3, c] for i, c in enumerate(ramp)], text=hover, hovertemplate="%{text}<extra></extra>",
        marker_line=dict(color=[SURFACE[mode]["accent"] if s in selected else SURFACE[mode]["card"] for s in values.index],
                         width=[3 if s in selected else 0.8 for s in values.index]),
        colorbar=dict(thickness=10, len=0.55, x=0.98, y=0.5, outlinewidth=0, title=dict(text=label, side="right"),
                      tickfont=dict(color=SURFACE[mode]["muted"], size=11),
                      **colorbar_ticks(zrange, metric)),
    )


def geo_layout(fig: go.Figure, mode: str) -> None:
    fig.update_geos(fitbounds="locations", visible=False, bgcolor="rgba(0,0,0,0)", projection_type="mercator")
    fig.update_layout(margin=dict(l=0, r=0, t=0, b=0), dragmode=False)


@callback(Output("geo-map", "figure"), Output("geo-map-insight", "children"), Output("geo-filter-text", "children"),
          Input("filters", "data"), Input("geo-metric", "value"), Input("geo-mode", "value"),
          Input("theme-toggle", "computedColorScheme"))
def state_map(f, metric, map_mode, scheme):
    mode = mode_of(scheme)
    f = f or data.DEFAULT_FILTERS
    selected = f.get("states", [])
    df = data.filter_orders({**f, "states": []})  # the map always shows every state
    text = data.describe_filters(f)
    if df.empty:
        return no_data(go.Figure(), scheme), "No orders match these filters.", text
    g = by_state(df)
    values = metric_values(g, metric)
    label, fmt, _ = METRICS[metric]
    fig = go.Figure([base_layer(mode)])

    if map_mode == "total":
        z = to_z(values, metric).dropna()
        fig.add_trace(data_layer(values, g, metric, mode, (z.min(), z.max()), selected))
    else:
        months = sorted(df["purchase_month"].unique())
        per_month = {m: by_state(df[df["purchase_month"] == m]) for m in months}
        frame_values = {m: metric_values(gm, metric) for m, gm in per_month.items()}
        # One colour range for every frame, so a colour means the same thing in every month
        everything = to_z(pd.concat(frame_values.values()), metric).dropna()
        zrange = (everything.min(), everything.max())
        first = months[0]
        fig.add_trace(data_layer(frame_values[first], per_month[first], metric, mode, zrange, selected))
        fig.frames = [go.Frame(data=[data_layer(frame_values[m], per_month[m], metric, mode, zrange, selected,
                                                with_borders=False)],
                               traces=[1], name=f"{pd.Timestamp(m):%b %Y}") for m in months]
        s = SURFACE[mode]
        fig.update_layout(
            updatemenus=[dict(
                type="buttons", direction="left", x=0, y=0, xanchor="left", yanchor="top", pad=dict(t=8, r=8),
                bgcolor=s["card_2"], bordercolor=s["border"], font=dict(color=s["text"], size=12), showactive=False,
                buttons=[
                    dict(label="▶ Play", method="animate",
                         args=[None, dict(frame=dict(duration=700, redraw=True), transition=dict(duration=0),
                                          fromcurrent=True, mode="immediate")]),
                    dict(label="❚❚ Pause", method="animate",
                         args=[[None], dict(frame=dict(duration=0, redraw=False), mode="immediate")]),
                ])],
            sliders=[dict(
                x=0.2, y=0, len=0.78, xanchor="left", yanchor="top", pad=dict(t=8),
                bgcolor=s["card_2"], bordercolor=s["border"], activebgcolor=s["accent"], tickcolor=s["muted"],
                font=dict(color=s["muted"], size=10),
                currentvalue=dict(prefix="", font=dict(color=s["text"], size=13), xanchor="right"),
                steps=[dict(label=f"{pd.Timestamp(m):%b %y}", method="animate",
                            args=[[f"{pd.Timestamp(m):%b %Y}"], dict(frame=dict(duration=0, redraw=True),
                                                                      mode="immediate")]) for m in months],
            )],
        )
    geo_layout(fig, mode)
    fig.update_layout(margin=dict(b=60 if map_mode == "monthly" else 0))

    shown = values.dropna()
    top, bottom = shown.idxmax(), shown.idxmin()
    insight = [f"{label.split(' (')[0]}: highest in ", html.Strong(f"{top} ({fmt.format(shown[top])})"),
               ", lowest in ", html.Strong(f"{bottom} ({fmt.format(shown[bottom])})"), "."]
    if metric == "orders":
        se = g.loc[g.index.isin(["SP", "RJ", "MG"]), "orders"].sum() / g["orders"].sum()
        insight = ["São Paulo, Rio and Minas Gerais place ", html.Strong(f"{100 * se:.0f}%"), " of orders. "] + insight
    if map_mode == "monthly":
        insight += " Press Play to watch it month by month."
    return style(fig, scheme, animate=False), insight, text


@callback(Output("f-states", "value", allow_duplicate=True), Input("geo-map", "clickData"), State("f-states", "value"),
          prevent_initial_call=True)
def click_state(click, states):
    """Toggle the clicked state in the sidebar's state filter (which updates the URL and every page)."""
    if not click:
        return dash.no_update
    state = click["points"][0].get("location")
    if not state:
        return dash.no_update
    states = list(states or [])
    return [s for s in states if s != state] if state in states else states + [state]


@callback(Output("geo-flows", "figure"), Output("geo-flows-insight", "children"),
          Input("filters", "data"), Input("theme-toggle", "computedColorScheme"))
def flows(f, scheme):
    mode = mode_of(scheme)
    df = data.filter_orders(f)
    if df.empty:
        return no_data(go.Figure(), scheme), "No orders match these filters."
    centres = data.load("geo_states").set_index("customer_state")[["lat", "lng"]]
    centres.index = centres.index.astype(str)
    pairs = (df.assign(src=df["seller_state"].astype(str), dst=df["customer_state"].astype(str))
               .groupby(["src", "dst"]).size().rename("orders").reset_index())
    routes = pairs[pairs["src"] != pairs["dst"]].nlargest(TOP_ROUTES, "orders")
    routes = routes[routes["src"].isin(centres.index) & routes["dst"].isin(centres.index)]
    color = SERIES[mode][0]
    fig = go.Figure([base_layer(mode)])
    widest = routes["orders"].max() if len(routes) else 1
    for _, r in routes.iterrows():
        a, b = centres.loc[r["src"]], centres.loc[r["dst"]]
        fig.add_trace(go.Scattergeo(
            lon=[a["lng"], b["lng"]], lat=[a["lat"], b["lat"]], mode="lines", hoverinfo="skip", showlegend=False,
            line=dict(width=1.5 + 7 * r["orders"] / widest, color=alpha(color, 0.75)),
        ))
    # One invisible point per route, halfway along, carries the hover text
    mid = routes.assign(lat=[(centres.loc[s, "lat"] + centres.loc[d, "lat"]) / 2 for s, d in zip(routes["src"], routes["dst"])],
                        lng=[(centres.loc[s, "lng"] + centres.loc[d, "lng"]) / 2 for s, d in zip(routes["src"], routes["dst"])])
    fig.add_trace(go.Scattergeo(
        lon=mid["lng"], lat=mid["lat"], mode="markers", marker=dict(size=14, opacity=0), showlegend=False,
        text=[f"{s} → {d}: {n:,} orders" for s, d, n in zip(mid["src"], mid["dst"], mid["orders"])],
        hovertemplate="%{text}<extra></extra>",
    ))
    shipped = df.groupby(df["seller_state"].astype(str)).size()
    shipped = shipped[shipped.index.isin(centres.index)]
    fig.add_trace(go.Scattergeo(
        lon=centres.loc[shipped.index, "lng"], lat=centres.loc[shipped.index, "lat"], mode="markers+text",
        marker=dict(size=6 + 30 * np.sqrt(shipped.values / shipped.max()), color=SERIES[mode][1],
                    line=dict(width=1.5, color=SURFACE[mode]["card"]), opacity=0.9),
        text=[s if n >= shipped.max() * 0.05 else "" for s, n in shipped.items()], textposition="middle right",
        textfont=dict(size=11, color=SURFACE[mode]["text"]), name="Sellers (size = orders shipped)",
        customdata=shipped.values, hovertemplate="Sellers in %{text}: %{customdata:,} orders shipped<extra></extra>",
    ))
    geo_layout(fig, mode)
    fig.update_layout(showlegend=True, legend=dict(y=0.02, yanchor="bottom", x=0.01))
    cross = 100 * (df["seller_state"].astype(str) != df["customer_state"].astype(str)).mean()
    sp = 100 * (df["seller_state"].astype(str) == "SP").mean()
    far = 100 * (df["distance_km"] >= 2000).mean()
    insight = [html.Strong(f"{cross:.0f}%"), " of orders cross a state border and ", html.Strong(f"{sp:.0f}%"),
               " ship from São Paulo sellers; ", html.Strong(f"{far:.0f}%"), " travel 2,000 km or more."]
    return style(fig, scheme, animate=False), insight


@callback(Output("geo-table", "rowData"), Output("geo-table-caption", "children"), Output("geo-table", "style"),
          Input("filters", "data"))
def state_table(f):
    g = by_state(data.filter_orders(f))
    names = data.state_names()
    rows = g.reset_index().rename(columns={"customer_state": "state"})
    rows["name"] = rows["state"].map(names)
    cols = ["state", "name", "orders", "revenue", "aov", "freight_ratio", "delivery_days", "late", "review"]
    return (rows[cols].round(4).to_dict("records"),
            f"{len(rows)} state{'s' if len(rows) != 1 else ''} · click a column header to sort",
            {"height": min(460, 52 + 42 * len(rows)), "marginTop": 12})  # no empty space under a short table
