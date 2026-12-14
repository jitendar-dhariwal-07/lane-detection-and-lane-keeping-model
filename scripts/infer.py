import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ml.inference.predictor import LanePredictor, infer_image, infer_video

def main():
    p=argparse.ArgumentParser(description="Run trained UFLDv2 checkpoint on an image or video")
    p.add_argument("--checkpoint",required=True); p.add_argument("--input",required=True); p.add_argument("--output",required=True)
    p.add_argument("--device",default=None); p.add_argument("--threshold",type=float,default=.5)
    a=p.parse_args(); predictor=LanePredictor(a.checkpoint,a.device,a.threshold)
    if a.input.lower().endswith((".mp4",".avi",".mov",".mkv",".webm")):
        result=infer_video(predictor,a.input,a.output)
    else: result=infer_image(predictor,a.input,a.output)
    print(json.dumps(result,indent=2))

if __name__=="__main__": main()
