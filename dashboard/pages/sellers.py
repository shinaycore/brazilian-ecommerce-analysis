"""Sellers & funnel: how concentrated seller revenue is, which sellers drive bad reviews, where new sellers come from,
and how the category ranking moved over time.

Seller charts and the race are rebuilt from the filtered orders. The lead funnel comes from the Marketing Funnel data,
which has no order dates or customer states, so it is fixed.
"""
import dash
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, callback, html
from scipy import stats

from dashboard import data
from dashboard.components import (GRAPH_CONFIG, chart_card, csv_button, fixed_badge, icon, kpi_card, loading,
                                  no_data, page_header)
from dashboard.theme import BAD, NEUTRAL, SEQUENTIAL, SERIES, SURFACE, alpha, mode_of, style

dash.register_page(__name__, path="/sellers", name="Sellers & funnel", order=5, icon="building-store",
                   title="Sellers & funnel · Olist analytics",
                   description="How concentrated Olist seller revenue is (Lorenz curve, Gini), sellers with excess bad reviews, and the lead funnel.")

MIN_ORDERS = 20      # sellers with fewer orders have too noisy a bad-review rate for the scatter
HIGHLIGHT = 10       # sellers with the most excess bad reviews, drawn in red
RACE_TOP = 10

CHANNELS = {"paid_search": "Paid search", "organic_search": "Organic search", "unknown": "Unknown",
            "direct_traffic": "Direct traffic", "social": "Social", "email": "Email", "referral": "Referral",
            "display": "Display", "other_publicities": "Other ads", "other": "Other"}

layout = html.Div([
    page_header("Sellers & funnel", "Who sells, who causes bad reviews, and where new sellers come from",
                "building-store", right=dmc.Text(id="se-filter-text", size="sm", c="dimmed")),
    loading(html.Div(id="se-kpis"), min_height=110),
    dmc.Grid([
        dmc.GridCol(chart_card(
            "How concentrated is seller revenue?", "se-lorenz", "se-lorenz-insight", height=360,
            note="Lorenz curve: sellers sorted from smallest to largest. The further the curve sags below the "
                 "diagonal, the more unequal the split; the Gini coefficient measures that gap (0 = equal, 1 = one "
                 "seller has everything).",
        ), span={"base": 12, "lg": 5}),
        dmc.GridCol(chart_card(
            "Sellers: size vs share of bad reviews", "se-scatter", "se-scatter-insight", height=360,
            note=f"Sellers with {MIN_ORDERS}+ reviewed orders; bubble size = revenue. Red = the {HIGHLIGHT} sellers "
                 "with the most excess bad reviews (actual minus what the overall rate predicts for their volume).",
        ), span={"base": 12, "lg": 7}),
        dmc.GridCol(dmc.Card([
            dmc.Group([
                dmc.Text("From marketing lead to selling seller", fw=650),
                dmc.Group([dmc.Select(id="se-channel", value="all", size="xs", w=170, allowDeselect=False,
                                      data=[{"value": "all", "label": "All channels"}] +
                                           [{"value": k, "label": v} for k, v in CHANNELS.items()],
                                      **{"aria-label": "Lead channel"}),
                           fixed_badge("Marketing funnel data"), csv_button("se-channels", "olist_lead_channels")],
                          gap="xs"),
            ], justify="space-between"),
            loading([
                dmc.Text(id="se-funnel-insight", size="sm", c="dimmed", mt=2),
                dmc.Grid([
                    dmc.GridCol(dash.dcc.Graph(id="se-funnel", config=GRAPH_CONFIG, style={"height": 300},
                                               figure={"data": [], "layout": {"paper_bgcolor": "rgba(0,0,0,0)",
                                                                              "plot_bgcolor": "rgba(0,0,0,0)"}}),
                                span={"base": 12, "md": 5}),
                    dmc.GridCol(dash.dcc.Graph(id="se-channels", config=GRAPH_CONFIG, style={"height": 300},
                                               figure={"data": [], "layout": {"paper_bgcolor": "rgba(0,0,0,0)",
                                                                              "plot_bgcolor": "rgba(0,0,0,0)"}}),
                                span={"base": 12, "md": 7}),
                ]),
            ]),
            dmc.Text("8,000 leads who filled in Olist's sign-up form (Jun 2017 – Jun 2018). 'Unknown' = no channel "
                     "recorded. The data has no cost per channel, so channels are compared on how many leads became "
                     "selling sellers, not on return; revenue per channel is left out because one seller makes half "
                     "of the 'unknown' channel's revenue (notebook 05).",
                     size="xs", c="dimmed", mt="xs"),
        ], className="card-hover fade-in"), span=12),
        dmc.GridCol(chart_card(
            "Category race: cumulative revenue", "se-race", "se-race-insight", height=460,
            note="Revenue since the start of the selected period, month by month. Press Play to run it.",
        ), span=12),
    ], gap="lg", mt="lg"),
])


