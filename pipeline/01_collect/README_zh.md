# GSV 采集：Chinatown / Pilsen，按 Census block group 定边界

## 0. 在服务器上装环境（一次）

```bash
conda create -n gsv -c conda-forge python=3.11 osmnx geopandas pyogrio contextily -y
conda activate gsv
pip install -r requirements.txt
```

## 1. 填 API key（只在一个地方）

打开 `03_fetch_streetview.py`，**第 5 行**：

```python
GOOGLE_API_KEY = ""   # <- 粘贴到引号里
```

或者不改文件：`export GOOGLE_MAPS_API_KEY="你的key"`（服务器上更安全，key 不会进代码/压缩包）。

## 2. 运行顺序

```bash
python 01_fetch_boundaries.py          # 下载 2020 TIGER BG + 芝加哥 Community Area，选出研究区 BG（免费）
python 02_build_sample_points.py       # OSM 路网 + 采样点（免费）
python 04_visualize.py                 # 先看一眼采样点地图
python 03_fetch_streetview.py --dry-run   # metadata + 质控 + 下载清单 + 预算（免费，不下载）
python 04_visualize.py                 # 看质控地图 + bg_coverage.csv
python 03_fetch_streetview.py          # 正式下载（付费）
```

服务器上跑长任务建议：`nohup python 03_fetch_streetview.py > fetch.log 2>&1 &`。
03 可以随时中断再跑：metadata 有缓存，已下载的图不会重下、不会重复花钱。

## 3. 研究区 = block group（`config.py` 第 1 节）

- 默认：2020 TIGER/Line BG 中，和 Community Area **Armour Square (#34)** / **Lower West Side (#31)**
  重叠 ≥ 50% 的 BG。Community Area 是 tract 拼成的，所以 BG 基本是整块进或整块出。
- 01 会输出 `output/block_group_selection.csv`（每个候选 BG 的重叠比例）。
  想只要唐人街核心、或手动增删 BG：把 GEOID 列表填进 `BLOCK_GROUP_GEOIDS`，再从 01 开始重跑（01/02 免费）。
- GEOID 和 ACS 2019–2023 5-year 的 block group 一致，可直接 join。

## 4. 这一版对"出界 / 漏采 / 重复 / 歪图"的处理

| 问题 | 原因（旧版） | 现在 |
|---|---|---|
| 出界 | 手画矩形当边界 | 边界 = 选中 BG 的并集；边界外的点全部丢掉 |
| 边界上的街 | BG 边界本身就是街道中心线 | 容差 15 m 内保留，标 `perimeter=True`；侧面图如果朝向研究区外就不拍（`SKIP_OUTWARD_SIDE_VIEWS`） |
| 漏采 | 截断路网时丢掉跨边界的路段 | 路网按外扩边界下载，再按点裁剪，区内所有车行道都采 |
| 重复 | 有向图上双向街被从两头各采一次；分隔路两条单行线 | 无向图采样；25 m 内同方向的点去重；多个点吸到同一个全景只留一个 |
| 歪图 | 点被吸附到网格、偏离道路；路口处方向不唯一；用 `location=` 请求时 Google 可能换全景；用户上传的 photosphere | 点在中心线上且离路口 ≥ 15 m；全景的真实位置必须在同一条路上（不在横街、不在路口中间、离中心线 ≤ 15 m）；朝向按**全景所在位置**的道路走向计算；用 `pano=<id>` 精确请求；只要 Google 街景车的图 |
| 高速公路 | `drive` 路网含 Dan Ryan / I-55 | 排除 motorway / motorway_link / trunk_link |

质控结果都在 `output/point_qc.csv` 的 `qc_status` 列（OK / NO_COVERAGE / PANO_OFF_ROAD /
PANO_ON_CROSS_STREET / PANO_AT_INTERSECTION / NOT_GOOGLE_IMAGERY / DUPLICATE_PANO）。
阈值都在 `config.py` 第 3 节，可以调。

## 5. 输出

| 文件 | 内容 |
|---|---|
| `block_groups.geojson` | 选中的 BG（GEOID, neighborhood） |
| `boundaries.geojson` | 每个研究区 = BG 并集 |
| `sample_points.csv/.geojson` | 采样点：`bg_geoid`（所在 BG）、`bg_left`/`bg_right`（道路左右两侧的 BG）、`perimeter`、`road_bearing` |
| `point_qc.csv` | 每个点的 metadata + 质控结果 |
| `image_index.csv` | **每张图一行**：`image_path, point_id, bg_geoid, view_bg_geoid, heading_offset, heading, pano_id, pano_date, 坐标`。分割脚本用它 join |
| `images/{neighborhood}/{point_id}_offset{000,090,180,270}.jpg` | 图片 |
| `bg_coverage.csv` | 每个 BG 的点数/图片数 |

`view_bg_geoid`：offset 090 拍的是道路右侧、270 是左侧，所以在 BG 分界街道上，侧面图归到它
**拍到的那一侧**的 BG；000/180 归到点所在的 BG。按 BG 汇总时用哪一列你可以自己选。

## 6. 费用

Metadata 免费。Static API 每月 10,000 张免费，之后 $7/1000。`--dry-run` 会打印整份清单的估价；
清单超出 `BUDGET_USD` 时 03 会在花钱前停下（`--allow-partial` 可以下载到预算用完为止）。
建议在 Google Cloud Console 给 key 设每日配额上限作为第二道保险。
