# =====================================================================
#  >>>  在这里填你的 Google Maps Platform API Key  <<<
#  （或者不改文件，在服务器上 export GOOGLE_MAPS_API_KEY="你的key"）
#  Key 需要在 Google Cloud Console 里启用 "Street View Static API"
GOOGLE_API_KEY = ""
# =====================================================================
"""
03_fetch_streetview.py
------------------------
三个阶段（都可以断点续跑，重复运行不会重复花钱）:

  阶段 1  Metadata（免费）: 每个采样点查一次附近 METADATA_RADIUS_M 米内的
          Google 街景全景（只查室外、记录全景的真实位置/日期/版权方）。
  阶段 2  质量控制 + 生成下载清单（免费）:
            - 没覆盖 / 不是 Google 街景车拍的(用户上传 photosphere) -> 丢
            - 全景真实位置不在这条路上 / 在横街上 / 在路口中间 -> 丢（这些是歪图的来源）
            - 多个采样点吸到同一个全景 -> 只留一个（去重）
            - 朝向 = 全景所在位置的道路走向 + 偏移量（不是采样点处的走向）
            - 边界街道上朝向研究区外的侧面图 -> 跳过（可在 config 里关掉）
  阶段 3  下载（付费）: 用 pano=<pano_id> 精确请求那个全景，不再用 location=
          （用 location= 时 Google 会自己再吸附一次，可能换成另一个全景，朝向就错了）。

运行:
    python 03_fetch_streetview.py --dry-run   # 只跑阶段 1+2，看清单和预算，不花钱（建议先跑这个）
    python 03_fetch_streetview.py             # 正式下载
    python 03_fetch_streetview.py --allow-partial   # 超预算时下载到预算用完为止

输出:
    output/metadata.csv        每个点的 metadata 原始结果（缓存）
    output/point_qc.csv        每个点的质控结果 qc_status（OK 或被丢掉的原因）
    output/download_plan.csv   下载清单
    output/image_index.csv     已下载图片索引（分割脚本用它 join 回 BG / 坐标）
    output/images/{neighborhood}/{point_id}_offset{000|090|180|270}.jpg
"""

import argparse
import math
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import Point
from shapely.strtree import STRtree

import config as C

METADATA_URL = "https://maps.googleapis.com/maps/api/streetview/metadata"
IMAGE_URL = "https://maps.googleapis.com/maps/api/streetview"
META_FINAL = {"OK", "ZERO_RESULTS", "NOT_FOUND"}   # 这些状态不用重查

_local = threading.local()
_abort = threading.Event()


# ----------------------------------------------------------------------
# 通用
# ----------------------------------------------------------------------
def get_key():
    key = (GOOGLE_API_KEY or "").strip() or os.environ.get("GOOGLE_MAPS_API_KEY", "").strip()
    if not key:
        sys.exit("[ERROR] 没有 API key。请在本文件最顶部 GOOGLE_API_KEY = \"\" 里填上，"
                 "或者 export GOOGLE_MAPS_API_KEY=...")
    return key


def _session():
    if not hasattr(_local, "s"):
        _local.s = requests.Session()
    return _local.s


def http_get(url, params, timeout=30, retries=5):
    """带退避重试（429 / 5xx / 网络错误）。"""
    for attempt in range(retries):
        try:
            r = _session().get(url, params=params, timeout=timeout)
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code}")
            return r
        except requests.RequestException:
            if attempt == retries - 1:
                raise
            time.sleep(min(2 ** attempt, 30))


def bearing_deg(dx, dy):
    return math.degrees(math.atan2(dx, dy)) % 360.0


def local_bearing(line, d, eps=2.0):
    L = line.length
    d0, d1 = max(d - eps, 0.0), min(d + eps, L)
    if d1 - d0 < 1e-6:
        d0, d1 = 0.0, L
    p0, p1 = line.interpolate(d0), line.interpolate(d1)
    return bearing_deg(p1.x - p0.x, p1.y - p0.y)


def axial_diff(a, b):
    d = abs(a - b) % 180.0
    return min(d, 180.0 - d)


def side_of(offset):
    o = offset % 360
    if 45 < o < 135:
        return "right"
    if 225 < o < 315:
        return "left"
    return "along"


