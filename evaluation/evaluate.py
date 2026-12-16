#!/usr/bin/env python3
"""
evaluate.py

Score any segmentation model (Mask2Former, PSPNet, ...) against the
hand-labeled GSV evaluation set. Model-agnostic: it only needs a folder of
predicted trainId PNGs and a folder of ground-truth PNGs with matching names.

Ground truth may be either
  - a single-channel PNG of Cityscapes trainIds (0-18, 255 = ignore), or
  - an RGB PNG in the Cityscapes palette (e.g. a CVAT "Segmentation mask"
    export with the Cityscapes colors); any color not in the palette is
    treated as ignore (255).

Reports
  1. Pixel-level metrics, 19 Cityscapes classes: pixel accuracy, mean class
     accuracy, mIoU, frequency-weighted IoU, per-class IoU / precision /
     recall / F1, full confusion matrix, 95% bootstrap CI on mIoU.
  2. The same metrics on the ESG class groups that the Table 3 indicators
     actually use (vehicle = car+truck+bus+train+motorcycle, etc.).
  3. Indicator-level agreement: for every Table 3 indicator, MAE / RMSE /
     bias / Pearson r between the value computed from the prediction and the
     value computed from the hand labels.

Usage:
    python evaluate.py --pred_dir ../mask2former/eval_out/labels \
                       --gt_dir ./eval_set/gt --out_dir ./results/mask2former
"""

import argparse
import csv
import importlib.util
import json
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent

# Reuse the exact indicator formulas the pipeline uses, so evaluation cannot drift from them
_spec = importlib.util.spec_from_file_location("m2f", HERE.parent / "mask2former" / "test_mask2former.py")
_m2f = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m2f)
esg_indicators = _m2f.esg_indicators
CITYSCAPES_PALETTE = _m2f.CITYSCAPES_PALETTE

CLASSES = [
    "road", "sidewalk", "building", "wall", "fence", "pole", "traffic light",
    "traffic sign", "vegetation", "terrain", "sky", "person", "rider", "car",
    "truck", "bus", "train", "motorcycle", "bicycle",
]
NUM_CLASSES = len(CLASSES)
IGNORE = 255

# Groups that match the Table 3 indicator inputs; everything else -> "other"
ESG_GROUPS = {
    "road": ["road"],
    "sidewalk": ["sidewalk"],
    "building": ["building"],
    "wall": ["wall"],
    "vegetation": ["vegetation"],
    "sky": ["sky"],
    "person": ["person"],
    "vehicle": ["car", "truck", "bus", "train", "motorcycle"],
}


def load_gt(path: Path) -> np.ndarray:
    img = Image.open(path)
    if img.mode in ("L", "I", "I;16"):
        return np.array(img).astype(np.int64)
    rgb = np.array(img.convert("RGB")).astype(np.int64)
    key = (rgb[..., 0] << 16) | (rgb[..., 1] << 8) | rgb[..., 2]
    out = np.full(key.shape, IGNORE, dtype=np.int64)
    for cls_id, (r, g, b) in enumerate(CITYSCAPES_PALETTE):
        out[key == ((r << 16) | (g << 8) | b)] = cls_id
    return out


def confusion(gt: np.ndarray, pred: np.ndarray, n: int) -> np.ndarray:
    """Rows = ground truth, columns = prediction. Ignore pixels are dropped."""
    valid = (gt >= 0) & (gt < n)
    return np.bincount(n * gt[valid] + pred[valid], minlength=n * n).reshape(n, n)


def metrics_from_cm(cm: np.ndarray) -> dict:
    tp = np.diag(cm).astype(float)
    gt_total = cm.sum(axis=1).astype(float)
    pred_total = cm.sum(axis=0).astype(float)
    union = gt_total + pred_total - tp
    with np.errstate(divide="ignore", invalid="ignore"):
        iou = tp / union
        recall = tp / gt_total
        precision = tp / pred_total
        f1 = 2 * tp / (gt_total + pred_total)
    # A class absent from the ground truth is excluded from class-averaged scores
    present = gt_total > 0
    freq = gt_total / gt_total.sum()
    return {
        "pixel_acc": tp.sum() / cm.sum(),
        "mean_class_acc": np.nanmean(recall[present]),
        "mIoU": np.nanmean(iou[present]),
        "fwIoU": np.nansum(freq[present] * iou[present]),
        "iou": iou, "precision": precision, "recall": recall, "f1": f1,
        "gt_pixels": gt_total, "present": present,
    }


