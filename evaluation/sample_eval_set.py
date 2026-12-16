#!/usr/bin/env python3
"""
sample_eval_set.py

Draw a fixed, reproducible evaluation set (default 60 images) from the GSV
download, stratified by neighborhood so Chinatown and Pilsen are represented
in proportion to how many images each has. Images are copied into
eval_set/images/ and listed in eval_set/manifest.csv — these are the images
you hand-label.

Only one heading per sample point is drawn, so the set is not dominated by
four near-duplicate views of the same intersection.

Usage:
    python sample_eval_set.py --images_root ../GSV/output/images --n 60
"""

import argparse
import csv
import random
import shutil
from collections import defaultdict
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Sample a stratified evaluation set of GSV images")
    parser.add_argument("--images_root", type=str, default="../GSV/output/images",
                        help="Folder containing one sub-folder per neighborhood")
    parser.add_argument("--out_dir", type=str, default="./eval_set")
    parser.add_argument("--n", type=int, default=60, help="Total images to draw (50-80 recommended)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    images_root = Path(args.images_root)

    # neighborhood -> point_id -> [image paths]  (point_id = "pt_00000" from "pt_00000_offset000.jpg")
    by_hood = defaultdict(lambda: defaultdict(list))
    for img in sorted(images_root.glob("*/*.jpg")):
        point_id = "_".join(img.stem.split("_")[:2])
        by_hood[img.parent.name][point_id].append(img)
    if not by_hood:
        raise SystemExit(f"No images found under {images_root}/<neighborhood>/")

    total_points = sum(len(points) for points in by_hood.values())
    n = min(args.n, total_points)

    chosen = []
    for hood, points in sorted(by_hood.items()):
        quota = round(n * len(points) / total_points)
        for point_id in rng.sample(sorted(points), min(quota, len(points))):
            chosen.append((hood, point_id, rng.choice(points[point_id])))

    out_images = Path(args.out_dir) / "images"
    out_images.mkdir(parents=True, exist_ok=True)
    with open(Path(args.out_dir) / "manifest.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["image", "neighborhood", "point_id", "source_path"])
        for hood, point_id, img in chosen:
            shutil.copy2(img, out_images / img.name)
            writer.writerow([img.name, hood, point_id, str(img)])

    print(f"Sampled {len(chosen)} images from {total_points} sample points (seed={args.seed})")
    for hood in sorted(by_hood):
        print(f"  {hood:12s} {sum(1 for h, _, _ in chosen if h == hood)}")
    print(f"-> {out_images}")


if __name__ == "__main__":
    main()
