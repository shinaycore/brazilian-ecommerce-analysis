"""Shared chart style for the notebooks, so every figure in the project looks the same.

Usage in a notebook:
    from src import viz
    viz.use_style()
    fig, ax = plt.subplots()
    ...
    viz.save(fig, "01_missing_values")

Colours follow one rule each: a single series uses BLUE; categories take SERIES in this
fixed order (never cycled, never re-ordered by rank); "excluded / background" is NEUTRAL.
"""
import matplotlib as mpl
import matplotlib.pyplot as plt

from src.db import REPO_ROOT

FIG_DIR = REPO_ROOT / "reports" / "figures"

# Categorical colours in their fixed order (validated for colour-blind separation).
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
BLUE, ORANGE = SERIES[0], SERIES[1]
NEUTRAL = "#c2c2c2"     # excluded or background marks
INK = "#191919"         # titles, values
INK_2 = "#666666"       # axis labels, ticks, notes
GRID = "#e7e7e7"
AXIS = "#c2c2c2"


def use_style() -> None:
    """Quiet axes and gridlines, so the data carries the colour."""
    mpl.rcParams.update({
        "figure.figsize": (9, 4.5),
        "figure.dpi": 110,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "font.family": "sans-serif",
        "font.sans-serif": ["Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"],
        "font.size": 10.5,
        "text.color": INK,
        "axes.titlesize": 13,
        "axes.titleweight": "semibold",
        "axes.titlelocation": "left",
        "axes.titlepad": 12,
        "axes.labelcolor": INK_2,
        "axes.labelsize": 10,
        "axes.edgecolor": AXIS,
        "axes.linewidth": 0.8,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.grid.axis": "y",
        "axes.axisbelow": True,
        "axes.prop_cycle": mpl.cycler(color=SERIES),
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": INK_2,
        "ytick.color": INK_2,
        "xtick.labelsize": 9.5,
        "ytick.labelsize": 9.5,
        "legend.frameon": False,
        "lines.linewidth": 2,
    })


def note(ax, text: str) -> None:
    """Put a caveat on the chart itself (bottom left, under the axis), so it travels with the image."""
    ax.annotate(text, xy=(0, 0), xycoords="axes fraction", xytext=(0, -38), textcoords="offset points",
                fontsize=9, color=INK_2, ha="left", va="top")


def save(fig, name: str) -> None:
    """Save a figure to reports/figures/<name>.png for the README and the findings memo."""
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_DIR / f"{name}.png", dpi=150, bbox_inches="tight", facecolor="white")
