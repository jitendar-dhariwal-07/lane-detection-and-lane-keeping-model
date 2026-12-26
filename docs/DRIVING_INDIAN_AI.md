# Automotive console and road adaptation

## Run the console

From this feature worktree, use two PowerShell terminals. Set the checkpoint to an existing compatible file.

    cd 'C:\Users\HP\.codex\worktrees\laneguard-mode-c\lane-detection-and-lane-keeping-model'
    $env:MODEL_WEIGHTS_PATH = 'C:\datasets\tusimple\runs\week2_refined\best.pt'
    & 'C:\Users\HP\OneDrive\Desktop\Lane detection & Lane keeping\.venv\Scripts\python.exe' -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1 --ws websockets --ws-max-size 7340032

    cd frontend
    npm install
    npm run dev

Open http://localhost:5175. Vite uses port 5175 with strict port selection. Stop any older development server occupying that port before starting this one. The frontend proxies API and WebSocket requests to the local backend on port 8000. For a production build, configure VITE_API_URL and VITE_WS_URL for the deployment's backend.

The city illustration and vehicle are original SVG artwork. The intro respects reduced motion and can be skipped or replayed. The three gear positions select the actual application modes.

## Dataset status

- TuSimple uses its original JSONL lane coordinates and clip paths. See the [official benchmark format](https://github.com/TuSimple/tusimple-benchmark/tree/master/doc/lane_detection). The benchmark code license does not by itself establish dataset redistribution rights.
- ILD is described in [A Hybrid Lane Detection Model for Wild Road Conditions](https://www.researchgate.net/publication/364234996_A_Hybrid_Lane_Detection_Model_for_Wild_Road_Conditions). The paper describes CVAT annotation derived from IDD. A licensed source release was not verified. Its treatment of dividers as lanes differs from the painted-marking policy here. Review the actual annotation semantics before conversion.
- [IDD](https://idd.insaan.iiit.ac.in/dataset/details/) provides scene segmentation and detection labels. Its [download page](https://idd.insaan.iiit.ac.in/dataset/download/) controls access. Semantic scene masks are used only by the auxiliary scene trainer. The IDD lane path requires separate, reviewed lane polylines.
- [SIDDI](https://iiits.ac.in/research/research-groups/smart-transportation-group/) describes Indian driving sequences and partial annotations. The original lane annotation format and redistribution terms remain unverified. The CVAT path applies only to a verified CVAT export with explicit sequence metadata.

No Indian source data or trained Indian checkpoint is bundled. Obtain the appropriate permissions and inspect each release before using it.

## Prepare and train

Run from the repository root with the project Python environment active. Replace placeholder paths and label names with verified local data. Keep the source images under a common root with unique relative paths.

    python -m scripts.prepare_road_dataset --dataset tusimple --format tusimple-jsonl --input PATH_TO_LABELS --output build/tusimple.jsonl
    python -m scripts.prepare_road_dataset --dataset ild --format cvat-xml --input PATH_TO_CVAT_XML --lane-label VERIFIED_PAINTED_LANE_LABEL --output build/ild.jsonl
    python -m scripts.audit_road_data --dataset ild --root IMAGE_ROOT --labels build/ild.jsonl --output build/ild_audit.json
    python -m scripts.prepare_indian_data --labels build/tusimple.jsonl build/ild.jsonl --output build/road_splits
    python -m ml.training.train --root IMAGE_ROOT --train-manifest build/road_splits/train.jsonl --val-manifest build/road_splits/val.jsonl --config configs/indian_finetune.json --init-checkpoint BASELINE_CHECKPOINT --output-dir build/indian_run

CVAT images require a sequence_id attribute. Set condition_tags only from reviewed annotations. Split manifests group by sequence and retain dataset provenance. Check the official split assignments before resplitting, and reserve test sequences for final evaluation. The trainer rejects train/validation sequence overlap and existing output runs.

The separate IDD scene trainer expects indexed 8-bit semantic masks and a JSON mapping of verified raw IDs to contiguous class IDs. Unmapped pixels are ignored. Supply the exact filename suffix for the selected release.

    python -m ml.training.train_scene --images IDD_IMAGE_ROOT --masks IDD_MASK_ROOT --mask-suffix VERIFIED_MASK_SUFFIX --mapping VERIFIED_ID_MAPPING_JSON --output build/idd_scene_run

This auxiliary model is not connected to the lane predictor. Train and evaluate it on the actual release before considering integration. No Indian-road accuracy has been measured.

## Lane and weekly estimates

RHD/LHD selection and image reference ratios are passed to inference without swapping lane boundaries. Reference geometry remains approximate. The combined confidence is reduced by a heuristic factor of 0.8 for uncalibrated image-space analysis. The pipeline requires 0.3 seconds of sustained threshold evidence before emitting a breach. Thresholds are engineering estimates. Physical vehicle footprint, camera intrinsics and world-space crossing remain uncalibrated.

Mode C stores local activity summaries under STORAGE_DIR/_activity. Live sessions update periodically and are finalized when disconnected. Completed videos are recorded once by session ID. Weekly percentages exclude uncertain time. A completed day requires MINIMUM_DAY_SECONDS of valid analysis, default 60. Reports use the selected timezone and Monday start. Existing video reports with duration summaries are imported at startup. PDF downloads are generated from current stored summaries. This is a local single-user workflow with no account-backed history or user isolation.

Run tests with `python -m pytest -q`, then `npm test` and `npm run build` from frontend.
