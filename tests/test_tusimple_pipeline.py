import json

import cv2
import numpy as np
import pytest

from ml.datasets.tusimple import (
    TuSimpleExample, create_split_manifests, draw_ground_truth, load_annotations,
    load_image, parse_annotation,
)


def example(i):
    return TuSimpleExample(f"clips/{i}/20.jpg", ((10, 20, -2),), (5, 15, 25), "labels.json")


def test_load_annotation_and_validate(tmp_path):
    path = tmp_path / "labels.jsonl"
    path.write_text(json.dumps({"raw_file": "clips/a.jpg", "lanes": [[1, 2]], "h_samples": [3, 4]}) + "\n")
    rows = load_annotations([path])
    assert rows[0].raw_file == "clips/a.jpg"
    assert rows[0].lanes == ((1, 2),)
    sized = parse_annotation({"raw_file": "x.jpg", "lanes": [], "h_samples": [],
                              "image_width": 64, "image_height": 48,
                              "source_dataset": "reviewed-indian"})
    assert (sized.image_width, sized.image_height, sized.source_dataset) == (64, 48, "reviewed-indian")
    with pytest.raises(ValueError, match="one x coordinate"):
        parse_annotation({"raw_file": "x", "lanes": [[1]], "h_samples": [2, 3]})


def test_image_resize_and_overlay(tmp_path):
    (tmp_path / "clips").mkdir()
    img = np.zeros((20, 40, 3), np.uint8)
    assert cv2.imwrite(str(tmp_path / "clips/a.jpg"), img)
    ex = parse_annotation({"raw_file": "clips/a.jpg", "lanes": [[5, 10, -2]], "h_samples": [2, 10, 18]})
    resized = load_image(tmp_path, ex, (20, 10))
    overlay = draw_ground_truth(resized, ex, (40, 20))
    assert resized.shape == (10, 20, 3)
    assert np.count_nonzero(overlay) > 0


def test_split_manifests_are_deterministic_and_disjoint(tmp_path):
    rows = [example(i) for i in range(20)]
    # Add a second row from one clip; group integrity is required.
    rows.append(TuSimpleExample("clips/0/19.jpg", ((10, 20, -2),), (5, 15, 25), "labels.json"))
    a = create_split_manifests(rows, tmp_path / "a", seed=7)
    b = create_split_manifests(rows, tmp_path / "b", seed=7)
    assert {k: p.read_bytes() for k, p in a.items()} == {k: p.read_bytes() for k, p in b.items()}
    splits = [set(line.split('"raw_file":"')[1].split('"')[0] for line in p.read_text().splitlines()) for p in a.values()]
    assert not (splits[0] & splits[1] or splits[0] & splits[2] or splits[1] & splits[2])
    assert sum(map(len, splits)) == 21
    clip_splits = [{row.rsplit("/", 1)[0] for row in split} for split in splits]
    assert not (clip_splits[0] & clip_splits[1] or clip_splits[0] & clip_splits[2] or clip_splits[1] & clip_splits[2])


def test_reject_image_path_escape():
    ex = TuSimpleExample("../outside.jpg", (), (), "labels.json")
    with pytest.raises(ValueError, match="escapes"):
        load_image("/tmp/dataset", ex)
