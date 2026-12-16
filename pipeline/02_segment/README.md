# 02 · Semantic segmentation with Mask2Former

Model: [`facebook/mask2former-swin-large-cityscapes-semantic`](https://huggingface.co/facebook/mask2former-swin-large-cityscapes-semantic)
(19 Cityscapes classes, downloaded automatically, ~800 MB). Inference runs at Cityscapes test scale
(short side 1024), mask logits are upsampled to the original 640×640, and the final label is the argmax.
Run settings: [`../../data/segmentation/run_info.json`](../../data/segmentation/run_info.json).

| Script | Does |
|---|---|
| `run_mask2former.py` | batch inference → `labels/*.png` (trainId 0–18), `confidence/*.png`, `pixel_stats.csv` (pixel counts + shares per class, joined with image metadata); resumable, `--pilot`, `--fp16`, `--save_color` |
| `cityscapes.py` | class names, trainIds, palette |
| `select_validation_images.py` | stratified sample (neighborhood × heading, spread over block groups) + CVAT label config |
| `evaluate_validation.py` | pixel accuracy, mIoU, per-class IoU, confusion matrix, and indicator error vs. hand labels |

Colab version: [`../../notebooks/colab_run_mask2former.ipynb`](../../notebooks/colab_run_mask2former.ipynb).
Original working notes (Chinese): [README_zh.md](README_zh.md).
