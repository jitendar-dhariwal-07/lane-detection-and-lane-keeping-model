# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased] — LaneGuard frontend redesign
### Added
- Applied the Midnight Asphalt + Arctic Teal design tokens, refined dashboard navigation/panels, and mobile layouts.
- Added a session-aware intro sequence with logo inspection, illustrated car, zipper reveal, Skip/Replay controls, keyboard support, and reduced-motion behavior.
- Added frontend tests for intro playback controls and reduced-motion handling.
### Changed
- Aligned the frontend WebSocket error type with the backend's existing `error` response field; no API format changed.

## [Unreleased] — Week 4 final evaluation
### Added
- Added a fresh full-split validation result, Week 4 handoff report, and model card with provenance, measured metrics, and limitations.
- Added a genuine standalone inference output for a curved-road validation failure example.
### Changed
- Expanded the README with verified setup, training/evaluation, inference, API, testing, and app startup commands.
- Updated ML environment notes to reflect the verified local CUDA environment.

## [0.2.0] - 2026-12-14
### Added
- Built React + TypeScript + Vite frontend (`frontend/src/`) integrated with the Week 3 FastAPI backend (`API_CONTRACT.md` v0.2.0).
- Added Mode A Live Camera Monitoring (`LiveCameraPanel`) with built-in and external USB camera selection, permission/disconnect handling, and single-in-flight `WS /ws/live` streaming.
- Added Mode B Video Upload & Learner Report (`VideoUploadPanel`) with client-side validation, session polling, annotated video playback, breach event timeline, and JSON/CSV downloads.
- Added `ModelInfoPanel`, `LaneStatusBadge`, `OffsetGauge`, and `Vitest` UI unit/component tests (`6 passed`).

## [Unreleased] — ML Week 1 pipeline
### Added
- Added a TuSimple JSONL loader, path-safe image loading/resizing, lane overlay rendering, and deterministic clip-grouped train/validation/test manifests.
- Added the official TuSimple evaluator and a separate supplementary mask-based precision/recall/F1 evaluator.
- Added synthetic sanity outputs, automated tests, pinned dependency selections, and ML environment verification instructions.

## [0.1.0] - 2026-12-14
### Added
- Initialized isolated Git repository on `main` with `.gitignore`, `README.md`, `ARCHITECTURE.md`, `API_CONTRACT.md`, and `TASK_TRACKER.md`.
- Created `feat/week1-planning` branch with modular directory layout (`frontend/`, `backend/`, `ml/`, `models/`, `reports/`, `tests/`, `docs/`).
- Added `.env.example` templates for frontend and backend configuration.
- Added `docs/PROJECT_PLAN.md`, `docs/ENVIRONMENT_SETUP.md`, and `docs/TUSIMPLE_DATA_FLOW.md`.
