"""LayoutLMv3 token classification: dataset, collate, batched prediction. Needs torch (train env).

Word-level contract: one tag + one confidence per input word (taken from its first sub-token).
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import torch
from PIL import Image
from torch.utils.data import Dataset
from transformers import LayoutLMv3ForTokenClassification, LayoutLMv3Processor

from src.extraction.dataset import Example
from src.extraction.labels import ID2LABEL, LABEL2ID, LABELS

# Prefer weights fetched into models/ (the HF client stalled on this machine); license is
# CC-BY-NC-SA-4.0, fine for a portfolio, not for commercial use (CONTEXT 5.9).
_LOCAL = Path("models/layoutlmv3-base")
BASE_MODEL = str(_LOCAL) if (_LOCAL / "model.safetensors").exists() else "microsoft/layoutlmv3-base"
MAX_LEN = 512


def load_processor(name: str = BASE_MODEL) -> LayoutLMv3Processor:
    return LayoutLMv3Processor.from_pretrained(name, apply_ocr=False)


def load_model(name: str = BASE_MODEL) -> LayoutLMv3ForTokenClassification:
    return LayoutLMv3ForTokenClassification.from_pretrained(
        name, num_labels=len(LABELS), id2label=ID2LABEL, label2id=LABEL2ID
    )


def encode(proc: LayoutLMv3Processor, ex: Example, with_labels: bool) -> dict[str, Any]:
    image = Image.open(ex.image_path).convert("RGB")
    kwargs: dict[str, Any] = {}
    if with_labels:
        kwargs["word_labels"] = [LABEL2ID[t] for t in ex.tags]
    enc = proc(
        image,
        ex.words,
        boxes=ex.boxes,
        truncation=True,
        max_length=MAX_LEN,
        return_tensors="pt",
        **kwargs,
    )
    return {k: v[0] for k, v in enc.items()}


class KieDataset(Dataset[dict[str, Any]]):
    def __init__(self, examples: Sequence[Example], proc: LayoutLMv3Processor, labels: bool):
        self.examples, self.proc, self.labels = examples, proc, labels

    def __len__(self) -> int:
        return len(self.examples)

    def __getitem__(self, i: int) -> dict[str, Any]:
        return encode(self.proc, self.examples[i], self.labels)


def collate(batch: list[dict[str, Any]]) -> dict[str, torch.Tensor]:
    """Pad to the longest sequence in the batch."""
    n = max(b["input_ids"].shape[0] for b in batch)
    pad = {"input_ids": 1, "attention_mask": 0, "labels": -100}
    out: dict[str, torch.Tensor] = {}
    for key in batch[0]:
        if key == "pixel_values":
            out[key] = torch.stack([b[key] for b in batch])
        elif key == "bbox":
            out[key] = torch.stack(
                [torch.cat([b[key], b[key].new_zeros((n - b[key].shape[0], 4))]) for b in batch]
            )
        else:
            out[key] = torch.stack(
                [
                    torch.cat([b[key], b[key].new_full((n - b[key].shape[0],), pad.get(key, 0))])
                    for b in batch
                ]
            )
    return out


@torch.no_grad()
def predict(
    model: LayoutLMv3ForTokenClassification,
    proc: LayoutLMv3Processor,
    examples: Sequence[Example],
    device: str = "cuda",
    batch_size: int = 8,
) -> list[dict[str, Any]]:
    """Per example: word-level tags and softmax confidences (+ truncated flag)."""
    model.eval()
    results: list[dict[str, Any]] = []
    for start in range(0, len(examples), batch_size):
        chunk = examples[start : start + batch_size]
        encs = [encode(proc, ex, with_labels=False) for ex in chunk]
        # word_ids are needed to map tokens back to words: re-run the tokenizer for them
        batch = {k: v.to(device) for k, v in collate(encs).items()}
        with torch.autocast(device_type="cuda", dtype=torch.float16, enabled=device == "cuda"):
            logits = model(**batch).logits.float()
        probs = logits.softmax(-1).cpu()
        for ex, pr in zip(chunk, probs, strict=True):
            word_ids = proc.tokenizer(
                ex.words, boxes=ex.boxes, truncation=True, max_length=MAX_LEN
            ).word_ids()
            tags = ["O"] * len(ex.words)
            confs = [1.0] * len(ex.words)
            seen: set[int] = set()
            for pos, wid in enumerate(word_ids):
                if wid is None or wid in seen or pos >= pr.shape[0]:
                    continue
                seen.add(wid)
                p, idx = pr[pos].max(-1)
                tags[wid] = ID2LABEL[int(idx)]
                confs[wid] = float(p)
            results.append(
                {
                    "doc_id": ex.doc_id,
                    "words": ex.words,
                    "boxes": ex.boxes,
                    "tags": tags,
                    "confs": confs,
                    "truncated": len(seen) < len(ex.words),
                }
            )
    return results
