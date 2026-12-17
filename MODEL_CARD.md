# Model Card — LaneGuard UFLDv2 ResNet-18 baseline

## Intended use

Research and local demonstration of image-space lane detection and an illustrative lane-keeping state. It is not vehicle control, safety advice, or a calibrated distance estimate.

## Model and current evidence

- Architecture: UFLDv2 ResNet-18 row/column anchor lane detector.
- Current documented checkpoint: trained on TuSimple highway data. The repository does not contain model weights; use `MODEL_WEIGHTS_PATH` to supply the local checkpoint.
- Reported Week 2 TuSimple validation: official Accuracy 0.7196, FP 0.2132, FN 0.2390; supplementary mask F1 0.5464. These values describe the documented Week 2 validation run only, not Indian-road performance or the current machine's checkpoint unless its metadata matches that run.
- Indian-road evaluation: not run. No IDD/ILD/SIDDI images, labels, split manifests, or Indian-trained weights are committed.
- Infrastructure classification: unsupported by the current model. Divider/vegetation/barrier results are `NOT_EVALUATED`.

## Limitations

TuSimple is a structured highway source and does not establish performance on Indian unstructured roads, missing/faded markings, dividers, vegetation, temporary layouts, potholes, mixed traffic, night, rain, fog, dust, glare, or wet reflections. UFLDv2 output alone cannot reliably distinguish painted lines from all visually similar structures. The system reports lane analysis unavailable if a confidence-qualified pair does not bracket the image center; detector silence is not proof that markings are absent.

Lane offset is an uncalibrated monocular image-space ratio. Demo thresholds are not safety limits. Predictions can still be incorrect while confident. Do not use for autonomous steering or safety-critical decisions.

## Adaptation status

The separate `feat/multi-region-road-adaptation` work adds sequence-aware normalized labels, a CVAT converter restricted to explicitly named painted-lane labels, per-image dimension support, context/condition evaluation helpers, backward-compatible availability fields, and UI disclosure. These are pipeline capabilities, not evidence of an Indian-capable checkpoint. See [dataset survey and conversion instructions](docs/DATASET_ADAPTATION.md) and [road adaptation plan](docs/INDIAN_ROAD_ADAPTATION.md).

## Reproduction and comparison

Use the existing environment instructions and training/evaluation scripts. Preserve the current checkpoint. Compare candidate checkpoints on the same held-out TuSimple split and separately on sequence-disjoint, manually reviewed Indian test data. Record Accuracy/FP/FN only for the official TuSimple protocol; report Indian pixel P/R/F1/IoU, lane-detection failure rate, visibility and infrastructure confusion, offsets, breach metrics, latency, peak RAM/VRAM, and model size by dataset and verified condition. No comparison with the two architecture candidates has been run yet.