def sellers(df: pd.DataFrame) -> pd.DataFrame:
    """One row per seller (the seller of each order's most expensive item) with revenue and review quality."""
    g = df.groupby("seller_key").agg(
        revenue=("revenue", "sum"), orders=("revenue", "size"), reviewed=("review_score", "count"),
        bad=("is_bad_review", "sum"), late=("is_late", "mean"), state=("seller_state", "first"))
    g["bad_rate"] = g["bad"] / g["reviewed"].where(g["reviewed"] > 0)
    overall = g["bad"].sum() / g["reviewed"].sum()
    g["excess_bad"] = g["bad"] - g["reviewed"] * overall
    return g


def gini(values: np.ndarray) -> float:
    x = np.sort(values)
    n = len(x)
    return float(2 * np.sum(np.arange(1, n + 1) * x) / (n * x.sum()) - (n + 1) / n)


@callback(Output("se-kpis", "children"), Output("se-filter-text", "children"), Input("filters", "data"))
def kpis(f):
    df = data.filter_orders(f)
    if df.empty:
        return dmc.Alert("No orders match these filters.", color="yellow", icon=icon("filter-off")), data.describe_filters(f)
    s = sellers(df)
    rev = s["revenue"].sort_values(ascending=False)
    top10 = 100 * rev.head(max(1, round(len(rev) * 0.1))).sum() / rev.sum()
    g = gini(rev.values)
    cards = [
        kpi_card("Active sellers", len(s), f"{len(s):,}", "int", "building-store", delta_label="with a matching order"),
        kpi_card("Gini of seller revenue", g, f"{g:.2f}", "dec2", "chart-pie", delta_label="0 = equal, 1 = one seller"),
        kpi_card("Top 10% of sellers", top10, f"{top10:.0f}%", "pct", "crown", delta_label="of revenue"),
        kpi_card("Median seller revenue", rev.median(), f"R$ {rev.median():,.0f}", "brl", "currency-real",
                 delta_label="in the period"),
    ]
    return dmc.SimpleGrid(cards, cols={"base": 2, "md": 4}, spacing="md"), data.describe_filters(f)


@callback(Output("se-lorenz", "figure"), Output("se-lorenz-insight", "children"),
          Input("filters", "data"), Input("theme-toggle", "computedColorScheme"))
