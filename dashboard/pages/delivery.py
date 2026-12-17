"""Delivery & Satisfaction: how late deliveries relate to review scores.

A slider sets what counts as late (arriving at least N days after the promised date) and every chart, KPI and test
on the page is recomputed with it. The two tests (Mann-Whitney U, chi-square) are run live on the filtered orders;
the adjusted odds ratios come from the logistic model in notebook 04 and are fixed.
"""
import dash
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, callback, html
from scipy import stats

from dashboard import data
from dashboard.components import chart_card, fixed_badge, icon, kpi_card, loading, no_data, page_header
from dashboard.theme import BAD, NEUTRAL, SERIES, SURFACE, alpha, mode_of, style

dash.register_page(__name__, path="/delivery", name="Delivery & satisfaction", order=3, icon="truck-delivery",
                   title="Delivery & satisfaction · Olist analytics",
                   description="How late deliveries relate to 1-2 star reviews at Olist, with live Mann-Whitney and chi-square tests by threshold.")

# Notebook 04: logistic regression of a 1-2 star review on lateness bands, controlling for price, freight ratio,
# items, several sellers and category. Odds ratio vs on-time orders (95% CI), and average marginal effect.
ODDS_RATIOS = [("1–3 days late", "5.1", "4.6–5.6", "+23"), ("4–7 days late", "22.8", "20.5–25.3", "+57"),
               ("8–14 days late", "44.5", "39.0–50.8", "+69"), ("15+ days late", "39.6", "34.7–45.2", "+67")]

DAYS_RANGE = (-20, 30)  # days-late axis; earlier/later deliveries are grouped at the ends

layout = html.Div([
    page_header("Delivery & satisfaction", "Does arriving late turn customers against Olist?", "truck-delivery",
                right=dmc.Text(id="dl-filter-text", size="sm", c="dimmed")),
    dmc.Card([
        dmc.Group([
            dmc.Group([icon("adjustments-horizontal", 18),
                       dmc.Text("Count an order as late when it arrives at least", fw=500),
                       dmc.Badge(id="dl-threshold-label", size="lg", variant="light")], gap="xs"),
            dmc.Text("1 day = Olist's own definition (any day after the promised date).", size="xs", c="dimmed"),
        ], justify="space-between"),
        dmc.Slider(id="dl-threshold", min=1, max=15, step=1, value=1, mt="md", mb="lg", size="md",
                   marks=[{"value": v, "label": f"{v} d"} for v in (1, 3, 5, 7, 10, 15)], label=None,
                   thumbLabel="Days after the promised date that count as late"),  # the thumb is the focusable part
    ], className="fade-in", mb="lg"),
    loading(html.Div(id="dl-kpis"), min_height=110),
    dmc.Grid([
        dmc.GridCol(chart_card(
            "Share of 1–2 star reviews by delivery day", "dl-curve", "dl-curve-insight", height=360,
            note="Days relative to the promised date: negative = early. Points are sized by the number of orders; "
                 "deliveries more than 20 days early or 30 days late are grouped at the ends.",
        ), span=12),
        dmc.GridCol(chart_card("Review scores: on time vs late", "dl-scores", "dl-scores-insight", height=320),
                    span={"base": 12, "lg": 5}),
        dmc.GridCol(chart_card("Late deliveries by customer state", "dl-states", "dl-states-insight", height=320,
                               note="States with fewer than 100 orders are left out."),
                    span={"base": 12, "lg": 7}),
        dmc.GridCol(dmc.Card([
            dmc.Group([dmc.Text("Statistical tests", fw=650), dmc.Text("on the filtered orders, at this threshold",
                                                                        size="sm", c="dimmed")], gap="xs"),
            loading(html.Div(id="dl-tests"), min_height=160),
        ], className="card-hover fade-in"), span={"base": 12, "lg": 7}),
        dmc.GridCol(dmc.Card([
            dmc.Group([dmc.Text("After controlling for other factors", fw=650), fixed_badge("From notebook 04")],
                      justify="space-between"),
            dmc.Text("Odds of a 1–2 star review vs an on-time order with the same price, freight, items and category "
                     "(logistic regression).", size="sm", c="dimmed", mt=4, mb="sm"),
            dmc.Table([
                html.Thead(html.Tr([html.Th("Delivered"), html.Th("Odds ratio", style={"textAlign": "right"}),
                                    html.Th("95% CI", style={"textAlign": "right"}),
                                    html.Th("Bad-review rate", style={"textAlign": "right"})])),
                html.Tbody([html.Tr([html.Td(band), html.Td(html.B(f"{odds}×"), className="num-cell"),
                                     html.Td(ci, className="num-cell"), html.Td(f"{ame} pts", className="num-cell")])
                            for band, odds, ci, ame in ODDS_RATIOS]),
            ], highlightOnHover=True, verticalSpacing="xs"),
            dmc.Text("Bad-review rate = average marginal effect: the change in the chance of a 1–2 star review.",
                     size="xs", c="dimmed", mt="xs"),
        ], className="card-hover fade-in"), span={"base": 12, "lg": 5}),
    ], gap="lg", mt="lg"),
])


