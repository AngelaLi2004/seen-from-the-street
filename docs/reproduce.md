# Running the full pipeline

[← back to README](../README.md)

Steps 3–4 run from the data in this repository (no key, no GPU). Steps 1–2 rebuild that data from
scratch, or run the method on **another city**.

## 1 · Collect (`pipeline/01_collect/`), needs a Google Maps Platform key

```bash
conda create -n gsv -c conda-forge python=3.11 osmnx geopandas pyogrio contextily -y
conda activate gsv
pip install -r pipeline/01_collect/requirements.txt
export GOOGLE_MAPS_API_KEY="..."        # never commit your key

cd pipeline/01_collect
python 01_fetch_boundaries.py           # 2020 TIGER block groups ∩ Chicago community areas (free)
python 02_build_sample_points.py        # OSM drivable network, a point every 50 m (free)
python 03_fetch_streetview.py --dry-run # metadata + quality control + cost estimate (free)
python 04_visualize.py                  # check the QC map and per-block-group coverage
python 03_fetch_streetview.py           # download (paid: Static API, $7 per 1,000 after the free tier)
```

Study area, spacing, and QC thresholds are all in `config.py`. To use another city, change
`REFERENCE` / `BLOCK_GROUP_GEOIDS`, `TIGER_BG_URL`, and `COUNTY_FIPS`.

What the collector guards against:

| Problem | How it's handled |
|---|---|
| Points outside the study area | boundary = union of the selected block groups; points outside are dropped (15 m tolerance for boundary streets) |
| Missing streets | the network is downloaded with a buffer, then clipped by point |
| Duplicates | undirected graph; points < 25 m apart with similar bearing are merged; one point per panorama |
| Crooked or off-street images | points ≥ 15 m from intersections; the panorama must sit on the same street (not a cross street, not mid-intersection, ≤ 15 m off the centerline); headings follow the road at the panorama; requests use `pano=<id>`; Google-car imagery only |
| Highways | motorways, motorway links, and trunk links excluded |
| Boundary streets | side views facing out of the study area are skipped, which is why there are 7,938 images, not 2,029 × 4 |

Headings are **road-relative** (0° forward, 90° right frontage, 180° back, 270° left frontage),
so each of the four views means the same thing at every point.
`image_index.csv` records `view_bg_geoid`, the block group each side view actually looks into.

## 2 · Segment (`pipeline/02_segment/`), GPU recommended

```bash
pip install torch torchvision    # match your CUDA version
pip install -r pipeline/02_segment/requirements.txt
python pipeline/02_segment/run_mask2former.py \
    --images_dir pipeline/01_collect/output/images \
    --meta_csv   pipeline/01_collect/output/image_index.csv \
    --out_dir    m2f_out --batch_size 4 --fp16
```

Add `--pilot 10 --save_color` first to inspect a few overlays. The run can be resumed.
On Colab, use [`notebooks/colab_run_mask2former.ipynb`](../notebooks/colab_run_mask2former.ipynb).
Outputs: per-pixel label PNGs, confidence PNGs, and `pixel_stats.csv`. Copy the latter to
`data/segmentation/`.

**Manual validation:** `select_validation_images.py` draws a stratified sample.
Label it in [CVAT](https://app.cvat.ai) with `validation/cvat_labels_raw.json`, then run
`evaluate_validation.py`, or the more detailed model-agnostic [`evaluation/evaluate.py`](../evaluation/)
(per-class IoU with bootstrap CI, ESG-class groups, indicator-level error).

## 3 · Score (`pipeline/03_score/`)

```bash
python pipeline/03_score/esg_scores.py --check
python pipeline/03_score/spatial_stats.py --field ESG     # or E, S, G; --threshold to change the band
```

## 4 · Visualize (`pipeline/04_visualize/`)

```bash
python pipeline/04_visualize/make_figures.py
python pipeline/04_visualize/make_web_map.py
```
