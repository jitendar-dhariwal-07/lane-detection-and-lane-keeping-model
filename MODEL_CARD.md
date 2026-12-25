# LaneGuard model card

## Model

The existing baseline is a ResNet-18 row-anchor lane detector trained on TuSimple. Its reported Week 2 validation metrics and training configuration are documented in reports/week2. The checkpoint is supplied locally and is excluded from Git.

## Intended use

Research and demonstration of lane detection and image-space lane monitoring. The application does not control steering. Predictions can fail under glare, shadows, occlusion, faded markings and unfamiliar road layouts. The model is unsuitable as a certified driving-safety assessment.

## Domain coverage

Indian lane supervision and held-out Indian evaluation have not been established. IDD semantic road-scene labels are not lane-boundary ground truth. See docs/INDIAN_ROAD_ADAPTATION.md for the proposed annotation and evaluation workflow. RHD and LHD references are approximate image coordinates until measured for the installation.