def late_mask(df: pd.DataFrame, threshold: int) -> pd.Series:
    return df["days_late"] >= threshold


def reviewed(df: pd.DataFrame) -> pd.DataFrame:
    return df[df["review_score"].notna()]


@callback(Output("dl-threshold-label", "children"), Input("dl-threshold", "value"))
def threshold_label(n):
    return f"{n} day{'s' if n != 1 else ''} late"


@callback(Output("dl-kpis", "children"), Output("dl-filter-text", "children"),
          Input("filters", "data"), Input("dl-threshold", "value"))
def kpis(f, threshold):
    df = data.filter_orders(f)
    if df.empty:
        return dmc.Alert("No orders match these filters.", color="yellow", icon=icon("filter-off")), data.describe_filters(f)
    late = late_mask(df, threshold)
    r = reviewed(df)
    r_late = late_mask(r, threshold)
    bad_late = 100 * r.loc[r_late, "is_bad_review"].mean() if r_late.any() else np.nan
    bad_on_time = 100 * r.loc[~r_late, "is_bad_review"].mean()
    cards = [
        kpi_card("Late orders", 100 * late.mean(), f"{100 * late.mean():.1f}%", "pct", "clock-exclamation",
                 delta_label=f"{late.sum():,} of {len(df):,} orders"),
        kpi_card("Average delivery time", df["delivery_days"].mean(), f"{df['delivery_days'].mean():.1f} d", "dec2",
                 "truck", delta_label=f"promised {df['estimated_days'].mean():.1f} days on average"),
        kpi_card("1–2★ reviews when late", bad_late, "–" if np.isnan(bad_late) else f"{bad_late:.1f}%", "pct",
                 "mood-sad", delta_label=f"vs {bad_on_time:.1f}% when on time"),
        kpi_card("Times more likely", bad_late / bad_on_time if bad_on_time else np.nan,
                 "–" if np.isnan(bad_late) else f"{bad_late / bad_on_time:.1f}×", "dec2", "alert-triangle",
                 delta_label="to get a 1–2★ review when late"),
    ]
    return dmc.SimpleGrid(cards, cols={"base": 2, "md": 4}, spacing="md"), data.describe_filters(f)


@callback(Output("dl-curve", "figure"), Output("dl-curve-insight", "children"),
          Input("filters", "data"), Input("dl-threshold", "value"), Input("theme-toggle", "computedColorScheme"))
def bad_review_curve(f, threshold, scheme):
    mode = mode_of(scheme)
    r = reviewed(data.filter_orders(f))
    if r.empty:
        return no_data(go.Figure(), scheme), "No reviewed orders match these filters."
    day = r["days_late"].clip(*DAYS_RANGE)
    g = r.groupby(day).agg(bad=("is_bad_review", "mean"), n=("is_bad_review", "size"))
    g = g[g["n"] >= 20]  # fewer orders than that make a noisy point
    is_late = g.index >= threshold
    fig = go.Figure()
    fig.add_vrect(x0=threshold - 0.5, x1=DAYS_RANGE[1] + 0.5, fillcolor=BAD[mode], opacity=0.07, line_width=0,
                  annotation_text="counted as late", annotation_position="top left",
                  annotation_font=dict(size=11, color=BAD[mode]))
    fig.add_trace(go.Scatter(
        x=g.index, y=100 * g["bad"], mode="lines+markers",
        line=dict(color=NEUTRAL[mode], width=2),
        marker=dict(size=np.clip(np.sqrt(g["n"]) / 3, 6, 18), color=np.where(is_late, BAD[mode], SERIES[mode][0]),
                    line=dict(width=1.5, color=SURFACE[mode]["card"])),
        customdata=g["n"], hovertemplate="%{x} days vs promise<br>%{y:.1f}% 1–2★ reviews<br>%{customdata:,} orders"
                                         "<extra></extra>",
    ))
    fig.update_layout(showlegend=False,
                      xaxis=dict(title="days after the promised date (negative = early)", zeroline=True,
                                 tickvals=[-20, -10, 0, 10, 20, 30], ticktext=["≤ −20", "−10", "0", "10", "20", "≥ 30"]),
                      yaxis=dict(title="1–2★ reviews", ticksuffix="%", rangemode="tozero"))
    early = 100 * r.loc[r["days_late"] <= 0, "is_bad_review"].mean()
    late_1_3 = r.loc[r["days_late"].between(1, 3), "is_bad_review"]
    insight = ["On time or early: ", html.Strong(f"{early:.0f}%"), " bad reviews; arriving more days early barely "
               "changes it. "]
    if len(late_1_3) >= 20:
        insight += ["Just 1–3 days late: ", html.Strong(f"{100 * late_1_3.mean():.0f}%"), "."]
    return style(fig, scheme), insight


