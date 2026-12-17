"""The data layer: the Parquet exports, the integer widening, and the global filters (dashboard/data.py)."""
import pandas as pd
import pytest

from dashboard import data


def test_every_export_in_the_manifest_exists_with_its_row_count():
    files = data.manifest()["files"]
    assert len(files) == 13
    for name, info in files.items():
        df = pd.read_parquet(data.DATA_DIR / name)
        assert len(df) == info["rows"], name
        assert df.shape[1] == info["columns"], name


def test_small_integers_are_widened_on_load():
    # The files store counts as int8/int16; arithmetic on those overflows silently, so load() widens them.
    for name in data.manifest()["files"]:
        df = data.load(name.removesuffix(".parquet"))
        small = [c for c in df.columns if pd.api.types.is_integer_dtype(df[c]) and df[c].dtype.itemsize < 8]
        assert small == [], f"{name}: {small}"


def test_headline_numbers_match_the_notebooks():
    orders = data.filter_orders(data.DEFAULT_FILTERS)
    assert len(orders) == 96_203                                   # delivered orders, Jan 2017 - Aug 2018
    assert orders["revenue"].sum() == pytest.approx(13_179_777.95)  # item prices, R$
    assert orders["customer_key"].nunique() == 93_096               # people (customer_unique_id), not order ids


def test_rfm_scores_are_1_to_5_and_ties_share_a_score():
    # v_rfm scores with CEIL(5 * CUME_DIST()); NTILE used to split tied customers between two scores at random.
    rfm = data.load("rfm")
    for score, by in (("r_score", "last_purchase"), ("m_score", "monetary")):
        assert rfm[score].between(1, 5).all()
        assert (rfm.groupby(by)[score].nunique() == 1).all(), f"tied {by} values split across {score}"
        assert rfm[score].value_counts(normalize=True).between(0.18, 0.22).all()  # still roughly fifths


@pytest.mark.parametrize("filters", [
    data.DEFAULT_FILTERS,
    {"start": "2017-06", "end": "2018-03", "states": ["SP", "RJ"], "categories": ["health_beauty"]},
])
def test_filters_survive_a_round_trip_through_the_url(filters):
    assert data.filters_from_query(data.query_from_filters(filters)) == filters


def test_default_filters_give_a_clean_url():
    assert data.query_from_filters(data.DEFAULT_FILTERS) == ""


def test_unknown_values_in_a_shared_link_are_ignored():
    f = data.filters_from_query("?state=SP,XX&cat=not_a_category")
    assert f["states"] == ["SP"]
    assert f["categories"] == []


def test_month_bounds_are_clamped_to_the_window_and_put_in_order():
    assert data.month_bounds({"start": "2016-01", "end": "2019-12"}) == (data.WINDOW_START, data.WINDOW_END)
    assert data.month_bounds({"start": "2018-03", "end": "2017-06"}) == (pd.Timestamp("2017-06"), pd.Timestamp("2018-03"))


def test_filter_orders_applies_every_filter():
    f = {"start": "2017-06", "end": "2018-03", "states": ["SP", "RJ"], "categories": ["health_beauty"]}
    df = data.filter_orders(f)
    assert not df.empty
    assert set(df["customer_state"].astype(str)) <= {"SP", "RJ"}
    assert set(df["main_category"].astype(str)) == {"health_beauty"}
    assert df["purchase_month"].between(pd.Timestamp("2017-06"), pd.Timestamp("2018-03")).all()
    # use_dates=False keeps every month, for month-over-month comparisons
    assert len(data.filter_orders(f, use_dates=False)) > len(df)


def test_describe_filters():
    assert data.describe_filters(data.DEFAULT_FILTERS) == "Jan 2017 – Aug 2018 · all states · all categories"
    f = {"start": "2018-01", "end": "2018-02", "states": ["SP"], "categories": ["a", "b", "c"]}
    assert data.describe_filters(f) == "Jan 2018 – Feb 2018 · SP · 3 categories"
