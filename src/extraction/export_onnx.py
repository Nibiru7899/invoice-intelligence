"""Export the fine-tuned LayoutLMv3 token classifier to ONNX (fp32) + dynamic int8 (CONTEXT 5.5).

  python -m src.extraction.export_onnx --model runs/v2-ocr/best --out models/onnx

Runs in the train env (torch + onnx + onnxruntime). Writes:
  kie-layoutlmv3-v2-ocr-fp32.onnx, kie-layoutlmv3-v2-ocr-int8.onnx,
  tokenizer.json, processor_config.json, labels.json, export_meta.json
Inputs: input_ids [B,S] int64, bbox [B,S,4] int64 (0..1000), attention_mask [B,S] int64,
pixel_values [B,3,224,224] float32. Output: logits [B,S,num_labels] (text tokens only).
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import torch
from transformers import LayoutLMv3ForTokenClassification

OPSET = 17
COPY_FILES = ("tokenizer.json", "tokenizer_config.json", "processor_config.json", "config.json")


def version_name(model_dir: Path, variant: str) -> str:
    """runs/v2-ocr/best -> kie-layoutlmv3-v2-ocr-{variant} (AGENTS.md naming)."""
    return f"kie-layoutlmv3-{model_dir.parent.name}-{variant}"


def dummy_inputs(seq: int, image_size: int) -> dict[str, torch.Tensor]:
    g = torch.Generator().manual_seed(0)
    x0 = torch.randint(0, 900, (1, seq, 1), generator=g)
    y0 = torch.randint(0, 900, (1, seq, 1), generator=g)
    bbox = torch.cat([x0, y0, x0 + 50, y0 + 20], dim=-1)
    bbox[:, 0] = 0
    bbox[:, -1] = 0
    ids = torch.randint(3, 50000, (1, seq), generator=g)
    ids[:, 0], ids[:, -1] = 0, 2
    return {
        "input_ids": ids,
        "bbox": bbox,
        "attention_mask": torch.ones((1, seq), dtype=torch.int64),
        "pixel_values": torch.randn((1, 3, image_size, image_size), generator=g),
    }


class _Wrapper(torch.nn.Module):
    def __init__(self, model: LayoutLMv3ForTokenClassification) -> None:
        super().__init__()
        self.model = model

    def forward(
        self,
        input_ids: torch.Tensor,
        bbox: torch.Tensor,
        attention_mask: torch.Tensor,
        pixel_values: torch.Tensor,
    ) -> torch.Tensor:
        out = self.model(
            input_ids=input_ids,
            bbox=bbox,
            attention_mask=attention_mask,
            pixel_values=pixel_values,
        )
        return out.logits


def export_fp32(model_dir: Path, out_path: Path, image_size: int) -> None:
    model = LayoutLMv3ForTokenClassification.from_pretrained(
        str(model_dir), attn_implementation="eager"
    ).eval()
    wrapper = _Wrapper(model).eval()
    inputs = dummy_inputs(64, image_size)
    names = ["input_ids", "bbox", "attention_mask", "pixel_values"]
    with torch.no_grad():
        torch.onnx.export(
            wrapper,
            tuple(inputs[n] for n in names),
            str(out_path),
            input_names=names,
            output_names=["logits"],
            dynamic_axes={
                "input_ids": {0: "batch", 1: "seq"},
                "bbox": {0: "batch", 1: "seq"},
                "attention_mask": {0: "batch", 1: "seq"},
                "pixel_values": {0: "batch"},
                "logits": {0: "batch", 1: "seq"},
            },
            opset_version=OPSET,
            do_constant_folding=True,
            dynamo=False,
        )
    # sanity: ORT matches torch at two sequence lengths (proves the dynamic seq axis works)
    import onnxruntime as ort

    sess = ort.InferenceSession(str(out_path), providers=["CPUExecutionProvider"])
    for seq in (17, 300):
        x = dummy_inputs(seq, image_size)
        with torch.no_grad():
            ref = wrapper(*(x[n] for n in names)).numpy()
        got = sess.run(["logits"], {n: x[n].numpy() for n in names})[0]
        diff = float(np.abs(ref - got).max())
        print(f"fp32 parity seq={seq}: shape={got.shape} max|torch-onnx|={diff:.2e}")
        if diff > 1e-3:
            raise SystemExit(f"ONNX fp32 export diverges from torch (max diff {diff})")


def quantize_int8(fp32_path: Path, int8_path: Path) -> None:
    from onnxruntime.quantization import QuantType, quantize_dynamic

    # MatMul/Gemm only: the patch-embedding Conv stays fp32 (ConvInteger is poorly supported).
    quantize_dynamic(
        str(fp32_path),
        str(int8_path),
        weight_type=QuantType.QInt8,
        op_types_to_quantize=["MatMul", "Gemm"],
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="runs/v2-ocr/best")
    ap.add_argument("--out", default="models/onnx")
    a = ap.parse_args()
    model_dir, out = Path(a.model), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    proc_cfg = json.loads((model_dir / "processor_config.json").read_text(encoding="utf-8"))
    size = proc_cfg["image_processor"]["size"]
    image_size = int(size["height"])
    fp32 = out / f"{version_name(model_dir, 'fp32')}.onnx"
    int8 = out / f"{version_name(model_dir, 'int8')}.onnx"

    export_fp32(model_dir, fp32, image_size)
    quantize_int8(fp32, int8)
    for f in COPY_FILES:
        shutil.copy2(model_dir / f, out / f)
    cfg = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
    id2label = {int(k): v for k, v in cfg["id2label"].items()}
    labels = [id2label[i] for i in range(len(id2label))]
    (out / "labels.json").write_text(json.dumps(labels, indent=1), encoding="utf-8")
    meta = {
        "source_model": str(model_dir).replace("\\", "/"),
        "opset": OPSET,
        "torch": torch.__version__,
        "files": {
            "fp32": fp32.name,
            "int8": int8.name,
        },
        "max_len": 512,
        "image_size": image_size,
    }
    (out / "export_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    for p in (fp32, int8):
        print(f"wrote {p} ({p.stat().st_size / 2**20:.1f} MiB)")


if __name__ == "__main__":
    main()
