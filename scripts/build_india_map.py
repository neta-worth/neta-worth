#!/usr/bin/env python3
"""
Builds a compact, accurate 36-State/UT SVG path dataset (india-map.js)
from the GeoJSON state polygons in /tmp/india_states.geojson.
"""
import json
import math
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
SRC_GEOJSON = Path("/tmp/india_states.geojson")
OUT_JS = BASE_DIR / "india-map.js"
OUT_JSON = Path("/tmp/india_map_paths.json")

NAME_MAP = {
    "Andaman and Nicobar Islands": "Andaman & Nicobar Islands",
    "Dadra and Nagar Haveli and Daman and Diu": "Dadra & Nagar Haveli and Daman & Diu",
    "Jammu and Kashmir": "Jammu & Kashmir",
}

ABBR_MAP = {
    "Andaman & Nicobar Islands": "AN",
    "Andhra Pradesh": "AP",
    "Arunachal Pradesh": "AR",
    "Assam": "AS",
    "Bihar": "BR",
    "Chandigarh": "CH",
    "Chhattisgarh": "CG",
    "Dadra & Nagar Haveli and Daman & Diu": "DN",
    "Delhi": "DL",
    "Goa": "GA",
    "Gujarat": "GJ",
    "Haryana": "HR",
    "Himachal Pradesh": "HP",
    "Jammu & Kashmir": "JK",
    "Jharkhand": "JH",
    "Karnataka": "KA",
    "Kerala": "KL",
    "Ladakh": "LA",
    "Lakshadweep": "LD",
    "Madhya Pradesh": "MP",
    "Maharashtra": "MH",
    "Manipur": "MN",
    "Meghalaya": "ML",
    "Mizoram": "MZ",
    "Nagaland": "NL",
    "Odisha": "OD",
    "Puducherry": "PY",
    "Punjab": "PB",
    "Rajasthan": "RJ",
    "Sikkim": "SK",
    "Tamil Nadu": "TN",
    "Telangana": "TS",
    "Tripura": "TR",
    "Uttar Pradesh": "UP",
    "Uttarakhand": "UK",
    "West Bengal": "WB",
}

TINY_STATES = {
    "Chandigarh",
    "Delhi",
    "Dadra & Nagar Haveli and Daman & Diu",
    "Goa",
    "Puducherry",
    "Lakshadweep",
    "Andaman & Nicobar Islands",
    "Sikkim",
}


def mercator_y(lat_deg: float) -> float:
    lat_rad = math.radians(max(-85.0, min(85.0, lat_deg)))
    return math.log(math.tan(math.pi / 4.0 + lat_rad / 2.0))


def point_line_dist(pt, a, b) -> float:
    x, y = pt
    x1, y1 = a
    x2, y2 = b
    dx, dy = x2 - x1, y2 - y1
    if dx == 0.0 and dy == 0.0:
        return math.hypot(x - x1, y - y1)
    t = ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def rdp(pts, eps: float):
    if len(pts) <= 3:
        return pts
    max_d = -1.0
    idx = 0
    a, b = pts[0], pts[-1]
    for i in range(1, len(pts) - 1):
        d = point_line_dist(pts[i], a, b)
        if d > max_d:
            max_d = d
            idx = i
    if max_d > eps:
        left = rdp(pts[: idx + 1], eps)
        right = rdp(pts[idx:], eps)
        return left[:-1] + right
    return [a, b]


def ring_area_centroid(pts):
    if len(pts) < 3:
        return 0.0, pts[0][0], pts[0][1]
    area2 = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        cross = x0 * y1 - x1 * y0
        area2 += cross
        cx += (x0 + x1) * cross
        cy += (y0 + y1) * cross
    if abs(area2) < 1e-6:
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return 0.0, sum(xs) / len(xs), sum(ys) / len(ys)
    return abs(area2) * 0.5, cx / (3.0 * area2), cy / (3.0 * area2)


