"""Executive summary: the headline findings of the analysis, each with its number, a recommendation and a link to the
page that shows the evidence. Figures come from notebooks 02-06 and the Parquet exports (whole period, no filters)."""
import dash
import dash_mantine_components as dmc
from dash import dcc, html

from dashboard import data
from dashboard.components import count_up, fixed_badge, icon, page_header

dash.register_page(__name__, path="/", name="Executive summary", order=0, icon="layout-dashboard",
                   title="Executive summary · Olist analytics",
                   description="Six findings from 96,000 Olist marketplace orders (Brazil, 2017-2018), each with the number behind it and a recommendation.")

FINDINGS = [
    {
        "icon": "truck-delivery", "color": "red", "page": "/delivery", "tag": "Delivery",
        "headline": "Missing the promised date is what turns customers against Olist",
        "number": "62% vs 9%", "number_label": "share of 1–2★ reviews, late vs on-time orders",
        "detail": "Even 1–3 days late multiplies the odds of a bad review by 5, after controlling for price, freight, "
                  "category and basket size. Arriving early buys almost nothing.",
        "action": "Set realistic delivery estimates on long routes; the promise matters as much as the speed.",
    },
    {
        "icon": "map-2", "color": "orange", "page": "/geography", "tag": "Geography",
        "headline": "Lateness depends on how much slack the estimate gives, not just distance",
        "number": "21.5% vs 2.8%", "number_label": "orders delivered late in Alagoas vs Amazonas",
        "detail": "The far North is just as slow but gets ~20 days of slack; the North-East gets 9–10. 64% of seller "
                  "revenue ships from São Paulo, so most North-East parcels travel 2,000+ km.",
        "action": "Widen estimates for the North-East and RJ; recruit sellers outside São Paulo.",
    },
    {
        "icon": "users", "color": "blue", "page": "/customers", "tag": "Customers",
        "headline": "Almost nobody comes back: retention is structural",
        "number": "97%", "number_label": "of customers ordered only once",
        "detail": "Month-1 retention is ~0.5% in every cohort; even happy, on-time customers rarely return. So the "
                  "main cost of a bad experience is the public rating that new customers see, not lost repeat orders.",
        "action": "Spend on acquisition and review quality, not on a loyalty programme.",
    },
    {
        "icon": "building-store", "color": "purple", "page": "/sellers", "tag": "Sellers",
        "headline": "A few sellers carry the revenue, and a few large ones drive the excess bad reviews",
        "number": "67%", "number_label": "of revenue from the top 10% of sellers",
        "detail": "The 10 sellers with the most excess bad reviews (mostly large São Paulo sellers) cause more of "
                  "them than all 39 sellers with extreme bad-review rates combined.",
        "action": "Rank sellers by excess bad reviews; coach the large ones, review the small worst ones.",
    },
    {
        "icon": "speakerphone", "color": "yellow", "page": "/sellers", "tag": "Marketing",
        "headline": "Paid search brings the leads that turn into selling sellers",
        "number": "6.3% vs 1.2%", "number_label": "leads that became selling sellers, paid search vs email",
        "detail": "Of 8,000 marketing leads, 10.5% signed and 4.7% made a delivered sale. Social and email bring "
                  "many leads that rarely sign. The data has no cost per channel.",
        "action": "Shift budget towards paid search, after checking cost per lead.",
    },
    {
        "icon": "sparkles", "color": "aqua", "page": "/model", "tag": "Model",
        "headline": "Bad reviews can be predicted early enough to act",
        "number": "37%", "number_label": "of bad reviews sit in the riskiest 10% of orders",
        "detail": "Scored when the review request goes out, using only what is known then. The rule 'contact every "
                  "late order' reaches 21%; the model adds on-time orders with several items or long transit.",
        "action": "Contact the riskiest orders before the review is written; measure the effect with an A/B test.",
    },
]


def finding_card(f: dict, i: int):
    return dcc.Link(
        dmc.Card(
            [
                dmc.Group([
                    html.Span([icon(f["icon"], 13), f["tag"]], className="tag"),
                    dmc.Text(f"{i:02d}", ff="monospace", c="dimmed", size="sm"),
                ], justify="space-between"),
                dmc.Text(f["headline"], fw=650, size="md", mt="sm", lh=1.3),
                dmc.Text(f["number"], className="kpi-value", mt="sm"),
                dmc.Text(f["number_label"], size="xs", c="dimmed"),
                dmc.Text(f["detail"], size="sm", mt="sm"),
                html.Div([html.Div([icon("bulb", 15), "Recommendation"], className="reco-title"),
                          dmc.Text(f["action"], size="sm", mt=4)], className="reco", style={"marginTop": 16}),
                dmc.Group([html.Span("See the evidence", className="accent-link"), icon("arrow-right", 16)],
                          gap=4, mt="md", c="var(--accent-text)"),
            ],
            className=f"card-hover acc-{f['color']}", h="100%",
        ),
        href=f["page"], className="finding-card fade-in",
    )


def kpi_strip():
    o = data.orders()
    items = [
        ("Revenue", o["revenue"].sum(), f"R$ {o['revenue'].sum() / 1e6:.2f}M", "brl", "currency-real"),
        ("Delivered orders", len(o), f"{len(o):,}", "int", "package"),
        ("Customers", o["customer_key"].nunique(), f"{o['customer_key'].nunique():,}", "int", "users"),
        ("Average review", o["review_score"].mean(), f"{o['review_score'].mean():.2f}", "dec2", "star"),
        ("On time", 100 * (1 - o["is_late"].mean()), f"{100 * (1 - o['is_late'].mean()):.1f}%", "pct", "clock-check"),
    ]
    return dmc.SimpleGrid(
        [dmc.Paper([
            dmc.Group([icon(ic, 16, className="kpi-icon"), dmc.Text(label, size="xs", c="dimmed", fw=500)], gap=6),
            count_up(value, text, fmt),
        ], p="md", withBorder=True, className="fade-in") for label, value, text, fmt, ic in items],
        cols={"base": 2, "sm": 3, "lg": 5}, spacing="md", mb="xl",
    )


layout = html.Div([
    page_header("Executive summary", "What the data says, and what Olist should do about it", "layout-dashboard",
                right=fixed_badge("Whole period · all states")),
    kpi_strip(),
    dmc.SimpleGrid([finding_card(f, i + 1) for i, f in enumerate(FINDINGS)],
                   cols={"base": 1, "md": 2, "xl": 3}, spacing="lg"),
    dmc.Text(
        "Delivered orders, January 2017 to August 2018. Statistics, models and caveats are on the Methodology page.",
        size="xs", c="dimmed", mt="xl",
    ),
])
