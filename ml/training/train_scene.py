"""Train an auxiliary IDD semantic-scene model. It does not predict lanes."""
import argparse
import json
from pathlib import Path
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader
from torchvision.models.segmentation import fcn_resnet50
from ml.datasets.idd_scene import IDDSceneDataset, load_id_mapping


@torch.inference_mode()
def evaluate(model, loader, device, classes):
    model.eval()
    confusion = torch.zeros(classes, classes, dtype=torch.int64)
    for image, target in loader:
        pred = model(image.to(device))["out"].argmax(1).cpu()
        valid = target != 255
        counts = torch.bincount((target[valid] * classes + pred[valid]), minlength=classes*classes)
        confusion += counts.reshape(classes, classes)
    intersection = confusion.diag().float()
    union = confusion.sum(0) + confusion.sum(1) - intersection
    iou = intersection[union > 0] / union[union > 0]
    return {"mean_iou": float(iou.mean()) if len(iou) else None, "confusion": confusion.tolist()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--images", required=True)
    p.add_argument("--masks", required=True)
    p.add_argument("--mask-suffix", required=True)
    p.add_argument("--mapping", required=True, help="JSON raw ID to contiguous training class ID")
    p.add_argument("--output", required=True)
    p.add_argument("--epochs", type=int, default=5)
    p.add_argument("--batch-size", type=int, default=1)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()
    mapping = load_id_mapping(args.mapping)
    classes = len(set(mapping.values()))
    torch.manual_seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    train = IDDSceneDataset(args.images, args.masks, "train", mapping, mask_suffix=args.mask_suffix)
    val = IDDSceneDataset(args.images, args.masks, "val", mapping, mask_suffix=args.mask_suffix)
    train_loader = DataLoader(train, batch_size=args.batch_size, shuffle=True,
                              generator=torch.Generator().manual_seed(args.seed))
    val_loader = DataLoader(val, batch_size=args.batch_size)
    model = fcn_resnet50(weights=None, weights_backbone=None, num_classes=classes).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.0001)
    out = Path(args.output)
    if out.exists() and any(out.iterdir()):
        raise ValueError("Choose an empty output directory")
    out.mkdir(parents=True, exist_ok=True)
    config = vars(args) | {"mapping_ids": mapping, "task": "semantic_scene", "classes": classes,
                           "train_skipped": len(train.skipped), "val_skipped": len(val.skipped)}
    (out/"config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    best = -1
    for epoch in range(1, args.epochs+1):
        model.train()
        losses = []
        for image, target in train_loader:
            if not (target != 255).any():
                continue
            optimizer.zero_grad(set_to_none=True)
            loss = F.cross_entropy(model(image.to(device))["out"], target.to(device), ignore_index=255)
            loss.backward()
            optimizer.step()
            losses.append(float(loss.detach()))
        metrics = evaluate(model, val_loader, device, classes)
        record = {"epoch": epoch, "loss": sum(losses)/len(losses) if losses else None, "validation": metrics}
        with (out/"training.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(record)+"\n")
        if metrics["mean_iou"] is not None and metrics["mean_iou"] > best:
            best = metrics["mean_iou"]
            torch.save({"model": model.state_dict(), "config": config, "metrics": record}, out/"best.pt")
        print(json.dumps(record), flush=True)


if __name__ == "__main__":
    main()
