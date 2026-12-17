"""Olist e-commerce analytics dashboard (Plotly Dash + Dash Mantine Components).

Run locally from the repo root:   python -m dashboard.app        -> http://127.0.0.1:8050
Production (Render):              gunicorn dashboard.app:server
"""
import dash
import dash_mantine_components as dmc
from dash import ALL, Dash, Input, Output, State, callback, ctx, dcc, html, no_update

from dashboard import data
from dashboard.components import icon
from dashboard.theme import mantine_theme

dash._dash_renderer._set_react_version("19.2.4")  # Dash Mantine Components 3 needs React 19 (Dash 4.5 defaults to 18)
dmc.pre_render_color_scheme()  # sets light/dark before the page draws, so there is no flash of the wrong theme

FONTS = ("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700"
         "&family=JetBrains+Mono:wght@500;600&display=swap")
REPO_URL = "https://github.com/shinaycore/brazilian-ecommerce-analysis"

# Each page's <meta name="description"> (and its link-preview tags) comes from description= in its register_page.
app = Dash(__name__, use_pages=True, external_stylesheets=[FONTS], suppress_callback_exceptions=True,
           title="Olist E-Commerce Analytics", update_title=None,
           compress=True)  # gzip/brotli responses (flask-compress): the JavaScript bundles shrink to about a quarter
server = app.server  # for gunicorn


@dash.hooks.index()
def set_page_language(index_html: str) -> str:
    """Declare the page language, for screen readers and translation. Registered after Mantine's own index hook,
    which rewrites the bare <html> tag, so it runs after it and adds to that tag instead of replacing it."""
    return index_html.replace("<html", '<html lang="en"', 1)


@server.route("/robots.txt")
def robots_txt():
    # Without this route the request falls through to the app and returns the dashboard's HTML.
    return "User-agent: *\nAllow: /\n", 200, {"Content-Type": "text/plain; charset=utf-8"}


def nav_links():
    pages = sorted(dash.page_registry.values(), key=lambda p: p.get("order", 99))
    return [
        dmc.NavLink(label=p["name"], href=p["path"], leftSection=icon(p.get("icon", "point"), 18),
                    id={"type": "nav", "index": p["path"]}, className="nav-link")
        for p in pages
    ]


def filter_panel():
    return dmc.Stack(
        [
            dmc.Group([icon("adjustments-horizontal", 16), dmc.Text("Filters", fw=650, size="sm")], gap=6),
            dmc.MonthPickerInput(
                id="f-months", type="range", label="Period", valueFormat="MMM YYYY",
                value=[f"{data.DEFAULT_FILTERS['start']}-01", f"{data.DEFAULT_FILTERS['end']}-01"],
                minDate="2017-01-01", maxDate="2018-08-31", leftSection=icon("calendar", 16),
                allowSingleDateInRange=True,
            ),
            dmc.MultiSelect(id="f-states", label="Customer state", data=data.state_options(), value=[],
                            placeholder="All states", searchable=True, clearable=True,
                            leftSection=icon("map-pin", 16), hidePickedOptions=True),
            dmc.MultiSelect(id="f-cats", label="Product category",
                            data=[{"value": c, "label": c.replace("_", " ")} for c in data.category_options()],
                            value=[], placeholder="All categories", searchable=True, clearable=True,
                            leftSection=icon("category", 16), hidePickedOptions=True, maxDropdownHeight=280),
            dmc.Text(id="f-summary", size="xs", c="dimmed"),
            dmc.Button("Reset filters", id="f-reset", variant="subtle", size="xs", color="gray",
                       leftSection=icon("restore", 14)),
        ],
        gap="sm",
    )


header = dmc.AppShellHeader(
    dmc.Group(
        [
            dmc.Group([
                dmc.Burger(id="burger", hiddenFrom="md", size="sm", **{"aria-label": "Open the navigation menu"}),
                dmc.ThemeIcon(icon("shopping-cart", 20), size=34, radius="md", variant="filled"),
                html.Div([
                    dmc.Text("Olist E-Commerce Analytics", fw=700, size="md", lh=1.1),
                    dmc.Text("Brazilian marketplace · Jan 2017 – Aug 2018", size="xs", c="dimmed", visibleFrom="sm"),
                ]),
            ], gap="sm", wrap="nowrap"),
            dmc.Group([
                dmc.Text(f"Data as of {data.manifest()['exported_at'][:10]}", size="xs", c="dimmed", visibleFrom="sm"),
                dmc.Tooltip(dmc.Anchor(dmc.ActionIcon(icon("brand-github", 18), variant="default", size="lg",
                                                      **{"aria-label": "Source code on GitHub"}),
                                       href=REPO_URL, target="_blank"), label="Source code", withArrow=True),
                dmc.Tooltip(dmc.ColorSchemeToggle(id="theme-toggle", lightIcon=icon("sun", 18),
                                                  darkIcon=icon("moon", 18), variant="default", size="lg"),
                            label="Light / dark theme", withArrow=True),
            ], gap="xs", wrap="nowrap"),
        ],
        justify="space-between", h="100%", px="md", wrap="nowrap",
    )
)

