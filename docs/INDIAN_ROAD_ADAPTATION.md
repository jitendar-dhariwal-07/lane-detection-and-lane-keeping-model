# Indian and International Road Adaptation

## Current baseline

The shipped checkpoint is trained and evaluated on TuSimple highway imagery. It is not an Indian-road model. Existing inference returns `UNAVAILABLE` and a null offset when lane geometry is missing or unreliable; do not fill missing boundaries with guessed coordinates. TuSimple official scores and supplementary mask scores remain separate.

## Adaptation sequence

1. **Acquire and document data.** Keep source datasets and derived images outside Git. Record dataset version, license, split provenance, annotation policy, and image dimensions. TuSimple remains the international highway baseline. Indian evaluation candidates include the India Driving Dataset (IDD) for diverse road scenes and a lane-marking dataset only where its license and annotation schema permit lane supervision. Semantic road/object labels alone are not lane-boundary ground truth.
2. **Normalize lane labels.** Convert only reviewed lane polylines to JSONL fields `raw_file`, `lanes`, `h_samples`, plus `source_dataset`, `road_type`, `infrastructure`, and `lane_visibility`. The loader in `ml/datasets/indian_roads.py` validates that contract. Add source-specific converters only after inspecting the actual annotation release; do not infer lane lines from road masks and present them as ground truth.
3. **Prevent leakage and report missing lanes.** Split by drive/sequence, never adjacent frames. Preserve absent or occluded boundaries as missing annotation values. Measure lane availability separately from boundary accuracy; on inference, retain `UNAVAILABLE` when a reliable pair is absent.
4. **Differentiate infrastructure and conditions.** Tag intersection, roundabout, toll plaza, work zone, bridge, and underpass examples, along with road type and lane visibility. `ml/evaluation/road_context.py` reports TuSimple-protocol metrics by labeled context; it does not claim to detect infrastructure. Add a separately trained/validated detector only with suitable labeled data.
5. **Evaluate before integration.** Keep sequence-disjoint train/validation/test sets per source dataset. Report official TuSimple metrics only on compatible TuSimple annotations; report per-dataset/per-context metrics, lane availability, missing-boundary rates, and latency separately. Compare the baseline with fine-tuned and mixed-data checkpoints before selecting weights.
6. **Integrate accepted weights.** Record dataset coverage and limitations in the model card, expose model training domains in `/api/model/info`, and use the same checkpoint for live and uploaded-video paths. UI must show unavailable geometry clearly and avoid implying that region selection changes model capability.

## Remaining work

- Select and verify the licensed Indian lane-annotation releases and write source converters.
- Generalize the TuSimple-specific target generation/trainer to accept source image dimensions and mixed datasets.
- Run real India validation and test evaluations; no Indian dataset or checkpoint is currently present in this repository.
- Add `MODEL_CARD.md`; update frontend/backend domain disclosures when new datasets, weights, and validated metrics become available.

## Source investigation

- TuSimple provides lane polylines in JSONL using `raw_file`, `lanes` and `h_samples`. The existing local baseline uses its validation split. Source and terms should be checked with the dataset distributor before redistribution.
- [IDD](https://idd.insaan.iiit.ac.in/dataset/details/) provides road-scene segmentation and associated scene labels. Its published legacy split lists 6,993 training, 981 validation and 2,029 test images. The [download page](https://idd.insaan.iiit.ac.in/dataset/download/) requires access through the provider. Its semantic labels do not establish lane-boundary ground truth.
- The paper [A Hybrid Lane Detection Model for Wild Road Conditions](https://www.researchgate.net/publication/364234996_A_Hybrid_Lane_Detection_Model_for_Wild_Road_Conditions) describes lane annotations derived from IDD. A licensed downloadable annotation release was not verified.
- [SIDDI](https://iiits.ac.in/research/research-groups/edge-intelligence-and-distributed-systems-eids-lab/) lists a dataset link. Its download terms and annotation release were not verified, so it has not been used for training.

No Indian source files or converted labels are bundled. Verify access, license, image dimensions and lane annotation conventions against each actual release before conversion.
