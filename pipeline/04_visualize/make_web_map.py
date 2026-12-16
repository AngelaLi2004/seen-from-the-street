#!/usr/bin/env python3
"""
make_web_map.py — builds docs/index.html, a self-contained interactive map
(Leaflet + embedded GeoJSON) published with GitHub Pages.

Run after ../03_score/esg_scores.py and ../03_score/spatial_stats.py.
"""

from __future__ import annotations

import json
from pathlib import Path

import geopandas as gpd
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs"
TEMPLATE = Path(__file__).with_name("web_map_template.html")
DEST = ROOT / "docs" / "index.html"

IND = ["green_view_rate", "sky_view_rate", "visual_enclosure", "traffic_interference_index",
       "pedestrian_presence", "walking_space_ratio", "street_infrastructure"]


def main() -> None:
    bg = gpd.read_file(OUT / "bg_scores.geojson")
    lisa = gpd.read_file(OUT / "lisa_ESG.geojson")[["GEOID", "cluster"]]
    bg = bg.merge(lisa, on="GEOID", how="left")
    bg["geometry"] = bg.geometry.simplify(0.00002)
    keep = ["GEOID", "neighborhood", "n_points", "E", "S", "G", "ESG", "ESG_rank", "cluster"] + IND
    bgj = json.loads(bg[keep + ["geometry"]].round(5).to_json())

    pts = pd.read_csv(OUT / "point_scores.csv")
    pts = pts[["lon", "lat", "street", "pano_date", "E", "S", "G", "ESG"]].round(
        {"lon": 6, "lat": 6, "E": 2, "S": 2, "G": 2, "ESG": 2})
    ptsj = {"cols": list(pts.columns), "rows": pts.values.tolist()}

    show_p = ROOT / "docs" / "showcase" / "showcase.json"
    show = json.loads(show_p.read_text()) if show_p.exists() else []

    html = TEMPLATE.read_text(encoding="utf-8")
    html = html.replace("__SHOW_DATA__", json.dumps(show, separators=(",", ":")))
    html = html.replace("__BG_DATA__", json.dumps(bgj, separators=(",", ":")))
    html = html.replace("__PT_DATA__", json.dumps(ptsj, separators=(",", ":")))
    DEST.write_text(html, encoding="utf-8")
    print(f"wrote {DEST} ({DEST.stat().st_size / 1e3:.0f} kB)")


if __name__ == "__main__":
    main()
