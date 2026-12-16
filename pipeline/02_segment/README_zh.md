# Mask2Former 分割 + 逐像素输出 + 人工验证

模型：`facebook/mask2former-swin-large-cityscapes-semantic`（Cityscapes 19 类，第一次运行自动从 Hugging Face 下载约 800 MB）。

## 0. 环境（服务器）

```bash
nvidia-smi                      # 先看有没有 GPU
conda create -n m2f python=3.11 -y && conda activate m2f
pip install torch torchvision   # 有 GPU：按 https://pytorch.org 选对应 CUDA 版本的命令
pip install -r requirements.txt
```

速度参考：GPU 上每秒几张；**CPU 上每张 10–30 秒**，上万张要跑一两天。没有 GPU 的话加 `--infer_size 640`（快约 2.5 倍，小物体略差），并用 `nohup` 挂后台。

## 1. 全量分割

```bash
python run_mask2former.py \
  --images_dir ../GSV/output/images \
  --meta_csv   ../GSV/output/image_index.csv \
  --out_dir    ./m2f_out --batch_size 4 --fp16      # 没 GPU 就去掉 --fp16
```
先试：加 `--pilot 10 --save_color` 跑 10 张，看 `m2f_out/color/`。可以随时中断，再跑会跳过已完成的图。

### 输出

| 文件 | 内容 | 怎么读 |
|---|---|---|
| `labels/{image_id}.png` | **每个像素的类别**，0–18（顺序见 `class_legend.csv`），和原图 640×640 一一对应 | `np.array(Image.open(p))` |
| `confidence/{image_id}.png` | 每个像素的置信度 ×255 | `np.array(Image.open(p)) / 255` |
| `color/{image_id}.png` | 彩色可视化（`--save_color`） | |
| `pixel_stats.csv` | **每张图一行**：`px_<类>` 像素数、`pct_<类>` 占比（19 类加起来 = 1）、8 个 ESG 指标、`mean_confidence`、`low_conf_pct`（置信度<0.5 的像素比例），以及从 image_index join 来的 `bg_geoid / view_bg_geoid / heading_offset / point_id / 坐标 / pano_date` | pandas 直接 `groupby("bg_geoid")` |
| `run_info.json` | 模型、推理尺寸、后处理方式（写方法部分用） | |

按 BG 汇总：`pd.read_csv("m2f_out/pixel_stats.csv").groupby("bg_geoid")[["pct_vegetation","pct_sky"]].mean()`。
BG 分界街道上的侧面图想归到它拍到的那一侧，就 groupby `view_bg_geoid`。

> 和旧版 `test_mask2former.py` 的区别：旧版走 HF 默认预处理，会把图缩到 384×384 再推理；
> 现在按 Cityscapes 官方测试尺度（短边 1024）推理，再映射回原图尺寸。两者结果会有差异，
> 正式结果请统一用新脚本跑（旧版可以不用了）。

## 2. 人工验证（20 张）

```bash
# (1) 分层抽 20 张：两个社区 × 4 个朝向均匀，尽量分散到不同 BG；seed 固定可复现
python select_validation_images.py --image_index ../GSV/output/image_index.csv \
    --images_root ../GSV/output --n 20 --out_dir validation

# (2) 在 CVAT 里标注（app.cvat.ai 免费）
#     新建 Project -> Labels -> Raw -> 粘贴 validation/cvat_labels_raw.json（19 类，颜色已对齐）
#     建 Task 上传 validation/images/*.jpg，用 polygon/brush 标
#     不确定的区域可以不标（导出是黑色 = 忽略，不计入评估）
#     Export -> "Segmentation mask 1.1" -> 解压到 validation/gt/

# (3) 评估
python evaluate_validation.py --gt_dir validation/gt --pred_dir m2f_out/labels \
    --images_dir validation/images --out_dir validation/report
```

`validation/report/` 里有：`summary.txt`（像素精度、mIoU、每类 IoU、各 ESG 指标的 MAE/偏差/相关）、
`per_class.csv`、`confusion_matrix.csv`、`per_image.csv`、`indicators.csv`、`compare/`（原图 | 人工 | 模型 | 错误像素）。

GT 也可以是单通道 trainId PNG（0–18，255=忽略）或 Cityscapes labelId PNG，脚本会自动识别（`--gt_format` 可强制指定）。

**注意**：如果在 CVAT 里导入模型预测再修改，会更快，但人会倾向于接受模型的边界，精度会被高估；
写论文的验证集建议从零标注，或在方法里说明是"修正模型预测"。
