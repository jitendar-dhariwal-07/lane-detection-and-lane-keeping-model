"""Save actual model predictions for representative easy and hard val images."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cv2
from ml.datasets.tusimple import load_annotations,resolve_image
from ml.evaluation.tusimple_eval import evaluate_image
from ml.inference.predictor import LanePredictor
from scripts.evaluate_week2 import to_tusimple_lanes

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--manifest',required=True)
    p.add_argument('--checkpoint',required=True);p.add_argument('--output-dir',default='reports/week2/examples')
    p.add_argument('--threshold',type=float,default=.5);p.add_argument('--warmup',type=int,default=5);a=p.parse_args()
    predictor=LanePredictor(a.checkpoint,existence_threshold=a.threshold)
    examples=load_annotations([a.manifest]); top=[];bottom=[]
    warm=cv2.imread(str(resolve_image(a.root,examples[0])))
    if warm is None: raise FileNotFoundError(resolve_image(a.root,examples[0]))
    for _ in range(a.warmup): predictor.predict(warm)
    for i,ex in enumerate(examples):
        image=cv2.imread(str(resolve_image(a.root,ex)))
        if image is None: raise FileNotFoundError(resolve_image(a.root,ex))
        annotated,lanes,ms=predictor.annotate(image)
        pred=to_tusimple_lanes(lanes,ex.h_samples)
        score=evaluate_image(ex.lanes,pred,h_samples=ex.h_samples,runtime_ms=ms)
        item={'index':i,'raw_file':ex.raw_file,'accuracy':score.accuracy,'fp':score.false_positives,
              'fn':score.false_negatives,'runtime_ms':ms,'image':annotated}
        bottom.append(item);bottom=sorted(bottom,key=lambda z:(z['accuracy'],z['index']))[:3]
        top.append(item);top=sorted(top,key=lambda z:(-z['accuracy'],z['index']))[:3]
        if (i+1)%100==0: print(f'analyzed {i+1}/{len(examples)}',flush=True)
    out=Path(a.output_dir);out.mkdir(parents=True,exist_ok=True);records=[]
    selected=[('failure',x) for x in bottom]+[('strong',x) for x in top]
    for rank,(group,item) in enumerate(selected,1):
        name=f'{group}_{rank:02d}.jpg';path=out/name
        if not cv2.imwrite(str(path),item.pop('image')): raise OSError(path)
        item['file']=name;records.append(item)
    (out/'examples.json').write_text(json.dumps({'checkpoint':str(Path(a.checkpoint).resolve()),'threshold':a.threshold,'examples':records},indent=2)+'\n',encoding='utf-8')
    print(json.dumps({'output_dir':str(out.resolve()),'examples':records},indent=2))
if __name__=='__main__':main()
