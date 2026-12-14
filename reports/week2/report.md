# Week 2 — baseline lane detector

## Status

The public TuSimple training split has been downloaded, verified, and extracted outside Git. Five training epochs completed, and a measured validation pass plus genuine prediction examples are saved. This is a baseline model with remaining assignment errors.

## Architecture and settings

- UFLDv2-style parsing head with ResNet-18, using the upstream 56 TuSimple row anchors on an 800×288 input.
- Architecture source: [cfzd/Ultra-Fast-Lane-Detection-v2](https://github.com/cfzd/Ultra-Fast-Lane-Detection-v2), MIT license.
- Initialization uses an ImageNet pretrained ResNet-18 backbone when enabled. The upstream TuSimple lane checkpoint is not used; validation comes from a reproducible split of the mirror's training labels.
- Adaptations: upstream `get_model` hard-codes CUDA; this implementation selects CUDA/CPU at runtime. The input canvas follows the Week 1/API contract at 800×288, while the upstream TuSimple config uses a 320-pixel training height/crop setup. Training uses row and column anchor targets, the upstream soft focal/existence/mean-loss family, and omits the upstream optional relation regularizers (configured at zero in the official TuSimple config).
- CUDA matrix compute smoke test passed on Quadro T2000 during environment verification. Training batch size 2; AMP disabled by default. ONNX Runtime has no CUDA execution provider in the verified environment.

## Dataset

Source: public Kaggle mirror `manideep1108/tusimple`, downloaded from `https://www.kaggle.com/api/v1/datasets/download/manideep1108/tusimple`. Archive size: 23,235,794,837 bytes. Extracted only `TUSimple/train_set/` (78,936 files; 12,268,281,935 uncompressed bytes) to `C:\datasets\tusimple\extracted\TUSimple\train_set`; all mirror test files/labels were excluded. The three supplied training label JSONL files contain 3,626 labeled examples. Seed 42 grouped split: train 2,900; validation 362; reserved train-source test 364. The official mirror test set was not used. Annotation SHA-256: `8830d19b7db3c30fb37781695084466ae438ee51f6d808f6772016da0be0eb5e`.

## Results

Final checkpoint: `C:\datasets\tusimple\runs\week2_refined\best.pt` (best validation-loss checkpoint, epoch 5). Training config/log and measured evaluation JSON are alongside it. Training ran 5 epochs on CUDA, batch size 2, SGD, LR 0.003, AMP disabled. The last epoch took 369.6 seconds.

Final measured single-image validation (362 examples; threshold 0.5; CUDA synchronized; five warmups excluded; official 200 ms timeout applied):

- **Official TuSimple:** Accuracy **0.7196**, FP **0.2132**, FN **0.2390**.
- **Supplementary mask evaluator:** Precision **0.5451**, Recall **0.5477**, F1 **0.5464**, FP **3,373,755 px**, FN **3,338,353 px**, tolerance 3 px.
- **Inference:** mean model latency **17.85 ms**, median **18.58 ms**, approximately **56.0 FPS** by mean latency.
- Standalone CLI smoke: first cold image forward **252.74 ms** (3.96 FPS); 20-frame video **32.07 ms/frame** (**31.18 FPS**). The validation benchmark excludes five warmup forwards; the CLI image number includes first-use CUDA startup effects.

These protocols are separate and their metrics are not interchangeable. This five-epoch checkpoint is a low-epoch baseline, not a production-ready model.

## Reproduction

```powershell
.\.venv\Scripts\python.exe scripts\prepare_week2_data.py --root C:\datasets\tusimple\extracted\TUSimple\train_set --output C:\datasets\tusimple\manifests
.\.venv\Scripts\python.exe -m ml.training.train --root C:\datasets\tusimple\extracted\TUSimple\train_set --train-manifest C:\datasets\tusimple\manifests\train.jsonl --val-manifest C:\datasets\tusimple\manifests\val.jsonl --output-dir C:\datasets\tusimple\runs\week2_refined
.\.venv\Scripts\python.exe scripts\evaluate_week2.py --root C:\datasets\tusimple\extracted\TUSimple\train_set --manifest C:\datasets\tusimple\manifests\val.jsonl --checkpoint C:\datasets\tusimple\runs\week2_refined\best.pt --output C:\datasets\tusimple\runs\week2_refined\validation.json
.\.venv\Scripts\python.exe scripts\infer.py --checkpoint C:\datasets\tusimple\runs\week2_refined\best.pt --input sample.jpg --output annotated.jpg
.\.venv\Scripts\python.exe scripts\infer.py --checkpoint C:\datasets\tusimple\runs\week2_refined\best.pt --input sample.mp4 --output annotated.mp4
.\.venv\Scripts\python.exe scripts\make_week2_examples.py --root C:\datasets\tusimple\extracted\TUSimple\train_set --manifest C:\datasets\tusimple\manifests\val.jsonl --checkpoint C:\datasets\tusimple\runs\week2_refined\best.pt --output-dir reports\week2\examples
```

## Prediction examples and failure analysis

The `examples/` images are actual predictions from the saved checkpoint on the fixed validation split. `failure_01.jpg` is a right-curving road; predictions drift toward an adjacent marking/shoulder near the curve. `failure_02.jpg` has multiple vehicles and a deep shadow; the predicted lines become jagged and shift around occlusions. `failure_03.jpg` is a multilane interchange with vehicles and overlapping boundaries; outer lanes are assigned to neighboring paths. The `strong_*.jpg` examples show straighter highway segments with clearer markings and mostly correct placement.

The three hardest selected examples have zero official per-image accuracy; two also have FP=1 and FN=1. The sampled validation cases did not include a clear severe-glare or fully faded-marking example, so behavior on those conditions remains unverified. The model can emit spurious lanes when markings are occluded.

- [Worst case 1 — curved road](examples/failure_01.jpg)
- [Worst case 2 — vehicles and deep shadow](examples/failure_02.jpg)
- [Worst case 3 — multilane interchange](examples/failure_03.jpg)
- [Strong case 1](examples/strong_04.jpg), [strong case 2](examples/strong_05.jpg), [strong case 3](examples/strong_06.jpg)
- Standalone CLI smoke outputs: [image prediction](examples/single_image_infer.jpg); the 20-frame video output is `examples/video_annotated.mp4` (gitignored).

## Tests and limitations

The full test suite passes **24 tests**. Python compileall, CLI help, image inference, video inference (20 consecutive TuSimple frames; 31.2 FPS measured), and measured validation were exercised. The Week 1 evaluator aggregation was checked against the [TuSimple benchmark reference](https://github.com/TuSimple/tusimple-benchmark/blob/master/evaluate/lane.py): it averages per-image Accuracy/FP/FN equally and uses the angle-adjusted 20 px threshold, 0.85 lane match threshold, and 200 ms runtime limit. The current checkpoint still has notable lane assignment errors; more training and condition-specific validation are needed before deployment.
