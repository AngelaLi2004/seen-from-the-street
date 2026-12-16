#!/usr/bin/env python3
"""
evaluate_validation.py
----------------------
把你手工标注的图（ground truth）和 Mask2Former 的 labels/ 逐像素对比。

GT 支持三种格式（默认自动识别）:
  color   彩色 PNG，颜色 = Cityscapes 调色板（CVAT "Segmentation mask 1.1" 导出的
          SegmentationClass/*.png 就是这个，前提是用 cvat_labelmap.txt 建的标签）
          黑色 / 不认识的颜色 = 没标 -> 忽略
  trainid 单通道 PNG，值 0–18，255 = 忽略
  labelid 单通道 PNG，Cityscapes 官方 labelId (7=road, 8=sidewalk, ...)
文件按文件名（去掉扩展名）匹配，例如 GT 的 pt_00123_offset090.png ↔ labels/pt_00123_offset090.png

用法:
    python evaluate_validation.py --gt_dir validation/gt --pred_dir m2f_out/labels \
        --images_dir validation/images --out_dir validation/report
输出 (out_dir):
    summary.txt                 总体像素精度、mIoU、指标误差
    per_class.csv               每类 IoU / precision / recall / 像素占比误差
    confusion_matrix.csv        19×19 混淆矩阵（行=GT，列=预测，像素数）
    per_image.csv               每张图的像素精度、mIoU、各类占比 GT vs 预测
    indicators.csv              每张图 8 个 ESG 指标 GT vs 预测
    compare/*.png               原图 | GT | 预测 | 错误像素（给了 --images_dir 时）
"""

import argparse
import math
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

import cityscapes as CS

N = CS.NUM_CLASSES
warnings.filterwarnings("ignore", message="Mean of empty slice")


def load_gt(path, fmt):
    img = Image.open(path)
    if fmt == "auto":
        if img.mode in ("RGB", "RGBA"):
            fmt = "color"
        else:
            vals = np.unique(np.array(img))
            fmt = "trainid" if set(vals.tolist()) <= set(range(N)) | {CS.IGNORE} else "labelid"
    if fmt == "color":
        return CS.rgb_to_trainid(np.array(img.convert("RGB"))), fmt
    a = np.array(img)
    if a.ndim == 3:
        a = a[..., 0]
    if fmt == "labelid":
        out = np.full(a.shape, CS.IGNORE, dtype=np.uint8)
        for lid, tid in CS.LABELID_TO_TRAINID.items():
            out[a == lid] = tid
        return out, fmt
    a = a.astype(np.uint8)
    a[(a >= N) & (a != CS.IGNORE)] = CS.IGNORE
    return a, fmt


