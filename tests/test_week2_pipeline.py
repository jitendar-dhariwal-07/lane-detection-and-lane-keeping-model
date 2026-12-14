import json
import numpy as np
import pytest
import torch

from ml.datasets.tusimple import parse_annotation
from ml.datasets.row_anchor import ROW_ANCHORS, annotation_to_targets, annotation_to_col_targets
from ml.models.ufldv2 import UFLDv2ResNet18, save_checkpoint, load_checkpoint
from ml.inference.predictor import LanePredictor
from ml.training.train import loss_for
from ml.evaluation.tusimple_eval import evaluate_image, evaluate_dataset

def test_annotation_converts_to_anchor_grid():
    h=list(range(160,721,10)); x=[640]*len(h)
    ex=parse_annotation({"raw_file":"clips/1.jpg","lanes":[x],"h_samples":h})
    target=annotation_to_targets(ex)
    assert target.shape==(56,4)
    assert np.all(target[:,0] == 50)
    assert np.all(target[:,1:] == 100)

def test_annotation_converts_to_column_anchor_grid():
    h=list(range(160,721,10)); x=np.linspace(300,900,len(h)).round().astype(int).tolist()
    ex=parse_annotation({"raw_file":"clips/1.jpg","lanes":[x],"h_samples":h})
    target=annotation_to_col_targets(ex)
    assert target.shape==(41,4)
    assert np.any(target[:,0] < 100)

def test_model_forward_and_loss_shapes():
    model=UFLDv2ResNet18(pretrained_backbone=False)
    output=model(torch.zeros(1,3,288,800))
    assert output["loc_row"].shape==(1,100,56,4)
    assert output["exist_row"].shape==(1,2,56,4)
    loss,_=loss_for(output,torch.full((1,56,4),100),torch.full((1,41,4),100))
    assert torch.isfinite(loss)

def test_checkpoint_round_trip(tmp_path):
    config={"num_row":56,"num_col":41,"num_grid":100,"num_lanes":4,
            "input_height":288,"input_width":800,"pretrained_backbone":False}
    model=UFLDv2ResNet18(**config)
    path=tmp_path/"tiny.pt"
    save_checkpoint(path,model,config=config,epoch=1,metrics={"loss":1.})
    restored,payload=load_checkpoint(path)
    assert payload["epoch"]==1
    assert restored(torch.zeros(1,3,288,800))["loc_row"].shape==(1,100,56,4)

def test_inference_preprocess_shape():
    predictor=object.__new__(LanePredictor)
    predictor.device=torch.device("cpu")
    predictor.config={"input_width":800,"input_height":288}
    tensor,original=predictor.preprocess(np.zeros((360,640,3),dtype=np.uint8))
    assert tuple(tensor.shape)==(1,3,288,800)
    assert original==(640,360)

def test_official_evaluator_integration():
    lanes=[[100,120,140],[300,320,340]]
    metrics=evaluate_image(lanes,lanes,h_samples=[200,300,400])
    assert metrics.accuracy==1.0 and metrics.false_positives==0 and metrics.false_negatives==0

def test_official_dataset_runtime_sequence():
    lanes=[[[100,120,140]],[[100,120,140]]]
    score=evaluate_dataset(lanes,lanes,h_samples=[200,300,400],runtime_ms=[10,250])
    assert score["images"]==2
    assert score["accuracy"]==0.5
    assert score["false_negatives"]==0.5

def test_official_dataset_variable_row_anchors():
    gt=[[[100,120,140]],[[200,220]]]
    score=evaluate_dataset(gt,gt,h_samples=[[200,300,400],[240,360]])
    assert score["images"]==2 and score["accuracy"]==1.0
