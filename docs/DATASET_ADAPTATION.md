# Multi-region dataset and annotation guide

## Source survey (checked 2026-12-17)

| Source | What its labels cover | LaneGuard use | Access/licensing status |
| --- | --- | --- | --- |
| TuSimple | Row sampled lane polylines for structured highway scenes | Existing baseline, official protocol and training retained | Existing project data acquisition and terms remain in force; do not redistribute dataset files. |
| IDD / IDD Segmentation (IIIT Hyderabad) | Indian road-scene semantic classes and drive sequences; general segmentation is not painted-lane supervision | Scene context and source for a separately verified lane annotation set; never treat `road`, `curb`, divider, or generic segmentation as lane labels | Current portal requires registration and provides dataset terms. Review the release-specific license before use or redistribution. |
| Indian Lane Dataset (ILD) | Researcher-created lane annotations on an IDD subset, categorized by lighting/road conditions | Candidate for lane training/evaluation after verifying the release and label semantics | No independently verified redistribution license or stable official download was found in this review. Obtain permission/terms and confirm split provenance before use. Published methodology reports road boundaries/dividers as lane annotations where painted markings are absent; that conflicts with LaneGuard's painted-marking target and must be filtered or relabeled. |
| SIDDI (IIIT Sri City) | Published project description says Indian videos/images include lane-marking visibility, potholes, rural/semi-urban roads and some annotations | Candidate custom Indian evaluation source, pending annotation inventory and sequence-level split manifest | Public project page links files but does not establish a dataset version, complete annotation schema or reuse license. Confirm with maintainers before use or redistribution. |

Sources: [IDD dataset portal](https://indiadrivingdata.org/), [IDD original dataset page](https://idd.insaan.iiit.ac.in/), [IDD release catalogue](https://insaan.iiit.ac.in/datasets/), [ILD paper, DOI 10.1109/TAI.2022.3212347](https://doi.org/10.1109/TAI.2022.3212347), [IIIT Sri City SIDDI project description](https://iiits.ac.in/research/research-groups/smart-transportation-group/).

Dataset counts differ across original papers, later catalogue entries, and derivative releases. Record the exact release, source checksums, license/terms version, annotation guide, and sequence list in each experiment. Keep source images and converted annotations outside Git. The current repository contains no ILD, IDD, or SIDDI data or Indian-trained checkpoint.

## Normalized lane annotation

JSONL records use `raw_file`, `lanes`, `h_samples`, `image_width`, `image_height`, `source_dataset`, `sequence_id`, `road_type`, `infrastructure`, `lane_visibility`, and optional `condition_tags`. Coordinates are source-image pixels. `-2` means no annotated painted-lane point at that row; an empty lane array means no painted lane line was annotated. Missing annotations must not be converted into guesses.

The CVAT image XML converter accepts only explicitly configured painted-lane polyline labels. It ignores all other labels, including generic `lane`, road edge, curb, divider, median, vegetation, barrier and temporary separator. Only add a source label after reading that release's annotation guide. Every CVAT image must include a `sequence_id` attribute; splitting by frame is prohibited.

```powershell
python scripts/convert_cvat_lanes.py --input C:\datasets\reviewed\annotations.xml `
  --output C:\datasets\reviewed\lanes.jsonl --dataset ILD-reviewed-v1 `
  --lane-label painted_lane_marking
```

Then create deterministic sequence-level train/validation/test manifests. TuSimple rows can be included in the same normalized split input; their sequence key is derived from the clip directory when absent. The command writes combined manifests and per-dataset copies under `by_dataset/`, with split counts in `split_manifest.json`.

```powershell
python scripts/prepare_indian_data.py --labels C:\datasets\reviewed\tusimple.jsonl C:\datasets\reviewed\ild.jsonl `
  --output C:\datasets\reviewed\manifests --seed 42 --ratios 0.8 0.1 0.1
```

Audit that source image paths are relative to the shared dataset root passed to training and ensure one sequence never crosses splits. Training uses one train manifest and one validation manifest; keep the test manifest held out. Official TuSimple scoring remains restricted to TuSimple records.

## Tags and condition subsets

`lane_visibility` uses the explicit states in the API contract. A source annotation may use `LANE_MARKINGS_NOT_VISIBLE` only when an annotator has verified absence; detector non-output is not scene ground truth. Supported `condition_tags` include clear/faded/missing markings, dividers, trees, bushes, shadows, construction, mixed traffic, occlusion, night, rain, fog, dust, glare, wet reflection, poor visibility, potholes, road damage, and temporary layouts. Only verified tags form evaluation subsets.

Infrastructure tags describe reviewed annotations. They do not imply the current model predicts those classes. The current backend returns `NOT_EVALUATED` for infrastructure, and the dashboard says so. A concrete median, plant-covered median, vegetation, tree, shadow, road edge, or barricade must never be promoted to a painted lane polyline.

## Training and split use

`TuSimpleRowDataset` now scales lane and image coordinates using per-record source dimensions, allowing compatible reviewed polyline JSONL to use the existing row-anchor trainer. Training records identify `training_datasets` and `validation_datasets`; checkpoint validation reports mask metrics per dataset (3-pixel tolerance for P/R/F1 and exact-mask IoU), and official TuSimple metrics are computed only for TuSimple validation records. Keep each dataset's test set held out and report it separately after model selection.

This compatibility path does not itself establish that a source converter is correct, that an annotation is licensed, or that a model generalizes. Review overlays and labels, report per-dataset/per-condition counts, preserve group splits, and compare with the existing checkpoint before replacing it.