def lorenz(f, scheme):
    mode = mode_of(scheme)
    df = data.filter_orders(f)
    if df.empty:
        return no_data(go.Figure(), scheme), "No orders match these filters."
    rev = np.sort(sellers(df)["revenue"].values)
    n = len(rev)
    x = np.concatenate([[0], np.arange(1, n + 1) / n]) * 100
    y = np.concatenate([[0], np.cumsum(rev) / rev.sum()]) * 100
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[0, 100], y=[0, 100], mode="lines", line=dict(color=NEUTRAL[mode], dash="dot", width=1.5),
                             hoverinfo="skip", showlegend=False))
    fig.add_trace(go.Scatter(x=x, y=y, mode="lines", line=dict(color=SERIES[mode][0], width=2.5), fill="tonexty",
                             fillcolor=alpha(SERIES[mode][0], 0.12), showlegend=False,
                             hovertemplate="Smallest %{x:.0f}% of sellers: %{y:.1f}% of revenue<extra></extra>"))
    fig.add_annotation(x=60, y=66, text="perfect equality", showarrow=False, textangle=-38,
                       font=dict(size=11, color=SURFACE[mode]["muted"]))
    bottom_half = float(np.interp(50, x, y))
    top1 = 100 - float(np.interp(99, x, y))
    fig.add_annotation(x=50, y=bottom_half, text=f"bottom half: {bottom_half:.1f}%", showarrow=True, arrowhead=0,
                       ax=-10, ay=-40, font=dict(size=11, color=SURFACE[mode]["text"]), arrowcolor=SURFACE[mode]["muted"])
    fig.update_layout(xaxis=dict(title="share of sellers (smallest first)", ticksuffix="%", range=[0, 100]),
                      yaxis=dict(title="share of revenue", ticksuffix="%", range=[0, 100]))
    insight = ["Gini ", html.Strong(f"{gini(rev):.2f}"), ". The top 1% of sellers earn ", html.Strong(f"{top1:.1f}%"),
               " of revenue; the bottom half, ", html.Strong(f"{bottom_half:.1f}%"), "."]
    return style(fig, scheme), insight


@callback(Output("se-scatter", "figure"), Output("se-scatter-insight", "children"),
          Input("filters", "data"), Input("theme-toggle", "computedColorScheme"))
def scatter(f, scheme):
    mode = mode_of(scheme)
    df = data.filter_orders(f)
    s = sellers(df)
    s = s[s["reviewed"] >= MIN_ORDERS]
    if len(s) < 5:
        return no_data(go.Figure(), scheme, f"Too few sellers with {MIN_ORDERS}+ reviewed orders."), ""
    worst = s.nlargest(HIGHLIGHT, "excess_bad").index
    cities = data.load("seller_perf").set_index("seller_key")["seller_city"]
    size = 6 + 34 * np.sqrt(s["revenue"] / s["revenue"].max())
    fig = go.Figure()
    for name, part, color in (("Other sellers", s.drop(worst), alpha(SERIES[mode][0], 0.55)),
                              (f"Top {HIGHLIGHT} by excess bad reviews", s.loc[worst], BAD[mode])):
        fig.add_trace(go.Scatter(
            x=part["orders"], y=100 * part["bad_rate"], mode="markers", name=name,
            marker=dict(size=size[part.index], color=color, line=dict(width=1, color=SURFACE[mode]["card"])),
            customdata=np.column_stack([part.index, [str(cities.get(k, "")) for k in part.index], part["state"].astype(str),
                                        part["revenue"], part["excess_bad"], 100 * part["late"]]),
            hovertemplate="Seller #%{customdata[0]} · %{customdata[1]} (%{customdata[2]})<br>%{x:,} orders · "
                          "R$ %{customdata[3]:,.0f}<br>%{y:.1f}% 1–2★ reviews · %{customdata[5]:.1f}% late<br>"
                          "Excess bad reviews: %{customdata[4]:+.0f}<extra></extra>",
        ))
    overall = 100 * s["bad"].sum() / s["reviewed"].sum()
    fig.add_hline(y=overall, line=dict(color=SURFACE[mode]["muted"], width=1.5, dash="dot"),
                  annotation_text=f"overall {overall:.1f}%", annotation_position="top left",
                  annotation_font=dict(size=11, color=SURFACE[mode]["muted"]), annotation_bgcolor=SURFACE[mode]["card"])
    fig.update_layout(xaxis=dict(type="log", title="orders (log scale)",
                                 tickvals=[20, 50, 100, 200, 500, 1000, 2000], ticktext=["20", "50", "100", "200", "500", "1k", "2k"]), yaxis=dict(title="1–2★ reviews", ticksuffix="%"),
                      legend=dict(y=1.06))
    rho = stats.spearmanr(s["late"], s["bad_rate"]).statistic
    share = 100 * s.loc[worst, "excess_bad"].sum() / s["bad"].sum()
    insight = ["The red sellers cause ", html.Strong(f"{s.loc[worst, 'excess_bad'].sum():,.0f}"),
               f" more bad reviews than expected ({share:.0f}% of all). Sellers who ship late get worse reviews "
               "(Spearman ρ = ", html.Strong(f"{rho:.2f}"), ")."]
    return style(fig, scheme), insight


