# TuSimple Dataset Structure & Expected Data Flow

**Primary Dataset:** TuSimple Lane Detection Benchmark  
**Storage Location:** Local disk outside OneDrive & Git (configured via `TUSIMPLE_ROOT`, e.g., `C:\datasets\tusimple`)

---

## 1. Expected Raw Directory Layout

```text
<TUSIMPLE_ROOT>/
├── train_set/
│   ├── clips/
│   │   ├── 0313-1/.../20.jpg      # 1280x720 RGB driving frames (20-frame clips)
│   │   ├── 0531/.../20.jpg
│   │   └── 0601/.../20.jpg
│   ├── label_data_0313.json
│   ├── label_data_0531.json
│   └── label_data_0601.json
└── test_set/
    ├── clips/
    └── test_label.json            # Ground-truth labels for official test evaluation
```

### Annotation Schema (Per JSON Line)
```json
{
  "lanes": [[-2, -2, ..., 620, 610], [-2, -2, ..., 890, 905]],
  "h_samples": [160, 170, 180, ..., 710],
  "raw_file": "clips/0313-1/6040/20.jpg"
}
```
- `h_samples`: Fixed vertical `y` pixel rows.
- `lanes`: List of lane polylines; each entry contains `x` coordinates aligned with `h_samples`, where `-2` indicates the lane is not present/visible at that row.
- `raw_file`: Relative path to the annotated frame (the 20th frame of a 20-frame clip; frames `1..19` provide continuous temporal sequences for Week 3 lane-keeping testing).

---

## 2. Week 1 Data Flow

```text
Raw TuSimple JSONs + 1280x720 Frames
   │
   ▼  ml/datasets/tusimple.py (Codex)
Deterministic Split Manifests (train / val / test)
   │  (e.g., split by clip/session so frames from the same clip never leak across train/val)
   ▼
Preprocessing (Resize to model input e.g. 288x800, normalize, generate row-anchor targets / masks)
   │
   ├──▶ Training / Sanity Pipeline (Week 2: UFLDv2 ResNet-18)
   │
   └──▶ Separated Evaluators (ml/evaluation/)
           ├── tusimple_eval.py  -> Official TuSimple Accuracy, FP, FN
           └── mask_eval.py      -> Supplementary Mask F1, Precision, Recall, FP, FN
```

---

## 3. Evaluation Separation Rule

- **Official TuSimple Metrics (`tusimple_eval.py`):** Evaluates predicted `x` coordinates at `h_samples` using TuSimple's official horizontal distance tolerance and lane-matching rules (`Accuracy`, `FP`, `FN`).
- **Supplementary Mask Metrics (`mask_eval.py`):** Rasterizes lane polylines into masks to compute `F1`, `Precision`, `Recall`, `FP`, `FN`. This module is explicitly documented as supplementary and is **never** labeled as the official CULane protocol unless CULane data and CULane's official evaluator are used.
