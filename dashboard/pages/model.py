"""Model & what-if: how well the bad-review model works on unseen months, what drives it, and what acting on it
could achieve.

Model results come from notebook 06's test set (orders from April to August 2018, never seen in training), so they
are fixed. The targeting what-if uses those predictions; the lateness what-if follows the filters. Both state their
assumptions on the page: the data has no cost or value per review, so the inputs are sliders.
"""
from functools import lru_cache

import dash
import dash_mantine_components as dmc
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from dash import Input, Output, callback, html
from sklearn.metrics import average_precision_score, precision_recall_curve

from dashboard import data
from dashboard.components import (GRAPH_CONFIG, chart_card, csv_button, fixed_badge, icon, kpi_card, loading,
                                  no_data, page_header)
from dashboard.theme import BAD, NEUTRAL, SERIES, SURFACE, alpha, mode_of, style

dash.register_page(__name__, path="/model", name="Model & what-if", order=6, icon="brain",
                   title="Model & what-if · Olist analytics",
                   description="A model that flags Olist orders likely to get a bad review: precision-recall, SHAP drivers and what-if scenarios.")

CHOSEN = "gradient boosting"
MODELS = ["logistic regression", "random forest", "gradient boosting"]


def slider(id_, label, value, min_, max_, step, marks, unit):
    return html.Div([
        dmc.Group([dmc.Text(label, size="sm", fw=500), dmc.Badge(id=f"{id_}-value", variant="light")],
                  justify="space-between"),
        dmc.Slider(id=id_, value=value, min=min_, max=max_, step=step, mt=6, mb="xl", label=None,
                   marks=[{"value": m, "label": f"{m}{unit}"} for m in marks],
                   thumbLabel=label),  # the screen-reader name goes on the thumb, the focusable part
    ])


layout = html.Div([
    page_header("Model & what-if", "Can bad reviews be predicted early enough to act, and what would it be worth?",
                "brain", right=fixed_badge("Test months: Apr – Aug 2018")),
    html.Div(id="mo-kpis"),
    dmc.Grid([
        dmc.GridCol(chart_card(
            "Precision vs recall on unseen months", "mo-pr", "mo-pr-insight", height=360,
            note="Each curve trades recall (share of bad reviews caught) against precision (share of flagged orders "
                 "that really get one). 'At dispatch' = the same model without lateness, which isn't known yet then.",
        ), span={"base": 12, "lg": 7}),
        dmc.GridCol(chart_card(
            "What drives the predictions (SHAP)", "mo-shap", "mo-shap-insight", height=360,
            note="Mean absolute SHAP value: how much each input moves a prediction on average (log-odds).",
        ), span={"base": 12, "lg": 5}),
        dmc.GridCol(dmc.Card([
            dmc.Group([dmc.Text("What-if: contact the riskiest orders before the review", fw=650),
                       dmc.Group([fixed_badge("Test-set predictions"), csv_button("mo-gains", "olist_gains_curve")],
                                 gap="xs")], justify="space-between"),
            dmc.Text("Rank orders by predicted risk when the review request goes out, and contact the top ones. "
                     "Defaults are notebook 06's assumptions; move them to test the case.", size="sm", c="dimmed",
                     mt=4, mb="md"),
            dmc.Grid([
                dmc.GridCol([
                    slider("mo-k", "Orders contacted", 10, 1, 30, 1, [1, 5, 10, 20, 30], "%"),
                    slider("mo-cost", "Cost per contact (R$)", 10, 2, 30, 1, [2, 10, 20, 30], ""),
                    slider("mo-prevent", "Bad reviews prevented, of those reached", 20, 5, 50, 5, [5, 20, 35, 50], "%"),
                    loading(html.Div(id="mo-impact"), min_height=180),
                ], span={"base": 12, "md": 5}),
                dmc.GridCol(loading([
                    dmc.Text(id="mo-gains-insight", size="sm", c="dimmed"),
                    dash.dcc.Graph(id="mo-gains", config=GRAPH_CONFIG, style={"height": 380},
                                   figure={"data": [], "layout": {"paper_bgcolor": "rgba(0,0,0,0)",
                                                                  "plot_bgcolor": "rgba(0,0,0,0)"}}),
                ]), span={"base": 12, "md": 7}),
            ], gap="xl"),
        ], className="card-hover fade-in"), span=12),
        dmc.GridCol(chart_card(
            "Predicted risk: orders that got a bad review vs the rest", "mo-dist", "mo-dist-insight", height=320,
        ), span={"base": 12, "lg": 6}),
        dmc.GridCol(dmc.Card([
            dmc.Group([dmc.Text("What-if: fewer late deliveries", fw=650),
                       dmc.Text(id="mo-late-filter", size="xs", c="dimmed")], justify="space-between"),
            dmc.Text("If some late orders had arrived on time, how many bad reviews would that avoid? Uses the "
                     "filtered orders.", size="sm", c="dimmed", mt=4, mb="md"),
            slider("mo-late-cut", "Late deliveries made on time", 25, 0, 100, 5, [0, 25, 50, 75, 100], "%"),
            loading(html.Div(id="mo-late-impact"), min_height=150),
            dmc.Text("Assumes a late order made on time is reviewed like the average on-time order. This is the "
                     "observed association; notebook 04 shows it holds after controlling for price, freight, basket "
                     "and category, but it is not a measured causal effect.", size="xs", c="dimmed", mt="sm"),
        ], className="card-hover fade-in"), span={"base": 12, "lg": 6}),
    ], gap="lg", mt="lg"),
])


