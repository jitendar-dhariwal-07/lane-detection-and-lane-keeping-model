"""Reproducible UFLDv2-style TuSimple baseline trainer."""
from __future__ import annotations
import argparse, json, random, time
from pathlib import Path
import numpy as np
import cv2
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader
from ml.datasets.row_anchor import ROW_ANCHORS, TuSimpleRowDataset
from ml.datasets.tusimple import load_annotations
from ml.evaluation.tusimple_eval import evaluate_dataset
from ml.evaluation.mask_eval import evaluate_masks
from ml.models.ufldv2 import UFLDv2ResNet18, save_checkpoint, load_checkpoint

def seed_everything(seed):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.benchmark=False; torch.backends.cudnn.deterministic=True

def _focal_anchor_loss(logits,target,num_grid):
    target=target.to(logits.device); valid=target<num_grid
    safe=target.masked_fill(~valid,0)
    scores=logits.softmax(1); log_scores=F.log_softmax(logits,1)*(1-scores).square()
    fused=torch.zeros_like(log_scores)
    for offset,weight in ((0,.9),(-1,.05),(1,.05)):
        bins=safe+offset
        ok=valid & (bins>=0) & (bins<num_grid)
        bins=bins.clamp(0,num_grid-1)
        fused.scatter_add_(1,bins.unsqueeze(1),ok.unsqueeze(1).to(fused.dtype)*weight)
    # The upstream soft focal target assigns the missing neighbor mass to the
    # boundary class for targets at either end of the grid.
    for edge in (0,num_grid-1):
        edge_mask=valid & (safe==edge)
        fused[:,edge:edge+1] += edge_mask.unsqueeze(1).to(fused.dtype)*.05
    focal=-(fused*log_scores).sum(1)[valid].mean() if valid.any() else logits.sum()*0
    grid=torch.arange(num_grid,device=logits.device,dtype=scores.dtype).view(1,-1,1,1)
    expected=(scores*grid).sum(1)
    mean=F.smooth_l1_loss(expected[valid],target[valid].to(expected.dtype)) if valid.any() else logits.sum()*0
    return focal,mean,valid

def loss_for(output, targets, col_targets=None, existence_weight=1.0, mean_weight=.05):
    """Upstream-style soft focal, existence, and expected-grid mean losses."""
    num_grid=output["loc_row"].shape[1]
    row_loc,row_mean,row_valid=_focal_anchor_loss(output["loc_row"],targets,num_grid)
    row_ext=F.cross_entropy(output["exist_row"].permute(0,2,3,1).reshape(-1,2),row_valid.long().reshape(-1))
    total=row_loc+existence_weight*row_ext+mean_weight*row_mean
    values={"row_location":float(row_loc.detach()),"row_mean":float(row_mean.detach()),"row_existence":float(row_ext.detach())}
    if col_targets is not None:
        col_loc,col_mean,col_valid=_focal_anchor_loss(output["loc_col"],col_targets,num_grid)
        col_ext=F.cross_entropy(output["exist_col"].permute(0,2,3,1).reshape(-1,2),col_valid.long().reshape(-1))
        total=total+col_loc+existence_weight*col_ext+mean_weight*col_mean
        values.update({"col_location":float(col_loc.detach()),"col_mean":float(col_mean.detach()),"col_existence":float(col_ext.detach())})
    return total,values

