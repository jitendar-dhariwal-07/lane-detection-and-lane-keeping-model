"""Create deterministic manifests from TuSimple's provided training labels."""
import argparse, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ml.datasets.tusimple import load_annotations, create_split_manifests, dataset_fingerprint

def main():
    p=argparse.ArgumentParser(); p.add_argument("--root",required=True); p.add_argument("--output",required=True)
    a=p.parse_args(); root=Path(a.root)
    labels=sorted(root.glob("**/label_data_*.json"))
    if not labels: raise SystemExit(f"No label_data_*.json under {root}; point --root at TuSimple train_set")
    examples=load_annotations(labels)
    out=create_split_manifests(examples,a.output,ratios=(.8,.1,.1),seed=42)
    summary={"label_files":[str(x) for x in labels],"examples":len(examples),
             "annotation_sha256":dataset_fingerprint(examples),
             "manifests":{k:str(v) for k,v in out.items()}}
    Path(a.output,"source_manifest.json").write_text(json.dumps(summary,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(summary,indent=2))
if __name__=="__main__": main()