@lru_cache(maxsize=1)
def ranked() -> pd.DataFrame:
    """Test orders sorted by the chosen model's risk, with the running share of bad reviews caught."""
    p = data.load("model_predictions").sort_values(CHOSEN, ascending=False, kind="stable").reset_index(drop=True)
    p["share_contacted"] = (np.arange(len(p)) + 1) / len(p)
    p["recall"] = p["is_bad_review"].cumsum() / p["is_bad_review"].sum()
    return p


@lru_cache(maxsize=None)
def pr_curve(column: str) -> tuple[np.ndarray, np.ndarray]:
    """Precision at 200 recall levels (the full curve has ~30,000 points, far more than a chart needs)."""
    p = data.load("model_predictions")
    precision, recall, _ = precision_recall_curve(p["is_bad_review"], p[column])
    # The arrays run from recall 1 down to 0. At each point, keep the best precision available at that recall or
    # higher (a running maximum from the start): the usual "interpolated" PR curve, without the zig-zag.
    best = np.maximum.accumulate(precision)
    grid = np.linspace(0.005, 1, 200)
    return grid, np.interp(grid, recall[::-1], best[::-1])


@lru_cache(maxsize=None)
def pr_auc(column: str) -> float:
    """PR-AUC as in notebook 06: average precision on the raw scores."""
    p = data.load("model_predictions")
    return float(average_precision_score(p["is_bad_review"], p[column]))


@callback(Output("mo-kpis", "children"), Input("url", "pathname"))
def kpis(_):
    m = data.load("model_metrics").set_index("model")
    p = data.load("model_predictions")
    base = p["is_bad_review"].mean()
    row = m.loc[CHOSEN]
    cards = [
        kpi_card("PR-AUC", row["PR-AUC"], f"{row['PR-AUC']:.3f}", "dec2", "chart-area-line",
                 delta_label=f"vs {base:.3f} for random guessing"),
        kpi_card("ROC-AUC", row["ROC-AUC"], f"{row['ROC-AUC']:.3f}", "dec2", "chart-line", delta_label="0.5 = random"),
        kpi_card("Recall at 50% precision", 100 * row["recall at 50% precision"],
                 f"{100 * row['recall at 50% precision']:.1f}%", "pct", "target",
                 delta_label="of bad reviews, with half the flags right"),
        kpi_card("Test orders", len(p), f"{len(p):,}", "int", "calendar-month",
                 delta_label=f"{100 * base:.1f}% got a 1–2★ review"),
    ]
    return dmc.SimpleGrid(cards, cols={"base": 2, "md": 4}, spacing="md")


