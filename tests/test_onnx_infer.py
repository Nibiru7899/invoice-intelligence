"""Torch-free ONNX inference helpers (src/extraction/onnx_infer.py). The model-backed test runs
only when models/onnx/ has been exported (`make export`) and onnxruntime is installed."""

from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from src.extraction.dataset import norm_box
from src.extraction.onnx_infer import (
    ImageSpec,
    first_subtoken_tags,
    normalize_box,
    pixel_values,
    shipped_variant,
    softmax,
    token_boxes,
)

MODEL_DIR = Path("models/onnx")
SRC = Path("src/extraction/onnx_infer.py")


def test_normalize_box_scales_to_1000_and_clips() -> None:
    assert normalize_box([0, 0, 500, 250], 1000, 500) == [0, 0, 500, 500]
    assert normalize_box([-5, 10, 1200, 510], 1000, 500) == [0, 20, 1000, 1000]
    assert normalize_box([1, 1, 3, 3], 3, 3) == [333, 333, 1000, 1000]


def test_normalize_box_matches_training_norm_box() -> None:
    box = (12.4, 77.6, 301.2, 99.9)
    assert normalize_box(box, 640, 1280) == norm_box(box, 640, 1280)


def test_pixel_values_shape_dtype_and_range() -> None:
    img = Image.new("RGB", (37, 91), (255, 0, 128))
    x = pixel_values(img)
    assert x.shape == (1, 3, 224, 224) and x.dtype == np.float32
    # (v/255 - 0.5)/0.5: 255 -> 1.0, 0 -> -1.0, 128 -> 0.0039
    assert np.allclose(x[0, 0], 1.0) and np.allclose(x[0, 1], -1.0)
    assert np.allclose(x[0, 2], (128 / 255 - 0.5) / 0.5, atol=1e-6)


def test_pixel_values_converts_grayscale_and_honours_size() -> None:
    x = pixel_values(Image.new("L", (10, 10), 0), ImageSpec(height=32, width=16))
    assert x.shape == (1, 3, 32, 16) and np.allclose(x, -1.0)


def test_image_spec_reads_processor_config() -> None:
    cfg = {
        "image_processor": {
            "size": {"height": 224, "width": 224},
            "image_mean": [0.5, 0.5, 0.5],
            "image_std": [0.5, 0.5, 0.5],
            "resample": 2,
            "rescale_factor": 0.00392156862745098,
            "do_rescale": True,
            "do_normalize": True,
        }
    }
    assert ImageSpec.from_processor_config(cfg) == ImageSpec()


def test_token_boxes_uses_zero_box_for_special_tokens() -> None:
    boxes = [[1, 2, 3, 4], [5, 6, 7, 8]]
    out = token_boxes([None, 0, 0, 1, None], boxes)
    assert out.shape == (1, 5, 4) and out.dtype == np.int64
    assert out[0].tolist() == [[0, 0, 0, 0], [1, 2, 3, 4], [1, 2, 3, 4], [5, 6, 7, 8], [0, 0, 0, 0]]


def test_first_subtoken_tags_takes_first_piece_and_flags_truncation() -> None:
    labels = ["O", "B-x", "I-x"]
    probs = np.array(
        [
            [1.0, 0.0, 0.0],  # <s>
            [0.1, 0.8, 0.1],  # word 0, first piece -> B-x 0.8
            [0.0, 0.0, 1.0],  # word 0, second piece: ignored
            [0.2, 0.1, 0.7],  # word 1 -> I-x 0.7
            [1.0, 0.0, 0.0],  # </s>
        ]
    )
    tags, confs, trunc = first_subtoken_tags([None, 0, 0, 1, None], probs, labels, 2)
    assert tags == ["B-x", "I-x"] and confs == pytest.approx([0.8, 0.7]) and not trunc
    # a third word that got no token (cut at 512) stays O / 1.0 and marks the read truncated
    tags, confs, trunc = first_subtoken_tags([None, 0, 0, 1, None], probs, labels, 3)
    assert tags[2] == "O" and confs[2] == 1.0 and trunc


def test_softmax_rows_sum_to_one_and_are_stable() -> None:
    p = softmax(np.array([[1000.0, 1000.0], [0.0, np.log(3.0)]]))
    assert np.allclose(p.sum(-1), 1.0)
    assert np.allclose(p[0], [0.5, 0.5]) and np.allclose(p[1], [0.25, 0.75])


def test_shipped_variant_defaults_to_int8_without_export(tmp_path: Path) -> None:
    assert shipped_variant(tmp_path) == "int8"
    (tmp_path / "export_meta.json").write_text('{"shipped": "fp32"}', encoding="utf-8")
    assert shipped_variant(tmp_path) == "fp32"


def test_module_imports_no_torch_transformers_or_paddle() -> None:
    mods: set[str] = set()
    for n in ast.walk(ast.parse(SRC.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            mods.add(n.module or "")
    roots = {m.split(".")[0] for m in mods}
    assert not roots & {"torch", "transformers", "paddle", "paddleocr"}


def test_importing_module_does_not_load_torch_transitively() -> None:
    code = (
        "import sys, src.extraction.onnx_infer; "
        "print(','.join(m for m in ('torch', 'transformers', 'paddle') if m in sys.modules))"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, cwd="."
    )
    assert out.stdout.strip() == ""


@pytest.mark.skipif(
    not (MODEL_DIR / "export_meta.json").exists()
    or importlib.util.find_spec("onnxruntime") is None,
    reason="needs `make export` output in models/onnx and onnxruntime",
)
def test_onnx_kie_predicts_one_tag_per_word() -> None:
    from src.extraction.onnx_infer import OnnxKie

    kie = OnnxKie(MODEL_DIR, threads=1)
    words = ["Es", "Teh", "10.000", "TOTAL", "10.000"]
    boxes = [[50, 100, 120, 120], [130, 100, 200, 120], [700, 100, 800, 120]]
    boxes += [[50, 200, 150, 220], [700, 200, 800, 220]]
    out = kie.predict(words, boxes, Image.new("RGB", (400, 800), (255, 255, 255)))
    assert len(out["tags"]) == len(words) == len(out["confs"])
    assert all(t in kie.labels for t in out["tags"]) and not out["truncated"]
    assert all(0.0 < c <= 1.0 for c in out["confs"])
