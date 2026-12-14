"""Measured validation evaluation for an actual trained checkpoint."""
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cv2
import numpy as np
import torch
from ml.datasets.tusimple import load_annotations, resolve_image
from ml.evaluation.mask_eval import evaluate_masks
from ml.evaluation.tusimple_eval import evaluate_dataset
from ml.inference.predictor import LanePredictor

def to_tusimple_lanes(lanes,h_samples):
    output=[]
    for lane in lanes:
        valid=[(x,y) for x,y in lane if x>=0 and y>=0]
        if len(valid)<2: continue
        valid.sort(key=lambda p:p[1])
        ys=np.asarray([p[1] for p in valid],dtype=np.float32)
        xs=np.asarray([p[0] for p in valid],dtype=np.float32)
        row=[]
        for y in h_samples:
            if ys[0]<=y<=ys[-1]: row.append(int(np.interp(y,ys,xs)))
            else: row.append(-2)
        if sum(x>=0 for x in row)>=2: output.append(row)
    return output

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--manifest',required=True)
    p.add_argument('--checkpoint',required=True);p.add_argument('--output',required=True);p.add_argument('--device',default=None)
    p.add_argument('--threshold',type=float,default=.5);p.add_argument('--warmup',type=int,default=5)
    a=p.parse_args(); predictor=LanePredictor(a.checkpoint,a.device,a.threshold)
    examples=load_annotations([a.manifest]);
    if not examples: raise SystemExit('validation manifest is empty')
    warm=cv2.imread(str(resolve_image(a.root,examples[0])))
    if warm is None: raise FileNotFoundError(resolve_image(a.root,examples[0]))
    for _ in range(a.warmup): predictor.predict(warm)
    gt=[];pred=[];times=[];totals={'fp':0,'fn':0,'pred':0,'gt':0,'tp':0}
    for i,ex in enumerate(examples,1):
        path=resolve_image(a.root,ex); image=cv2.imread(str(path))
        if image is None: raise FileNotFoundError(path)
        lanes,elapsed=predictor.predict(image); prediction=to_tusimple_lanes(lanes,ex.h_samples)
        gt.append(ex.lanes);pred.append(prediction);times.append(elapsed)
        gm=np.zeros((720,1280),np.uint8);pm=np.zeros_like(gm)
        for lane in ex.lanes:
            pts=np.asarray([(x,y) for x,y in zip(lane,ex.h_samples) if x>=0],np.int32)
            if len(pts)>1:cv2.polylines(gm,[pts],False,1,thickness=8)
        for lane in prediction:
            pts=np.asarray([(x,y) for x,y in zip(lane,ex.h_samples) if x>=0],np.int32)
            if len(pts)>1:cv2.polylines(pm,[pts],False,1,thickness=8)
        m=evaluate_masks(gm,pm,tolerance_px=3)
        for k,v in [('fp',m.false_positives),('fn',m.false_negatives),('pred',m.predicted_pixels),('gt',m.ground_truth_pixels),('tp',m.true_positives)]:totals[k]+=v
        if i%50==0: print(f'evaluated {i}/{len(examples)}',flush=True)
    official=evaluate_dataset(gt,pred,h_samples=[ex.h_samples for ex in examples],runtime_ms=times)
    precision=totals['tp']/totals['pred'] if totals['pred'] else 0.0
    recall=totals['tp']/totals['gt'] if totals['gt'] else 0.0
    result={'checkpoint':str(Path(a.checkpoint).resolve()),'manifest':str(Path(a.manifest).resolve()),
        'images':len(examples),'threshold':a.threshold,'runtime_protocol':'per-image model forward; CUDA synchronized; warmup excluded; official timeout 200 ms',
        'inference_ms_mean':float(np.mean(times)),'inference_ms_median':float(np.median(times)),
        'inference_fps_mean_latency':float(1000/np.mean(times)) if np.mean(times)>0 else None,
        'tusimple_official':official,'supplementary_mask':{'precision':precision,'recall':recall,
        'f1':2*precision*recall/(precision+recall) if precision+recall else 0.0,
        'false_positives':totals['fp'],'false_negatives':totals['fn'],'tolerance_px':3}}
    Path(a.output).parent.mkdir(parents=True,exist_ok=True);Path(a.output).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