def extract_polygons(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def main():
    raw = json.loads(SRC_GEOJSON.read_text(encoding="utf-8"))
    # Prefer state-level features (no 'district' key); fall back for single-district UTs
    by_state = {}
    for feat in raw["features"]:
        props = feat.get("properties", {})
        st = props.get("st_nm")
        if not st:
            continue
        is_state_level = "district" not in props
        if is_state_level:
            by_state[st] = feat
        elif st not in by_state and st in ("Lakshadweep", "Chandigarh"):
            by_state[st] = feat

    assert len(by_state) == 36, f"Expected 36 states/UTs, got {len(by_state)}"

    # Compute overall bounding box in projected Mercator coordinates
    min_x = float("inf")
    max_x = float("-inf")
    min_y = float("inf")
    max_y = float("-inf")

    for feat in by_state.values():
        for poly in extract_polygons(feat["geometry"]):
            for ring in poly:
                for lon, lat in ring:
                    x = lon
                    y = mercator_y(lat)
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y

    # Fit into viewBox 0 0 600 660 with comfortable padding
    W, H = 600.0, 660.0
    pad = 16.0
    # Convert lon degrees to radians to match mercator_y scale (1 rad = 180/pi deg)
    rad = math.pi / 180.0
    span_x = (max_x - min_x) * rad
    span_y = max_y - min_y
    scale = min((W - 2 * pad) / span_x, (H - 2 * pad) / span_y)
    off_x = (W - span_x * scale) / 2.0
    off_y = (H - span_y * scale) / 2.0

    def project(lon: float, lat: float):
        px = off_x + (lon - min_x) * rad * scale
        py = off_y + (max_y - mercator_y(lat)) * scale
        return (px, py)

    # Verify all dataset state names match
    dataset = json.loads((BASE_DIR / "netaworth-all-india.json").read_text(encoding="utf-8"))
    dataset_states = sorted({d["state"] for d in dataset})

    out_states = []
    for raw_name, feat in sorted(by_state.items()):
        name = NAME_MAP.get(raw_name, raw_name)
        is_tiny = name in TINY_STATES
        eps = 0.28 if is_tiny else 0.72
        min_ring_area = 0.25 if is_tiny else 2.0

        d_parts = []
        best_area = -1.0
        best_cx, best_cy = 0.0, 0.0

        for poly in extract_polygons(feat["geometry"]):
            for r_idx, ring in enumerate(poly):
                proj_ring = [project(lon, lat) for lon, lat in ring]
                area, cx, cy = ring_area_centroid(proj_ring)
                if r_idx == 0 and area > best_area:
                    best_area = area
                    best_cx, best_cy = cx, cy
                if area < min_ring_area and len(poly) > 1 and r_idx > 0:
                    continue
                if area < min_ring_area and best_area > min_ring_area * 4:
                    continue
                simp = rdp(proj_ring, eps)
                if len(simp) < 3:
                    continue
                coords = " ".join(
                    f"{'M' if i == 0 else 'L'}{p[0]:.1f} {p[1]:.1f}"
                    for i, p in enumerate(simp)
                )
                d_parts.append(coords + "Z")

        # Manual visual tweaks for curved/elongated state label anchors so labels stay cleanly inside borders
        label_offsets = {
            "Assam": (0, 0),
            "West Bengal": (-2, 18),
            "Maharashtra": (-12, 0),
            "Gujarat": (8, 4),
            "Andhra Pradesh": (-14, 16),
            "Kerala": (4, 6),
            "Himachal Pradesh": (0, 2),
            "Jammu & Kashmir": (-6, 10),
            "Ladakh": (4, 6),
            "Arunachal Pradesh": (0, 2),
            "Odisha": (0, 2),
            "Uttar Pradesh": (-4, 6),
            "Rajasthan": (-4, 2),
            "Meghalaya": (0, 3),
            "Tripura": (-1, 5),
        }
        dx, dy = label_offsets.get(name, (0, 0))

        out_states.append(
            {
                "name": name,
                "abbr": ABBR_MAP[name],
                "d": "".join(d_parts),
                "cx": round(best_cx + dx, 1),
                "cy": round(best_cy + dy, 1),
                "small": is_tiny,
            }
        )

    out_names = sorted(s["name"] for s in out_states)
    assert out_names == dataset_states, f"Mismatch:\n{set(out_names)^set(dataset_states)}"

    payload = {
        "viewBox": f"0 0 {int(W)} {int(H)}",
        "width": int(W),
        "height": int(H),
        "states": out_states,
    }
    OUT_JSON.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    js_content = f"window.NETAWORTH_INDIA_MAP = {json.dumps(payload, separators=(',', ':'))};\n"
    OUT_JS.write_text(js_content, encoding="utf-8")
    print(f"Wrote {OUT_JS} ({len(js_content):,} bytes) with {len(out_states)} states/UTs.")


if __name__ == "__main__":
    main()
