#!/usr/bin/env python3
"""
select_validation_images.py
---------------------------
从已下载的 GSV 图片里抽 N 张（默认 20）做人工标注验证集。
分层抽样: neighborhood × 朝向(offset) 均匀分配，每个采样点最多 1 张，尽量分散到不同 BG。
固定随机种子，可复现（论文里写 seed 即可）。

用法:
    python select_validation_images.py --image_index ../GSV/output/image_index.csv \
        --images_root ../GSV/output --n 20 --out_dir validation
输出:
    validation/images/*.jpg      要标注的图（复制过来，直接拖进 CVAT）
    validation/val_list.csv      抽中的图 + 元数据
    validation/val_list.txt      图片路径列表（给 run_mask2former.py --list 用）
    validation/cvat_labels_raw.json  CVAT 建项目时粘贴到 Labels -> Raw（19 类 + Cityscapes 颜色）
    validation/cvat_labelmap.txt     同样的颜色表（文本版，备查）
"""

import argparse
import json
import random
import shutil
from collections import defaultdict
from pathlib import Path

import pandas as pd

import cityscapes as CS


def write_cvat_labelmap(out):
    lines = ["# label:color_rgb:parts:actions", "background:0,0,0::"]
    lines += [f"{c}:{r},{g},{b}::" for c, (r, g, b) in zip(CS.CLASSES, CS.PALETTE)]
    (out / "cvat_labelmap.txt").write_text("\n".join(lines) + "\n")
    # CVAT 建项目时 Labels -> Raw，直接粘贴这个 JSON，名字和颜色就都对上了
    raw = [{"name": c, "color": "#%02x%02x%02x" % rgb, "type": "polygon", "attributes": []}
           for c, rgb in zip(CS.CLASSES, CS.PALETTE)]
    (out / "cvat_labels_raw.json").write_text(json.dumps(raw, indent=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image_index", required=True, help="GSV/output/image_index.csv")
    ap.add_argument("--images_root", required=True, help="image_path 的根目录（GSV/output）")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out_dir", default="validation")
    args = ap.parse_args()

    df = pd.read_csv(args.image_index, dtype={"bg_geoid": str})
    exists = df["image_path"].map(lambda p: (Path(args.images_root) / p).exists())
    if not exists.all():
        print(f"[!] image_index 里有 {int((~exists).sum())} 张图在磁盘上找不到，已排除")
    df = df[exists]
    rng = random.Random(args.seed)

    strata = defaultdict(list)
    for r in df.itertuples(index=False):
        strata[(r.neighborhood, int(r.heading_offset))].append(r)
    keys = sorted(strata)
    for k in keys:
        rng.shuffle(strata[k])

    chosen, used_points, bg_count = [], set(), defaultdict(int)
    # 轮流从每个层里抽，优先选还没被抽过的 BG
    while len(chosen) < args.n and any(strata[k] for k in keys):
        for k in keys:
            if len(chosen) >= args.n:
                break
            pool = [r for r in strata[k] if r.point_id not in used_points]
            if not pool:
                strata[k] = []
                continue
            r = min(pool, key=lambda x: bg_count[x.bg_geoid])
            strata[k].remove(r)
            chosen.append(r)
            used_points.add(r.point_id)
            bg_count[r.bg_geoid] += 1

    sel = pd.DataFrame(chosen)
    out = Path(args.out_dir)
    (out / "images").mkdir(parents=True, exist_ok=True)
    paths = []
    for r in sel.itertuples(index=False):
        src = Path(args.images_root) / r.image_path
        dst = out / "images" / src.name
        shutil.copy2(src, dst)
        paths.append(str(dst.resolve()))
    sel.to_csv(out / "val_list.csv", index=False)
    (out / "val_list.txt").write_text("\n".join(paths) + "\n")
    write_cvat_labelmap(out)

    print(f"抽了 {len(sel)} 张 (seed={args.seed})，覆盖 {sel['bg_geoid'].nunique()} 个 BG")
    print(sel.groupby(["neighborhood", "heading_offset"]).size().to_string())
    print(f"\n-> {out / 'images'}\n-> {out / 'cvat_labelmap.txt'}")


if __name__ == "__main__":
    main()