def group_cm(cm: np.ndarray) -> tuple[np.ndarray, list[str]]:
    names = list(ESG_GROUPS) + ["other"]
    mapping = np.full(NUM_CLASSES, len(names) - 1)
    for g, members in enumerate(ESG_GROUPS.values()):
        for c in members:
            mapping[CLASSES.index(c)] = g
    m = np.zeros((NUM_CLASSES, len(names)))
    m[np.arange(NUM_CLASSES), mapping] = 1
    return (m.T @ cm @ m).astype(np.int64), names


def bootstrap_miou(per_image_cms: np.ndarray, n_boot: int, seed: int) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    n = len(per_image_cms)
    scores = [metrics_from_cm(per_image_cms[rng.integers(0, n, n)].sum(axis=0))["mIoU"] for _ in range(n_boot)]
    return float(np.percentile(scores, 2.5)), float(np.percentile(scores, 97.5))


def pearson(x: np.ndarray, y: np.ndarray) -> float:
    ok = ~(np.isnan(x) | np.isnan(y))
    if ok.sum() < 3 or np.std(x[ok]) == 0 or np.std(y[ok]) == 0:
        return float("nan")
    return float(np.corrcoef(x[ok], y[ok])[0, 1])


def write_class_table(path: Path, names: list[str], m: dict):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["class", "IoU", "precision", "recall", "F1", "gt_pixels", "present_in_gt"])
        for i, name in enumerate(names):
            w.writerow([name, f"{m['iou'][i]:.4f}", f"{m['precision'][i]:.4f}", f"{m['recall'][i]:.4f}",
                        f"{m['f1'][i]:.4f}", int(m["gt_pixels"][i]), bool(m["present"][i])])


def write_cm(path: Path, names: list[str], cm: np.ndarray):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["gt \\ pred"] + names)
        for name, row in zip(names, cm):
            w.writerow([name] + row.tolist())