# ----------------------------------------------------------------------
# 阶段 1: metadata
# ----------------------------------------------------------------------
def _meta_one(row, key):
    if _abort.is_set():
        return None
    params = {"location": f"{row.lat},{row.lon}", "radius": C.METADATA_RADIUS_M,
              "source": "outdoor", "key": key}
    out = dict(point_id=row.point_id, meta_status=None, pano_id=None, pano_lat=None,
               pano_lon=None, pano_date=None, copyright=None, meta_error=None)
    try:
        d = http_get(METADATA_URL, params, timeout=15).json()
    except Exception as e:  # noqa: BLE001
        out.update(meta_status="REQUEST_ERROR", meta_error=str(e)[:200])
        return out
    st = d.get("status")
    if st == "REQUEST_DENIED":
        _abort.set()
        out.update(meta_status=st, meta_error=d.get("error_message"))
        return out
    loc = d.get("location") or {}
    out.update(meta_status=st, pano_id=d.get("pano_id"), pano_lat=loc.get("lat"),
               pano_lon=loc.get("lng"), pano_date=d.get("date"), copyright=d.get("copyright"),
               meta_error=d.get("error_message"))
    return out


def run_metadata(points, key):
    old = pd.read_csv(C.METADATA_CSV, dtype=str) if os.path.exists(C.METADATA_CSV) else pd.DataFrame()
    if len(old):
        old = old[old["meta_status"].isin(META_FINAL) & old["point_id"].isin(points["point_id"])]
    done = set(old["point_id"]) if len(old) else set()
    todo = points[~points["point_id"].isin(done)]
    print(f"[阶段 1] Metadata（免费）: 已缓存 {len(done)}，需要查询 {len(todo)}")

    rows = []
    if len(todo):
        with ThreadPoolExecutor(C.N_WORKERS) as ex:
            futs = [ex.submit(_meta_one, r, key) for r in todo.itertuples(index=False)]
            for i, f in enumerate(as_completed(futs), 1):
                res = f.result()
                if res:
                    rows.append(res)
                if i % 500 == 0:
                    print(f"  ... {i}/{len(todo)}")
                    pd.concat([old, pd.DataFrame(rows)], ignore_index=True).to_csv(C.METADATA_CSV, index=False)
    meta = pd.concat([old, pd.DataFrame(rows)], ignore_index=True)
    meta.to_csv(C.METADATA_CSV, index=False)
    if _abort.is_set():
        msg = meta.loc[meta["meta_status"] == "REQUEST_DENIED", "meta_error"].dropna()
        sys.exit("[ERROR] Google 拒绝了请求 (REQUEST_DENIED)：key 不对，或者没在 Cloud Console 里"
                 f"启用 Street View Static API / 没开结算。\n  Google 返回: {msg.iloc[0] if len(msg) else ''}")
    n_err = int((meta["meta_status"] == "REQUEST_ERROR").sum())
    if n_err:
        print(f"  [!] {n_err} 个点 metadata 请求失败（网络问题），再跑一次本脚本会自动补查")
    print("  状态分布:", meta["meta_status"].value_counts().to_dict())
    return meta


