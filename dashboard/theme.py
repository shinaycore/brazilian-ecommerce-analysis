"""Gruvbox theme for the dashboard: one place for every colour, used by Mantine components and Plotly charts.

Chart colours keep Gruvbox's hues but are adjusted in lightness/chroma so they pass a colour-blind and legibility check
on both surfaces (see docs/decisions.md, "Dashboard design"). Page colours (backgrounds, text) are Gruvbox's own.
"""
import copy

import plotly.graph_objects as go
import plotly.io as pio

MODES = ("light", "dark")

# Page colours: Gruvbox's own values. Also defined as CSS variables in assets/style.css (keep the two in step).
SURFACE = {
    "light": {"bg": "#f2e5bc", "card": "#f9f5d7", "card_2": "#ebdbb2", "border": "#d5c4a1",
              "text": "#3c3836", "muted": "#685e56", "accent": "#af3a03"},  # muted: 4.6:1, see style.css
    "dark": {"bg": "#1d2021", "card": "#282828", "card_2": "#32302f", "border": "#3c3836",
             "text": "#ebdbb2", "muted": "#a89984", "accent": "#fe8019"},
}

# Categorical series, in a fixed order (blue first). Validated: lightness band, chroma, colour-blind separation.
SERIES = {
    "light": ["#01889f", "#af3a03", "#327e52", "#8f3f71", "#af7107"],
    "dark": ["#009298", "#d65d0e", "#649e67", "#b16286", "#c88b05"],
}
# Status colours: red is reserved for "bad" (late delivery, 1-2 star review); never used as a series colour.
BAD = {"light": "#9d0006", "dark": "#fb4934"}
NEUTRAL = {"light": "#a89984", "dark": "#7c6f64"}
# Sequential ramps (one hue, light to dark in light mode; dark to light in dark mode, so "more" always stands out).
SEQUENTIAL = {
    "light": ["#7ab8b3", "#4a9c9b", "#22818a", "#0b5f66"],
    "dark": ["#2f7a78", "#3f9c98", "#6dbcb2", "#a6dccf"],
}

FONT = "Inter, system-ui, -apple-system, Segoe UI, sans-serif"
MONO = "JetBrains Mono, ui-monospace, Consolas, monospace"


def mantine_theme() -> dict:
    """Theme for dmc.MantineProvider. Mantine needs 10 shades per custom colour (index 0 = lightest)."""
    return {
        "fontFamily": FONT,
        "fontFamilyMonospace": MONO,
        "headings": {"fontFamily": FONT, "fontWeight": "650"},
        "primaryColor": "gruvorange",
        "primaryShade": {"light": 7, "dark": 5},
        "autoContrast": True,  # Mantine picks black or white text on filled components
        "defaultRadius": "md",
        "colors": {
            "gruvorange": ["#fff1e6", "#ffdcc4", "#fdbe93", "#fb9d5f", "#fe8019",
                           "#e8700f", "#d65d0e", "#af3a03", "#8a2e02", "#662201"],
            # Mantine draws dark mode from the "dark" scale: 0 = text ... 7 = body. These are Gruvbox's dark greys.
            "dark": ["#ebdbb2", "#d5c4a1", "#bdae93", "#a89984", "#928374",
                     "#665c54", "#3c3836", "#282828", "#1d2021", "#141617"],
        },
        "components": {
            "Card": {"defaultProps": {"withBorder": True, "shadow": "xs", "radius": "lg", "padding": "lg"}},
            "Paper": {"defaultProps": {"radius": "lg"}},
        },
    }


def _template(mode: str) -> go.layout.Template:
    s = SURFACE[mode]
    t = copy.deepcopy(pio.templates["plotly_white"])
    t.layout.update(
        font=dict(family=FONT, size=13, color=s["text"]),
        title=dict(font=dict(size=15, color=s["text"]), x=0, xanchor="left"),
        paper_bgcolor="rgba(0,0,0,0)",  # transparent: the card behind the chart shows through
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=SERIES[mode],
        margin=dict(l=8, r=8, t=24, b=8),
        hoverlabel=dict(bgcolor=s["card_2"], bordercolor=s["border"], font=dict(family=FONT, color=s["text"])),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, bgcolor="rgba(0,0,0,0)",
                    font=dict(color=s["muted"])),
        xaxis=dict(gridcolor=s["border"], linecolor=s["border"], zerolinecolor=s["border"], showgrid=False,
                   tickfont=dict(color=s["muted"]), title=dict(font=dict(color=s["muted"]))),
        yaxis=dict(gridcolor=s["border"], linecolor=s["border"], zerolinecolor=s["border"], gridwidth=1,
                   tickfont=dict(color=s["muted"]), title=dict(font=dict(color=s["muted"]))),
        colorscale=dict(sequential=[[i / 3, c] for i, c in enumerate(SEQUENTIAL[mode])]),
        separators=".,",
    )
    return t


TEMPLATES = {mode: _template(mode) for mode in MODES}
for _mode, _t in TEMPLATES.items():
    pio.templates[f"gruvbox_{_mode}"] = _t


def alpha(hex_color: str, a: float) -> str:
    """A hex colour with transparency, e.g. for area fills: alpha('#009298', 0.12)."""
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{a})"


def mode_of(scheme: str | None) -> str:
    """The theme toggle reports 'light' or 'dark' (None before it has mounted)."""
    return "light" if scheme == "light" else "dark"


def style(fig: go.Figure, scheme: str | None, height: int | None = None, animate: bool = True) -> go.Figure:
    """Apply the Gruvbox template for the current colour scheme. animate=True adds a short transition so bars and
    points glide to new values; turn it off for charts with a range slider (Plotly animates the slider window too,
    which looks like the slider moving on its own)."""
    fig.update_layout(template=f"gruvbox_{mode_of(scheme)}")
    if animate:
        fig.update_layout(transition=dict(duration=300, easing="cubic-in-out"))
    if height:
        fig.update_layout(height=height)
    return fig