@callback(Output("mo-pr", "figure"), Output("mo-pr-insight", "children"), Input("theme-toggle", "computedColorScheme"))
def pr_chart(scheme):
    mode = mode_of(scheme)
    p = data.load("model_predictions")
    base = p["is_bad_review"].mean()
    fig = go.Figure()
    lines = [(m, SERIES[mode][i], "solid", 3 if m == CHOSEN else 1.8) for i, m in enumerate(MODELS)]
    lines.append(("at_dispatch", SERIES[mode][3], "dash", 1.8))
    for column, color, dash_, width in lines:
        r, prec = pr_curve(column)
        name = {"at_dispatch": "at dispatch", "logistic regression": "logistic regr."}.get(column, column)
        auc = pr_auc(column)
        fig.add_trace(go.Scatter(x=100 * r, y=100 * prec, mode="lines", name=name,
                                 line=dict(color=color, width=width, dash=dash_),
                                 hovertemplate=f"{name} (PR-AUC {auc:.3f})<br>recall %{{x:.0f}}% · precision %{{y:.0f}}%"
                                               "<extra></extra>"))
    fig.add_hline(y=100 * base, line=dict(color=NEUTRAL[mode], dash="dot", width=1.5),
                  annotation_text=f"random: {100 * base:.0f}%", annotation_position="top right",
                  annotation_font=dict(size=11, color=SURFACE[mode]["muted"]))
    fig.update_layout(xaxis=dict(title="recall: share of bad reviews caught", ticksuffix="%", range=[0, 100]),
                      yaxis=dict(title="precision", ticksuffix="%", range=[0, 100]),
                      legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", font=dict(size=11)),
                      margin=dict(t=56))  # a horizontal legend wraps by itself on a narrow screen
    aucs = [pr_auc(m) for m in MODELS]
    insight = ["All three models score about the same (PR-AUC ", html.Strong(f"{min(aucs):.3f}–{max(aucs):.3f}"),
               f", vs {base:.3f} at random): the signal is a few strong factors. Without lateness it falls to ",
               html.Strong(f"{pr_auc('at_dispatch'):.3f}"), "."]
    return style(fig, scheme), insight


@callback(Output("mo-shap", "figure"), Output("mo-shap-insight", "children"), Input("theme-toggle", "computedColorScheme"))
def shap_chart(scheme):
    mode = mode_of(scheme)
    s = data.load("model_shap").nlargest(12, "mean_abs_shap")[::-1]
    fig = go.Figure(go.Bar(
        x=s["mean_abs_shap"], y=s["label"], orientation="h", marker=dict(color=SERIES[mode][0], cornerradius=3),
        text=[f"{v:.2f}" for v in s["mean_abs_shap"]], textposition="outside", cliponaxis=False,
        textfont=dict(size=11, color=SURFACE[mode]["muted"]), hovertemplate="%{y}: %{x:.3f}<extra></extra>",
    ))
    fig.update_layout(xaxis=dict(showticklabels=False, showgrid=False), margin=dict(r=40), bargap=0.3)
    top = data.load("model_shap").nlargest(3, "mean_abs_shap")["label"].tolist()
    insight = ["Biggest drivers: ", html.Strong(", ".join(top)), ". Lateness matters most, and it is also the thing "
               "Olist can prevent."]
    return style(fig, scheme), insight


@callback(Output("mo-k-value", "children"), Output("mo-cost-value", "children"), Output("mo-prevent-value", "children"),
          Input("mo-k", "value"), Input("mo-cost", "value"), Input("mo-prevent", "value"))
def slider_labels(k, cost, prevent):
    return f"top {k}%", f"R$ {cost}", f"{prevent}%"


