"""UFLDv2-style row-anchor classifier, adapted from the MIT-licensed upstream.

Architecture source: https://github.com/cfzd/Ultra-Fast-Lane-Detection-v2
The upstream ResNet-18 parsing head uses a 1x1 512-to-8 feature projection and
an MLP producing row/column location and existence logits. Device placement is
left to the caller (upstream get_model hard-codes CUDA).
"""
from __future__ import annotations

import torch
from torch import nn
from torchvision.models import ResNet18_Weights, resnet18


class UFLDv2ResNet18(nn.Module):
    def __init__(self, *, num_row: int = 56, num_col: int = 41, num_grid: int = 100,
                 num_lanes: int = 4, input_height: int = 288, input_width: int = 800,
                 pretrained_backbone: bool = False):
        super().__init__()
        if input_height % 32 or input_width % 32:
            raise ValueError("input dimensions must be divisible by 32")
        self.num_row, self.num_col, self.num_grid, self.num_lanes = num_row, num_col, num_grid, num_lanes
        self.backbone = resnet18(weights=ResNet18_Weights.DEFAULT if pretrained_backbone else None)
        self.backbone.fc = nn.Identity()
        self.backbone.avgpool = nn.Identity()
        # Preserve the upstream final feature map before its average-pooling stage.
        self.backbone_features = nn.Sequential(self.backbone.conv1, self.backbone.bn1,
            self.backbone.relu, self.backbone.maxpool, self.backbone.layer1,
            self.backbone.layer2, self.backbone.layer3, self.backbone.layer4)
        flat = (input_height // 32) * (input_width // 32) * 8
        self.pool = nn.Conv2d(512, 8, kernel_size=1)
        self.cls = nn.Sequential(nn.Linear(flat, 2048), nn.ReLU(),
            nn.Linear(2048, num_grid*num_row*num_lanes + num_grid*num_col*num_lanes
                      + 2*num_row*num_lanes + 2*num_col*num_lanes))

    def forward(self, x: torch.Tensor) -> dict[str, torch.Tensor]:
        features = self.pool(self.backbone_features(x)).flatten(1)
        out = self.cls(features)
        a = self.num_grid*self.num_row*self.num_lanes
        b = self.num_grid*self.num_col*self.num_lanes
        c = 2*self.num_row*self.num_lanes
        return {"loc_row": out[:, :a].view(-1,self.num_grid,self.num_row,self.num_lanes),
                "loc_col": out[:, a:a+b].view(-1,self.num_grid,self.num_col,self.num_lanes),
                "exist_row": out[:, a+b:a+b+c].view(-1,2,self.num_row,self.num_lanes),
                "exist_col": out[:, a+b+c:].view(-1,2,self.num_col,self.num_lanes)}


def save_checkpoint(path, model, *, config, epoch: int, metrics: dict, optimizer=None):
    payload = {"model": model.state_dict(), "config": config, "epoch": epoch, "metrics": metrics}
    if optimizer is not None:
        payload["optimizer"] = optimizer.state_dict()
    torch.save(payload, path)


def load_checkpoint(path, *, device="cpu"):
    payload = torch.load(path, map_location=device, weights_only=False)
    cfg = payload["config"]
    model = UFLDv2ResNet18(**{k: cfg[k] for k in ("num_row", "num_col", "num_grid", "num_lanes", "input_height", "input_width", "pretrained_backbone")})
    model.load_state_dict(payload["model"])
    model.to(device).eval()
    return model, payload
