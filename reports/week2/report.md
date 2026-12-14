# Week 2 — baseline lane detector

## Status

Implementation is in progress. The public TuSimple Kaggle mirror is downloading to `C:\datasets\tusimple` (outside the repository and OneDrive). Do not treat an incomplete archive as a usable dataset. No model accuracy or failure-case findings are claimed in this report yet.

## Architecture and settings

- UFLDv2-style parsing head with ResNet-18, using the upstream 56 TuSimple row anchors on an 800×288 input.
- Architecture source: [cfzd/Ultra-Fast-Lane-Detection-v2](https://github.com/cfzd/Ultra-Fast-Lane-Detection-v2), MIT license.
- Initialization uses an ImageNet pretrained ResNet-18 backbone when enabled. The upstream TuSimple lane checkpoint is not used; validation comes from a reproducible split of the mirror's training labels.
- Adaptations: upstream `get_model` hard-codes CUDA; this implementation selects CUDA/CPU at runtime. The output remains row and column anchor logits. The current supervised loss uses row-anchor grid/existence targets; this is a Week 2 baseline adaptation and needs upstream parity review before claiming full reproduction.
- CUDA matrix compute smoke test passed on Quadro T2000 during environment verification. Training batch size 2; AMP disabled by default. ONNX Runtime has no CUDA execution provider in the verified environment.

## Dataset

Source: public Kaggle mirror `manideep1108/tusimple`; archive URL and version/size to be recorded when download completes. Only the supplied training split is to be extracted and split into train/validation/test manifests. The supplied test split is excluded from all reported metrics.

## Results

Pending actual training. Add split manifest fingerprint/counts, checkpoint path, official TuSimple Accuracy/FP/FN, supplementary mask Precision/Recall/F1/FP/FN where run, thresholds and runtime after evaluation.

## Reproduction

```powershell
.\.venv\Scripts\python.exe scripts\prepare_week2_data.py --root C:\datasets\tusimple\train_set --output C:\datasets\tusimple\manifests
.\.venv\Scripts\python.exe -m ml.training.train --root C:\datasets\tusimple\train_set --train-manifest C:\datasets\tusimple\manifests\train.jsonl --val-manifest C:\datasets\tusimple\manifests\val.jsonl --output-dir C:\datasets\tusimple\runs\week2
.\.venv\Scripts\python.exe scripts\infer.py --checkpoint C:\datasets\tusimple\runs\week2\best.pt --input sample.jpg --output annotated.jpg
.\.venv\Scripts\python.exe scripts\infer.py --checkpoint C:\datasets\tusimple\runs\week2\best.pt --input sample.mp4 --output annotated.mp4
```

## Tests and limitations

Week 2 targeted suite passes 5 tests; the full project suite passes 21 tests. Full dataset run, genuine output examples, failure analysis, and benchmark metrics are pending dataset download and training. The Week 1 evaluator aggregation was checked against the [benchmark reference](https://github.com/TuSimple/tusimple-benchmark/blob/master/evaluate/lane.py): it averages per-image Accuracy/FP/FN equally and uses the angle-adjusted 20 px threshold and 0.85 lane match threshold. Final numbers still require the full trained validation run and measured runtime protocol.
