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
from ml.models.ufldv2 import UFLDv2ResNet18, save_checkpoint

def seed_everything(seed):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.benchmark=False; torch.backends.cudnn.deterministic=True

def loss_for(output, targets, weight=.2):
    # Each lane/row is an independent grid classification; absent points train
    # the corresponding existence head and are excluded from location loss.
    target=targets.to(output["loc_row"].device)
    valid=target < output["loc_row"].shape[1]
    logits=output["loc_row"].permute(0,2,3,1)
    safe_target=target.masked_fill(~valid,0)
    loc=F.cross_entropy(logits.reshape(-1,logits.shape[-1]),safe_target.reshape(-1),reduction="none")
    loc=(loc.reshape_as(target)*valid).sum()/valid.sum().clamp_min(1)
    exists=F.cross_entropy(output["exist_row"].permute(0,2,3,1).reshape(-1,2),valid.long().reshape(-1))
    return loc+weight*exists, {"location":float(loc.detach()),"existence":float(exists.detach())}

@torch.inference_mode()
def validate(model, loader, device, cfg, limit=0):
    model.eval(); totals=[]; gt=[]; pred=[]; mask_counts={"fp":0,"fn":0,"pred":0,"gt":0,"tp":0}
    for i,(images,targets) in enumerate(loader):
        if limit and i>=limit: break
        images=images.to(device); out=model(images); loss,_=loss_for(out,targets)
        totals.append(float(loss))
        probs=out["loc_row"].softmax(1); bins=torch.arange(cfg["num_grid"],device=device).view(1,-1,1,1)
        x=(probs*bins).sum(1).round().long().cpu().numpy()*1280//cfg["num_grid"]
        ex=(out["exist_row"].argmax(1)==1).cpu().numpy()
        for j in range(len(images)):
            ann=loader.dataset.rows[i*loader.batch_size+j]
            labels=[]
            for lane in ann.lanes:
                labels.append(list(lane))
            guesses=[]
            for lane_i in range(cfg["num_lanes"]):
                rowxs=[]
                for y in ann.h_samples:
                    row=int(np.argmin(np.abs(np.asarray(ROW_ANCHORS)*720/288-y)))
                    rowxs.append(int(x[j,row,lane_i]) if ex[j,row,lane_i] else -2)
                guesses.append(rowxs)
            gt.append(labels); pred.append(guesses)
            gt_mask=np.zeros((720,1280),np.uint8); pred_mask=np.zeros_like(gt_mask)
            for lane in labels:
                pts=np.asarray([(x,y) for x,y in zip(lane,ann.h_samples) if x>=0],np.int32)
                if len(pts)>1: cv2.polylines(gt_mask,[pts],False,1,thickness=8)
            for lane in guesses:
                pts=np.asarray([(x,y) for x,y in zip(lane,ann.h_samples) if x>=0],np.int32)
                if len(pts)>1: cv2.polylines(pred_mask,[pts],False,1,thickness=8)
            m=evaluate_masks(gt_mask,pred_mask,tolerance_px=3).to_dict()
            for k,source in (("fp","false_positives"),("fn","false_negatives"),("pred","predicted_pixels"),("gt","ground_truth_pixels"),("tp","true_positives")):
                mask_counts[k]+=m[source]
    score=evaluate_dataset(gt,pred) if gt else {"accuracy":0,"false_positives":0,"false_negatives":0,"images":0}
    precision=mask_counts["tp"]/mask_counts["pred"] if mask_counts["pred"] else (1.0 if not mask_counts["gt"] else 0.0)
    recall=mask_counts["tp"]/mask_counts["gt"] if mask_counts["gt"] else (1.0 if not mask_counts["pred"] else 0.0)
    f1=2*precision*recall/(precision+recall) if precision+recall else 0.0
    return {"loss":float(np.mean(totals)) if totals else None,"tusimple_official":score,
            "supplementary_mask":{"precision":precision,"recall":recall,"f1":f1,
                "false_positives":mask_counts["fp"],"false_negatives":mask_counts["fn"],"tolerance_px":3}}

def main():
    p=argparse.ArgumentParser(); p.add_argument("--root",required=True); p.add_argument("--train-manifest",required=True); p.add_argument("--val-manifest",required=True)
    p.add_argument("--config",default="configs/week2_tusimple.json"); p.add_argument("--output-dir",required=True)
    a=p.parse_args(); cfg=json.loads(Path(a.config).read_text(encoding="utf-8")); seed_everything(cfg["seed"])
    device=torch.device(("cuda" if torch.cuda.is_available() else "cpu") if cfg["device"]=="auto" else cfg["device"])
    if device.type=="cuda":
        try:
            probe=torch.randn(32,32,device=device); _=probe@probe
        except Exception as exc: raise RuntimeError("CUDA detected but compute probe failed; rerun with device=cpu") from exc
    train=TuSimpleRowDataset(a.root,a.train_manifest,width=cfg["input_width"],height=cfg["input_height"],num_grid=cfg["num_grid"],augment=True)
    val=TuSimpleRowDataset(a.root,a.val_manifest,width=cfg["input_width"],height=cfg["input_height"],num_grid=cfg["num_grid"])
    train_loader=DataLoader(train,batch_size=cfg["batch_size"],shuffle=True,num_workers=cfg["workers"],generator=torch.Generator().manual_seed(cfg["seed"]),pin_memory=device.type=="cuda")
    val_loader=DataLoader(val,batch_size=cfg["batch_size"],shuffle=False,num_workers=cfg["workers"])
    model=UFLDv2ResNet18(**{k:cfg[k] for k in ("num_row","num_col","num_grid","num_lanes","input_height","input_width","pretrained_backbone")}).to(device)
    optimizer=torch.optim.SGD(model.parameters(),lr=cfg["learning_rate"],momentum=.9,weight_decay=cfg["weight_decay"])
    amp=torch.amp.GradScaler("cuda",enabled=bool(cfg["amp"] and device.type=="cuda"))
    out=Path(a.output_dir); out.mkdir(parents=True,exist_ok=True); (out/"config.json").write_text(json.dumps(cfg,indent=2)+"\n")
    best=float("inf"); log=out/"training.jsonl"
    for epoch in range(1,cfg["epochs"]+1):
        model.train(); epoch_losses=[]; t=time.time()
        for images,targets in train_loader:
            images=images.to(device); optimizer.zero_grad(set_to_none=True)
            try:
                with torch.autocast(device_type=device.type,enabled=amp.is_enabled()): loss,_=loss_for(model(images),targets,cfg["existence_loss_weight"])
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