@callback(Output("dl-scores", "figure"), Output("dl-scores-insight", "children"),
          Input("filters", "data"), Input("dl-threshold", "value"), Input("theme-toggle", "computedColorScheme"))
def score_distribution(f, threshold, scheme):
    mode = mode_of(scheme)
    r = reviewed(data.filter_orders(f))
    late = late_mask(r, threshold)
    if r.empty or not late.any():
        return no_data(go.Figure(), scheme, "No late orders at this threshold."), ""
    scores = [1, 2, 3, 4, 5]
    fig = go.Figure()
    # Two series: on time (the first series colour) and late (red, reserved for the bad outcome)
    for name, mask, color in (("On time", ~late, SERIES[mode][0]), ("Late", late, BAD[mode])):
        share = 100 * r.loc[mask, "review_score"].value_counts(normalize=True).reindex(scores, fill_value=0)
        fig.add_trace(go.Bar(
            x=[f"{s} star{'s' if s > 1 else ''}" for s in scores], y=share.values, name=name,
            marker=dict(color=color, cornerradius=4), text=[f"{v:.0f}%" for v in share], textposition="outside",
            cliponaxis=False, textfont=dict(size=11, color=SURFACE[mode]["muted"]),
            hovertemplate=name + ": %{y:.1f}% of reviews gave %{x}<extra></extra>",
        ))
    fig.update_layout(barmode="group", bargap=0.3, bargroupgap=0.08, yaxis=dict(ticksuffix="%", title=None),
                      legend=dict(y=1.08))
    # Cliff's delta, from the Mann-Whitney U statistic: P(late scores higher) - P(late scores lower)
    u = stats.mannwhitneyu(r.loc[late, "review_score"], r.loc[~late, "review_score"]).statistic
    delta = 2 * u / (late.sum() * (~late).sum()) - 1
    five_late = 100 * (r.loc[late, "review_score"] == 5).mean()
    five_on_time = 100 * (r.loc[~late, "review_score"] == 5).mean()
    insight = ["5 stars: ", html.Strong(f"{five_on_time:.0f}%"), " of on-time reviews vs ", html.Strong(f"{five_late:.0f}%"),
               " of late ones (Cliff's δ = ", html.Strong(f"{delta:.2f}"), ")."]
    if late.sum() < 100:
        insight.append(f" Only {late.sum()} late reviews: read with care.")
    return style(fig, scheme), insight


@callback(Output("dl-states", "figure"), Output("dl-states-insight", "children"),
          Input("filters", "data"), Input("dl-threshold", "value"), Input("theme-toggle", "computedColorScheme"))