@callback(Output("mo-impact", "children"), Output("mo-gains", "figure"), Output("mo-gains-insight", "children"),
          Input("mo-k", "value"), Input("mo-cost", "value"), Input("mo-prevent", "value"),
          Input("theme-toggle", "computedColorScheme"))
def targeting(k, cost, prevent, scheme):
    mode = mode_of(scheme)
    p = ranked()
    n = len(p)
    top = p.head(max(1, int(round(n * k / 100))))
    recall = top["is_bad_review"].sum() / p["is_bad_review"].sum()
    precision = top["is_bad_review"].mean()
    base = p["is_bad_review"].mean()
    per = 10_000 / n  # scale to 10,000 orders
    contacts = len(top) * per
    reached = top["is_bad_review"].sum() * per
    prevented = reached * prevent / 100
    cost_each = contacts * cost / prevented if prevented else np.nan

    def stat(label, value, hint=None):
        return html.Div([dmc.Text(label, size="xs", c="dimmed"), html.Div(value, className="kpi-value small"),
                         dmc.Text(hint, size="xs", c="dimmed") if hint else None])

    impact = dmc.SimpleGrid([
        stat("Bad reviews reached", f"{100 * recall:.0f}%", f"{precision:.0%} of contacts are real cases"),
        stat("Prevented per 10,000 orders", f"{prevented:,.0f}", f"from {contacts:,.0f} contacts"),
        stat("Cost per prevented review", f"R$ {cost_each:,.0f}", "vs ~R$ 137 for an average order"),
        stat("Bad-review share", f"{100 * base:.1f}% → {100 * (base - prevented / 10_000):.1f}%", "on these months"),
    ], cols=2, spacing="md")

    # Gains curve: share of bad reviews caught vs share of orders contacted
    step = max(1, n // 400)
    g = p.iloc[::step]
    late_share = p["is_late"].mean()
    late_recall = p.loc[p["is_late"] == 1, "is_bad_review"].sum() / p["is_bad_review"].sum()
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[0, 100], y=[0, 100], mode="lines", line=dict(color=NEUTRAL[mode], dash="dot", width=1.5),
                             name="random", hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=100 * g["share_contacted"], y=100 * g["recall"], mode="lines", name="model ranking",
                             line=dict(color=SERIES[mode][0], width=2.5), fill="tonexty",
                             fillcolor=alpha(SERIES[mode][0], 0.1),
                             hovertemplate="contact %{x:.0f}% → reach %{y:.0f}% of bad reviews<extra></extra>"))
    fig.add_trace(go.Scatter(x=[100 * late_share], y=[100 * late_recall], mode="markers+text", name="every late order",
                             marker=dict(size=11, color=SERIES[mode][1], symbol="diamond",
                                         line=dict(width=1.5, color=SURFACE[mode]["card"])),
                             text=["every late order"], textposition="middle right",
                             textfont=dict(size=11, color=SURFACE[mode]["text"]),
                             hovertemplate="rule: contact every late order<br>%{x:.1f}% of orders → %{y:.0f}% of bad "
                                           "reviews<extra></extra>"))
    fig.add_trace(go.Scatter(x=[k], y=[100 * recall], mode="markers", name=f"top {k}%",
                             marker=dict(size=14, color=SURFACE[mode]["accent"], line=dict(width=2, color=SURFACE[mode]["card"])),
                             hovertemplate=f"top {k}% → %{{y:.0f}}% of bad reviews<extra></extra>"))
    fig.add_shape(type="line", x0=k, x1=k, y0=0, y1=100 * recall, line=dict(color=SURFACE[mode]["accent"], width=1, dash="dot"))
    fig.update_layout(xaxis=dict(title="orders contacted (riskiest first)", ticksuffix="%", range=[0, 60]),
                      yaxis=dict(title="bad reviews reached", ticksuffix="%", range=[0, 100]),
                      showlegend=False, margin=dict(t=10))
    insight = ["Contacting the riskiest ", html.Strong(f"{k}%"), " reaches ", html.Strong(f"{100 * recall:.0f}%"),
               f" of bad reviews; contacting every late order ({100 * late_share:.1f}% of orders) reaches "
               f"{100 * late_recall:.0f}%."]
    return impact, style(fig, scheme, animate=False), insight


