# LaneGuard image references and weekly analytics

## Scope

The RHD/LHD selection is passed to live and uploaded-video inference. The image reference X and Y ratios are configurable. The default is an approximate image-space reference. Changing drive side alone does not move the reference or reverse lane boundaries. Set the reference to match the camera installation when measured. These ratios do not constitute a camera calibration. Physical camera projection and vehicle-footprint crossing are not implemented.

The current model remains the TuSimple baseline. Visibility states describe detector evidence. They do not identify dividers, vegetation, temporary markings or road infrastructure. No Indian-road accuracy has been established.

## Weekly reporting

Completed video reports include an analysis summary with source-time durations, frame counts, event counts and confidence. A breach run shorter than 0.3 seconds is treated as uncertain in the summary. Lane keeping, drift and breach percentages use the sum of valid safe, drift and confirmed breach durations. Uncertain time is excluded and reported separately. These are model estimates, not certified safety measurements.

A local command generates a PDF from explicitly selected completed report JSON files. Old reports without duration summaries must be reanalysed. The command groups sessions by their local start date, deduplicates session IDs and uses a Monday-to-Sunday cycle. A day is complete after the configured minimum valid duration. Earlier incomplete days are missed and the current and future incomplete days are pending.

    python scripts/weekly_report.py --sessions storage/SESSION_A/report.json storage/SESSION_B/report.json --week-start 2026-12-21 --timezone Asia/Kolkata --minimum-valid-seconds 60 --output outputs/week.pdf

Replace the example paths with actual report files. The report paths depend on the configured storage directory. PDF generation requires the dependencies in requirements.txt.

This is a local reporting workflow. Account-backed profiles, user-isolated persistent history, authenticated PDF retrieval and the Mode C dashboard remain unimplemented. Do not deploy this workflow as a multi-user service.

## Validation

Run from the repository root with the project environment active.

    python -m pytest -q
    cd frontend
    npm test
    npm run build

For the existing real-checkpoint integration smoke test, supply a local checkpoint, video and road frame.

    python scripts/verify_week3_api.py --checkpoint PATH_TO_CHECKPOINT --video PATH_TO_VIDEO --frame PATH_TO_FRAME

No dataset or checkpoint is included in Git. See docs/INDIAN_ROAD_ADAPTATION.md for dataset provenance and annotation requirements.
## Measured integration smoke test

The real local TuSimple checkpoint was exercised on a 20-frame, 1280×720, 30 FPS video using CUDA. The recorded run reported 25.44 ms mean model latency, 5.58 end-to-end frames/s, 1.78 s encoding and 3.58 s total processing. The first live-frame request reported 1001.30 ms latency including warm-up. The annotated output was returned successfully. This short smoke run does not establish sustained throughput or Indian-road accuracy. Peak memory, upload duration and PDF generation time were not measured.

## API additions

`POST /api/videos/analyze` accepts optional query parameters `drive_side` (LHD or RHD), `reference_x_ratio` and `reference_y_ratio` (both strictly between 0 and 1). The completed report includes `vehicle_profile`, `started_at` and `analysis_summary`. The live WebSocket accepts the same reference fields in its first frame and returns the selected side and reference method. Existing callers can omit these fields.

## Daily history and streaks

Mode C retains session summaries under the configured storage directory in _activity. Live sessions also store local-day buckets, including Saturday and Sunday, and split observations at midnight in the browser timezone. Uploaded videos are assigned to their upload date. The reporting timezone should match the live recording timezone for midnight splits. Older sessions and alternate timezones use the session start date.

A completed day requires the configured minimum valid duration. The daily streak counts consecutive completed days within the selected week. The week streak counts consecutive weeks with at least one completed day. An unfinished current day or week does not break the preceding streak. Session-day counts can include a live session on both sides of midnight.
