"""Test helpers: a client that runs Dash callbacks the way the browser does.

The browser never calls callback functions directly. It reads the list of callbacks from /_dash-dependencies, then
POSTs the current input values to /_dash-update-component and applies the response. DashClient does the same, so a
test covers the whole path: Dash's routing, `ctx.triggered_id`, the callback itself and the JSON it returns.

Inputs a test doesn't set get the value the component starts with in the page layout (a slider's `value`, a store's
`data`), so each test only spells out what it changes.
"""
import json
from functools import lru_cache

import dash
from dash.development.base_component import Component

from dashboard import data
from dashboard.app import app

# Values the browser computes and that the layout can't know.
BROWSER_DEFAULTS = {
    ("theme-toggle", "computedColorScheme"): "light",
    ("url", "pathname"): "/",
    ("url", "search"): "",
    ("_pages_location", "pathname"): "/",
    ("_pages_location", "search"): "",
}


def component_values(root) -> dict:
    """{(id, prop): value} for every component with an id under root, for each prop set in the layout."""
    values = {}
    nodes = [root] if isinstance(root, Component) else []
    nodes += [n for n in (root._traverse() if isinstance(root, Component) else []) if isinstance(n, Component)]
    for node in nodes:
        cid = getattr(node, "id", None)
        if not isinstance(cid, str):
            continue
        for prop in node._prop_names:
            if prop != "children" and getattr(node, prop, None) is not None:
                values[(cid, prop)] = getattr(node, prop)
    return values


def components_by_id(root) -> dict:
    return {n.id: n for n in root._traverse() if isinstance(n, Component) and isinstance(getattr(n, "id", None), str)}


def parse_outputs(key: str) -> list[dict]:
    """'..a.figure...b.children..' -> [{'id': 'a', 'property': 'figure'}, {'id': 'b', 'property': 'children'}]."""
    parts = key[2:-2].split("...") if key.startswith("..") else [key]
    return [{"id": p.rsplit(".", 1)[0], "property": p.rsplit(".", 1)[1]} for p in parts]


class DashClient:
    def __init__(self):
        self.http = app.server.test_client()
        self.http.get("/")  # the first request attaches the pages' callbacks to the app
        self.deps = [d for d in self.http.get("/_dash-dependencies").get_json() if not d["clientside_function"]]
        self.layouts = [app.layout] + [p["layout"] for p in dash.page_registry.values()]
        self.initial = {}
        self.components = {}
        for layout in self.layouts:
            self.initial.update(component_values(layout))
            self.components.update(components_by_id(layout))

    def dep(self, output_id: str, prop: str | None = None) -> dict:
        """The callback that writes output_id (and prop, if several callbacks write the same id)."""
        found = [d for d in self.deps
                 if any(o["id"] == output_id and (prop is None or o["property"].split("@")[0] == prop)
                        for o in parse_outputs(d["output"]))]
        assert len(found) == 1, f"expected one callback writing {output_id}.{prop}, found {len(found)}"
        return found[0]

    def value(self, cid: str, prop: str, overrides: dict):
        if (cid, prop) in overrides:
            return overrides[(cid, prop)]
        if (cid, prop) in self.initial:
            return self.initial[(cid, prop)]
        return BROWSER_DEFAULTS.get((cid, prop))

    def run(self, dep: dict, overrides: dict | None = None, changed: list[tuple] | None = None):
        """Run one callback. Returns (status code, {output id: {prop: value}}); 204 means it chose not to update."""
        overrides = overrides or {}
        outputs = parse_outputs(dep["output"])
        fill = lambda items: [dict(i, value=self.value(i["id"], i["property"], overrides)) for i in items]
        inputs = fill(dep["inputs"])
        changed = changed or [(i["id"], i["property"]) for i in dep["inputs"]]
        body = {"output": dep["output"], "outputs": outputs if len(outputs) > 1 else outputs[0],
                "inputs": inputs, "state": fill(dep["state"]),
                "changedPropIds": [f"{cid}.{prop}" for cid, prop in changed]}
        r = self.http.post("/_dash-update-component", json=body)
        assert r.status_code in (200, 204), f"{dep['output']} failed with {r.status_code}: {r.get_data(as_text=True)[:500]}"
        return r.status_code, (r.get_json()["response"] if r.status_code == 200 else {})

    def render_page(self, path: str, search: str = "") -> dict:
        _, response = self.run(self.dep("_pages_content"), {("_pages_location", "pathname"): path,
                                                            ("_pages_location", "search"): search})
        return response["_pages_content"]["children"]


@lru_cache(maxsize=1)
def get_client() -> DashClient:
    """One client for the whole run (building it loads every page and all the data). Cached, not only a fixture,
    because the parametrized tests need the list of callbacks while pytest is still collecting them."""
    return DashClient()


def short_name(dep: dict) -> str:
    """A readable test id for a callback: its outputs, e.g. 'dl-curve.figure+dl-curve-insight.children'."""
    return "+".join(f"{o['id']}.{o['property'].split('@')[0]}" for o in parse_outputs(dep["output"]))


def has_data(figure: dict) -> bool:
    """True if any trace has points. Plotly 6 sends number arrays base64-encoded ({'dtype': ..., 'bdata': ...})."""
    def non_empty(v):
        return bool(v.get("bdata")) if isinstance(v, dict) else bool(v)

    return any(non_empty(t.get(k)) for t in figure.get("data", []) for k in ("x", "y", "z", "values", "locations", "lat"))


def text_of(children) -> str:
    """All the text in a rendered component tree, for checking what the user would read."""
    return json.dumps(children, ensure_ascii=False)


# Filter cases used across the callback tests: from everything down to nothing at all.
FILTER_CASES = {
    "all": data.DEFAULT_FILTERS,
    "typical": {"start": "2017-06", "end": "2018-03", "states": ["SP", "RJ"],
                "categories": ["bed_bath_table", "health_beauty"]},
    "one_month": {"start": "2018-08", "end": "2018-08", "states": [], "categories": []},
    "four_orders": {"start": "2017-01", "end": "2018-08", "states": ["AC"], "categories": ["auto"]},
    "no_orders": {"start": "2017-01", "end": "2018-08", "states": ["AC"], "categories": ["art"]},
}
