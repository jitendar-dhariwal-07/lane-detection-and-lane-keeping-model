# Backend Video Processing & Optimisation Guide

**Branch:** `feat/backend-video-optimisation`  
**Hardware Tested:** Laptop, 16 GB RAM, NVIDIA Quadro T2000 with Max-Q Design (4 GB VRAM, CUDA)

---

## 1. Resolution, Aspect Ratio & Orientation Independence

Uploaded videos are never assumed to match the TuSimple training resolution (`1280×720`) or the model's internal input (`800×288`).

1. **Metadata & Orientation Probing (`backend/app/video_utils.py`):**
   - `probe_video_metadata()` opens the video with `CAP_PROP_ORIENTATION_AUTO=1`, reads `CAP_PROP_ORIENTATION_META`, validates real decoded frame dimensions `(width, height)`, clamps invalid/VFR FPS safely to `30.0`, and enforces `MAX_VIDEO_WIDTH` (`3840`) / `MAX_VIDEO_HEIGHT` (`2160`).
   - If OpenCV cannot open a container/codec directly, the backend automatically attempts an FFmpeg decode fallback before rejecting corrupted/unsupported files.
   - If rotation metadata (`90`, `180`, `270`) was not auto-applied by OpenCV, `apply_orientation()` rotates each frame before inference and output encoding.
2. **Preprocessing & Coordinate Inverse Mapping (`ml/inference/predictor.py`):**
   - **Landscape (`width / height >= 1.2`):** Resized directly to `800×288` using `cv2.INTER_AREA` (downscaling) or `cv2.INTER_LINEAR` (upscaling).
   - **Portrait / Square (`width / height < 1.2`, e.g., `9:16` `720×1280` or `1:1`):** Horizontally letterboxed into `800×288` with `(114, 114, 114)` padding so vertical road geometry is not squashed.
   - Predicted `(x, y)` coordinates are mapped back to original `(width, height)` via `(x - pad_x) / scale_x` and `y / scale_y`, clamped to frame bounds.

---

## 2. Large-File Upload & Resource Bounds

- `_receive_file_part()` streams incoming multipart chunks directly to disk without loading the full video into RAM, enforcing `MAX_UPLOAD_MB` (default `200`).
- Only one video analysis job runs at a time (`429` returned on concurrent upload), preventing GPU/RAM exhaustion.
- Temporary `annotated_raw.mp4` and fallback `input_decoded.mp4` files are removed after processing; failed/corrupted uploads are cleaned up immediately.
- `PROCESSING_TIMEOUT_SEC` (default `600`) bounds runaway jobs while releasing `VideoCapture` and `VideoWriter`.

---

## 3. Lane Overlay Rules & Browser-Playable Output

- **Green:** Reliably detected in-lane frames (`MAINTAINING`, `DRIFTING_LEFT`, `DRIFTING_RIGHT`).
- **Red:** Reliably detected lane-breach frames (`BREACH_LEFT`, `BREACH_RIGHT`).
- **Amber / Gray:** `UNAVAILABLE` or uncertain geometry—never falsely marked red.
- Overlay line thickness, dot radius, and banner font scale adapt to `min(width, height)`.
- Output video is transcoded via `imageio-ffmpeg` (`libx264`, `yuv420p`, `-movflags +faststart`) and validated with `validate_output_video()` before marking the session `completed`.
- Original uploaded video is retained separately and served at `GET /api/sessions/{session_id}/original`.

---

## 4. Measured Benchmark (Real Week 2 CUDA Checkpoint, 15 Frames/Clip)

Device: `cuda` (`Quadro T2000 with Max-Q Design`)

| Clip | Resolution | Mean Model Latency | End-to-End FPS (incl. H.264 encode) | Encode Time | Total Time |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `360p_16x9` (cold warmup) | `640×360` | `53.76 ms` | `8.25 FPS` | `0.700 s` | `1.817 s` |
| `720p_16x9` | `1280×720` | `13.23 ms` | `12.45 FPS` | `0.595 s` | `1.205 s` |
| `1080p_16x9` | `1920×1080` | `17.95 ms` | `8.35 FPS` | `0.731 s` | `1.797 s` |
| `720x1280_portrait` | `720×1280` | `22.88 ms` | `10.87 FPS` | `0.634 s` | `1.379 s` |

---

## 5. Running Tests

```powershell
# All backend & ML tests (56 tests)
.\.venv\Scripts\python.exe -m pytest -q

# Resolution, aspect ratio, format & overlay tests
.\.venv\Scripts\python.exe -m pytest tests/test_video_resolutions_and_formats.py -v

# Frontend UI tests & build
cd frontend
npm test
npm run build
```
