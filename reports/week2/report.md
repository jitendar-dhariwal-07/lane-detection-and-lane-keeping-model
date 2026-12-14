# Week 2 — baseline lane detector

## Status

Implementation is in progress. The public TuSimple Kaggle mirror is downloading to `C:\datasets\tusimple` (outside the repository and OneDrive). Do not treat an incomplete archive as a usable dataset. No model accuracy or failure-case findings are claimed in this report yet.

## Architecture and settings

- UFLDv2-style parsing head with ResNet-18, using the upstream 56 TuSimple row anchors on an 800×288 input.
- Architecture source: [cfzd/Ultra-Fast-Lane-Detection-v2](https://github.com/cfzd/Ultra-Fast-Lane-Detection-v2), MIT license.
- Initialization uses an ImageNet pretrained ResNet-18 backbone when enabled. The upstream TuSimple lane checkpoint is not used; validation comes from a reproducible split of the mirror's training labels.
- Adaptations: upstream `get_model` hard-codes CUDA; this implementation selects CUDA/CPU at runtime. The input canvas follows the Week 1/API contract at 800×288, while the upstream TuSimple config uses a 320-pixel training height/crop setup. Training uses row and column anchor targets, the upstream soft focal/existence/mean-loss family, and omits the upstream optional relation regularizers (configured at zero in the official TuSimple config).
- CUDA matrix compute smoke test passed on Quadro T2000 during environment verification. Training batch size 2; AMP disabled by default. ONNX Runtime has no CUDA execution provider in the verified environment.

## Dataset

Source: public Kaggle mirror `manideep1108/tusimple`, downloaded from `https://www.kaggle.com/api/v1/datasets/download/manideep1108/tusimple`. Archive size: 23,235,794,837 bytes. Extracted only `TUSimple/train_set/` (78,936 files; 12,268,281,935 uncompressed bytes) to `C:\datasets\tusimple\extracted\TUSimple\train_set`; all mirror test files/labels were excluded. The three supplied training label JSONL files contain 3,626 labeled examples. Seed 42 grouped split: train 2,900; validation 362; reserved train-source test 364. The official mirror test set was not used. Annotation SHA-256: `8830d19b7db3c30fb37781695084466ae438ee51f6d808f6772016da0be0eb5e`.

## Results

An exploratory one-epoch run completed with an earlier row-only loss and provisional coordinate handling; its epoch log is retained as an experiment and is not the final checkpoint. A refined run using the verified row/column target conversion and official-style losses is being trained. Final report metrics will come from the measured single-image validation evaluator with the actual `h_samples` and runtime threshold.

## Reproduction

```powershell
.\.venv\Scripts\python.exe scripts\prepare_week2_data.py --root C:\datasets\tusimple\train_set --output C:\datasets\tusimple\manifests
.\.venv\Scripts\python.exe -m ml.training.train --root C:\datasets\tusimple\train_set --train-manifest C:\datasets\tusimple\manifests\train.jsonl --val-manifest C:\datasets\tusimple\manifests\val.jsonl --output-dir C:\datasets\tusimple\runs\week2
.\.venv\Scripts\python.exe scripts\infer.py --checkpoint C:\datasets\tusimple\runs\week2\best.pt --input sample.jpg --output annotated.jpg
.\.venv\Scripts\python.exe scripts\infer.py --checkpoint C:\datasets\tusimple\runs\week2\best.pt --input sample.mp4 --output annotated.mp4
```

## Tests and limitations

Week 2 targeted suite passes 5 tests; the full project suite passes 21 tests. Full dataset run, genuine output examples, failure analysis, and benchmark metrics are pending dataset download and training. The Week 1 evaluator aggregation was checked against the [benchmark reference](https://github.com/TuSimple/tusimple-benchmark/blob/master/evaluate/lane.py): it averages per-image Accuracy/FP/FN equally and uses the angle-adjusted 20 px threshold and 0.85 lane match threshold. Final numbers still require the full trained validation run and measured runtime protocol.
