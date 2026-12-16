#!/usr/bin/env python3
"""
run_mask2former.py
------------------
批量用 Mask2Former (Swin-L, Cityscapes semantic) 分割 GSV 图片，输出 *逐像素* 结果和表格：

  out_dir/
    labels/{image_id}.png       每个像素的类别 (uint8, 0–18 = Cityscapes trainId)，无损。
                                读取: np.array(Image.open(p)) -> (H, W) 数组
    confidence/{image_id}.png   每个像素的置信度 (uint8, 0–255 ≙ 0–1)，用 --no_conf 关掉
    color/{image_id}.png        彩色可视化（加 --save_color 才输出）
    pixel_stats.csv             每张图一行: 19 类像素数 px_* + 占比 pct_* + 8 个 ESG 指标
                                + 平均置信度 + (给了 --meta_csv 时) BG/坐标/朝向等元数据
    class_legend.csv            trainId / 类名 / 颜色
    run_info.json               模型、推理尺寸等，写论文方法部分用

和旧版 test_mask2former.py 的区别:
  * 旧版用 HF 默认预处理，会把 640×640 缩到 384×384 再推理，小物体（行人、杆、标志）
    容易丢；这里默认按 Cityscapes 官方测试尺度把短边放大到 1024 再推理（--infer_size 可改），
    结果映射回原图 640×640，所以 labels/ 的每个像素和原图一一对应；
  * 支持子目录递归、GPU 批处理、断点续跑（已处理的图自动跳过）；
  * 输出逐像素置信度，方便后面挑不确定的图做人工检查。

用法:
    python run_mask2former.py --images_dir ../GSV/output/images --out_dir ./m2f_out \
        --meta_csv ../GSV/output/image_index.csv
    python run_mask2former.py ... --pilot 10 --save_color      # 先试 10 张
    python run_mask2former.py ... --list validation/val_list.txt --save_color   # 只跑指定图片
"""

import argparse
import csv
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

try:
    import torch
    import torch.nn.functional as F
except ImportError as e:
    sys.exit(f"缺少依赖 ({e})。pip install -r requirements.txt")

import cityscapes as CS

CHECKPOINT = "facebook/mask2former-swin-large-cityscapes-semantic"
IMG_EXT = {".jpg", ".jpeg", ".png"}
META_COLS = ["point_id", "neighborhood", "bg_geoid", "view_bg_geoid", "view_side", "heading_offset",
             "heading", "pano_id", "pano_date", "point_lon", "point_lat", "perimeter", "street_name"]


def find_images(images_dir, list_file):
    if list_file:
        paths = []
        for line in Path(list_file).read_text().splitlines():
            line = line.strip()
            if line:
                p = Path(line)
                paths.append(p if p.is_absolute() or p.exists() else Path(images_dir) / p)
        return paths
    return sorted(p for p in Path(images_dir).rglob("*") if p.suffix.lower() in IMG_EXT)


def load_meta(meta_csv):
    if not meta_csv:
        return {}
    meta = {}
    with open(meta_csv, newline="") as f:
        for r in csv.DictReader(f):
            meta[r["image_id"]] = {k: r.get(k, "") for k in META_COLS}
    print(f"元数据: {len(meta)} 行 ({meta_csv})")
    return meta


class GSVDataset(torch.utils.data.Dataset):
    """后台进程读图 + 缩放到推理尺寸（短边 infer_size，两边取 32 的倍数）。"""

    def __init__(self, paths, infer_size):
        self.paths, self.infer_size = paths, infer_size

    def __len__(self):
        return len(self.paths)

    def __getitem__(self, i):
        p = self.paths[i]
        img = Image.open(p).convert("RGB")
        w, h = img.size
        s = self.infer_size / min(w, h)
        nw, nh = max(32, round(w * s / 32) * 32), max(32, round(h * s / 32) * 32)
        x = torch.from_numpy(np.asarray(img.resize((nw, nh), Image.BILINEAR), dtype=np.uint8).copy())
        return x.permute(2, 0, 1), str(p), (h, w)


def collate_list(batch):
    return batch