@callback(Output("se-funnel", "figure"), Output("se-channels", "figure"), Output("se-funnel-insight", "children"),
          Input("se-channel", "value"), Input("theme-toggle", "computedColorScheme"))
def funnel(channel, scheme):
    mode = mode_of(scheme)
    fu = data.load("funnel").set_index("origin")
    row = fu.sum(numeric_only=True) if channel == "all" else fu.loc[channel]
    steps = ["Leads", "Signed (deal closed)", "Made a sale"]
    values = [row["leads"], row["closed_deals"], row["sellers_with_sales"]]
    f1 = go.Figure(go.Funnel(
        y=steps, x=values, texttemplate="%{value:,} · %{percentInitial:.1%}",
        # the widest bar has no room outside it, so its label goes inside (light text on the teal bar)
        textposition=["inside", "outside", "outside"],
        textfont=dict(color=["#fbf1c7", SURFACE[mode]["text"], SURFACE[mode]["text"]], size=12),
        marker=dict(color=SERIES[mode][0]), connector=dict(fillcolor=alpha(SERIES[mode][0], 0.12), line=dict(width=0)),
        hovertemplate="%{y}: %{x:,}<extra></extra>",
    ))
    f1.update_layout(margin=dict(l=8, r=8, t=8, b=8))

    rate = (100 * fu["sellers_with_sales"] / fu["leads"]).sort_values()
    picked = [c == channel for c in rate.index]
    f2 = go.Figure(go.Bar(
        x=rate.values, y=[CHANNELS.get(c, c) for c in rate.index], orientation="h",
        marker=dict(color=[SURFACE[mode]["accent"] if p else SERIES[mode][0] for p in picked], cornerradius=3),
        text=[f"{v:.1f}%  ({n:,} leads)" for v, n in zip(rate.values, fu.loc[rate.index, "leads"])],
        textposition="outside", cliponaxis=False, textfont=dict(size=11, color=SURFACE[mode]["muted"]),
        hovertemplate="%{y}: %{x:.2f}% of leads made a sale<extra></extra>",
    ))
    f2.update_layout(xaxis=dict(title="% of leads that became selling sellers", ticksuffix="%", showgrid=True,
                                range=[0, rate.max() * 1.45]), margin=dict(r=16), bargap=0.3)
    name = "All channels" if channel == "all" else CHANNELS.get(channel, channel)
    insight = [f"{name}: ", html.Strong(f"{row['leads']:,.0f}"), " leads → ", html.Strong(f"{row['closed_deals']:,.0f}"),
               " signed → ", html.Strong(f"{row['sellers_with_sales']:,.0f}"),
               f" made a sale ({100 * row['sellers_with_sales'] / row['leads']:.1f}%). Paid search turns "
               f"{rate['paid_search']:.1f}% of leads into selling sellers; email {rate['email']:.1f}%."]
    return style(f1, scheme, animate=False), style(f2, scheme), insight


@callback(Output("se-race", "figure"), Output("se-race-insight", "children"),
          Input("filters", "data"), Input("theme-toggle", "computedColorScheme"))
