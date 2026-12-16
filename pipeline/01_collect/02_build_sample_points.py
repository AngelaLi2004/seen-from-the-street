"""
02_build_sample_points.py
---------------------------
在 01 选出的 block group 范围内，沿 OSM 车行道每 50 m 布一个采样点。

和旧版相比改了这些（都是为了 "边界内全覆盖、不出界、不重复、不歪"）：
  * 路网用 *无向图* 采样 —— 旧版在有向图上采，双向街道会从两头各采一遍，
    产生错位的近重复点；
  * 点就放在道路中心线上，不再吸附到网格（旧版吸附到 25 m 网格会把点
    挪离道路最多 ~17 m，导致 Street View 找到旁边街道的全景 -> 歪图）；
  * 每条路段上的点居中分布，并且离路口至少 INTERSECTION_BUFFER_M 米
    （路口处道路方向不唯一，是歪图的主要来源）；
  * 双向分隔路（两条平行单行线）上的近重复点去掉；
  * 排除高速公路和匝道；
  * 只保留落在研究区（BG 并集）内的点；边界街道（BG 边界本身就是街道中心线）
    上的点在容差内保留，并记录它左右两侧各属于哪个 BG；
  * 不再自动抽稀 —— 研究区内的路全部采到；超预算会提示，由你决定。

运行:
    python 02_build_sample_points.py
输出:
    output/roads.gpkg               无向路网（米制投影），03 用它判断全景是否在同一条路上
    output/sample_points.csv/.geojson
"""

import math
import sys

import geopandas as gpd
import osmnx as ox
import pandas as pd
from shapely.geometry import Point
from shapely.strtree import STRtree

import config as C

ox.settings.log_console = False
ox.settings.use_cache = True
ox.settings.cache_folder = C.CACHE_DIR


# ----------------------------------------------------------------------
# 几何小工具
# ----------------------------------------------------------------------
def bearing_deg(dx, dy):
    """米制坐标下的方位角：正北=0°，顺时针。"""
    return math.degrees(math.atan2(dx, dy)) % 360.0


def local_bearing(line, d, eps=2.0):
    L = line.length
    d0, d1 = max(d - eps, 0.0), min(d + eps, L)
    if d1 - d0 < 1e-6:
        d0, d1 = 0.0, L
    p0, p1 = line.interpolate(d0), line.interpolate(d1)
    return bearing_deg(p1.x - p0.x, p1.y - p0.y)


def offset_point(x, y, bearing, dist):
    t = math.radians(bearing)
    return Point(x + dist * math.sin(t), y + dist * math.cos(t))


def axial_diff(a, b):
    """两条"线"的方向差（不区分正反向），0–90°。"""
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def _first(v):
    if isinstance(v, (list, tuple)):
        return v[0] if v else None
    return v


def _vals(v):
    vals = v if isinstance(v, (list, tuple)) else [v]
    return {x for x in vals if isinstance(x, str)}


def _is_excluded(row):
    if _vals(row.get("highway")) & set(C.EXCLUDE_HIGHWAY_TYPES):
        return True
    if C.EXCLUDE_TUNNELS and (_vals(row.get("tunnel")) - {"no"}):
        return True
    return False


# ----------------------------------------------------------------------
# 路网
# ----------------------------------------------------------------------
def build_roads(study_union_wgs):
    """下载研究区（外扩一点）内的车行道，转成无向路段 GeoDataFrame（米制）。"""
    buf_deg_poly = (
        gpd.GeoSeries([study_union_wgs], crs="EPSG:4326").to_crs(C.CRS_M)
        .buffer(C.BOUNDARY_TOLERANCE_M + 2 * C.SAMPLING_INTERVAL_M)
        .to_crs("EPSG:4326").iloc[0]
    )
    print(f"  从 OSM 下载路网 (network_type='{C.NETWORK_TYPE}') ...")
    G = ox.graph_from_polygon(buf_deg_poly, network_type=C.NETWORK_TYPE,
                              simplify=True, retain_all=True, truncate_by_edge=True)
    print(f"  原始有向图: {len(G.nodes)} 节点, {len(G.edges)} 边")
    Gu = ox.convert.to_undirected(G)
    nodes, edges = ox.convert.graph_to_gdfs(Gu, nodes=True, edges=True)
    return nodes, edges


def prepare_edges(nodes, edges):
    edges = edges.reset_index()
    excl = edges.apply(_is_excluded, axis=1)
    print(f"  排除高速/匝道/隧道路段: {int(excl.sum())} 条")
    edges = edges[~excl].copy()

    # 路口 = 现实中 >=3 条街交汇的节点（osmnx 的 street_count，在截断前计算，边界处也准）
    sc = nodes["street_count"] if "street_count" in nodes.columns else None
    if sc is None:
        deg = pd.concat([edges["u"], edges["v"]]).value_counts()
        sc = deg
    is_inter = (sc >= 3)
    edges["u_is_intersection"] = edges["u"].map(is_inter).fillna(False).astype(bool)
    edges["v_is_intersection"] = edges["v"].map(is_inter).fillna(False).astype(bool)

    edges["edge_id"] = edges["u"].astype(str) + "_" + edges["v"].astype(str) + "_" + edges["key"].astype(str)
    edges["highway"] = edges["highway"].map(_first).astype(str)
    edges["street_name"] = edges["name"].map(_first) if "name" in edges.columns else None
    edges = edges.to_crs(C.CRS_M)
    edges["length_m"] = edges.geometry.length
    keep = ["edge_id", "u", "v", "highway", "street_name", "u_is_intersection",
            "v_is_intersection", "length_m", "geometry"]
    return gpd.GeoDataFrame(edges[keep].reset_index(drop=True), crs=C.CRS_M)


