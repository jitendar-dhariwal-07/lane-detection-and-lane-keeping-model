"""Shared checkpoint-backed inference for images, video and later API callers."""
from __future__ import annotations

import time
import cv2
import numpy as np
import torch

from ml.datasets.row_anchor import ROW_ANCHORS
from ml.models.ufldv2 import load_checkpoint


class LanePredictor:
    def __init__(self, checkpoint, device=None, existence_threshold: float = 0.5):
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.model, self.metadata = load_checkpoint(checkpoint, device=self.device)
        self.config = self.metadata["config"]
        self.threshold = existence_threshold
        self._mean = torch.tensor([0.485, 0.456, 0.406], device=self.device, dtype=torch.float32).view(1, 3, 1, 1)
        self._std = torch.tensor([0.229, 0.224, 0.225], device=self.device, dtype=torch.float32).view(1, 3, 1, 1)
        self._bins = torch.arange(self.config["num_grid"], device=self.device, dtype=torch.float32).view(1, -1, 1, 1)

    def _preprocess_with_transform(self, image):
        if image is None or image.ndim != 3 or image.shape[2] != 3:
            raise ValueError("expected a non-empty BGR image")
        h, w = image.shape[:2]
        target_w = int(self.config["input_width"])
        target_h = int(self.config["input_height"])

        # Preserve aspect ratio via horizontal letterbox for portrait/square frames (< 1.2 ratio);
        # use direct resize for landscape frames to match TuSimple 16:9 training geometry.
        if (w / max(1, h)) < 1.2:
            scale = target_h / float(h)
            scaled_w = max(1, min(target_w, int(round(w * scale))))
            interp = cv2.INTER_AREA if (w > scaled_w or h > target_h) else cv2.INTER_LINEAR
            resized = cv2.resize(image, (scaled_w, target_h), interpolation=interp)
            canvas = np.full((target_h, target_w, 3), 114, dtype=np.uint8)
            pad_x = (target_w - scaled_w) // 2
            canvas[:, pad_x:pad_x + scaled_w] = resized
            scale_x = scaled_w / float(w)
            scale_y = target_h / float(h)
        else:
            interp = cv2.INTER_AREA if (w > target_w or h > target_h) else cv2.INTER_LINEAR
            canvas = cv2.resize(image, (target_w, target_h), interpolation=interp)
            pad_x = 0
            scale_x = target_w / float(w)
            scale_y = target_h / float(h)

        rgb = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
        tensor = torch.from_numpy(rgb).permute(2, 0, 1).unsqueeze(0)
        if self.device.type == "cuda":
            tensor = tensor.to(self.device, non_blocking=True)
        else:
            tensor = tensor.to(self.device)
        mean = getattr(self, "_mean", None)
        std = getattr(self, "_std", None)
        if mean is None or std is None:
            mean = torch.tensor([0.485, 0.456, 0.406], device=self.device, dtype=torch.float32).view(1, 3, 1, 1)
            std = torch.tensor([0.229, 0.224, 0.225], device=self.device, dtype=torch.float32).view(1, 3, 1, 1)
            self._mean, self._std = mean, std
        x = (tensor.float() / 255.0 - mean) / std
        return x, (w, h, scale_x, scale_y, pad_x)

    def preprocess(self, image):
        x, (w, h, _sx, _sy, _px) = self._preprocess_with_transform(image)
        return x, (w, h)

    @torch.inference_mode()
    def predict(self, image):
        lanes, _, elapsed = self.predict_with_confidence(image)
        return lanes, elapsed

    @torch.inference_mode()
    def predict_with_confidence(self, image):
        x, (orig_w, orig_h, scale_x, scale_y, pad_x) = self._preprocess_with_transform(image)
        start = time.perf_counter()
        try:
            out = self.model(x)
        except torch.cuda.OutOfMemoryError as exc:
            if self.device.type == "cuda":
                torch.cuda.empty_cache()
            raise RuntimeError("GPU out of memory during lane inference") from exc
        loc = out["loc_row"].softmax(1)
        bins_base = getattr(self, "_bins", None)
        if bins_base is None:
            bins_base = torch.arange(self.config["num_grid"], device=self.device, dtype=loc.dtype).view(1, -1, 1, 1)
            self._bins = bins_base
        bins = bins_base.to(dtype=loc.dtype)
        xs = (loc * bins).sum(1)[0].cpu().numpy() * self.config["input_width"] / self.config["num_grid"]
        existence = out["exist_row"].softmax(1)[0, 1].cpu().numpy()
        elapsed = (time.perf_counter() - start) * 1000.0

        exists = existence >= self.threshold
        lanes = []
        lane_confidence = []
        for lane_i in range(self.config["num_lanes"]):
            pts = []
            for row_i, y in enumerate(ROW_ANCHORS):
                if exists[row_i, lane_i]:
                    orig_x = int(round((xs[row_i, lane_i] - pad_x) / scale_x))
                    orig_y = int(round(y / scale_y))
                    orig_x = max(0, min(orig_w - 1, orig_x))
                    orig_y = max(0, min(orig_h - 1, orig_y))
                    pts.append([orig_x, orig_y])
                else:
                    pts.append([-2, -2])
            valid = [existence[row_i, lane_i] for row_i, (px, _) in enumerate(pts) if px >= 0]
            if len(valid) >= 2:
                lanes.append(pts)
                lane_confidence.append(float(np.mean(valid)))
        return lanes, lane_confidence, elapsed

    def annotate(self, image):
        lanes, ms = self.predict(image)
        out = image.copy()
        thickness = max(2, int(round(min(image.shape[:2]) / 180)))
        colors = ((0, 255, 0), (0, 200, 255), (255, 120, 0), (255, 0, 255))
        for i, lane in enumerate(lanes):
            pts = np.asarray([p for p in lane if p[0] >= 0], np.int32)
            if len(pts) > 1:
                cv2.polylines(out, [pts], False, colors[i % 4], thickness, cv2.LINE_AA)
        return out, lanes, ms


def infer_image(predictor, input_path, output_path):
    image = cv2.imread(str(input_path))
    if image is None:
        raise ValueError(f"cannot read input image: {input_path}")
    annotated, lanes, ms = predictor.annotate(image)
    if not cv2.imwrite(str(output_path), annotated):
        raise OSError(f"cannot write: {output_path}")
    return {"lanes": lanes, "inference_ms": ms, "fps": 1000 / ms if ms else None}


def infer_video(predictor, input_path, output_path):
    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        raise ValueError(f"cannot open input video: {input_path}")
    width, height = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    writer = cv2.VideoWriter(str(output_path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
    if not writer.isOpened():
        cap.release()
        raise OSError(f"cannot write video: {output_path}")
    elapsed = 0.0
    count = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            annotated, _, ms = predictor.annotate(frame)
            writer.write(annotated)
            elapsed += ms
            count += 1
    finally:
        cap.release()
        writer.release()
    if count == 0:
        raise ValueError("video contains no readable frames")
    return {
        "frames": count,
        "inference_ms_per_frame": elapsed / count,
        "inference_fps": 1000 * count / elapsed if elapsed else None,
    }