def race(f, scheme):
    mode = mode_of(scheme)
    df = data.filter_orders(f)
    if df.empty:
        return no_data(go.Figure(), scheme), "No orders match these filters."
    monthly = (df.groupby(["purchase_month", "main_category"], observed=True)["revenue"].sum()
                 .unstack(fill_value=0).sort_index())
    cumulative = monthly.cumsum()
    months = list(cumulative.index)
    xmax = cumulative.iloc[-1].max() * 1.18
    s = SURFACE[mode]
    color = SERIES[mode][0]

    def bars(m):
        top = cumulative.loc[m].nlargest(RACE_TOP)
        top = top[top > 0][::-1]  # smallest at the bottom
        names = [c.replace("_", " ") for c in top.index]
        return go.Bar(x=top.values, y=names, orientation="h", marker=dict(color=color, cornerradius=4),
                      text=[f"R$ {v / 1e3:,.0f}k" for v in top.values], textposition="outside", cliponaxis=False,
                      textfont=dict(size=11, color=s["muted"]), hovertemplate="%{y}: R$ %{x:,.0f}<extra></extra>"), names

    first, names = bars(months[0])
    fig = go.Figure(first)
    frames = []
    for m in months:
        trace, names = bars(m)
        frames.append(go.Frame(data=[trace], name=f"{m:%b %Y}",
                               layout=dict(yaxis=dict(categoryorder="array", categoryarray=names),
                                           annotations=[dict(text=f"{m:%b %Y}", x=0.98, y=0.06, xref="paper",
                                                             yref="paper", xanchor="right", showarrow=False,
                                                             font=dict(size=34, color=alpha(s["muted"], 0.6)))])))
    fig.frames = frames
    fig.update_layout(
        xaxis=dict(range=[0, xmax], showticklabels=False, showgrid=False),
        yaxis=dict(categoryorder="array", categoryarray=names, tickfont=dict(size=12)),
        annotations=[dict(text=f"{months[0]:%b %Y}", x=0.98, y=0.06, xref="paper", yref="paper", xanchor="right",
                          showarrow=False, font=dict(size=34, color=alpha(s["muted"], 0.6)))],
        margin=dict(l=8, r=60, t=8, b=70), bargap=0.25,
        updatemenus=[dict(
            type="buttons", direction="left", x=0, y=-0.04, xanchor="left", yanchor="top",
            bgcolor=s["card_2"], bordercolor=s["border"], font=dict(color=s["text"], size=12), showactive=False,
            buttons=[dict(label="▶ Play", method="animate",
                          args=[None, dict(frame=dict(duration=650, redraw=True),
                                           transition=dict(duration=450, easing="linear"), fromcurrent=True)]),
                     dict(label="❚❚ Pause", method="animate",
                          args=[[None], dict(frame=dict(duration=0, redraw=False), mode="immediate")])])],
        sliders=[dict(
            x=0.2, y=-0.04, len=0.8, xanchor="left", yanchor="top", currentvalue=dict(visible=False),
            bgcolor=s["card_2"], bordercolor=s["border"], activebgcolor=s["accent"], tickcolor=s["muted"],
            font=dict(color=s["muted"], size=10),
            steps=[dict(label=f"{m:%b %y}", method="animate",
                        args=[[f"{m:%b %Y}"], dict(frame=dict(duration=0, redraw=True), mode="immediate")])
                   for m in months])],
    )
    # Start on the final ranking (the answer), so the chart is useful before anyone presses Play
    final, final_names = bars(months[-1])
    fig.data[0].update(x=final.x, y=final.y, text=final.text)
    fig.layout.yaxis.categoryarray = final_names
    fig.layout.annotations[0].text = f"{months[-1]:%b %Y}"
    fig.layout.sliders[0].active = len(months) - 1

    leaders = cumulative.idxmax(axis=1)
    changes = int((leaders != leaders.shift()).sum() - 1)
    end_top = cumulative.iloc[-1].nlargest(3).index
    insight = ["Top 3 at the end: ", html.Strong(", ".join(c.replace("_", " ") for c in end_top)), ". "]
    insight += (["The leader never changed."] if changes == 0 else
                ["The leader changed ", html.Strong(f"{changes} time{'s' if changes != 1 else ''}"), " over the period."])
    return style(fig, scheme, animate=False), insight
