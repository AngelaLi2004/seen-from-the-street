"""Cityscapes 19 类（trainId 0–18）定义、调色板、ESG 指标公式 —— 分割脚本和验证脚本共用。"""

import numpy as np

CLASSES = [
    "road", "sidewalk", "building", "wall", "fence", "pole", "traffic light",
    "traffic sign", "vegetation", "terrain", "sky", "person", "rider", "car",
    "truck", "bus", "train", "motorcycle", "bicycle",
]
NUM_CLASSES = len(CLASSES)
IGNORE = 255

PALETTE = [
    (128, 64, 128), (244, 35, 232), (70, 70, 70), (102, 102, 156),
    (190, 153, 153), (153, 153, 153), (250, 170, 30), (220, 220, 0),
    (107, 142, 35), (152, 251, 152), (70, 130, 180), (220, 20, 60),
    (255, 0, 0), (0, 0, 142), (0, 0, 70), (0, 60, 100),
    (0, 80, 100), (0, 0, 230), (119, 11, 32),
]

# Cityscapes 官方 labelId -> trainId（有些标注工具导出的是 labelId）
LABELID_TO_TRAINID = {7: 0, 8: 1, 11: 2, 12: 3, 13: 4, 17: 5, 19: 6, 20: 7, 21: 8, 22: 9,
                      23: 10, 24: 11, 25: 12, 26: 13, 27: 14, 28: 15, 31: 16, 32: 17, 33: 18}


def col(name):
    """列名用的安全写法: 'traffic light' -> 'traffic_light'"""
    return name.replace(" ", "_")


def colorize(label):
    lut = np.zeros((256, 3), dtype=np.uint8)
    for i, c in enumerate(PALETTE):
        lut[i] = c
    return lut[label]


def rgb_to_trainid(rgb):
    """彩色标注图 (H,W,3) -> trainId；不认识的颜色（含黑色背景）-> 255 忽略。"""
    out = np.full(rgb.shape[:2], IGNORE, dtype=np.uint8)
    key = (rgb[..., 0].astype(np.int32) << 16) | (rgb[..., 1].astype(np.int32) << 8) | rgb[..., 2]
    for i, (r, g, b) in enumerate(PALETTE):
        out[key == ((r << 16) | (g << 8) | b)] = i
    return out


def _div(a, b):
    return a / b if b > 0 else float("nan")


ESG_INDICATORS = [
    "sky_view_rate", "green_view_rate", "visual_enclosure", "walkway_ratio",
    "traffic_interference_index", "pedestrian_presence", "relative_walking_width",
    "walking_space_ratio",
]


def esg_indicators(counts):
    """proposal Table 3 的像素比例公式。counts: 长度 19 的像素数数组（按 trainId）。"""
    c = {name: float(counts[i]) for i, name in enumerate(CLASSES)}
    total = float(np.sum(counts))
    vehicle = sum(c[k] for k in ("car", "truck", "bus", "train", "motorcycle"))
    return {
        "sky_view_rate": _div(c["sky"], total),                                  # S/A
        "green_view_rate": _div(c["vegetation"], total),                         # G/A
        "visual_enclosure": _div(c["wall"], c["building"]),                      # WL/B
        "walkway_ratio": _div(c["sidewalk"], c["sidewalk"] + c["road"]),         # W/(W+R)
        "traffic_interference_index": _div(vehicle, c["road"]),                  # V/M
        "pedestrian_presence": _div(c["person"], total),                         # H/A
        "relative_walking_width": _div(c["sidewalk"], c["road"]),                # W/M
        "walking_space_ratio": _div(c["sidewalk"], total),                       # W/A
    }
