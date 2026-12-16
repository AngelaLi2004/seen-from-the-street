#!/usr/bin/env python3
"""
spatial_stats.py — is streetscape advantage clustered?

Global Moran's I and Local Moran's I (LISA) on block-group scores, with the
spatial-weights settings used in the thesis (ArcGIS Pro defaults):
inverse-distance weights on block-group centroids, Euclidean distance,
803.6 m threshold (every block group has >= 1 neighbor), row-standardized,
499 permutations for local inference, no FDR correction.

Pure numpy: no PySAL needed, so every number can be checked by hand.

Usage:
    python spatial_stats.py                       # ESG on outputs/bg_scores.geojson
    python spatial_stats.py --field S --threshold 1000
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_IN = ROOT / "outputs" / "bg_scores.geojson"
FALLBACK_IN = ROOT / "data" / "results" / "bg_scores_thesis.geojson"
CRS_M = "EPSG:32616"  # UTM 16N, meters


def inverse_distance_weights(xy: np.ndarray, threshold: float) -> np.ndarray:
    d = np.sqrt(((xy[:, None, :] - xy[None, :, :]) ** 2).sum(-1))
    with np.errstate(divide="ignore"):
        w = np.where((d > 0) & (d <= threshold), 1.0 / d, 0.0)
    if (w.sum(1) == 0).any():
        raise ValueError("some block groups have no neighbor; raise --threshold")
    return w / w.sum(1, keepdims=True)


def global_moran(y: np.ndarray, W: np.ndarray) -> dict:
    n = len(y)
    z = y - y.mean()
    s0 = W.sum()
    I = n / s0 * (z @ W @ z) / (z @ z)
    # analytical moments under the randomization assumption (as ArcGIS reports)
    EI = -1.0 / (n - 1)
    s1 = 0.5 * ((W + W.T) ** 2).sum()
    s2 = ((W.sum(0) + W.sum(1)) ** 2).sum()
    b2 = n * (z ** 4).sum() / (z ** 2).sum() ** 2
    a = n * ((n ** 2 - 3 * n + 3) * s1 - n * s2 + 3 * s0 ** 2)
    b = b2 * ((n ** 2 - n) * s1 - 2 * n * s2 + 6 * s0 ** 2)
    VI = (a - b) / ((n - 1) * (n - 2) * (n - 3) * s0 ** 2) - EI ** 2
    zval = (I - EI) / np.sqrt(VI)
    from math import erfc, sqrt
    p = erfc(abs(zval) / sqrt(2))
    return {"I": I, "expected": EI, "variance": VI, "z": zval, "p": p, "n": n}


def local_moran(y: np.ndarray, W: np.ndarray, perms: int = 499, alpha: float = 0.05,
                seed: int = 12345) -> pd.DataFrame:
    n = len(y)
    z = (y - y.mean()) / y.std(ddof=0)
    lag = W @ z
    Ii = z * lag
    rng = np.random.default_rng(seed)
    extreme = np.zeros(n)
    for i in range(n):
        others = np.delete(np.arange(n), i)
        wi = np.delete(W[i], i)
        sims = np.array([z[i] * (wi @ z[rng.permutation(others)]) for _ in range(perms)])
        larger = (sims >= Ii[i]).sum()
        extreme[i] = min(larger, perms - larger)
    p = (extreme + 1) / (perms + 1)
    quad = np.where(z > 0, np.where(lag > 0, "HH", "HL"), np.where(lag > 0, "LH", "LL"))
    cluster = np.where(p < alpha, quad, "Not significant")
    return pd.DataFrame({"local_I": Ii, "z": z, "lag": lag, "p_sim": p, "cluster": cluster})


def main() -> None:
    import geopandas as gpd

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", type=Path, default=None)
    ap.add_argument("--field", default="ESG")
    ap.add_argument("--threshold", type=float, default=803.6, help="distance band in meters")
    ap.add_argument("--perms", type=int, default=499)
    args = ap.parse_args()

    src = args.input or (DEFAULT_IN if DEFAULT_IN.exists() else FALLBACK_IN)
    g = gpd.read_file(src).to_crs(CRS_M)
    xy = np.column_stack([g.centroid.x, g.centroid.y])
    W = inverse_distance_weights(xy, args.threshold)
    y = g[args.field].to_numpy(float)

    gm = global_moran(y, W)
    print(f"Global Moran's I for {args.field} (n = {gm['n']}, band = {args.threshold} m)")
    for k in ["I", "expected", "variance", "z", "p"]:
        print(f"  {k:9s} {gm[k]: .4f}")

    lm = local_moran(y, W, args.perms)
    g = g.join(lm)
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    g.to_crs(4326).to_file(out / f"lisa_{args.field}.geojson", driver="GeoJSON")
    print("\nLocal Moran's I clusters (p < 0.05):")
    sig = g[g.cluster != "Not significant"].sort_values("cluster")
    print(sig[["GEOID", "neighborhood", "cluster", args.field, "p_sim"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