@torch.inference_mode()
def validate(model, loader, device, cfg, limit=0):
    model.eval(); totals=[]; gt=[]; pred=[]; h_samples_list=[]; datasets=[]; mask_counts={}; condition_counts={}
    for i,(images,targets,col_targets) in enumerate(loader):
        if limit and i>=limit: break
        images=images.to(device); out=model(images); loss,_=loss_for(out,targets,col_targets)
        totals.append(float(loss))
        probs=out["loc_row"].softmax(1); bins=torch.arange(cfg["num_grid"],device=device).view(1,-1,1,1)
        x=(probs*bins).sum(1).round().long().cpu().numpy()
        ex=(out["exist_row"].argmax(1)==1).cpu().numpy()
        for j in range(len(images)):
            ann=loader.dataset.rows[i*loader.batch_size+j]
            source_width, source_height = ann.image_width, ann.image_height
            labels=[]
            for lane in ann.lanes:
                labels.append(list(lane))
            guesses=[]
            for lane_i in range(cfg["num_lanes"]):
                rowxs=[]
                for y in ann.h_samples:
                    row=int(np.argmin(np.abs(np.asarray(ROW_ANCHORS)*source_height/cfg["input_height"]-y)))
                    rowxs.append(int(x[j,row,lane_i] * source_width // cfg["num_grid"]) if ex[j,row,lane_i] else -2)
                guesses.append(rowxs)
            gt.append(labels); pred.append(guesses)
            h_samples_list.append(ann.h_samples); datasets.append(ann.source_dataset)
            gt_mask=np.zeros((source_height,source_width),np.uint8); pred_mask=np.zeros_like(gt_mask)
            for lane in labels:
                pts=np.asarray([(x,y) for x,y in zip(lane,ann.h_samples) if x>=0],np.int32)
                if len(pts)>1: cv2.polylines(gt_mask,[pts],False,1,thickness=8)
            for lane in guesses:
                pts=np.asarray([(x,y) for x,y in zip(lane,ann.h_samples) if x>=0],np.int32)
                if len(pts)>1: cv2.polylines(pred_mask,[pts],False,1,thickness=8)
            m=evaluate_masks(gt_mask,pred_mask,tolerance_px=3).to_dict()
            for counts in [mask_counts.setdefault(ann.source_dataset, _empty_mask_counts()),
                           *(condition_counts.setdefault(tag, _empty_mask_counts()) for tag in ann.condition_tags)]:
                counts["images"]+=1
                counts["iou_intersection"]+=int((gt_mask.astype(bool)&pred_mask.astype(bool)).sum())
                counts["iou_union"]+=int((gt_mask.astype(bool)|pred_mask.astype(bool)).sum())
                for k,source in (("fp","false_positives"),("fn","false_negatives"),("pred","predicted_pixels"),("gt","ground_truth_pixels"),("tp","true_positives")):
                    counts[k]+=m[source]
    official_indices=[i for i,source in enumerate(datasets) if source == "TuSimple"]
    score=(evaluate_dataset([gt[i] for i in official_indices], [pred[i] for i in official_indices],
                            h_samples=[h_samples_list[i] for i in official_indices])
           if official_indices else None)
    def summarize_masks(counts):
        precision=counts["tp"]/counts["pred"] if counts["pred"] else (1.0 if not counts["gt"] else 0.0)
        recall=counts["tp"]/counts["gt"] if counts["gt"] else (1.0 if not counts["pred"] else 0.0)
        f1=2*precision*recall/(precision+recall) if precision+recall else 0.0
        return {"images": counts["images"], "precision":precision,"recall":recall,"f1":f1,
            "iou":counts["iou_intersection"]/counts["iou_union"] if counts["iou_union"] else 1.0,
            "false_positives":counts["fp"],"false_negatives":counts["fn"],"tolerance_px":3}
    masks={dataset:summarize_masks(counts) for dataset, counts in mask_counts.items()}
    by_condition={condition:summarize_masks(counts) for condition, counts in condition_counts.items()}
    return {"loss":float(np.mean(totals)) if totals else None,
            "tusimple_official":score,"supplementary_mask_by_dataset":masks,
            "supplementary_mask_by_condition":by_condition}


def _empty_mask_counts():
    return {"images":0,"fp":0,"fn":0,"pred":0,"gt":0,"tp":0,
            "iou_intersection":0,"iou_union":0}

def main():
    p=argparse.ArgumentParser(); p.add_argument("--root",required=True); p.add_argument("--train-manifest",required=True); p.add_argument("--val-manifest",required=True)
    p.add_argument("--config",default="configs/week2_tusimple.json"); p.add_argument("--output-dir",required=True)
    p.add_argument("--init-checkpoint", help="Initialize from a compatible baseline checkpoint")
    a=p.parse_args(); cfg=json.loads(Path(a.config).read_text(encoding="utf-8")); seed_everything(cfg["seed"])
    device=torch.device(("cuda" if torch.cuda.is_available() else "cpu") if cfg["device"]=="auto" else cfg["device"])
    if device.type=="cuda":
        try:
            probe=torch.randn(32,32,device=device); _=probe@probe
        except Exception as exc: raise RuntimeError("CUDA detected but compute probe failed; rerun with device=cpu") from exc
    train=TuSimpleRowDataset(a.root,a.train_manifest,width=cfg["input_width"],height=cfg["input_height"],num_grid=cfg["num_grid"],augment=True)
    val=TuSimpleRowDataset(a.root,a.val_manifest,width=cfg["input_width"],height=cfg["input_height"],num_grid=cfg["num_grid"])
    cfg["training_datasets"] = sorted({row.source_dataset for row in train.rows})
    cfg["validation_datasets"] = sorted({row.source_dataset for row in val.rows})
    train_loader=DataLoader(train,batch_size=cfg["batch_size"],shuffle=True,num_workers=cfg["workers"],generator=torch.Generator().manual_seed(cfg["seed"]),pin_memory=device.type=="cuda")
    val_loader=DataLoader(val,batch_size=cfg["batch_size"],shuffle=False,num_workers=cfg["workers"])
    out=Path(a.output_dir)
    if (out/"best.pt").exists() or (out/"last.pt").exists() or (out/"training.jsonl").exists():
        raise ValueError("Output directory already contains a training run; choose a new directory")
    def split_key(row):
        return (row.source_dataset, row.sequence_id or str(Path(row.raw_file).parent))
    if {split_key(row) for row in train.rows} & {split_key(row) for row in val.rows}:
        raise ValueError("Training and validation sequences overlap")
    if a.init_checkpoint:
        model, checkpoint=load_checkpoint(a.init_checkpoint, device=device)
        for key in ("num_row","num_col","num_grid","num_lanes","input_height","input_width"):
            if checkpoint["config"][key] != cfg[key]:
                raise ValueError("Checkpoint architecture mismatch: "+key)
        cfg["initial_checkpoint"] = str(a.init_checkpoint)
    else:
        model=UFLDv2ResNet18(**{k:cfg[k] for k in ("num_row","num_col","num_grid","num_lanes","input_height","input_width","pretrained_backbone")}).to(device)
    optimizer=torch.optim.SGD(model.parameters(),lr=cfg["learning_rate"],momentum=.9,weight_decay=cfg["weight_decay"])
    amp=torch.amp.GradScaler("cuda",enabled=bool(cfg["amp"] and device.type=="cuda"))
    out=Path(a.output_dir); out.mkdir(parents=True,exist_ok=True); (out/"config.json").write_text(json.dumps(cfg,indent=2)+"\n")
    best=float("inf"); log=out/"training.jsonl"
    for epoch in range(1,cfg["epochs"]+1):
        model.train(); epoch_losses=[]; t=time.time()
        for images,targets,col_targets in train_loader:
            images=images.to(device); optimizer.zero_grad(set_to_none=True)
            try:
                with torch.autocast(device_type=device.type,enabled=amp.is_enabled()): loss,_=loss_for(model(images),targets,col_targets,cfg["existence_loss_weight"],cfg["mean_loss_weight"])
                amp.scale(loss).backward(); amp.step(optimizer); amp.update(); epoch_losses.append(float(loss.detach()))
            except torch.cuda.OutOfMemoryError as exc:
                optimizer.zero_grad(set_to_none=True); torch.cuda.empty_cache()
                raise RuntimeError("CUDA OOM; reduce batch_size in config (current batch has been kept out of checkpoints)") from exc
        val_metrics=validate(model,val_loader,device,cfg,cfg["validation_limit"])
        record={"epoch":epoch,"train_loss":float(np.mean(epoch_losses)),"val":val_metrics,"seconds":time.time()-t,"device":str(device)}
        with log.open("a",encoding="utf-8") as f: f.write(json.dumps(record)+"\n")
        save_checkpoint(out/"last.pt",model,config=cfg,epoch=epoch,metrics=record,optimizer=optimizer)
        if val_metrics["loss"] is not None and val_metrics["loss"]<best:
            best=val_metrics["loss"]; save_checkpoint(out/"best.pt",model,config=cfg,epoch=epoch,metrics=record)
        print(json.dumps(record),flush=True)

if __name__=="__main__": main()