def states(f, threshold, scheme):
    mode = mode_of(scheme)
    df = data.filter_orders(f)
    g = (df.assign(late=late_mask(df, threshold)).groupby("customer_state", observed=True)
           .agg(late=("late", "mean"), n=("late", "size")))
    g = g[g["n"] >= 100].sort_values("late", ascending=False)
    if g.empty:
        return no_data(go.Figure(), scheme, "No state has 100+ orders with these filters."), ""
    overall = 100 * late_mask(df, threshold).mean()
    above = g["late"] * 100 > overall
    fig = go.Figure(go.Bar(
        x=g.index.astype(str), y=100 * g["late"],
        marker=dict(color=np.where(above, BAD[mode], alpha(NEUTRAL[mode], 0.9)), cornerradius=3),
        customdata=g["n"], hovertemplate="%{x}: %{y:.1f}% late<br>%{customdata:,} orders<extra></extra>",
    ))
    fig.add_hline(y=overall, line=dict(color=SURFACE[mode]["muted"], width=1.5, dash="dot"),
                  annotation_text=f"all states: {overall:.1f}%", annotation_position="top right",
                  annotation_font=dict(size=11, color=SURFACE[mode]["muted"]))
    fig.update_layout(yaxis=dict(ticksuffix="%", title=None), xaxis=dict(tickfont=dict(size=11), tickangle=0),
                      bargap=0.25, margin=dict(t=30))
    if len(g) == 1:
        return style(fig, scheme), [html.Strong(f"{g.index[0]}: {100 * g['late'].iloc[0]:.1f}%"), " late."]
    worst, best = g.index[0], g.index[-1]
    insight = ["Highest: ", html.Strong(f"{worst} {100 * g['late'].iloc[0]:.1f}%"), "; lowest: ",
               html.Strong(f"{best} {100 * g['late'].iloc[-1]:.1f}%"), f". Red = above the {overall:.1f}% average."]
    return style(fig, scheme), insight


@callback(Output("dl-tests", "children"), Input("filters", "data"), Input("dl-threshold", "value"))
def tests(f, threshold):
    df = data.filter_orders(f)
    r = reviewed(df)
    late = late_mask(r, threshold)
    if late.sum() < 20 or (~late).sum() < 20:
        return dmc.Text("Too few late or on-time orders to test with these filters.", size="sm", c="dimmed", mt="sm")

    # 1. Review scores, late vs on time: ranks, because stars are ordered categories, not measurements
    mw = stats.mannwhitneyu(r.loc[late, "review_score"], r.loc[~late, "review_score"], alternative="two-sided")
    delta = 2 * mw.statistic / (late.sum() * (~late).sum()) - 1

    # 2. Lateness by state: chi-square of independence. States with too few orders for every expected count
    # to reach 5 are pooled into "other", as in notebook 04.
    d = df.assign(late=late_mask(df, threshold), state=df["customer_state"].astype(str))
    table = pd.crosstab(d["state"], d["late"])
    if table.shape[1] == 2:
        expected_min = table.sum(axis=1) * min(table.sum()) / table.values.sum()
        small = expected_min[expected_min < 5].index
        if len(small):
            table = pd.concat([table.drop(small), table.loc[small].sum().to_frame("other").T])
    chi = stats.chi2_contingency(table) if table.shape[0] > 1 and table.shape[1] == 2 else None
    cramers_v = np.sqrt(chi.statistic / table.values.sum()) if chi else None  # 2 columns, so min(r, c) - 1 = 1

    def size_word(x, cuts):  # conventional effect-size labels
        return next(label for limit, label in cuts if abs(x) < limit)

    def p_text(p):
        return "p < 0.001" if p < 0.001 else f"p = {p:.3f}"

    cards = [test_card(
        "Late vs on-time review scores", "Mann-Whitney U + Cliff's delta",
        f"δ = {delta:.2f}", size_word(delta, [(0.147, "negligible"), (0.33, "small"), (0.474, "medium"), (2, "large")]),
        f"{p_text(mw.pvalue)} · {late.sum():,} late vs {(~late).sum():,} on time",
        "Chance a late order scores higher minus chance it scores lower than an on-time one.",
    )]
    if chi:
        cards.append(test_card(
            "Lateness by customer state", "Chi-square + Cramér's V",
            f"V = {cramers_v:.3f}", size_word(cramers_v, [(0.1, "negligible"), (0.3, "small"), (0.5, "medium"), (2, "large")]),
            f"χ² = {chi.statistic:,.0f}, df = {chi.dof} · {p_text(chi.pvalue)}",
            "Is the late rate the same in every state? V measures how strongly it differs.",
        ))
    return dmc.SimpleGrid(cards, cols={"base": 1, "sm": 2}, spacing="md", mt="sm")


def test_card(title, method, stat, size, detail, explain):
    return dmc.Paper([
        dmc.Text(title, fw=600, size="sm"),
        dmc.Text(method, size="xs", c="dimmed"),
        dmc.Group([html.Span(stat, className="kpi-value"), dmc.Badge(f"{size} effect", variant="light", size="sm")],
                  gap="sm", mt=6),
        dmc.Text(detail, size="xs", c="dimmed", mt=4, className="num-text"),
        dmc.Text(explain, size="xs", mt=6),
    ], p="md", withBorder=True, className="test-card")
