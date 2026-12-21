import pytest
import json

from ml.datasets.indian_roads import (create_indian_split_manifests,
                                     parse_indian_annotation)
from ml.datasets.cvat_lanes import convert_cvat_xml
from ml.evaluation.road_context import evaluate_by_context


def annotation(**overrides):
    row = {"raw_file": "scene/frame.jpg", "lanes": [[10, 20, -2], [90, 80, 70]],
           "h_samples": [10, 20, 30], "road_type": "urban",
           "infrastructure": "intersection", "lane_visibility": "PARTIAL_LANES",
           "source_dataset": "IDD", "sequence_id": "scene", "condition_tags": ["NIGHT"]}
    row.update(overrides)
    return row


def test_indian_annotation_defaults_unknown_context_and_retains_source():
    ex = parse_indian_annotation({k: v for k, v in annotation().items()
                                  if k not in {"road_type", "infrastructure", "lane_visibility"}})
    assert (ex.road_type, ex.infrastructure, ex.lane_visibility) == ("unknown", "unknown", "UNAVAILABLE")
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
    assert result["by_condition"][0]["condition"] == "NIGHT"
    assert "TuSimple" in result["protocol"]


def test_context_evaluation_requires_aligned_examples_and_predictions():
    with pytest.raises(ValueError, match="equal length"):
        evaluate_by_context([parse_indian_annotation(annotation())], [])


def test_cvat_conversion_accepts_only_explicit_painted_marking_labels_and_sequence(tmp_path):
    source = tmp_path / "annotations.xml"
    source.write_text('''<annotations><image id="0" name="seq1/frame.jpg" width="40" height="32">
      <attribute name="sequence_id">drive-1</attribute>
      <polyline label="painted_lane_marking" points="30,8;32,24"/>
      <polyline label="painted_lane_marking" points="10,8;12,24"/>
      <polyline label="median" points="25,8;25,24"/>
    </image></annotations>''')
    output = tmp_path / "normalized.jsonl"
    assert convert_cvat_xml(source, output, source_dataset="custom-verified") == 1
    row = json.loads(output.read_text())
    ex = parse_indian_annotation(row)
    assert ex.lanes.lanes == ((-2, 10, 11, 12), (-2, 30, 31, 32))
    assert ex.sequence_id == "drive-1"


def test_sequence_splits_keep_all_frames_from_drive_together(tmp_path):
    examples = [parse_indian_annotation(annotation(
        raw_file=f"{seq}/frame-{i}.jpg", sequence_id=seq))
        for seq in ("a", "b", "c", "d", "e", "f", "g", "h", "i", "j")
        for i in range(2)]
    paths = create_indian_split_manifests(examples, tmp_path, seed=4)
    assert (tmp_path / "by_dataset" / "IDD" / "train.jsonl").is_file()
    manifest = json.loads((tmp_path / "split_manifest.json").read_text())
    assert sum(manifest["dataset_counts"][split].get("IDD", 0) for split in paths) == 20
    owners = {}
    for split, path in paths.items():
        for row in map(json.loads, path.read_text().splitlines()):
            seq = row["sequence_id"]
            assert seq not in owners or owners[seq] == split
            owners[seq] = split
    assert len(owners) == 10


def test_sequence_id_is_mandatory():
    row = annotation()
    del row["sequence_id"]
    with pytest.raises(ValueError, match="sequence_id"):
        parse_indian_annotation(row)


def test_tusimple_sequence_can_be_derived_from_clip_path():
    row = annotation(source_dataset="TuSimple")
    row.pop("sequence_id")
    ex = parse_indian_annotation(row)
    assert ex.sequence_id == "scene"
