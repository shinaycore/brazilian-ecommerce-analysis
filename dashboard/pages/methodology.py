"""Methodology: how the numbers were produced, so a reader can trust (and check) them."""
import dash
import dash_mantine_components as dmc
from dash import html

from dashboard import data
from dashboard.components import icon, page_header

dash.register_page(__name__, path="/methodology", name="Methodology", order=7, icon="book",
                   title="Methodology · Olist analytics",
                   description="How the Olist dashboard is built: MySQL to Python to Parquet to Dash, data caveats and the statistical methods.")

PIPELINE = [
    ("database", "MySQL 8", "11 tables, foreign keys and CHECK constraints; data-quality checks; 8 analysis views "
                            "(CTEs, window functions)"),
    ("brand-python", "Python", "pandas, SciPy and statsmodels for tests and regressions; scikit-learn and SHAP for "
                               "the model (6 notebooks)"),
    ("file-type-csv", "Parquet", "src/export_views.py writes small, typed files, so the dashboard needs no database"),
    ("layout-dashboard", "Dash", "Plotly Dash with Mantine components; filters are applied in pandas on each request"),
]

TESTS = [
    ("Late vs on-time review scores", "Mann-Whitney U + Cliff's delta",
     "Stars are ordered categories, so ranks are compared, not means. δ = −0.64 (large)."),
    ("Lateness by state", "Chi-square + Cramér's V", "V = 0.14; the 3 smallest states combined so every expected "
                                                     "count is ≥ 5."),
    ("Bad review vs days late", "Logistic regression with controls",
     "Controls: log price, freight ratio, items, several sellers, category. Odds ratios with 95% CIs."),
    ("Robustness", "Ordinal logistic regression", "Uses the full 1–5 score; agrees with the logistic model."),
    ("Return within 180 days", "Two-proportion z-test + Wilson CIs", "First experience (late, bad review) vs repeat."),
    ("Seller lateness vs bad reviews", "Spearman correlation", "ρ = 0.49 across sellers with 20+ orders."),
    ("Bad-review model", "Logistic regression · random forest · gradient boosting",
     "Time-based split (train Jan 2017–Mar 2018, test Apr–Aug 2018); PR-AUC, calibration, SHAP."),
]

CAVEATS = [
    "Trend analysis uses January 2017 to August 2018; earlier and later months have very few orders.",
    "Only delivered orders are analysed. Revenue = item prices; freight is reported separately.",
    "People are counted with customer_unique_id; customer_id is one per order.",
    "An order's category and seller come from its most expensive item (1.3% of orders have several sellers).",
    "Carrier hand-over dates are unreliable (1,359 orders handed over before payment approval), so they are not used.",
    "The bad-review model predicts at the review request (the earlier of delivery and the estimated date), using only "
    "what is known then; 263 reviews written before that moment are excluded.",
    "Statistical associations in observational data are not proof of cause; the value of acting on the model rests on "
    "stated assumptions and should be measured with an A/B test.",
    "The marketing data has no cost per channel, so channels are compared on lead quality, not return on investment.",
]


def pipeline():
    steps = []
    for i, (ic, name, text) in enumerate(PIPELINE):
        steps.append(dmc.Paper([
            dmc.Group([dmc.ThemeIcon(icon(ic, 20), size=36, radius="md", variant="light"),
                       dmc.Text(name, fw=650)], gap="sm"),
            dmc.Text(text, size="sm", c="dimmed", mt="xs"),
        ], p="md", withBorder=True, className="fade-in", style={"flex": 1, "minWidth": 180}))
        if i < len(PIPELINE) - 1:
            steps.append(html.Div(icon("arrow-right", 22), className="pipeline-arrow",
                                  style={"alignSelf": "center", "color": "var(--gb-muted)"}))
    return dmc.Group(steps, gap="sm", align="stretch", wrap="wrap")


def files_table():
    m = data.manifest()
    rows = [dmc.TableTr([dmc.TableTd(name, ff="monospace", fz="sm"),
                         dmc.TableTd(f"{info['rows']:,}", ta="right", className="tabular"),
                         dmc.TableTd(f"{info['kb']:,.0f} KB", ta="right", className="tabular")])
            for name, info in m["files"].items()]
    return dmc.Table([dmc.TableThead(dmc.TableTr([dmc.TableTh("File"), dmc.TableTh("Rows", ta="right"),
                                                  dmc.TableTh("Size", ta="right")])),
                      dmc.TableTbody(rows)], striped=True, highlightOnHover=True, verticalSpacing="xs")


layout = html.Div([
    page_header("Methodology", "How the numbers were produced, and what to keep in mind", "book"),
    dmc.Card([dmc.Text("Data pipeline", fw=650, mb="md"), pipeline(),
              dmc.Text("Power BI connects to the same MySQL database for the executive report.", size="xs",
                       c="dimmed", mt="md")], className="fade-in", mb="lg"),
    dmc.Grid([
        dmc.GridCol(dmc.Card([
            dmc.Text("Statistical methods", fw=650, mb="sm"),
            dmc.TableScrollContainer(dmc.Table([  # scrolls sideways on a phone instead of squeezing the columns
                dmc.TableThead(dmc.TableTr([dmc.TableTh("Question"), dmc.TableTh("Method"), dmc.TableTh("Notes")])),
                dmc.TableTbody([dmc.TableTr([dmc.TableTd(q, fw=500), dmc.TableTd(m), dmc.TableTd(n, c="dimmed",
                                                                                                    fz="sm")])
                                for q, m, n in TESTS]),
            ], verticalSpacing="sm", highlightOnHover=True), minWidth=560),
        ], className="fade-in", h="100%"), span={"base": 12, "lg": 7}),
        dmc.GridCol(dmc.Card([
            dmc.Text("Caveats", fw=650, mb="sm"),
            dmc.List([dmc.ListItem(dmc.Text(c, size="sm")) for c in CAVEATS], spacing="xs",
                     icon=dmc.ThemeIcon(icon("info-circle", 14), size=20, radius="xl", variant="light")),
        ], className="fade-in", h="100%"), span={"base": 12, "lg": 5}),
    ], gap="lg"),
    dmc.Card([
        dmc.Group([dmc.Text("Data files behind this dashboard", fw=650),
                   dmc.Badge(f"exported {data.manifest()['exported_at'][:16].replace('T', ' ')} UTC", variant="light",
                             color="gray")], justify="space-between", mb="sm"),
        files_table(),
    ], className="fade-in", mt="lg"),
])
