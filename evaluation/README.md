# Evaluation: score any segmenter against hand labels

`sample_eval_set.py` draws a reproducible, stratified evaluation set. `evaluate.py` scores any model's
predicted trainId PNGs (Mask2Former, PSPNet, …) against ground truth (trainId PNG or Cityscapes-palette
RGB, e.g. a CVAT export). It reports:

1. pixel accuracy, mean class accuracy, mIoU (with 95% bootstrap CI), FWIoU, per-class IoU/P/R/F1, and a confusion matrix;
2. the same metrics on the class groups the ESG indicators use (vehicle = car + truck + bus + train + motorcycle, …);
3. indicator-level agreement: MAE, RMSE, bias, and Pearson r for every indicator.

Validation on Chicago imagery is the main open item of this project. Contributions are welcome.
