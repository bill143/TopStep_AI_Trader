# 08 — Kronos Inventory

**Source:** https://github.com/shiyu-coder/Kronos.git
**Clone:** `_source_repos/Kronos`
**License:** **MIT** (code) — permissive, extraction allowed with attribution.
**Model weights license:** **Must verify on HuggingFace before embedding.** Kronos weights ship from HF; the repo itself is MIT but the weights may be under a separate model licence. Default stance: weights are a **runtime dependency** pulled from HF at load time, not embedded in our tree.
**Analyst:** Claude Opus 4.7 (1M), 2026-04-21.

## Directory tree (top 2 levels)

```
Kronos/
├── LICENSE                      (MIT - code only)
├── README.md
├── requirements.txt
├── examples/                    (demo notebooks / scripts)
├── figures/
├── finetune/
│   ├── config.py
│   ├── dataset.py
│   ├── qlib_data_preprocess.py
│   ├── qlib_test.py
│   ├── train_predictor.py       (predictor fine-tune loop)
│   ├── train_tokenizer.py       (tokenizer training)
│   └── utils/
├── finetune_csv/                (CSV-based fine-tune helpers)
├── model/
│   ├── __init__.py
│   ├── kronos.py                (Kronos model class - transformer for OHLCV seqs)
│   └── module.py                (building blocks - attention, FFN, embeddings)
├── tests/
└── webui/                       (Gradio-based demo)
```

## Metrics

| Metric | Value |
|---|---|
| Python files | ~28 |
| Language | Python 3 |
| License | **MIT** (code) - model weights see HF |
| ML framework | PyTorch (>= 2.0) |
| Packaging | via HuggingFace Hub + safetensors |

## Entry points

| Path | Role |
|---|---|
| `model/kronos.py` | `Kronos` model class (transformer) |
| `model/module.py` | Attention + FFN + embedding primitives |
| `finetune/train_predictor.py` | Fine-tune predictor on a user dataset |
| `finetune/train_tokenizer.py` | Train/fine-tune the OHLCV tokeniser |
| `finetune_csv/*` | CSV-based fine-tune flow (simpler than qlib) |

## Dependencies

`numpy`, `pandas==2.2.2`, `torch>=2.0.0`, `einops==0.8.1`, `huggingface_hub==0.33.1`, `matplotlib`, `tqdm`, `safetensors`.

## Elite feature shortlist (top 10)

1. **Kronos transformer** — bidirectional / causal transformer over tokenised OHLCV sequences.
2. **OHLCV tokenizer** — quantises price/volume into discrete vocabulary for next-step autoregression.
3. **Multi-horizon forecast API** — `predict(context, horizon)` returns horizons at 1/5/15/60 steps.
4. **Pretrained weights on HF** — `shiyu-coder/Kronos-small`, `-base`, `-large` (verify HF licences before shipping).
5. **Fine-tune flows** — qlib-based and CSV-based training loops; swap in NQ/MNQ/ES/MES 1m data.
6. **Confidence output** — tokeniser-based probabilities allow CI bands on forecasts.
7. **Qlib preprocessor** — bar normalisation + feature engineering pipeline.
8. **Safetensors serialisation** — deterministic weight format for reproducibility.
9. **Einops-driven shapes** — explicit tensor reshape primitives keep dim-math auditable.
10. **Gradio web-UI** — drop-in demo to visualise forecasts vs actuals (developer-facing only).

## Copy decision

**CODE COPY-ABLE with attribution.** Model weights: **runtime-load from HuggingFace** (`huggingface_hub.snapshot_download`) with licence string logged at startup and surfaced in `compliance/` audit log. Fine-tune pipelines extractable. Inference wrapper is small enough that Step 2 can expose a simple `predict()` without re-shipping the training scaffold. Detail in `13_Kronos_elite_features.md`.
