"""Every page is registered, served and rendered."""
import re

import dash
import pytest

from tests.helpers import components_by_id, text_of

PAGES = {
    "/": "Executive summary",
    "/overview": "Overview",
    "/customers": "Customers",
    "/delivery": "Delivery & satisfaction",
    "/geography": "Geography",
    "/sellers": "Sellers & funnel",
    "/model": "Model & what-if",
    "/methodology": "Methodology",
}


def ids_in(tree) -> set:
    """Every string id in a rendered (JSON) component tree."""
    found = set()
    stack = [tree]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if isinstance(node.get("props", {}).get("id"), str):
                found.add(node["props"]["id"])
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return found


def test_the_navigation_lists_every_page_in_order():
    pages = sorted(dash.page_registry.values(), key=lambda p: p["order"])
    assert {p["path"]: p["name"] for p in pages} == PAGES
    assert [p["path"] for p in pages] == list(PAGES)


@pytest.mark.parametrize("path", PAGES)
def test_every_url_serves_the_app(dash_client, path):
    r = dash_client.http.get(path)
    assert r.status_code == 200
    assert "Olist E-Commerce Analytics" in r.get_data(as_text=True)


@pytest.mark.parametrize("path", PAGES)
def test_every_page_renders_its_whole_layout(dash_client, path):
    page = next(p for p in dash.page_registry.values() if p["path"] == path)
    rendered = dash_client.render_page(path)
    assert ids_in(rendered) == set(components_by_id(page["layout"]))
    assert PAGES[path] in text_of(rendered) or path == "/"  # the summary page has its own headline


def test_the_page_declares_its_language_and_keeps_the_theme_preloader(dash_client):
    html = dash_client.http.get("/").get_data(as_text=True)
    tag = html[html.index("<html"):html.index(">", html.index("<html"))]
    assert 'lang="en"' in tag
    assert "data-mantine-color-scheme='loading'" in tag  # Mantine's hook still found its <html> tag


@pytest.mark.parametrize("path", PAGES)
def test_every_page_has_one_non_empty_description(dash_client, path):
    html = dash_client.http.get(path).get_data(as_text=True)
    descriptions = re.findall(r'<meta name="description" content="([^"]*)"', html)
    assert len(descriptions) == 1 and 50 <= len(descriptions[0]) <= 160, descriptions


def test_robots_txt_is_a_text_file_not_the_app(dash_client):
    r = dash_client.http.get("/robots.txt")
    assert r.status_code == 200
    assert r.headers["Content-Type"].startswith("text/plain")
    assert r.get_data(as_text=True).startswith("User-agent: *")


def test_scripts_are_sent_compressed(dash_client):
    html = dash_client.http.get("/").get_data(as_text=True)
    script = next(part for part in html.split('"') if "react-dom" in part and part.endswith(".js"))
    r = dash_client.http.get(script, headers={"Accept-Encoding": "gzip, br"})
    assert r.headers.get("Content-Encoding") in ("gzip", "br")


def test_a_page_renders_with_filters_in_the_url(dash_client):
    rendered = dash_client.render_page("/delivery", "?state=SP&cat=health_beauty")
    assert "dl-threshold" in ids_in(rendered)


def test_an_unknown_url_shows_the_not_found_page(dash_client):
    assert "404" in text_of(dash_client.render_page("/no-such-page"))