def pearson(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = ~(np.isnan(x) | np.isnan(y))
    if ok.sum() < 3 or np.std(x[ok]) == 0 or np.std(y[ok]) == 0:
        return float("nan")
    return float(np.corrcoef(x[ok], y[ok])[0, 1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gt_dir", required=True)
    ap.add_argument("--pred_dir", required=True, help="run_mask2former.py 输出的 labels/ 目录")
    ap.add_argument("--images_dir", default=None, help="原图目录（用于生成对比图）")
    ap.add_argument("--gt_format", default="auto", choices=["auto", "color", "trainid", "labelid"])
    ap.add_argument("--out_dir", default="validation/report")
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    gts = sorted(p for p in Path(args.gt_dir).rglob("*.png"))
    if not gts:
        raise SystemExit(f"{args.gt_dir} 里没有 PNG")

    conf_mat = np.zeros((N, N), dtype=np.int64)
    per_image, ind_rows = [], []
    for gp in gts:
        pp = Path(args.pred_dir) / f"{gp.stem}.png"
        if not pp.exists():
            print(f"  [跳过] 没有对应的预测: {gp.stem}")
            continue
        pred = np.array(Image.open(pp))
        gt, fmt = load_gt(gp, args.gt_format)
        if gt.shape != pred.shape:
            print(f"  [!] {gp.stem}: GT 尺寸 {gt.shape} ≠ 预测 {pred.shape}，GT 按最近邻缩放")
            gt = np.array(Image.fromarray(gt).resize(pred.shape[::-1], Image.NEAREST))
        valid = gt != CS.IGNORE
        n_valid = int(valid.sum())
        if n_valid == 0:
            print(f"  [跳过] {gp.stem}: GT 全是未标注")
            continue
        cm = np.bincount(gt[valid].astype(np.int64) * N + pred[valid], minlength=N * N).reshape(N, N)
        conf_mat += cm

        tp = np.diag(cm)
        union = cm.sum(0) + cm.sum(1) - tp
        present = cm.sum(1) > 0
        iou = np.where(union > 0, tp / np.maximum(union, 1), np.nan)
        # 占比: 只在已标注像素上比较，GT 和预测同一个分母，公平
        gt_cnt, pr_cnt = cm.sum(1), cm.sum(0)
        row = dict(image_id=gp.stem, gt_format=fmt, labeled_pct=round(n_valid / gt.size, 4),
                   pixel_acc=round(tp.sum() / n_valid, 4),
                   miou=round(float(np.nanmean(iou[present])), 4))
        for i, c in enumerate(CS.CLASSES):
            row[f"gt_pct_{CS.col(c)}"] = round(gt_cnt[i] / n_valid, 5)
            row[f"pred_pct_{CS.col(c)}"] = round(pr_cnt[i] / n_valid, 5)
        per_image.append(row)

        gi, pi = CS.esg_indicators(gt_cnt), CS.esg_indicators(pr_cnt)
        for k in CS.ESG_INDICATORS:
            ind_rows.append(dict(image_id=gp.stem, indicator=k, gt=gi[k], pred=pi[k]))

        if args.images_dir:
            cands = [p for p in Path(args.images_dir).rglob(f"{gp.stem}.*")]
            if cands:
                rgb = np.array(Image.open(cands[0]).convert("RGB").resize(pred.shape[::-1]))
                err = np.zeros_like(rgb)
                err[valid & (gt == pred)] = (40, 160, 70)
                err[valid & (gt != pred)] = (230, 40, 40)
                gt_vis = CS.colorize(np.where(valid, gt, 0).astype(np.uint8))
                gt_vis[~valid] = 0
                (out / "compare").mkdir(exist_ok=True)
                Image.fromarray(np.concatenate([rgb, gt_vis, CS.colorize(pred), err], 1)).save(
                    out / "compare" / f"{gp.stem}.png")

    if not per_image:
        raise SystemExit("没有可评估的图（检查文件名是否和 labels/ 对得上）")

    # ---------- 汇总 ----------
    tp = np.diag(conf_mat)
    gt_tot, pr_tot = conf_mat.sum(1), conf_mat.sum(0)
    union = gt_tot + pr_tot - tp
    pim = pd.DataFrame(per_image)
    rows = []
    for i, c in enumerate(CS.CLASSES):
        g = pim[f"gt_pct_{CS.col(c)}"]
        p = pim[f"pred_pct_{CS.col(c)}"]
        rows.append(dict(
            train_id=i, cls=c, gt_pixels=int(gt_tot[i]), pred_pixels=int(pr_tot[i]),
            iou=tp[i] / union[i] if union[i] else np.nan,
            precision=tp[i] / pr_tot[i] if pr_tot[i] else np.nan,
            recall=tp[i] / gt_tot[i] if gt_tot[i] else np.nan,
            pct_mae=float((p - g).abs().mean()), pct_bias=float((p - g).mean()), pct_r=pearson(g, p)))
    per_class = pd.DataFrame(rows)
    in_gt = per_class["gt_pixels"] > 0

    ind = pd.DataFrame(ind_rows)
    ind_sum = []
    for k, g in ind.groupby("indicator", sort=False):
        d = (g["pred"] - g["gt"]).astype(float)
        ind_sum.append(dict(indicator=k, n=int(d.notna().sum()), mae=float(np.nanmean(np.abs(d))),
                            bias=float(np.nanmean(d)), pearson_r=pearson(g["gt"], g["pred"])))
    ind_sum = pd.DataFrame(ind_sum)

    per_class.round(4).to_csv(out / "per_class.csv", index=False)
    pd.DataFrame(conf_mat, index=[f"gt_{CS.col(c)}" for c in CS.CLASSES],
                 columns=[f"pred_{CS.col(c)}" for c in CS.CLASSES]).to_csv(out / "confusion_matrix.csv")
    pim.to_csv(out / "per_image.csv", index=False)
    ind.to_csv(out / "indicators.csv", index=False)
    ind_sum.round(4).to_csv(out / "indicators_summary.csv", index=False)

    lines = [
        f"图片数: {len(pim)}",
        f"总体像素精度 (pixel accuracy): {tp.sum() / conf_mat.sum():.4f}",
        f"mIoU（GT 里出现过的 {int(in_gt.sum())} 类）: {per_class.loc[in_gt, 'iou'].mean():.4f}",
        f"每张图像素精度 均值/最小: {pim['pixel_acc'].mean():.4f} / {pim['pixel_acc'].min():.4f}",
        "",
        "每类 IoU（GT 里出现过的类）:",
    ]
    for r in per_class[in_gt].itertuples():
        lines.append(f"  {r.cls:<14} IoU={r.iou:.3f}  占比MAE={r.pct_mae * 100:.2f} 个百分点  r={r.pct_r:.3f}")
    lines += ["", "ESG 指标（预测 vs 人工）:"]
    for r in ind_sum.itertuples():
        f = (lambda v: "n/a" if v is None or (isinstance(v, float) and math.isnan(v)) else f"{v:.4f}")
        lines.append(f"  {r.indicator:<28} MAE={f(r.mae)}  bias={f(r.bias)}  r={f(r.pearson_r)}  (n={r.n})")
    text = "\n".join(lines)
    (out / "summary.txt").write_text(text + "\n")
    print(text)
    print(f"\n详细结果 -> {out}")


if __name__ == "__main__":
    main()
