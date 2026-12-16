"""
config.py
---------
所有脚本共用的配置。改好之后依次跑 01 -> 02 -> 03 -> 04。

>>> Google API Key 不在这里填 —— 见 03_fetch_streetview.py 最顶部的 GOOGLE_API_KEY。<<<
"""

import os

# ======================================================================
# 1) 研究区域 = 一组 Census Block Group（2020 TIGER/Line，和 ACS 2019–2023 对齐）
# ======================================================================
# 研究区域边界 **完全由 block group 拼成**：采样点只会落在这些 block group 里，
# 且这些 block group 里所有可行车道路都会被采样。
#
# 怎么决定哪些 block group 属于 Chinatown / Pilsen：
#   (a) 如果 BLOCK_GROUP_GEOIDS 里给了 GEOID 列表 -> 就用这个列表，一个不多一个不少；
#   (b) 否则用 REFERENCE 里的芝加哥官方边界做参照，选出和参照边界重叠面积
#       >= BG_MIN_OVERLAP 的 block group。
#       默认参照 = Community Area（Chinatown → Armour Square #34，Pilsen → Lower West Side #31），
#       和 proposal 里 "Chinatown (Armour Square) / Pilsen (Lower West Side)" 的定义一致。
#       芝加哥 Community Area 是由 census tract 拼起来的，所以 block group
#       基本是要么完全在里面、要么完全在外面，不会被切开。
#
# 01 跑完会输出 output/block_group_selection.csv（所有候选 BG + 重叠比例 + 是否选中），
# 想手动增删就把最终 GEOID 抄到 BLOCK_GROUP_GEOIDS 里再跑一次 01。
# GEOID 是 12 位：17(州) 031(县) xxxxxx(tract) x(BG)，例如 "170313401001"。

REFERENCE = {
    # 参照类型二选一:
    #   ("community_area", 编号)                 —— Chicago Community Areas 数据集
    #   ("neighborhood", "pri_neigh 名称")        —— Chicago Neighborhoods 数据集 (bbvz-uum9)
    "chinatown": ("community_area", 34),   # ARMOUR SQUARE
    "pilsen":    ("community_area", 31),   # LOWER WEST SIDE
}
BG_MIN_OVERLAP = 0.5

BLOCK_GROUP_GEOIDS = {
    "chinatown": [],   # 留空 = 自动按 REFERENCE 选
    "pilsen": [],
}

# 数据源（都免费、不需要 key）
TIGER_BG_URL = "https://www2.census.gov/geo/tiger/TIGER2020/BG/tl_2020_17_bg.zip"  # Illinois
COUNTY_FIPS = "031"  # Cook County
COMMUNITY_AREA_ENDPOINTS = [
    "https://data.cityofchicago.org/resource/igwz-8jzy.geojson",
    "https://data.cityofchicago.org/resource/cauq-8yn6.geojson",
]
NEIGHBORHOOD_ENDPOINT = "https://data.cityofchicago.org/resource/bbvz-uum9.geojson"
# 如果服务器访问不了上面的网址，可以自己下载好文件，把本地路径填在这里（shp/geojson/zip 都行）
LOCAL_TIGER_BG_FILE = None
LOCAL_REFERENCE_FILE = None

# 米制投影坐标系（UTM 16N，覆盖芝加哥），所有距离计算都在这个坐标系里做
CRS_M = "EPSG:32616"

# ======================================================================
# 2) 路网 + 采样点
# ======================================================================
NETWORK_TYPE = "drive"            # Street View 车是沿车行道拍的；'drive' 不含小巷(service)
# 高速/匝道上的照片对街景 ESG 没意义，而且视角经常是歪的 -> 直接排除
EXCLUDE_HIGHWAY_TYPES = {"motorway", "motorway_link", "trunk_link"}
EXCLUDE_TUNNELS = True

SAMPLING_INTERVAL_M = 50          # 沿路每 50 m 一个点（proposal 6.1.1）

# 路口附近道路方向不唯一，拍出来的图最容易"歪"/对着另一条街。
# 采样点离路口(>=3 条街交汇的节点)至少这么远：
INTERSECTION_BUFFER_M = 15

