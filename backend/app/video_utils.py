"""Resolution-independent video probing, orientation handling, and H.264 output helpers."""
from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass
class VideoMetadata:
    width: int
    height: int
    fps: float
    frame_count: int | None
    duration_sec: float | None
    orientation_deg: int
    codec: str
    needs_manual_rotation: bool


def _fourcc_to_str(val: float) -> str:
    try:
        code = int(val)
        chars = [chr((code >> (8 * i)) & 0xFF) for i in range(4)]
        cleaned = "".join(c if 32 <= ord(c) < 127 else "" for c in chars)
        return cleaned or "unknown"
    except Exception:
        return "unknown"


def apply_orientation(frame: np.ndarray, orientation_deg: int) -> np.ndarray:
    if orientation_deg == 90:
        return cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
    if orientation_deg == 180:
        return cv2.rotate(frame, cv2.ROTATE_180)
    if orientation_deg == 270:
        return cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return frame


def open_video_capture(path: Path) -> tuple[cv2.VideoCapture, bool]:
    """Open video with auto-orientation enabled; return (cap, auto_oriented)."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return cap, False
    auto_ok = True
    try:
        if hasattr(cv2, "CAP_PROP_ORIENTATION_AUTO"):
            auto_ok = bool(cap.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1))
    except Exception:
        auto_ok = False
    return cap, auto_ok


def probe_video_metadata(path: Path, *, max_width: int = 3840, max_height: int = 2160) -> VideoMetadata:
    """Inspect real decoded frame dimensions, FPS, rotation metadata, and codec."""
    cap, auto_ok = open_video_capture(path)
    if not cap.isOpened():
        cap.release()
        raise ValueError("video decoder could not open input file")

    try:
        raw_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        fps = raw_fps if (np.isfinite(raw_fps) and 1.0 <= raw_fps <= 240.0) else 30.0
        raw_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        frame_count = raw_count if raw_count > 0 else None
        codec = _fourcc_to_str(cap.get(cv2.CAP_PROP_FOURCC))

        orientation_deg = 0
        if hasattr(cv2, "CAP_PROP_ORIENTATION_META"):
            try:
                orientation_deg = int(cap.get(cv2.CAP_PROP_ORIENTATION_META) or 0) % 360
            except Exception:
                orientation_deg = 0

        ok, first_frame = cap.read()
        if not ok or first_frame is None or first_frame.size == 0:
            raise ValueError("video contains no decodable frames")

        fh, fw = first_frame.shape[:2]
        prop_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or fw)
        prop_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or fh)

        # If metadata specifies 90/270 rotation and decoded frame still matches unrotated prop_w x prop_h,
        # apply manual rotation so output orientation is preserved.
        needs_manual_rotation = False
        if orientation_deg in (90, 270) and (fw == prop_w and fh == prop_h) and not auto_ok:
            needs_manual_rotation = True
            first_frame = apply_orientation(first_frame, orientation_deg)
            fh, fw = first_frame.shape[:2]
        elif orientation_deg == 180 and not auto_ok:
            needs_manual_rotation = True

        if fw <= 0 or fh <= 0:
            raise ValueError("decoded video frame has invalid dimensions")
        if fw > max_width or fh > max_height or fw * fh > max_width * max_height:
            raise ValueError(f"video resolution {fw}x{fh} exceeds configured limit {max_width}x{max_height}")

        duration_sec = (frame_count / fps) if frame_count else None
        return VideoMetadata(
            width=fw,
            height=fh,
            fps=fps,
            frame_count=frame_count,
            duration_sec=duration_sec,
            orientation_deg=orientation_deg,
            codec=codec,
            needs_manual_rotation=needs_manual_rotation,
        )
    finally:
        cap.release()


def transcode_to_compatible_mp4(src_path: Path, dst_path: Path, *, preset: str = "veryfast") -> bool:
    """Transcode video using bundled ffmpeg when OpenCV cannot decode or for browser H.264 output."""
    try:
        import imageio_ffmpeg
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return False

    cmd = [
        ffmpeg_exe, "-y", "-i", str(src_path),
        "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-preset", preset, "-crf", "23", "-movflags", "+faststart",
        str(dst_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc.returncode == 0 and dst_path.exists() and dst_path.stat().st_size > 0


def validate_output_video(output_path: Path, expected_width: int, expected_height: int) -> int:
    """Reopen generated video and verify it decodes with expected dimensions."""
    if not output_path.exists() or output_path.stat().st_size == 0:
        raise ValueError("generated annotated video is missing or empty")
    check_cap = cv2.VideoCapture(str(output_path))
    try:
        if not check_cap.isOpened():
            raise ValueError("generated annotated video could not be opened for verification")
        ok, frame = check_cap.read()
        if not ok or frame is None:
            raise ValueError("generated annotated video contains no decodable frames")
        out_h, out_w = frame.shape[:2]
        if out_w != expected_width or out_h != expected_height:
            raise ValueError(
                f"annotated video dimensions {out_w}x{out_h} do not match expected {expected_width}x{expected_height}"
            )
        reported = int(check_cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        return max(1, reported)
    finally:
        check_cap.release()
