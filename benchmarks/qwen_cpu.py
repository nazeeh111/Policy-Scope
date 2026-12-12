"""FP32 CPU reference for the specific Qwen3 GGUF used by the offline probe.

The C++ helper reads the GGUF and dequantizes its weights. The tokenizer
remains llama.cpp. This implementation computes only three output logits.
"""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
from scipy.special import expit

from .holdout import LocalModel


def norm(x, w):
    return x * (1 / np.sqrt(np.mean(x * x, axis=-1, keepdims=True) + 1e-6)) * w


def rotate(x, cos, sin):
    a, b = np.split(x, 2, axis=-1)
    return np.concatenate((a * cos - b * sin, a * sin + b * cos), axis=-1)


class Weights:
    def __init__(self, manifest: Path, weights: Path):
        self.tensors = {}
        flat = np.memmap(weights, dtype="<f4", mode="r")
        for row in manifest.read_text().splitlines():
            name, height, width, offset = row.split()
            start, height, width = int(offset) // 4, int(height), int(width)
            self.tensors[name] = np.asarray(
                flat[start : start + height * width].reshape(height, width)
            )
        if len(self.tensors) != 311 or self.tensors["output.weight"].shape != (151936, 1024):
            raise ValueError("expected Qwen3 0.6B weights")

    def classify(self, ids, choices):
        n = len(ids)
        if not 1 <= n <= 4096:
            raise ValueError("unsupported sequence length")
        t = self.tensors
        hidden = t["token_embd.weight"][ids]
        phase = np.outer(np.arange(n), 1e6 ** (-np.arange(64) / 64)).astype("float32")
        cos, sin = np.cos(phase)[:, None, :], np.sin(phase)[:, None, :]
        mask = np.triu(np.full((n, n), -np.inf, dtype=np.float32), k=1)
        for i in range(28):

            def w(key, layer=i):
                return t[f"blk.{layer}.{key}.weight"]

            x = norm(hidden, w("attn_norm"))
            q = norm((x @ w("attn_q").T).reshape(n, 16, 128), w("attn_q_norm"))
            k = norm((x @ w("attn_k").T).reshape(n, 8, 128), w("attn_k_norm"))
            v = (x @ w("attn_v").T).reshape(n, 8, 128)
            q = rotate(q, cos, sin).transpose(1, 0, 2)
            k = rotate(k, cos, sin).transpose(1, 0, 2)
            if i == 27:
                q = q[:, -1:, :]
                hidden = hidden[-1:]
            scores = q @ k.repeat(2, axis=0).transpose(0, 2, 1)
            scores *= 128**-0.5
            if i != 27:
                scores += mask
            scores -= scores.max(axis=-1, keepdims=True)
            np.exp(scores, out=scores)
            scores /= scores.sum(axis=-1, keepdims=True)
            attended = scores @ v.transpose(1, 0, 2).repeat(2, axis=0)
            hidden = hidden + attended.transpose(1, 0, 2).reshape(-1, 2048) @ w("attn_output").T
            x = norm(hidden, w("ffn_norm"))
            gate = x @ w("ffn_gate").T
            hidden = hidden + ((gate * expit(gate)) * (x @ w("ffn_up").T)) @ w("ffn_down").T
        scores = norm(hidden[-1:], t["output_norm.weight"]) @ t["output.weight"][choices].T
        if not np.isfinite(scores).all():
            raise ValueError("invalid model scores")
        return scores[0].tolist()


class CpuModel(LocalModel):
    extra = ("--tokens",)
    backend = "qwen3-fp32"

    def __init__(self, runner, model, backend, out, manifest, weights):
        self.weights = Weights(manifest, weights)
        super().__init__(runner, model, backend, out)
        if self.identity != "7f4030143c1c477224c5434f8272c662a8b042079a0a584f0a27a1684fe2e1fa":
            raise ValueError("this adapter requires the pinned model")

    def send(self, mode, raw):
        if mode != "score":
            return super().send(mode, raw)
        values = [int(x) for x in super().send("tokens", raw)]
        start = time.perf_counter()
        logits = self.weights.classify(values[3:], values[:3])
        return [len(values) - 3, *logits, time.perf_counter() - start]
