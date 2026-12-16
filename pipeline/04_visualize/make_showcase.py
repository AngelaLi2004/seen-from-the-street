#!/usr/bin/env python3
"""
make_showcase.py — "street cards" for a small, curated set of sampling points.

Each card shows the four road-relative Street View images of one point, the
Mask2Former segmentation over them, and the point's E/S/G/ESG scores with the
seven indicators. Only these few points are published (with Google attribution);
the full image set is not redistributed (Google Maps Platform Terms).

Needs the raw images and label PNGs, which are not in the repository:
    python make_showcase.py --images_dir <.../GSV/output/images> --labels_dir <.../m2f_out/labels>
Run after ../03_score/esg_scores.py. Writes docs/showcase/.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs"
DEST = ROOT / "docs" / "showcase"

# point_id -> (title, what to look for)
SHOWCASE = {
    "pt_00405": ("Archer Avenue, Chinatown core",
                 "In the High–High cluster: people on the sidewalks and light traffic pressure, so S is far above average."),
    "pt_00477": ("Wentworth Avenue, Chinatown",
                 "The commercial spine. People drive the Social score even though there's almost no greenery."),
    "pt_00581": ("West 22nd Place, Chinatown",
                 "Dense residential street lined with parked cars on both curbs. Vehicle pressure pulls S far below average."),
    "pt_00254": ("South LaSalle Street, southern Chinatown",
                 "Expressway edge: concrete barriers read as blank wall and there is no shade, so E falls to among the lowest in the study area."),
    "pt_01571": ("West Cullerton Street, Pilsen",
                 "In the greenest block group: about 40% of the view is vegetation. The same block group has the lowest Social score."),
    "pt_01476": ("West 18th Place, northwestern Pilsen",
                 "The lowest-scoring point in the Low–Low cluster: cars crowd the roadway, little sidewalk in view, no one walking."),
    "pt_01580": ("South Hoyne Avenue, Pilsen",
                 "A High–Low outlier next to the Low–Low cluster: similar fabric, but more visible sidewalk and fewer cars in the street."),
    "pt_00826": ("West 18th Street, Pilsen",
                 "Pilsen's main commercial street. Pedestrians and low traffic pressure give it one of the neighborhood's top Social scores."),
    "pt_01049": ("South Blue Island Avenue, Pilsen",
                 "Pilsen's highest-ESG point: people, wide sidewalks, and street infrastructure together."),
    "pt_01890": ("West 31st Street, industrial Pilsen",
                 "Ratios can reward emptiness: no vehicles and no people, yet S is above average. That is quiet, not social vitality."),
    "pt_00374": ("Cermak Road under the rail viaduct, Chinatown",
                 "What the model gets wrong: Cityscapes has no elevated rail, so the viaduct's underside is read as road, wall and signs. Validation on Chicago imagery comes next."),
}

HEADINGS = [(0, "forward"), (90, "right"), (180, "back"), (270, "left")]
CITYSCAPES = np.array([
    (128, 64, 128), (244, 35, 232), (70, 70, 70), (102, 102, 156), (190, 153, 153), (153, 153, 153),
    (250, 170, 30), (220, 220, 0), (107, 142, 35), (152, 251, 152), (70, 130, 180), (220, 20, 60),
    (255, 0, 0), (0, 0, 142), (0, 0, 70), (0, 60, 100), (0, 80, 100), (0, 0, 230), (119, 11, 32)], np.uint8)
IND = [("green_view_rate", "Green view", "E", "pct"), ("sky_view_rate", "Open sky", "E", "pct"),
       ("visual_enclosure", "Blank walls", "E", "ratio"), ("traffic_interference_index", "Vehicle pressure", "S", "ratio"),
       ("pedestrian_presence", "Pedestrians", "S", "pct"), ("walking_space_ratio", "Sidewalk", "G", "pct"),
       ("street_infrastructure", "Street furniture", "G", "pct")]
LEGEND = [("road", 0), ("sidewalk", 1), ("building", 2), ("wall", 3), ("vegetation", 8), ("sky", 10),
          ("person", 11), ("car", 13), ("pole", 5), ("sign", 7)]
INK, MUTED, PAPER = "#1f2430", "#6b7280", "#fbfaf7"
NB = {"chinatown": ("Chinatown", "#c2410c"), "pilsen": ("Pilsen", "#0f766e")}


def score_color(v: float) -> str:
    from matplotlib.colors import LinearSegmentedColormap
    cm = LinearSegmentedColormap.from_list("esg", ["#6d2e5b", "#c98bb0", "#f3efe7", "#8fc0a0", "#1f6f4a"])
    return cm(np.clip((v / 2.5 + 1) / 2, 0, 1))


def fmt(v: float, kind: str) -> str:
    if np.isnan(v):
        return "–"
    return f"{v:.2f}" if kind == "ratio" else (f"{v * 100:.2f}%" if v < 0.01 else f"{v * 100:.1f}%")


def card(pid, row, med, images_dir: Path, labels_dir: Path, dest: Path):
    nb = row.neighborhood
    fig = plt.figure(figsize=(15, 6.2), facecolor=PAPER)
    title, note = SHOWCASE[pid]
    fig.text(0.015, 0.955, title, fontsize=17, fontweight="bold", color=INK, va="top")
    fig.text(0.015, 0.885, f"{NB[nb][0]} · block group {row.bg_geoid} · {pid} · imagery {row.pano_date}",
             fontsize=10, color=NB[nb][1], va="top")
    fig.text(0.015, 0.835, note, fontsize=10.5, color=INK, va="top")

    w, h, x0, y_top, y_bot = 0.165, 0.32, 0.015, 0.43, 0.075
    for k, (off, name) in enumerate(HEADINGS):
        img_p = images_dir / nb / f"{pid}_offset{off:03d}.jpg"
        lab_p = labels_dir / f"{pid}_offset{off:03d}.png"
        ax1 = fig.add_axes([x0 + k * (w + 0.005), y_top, w, h * 1.12])
        ax2 = fig.add_axes([x0 + k * (w + 0.005), y_bot, w, h * 1.12])
        for ax in (ax1, ax2):
            ax.set_xticks([]); ax.set_yticks([])
            for s in ax.spines.values():
                s.set_visible(False)
        if img_p.exists():
            im = np.asarray(Image.open(img_p).convert("RGB").resize((320, 320), Image.LANCZOS))
            ax1.imshow(im)
            if lab_p.exists():
                lab = np.asarray(Image.open(lab_p).resize((320, 320), Image.NEAREST))
                col = CITYSCAPES[np.clip(lab, 0, 18)]
                ax2.imshow((0.35 * im + 0.65 * col).astype(np.uint8))
            ax1.text(6, 14, name, color="white", fontsize=9, fontweight="bold",
                     bbox=dict(facecolor="black", alpha=0.45, pad=2, edgecolor="none"))
        else:
            ax1.set_facecolor("#ece8df"); ax2.set_facecolor("#ece8df")
            ax1.text(0.5, 0.5, f"{name}\n(faces outside study area,\nnot collected)", ha="center", va="center",
                     fontsize=8.5, color=MUTED, transform=ax1.transAxes)
    fig.text(0.015, 0.025, "Top: Street View (Imagery © Google). Bottom: Mask2Former, Cityscapes classes.",
             fontsize=8.5, color=MUTED)
    lx = 0.385
    for name, tid in LEGEND:
        fig.patches.append(plt.Rectangle((lx, 0.028), 0.008, 0.02, color=CITYSCAPES[tid] / 255,
                                         transform=fig.transFigure, figure=fig))
        fig.text(lx + 0.01, 0.038, name, fontsize=7.5, color=MUTED, va="center")
        lx += 0.016 + len(name) * 0.0052

    # right panel: scores + indicators
    px = 0.715
    for i, d in enumerate(["E", "S", "G", "ESG"]):
        v = row[d]
        c = score_color(v)
        fig.patches.append(plt.Rectangle((px + i * 0.068, 0.64), 0.062, 0.13, color=c,
                                         transform=fig.transFigure, figure=fig))
        tc = "white" if abs(v) > 1.1 else INK
        fig.text(px + i * 0.068 + 0.031, 0.715, f"{v:+.2f}", ha="center", fontsize=14, fontweight="bold", color=tc)
        fig.text(px + i * 0.068 + 0.031, 0.66, d, ha="center", fontsize=9, color=tc)
    fig.text(px, 0.6, "point z-scores (0 = study-area average)", fontsize=8.5, color=MUTED)
    fig.text(px, 0.53, "indicator", fontsize=8.5, color=MUTED, fontweight="bold")
    fig.text(px + 0.17, 0.53, "here", fontsize=8.5, color=MUTED, fontweight="bold", ha="right")
    fig.text(px + 0.25, 0.53, "median", fontsize=8.5, color=MUTED, fontweight="bold", ha="right")
    for i, (k, lbl, d, kind) in enumerate(IND):
        y = 0.48 - i * 0.055
        fig.text(px, y, f"{lbl}", fontsize=10, color=INK)
        fig.text(px + 0.105, y, d, fontsize=8.5, color=MUTED)
        fig.text(px + 0.17, y, fmt(row[k], kind), fontsize=10, color=INK, ha="right", fontweight="bold")
        fig.text(px + 0.25, y, fmt(med[k], kind), fontsize=10, color=MUTED, ha="right")
    fig.savefig(dest / f"{pid}.png", dpi=100, facecolor=PAPER)
    plt.close(fig)
    Image.open(dest / f"{pid}.png").convert("RGB").save(dest / f"{pid}.jpg", quality=82, optimize=True)
    (dest / f"{pid}.png").unlink()

    # thumbnail for the web map: forward view | its segmentation
    f = images_dir / nb / f"{pid}_offset000.jpg"
    lab = np.asarray(Image.open(labels_dir / f"{pid}_offset000.png").resize((240, 240), Image.NEAREST))
    im = np.asarray(Image.open(f).convert("RGB").resize((240, 240), Image.LANCZOS))
    seg = (0.35 * im + 0.65 * CITYSCAPES[np.clip(lab, 0, 18)]).astype(np.uint8)
    Image.fromarray(np.hstack([im, seg])).save(dest / "thumbs" / f"{pid}.jpg", quality=80, optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--images_dir", type=Path, required=True)
    ap.add_argument("--labels_dir", type=Path, required=True)
    args = ap.parse_args()

    sc = pd.read_csv(OUT / "point_scores.csv").set_index("point_id")
    ind = pd.read_csv(OUT / "point_indicators.csv").set_index("point_id")
    pts = sc.join(ind[[c for c in ind.columns if c not in sc.columns]])
    med = ind[[k for k, *_ in IND]].median()
    (DEST / "thumbs").mkdir(parents=True, exist_ok=True)

    meta = []
    for pid, (title, note) in SHOWCASE.items():
        row = pts.loc[pid]
        card(pid, row, med, args.images_dir, args.labels_dir, DEST)
        meta.append({"id": pid, "title": title, "note": note, "neighborhood": row.neighborhood,
                     "lat": round(row.lat, 6), "lon": round(row.lon, 6), "pano_date": row.pano_date,
                     **{d: round(float(row[d]), 2) for d in ["E", "S", "G", "ESG"]}})
        print("card:", pid, title)
    (DEST / "showcase.json").write_text(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