# ----------------------------------------------------------------------
# 采样
# ----------------------------------------------------------------------
def sample_edges(edges):
    rows, n_short = [], 0
    for e in edges.itertuples(index=False):
        line, L = e.geometry, e.length_m
        bu = C.INTERSECTION_BUFFER_M if e.u_is_intersection else 0.0
        bv = C.INTERSECTION_BUFFER_M if e.v_is_intersection else 0.0
        usable = L - bu - bv
        if usable < 0:
            # 两个路口之间的短路段：够长就在正中放一个点，太短（多是路口内部连接段）跳过
            if L >= 20:
                p = line.interpolate(L / 2)
                rows.append(dict(edge_id=e.edge_id, dist_along_edge_m=round(L / 2, 2),
                                 road_bearing=round(local_bearing(line, L / 2), 2),
                                 highway=e.highway, street_name=e.street_name, geometry=p))
            else:
                n_short += 1
            continue
        n = int(usable // C.SAMPLING_INTERVAL_M) + 1
        start = bu + (usable - (n - 1) * C.SAMPLING_INTERVAL_M) / 2.0
        for i in range(n):
            d = start + i * C.SAMPLING_INTERVAL_M
            p = line.interpolate(d)
            rows.append(dict(edge_id=e.edge_id, dist_along_edge_m=round(d, 2),
                             road_bearing=round(local_bearing(line, d), 2),
                             highway=e.highway, street_name=e.street_name, geometry=p))
    print(f"  沿路段采样: {len(rows)} 个候选点（跳过 {n_short} 条过短路段）")
    return gpd.GeoDataFrame(rows, crs=C.CRS_M)


def dedupe_points(pts):
    """贪心去重：已保留点 MIN_POINT_SPACING_M 内、且道路方向接近的点视为重复
    （典型情况：双向分隔路在 OSM 里是两条平行单行线）。用网格哈希，O(n)。"""
    cell = C.MIN_POINT_SPACING_M
    grid = {}
    keep = []
    for i, r in enumerate(pts.itertuples(index=False)):
        x, y = r.geometry.x, r.geometry.y
        cx, cy = int(x // cell), int(y // cell)
        dup = False
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for (kx, ky, kb) in grid.get((gx, gy), ()):
                    if (math.hypot(kx - x, ky - y) < C.MIN_POINT_SPACING_M
                            and axial_diff(kb, r.road_bearing) < C.DUPLICATE_BEARING_TOL_DEG):
                        dup = True
                        break
                if dup:
                    break
            if dup:
                break
        if not dup:
            keep.append(i)
            grid.setdefault((cx, cy), []).append((x, y, r.road_bearing))
    out = pts.iloc[keep].reset_index(drop=True)
    print(f"  去重（双向分隔路 / 重叠路段）: 去掉 {len(pts) - len(out)} 个，剩 {len(out)} 个")
    return out


def assign_block_groups(pts, bgs_m, study_union_m):
    # 1) 只保留研究区内 + 边界容差内的点
    near = pts.geometry.distance(study_union_m) <= C.BOUNDARY_TOLERANCE_M
    n_out = int((~near).sum())
    pts = pts[near].reset_index(drop=True)
    print(f"  去掉研究区外的点: {n_out} 个，剩 {len(pts)} 个")

    bg_geoms = list(bgs_m.geometry)
    bg_ids = list(bgs_m["GEOID"])
    bg_hood = dict(zip(bgs_m["GEOID"], bgs_m["neighborhood"]))
    tree = STRtree(bg_geoms)

    def bg_of(pt):
        hits = tree.query(pt, predicate="within")
        return bg_ids[hits[0]] if len(hits) else None

    bg_c, bg_l, bg_r = [], [], []
    for r in pts.itertuples(index=False):
        p = r.geometry
        c = bg_of(p)
        if c is None:  # 在边界街道上、刚好落在研究区外几米
            j = tree.query_nearest(p)[0]
            c = bg_ids[j]
        bg_c.append(c)
        bg_l.append(bg_of(offset_point(p.x, p.y, r.road_bearing - 90, C.SIDE_PROBE_M)))
        bg_r.append(bg_of(offset_point(p.x, p.y, r.road_bearing + 90, C.SIDE_PROBE_M)))

    pts["bg_geoid"] = bg_c
    pts["bg_left"] = bg_l
    pts["bg_right"] = bg_r
    pts["neighborhood"] = pts["bg_geoid"].map(bg_hood)
    pts["perimeter"] = pts["bg_left"].isna() | pts["bg_right"].isna()
    pts["on_bg_boundary"] = pts["bg_left"].fillna("") != pts["bg_right"].fillna("")
    return pts


def main():
    bgs = gpd.read_file(C.BLOCK_GROUPS_GEOJSON)
    if bgs.empty:
        sys.exit("[ERROR] block_groups.geojson 是空的，先跑 01_fetch_boundaries.py")
    bgs["GEOID"] = bgs["GEOID"].astype(str)
    bgs_m = bgs.to_crs(C.CRS_M)
    study_union_wgs = bgs.geometry.union_all() if hasattr(bgs.geometry, "union_all") else bgs.geometry.unary_union
    study_union_m = bgs_m.geometry.union_all() if hasattr(bgs_m.geometry, "union_all") else bgs_m.geometry.unary_union

    print(f"研究区: {len(bgs)} 个 block group "
          f"({', '.join(f'{k}={v}' for k, v in bgs['neighborhood'].value_counts().items())})")

    nodes, edges_raw = build_roads(study_union_wgs)
    edges = prepare_edges(nodes, edges_raw)

    pts = sample_edges(edges)
    pts = dedupe_points(pts)
    pts = assign_block_groups(pts, bgs_m, study_union_m)

    # 只保存和研究区有关的路段（03 判断全景位置用；保留外扩一圈，横街判断需要）
    edges = edges[edges.geometry.distance(study_union_m) <= C.BOUNDARY_TOLERANCE_M + 60]
    edges.to_file(C.ROADS_GPKG, layer="roads", driver="GPKG")

    pts = pts.sort_values(["neighborhood", "bg_geoid", "edge_id", "dist_along_edge_m"]).reset_index(drop=True)
    pts["point_id"] = [f"pt_{i:05d}" for i in range(len(pts))]
    pts_wgs = pts.to_crs("EPSG:4326")
    pts_wgs["lon"] = pts_wgs.geometry.x.round(7)
    pts_wgs["lat"] = pts_wgs.geometry.y.round(7)
    cols = ["point_id", "neighborhood", "bg_geoid", "bg_left", "bg_right", "perimeter",
            "on_bg_boundary", "lon", "lat", "road_bearing", "edge_id", "dist_along_edge_m",
            "highway", "street_name"]
    pts_wgs[cols + ["geometry"]].to_file(C.SAMPLE_POINTS_GEOJSON, driver="GeoJSON")
    pts_wgs[cols].to_csv(C.SAMPLE_POINTS_CSV, index=False)

    # ---------------- 汇总 + 预算 ----------------
    n_off = len(C.HEADING_OFFSETS)
    side = [o for o in C.HEADING_OFFSETS if 45 < o % 360 < 135 or 225 < o % 360 < 315]
    n_img = len(pts) * n_off
    if C.SKIP_OUTWARD_SIDE_VIEWS:
        outward = 0
        for o in side:
            col = "bg_right" if 45 < o % 360 < 135 else "bg_left"
            outward += int(pts[col].isna().sum())
        n_img -= outward
    billable = max(n_img - C.ASSUME_FREE_IMAGES_AVAILABLE, 0)
    cost = billable / 1000 * C.PRICE_PER_1000_IMAGES

    print("\n" + "=" * 64)
    for hood, g in pts.groupby("neighborhood"):
        n_bg_total = int((bgs["neighborhood"] == hood).sum())
        print(f"{hood:>10}: {len(g):5d} 个点, 覆盖 {g['bg_geoid'].nunique()}/{n_bg_total} 个 BG, "
              f"边界街道上的点 {int(g['perimeter'].sum())}")
    empty_bgs = sorted(set(bgs["GEOID"]) - set(pts["bg_geoid"]))
    if empty_bgs:
        print(f"[!] 这些 BG 里一个点都没有（可能没有车行道，比如公园/铁路站场）: {empty_bgs}")
    print("-" * 64)
    print(f"采样点合计 {len(pts)}，朝向 {C.HEADING_OFFSETS}")
    print(f"预计最多需要 {n_img} 张图（03 去掉无覆盖/歪图/重复全景后会更少）")
    print(f"按最坏情况估算: ${cost:.2f}（假设免费额度剩 {C.ASSUME_FREE_IMAGES_AVAILABLE} 张，"
          f"预算 ${C.BUDGET_USD:.2f}）")
    if cost > C.BUDGET_USD:
        print("[!] 最坏情况会超预算。03 默认会在开始付费下载前停下；可以调高 BUDGET_USD，"
              "或把 HEADING_OFFSETS 改成 [90, 270] 只拍两侧立面。")
    print("=" * 64)
    print(f"\n已保存: {C.SAMPLE_POINTS_CSV}\n        {C.SAMPLE_POINTS_GEOJSON}\n        {C.ROADS_GPKG}")


if __name__ == "__main__":
    main()
