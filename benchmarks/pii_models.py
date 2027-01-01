"""Optional local token classifiers for the one-reply benchmark.

Supply the pinned ONNX files described in COMPARISON.md. No model code is
downloaded or executed. Each input is classified independently.
"""
from __future__ import annotations

import json
from pathlib import Path

# Match labels relevant to personal details. Exclude unrelated place, product
# and organisation labels rather than penalising every travel conversation.
MODELS = {
    "moz": ("Mozilla Smart PII", "5febfa13dbaa8771072af90914fee0de8bbcf6b7", {
        "PERSON", "STREET_ADDRESS", "DOB", "ID_IN_CONTEXT", "SECRET_IN_CONTEXT", "USERNAME",
    }),
    "pii": ("Piiranha", "888e40cc88efa70f39a47ce2d5ea789b5e997278", {
        "ACCOUNTNUM", "CREDITCARDNUMBER", "DATEOFBIRTH", "DRIVERLICENSENUM", "EMAIL",
        "GIVENNAME", "IDCARDNUM", "PASSWORD", "SOCIALNUM", "STREET", "SURNAME",
        "TAXNUM", "TELEPHONENUM", "USERNAME",
    }),
}


def predict(directory: Path, texts, allowed):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    ort.disable_telemetry_events()
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    model = ort.InferenceSession(str(directory / "model_quantized.onnx"), options,
                                 providers=["CPUExecutionProvider"])
    config = json.loads((directory / "config.json").read_text())
    labels = {int(k): v.split("-", 1)[-1] for k, v in config["id2label"].items()}
    if not allowed <= set(labels.values()):
        raise ValueError("Wrong model labels")
    tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
    tokenizer.no_truncation()
    tokenizer.enable_padding(pad_id=config["pad_token_id"])
    unique = sorted(set(texts), key=lambda s: (len(s), s))
    result = {}
    for start in range(0, len(unique), 16):
        batch = unique[start:start + 16]
        encoded = tokenizer.encode_batch(batch)
        inputs = {
            "input_ids": np.asarray([t.ids for t in encoded], dtype=np.int64),
            "attention_mask": np.asarray([t.attention_mask for t in encoded], dtype=np.int64),
            "token_type_ids": np.asarray([t.type_ids for t in encoded], dtype=np.int64),
        }
        if inputs["input_ids"].shape[1] > 512:
            raise ValueError("Reply exceeds the token budget")
        logits = model.run(None, {i.name: inputs[i.name] for i in model.get_inputs()})[0]
        if not np.isfinite(logits).all():
            raise ValueError("Nonfinite logits")
        for text, item, ids in zip(batch, encoded, logits.argmax(-1), strict=True):
            result[text] = [
                (a, b) for (a, b), index in zip(item.offsets, ids, strict=True)
                if a < b and labels[index] in allowed and text[a:b].strip()
            ]
    return result