def main():
    ap = argparse.ArgumentParser(description="Mask2Former 批量语义分割 + 逐像素输出")
    ap.add_argument("--images_dir", required=True)
    ap.add_argument("--out_dir", default="./m2f_out")
    ap.add_argument("--meta_csv", default=None, help="GSV/output/image_index.csv，用来把 BG/坐标 join 进结果")
    ap.add_argument("--list", default=None, help="只处理这个 txt 里列出的图片（每行一个路径）")
    ap.add_argument("--device", default=None, choices=["cpu", "cuda", "mps"])
    ap.add_argument("--batch_size", type=int, default=4)
    ap.add_argument("--infer_size", type=int, default=1024,
                    help="推理时短边缩放到多少像素（Cityscapes 官方测试=1024；HF 默认=384；CPU 太慢可用 640）")
    ap.add_argument("--fp16", action="store_true", help="CUDA 上用半精度，更快更省显存")
    ap.add_argument("--save_color", action="store_true", help="另存彩色分割图")
    ap.add_argument("--no_conf", action="store_true", help="不保存逐像素置信度图")
    ap.add_argument("--pilot", type=int, default=None, help="只处理前 N 张")
    ap.add_argument("--num_workers", type=int, default=4)
    args = ap.parse_args()

    try:
        from transformers import AutoImageProcessor, Mask2FormerForUniversalSegmentation
    except ImportError as e:
        sys.exit(f"缺少依赖 ({e})。pip install -r requirements.txt")

    out = Path(args.out_dir)
    (out / "labels").mkdir(parents=True, exist_ok=True)
    if not args.no_conf:
        (out / "confidence").mkdir(exist_ok=True)
    if args.save_color:
        (out / "color").mkdir(exist_ok=True)

    paths = find_images(args.images_dir, args.list)
    if args.pilot:
        paths = paths[: args.pilot]
    if not paths:
        sys.exit(f"没找到图片: {args.images_dir}")
    stems = [p.stem for p in paths]
    if len(set(stems)) != len(stems):
        sys.exit("[ERROR] 有重名图片（不同子目录下同名），image_id 会冲突。")

    stats_csv = out / "pixel_stats.csv"
    done = set()
    if stats_csv.exists():
        with open(stats_csv, newline="") as f:
            done = {r["image_id"] for r in csv.DictReader(f)}
    todo = [p for p in paths if p.stem not in done]
    print(f"图片 {len(paths)} 张，已处理 {len(paths) - len(todo)}，待处理 {len(todo)}")
    if not todo:
        return

    device = args.device or ("cuda" if torch.cuda.is_available()
                             else "mps" if torch.backends.mps.is_available() else "cpu")
    print(f"设备: {device}" + (f" ({torch.cuda.get_device_name(0)})" if device == "cuda" else ""))
    if device == "cpu":
        print("  [!] CPU 上 Swin-L 很慢（每张 10–30 秒）。没有 GPU 的话考虑 --infer_size 640。")

    print(f"加载 {CHECKPOINT} ...")
    processor = AutoImageProcessor.from_pretrained(CHECKPOINT)
    model = Mask2FormerForUniversalSegmentation.from_pretrained(CHECKPOINT).to(device).eval()
    id2label = {int(k): v for k, v in model.config.id2label.items()}
    assert [id2label[i] for i in range(CS.NUM_CLASSES)] == CS.CLASSES, f"类别顺序不一致: {id2label}"
    mean = torch.tensor(processor.image_mean, device=device).view(1, 3, 1, 1)
    std = torch.tensor(processor.image_std, device=device).view(1, 3, 1, 1)
    use_amp = args.fp16 and device == "cuda"

    meta = load_meta(args.meta_csv)
    images_root = Path(args.images_dir)

    loader = torch.utils.data.DataLoader(
        GSVDataset(todo, args.infer_size), batch_size=args.batch_size,
        num_workers=args.num_workers, collate_fn=collate_list, shuffle=False)

    fields = (["image_id", "image_path"] + (META_COLS if meta else []) +
              ["height", "width", "total_px"] +
              [f"px_{CS.col(c)}" for c in CS.CLASSES] + [f"pct_{CS.col(c)}" for c in CS.CLASSES] +
              CS.ESG_INDICATORS + ["mean_confidence", "low_conf_pct"])
    new_file = not stats_csv.exists()
    fh = open(stats_csv, "a", newline="")
    writer = csv.DictWriter(fh, fieldnames=fields)
    if new_file:
        writer.writeheader()

    t0, n_done, next_report = time.time(), 0, 100
    with torch.inference_mode():
        for batch in loader:
            # 同尺寸的才能叠成一个 batch（GSV 都是 640×640，一般都能）
            groups = {}
            for item in batch:
                groups.setdefault(tuple(item[0].shape), []).append(item)
            for items in groups.values():
                x = torch.stack([it[0] for it in items]).to(device).float().div_(255)
                x = (x - mean) / std
                with torch.autocast("cuda", dtype=torch.float16, enabled=use_amp):
                    o = model(pixel_values=x)
                cls_prob = o.class_queries_logits.float().softmax(-1)[..., :-1]     # (B, Q, 19)
                mask_logits = o.masks_queries_logits.float()                         # (B, Q, h/4, w/4)
                for b, (_, pstr, (H, W)) in enumerate(items):
                    # 和 Mask2Former 官方语义推理一致: 掩码上采样到原图 -> sigmoid -> 按类别概率加权求和
                    m = F.interpolate(mask_logits[b:b + 1], size=(H, W), mode="bilinear",
                                      align_corners=False)[0].sigmoid()
                    seg = torch.einsum("qc,qhw->chw", cls_prob[b], m)               # (19, H, W)
                    score, label = seg.max(0)
                    conf = score / seg.sum(0).clamp_min(1e-6)                       # 归一化后的最大类别概率
                    label = label.to(torch.uint8).cpu().numpy()
                    conf = conf.cpu().numpy()

                    p = Path(pstr)
                    image_id = p.stem
                    Image.fromarray(label).save(out / "labels" / f"{image_id}.png", optimize=True)
                    if not args.no_conf:
                        Image.fromarray((conf * 255).round().astype(np.uint8)).save(
                            out / "confidence" / f"{image_id}.png", optimize=True)
                    if args.save_color:
                        Image.fromarray(CS.colorize(label)).save(out / "color" / f"{image_id}.png")

                    counts = np.bincount(label.ravel(), minlength=CS.NUM_CLASSES)[: CS.NUM_CLASSES]
                    total = int(label.size)
                    try:
                        rel = str(p.relative_to(images_root))
                    except ValueError:
                        rel = str(p)
                    row = {"image_id": image_id, "image_path": rel, "height": H, "width": W, "total_px": total}
                    if meta:
                        row.update(meta.get(image_id, {}))
                    for i, c in enumerate(CS.CLASSES):
                        row[f"px_{CS.col(c)}"] = int(counts[i])
                        row[f"pct_{CS.col(c)}"] = round(counts[i] / total, 6)
                    for k, v in CS.esg_indicators(counts).items():
                        row[k] = "" if math.isnan(v) else round(v, 6)
                    row["mean_confidence"] = round(float(conf.mean()), 4)
                    row["low_conf_pct"] = round(float((conf < 0.5).mean()), 4)
                    writer.writerow(row)
                    n_done += 1
            fh.flush()
            if n_done >= next_report or n_done == len(todo):
                next_report += 100
                el = time.time() - t0
                eta = el / n_done * (len(todo) - n_done)
                print(f"  {n_done}/{len(todo)}  {n_done / el:.2f} 张/秒  剩余约 {eta / 60:.0f} 分钟", flush=True)
    fh.close()

    with open(out / "class_legend.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["train_id", "class", "r", "g", "b"])
        for i, (c, rgb) in enumerate(zip(CS.CLASSES, CS.PALETTE)):
            w.writerow([i, c, *rgb])
    (out / "run_info.json").write_text(json.dumps({
        "checkpoint": CHECKPOINT, "infer_short_side": args.infer_size, "fp16": use_amp,
        "device": device, "post_processing": "mask logits bilinear-upsampled to original size, "
        "sigmoid, weighted by per-query class softmax (Mask2Former semantic inference), argmax",
        "label_encoding": "uint8 PNG, Cityscapes trainId 0-18", "confidence_encoding": "uint8 PNG, value/255",
        "torch": torch.__version__,
    }, indent=2))
    print(f"\n完成。逐像素类别 -> {out / 'labels'}\n汇总表 -> {stats_csv}")


if __name__ == "__main__":
    main()