# ----------------------------------------------------------------------
# 阶段 2: 质控 + 清单
# ----------------------------------------------------------------------
def run_qc(points, meta):
    roads = gpd.read_file(C.ROADS_GPKG, layer="roads")
    roads_geoms = list(roads.geometry)
    tree = STRtree(roads_geoms)
    road_by_id = {eid: i for i, eid in enumerate(roads["edge_id"])}

    df = points.merge(meta, on="point_id", how="left")
    for c in ("pano_lat", "pano_lon"):
        df[c] = pd.to_numeric(df[c], errors="coerce")

    has_loc = df["pano_lat"].notna() & df["pano_lon"].notna()
    pano_m = gpd.GeoSeries(
        [Point(x, y) if ok else None for x, y, ok in zip(df["pano_lon"], df["pano_lat"], has_loc)],
        crs="EPSG:4326").to_crs(C.CRS_M)
    pt_m = gpd.GeoSeries([Point(x, y) for x, y in zip(df["lon"], df["lat"])], crs="EPSG:4326").to_crs(C.CRS_M)

    qc, base_heading, shift, offroad = [], [], [], []
    for i, r in enumerate(df.itertuples(index=False)):
        status, bh, sh, orf = "OK", None, None, None
        if r.meta_status != "OK":
            status = "NO_COVERAGE" if r.meta_status in ("ZERO_RESULTS", "NOT_FOUND") else f"META_{r.meta_status}"
        elif C.ONLY_GOOGLE_IMAGERY and "google" not in str(r.copyright).lower():
            status = "NOT_GOOGLE_IMAGERY"
        elif C.MIN_PANO_DATE and str(r.pano_date) < C.MIN_PANO_DATE:
            status = "PANO_TOO_OLD"
        elif not has_loc.iloc[i]:
            status = "NO_PANO_LOCATION"
        else:
            p = pano_m.iloc[i]
            sh = p.distance(pt_m.iloc[i])
            j = road_by_id.get(r.edge_id)
            if j is None:
                j = int(tree.query_nearest(p)[0])
            own = roads_geoms[j]
            orf = own.distance(p)
            s = own.project(p)
            bh = local_bearing(own, s)
            if abs((bh - r.road_bearing + 180) % 360 - 180) > 90:
                bh = (bh + 180) % 360  # 保持和采样点同一个"前进方向"（offset 090 永远是同一侧）
            L = own.length
            near_inter = ((roads["u_is_intersection"].iloc[j] and s < C.PANO_MIN_DIST_TO_INTERSECTION_M) or
                          (roads["v_is_intersection"].iloc[j] and L - s < C.PANO_MIN_DIST_TO_INTERSECTION_M))
            cross = False
            for k in tree.query(p.buffer(max(orf, 1.0))):
                if k == j:
                    continue
                other = roads_geoms[k]
                dk = other.distance(p)
                if dk + 3.0 < orf and axial_diff(local_bearing(other, other.project(p)), bh) > C.CROSS_STREET_BEARING_TOL_DEG:
                    cross = True
                    break
            if orf > C.PANO_MAX_OFFROAD_M:
                status = "PANO_OFF_ROAD"
            elif cross:
                status = "PANO_ON_CROSS_STREET"
            elif near_inter:
                status = "PANO_AT_INTERSECTION"
        qc.append(status)
        base_heading.append(None if bh is None else round(bh, 2))
        shift.append(None if sh is None else round(sh, 2))
        offroad.append(None if orf is None else round(orf, 2))

    df["qc_status"] = qc
    df["base_heading"] = base_heading
    df["pano_shift_m"] = shift
    df["pano_offroad_m"] = offroad
    df["dup_of"] = None

    # 同一个全景只留一个采样点（离全景最近的那个）
    ok = df[df["qc_status"] == "OK"].sort_values(["pano_shift_m", "point_id"])
    first = ok.drop_duplicates("pano_id", keep="first").set_index("pano_id")["point_id"]
    dup_mask = (df["qc_status"] == "OK") & ~df["point_id"].isin(first.values)
    df.loc[dup_mask, "dup_of"] = df.loc[dup_mask, "pano_id"].map(first)
    df.loc[dup_mask, "qc_status"] = "DUPLICATE_PANO"

    df.to_csv(C.POINT_QC_CSV, index=False)
    print(f"\n[阶段 2] 质控结果（{len(df)} 个采样点）:")
    for k, v in df["qc_status"].value_counts().items():
        print(f"  {k:<24} {v}")

    # ---- 下载清单 ----
    plan, n_outward = [], 0
    for r in df[df["qc_status"] == "OK"].itertuples(index=False):
        for off in C.HEADING_OFFSETS:
            side = side_of(off)
            view_bg = {"right": r.bg_right, "left": r.bg_left}.get(side, r.bg_geoid)
            view_bg = None if pd.isna(view_bg) else view_bg
            if side != "along" and view_bg is None and C.SKIP_OUTWARD_SIDE_VIEWS:
                n_outward += 1
                continue
            image_id = f"{r.point_id}_offset{off:03d}"
            plan.append(dict(
                image_id=image_id,
                image_path=os.path.join("images", r.neighborhood, image_id + ".jpg"),
                point_id=r.point_id, neighborhood=r.neighborhood, bg_geoid=r.bg_geoid,
                view_side=side, view_bg_geoid=view_bg, perimeter=r.perimeter,
                heading_offset=off, heading=round((r.base_heading + off) % 360, 2),
                pano_id=r.pano_id, pano_date=r.pano_date, pano_lat=r.pano_lat, pano_lon=r.pano_lon,
                point_lon=r.lon, point_lat=r.lat, road_bearing=r.road_bearing,
                street_name=r.street_name,
            ))
    plan = pd.DataFrame(plan)
    plan.to_csv(C.DOWNLOAD_PLAN_CSV, index=False)
    print(f"  下载清单: {len(plan)} 张图（跳过边界上朝外的侧面图 {n_outward} 张）")
    return df, plan