def main():
    parser = argparse.ArgumentParser(description="Evaluate segmentation predictions against hand labels")
    parser.add_argument("--pred_dir", type=str, required=True, help="Predicted trainId PNGs (<stem>.png)")
    parser.add_argument("--gt_dir", type=str, required=True, help="Ground-truth PNGs (<stem>.png)")
    parser.add_argument("--out_dir", type=str, default="./results")
    parser.add_argument("--n_boot", type=int, default=1000, help="Bootstrap resamples for the mIoU CI")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    pred_dir, gt_dir, out_dir = Path(args.pred_dir), Path(args.gt_dir), Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    gt_paths = sorted(gt_dir.glob("*.png"))
    missing = [p.name for p in gt_paths if not (pred_dir / p.name).exists()]
    if missing:
        raise SystemExit(f"{len(missing)} ground-truth images have no prediction, e.g. {missing[:3]}")
    if not gt_paths:
        raise SystemExit(f"No ground-truth PNGs in {gt_dir}")

    per_image_cms, per_image_rows, indicator_rows = [], [], []
    for gt_path in gt_paths:
        gt = load_gt(gt_path)
        pred = np.array(Image.open(pred_dir / gt_path.name)).astype(np.int64)
        if gt.shape != pred.shape:
            raise SystemExit(f"{gt_path.name}: gt {gt.shape} vs pred {pred.shape} size mismatch")

        cm = confusion(gt, pred, NUM_CLASSES)
        per_image_cms.append(cm)
        m = metrics_from_cm(cm)
        per_image_rows.append([gt_path.stem, f"{m['pixel_acc']:.4f}", f"{m['mIoU']:.4f}",
                               f"{(gt == IGNORE).mean():.4f}"])

        # Indicators over labeled pixels only, so ignore regions affect gt and pred equally
        valid = gt != IGNORE
        gt_counts = np.bincount(gt[valid], minlength=NUM_CLASSES)
        pred_counts = np.bincount(pred[valid], minlength=NUM_CLASSES)
        ind_gt = esg_indicators(dict(zip(CLASSES, gt_counts)), int(valid.sum()))
        ind_pred = esg_indicators(dict(zip(CLASSES, pred_counts)), int(valid.sum()))
        for k in ind_gt:
            indicator_rows.append((gt_path.stem, k, ind_gt[k], ind_pred[k]))

    per_image_cms = np.stack(per_image_cms)
    total_cm = per_image_cms.sum(axis=0)

    # 1. 19-class metrics
    full = metrics_from_cm(total_cm)
    ci_lo, ci_hi = bootstrap_miou(per_image_cms, args.n_boot, args.seed)
    write_class_table(out_dir / "per_class_19.csv", CLASSES, full)
    write_cm(out_dir / "confusion_matrix_19.csv", CLASSES, total_cm)

    # 2. ESG-group metrics
    g_cms = np.stack([group_cm(c)[0] for c in per_image_cms])
    g_total, g_names = group_cm(total_cm)
    grouped = metrics_from_cm(g_total)
    g_lo, g_hi = bootstrap_miou(g_cms, args.n_boot, args.seed)
    write_class_table(out_dir / "per_class_esg.csv", g_names, grouped)
    write_cm(out_dir / "confusion_matrix_esg.csv", g_names, g_total)

    with open(out_dir / "per_image.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["image", "pixel_acc", "mIoU", "ignore_fraction"])
        w.writerows(per_image_rows)

    # 3. Indicator agreement
    with open(out_dir / "indicators_per_image.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["image", "indicator", "gt", "pred"])
        w.writerows(indicator_rows)
    indicator_summary = {}
    for k in dict.fromkeys(r[1] for r in indicator_rows):
        g = np.array([r[2] for r in indicator_rows if r[1] == k], dtype=float)
        p = np.array([r[3] for r in indicator_rows if r[1] == k], dtype=float)
        ok = ~(np.isnan(g) | np.isnan(p))
        err = p[ok] - g[ok]
        indicator_summary[k] = {
            "n": int(ok.sum()),
            "MAE": float(np.abs(err).mean()) if ok.any() else float("nan"),
            "RMSE": float(np.sqrt((err ** 2).mean())) if ok.any() else float("nan"),
            "bias (pred-gt)": float(err.mean()) if ok.any() else float("nan"),
            "pearson_r": pearson(g, p),
        }

    summary = {
        "n_images": len(gt_paths),
        "cityscapes_19": {
            "pixel_acc": full["pixel_acc"], "mean_class_acc": full["mean_class_acc"],
            "mIoU": full["mIoU"], "mIoU_95CI": [ci_lo, ci_hi], "fwIoU": full["fwIoU"],
            "classes_present": int(full["present"].sum()),
        },
        "esg_groups": {
            "pixel_acc": grouped["pixel_acc"], "mean_class_acc": grouped["mean_class_acc"],
            "mIoU": grouped["mIoU"], "mIoU_95CI": [g_lo, g_hi], "fwIoU": grouped["fwIoU"],
        },
        "indicators": indicator_summary,
    }
    with open(out_dir / "summary.json", "w") as f:
        json.dump(summary, f, indent=2, default=float)

    # Console report
    print(f"Evaluated {len(gt_paths)} images\n")
    for title, key, names, m in (("19 Cityscapes classes", "cityscapes_19", CLASSES, full),
                                  ("ESG class groups", "esg_groups", g_names, grouped)):
        s = summary[key]
        print(f"== {title} ==")
        print(f"  pixel acc {s['pixel_acc']:.4f} | mean class acc {s['mean_class_acc']:.4f} | "
              f"mIoU {s['mIoU']:.4f} (95% CI {s['mIoU_95CI'][0]:.4f}-{s['mIoU_95CI'][1]:.4f}) | "
              f"fwIoU {s['fwIoU']:.4f}")
        for i, name in enumerate(names):
            if m["present"][i]:
                print(f"    {name:14s} IoU {m['iou'][i]:.4f}  F1 {m['f1'][i]:.4f}")
        print()
    print("== Indicator agreement (pred vs hand label) ==")
    for k, v in indicator_summary.items():
        print(f"  {k:35s} MAE {v['MAE']:.4f}  bias {v['bias (pred-gt)']:+.4f}  r {v['pearson_r']:.3f}")
    print(f"\nFull results -> {out_dir}")


if __name__ == "__main__":
    main()