navbar = dmc.AppShellNavbar(
    dmc.ScrollArea(
        dmc.Stack([
            dmc.Stack(nav_links(), gap=2),
            dmc.Divider(),
            filter_panel(),
        ], gap="lg"),
        type="scroll",
    ),
    p="md",
)

app.layout = dmc.MantineProvider(
    [
        dcc.Location(id="url", refresh="callback-nav"),
        dcc.Store(id="filters", data=data.DEFAULT_FILTERS),
        dcc.Store(id="ui-noop"),  # dummy output for browser-only callbacks
        dmc.AppShell(
            [header, navbar, dmc.AppShellMain(dmc.Container(dash.page_container, size="xl", px={"base": 0, "sm": "md"}))],
            id="appshell", header={"height": 60}, padding="lg",
            navbar={"width": 290, "breakpoint": "md", "collapsed": {"mobile": True}},
        ),
    ],
    theme=mantine_theme(), defaultColorScheme="auto",  # follow the OS setting until the user toggles
)


# ---- Callbacks: navigation ------------------------------------------------------------------------------------------

@callback(Output("appshell", "navbar"), Input("burger", "opened"), State("appshell", "navbar"))
def toggle_navbar(opened, navbar_cfg):
    navbar_cfg["collapsed"] = {"mobile": not opened}
    return navbar_cfg


@callback(Output({"type": "nav", "index": ALL}, "href"), Output({"type": "nav", "index": ALL}, "active"),
          Input("url", "pathname"), Input("url", "search"), State({"type": "nav", "index": ALL}, "id"))
def update_nav(pathname, search, ids):
    """Keep the current filters (the query string) on every link, and highlight the current page."""
    paths = [i["index"] for i in ids]
    return [f"{p}{search or ''}" for p in paths], [p == pathname for p in paths]


# ---- Callbacks: global filters <-> URL ------------------------------------------------------------------------------

@callback(Output("f-months", "value"), Output("f-states", "value"), Output("f-cats", "value"),
          Output("filters", "data"), Output("url", "search"),
          Input("url", "search"), Input("f-months", "value"), Input("f-states", "value"), Input("f-cats", "value"),
          State("filters", "data"))
def sync_filters(search, months, states, cats, current_filters):
    """Keep the filter controls, the shared filter store and the URL in step.

    One callback handles both directions (Dash doesn't allow two callbacks that feed each other):
    - the URL changed (page load, a shared link, back/forward): set the controls and the store from the URL;
    - a control changed: update the store and write the filters into the URL.
    """
    if ctx.triggered_id in (None, "url"):
        f = data.filters_from_query(search)
        new = ([f"{f['start']}-01", f"{f['end']}-01"], f["states"], f["categories"])
        current = ([m[:7] + "-01" if m else m for m in (months or [])], states or [], cats or [])
        controls = tuple(no_update if a == b else a for a, b in zip(new, current))
        return (*controls, f if f != current_filters else no_update, no_update)
    if not months or len(months) < 2 or not months[0] or not months[1]:
        return no_update, no_update, no_update, no_update, no_update  # only the start of the range picked so far
    f = {"start": months[0][:7], "end": months[1][:7], "states": states or [], "categories": cats or []}
    query = data.query_from_filters(f)
    # Only write what actually changed, so charts don't redraw for nothing
    return (no_update, no_update, no_update, f if f != current_filters else no_update,
            query if query != (search or "") else no_update)


@callback(Output("f-months", "value", allow_duplicate=True), Output("f-states", "value", allow_duplicate=True),
          Output("f-cats", "value", allow_duplicate=True), Input("f-reset", "n_clicks"), prevent_initial_call=True)
def reset_filters(_):
    d = data.DEFAULT_FILTERS
    return [f"{d['start']}-01", f"{d['end']}-01"], [], []


# Close a filter dropdown after each pick. Mantine's MultiSelect stays open by design (for picking several items in a
# row); here one pick is usually the intent. The callback runs in the browser (clientside, no server round-trip) and
# sends the input an Escape key, which is how Mantine itself closes the dropdown. Picking more is one click away.
app.clientside_callback(
    """
    function(states, cats) {
        const id = window.dash_clientside.callback_context.triggered_id;
        const input = id && document.getElementById(id);
        if (input) {
            input.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
        }
        return window.dash_clientside.no_update;
    }
    """,
    Output("ui-noop", "data"), Input("f-states", "value"), Input("f-cats", "value"), prevent_initial_call=True,
)


@callback(Output("f-states", "placeholder"), Output("f-cats", "placeholder"),
          Input("f-states", "value"), Input("f-cats", "value"))
def filter_placeholders(states, cats):
    """Show 'All …' only while nothing is selected."""
    return ("Add a state" if states else "All states"), ("Add a category" if cats else "All categories")


@callback(Output("f-summary", "children"), Input("filters", "data"))
def filter_summary(f):
    n = len(data.filter_orders(f))
    return f"{n:,} orders match"


if __name__ == "__main__":
    app.run(debug=True)
