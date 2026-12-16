#!/usr/bin/env python3
"""
esg_scores.py — from pixels to E, S, G and an integrated ESG index.

Input : data/segmentation/pixel_stats.csv   (one row per Street View image,
        per-class pixel counts from Mask2Former + image metadata)
        data/results/bg_scores_thesis.geojson (block-group polygons; also the
        published thesis scores, used by --check)
Output: outputs/point_indicators.csv  (2,029 sampling points x 7 indicators)
        outputs/point_scores.csv      (E, S, G, ESG per point)
        outputs/bg_scores.geojson     (32 block groups: indicators, scores,
                                       factor-weighted robustness scores, ranks)

Every step follows the thesis (Data and Methods), itself following the
OECD/JRC Handbook on Constructing Composite Indicators (2008):

  1. Pool the four road-relative headings of a point into one "panorama"
     (sum pixel counts first, then take ratios).
  2. Seven pixel-proportion indicators (Table 5).
  3. Winsorize each indicator at the 1st / 99th percentile.
  4. z-score across all points of both neighborhoods (common scale);
     flip negative indicators so that higher = better.
  5. E, S, G = equal-weight mean of oriented z-scores, re-standardized.
     ESG = z((E + S + G) / 3).
  6. Block-group score = mean of its points. Points on a boundary street
     describe the frontage on both sides and count for both block groups.
  7. Robustness: factor-analysis weights (PCA + varimax, squared rotated
     loadings scaled by explained variance) and Spearman rank comparison.

Usage:
    python esg_scores.py            # writes outputs/
    python esg_scores.py --check    # also compares against the thesis results
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PIXEL_STATS = ROOT / "data" / "segmentation" / "pixel_stats.csv"
THESIS_BG = ROOT / "data" / "results" / "bg_scores_thesis.geojson"
OUT = ROOT / "outputs"

VEHICLES = ["car", "truck", "bus", "train", "motorcycle"]
MIN_BUILDING_SHARE = 0.005  # visual enclosure is undefined when buildings < 0.5% of view

# indicator -> (dimension, direction). Direction -1 = more is worse.
INDICATORS = {
    "green_view_rate":            ("E", +1),  # vegetation / all
    "sky_view_rate":              ("E", -1),  # sky / all  (open sky = less shade)
    "visual_enclosure":           ("E", -1),  # wall / building (blank walls)
    "traffic_interference_index": ("S", -1),  # vehicles / road
    "pedestrian_presence":        ("S", +1),  # person / all
    "walking_space_ratio":        ("G", +1),  # sidewalk / all
    "street_infrastructure":      ("G", +1),  # (pole + light + sign) / all
}
DIMS = ["E", "S", "G"]


def zscore(s: pd.Series) -> pd.Series:
    return (s - s.mean()) / s.std(ddof=0)


def point_indicators(img: pd.DataFrame) -> pd.DataFrame:
    """Pool the 4 headings of each point, then compute the 7 indicators."""
    px = [c for c in img.columns if c.startswith("px_")]
    p = img.groupby("point_id")[px + ["total_px"]].sum()
    a = p["total_px"]
    vehicles = p[[f"px_{v}" for v in VEHICLES]].sum(axis=1)
    return pd.DataFrame({
        "green_view_rate": p.px_vegetation / a,
        "sky_view_rate": p.px_sky / a,
        "visual_enclosure": (p.px_wall / p.px_building).where(p.px_building / a > MIN_BUILDING_SHARE),
        "traffic_interference_index": vehicles / p.px_road.replace(0, np.nan),
        "pedestrian_presence": p.px_person / a,
        "walking_space_ratio": p.px_sidewalk / a,
        "street_infrastructure": (p.px_pole + p.px_traffic_light + p.px_traffic_sign) / a,
    })


def oriented_z(ind: pd.DataFrame) -> pd.DataFrame:
    """Winsorize (1/99), z-score, orient so that higher = better."""
    filled = ind.fillna(0.0)  # undefined enclosure (no buildings in view) -> no blank wall
    w = filled.apply(lambda s: s.clip(s.quantile(0.01), s.quantile(0.99)))
    z = w.apply(zscore)
    return z * pd.Series({k: d for k, (_, d) in INDICATORS.items()})


def composite(z: pd.DataFrame, weights: dict[str, float] | None = None) -> pd.DataFrame:
    out = {}
    for dim in DIMS:
        cols = [k for k, (d, _) in INDICATORS.items() if d == dim]
        w = pd.Series({c: (weights or {}).get(c, 1.0) for c in cols})
        out[dim] = zscore((z[cols] * w).sum(axis=1) / w.sum())
    sc = pd.DataFrame(out)
    sc["ESG"] = zscore(sc[DIMS].mean(axis=1))
    return sc


def varimax(L: np.ndarray, gamma: float = 1.0, iters: int = 100, tol: float = 1e-6) -> np.ndarray:
    p, k = L.shape
    R = np.eye(k)
    d = 0.0
    for _ in range(iters):
        Lr = L @ R
        u, s, vt = np.linalg.svd(L.T @ (Lr ** 3 - (gamma / p) * Lr @ np.diag((Lr ** 2).sum(0))))
        R = u @ vt
        d_old, d = d, s.sum()
        if d_old and d / d_old < 1 + tol:
            break
    return L @ R


def factor_weights(z: pd.DataFrame) -> dict[str, float]:
    """OECD/JRC factor-analysis weights, computed within each dimension.

    PCA on the indicators of a dimension, keep components with eigenvalue > 1
    (at least one), varimax-rotate, then weight each indicator by its largest
    squared rotated loading scaled by that factor's share of explained variance.
    With two indicators both load equally, so S and G fall back to equal weights.
    """
    weights = {}
    for dim in DIMS:
        cols = [k for k, (d, _) in INDICATORS.items() if d == dim]
        X = z[cols].to_numpy()
        corr = np.corrcoef(X, rowvar=False)
        vals, vecs = np.linalg.eigh(corr)
        order = np.argsort(vals)[::-1]
        vals, vecs = vals[order], vecs[:, order]
        k = max(1, int((vals > 1).sum()))
        L = vecs[:, :k] * np.sqrt(vals[:k])
        if k > 1:
            L = varimax(L)
        sq = L ** 2
        share = sq.sum(0) / sq.sum()
        scaled = sq / sq.sum(0)
        best = scaled.argmax(1)
        for i, c in enumerate(cols):
            weights[c] = float(scaled[i, best[i]] * share[best[i]])
    return weights


def kmo_bartlett(z: pd.DataFrame) -> tuple[float, float, int]:
    R = np.corrcoef(z.to_numpy(), rowvar=False)
    inv = np.linalg.inv(R)
    partial = -inv / np.sqrt(np.outer(np.diag(inv), np.diag(inv)))
    off = ~np.eye(len(R), dtype=bool)
    kmo = (R[off] ** 2).sum() / ((R[off] ** 2).sum() + (partial[off] ** 2).sum())
    n, p = z.shape
    chi2 = -(n - 1 - (2 * p + 5) / 6) * np.log(np.linalg.det(R))
    return float(kmo), float(chi2), p * (p - 1) // 2


def block_group_membership(img: pd.DataFrame) -> pd.DataFrame:
    """point -> block group(s). Boundary-street points belong to both sides."""
    a = img[["point_id", "bg_geoid"]].rename(columns={"bg_geoid": "GEOID"})
    b = img[["point_id", "view_bg_geoid"]].rename(columns={"view_bg_geoid": "GEOID"})
    m = pd.concat([a, b]).drop_duplicates()
    m["GEOID"] = m["GEOID"].astype(str)
    return m


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="compare with the published thesis scores")
    args = ap.parse_args()

    import geopandas as gpd

    img = pd.read_csv(PIXEL_STATS)
    ind = point_indicators(img)
    z = oriented_z(ind)
    eq = composite(z)
    fw = factor_weights(z)
    fa = composite(z, fw).add_suffix("_efa")

    meta = img.groupby("point_id").agg(
        neighborhood=("neighborhood", "first"), bg_geoid=("bg_geoid", "first"),
        lon=("point_lon", "first"), lat=("point_lat", "first"),
        street=("street_name", "first"), pano_date=("pano_date", "first"))
    OUT.mkdir(exist_ok=True)
    meta.join(ind).to_csv(OUT / "point_indicators.csv")
    meta.join(eq).join(fa).to_csv(OUT / "point_scores.csv")

    mem = block_group_membership(img)
    bg = mem.join(ind, on="point_id").join(eq, on="point_id").join(fa, on="point_id") \
            .groupby("GEOID").mean(numeric_only=True)
    bg["n_points"] = mem.groupby("GEOID").size()
    for c in ["E", "S", "G", "ESG"]:
        bg[f"{c}_rank"] = bg[c].rank(ascending=False, method="min").astype(int)

    geo = gpd.read_file(THESIS_BG)[["GEOID", "neighborhood", "geometry"]]
    geo["GEOID"] = geo["GEOID"].astype(str)
    out = geo.merge(bg.reset_index(), on="GEOID")
    out.to_file(OUT / "bg_scores.geojson", driver="GeoJSON")

    kmo, chi2, df = kmo_bartlett(ind.fillna(0.0))
    print(f"points: {len(ind):,}   block groups: {len(out)}")
    print(f"KMO = {kmo:.2f}   Bartlett chi2({df}) = {chi2:,.0f}")
    print("factor weights:", {k: round(v, 3) for k, v in fw.items()})
    for c in ["E", "S", "G", "ESG"]:
        rho = out[c].rank().corr(out[f"{c}_efa"].rank())
        print(f"Spearman rho equal vs factor weights, {c}: {rho:.2f}")
    print("\nNeighborhood means (block groups):")
    print(out.groupby("neighborhood")[["E", "S", "G", "ESG"]].agg(["mean", "std"]).round(2).to_string())

    if args.check:
        ref = gpd.read_file(THESIS_BG).set_index("GEOID")
        o = out.set_index("GEOID")
        print("\nmax |difference| vs thesis results:")
        for c in list(INDICATORS) + ["E", "S", "G", "ESG"]:
            print(f"  {c:28s} {np.abs(o[c] - ref.loc[o.index, c]).max():.4f}")
        same = (o["ESG_rank"] == ref.loc[o.index, "ESG_rank"]).mean()
        print(f"  ESG rank identical for {same:.0%} of block groups")


if __name__ == "__main__":
    main()