@callback(Output("mo-dist", "figure"), Output("mo-dist-insight", "children"), Input("theme-toggle", "computedColorScheme"))
def risk_distribution(scheme):
    mode = mode_of(scheme)
    p = data.load("model_predictions")
    bins = np.linspace(0, 1, 41)
    fig = go.Figure()
    for label, mask, color in (("no bad review", p["is_bad_review"] == 0, SERIES[mode][0]),
                               ("got a 1–2★ review", p["is_bad_review"] == 1, BAD[mode])):
        counts, _ = np.histogram(p.loc[mask, CHOSEN], bins=bins)
        # Step lines with a light fill: both distributions stay visible where they overlap
        fig.add_trace(go.Scatter(x=100 * (bins[:-1] + bins[1:]) / 2, y=100 * counts / counts.sum(), name=label,
                                 mode="lines", line=dict(color=color, width=2, shape="hvh"), fill="tozeroy",
                                 fillcolor=alpha(color, 0.15),
                                 hovertemplate=label + ": %{y:.1f}% of these orders at ~%{x:.0f}% risk<extra></extra>"))
    fig.update_layout(xaxis=dict(title="predicted risk of a 1–2★ review", ticksuffix="%", range=[0, 100]),
                      yaxis=dict(title="share of orders", ticksuffix="%"))
    high = 0.5
    bad_high = (p.loc[p["is_bad_review"] == 1, CHOSEN] >= high).mean()
    good_high = (p.loc[p["is_bad_review"] == 0, CHOSEN] >= high).mean()
    insight = ["Most orders score low. Above 50% risk sit ", html.Strong(f"{100 * bad_high:.0f}%"),
               " of the orders that got a bad review but only ", html.Strong(f"{100 * good_high:.1f}%"), " of the rest."]
    return style(fig, scheme), insight


@callback(Output("mo-late-cut-value", "children"), Output("mo-late-impact", "children"),
          Output("mo-late-filter", "children"), Input("mo-late-cut", "value"), Input("filters", "data"))
def late_whatif(cut, f):
    df = data.filter_orders(f)
    r = df[df["review_score"].notna()]
    late = r["is_late"] == 1
    if not late.any():
        return f"{cut}%", dmc.Text("No late orders with these filters.", size="sm", c="dimmed"), data.describe_filters(f)
    bad_late, bad_on_time = r.loc[late, "is_bad_review"].mean(), r.loc[~late, "is_bad_review"].mean()
    moved = late.sum() * cut / 100
    avoided = moved * (bad_late - bad_on_time)
    before = r["is_bad_review"].mean()
    after = (r["is_bad_review"].sum() - avoided) / len(r)
    stars_after = r["review_score"].mean() + moved * (r.loc[~late, "review_score"].mean() - r.loc[late, "review_score"].mean()) / len(r)
    impact = dmc.SimpleGrid([
        html.Div([dmc.Text("Bad reviews avoided", size="xs", c="dimmed"),
                  html.Div(f"{avoided:,.0f}", className="kpi-value small"),
                  dmc.Text(f"of {r['is_bad_review'].sum():,.0f} in the filtered orders", size="xs", c="dimmed")]),
        html.Div([dmc.Text("Bad-review share", size="xs", c="dimmed"),
                  html.Div(f"{100 * before:.1f}% → {100 * after:.1f}%", className="kpi-value small")]),
        html.Div([dmc.Text("Average review", size="xs", c="dimmed"),
                  html.Div(f"{r['review_score'].mean():.2f} → {stars_after:.2f}", className="kpi-value small")]),
    ], cols=3, spacing="md")
    return f"{cut}%", impact, data.describe_filters(f)
