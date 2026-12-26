# Indian and International Road Adaptation

## Current baseline

The shipped checkpoint is trained and evaluated on TuSimple highway imagery. It is not an Indian-road model. Existing inference returns `UNAVAILABLE` and a null offset when lane geometry is missing or unreliable; do not fill missing boundaries with guessed coordinates. TuSimple official scores and supplementary mask scores remain separate.

## Adaptation sequence

1. **Acquire and document data.** See [DATASET_ADAPTATION.md](DATASET_ADAPTATION.md) for the source survey: ILD is a researcher-curated IDD derivative with lane-label semantics that may include dividers/road edges; IDD scene segmentation is not lane labels; SIDDI annotation/license/version require maintainer confirmation. Keep source data outside Git. Record exact release, terms, split provenance, annotation policy, and image dimensions.
2. **Normalize lane labels.** Convert only reviewed painted lane polylines to JSONL fields `raw_file`, `lanes`, `h_samples`, image dimensions, `sequence_id`, source and context tags. `scripts/convert_cvat_lanes.py` accepts only explicitly configured labels and ignores road-edge/divider labels. The loader validates the contract, and splits are sequence-disjoint. Do not infer lane lines from road masks.
3. **Prevent leakage and report missing lanes.** Split by drive/sequence, never adjacent frames. Preserve absent or occluded boundaries as missing annotation values. Measure lane availability separately from boundary accuracy; on inference, retain `UNAVAILABLE` when a reliable pair is absent.
4. **Differentiate infrastructure and conditions.** Annotate painted lane marking, road edge/curb, concrete/raised/plant-covered median, vegetation/trees, construction barrier, temporary separator, and temporary layout as distinct classes/tags. Add visibility, night, rain, fog, dust, glare, wet reflection, pothole, and occlusion condition tags. Current model exposes these as `NOT_EVALUATED`; tags are never claimed as predictions.
5. **Evaluate before integration.** Keep sequence-disjoint train/validation/test sets per dataset. `road_context.py` reports TuSimple-protocol metrics only for compatible rows and exact-mask P/R/F1/IoU plus lane detection failure rate by dataset/context. Classification, offset, lane-state, breach-event and object-mask confusion helpers require manually verified labels. Report lane-visibility accuracy/missing-marking recognition, divider/vegetation/barrier-to-lane overlap, temporal stability, offset error, lane-state classification, breach precision/recall, latency, RAM/VRAM, and model size when those ground truths exist. No unverified scores.
6. **Compare architectures.** A: retain UFLDv2 and add a separately trained scene/infrastructure segmentation/classification model. B: investigate a multi-task model with painted-lane, road-region and infrastructure heads. Compare accuracy per verified condition, latency, RAM/VRAM, checkpoint size, and robustness on the same held-out sequences. Preserve the current model until measured comparisons support replacement.
7. **Integrate accepted weights.** The API and UI now expose availability, lane visibility, per-side confidence and reason, while explicitly returning `UNKNOWN` environment and `NOT_EVALUATED` infrastructure. Keep live and upload pipelines shared; show dataset-specific evaluation metadata and never imply that region selection changes model capability.

## Remaining work

- Verify licenses/releases, manually inspect converter outputs and ground truth, and review split manifests.
- Train/validate candidate multi-region checkpoints using compatible mixed-dataset manifests.
- Run real India validation and test evaluations; no Indian dataset or checkpoint is currently present in this repository.
- Measure and compare separate scene-classification vs multi-task architectures, including device resource use.
- Update [MODEL_CARD.md](../MODEL_CARD.md) and frontend/backend domain disclosures when new data, weights, and verified metrics exist.
