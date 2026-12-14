"""Shared checkpoint-backed inference for images, video and later API callers."""
from __future__ import annotations
import time
from pathlib import Path
import cv2
import numpy as np
import torch
import torch.nn.functional as F

from ml.datasets.row_anchor import ROW_ANCHORS
from ml.models.ufldv2 import load_checkpoint

class LanePredictor:
    def __init__(self, checkpoint, device=None, existence_threshold=.5):
        self.device = torch.device(device or ("cuda" if torch.cuda.is_available() else "cpu"))
        self.model, self.metadata = load_checkpoint(checkpoint, device=self.device)
        self.config = self.metadata["config"]
        self.threshold = existence_threshold

    def preprocess(self, image):
        h,w = image.shape[:2]
        rgb = cv2.cvtColor(cv2.resize(image,(self.config["input_width"],self.config["input_height"])),cv2.COLOR_BGR2RGB)
        x=rgb.astype(np.float32)/255
        x=(x-np.array([.485,.456,.406],np.float32))/np.array([.229,.224,.225],np.float32)
        return torch.from_numpy(x.transpose(2,0,1).copy()).unsqueeze(0).to(self.device), (w,h)

    @torch.inference_mode()
    def predict(self, image):
        lanes, _, elapsed = self.predict_with_confidence(image)
        return lanes, elapsed

    @torch.inference_mode()
    def predict_with_confidence(self, image):
        x, original = self.preprocess(image)
        if self.device.type == "cuda": torch.cuda.synchronize(self.device)
        start=time.perf_counter(); out=self.model(x)
        if self.device.type == "cuda": torch.cuda.synchronize(self.device)
        elapsed=(time.perf_counter()-start)*1000
        loc=out["loc_row"].softmax(1)
        bins=torch.arange(self.config["num_grid"],device=self.device,dtype=loc.dtype).view(1,-1,1,1)
        xs=(loc*bins).sum(1)[0].cpu().numpy()*self.config["input_width"]/self.config["num_grid"]
        existence=out["exist_row"].softmax(1)[0,1].cpu().numpy()
        exists=existence >= self.threshold
        lanes=[]
        lane_confidence=[]
        for lane_i in range(self.config["num_lanes"]):
            pts=[]
            for row_i,y in enumerate(ROW_ANCHORS):
                xval=xs[row_i,lane_i]
                pts.append([int(round(xval*original[0]/self.config["input_width"])),
                            int(round(y*original[1]/self.config["input_height"]))] if exists[row_i,lane_i] else [-2,-2])
            valid = [existence[row_i, lane_i] for row_i, (px, _) in enumerate(pts) if px >= 0]
            if len(valid)>=2:
                lanes.append(pts)
                lane_confidence.append(float(np.mean(valid)))
        return lanes, lane_confidence, elapsed

    def annotate(self, image):
        lanes,ms=self.predict(image); out=image.copy()
        colors=((0,255,0),(0,200,255),(255,120,0),(255,0,255))
        for i,lane in enumerate(lanes):
            pts=np.asarray([p for p in lane if p[0]>=0],np.int32)
            if len(pts)>1: cv2.polylines(out,[pts],False,colors[i%4],4,cv2.LINE_AA)
        return out,lanes,ms

def infer_image(predictor, input_path, output_path):
    image=cv2.imread(str(input_path))
    if image is None: raise ValueError(f"cannot read input image: {input_path}")
    annotated,lanes,ms=predictor.annotate(image)
    if not cv2.imwrite(str(output_path),annotated): raise OSError(f"cannot write: {output_path}")
    return {"lanes":lanes,"inference_ms":ms,"fps":1000/ms if ms else None}

def infer_video(predictor, input_path, output_path):
    cap=cv2.VideoCapture(str(input_path))
    if not cap.isOpened(): raise ValueError(f"cannot open input video: {input_path}")
    width,height=int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps=cap.get(cv2.CAP_PROP_FPS) or 30.0
    writer=cv2.VideoWriter(str(output_path),cv2.VideoWriter_fourcc(*"mp4v"),fps,(width,height))
    if not writer.isOpened(): cap.release(); raise OSError(f"cannot write video: {output_path}")
    elapsed=0.; count=0
    try:
        while True:
            ok,frame=cap.read()
            if not ok: break
            annotated,_,ms=predictor.annotate(frame); writer.write(annotated); elapsed+=ms; count+=1
    finally: cap.release(); writer.release()
    if count==0: raise ValueError("video contains no readable frames")
    return {"frames":count,"inference_ms_per_frame":elapsed/count,"inference_fps":1000*count/elapsed if elapsed else None}
