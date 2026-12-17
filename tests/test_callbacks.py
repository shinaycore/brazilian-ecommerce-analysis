"""Every server callback runs: on page load, under every filter case, at the ends of every slider, for every option
of every toggle, in both themes. Then the interactions (URL <-> filters, clicks, downloads) and the statistics that
must match the notebooks."""
import re

import pytest

from dashboard import data
from tests.helpers import FILTER_CASES, get_client, has_data, parse_outputs, short_name, text_of

CLIENT = get_client()
# Pattern-matching callbacks (the nav links) take lists of ids; they get a direct test below instead.
ON_LOAD = [d for d in CLIENT.deps if not d["prevent_initial_call"] and "ALL" not in d["output"]]
USES_FILTERS = [d for d in ON_LOAD if {"id": "filters", "property": "data"} in d["inputs"]]
THEMED = [d for d in ON_LOAD if {"id": "theme-toggle", "property": "computedColorScheme"} in d["inputs"]
          and any(o["property"] == "figure" for o in parse_outputs(d["output"]))]


# A number that failed to compute, as Python would print it: "nan%", "R$ inf", "NaN". The data-value attribute of a
# count-up span may legitimately hold NaN (the text next to it shows a dash), so that attribute is left out.
NOT_A_NUMBER = re.compile(r'(?<!"data-value": )\b(nan|NaN|inf|-inf)\b')


def figures(response: dict) -> dict:
    return {cid: props["figure"] for cid, props in response.items() if "figure" in props}


def by_name(deps):
    return pytest.mark.parametrize("dep", deps, ids=[short_name(d) for d in deps])


# ---- Every callback, every input --------------------------------------------------------------------------------

@by_name(ON_LOAD)
def test_every_callback_runs_on_page_load_and_draws_its_charts(dash_client, dep):
    _, response = dash_client.run(dep)
    for cid, fig in figures(response).items():
        assert has_data(fig), f"{cid} is empty with the default filters"


@pytest.mark.parametrize("case", FILTER_CASES)
@by_name(USES_FILTERS)
def test_every_filtered_callback_handles_every_filter_case(dash_client, dep, case):
    _, response = dash_client.run(dep, {("filters", "data"): FILTER_CASES[case]})
    for cid, props in response.items():
        if "figure" not in props:  # KPI cards, insights, tables: what the user reads
            assert not NOT_A_NUMBER.search(text_of(props)), f"{cid} shows NaN/inf for the '{case}' filters"
    for cid, fig in figures(response).items():
        if case in ("all", "typical"):
            assert has_data(fig), f"{cid} is empty for the '{case}' filters"
        if case == "no_orders" and cid != "geo-map":  # the map ignores the state filter: see the test below
            assert not has_data(fig), f"{cid} draws data although no orders match"


@by_name(USES_FILTERS)
def test_with_no_matching_orders_every_insight_says_so(dash_client, dep):
    """Not a made-up summary of nothing ('1 of 0 categories make 80%'): a blank, or a plain message."""
    _, response = dash_client.run(dep, {("filters", "data"): FILTER_CASES["no_orders"]})
    for cid, props in response.items():
        if cid.endswith(("-insight", "-kpis")) and cid != "geo-map-insight":  # the map shows every state
            shown = text_of(props)
            assert props["children"] == "" or "No " in shown or "Too few" in shown, f"{cid}: {shown[:120]}"


def test_the_map_shows_every_state_and_outlines_the_selected_ones(dash_client):
    # By design: the map drops the state filter, so the other states stay visible and clickable.
    f = {**data.DEFAULT_FILTERS, "states": ["AC"], "categories": ["art"]}  # no orders in AC for this category
    _, r = dash_client.run(CLIENT.dep("geo-map", "figure"), {("filters", "data"): f})
    base, values = r["geo-map"]["figure"]["data"][:2]
    assert len(base["locations"]) == 27                     # every state, drawn underneath
    widths = dict(zip(values["locations"], values["marker"]["line"]["width"]))
    assert widths.pop("AC", 3) == 3 and set(widths.values()) == {0.8}  # only the selected state has a thick outline


def slider_cases():
    sliders = {cid: c for cid, c in CLIENT.components.items() if type(c).__name__ == "Slider"}
    cases = []
    for dep in ON_LOAD:
        for i in dep["inputs"]:
            if i["id"] in sliders and i["property"] == "value":
                s = sliders[i["id"]]
                cases += [pytest.param(dep, i["id"], v, id=f"{short_name(dep)}-{i['id']}={v}") for v in (s.min, s.max)]
    return cases


@pytest.mark.parametrize("dep, slider, value", slider_cases())
def test_every_slider_works_at_both_ends(dash_client, dep, slider, value):
    dash_client.run(dep, {(slider, "value"): value}, changed=[(slider, "value")])


def option_cases():
    """Toggles and selects on the pages (not the sidebar filters, tested below), with each of their options."""
    cases = []
    for dep in ON_LOAD:
        for i in dep["inputs"]:
            c = CLIENT.components.get(i["id"])
            options = getattr(c, "data", None) if c is not None and not i["id"].startswith("f-") else None
            if i["property"] == "value" and isinstance(options, list):
                for o in options:
                    v = o["value"] if isinstance(o, dict) else o
                    cases.append(pytest.param(dep, i["id"], v, id=f"{short_name(dep)}-{i['id']}={v}"))
    return cases


@pytest.mark.parametrize("dep, control, value", option_cases())
def test_every_option_of_every_toggle_works(dash_client, dep, control, value):
    _, response = dash_client.run(dep, {(control, "value"): value}, changed=[(control, "value")])
    for cid, fig in figures(response).items():
        assert has_data(fig), f"{cid} is empty for {control}={value}"