# ----------------------------------------------------------------------
# 阶段 3: 下载
# ----------------------------------------------------------------------
def _download_one(r, key):
    if _abort.is_set():
        return r.image_id, "ABORTED"
    out = os.path.join(C.OUT_DIR, r.image_path)
    if os.path.exists(out) and os.path.getsize(out) > 0:
        return r.image_id, "EXISTS"
    params = {"pano": r.pano_id, "size": C.IMAGE_SIZE, "heading": r.heading, "fov": C.FOV,
              "pitch": C.PITCH, "return_error_code": "true", "key": key}
    try:
        resp = http_get(IMAGE_URL, params, timeout=30)
    except Exception as e:  # noqa: BLE001
        return r.image_id, f"ERROR:{str(e)[:80]}"
    if resp.status_code == 403:
        _abort.set()
        return r.image_id, "HTTP_403"
    if resp.status_code == 200 and resp.headers.get("content-type", "").startswith("image"):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        tmp = out + ".part"
        with open(tmp, "wb") as f:
            f.write(resp.content)
        os.replace(tmp, out)
        return r.image_id, "DOWNLOADED"
    return r.image_id, f"HTTP_{resp.status_code}"


def run_download(plan, key, allow_partial):
    exists = plan["image_path"].map(lambda p: os.path.exists(os.path.join(C.OUT_DIR, p)))
    n_total, n_exist = len(plan), int(exists.sum())
    max_images = C.ASSUME_FREE_IMAGES_AVAILABLE + int(C.BUDGET_USD / C.PRICE_PER_1000_IMAGES * 1000)
    total_cost = max(n_total - C.ASSUME_FREE_IMAGES_AVAILABLE, 0) / 1000 * C.PRICE_PER_1000_IMAGES

    print(f"\n[阶段 3] 下载（付费）: 清单 {n_total} 张，已存在 {n_exist} 张，待下载 {n_total - n_exist} 张")
    print(f"  整个清单估算费用 ${total_cost:.2f}（预算 ${C.BUDGET_USD:.2f}，"
          f"假设免费额度剩 {C.ASSUME_FREE_IMAGES_AVAILABLE}）")

    todo = plan[~exists]
    if n_total > max_images:
        if not allow_partial:
            sys.exit(f"[STOP] 清单需要 {n_total} 张，预算最多 {max_images} 张。还没花任何钱。\n"
                     "  调高 config.BUDGET_USD / ASSUME_FREE_IMAGES_AVAILABLE 再跑，"
                     "或加 --allow-partial 下载到预算用完为止。")
        todo = todo.iloc[: max(max_images - n_exist, 0)]
        print(f"  [!] --allow-partial: 本次只下载 {len(todo)} 张")

    counts = {}
    if len(todo):
        with ThreadPoolExecutor(C.N_WORKERS) as ex:
            futs = [ex.submit(_download_one, r, key) for r in todo.itertuples(index=False)]
            for i, f in enumerate(as_completed(futs), 1):
                _, st = f.result()
                counts[st] = counts.get(st, 0) + 1
                if i % 200 == 0:
                    print(f"  ... {i}/{len(todo)}  {counts}")
    if _abort.is_set():
        print("[ERROR] 图片接口返回 403：key 无效 / 没启用 Street View Static API / 配额用完。已停止。")
    print("  本次结果:", counts or "无需下载")

    exists = plan["image_path"].map(lambda p: os.path.exists(os.path.join(C.OUT_DIR, p)))
    index = plan[exists].copy()
    index.to_csv(C.IMAGE_INDEX_CSV, index=False)
    n_new = counts.get("DOWNLOADED", 0)
    print(f"\n完成。图片总数 {len(index)} / 清单 {n_total}；本次新下载 {n_new} 张 "
          f"(≈ ${n_new * C.PRICE_PER_1000_IMAGES / 1000:.2f}，若已超出免费额度)")
    print(f"图片索引: {C.IMAGE_INDEX_CSV}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只跑 metadata + 质控 + 清单，不下载（不花钱）")
    ap.add_argument("--allow-partial", action="store_true", help="超预算时下载到预算用完为止")
    args = ap.parse_args()

    key = get_key()
    points = pd.read_csv(C.SAMPLE_POINTS_CSV, dtype={"bg_geoid": str, "bg_left": str, "bg_right": str})
    need = {"edge_id", "bg_geoid", "road_bearing"}
    if not need <= set(points.columns):
        sys.exit("[ERROR] sample_points.csv 是旧版生成的，请先重新跑 01 和 02。")
    print(f"采样点 {len(points)} 个, 朝向偏移 {C.HEADING_OFFSETS}")

    meta = run_metadata(points, key)
    _, plan = run_qc(points, meta)
    if args.dry_run:
        print("\n--dry-run: 没有下载任何图片。可以先跑 04_visualize.py 看质控地图。")
        return
    if plan.empty:
        sys.exit("下载清单是空的。")
    run_download(plan, key, args.allow_partial)


if __name__ == "__main__":
    main()
