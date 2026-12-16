"""
01_fetch_boundaries.py
-----------------------
确定研究区域 = 一组 2020 Census block group（TIGER/Line）。

流程:
  1. 下载伊利诺伊州 2020 TIGER/Line block group，只留 Cook County；
  2. 如果 config.BLOCK_GROUP_GEOIDS 给了列表 -> 直接用；
     否则下载芝加哥官方参照边界（默认 Community Area: Armour Square #34 /
     Lower West Side #31），选出与参照边界重叠 >= BG_MIN_OVERLAP 的 BG；
  3. 每个研究区 = 选中 BG 的并集。

不需要任何 API key。

运行:
    python 01_fetch_boundaries.py
输出:
    output/block_group_selection.csv  所有候选 BG、重叠比例、是否选中（用来人工核对）
    output/block_groups.geojson       选中的 BG（GEOID, neighborhood）
    output/boundaries.geojson         每个研究区一个多边形（= BG 并集）
"""

import os
import sys

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import shape

import config as C


def _download(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return dest
    print(f"  下载 {url}")
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        tmp = dest + ".part"
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        os.replace(tmp, dest)
    return dest


def load_block_groups():
    if C.LOCAL_TIGER_BG_FILE:
        path = C.LOCAL_TIGER_BG_FILE
    else:
        path = _download(C.TIGER_BG_URL, os.path.join(C.CACHE_DIR, os.path.basename(C.TIGER_BG_URL)))
    bg = gpd.read_file(path)
    bg = bg[bg["COUNTYFP"] == C.COUNTY_FIPS].copy()
    bg["GEOID"] = bg["GEOID"].astype(str)
    print(f"  Cook County block groups: {len(bg)}")
    return bg[["GEOID", "TRACTCE", "BLKGRPCE", "ALAND", "AWATER", "geometry"]].to_crs("EPSG:4326")


def _socrata_geojson(urls):
    last_err = None
    for url in urls:
        try:
            r = requests.get(url, params={"$limit": 5000}, timeout=60)
            r.raise_for_status()
            feats = [f for f in r.json().get("features", []) if f.get("geometry")]
            if feats:
                return gpd.GeoDataFrame(
                    [f["properties"] for f in feats],
                    geometry=[shape(f["geometry"]) for f in feats],
                    crs="EPSG:4326",
                )
        except Exception as e:  # noqa: BLE001
            last_err = e
    raise RuntimeError(f"参照边界下载失败: {last_err}")


def load_reference_polygon(kind, value, cache={}):
    if kind not in cache:
        if C.LOCAL_REFERENCE_FILE:
            cache[kind] = gpd.read_file(C.LOCAL_REFERENCE_FILE).to_crs("EPSG:4326")
        elif kind == "community_area":
            cache[kind] = _socrata_geojson(C.COMMUNITY_AREA_ENDPOINTS)
        elif kind == "neighborhood":
            cache[kind] = _socrata_geojson([C.NEIGHBORHOOD_ENDPOINT])
        else:
            raise ValueError(f"未知的参照类型: {kind}")
    gdf = cache[kind]
    cols = {c.lower(): c for c in gdf.columns}

    if kind == "community_area":
        num_col = next((cols[k] for k in ("area_numbe", "area_num_1", "area_number", "area_num") if k in cols), None)
        if num_col is None:
            raise RuntimeError(f"Community Area 数据里找不到编号字段，现有字段: {list(gdf.columns)}")
        sel = gdf[pd.to_numeric(gdf[num_col], errors="coerce") == int(value)]
        label_col = cols.get("community", num_col)
    else:
        name_col = cols.get("pri_neigh")
        if name_col is None:
            raise RuntimeError(f"Neighborhoods 数据里找不到 pri_neigh 字段，现有字段: {list(gdf.columns)}")
        sel = gdf[gdf[name_col].astype(str).str.strip().str.upper() == str(value).strip().upper()]
        label_col = name_col

    if sel.empty:
        raise RuntimeError(f"参照边界里找不到 {kind}={value}")
    label = ", ".join(sorted(set(sel[label_col].astype(str))))
    return sel.geometry.union_all() if hasattr(sel.geometry, "union_all") else sel.geometry.unary_union, label


def main():
    print("[1/3] 读取 TIGER/Line 2020 block groups ...")
    bg = load_block_groups()
    bg_m = bg.to_crs(C.CRS_M)
    bg_m["bg_area"] = bg_m.geometry.area

    selection_rows = []
    selected = []
    print("\n[2/3] 选择每个研究区的 block group ...")
    for name in C.REFERENCE:
        manual = [str(g) for g in C.BLOCK_GROUP_GEOIDS.get(name, []) if str(g).strip()]
        if manual:
            missing = sorted(set(manual) - set(bg["GEOID"]))
            if missing:
                print(f"  [ERROR] {name}: 这些 GEOID 在 TIGER 2020 Cook County 里不存在: {missing}", file=sys.stderr)
                sys.exit(1)
            chosen = bg[bg["GEOID"].isin(manual)].copy()
            print(f"  [{name}] 使用 config 里手动给定的 {len(chosen)} 个 GEOID")
            for g in manual:
                selection_rows.append(dict(neighborhood=name, GEOID=g, overlap_ratio=None,
                                           selected=True, rule="manual"))
        else:
            kind, value = C.REFERENCE[name]
            ref_poly, label = load_reference_polygon(kind, value)
            ref_m = gpd.GeoSeries([ref_poly], crs="EPSG:4326").to_crs(C.CRS_M).iloc[0]
            cand = bg_m[bg_m.intersects(ref_m)].copy()
            cand["overlap_ratio"] = cand.geometry.intersection(ref_m).area / cand["bg_area"]
            cand = cand[cand["overlap_ratio"] > 0.001]
            cand["selected"] = cand["overlap_ratio"] >= C.BG_MIN_OVERLAP
            for _, r in cand.sort_values("GEOID").iterrows():
                selection_rows.append(dict(neighborhood=name, GEOID=r["GEOID"],
                                           overlap_ratio=round(float(r["overlap_ratio"]), 4),
                                           selected=bool(r["selected"]),
                                           rule=f"{kind}={value} ({label})"))
            chosen = bg[bg["GEOID"].isin(cand.loc[cand["selected"], "GEOID"])].copy()
            borderline = cand[(cand["overlap_ratio"] > 0.05) & (cand["overlap_ratio"] < 0.95)]
            print(f"  [{name}] 参照 {kind}={value} ({label}): 候选 {len(cand)} 个，选中 {len(chosen)} 个")
            if len(borderline):
                print(f"    注意: {len(borderline)} 个 BG 只部分重叠（5%–95%），请在 "
                      f"block_group_selection.csv 里核对: {sorted(borderline['GEOID'])}")
        chosen["neighborhood"] = name
        selected.append(chosen)

    sel = gpd.GeoDataFrame(pd.concat(selected, ignore_index=True), crs="EPSG:4326")
    dup = sel["GEOID"][sel["GEOID"].duplicated()]
    if len(dup):
        print(f"  [ERROR] 同一个 BG 被分到了两个研究区: {sorted(set(dup))}", file=sys.stderr)
        sys.exit(1)

    pd.DataFrame(selection_rows).to_csv(C.BG_SELECTION_CSV, index=False)
    sel[["GEOID", "neighborhood", "TRACTCE", "BLKGRPCE", "ALAND", "AWATER", "geometry"]].to_file(
        C.BLOCK_GROUPS_GEOJSON, driver="GeoJSON")

    print("\n[3/3] 研究区边界 = 选中 BG 的并集")
    bnd = sel.dissolve(by="neighborhood", as_index=False)[["neighborhood", "geometry"]]
    bnd = bnd.rename(columns={"neighborhood": "name"})
    bnd["n_block_groups"] = bnd["name"].map(sel.groupby("neighborhood").size())
    bnd_m = bnd.to_crs(C.CRS_M)
    bnd["area_km2"] = (bnd_m.geometry.area / 1e6).round(3)
    bnd.to_file(C.BOUNDARY_GEOJSON, driver="GeoJSON")
    for _, r in bnd.iterrows():
        print(f"  - {r['name']}: {r['n_block_groups']} 个 block group, {r['area_km2']} km²")

    print(f"\n已保存: {C.BLOCK_GROUPS_GEOJSON}\n        {C.BOUNDARY_GEOJSON}\n        {C.BG_SELECTION_CSV}")


if __name__ == "__main__":
    main()