@by_name(THEMED)
def test_charts_are_restyled_for_the_dark_theme(dash_client, dep):
    _, light = dash_client.run(dep, {("theme-toggle", "computedColorScheme"): "light"})
    _, dark = dash_client.run(dep, {("theme-toggle", "computedColorScheme"): "dark"})
    for cid in figures(light):
        assert light[cid]["figure"]["layout"] != dark[cid]["figure"]["layout"], cid


# ---- Filters: sidebar <-> store <-> URL ------------------------------------------------------------------------

SYNC = CLIENT.dep("filters", "data")


def test_a_shared_link_sets_the_filters_and_the_controls(dash_client):
    _, r = dash_client.run(SYNC, {("url", "search"): "?start=2017-06&state=SP,RJ&cat=health_beauty"},
                           changed=[("url", "search")])
    assert r["filters"]["data"] == {"start": "2017-06", "end": "2018-08", "states": ["SP", "RJ"],
                                    "categories": ["health_beauty"]}
    assert r["f-months"]["value"] == ["2017-06-01", "2018-08-01"]
    assert r["f-states"]["value"] == ["SP", "RJ"]
    assert "url" not in r  # the URL is the source here, so it isn't written back


def test_picking_a_filter_updates_the_store_and_the_url(dash_client):
    _, r = dash_client.run(SYNC, {("f-states", "value"): ["SP"]}, changed=[("f-states", "value")])
    assert r["filters"]["data"]["states"] == ["SP"]
    assert r["url"]["search"] == "?state=SP"


def test_half_a_date_range_changes_nothing_yet(dash_client):
    _, r = dash_client.run(SYNC, {("f-months", "value"): ["2017-03-01", None]}, changed=[("f-months", "value")])
    assert r == {}  # every output is no_update, so Dash sends no changes


def test_reset_restores_the_default_filters(dash_client):
    reset = next(d for d in CLIENT.deps if d["inputs"] == [{"id": "f-reset", "property": "n_clicks"}])
    _, r = dash_client.run(reset, {("f-reset", "n_clicks"): 1})
    assert r == {"f-months": {"value": ["2017-01-01", "2018-08-01"]}, "f-states": {"value": []}, "f-cats": {"value": []}}


def test_the_sidebar_counts_matching_orders(dash_client):
    _, r = dash_client.run(CLIENT.dep("f-summary"))
    assert r["f-summary"]["children"] == "96,203 orders match"


def test_navigation_links_keep_the_filters_and_mark_the_current_page():
    from dashboard.app import update_nav  # pattern-matching ids, so called directly rather than over HTTP
    ids = [{"type": "nav", "index": p} for p in ("/", "/delivery")]
    assert update_nav("/delivery", "?state=SP", ids) == (["/?state=SP", "/delivery?state=SP"], [False, True])


# ---- Clicks and downloads --------------------------------------------------------------------------------------

@pytest.mark.parametrize("before, after", [([], ["SP"]), (["RJ"], ["RJ", "SP"]), (["SP", "RJ"], ["RJ"])])
def test_clicking_a_state_on_the_map_toggles_it_in_the_filters(dash_client, before, after):
    dep = next(d for d in CLIENT.deps if d["inputs"] == [{"id": "geo-map", "property": "clickData"}])
    _, r = dash_client.run(dep, {("geo-map", "clickData"): {"points": [{"location": "SP"}]},
                                 ("f-states", "value"): before})
    assert r["f-states"]["value"] == after


def test_clicking_an_rfm_segment_filters_the_customer_table(dash_client):
    pick = CLIENT.dep("cu-segment")
    click = {("cu-rfm", "clickData"): {"points": [{"label": "Champions"}]}}
    _, r = dash_client.run(pick, click)
    assert r["cu-segment"]["data"] == "Champions"
    _, r = dash_client.run(pick, {**click, ("cu-segment", "data"): "Champions"})
    assert r["cu-segment"]["data"] is None  # a second click clears it

    _, table = dash_client.run(CLIENT.dep("cu-table", "rowData"), {("cu-segment", "data"): "Champions"})
    rows = table["cu-table"]["rowData"]
    assert rows and {row["segment"] for row in rows} == {"Champions"}
    champions = (data.load("rfm")["segment"] == "Champions").sum()
    assert table["cu-table-caption"]["children"].startswith(f"{champions:,} customers in this segment")


@pytest.mark.parametrize("button, file, rows", [("ov-trend-csv", "olist_monthly.csv", 20),
                                                ("cu-cohorts-csv", "olist_cohorts.csv", 20)])
def test_csv_downloads_hold_one_row_per_month(dash_client, button, file, rows):
    _, r = dash_client.run(CLIENT.dep(f"{button}-file"), {(button, "n_clicks"): 1})
    download = r[f"{button}-file"]["data"]
    assert download["filename"] == file
    assert len(download["content"].strip().splitlines()) == rows + 1  # plus the header


# ---- Numbers that must match the notebooks ---------------------------------------------------------------------

@pytest.mark.parametrize("output, expected", [
    ("dl-tests", ["δ = -0.64", "V = 0.136"]),           # notebook 04: Cliff's delta, Cramér's V at 1 day late
    ("se-kpis", ["0.79", "67%"]),                        # notebook 05: seller Gini, top 10% of sellers' revenue share
    ("mo-pr-insight", ["0.312–0.316", "0.174"]),         # notebook 06: PR-AUC of the three models, at dispatch
    ("mo-impact", ["37%", "R$ 129"]),                    # notebook 06: top 10% riskiest orders, break-even cost
])
def test_statistics_match_the_notebooks(dash_client, output, expected):
    _, r = dash_client.run(CLIENT.dep(output))
    shown = text_of(r[output])
    for value in expected:
        assert value in shown, f"{output} should show {value}"
