"""
04_visualize.py
-----------------
画研究区（block group 边界）+ 采样点。
  * 还没跑 03：点全部蓝色；
  * 跑过 03（包括 --dry-run）：按 point_qc.csv 的质控结果上色。
同时输出 output/bg_coverage.csv：每个 BG 的采样点数 / 通过质控点数 / 已下载图片数，
用来确认每个 block group 都有足够的图。

运行:
    python 04_visualize.py
"""

import os

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd

import config as C

try:
    import contextily as cx
    HAS_CX = True
except ImportError:
    HAS_CX = False

QC_STYLE = [  # (qc_status 列表, 颜色, 图例)
    (["OK"], "#2f9e44", "Kept (good pano)"),
    (["DUPLICATE_PANO"], "#74c0fc", "Duplicate pano (dropped)"),
    (["PANO_OFF_ROAD", "PANO_ON_CROSS_STREET", "PANO_AT_INTERSECTION"], "#f08c00", "Pano misaligned (dropped)"),
    (["NOT_GOOGLE_IMAGERY", "PANO_TOO_OLD"], "#ae3ec9", "User photo / too old (dropped)"),
    (["NO_COVERAGE"], "#adb5bd", "No coverage"),
]


def main():
    bgs = gpd.read_file(C.BLOCK_GROUPS_GEOJSON)
    bgs["GEOID"] = bgs["GEOID"].astype(str)
    bnd = gpd.read_file(C.BOUNDARY_GEOJSON)
    pts = gpd.read_file(C.SAMPLE_POINTS_GEOJSON)
    pts["bg_geoid"] = pts["bg_geoid"].astype(str)

    has_qc = os.path.exists(C.POINT_QC_CSV)
    if has_qc:
        qc = pd.read_csv(C.POINT_QC_CSV, usecols=["point_id", "qc_status"])
        pts = pts.merge(qc, on="point_id", how="left")
        pts["qc_status"] = pts["qc_status"].fillna("NOT_QUERIED")

    # ---- 每个 BG 的覆盖情况 ----
    cov = bgs[["GEOID", "neighborhood"]].rename(columns={"GEOID": "bg_geoid"}).copy()
    cov["n_points"] = cov["bg_geoid"].map(pts.groupby("bg_geoid").size()).fillna(0).astype(int)
    if has_qc:
        ok = pts[pts["qc_status"] == "OK"]
        cov["n_points_ok"] = cov["bg_geoid"].map(ok.groupby("bg_geoid").size()).fillna(0).astype(int)
    if os.path.exists(C.IMAGE_INDEX_CSV):
        idx = pd.read_csv(C.IMAGE_INDEX_CSV, dtype={"view_bg_geoid": str, "bg_geoid": str})
        cov["n_images_by_point_bg"] = cov["bg_geoid"].map(idx.groupby("bg_geoid").size()).fillna(0).astype(int)
        cov["n_images_by_view_bg"] = cov["bg_geoid"].map(idx.groupby("view_bg_geoid").size()).fillna(0).astype(int)
    cov.sort_values(["neighborhood", "bg_geoid"]).to_csv(C.BG_COVERAGE_CSV, index=False)
    thin = cov[cov[("n_points_ok" if has_qc else "n_points")] < 3]
    if len(thin):
        print(f"[!] {len(thin)} 个 BG 可用采样点 < 3，见 {C.BG_COVERAGE_CSV}")

    # ---- 地图：每个研究区一个子图 ----
    hoods = list(bnd["name"])
    fig, axes = plt.subplots(1, len(hoods), figsize=(9 * len(hoods), 10))
    axes = [axes] if len(hoods) == 1 else list(axes)
    for ax, hood in zip(axes, hoods):
        b = bnd[bnd["name"] == hood].to_crs(3857)
        g = bgs[bgs["neighborhood"] == hood].to_crs(3857)
        p = pts[pts["neighborhood"] == hood].to_crs(3857)

        g.plot(ax=ax, facecolor="none", edgecolor="#868e96", linewidth=0.6, zorder=2)
        b.plot(ax=ax, facecolor="#f4a26112", edgecolor="#d9480f", linewidth=2.0, zorder=2)

        if has_qc:
            for statuses, color, label in QC_STYLE:
                s = p[p["qc_status"].isin(statuses)]
                if len(s):
                    s.plot(ax=ax, markersize=6, color=color, label=f"{label} ({len(s)})", zorder=3)
            other = p[~p["qc_status"].isin(sum([s for s, _, _ in QC_STYLE], []))]
            if len(other):
                other.plot(ax=ax, markersize=6, color="#e03131", label=f"Other ({len(other)})", zorder=3)
        else:
            p.plot(ax=ax, markersize=5, color="#1971c2", label=f"Sample points ({len(p)})", zorder=3)

        if HAS_CX:
            for src in (cx.providers.Esri.WorldGrayCanvas, cx.providers.OpenStreetMap.Mapnik):
                try:
                    cx.add_basemap(ax, source=src, crs="EPSG:3857", attribution_size=6)
                    break
                except Exception:  # noqa: BLE001
                    continue
        ax.set_axis_off()
        ax.set_title(f"{hood.capitalize()} — {len(g)} block groups, {len(p)} points",
                     fontsize=13, fontweight="bold")
        ax.legend(loc="lower right", fontsize=8, frameon=True)

    fig.suptitle("Study area (2020 Census block groups) & Street View sampling points",
                 fontsize=15, fontweight="bold")
    plt.tight_layout()
    plt.savefig(C.VIS_PNG, dpi=200, bbox_inches="tight")
    print(f"已保存: {C.VIS_PNG}\n        {C.BG_COVERAGE_CSV}")


if __name__ == "__main__":
    main()
