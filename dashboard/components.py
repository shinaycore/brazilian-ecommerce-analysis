"""Reusable building blocks, so every page looks and behaves the same."""
import dash_mantine_components as dmc
from dash import dcc, html
from dash_iconify import DashIconify

GRAPH_CONFIG = {
    "displaylogo": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d", "toggleSpikelines"],
    "toImageButtonOptions": {"format": "png", "scale": 2},  # the camera button downloads a sharp PNG
}


# A chart's figure before its callback has run. Plotly's default is a white plot, which flashes on dark pages;
# this one is transparent and empty.
EMPTY_FIGURE = {"data": [], "layout": {"paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
                                       "xaxis": {"visible": False}, "yaxis": {"visible": False}}}


def loading(children, min_height: int | None = None) -> dcc.Loading:
    """While a callback updates the children, keep them visible but faded and blurred, with a small spinner on top.
    The CSS class 'loading-wrap' animates the fade back when loading ends. delay_show avoids a flicker on fast updates."""
    return dcc.Loading(
        children,
        overlay_style={"visibility": "visible", "opacity": 0.4, "filter": "blur(2px)"},
        custom_spinner=dmc.Loader(type="dots", size="md", color="gruvorange"),
        delay_show=120,
        parent_className="loading-wrap",
        parent_style={"minHeight": min_height} if min_height else None,
    )


def icon(name: str, size: int = 18, **kwargs) -> DashIconify:
    """A Tabler icon, e.g. icon('chart-line')."""
    return DashIconify(icon=f"tabler:{name}", width=size, height=size, **kwargs)


def page_header(title: str, subtitle: str, icon_name: str, right=None) -> dmc.Group:
    return dmc.Group(
        [
            dmc.Group([
                dmc.ThemeIcon(icon(icon_name, 22), size=44, radius="md", variant="light"),
                html.Div([dmc.Title(title, order=2), dmc.Text(subtitle, c="dimmed", size="sm")]),
            ], gap="md", wrap="nowrap"),
            right,
        ],
        justify="space-between", align="center", mb="lg", className="fade-in",
    )


def count_up(value: float, text: str, fmt: str) -> html.Span:
    """A number that counts up when it appears (assets/countup.js). The final text is rendered by the server,
    so it is correct even without JavaScript or for users who prefer reduced motion."""
    return html.Span(text, className="countup kpi-value", **{"data-value": value, "data-format": fmt})


def kpi_card(label: str, value: float, text: str, fmt: str, icon_name: str,
             delta: float | None = None, delta_label: str = "", good_when_up: bool = True,
             delta_fmt: str = "{:+.1f}%") -> dmc.Card:
    """delta_fmt sets the unit of the change: '{:+.1f}%' (percent change), '{:+.1f} pts', '{:+.2f}★'."""
    badge = None
    if delta is not None:
        up = delta >= 0
        good = up == good_when_up
        badge = dmc.Badge(
            delta_fmt.format(delta), variant="light", color="teal" if good else "red",
            className="delta-good" if good else "delta-bad",  # light-mode text colours with enough contrast
            leftSection=icon("arrow-up-right" if up else "arrow-down-right", 12), size="sm",
        )
    return dmc.Card(
        [
            dmc.Group([icon(icon_name, 16, className="kpi-icon"), dmc.Text(label, size="xs", c="dimmed", fw=500, truncate=True)],
                      gap=6, wrap="nowrap"),
            html.Div(count_up(value, text, fmt), className="kpi-number"),
            dmc.Group([badge, dmc.Text(delta_label, size="xs", c="dimmed")], gap=6) if badge else
            dmc.Text(delta_label, size="xs", c="dimmed"),
        ],
        className="card-hover fade-in",
    )


def csv_button(graph_id: str, filename: str) -> dmc.Tooltip:
    """Download the data a chart is drawn from, as CSV. Runs in the browser (assets/export.js reads the chart's
    traces), so no server callback is needed per chart."""
    return dmc.Tooltip(
        dmc.ActionIcon(icon("download", 16), variant="subtle", color="gray", size="lg", className="csv-export",
                       **{"data-graph": graph_id, "data-filename": filename,
                          "aria-label": f"Download the data behind this chart as CSV"}),
        label="Download data (CSV)", withArrow=True)


def slug(text: str) -> str:
    return "olist_" + "".join(c if c.isalnum() else "_" for c in text.lower()).strip("_").replace("__", "_")[:40]


def chart_card(title: str, graph_id: str, insight_id: str | None = None, height: int = 340,
               controls=None, note: str | None = None, csv_id: str | None = None) -> dmc.Card:
    """A titled card with an insight line (filled by a callback), the chart, optional controls and a CSV button.
    csv_id: a server-side download with more columns than the chart shows; otherwise the chart's own data."""
    header_right = []
    if controls is not None:
        header_right.append(controls)
    if not csv_id:
        header_right.append(csv_button(graph_id, slug(title)))
    if csv_id:
        header_right.append(dmc.Tooltip(
            dmc.ActionIcon(icon("download", 16), id=csv_id, variant="subtle", color="gray", size="lg",
                           **{"aria-label": f"Download data for {title} as CSV"}),
            label="Download CSV", withArrow=True))
        header_right.append(dcc.Download(id=f"{csv_id}-file"))
    return dmc.Card(
        [
            dmc.Group([dmc.Text(title, fw=650, size="md"), dmc.Group(header_right, gap="xs")],
                      justify="space-between", align="center", wrap="nowrap"),
            loading([
                dmc.Text(id=insight_id, size="sm", c="dimmed", mt=2, className="insight") if insight_id else None,
                dcc.Graph(id=graph_id, figure=EMPTY_FIGURE, config=GRAPH_CONFIG, style={"height": height}),
            ]),
            dmc.Text(note, size="xs", c="dimmed", mt="xs") if note else None,
        ],
        className="card-hover fade-in",
    )


def no_data(fig, scheme, message: str = "No orders match these filters."):
    """An empty chart with a centred message, for filters that leave nothing to show."""
    from dashboard.theme import style  # local import: theme registers Plotly templates on import
    fig.add_annotation(text=message, showarrow=False, xref="paper", yref="paper", x=0.5, y=0.5,
                       font=dict(size=13))
    fig.update_layout(xaxis=dict(visible=False), yaxis=dict(visible=False))
    return style(fig, scheme)


def fixed_badge(text: str = "Not affected by filters") -> dmc.Badge:
    """Marks a chart built from a pre-aggregated view that the global filters can't change."""
    return dmc.Badge(text, variant="outline", color="gray", size="sm", leftSection=icon("lock", 12))