# 去重：两点距离 < 这个值 且 道路方向接近（比如双向分隔路的两条单行线）只保留一个
MIN_POINT_SPACING_M = 25
DUPLICATE_BEARING_TOL_DEG = 30

# 边界容差：Census BG 边界本身就是沿着街道中心线划的，OSM 中心线和 TIGER 中心线
# 会差几米。离研究区边界 <= 这个距离的点算"边界街道上的点"，保留但会打标记
# (perimeter=True)，其余在边界外的点全部丢掉。
BOUNDARY_TOLERANCE_M = 15

# 判断一个点左右两侧属于哪个 BG：沿垂直于道路方向各探出这么远
SIDE_PROBE_M = 20

# ======================================================================
# 3) Street View 拍摄参数
# ======================================================================
# 相对道路走向的偏移：0=沿路向前, 90=右侧立面, 180=沿路向后, 270=左侧立面
HEADING_OFFSETS = [0, 90, 180, 270]
IMAGE_SIZE = "640x640"   # Static API 上限
FOV = 90
PITCH = 0

# 边界街道上，侧面(90/270)朝向研究区外面的那张图要不要跳过（那张拍的是区外的房子）
SKIP_OUTWARD_SIDE_VIEWS = True

# ---- 防"歪图"质量控制（03 里用）----
METADATA_RADIUS_M = 25        # 只在采样点 25 m 内找全景
PANO_MAX_OFFROAD_M = 15       # 全景实际位置离本条路中心线 > 15 m -> 不在这条路上，丢
PANO_MIN_DIST_TO_INTERSECTION_M = 8   # 全景被吸到路口中间 -> 丢
CROSS_STREET_BEARING_TOL_DEG = 30     # 全景离另一条方向不同的街更近 -> 拍的是横街，丢
ONLY_GOOGLE_IMAGERY = True    # 只要 Google 街景车拍的；用户上传的 photosphere 经常是歪的/室内
MIN_PANO_DATE = None          # 例如 "2019-01"；None = 不限（metadata 默认返回最新的全景）

# ======================================================================
# 4) 预算
# ======================================================================
# Street View Static API: 每月 10,000 次免费，之后 $7 / 1000（0–100k 档）
# Metadata API: 免费
BUDGET_USD = 100.0
FREE_IMAGES_PER_MONTH = 10000
PRICE_PER_1000_IMAGES = 7.00
ASSUME_FREE_IMAGES_AVAILABLE = 0   # 保守：假设免费额度已用完。确定本月没用过可以改成 10000

N_WORKERS = 8                 # 并发请求数

# ======================================================================
# 5) 输出路径
# ======================================================================
OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
CACHE_DIR = os.path.join(OUT_DIR, "cache")

BG_SELECTION_CSV = os.path.join(OUT_DIR, "block_group_selection.csv")
BLOCK_GROUPS_GEOJSON = os.path.join(OUT_DIR, "block_groups.geojson")   # 选中的 BG
BOUNDARY_GEOJSON = os.path.join(OUT_DIR, "boundaries.geojson")         # 每个研究区 = BG 的并集

ROADS_GPKG = os.path.join(OUT_DIR, "roads.gpkg")
SAMPLE_POINTS_CSV = os.path.join(OUT_DIR, "sample_points.csv")
SAMPLE_POINTS_GEOJSON = os.path.join(OUT_DIR, "sample_points.geojson")

METADATA_CSV = os.path.join(OUT_DIR, "metadata.csv")          # 每个点的 metadata 原始结果（缓存，可续跑）
POINT_QC_CSV = os.path.join(OUT_DIR, "point_qc.csv")          # 每个点是否通过质控 + 原因
DOWNLOAD_PLAN_CSV = os.path.join(OUT_DIR, "download_plan.csv")
IMAGE_INDEX_CSV = os.path.join(OUT_DIR, "image_index.csv")    # 每张已下载图片一行（给分割脚本 join 用）
IMAGES_DIR = os.path.join(OUT_DIR, "images")

VIS_PNG = os.path.join(OUT_DIR, "boundary_and_points_map.png")
BG_COVERAGE_CSV = os.path.join(OUT_DIR, "bg_coverage.csv")

os.makedirs(OUT_DIR, exist_ok=True)
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(IMAGES_DIR, exist_ok=True)
