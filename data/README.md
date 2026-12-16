# Data

| File | Rows | Description |
|---|---|---|
| `segmentation/pixel_stats.csv` | 7,938 images | per-class pixel counts (`px_*`) and shares (`pct_*`) for the 19 Cityscapes classes, model confidence, and image metadata: `point_id`, `neighborhood`, `bg_geoid`, `view_bg_geoid` (block group the view faces), `heading_offset` (0/90/180/270, road-relative), `heading`, `pano_id`, `pano_date`, coordinates, `street_name`. Per-image indicator columns are kept for reference; the scores pool the four headings per point instead (see `esg_scores.py`). |
| `segmentation/class_legend.csv` | 19 | Cityscapes trainId → class → color |
| `segmentation/run_info.json` | | inference settings |
| `results/bg_scores_thesis.geojson` | 32 block groups | the results reported in the thesis: 7 indicators, E/S/G/ESG, factor-weighted (`*_efa`), ranks, 2020 block-group polygons (CRS84) |

GEOIDs are 2020 census block groups (12 digits) and join directly to ACS 2019–2023 5-year estimates.

**Not included:** the full Street View image set and per-pixel label masks (11 illustrative points are shown in [docs/gallery.md](../docs/gallery.md)). The Google Maps Platform Terms don't
allow redistributing the imagery. `pano_id`s are included so the exact panoramas can be re-requested.

License: [CC BY 4.0](LICENSE). Street View metadata © Google. Road network © OpenStreetMap contributors (ODbL).
