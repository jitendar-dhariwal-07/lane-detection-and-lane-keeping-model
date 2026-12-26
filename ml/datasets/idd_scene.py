"""IDD semantic scene masks. These masks never become lane polylines."""
from pathlib import Path
import json

import cv2
import numpy as np
import torch
from torch.utils.data import Dataset


class IDDSceneDataset(Dataset):
    """Read an official split with matching indexed semantic masks.

    The caller supplies the mask suffix and the verified raw-ID to class-ID
    mapping for the specific IDD release. Unmapped IDs are ignored.
    """
    def __init__(self, image_root, mask_root, split, mapping, *, mask_suffix, size=(480, 270)):
        if split not in ("train", "val", "test"):
            raise ValueError("split must be train, val or test")
        if not mapping or set(mapping.values()) != set(range(len(set(mapping.values())))):
            raise ValueError("mapping must use contiguous class IDs starting at zero")
        if any(not 0 <= int(k) <= 255 for k in mapping):
            raise ValueError("raw mask IDs must be in 0..255")
        self.size = size
        self.lookup = np.full(256, 255, dtype=np.uint8)
        for raw, target in mapping.items():
            self.lookup[int(raw)] = target
        self.samples, self.skipped = [], []
        images = Path(image_root) / split
        masks = Path(mask_root) / split
        for image in sorted(images.rglob("*_leftImg8bit.png")):
            relative = image.relative_to(images)
            mask = masks / relative.with_name(relative.name.replace("_leftImg8bit.png", mask_suffix))
            if mask.is_file():
                self.samples.append((image, mask))
            else:
                self.skipped.append(str(relative))
        if not self.samples:
            raise ValueError("no matching IDD image/mask pairs for " + split)

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, index):
        image_path, mask_path = self.samples[index]
        image = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
        mask = cv2.imread(str(mask_path), cv2.IMREAD_UNCHANGED)
        if image is None or mask is None or mask.ndim != 2 or mask.dtype != np.uint8:
            raise ValueError("expected an image and an 8-bit indexed mask: " + str(mask_path))
        if image.shape[:2] != mask.shape:
            raise ValueError("image/mask dimensions differ: " + str(image_path))
        image = cv2.cvtColor(cv2.resize(image, self.size), cv2.COLOR_BGR2RGB)
        mask = self.lookup[cv2.resize(mask, self.size, interpolation=cv2.INTER_NEAREST)]
        image = image.astype(np.float32) / 255
        image = (image - np.array([.485,.456,.406], np.float32)) / np.array([.229,.224,.225], np.float32)
        return torch.from_numpy(image.transpose(2,0,1).copy()), torch.from_numpy(mask.astype(np.int64))


def load_id_mapping(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {int(key): int(value) for key, value in data.items()}
