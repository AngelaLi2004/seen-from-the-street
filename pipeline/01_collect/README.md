# 01 · Collect Street View imagery

Build the sampling frame from census block groups and OpenStreetMap, quality-check every panorama
with the free Metadata API, then download four **road-relative** views per point.

| Script | Does | Cost |
|---|---|---|
| `01_fetch_boundaries.py` | 2020 TIGER block groups overlapping Armour Square (#34) / Lower West Side (#31) by ≥ 50% | free |
| `02_build_sample_points.py` | OSM drivable network (no motorways), a point every 50 m, deduplicated, left/right block group per point | free |
| `03_fetch_streetview.py` | metadata QC → download plan → budget check → Static API download by `pano=<id>`; resumable | paid |
| `04_visualize.py` | QC map + per-block-group coverage table | free |
| `config.py` | study area, spacing, QC thresholds, image params (640×640, FOV 90°, pitch 0°), budget | |

The API key is read from `GOOGLE_MAPS_API_KEY` (or the empty constant at the top of `03_fetch_streetview.py`). **Never commit it.**
Step-by-step usage: [../../docs/reproduce.md](../../docs/reproduce.md). Original working notes (Chinese): [README_zh.md](README_zh.md).
