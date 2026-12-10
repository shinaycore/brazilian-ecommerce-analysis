"""Make the small Brazil state-borders file the dashboard map uses (dashboard/geo/brazil_states.json).

Source: brazil-states.geojson from github.com/codeforamerica/click_that_hood (IBGE borders), 3.4 MB. Plotly sends the
borders to the browser with the map, so they are simplified with the Douglas-Peucker algorithm: a point is kept only
if dropping it would move the border by more than TOLERANCE degrees. Coordinates are also rounded.

Run once:  python -m src.simplify_geojson <path to brazil-states.geojson>
"""
import json
import sys
from pathlib import Path

TOLERANCE = 0.03  # degrees, about 3 km: invisible at the size the map is drawn
OUT = Path(__file__).resolve().parents[1] / "dashboard" / "geo" / "brazil_states.json"


def _distance(p, a, b) -> float:
    """Distance from point p to the line segment a-b."""
    (px, py), (ax, ay), (bx, by) = p, a, b
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return ((px - ax) ** 2 + (py - ay) ** 2) ** 0.5
    t = max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return ((px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2) ** 0.5


def douglas_peucker(points: list, tol: float) -> list:
    """Keep the end points; find the point furthest from the line between them; if it is further than tol, keep it
    and simplify both halves the same way. Written with a stack instead of recursion (some rings have 10,000+ points)."""
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        far, far_d = None, tol
        for i in range(start + 1, end):
            d = _distance(points[i], points[start], points[end])
            if d > far_d:
                far, far_d = i, d
        if far is not None:
            keep.add(far)
            stack += [(start, far), (far, end)]
    return [points[i] for i in sorted(keep)]


def simplify_ring(ring: list) -> list | None:
    out = [[round(x, 3), round(y, 3)] for x, y in douglas_peucker(ring, TOLERANCE)]
    return out if len(out) >= 4 else None  # a closed ring needs at least 4 points; tiny islands are dropped


def simplify_polygon(polygon: list) -> list | None:
    rings = [r for r in (simplify_ring(r) for r in polygon) if r]
    return rings if rings else None


def main(src: str) -> None:
    geo = json.loads(Path(src).read_text(encoding="utf-8"))
    features = []
    for f in geo["features"]:
        g = f["geometry"]
        polygons = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        polygons = [p for p in (simplify_polygon(p) for p in polygons) if p]
        features.append({
            "type": "Feature", "id": f["properties"]["sigla"],
            "properties": {"sigla": f["properties"]["sigla"], "name": f["properties"]["name"]},
            "geometry": {"type": "MultiPolygon", "coordinates": polygons},
        })
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"type": "FeatureCollection", "features": features}, separators=(",", ":")),
                   encoding="utf-8")
    print(f"{len(features)} states -> {OUT} ({OUT.stat().st_size / 1e3:.0f} KB)")


if __name__ == "__main__":
    main(sys.argv[1])
