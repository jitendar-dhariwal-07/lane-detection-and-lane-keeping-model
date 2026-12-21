"""TuSimple JSONL to UFLDv2 row-anchor samples."""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np
import torch
from torch.utils.data import Dataset

from ml.datasets.tusimple import parse_annotation, resolve_image

ROW_ANCHORS = tuple(range(64, 288, 4))  # official UFLDv2 TuSimple anchors (288 px canvas)
COL_ANCHORS = tuple(np.linspace(0, 1279, 41).round().astype(int))


def annotation_to_targets(example, *, width=800, height=288, num_grid=100, num_lanes=4):
    """Produce (row-anchor, lane) x-bin targets; bin `num_grid` means absent."""
    target = np.full((len(ROW_ANCHORS), num_lanes), num_grid, dtype=np.int64)
    scale_x, scale_y = width / example.image_width, height / example.image_height
    ys = np.asarray(example.h_samples, dtype=np.float32) * scale_y
    for lane_i, lane in enumerate(example.lanes[:num_lanes]):
        valid = np.asarray(lane) >= 0
        if valid.sum() == 0:
            continue
        xs = np.asarray(lane, dtype=np.float32)[valid] * scale_x
        lane_ys = ys[valid]
        keep = (ROW_ANCHORS[0] <= lane_ys) & (lane_ys <= ROW_ANCHORS[-1])
        if keep.sum() == 1:
            vals = np.repeat(xs[keep], len(ROW_ANCHORS))
        elif keep.sum() > 1:
            vals = np.interp(ROW_ANCHORS, lane_ys[keep], xs[keep], left=np.nan, right=np.nan)
        else:
            continue
        for row_i, x in enumerate(vals):
            if np.isfinite(x) and 0 <= x < width:
                target[row_i, lane_i] = min(num_grid-1, int(x / width * num_grid))
    return target


def annotation_to_col_targets(example, *, height=288, num_grid=100, num_lanes=4):
    """Convert TuSimple lane samples into UFLDv2 horizontal-anchor y bins."""
    target=np.full((len(COL_ANCHORS),num_lanes),num_grid,dtype=np.int64)
    col_anchors=np.linspace(0,example.image_width-1,len(COL_ANCHORS)).round().astype(int)
    for lane_i,lane in enumerate(example.lanes[:num_lanes]):
        pairs=sorted((x,y) for x,y in zip(lane,example.h_samples) if x>=0)
        if len(pairs)<2: continue
        xs=np.asarray([p[0] for p in pairs],np.float32)
        ys=np.asarray([p[1] for p in pairs],np.float32)
        unique,indices=np.unique(xs,return_index=True); ys=ys[indices]
        if len(unique)<2: continue
        vals=np.interp(col_anchors,unique,ys,left=np.nan,right=np.nan)*height/example.image_height
        for col_i,y in enumerate(vals):
            if np.isfinite(y) and 0<=y<height:
                target[col_i,lane_i]=min(num_grid-1,int(y/height*num_grid))
    return target


class TuSimpleRowDataset(Dataset):
    def __init__(self, root, manifest, *, width=800, height=288, num_grid=100, augment=False):
        self.root, self.width, self.height = Path(root), width, height
        self.num_grid, self.augment = num_grid, augment
        self.rows = []
        with Path(manifest).open(encoding="utf-8") as f:
            for line in f:
                row = json.loads(line)
                self.rows.append(parse_annotation(row, manifest))

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, idx):
        ex = self.rows[idx]
        image = cv2.imread(str(resolve_image(self.root, ex)))
        if image is None:
            raise FileNotFoundError(resolve_image(self.root, ex))
        if image.shape[1] != ex.image_width or image.shape[0] != ex.image_height:
            raise ValueError(f"annotation dimensions {ex.image_width}x{ex.image_height} do not match image "
                             f"dimensions {image.shape[1]}x{image.shape[0]}: {ex.raw_file}")
        image = cv2.cvtColor(cv2.resize(image, (self.width, self.height)), cv2.COLOR_BGR2RGB)
        target = annotation_to_targets(ex, width=self.width, height=self.height, num_grid=self.num_grid)
        col_target = annotation_to_col_targets(ex,height=self.height,num_grid=self.num_grid)
        if self.augment and np.random.random() < 0.5:
            image = image[:, ::-1].copy()
            present = target != self.num_grid
            target = np.where(present, self.num_grid - 1 - target, target)[:, ::-1].copy()
            col_target=col_target[::-1,::-1].copy()
        # Official ImageNet normalization used by UFLDv2 training transforms.
        image = image.astype(np.float32) / 255.0
        image = (image - np.array([0.485,0.456,0.406],np.float32)) / np.array([0.229,0.224,0.225],np.float32)
        return torch.from_numpy(image.transpose(2,0,1).copy()), torch.from_numpy(target), torch.from_numpy(col_target)
