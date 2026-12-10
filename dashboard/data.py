"""Load the Parquet exports (data/processed/, written by src/export_views.py) and apply the global filters.

Each file is read once per process and kept in memory (lru_cache): the whole dataset is ~5 MB, so every callback can
filter and aggregate in pandas in milliseconds without a database.
"""
import json
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qs, urlencode

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"

WINDOW_START, WINDOW_END = pd.Timestamp("2017-01-01"), pd.Timestamp("2018-08-01")  # first and last month


@lru_cache(maxsize=None)
def load(name: str) -> pd.DataFrame:
    """Read one export. The files store counts in small integer types (int8/int16) to stay small on disk, but NumPy
    arithmetic keeps those types and overflows silently (100 * an int8 of 84 wraps around), so they are widened to
    int64 here, once, before any page computes with them."""
    df = pd.read_parquet(DATA_DIR / f"{name}.parquet")
    small_ints = [c for c in df.columns if pd.api.types.is_integer_dtype(df[c]) and df[c].dtype.itemsize < 8]
    return df.astype({c: "int64" for c in small_ints})


@lru_cache(maxsize=1)
def brazil_states() -> dict:
    """State borders for maps (simplified by src/simplify_geojson.py). Each feature's id is the state code."""
    return json.loads((Path(__file__).resolve().parent / "geo" / "brazil_states.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def state_names() -> dict:
    return {f["id"]: f["properties"]["name"] for f in brazil_states()["features"]}


@lru_cache(maxsize=1)
def manifest() -> dict:
    return json.loads((DATA_DIR / "manifest.json").read_text(encoding="utf-8"))


def orders() -> pd.DataFrame:
    return load("orders")


@lru_cache(maxsize=1)
def state_options() -> list[str]:
    return sorted(orders()["customer_state"].astype(str).unique())


@lru_cache(maxsize=1)
def category_options() -> list[str]:
    rev = orders().groupby("main_category", observed=True)["revenue"].sum().sort_values(ascending=False)
    return [str(c) for c in rev.index]  # biggest first, so the dropdown starts with the useful ones


# ---- Global filters -------------------------------------------------------------------------------------------------
# A filter dict looks like {"start": "2017-01", "end": "2018-08", "states": ["SP"], "categories": []}.
# Empty lists mean "all". The same dict is written to the URL query string so a link reproduces the view.

DEFAULT_FILTERS = {"start": "2017-01", "end": "2018-08", "states": [], "categories": []}


def filters_from_query(search: str | None) -> dict:
    q = parse_qs((search or "").lstrip("?"))
    f = dict(DEFAULT_FILTERS)
    if q.get("start"):
        f["start"] = q["start"][0]
    if q.get("end"):
        f["end"] = q["end"][0]
    f["states"] = [s for s in q.get("state", [""])[0].split(",") if s in state_options()]
    f["categories"] = [c for c in q.get("cat", [""])[0].split(",") if c in category_options()]
    return f


def query_from_filters(f: dict) -> str:
    q = {}
    if f.get("start") and f["start"] != DEFAULT_FILTERS["start"]:
        q["start"] = f["start"]
    if f.get("end") and f["end"] != DEFAULT_FILTERS["end"]:
        q["end"] = f["end"]
    if f.get("states"):
        q["state"] = ",".join(f["states"])
    if f.get("categories"):
        q["cat"] = ",".join(f["categories"])
    return f"?{urlencode(q, safe=',')}" if q else ""


def month_bounds(f: dict | None) -> tuple[pd.Timestamp, pd.Timestamp]:
    f = f or DEFAULT_FILTERS
    start = max(pd.Timestamp(f.get("start") or DEFAULT_FILTERS["start"]), WINDOW_START)
    end = min(pd.Timestamp(f.get("end") or DEFAULT_FILTERS["end"]), WINDOW_END)
    return (start, end) if start <= end else (end, start)


def filter_orders(f: dict | None, use_dates: bool = True) -> pd.DataFrame:
    """Orders matching the global filters. use_dates=False keeps every month (for month-over-month comparisons)."""
    f = f or DEFAULT_FILTERS
    df = orders()
    mask = pd.Series(True, index=df.index)
    if use_dates:
        start, end = month_bounds(f)
        mask &= df["purchase_month"].between(start, end)
    if f.get("states"):
        mask &= df["customer_state"].isin(f["states"])
    if f.get("categories"):
        mask &= df["main_category"].isin(f["categories"])
    return df[mask]


def describe_filters(f: dict | None) -> str:
    """A short human-readable summary, e.g. 'Jan 2017 – Aug 2018 · SP, RJ · all categories'."""
    f = f or DEFAULT_FILTERS
    start, end = month_bounds(f)
    states = ", ".join(f["states"]) if f.get("states") else "all states"
    cats = (f"{len(f['categories'])} categories" if len(f.get("categories", [])) > 2
            else ", ".join(f["categories"]) if f.get("categories") else "all categories")
    return f"{start:%b %Y} – {end:%b %Y} · {states} · {cats}"
