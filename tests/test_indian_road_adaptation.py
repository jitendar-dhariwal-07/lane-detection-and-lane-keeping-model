import pytest

from ml.datasets.indian_roads import parse_indian_annotation
from ml.evaluation.road_context import evaluate_by_context


def annotation(**overrides):
    row = {"raw_file": "scene/frame.jpg", "lanes": [[10, 20, -2], [90, 80, 70]],
           "h_samples": [10, 20, 30], "road_type": "urban",
           "infrastructure": "intersection", "lane_visibility": "partial",
           "source_dataset": "IDD"}
    row.update(overrides)
    return row


def test_indian_annotation_defaults_unknown_context_and_retains_source():
    ex = parse_indian_annotation({k: v for k, v in annotation().items()
                                  if k not in {"road_type", "infrastructure", "lane_visibility"}})
    assert (ex.road_type, ex.infrastructure, ex.lane_visibility) == ("unknown",) * 3
    assert ex.source_dataset == "IDD"


@pytest.mark.parametrize("field,value", [("road_type", "mountain"),
                                          ("infrastructure", "flyover_unknown"),
                                          ("lane_visibility", "maybe")])
def test_indian_annotation_rejects_unsupported_context(field, value):
    with pytest.raises(ValueError, match=field):
        parse_indian_annotation(annotation(**{field: value}))


def test_context_evaluation_reports_slices_and_keeps_protocol_explicit():
    ex = parse_indian_annotation(annotation())
    result = evaluate_by_context([ex], [ex.lanes.lanes])
    assert result["overall"]["images"] == 1
    assert result["by_context"][0]["metrics"]["accuracy"] == 1
    assert "TuSimple" in result["protocol"]


def test_context_evaluation_requires_aligned_examples_and_predictions():
    with pytest.raises(ValueError, match="equal length"):
        evaluate_by_context([parse_indian_annotation(annotation())], [])
