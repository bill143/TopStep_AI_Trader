# 13 — Kronos Elite Features (top 10)

**Source licence (code):** MIT ✅ copy-able with attribution.
**Model weights licence:** **VERIFY on HuggingFace before embedding.** If restrictive, weights stay a **runtime dependency** (HF snapshot download).

---

## 1. Kronos transformer architecture

- **Source:** `Kronos/model/kronos.py`.
- **Essence:** causal/bidirectional transformer over tokenised OHLCV sequences; small (L=6), base (L=12), large (L=24) variants.
- **Destination:** `ml/forecasting/kronos_model.py` — MIT-compatible code port.
- **Adaptation:** re-export the `Kronos` class with our preferred config object (Pydantic-validated). Load weights via HF if available; ship without them as the default.

## 2. OHLCV tokenizer

- **Source:** `Kronos/model/module.py` (tokeniser blocks) + `finetune/train_tokenizer.py`.
- **Essence:** discretises price/volume into a finite vocabulary, enabling autoregressive modelling.
- **Destination:** `ml/forecasting/tokenizer.py`.
- **Adaptation:** keep tokenizer vocab config identical for weight compatibility.

## 3. Multi-horizon forecast API

- **Source:** `model/kronos.py` `.predict()` method semantics.
- **Essence:** single call produces forecasts at multiple horizons (1, 5, 15, 60 bars).
- **Destination:** `ml/forecasting/kronos_inference.py`.
- **Adaptation:** expose `predict(symbol, timeframe, horizon_bars) -> ForecastBundle` with confidence intervals.

## 4. Fine-tune loop (predictor)

- **Source:** `finetune/train_predictor.py`.
- **Essence:** standard PyTorch training loop over a windowed dataset; AdamW + cosine LR.
- **Destination:** `ml/forecasting/finetune_predictor.py`.
- **Adaptation:** wire to our Parquet cache (`data/cache/parquet_cache.py`); support MNQ/MES/ES/NQ as symbol sets.

## 5. Fine-tune loop (tokenizer)

- **Source:** `finetune/train_tokenizer.py`.
- **Essence:** fit tokenizer vocabulary on a user dataset; required when instrument statistics differ materially from the pretrain set.
- **Destination:** `ml/forecasting/finetune_tokenizer.py`.
- **Adaptation:** optional; most users will reuse the pretrained tokenizer.

## 6. Qlib preprocessing

- **Source:** `finetune/qlib_data_preprocess.py`.
- **Essence:** normalise bars, handle gaps, engineer features.
- **Destination:** `ml/forecasting/preprocess.py`.
- **Adaptation:** drop qlib dependency; our own Parquet-backed preprocessor (Step 3).

## 7. CSV fine-tune flow

- **Source:** `finetune_csv/`.
- **Essence:** simpler alternative to qlib; expects CSV OHLCV files.
- **Destination:** `ml/forecasting/csv_ingest.py` (if needed).
- **Adaptation:** our runtime already speaks Parquet; this is a convenience for one-off experiments.

## 8. Confidence-interval output

- **Source:** tokeniser probabilities → CI bands.
- **Essence:** per-horizon upper/lower bounds from the token distribution.
- **Destination:** built into `ml/forecasting/kronos_inference.py` return type.
- **TopStep twist:** if upper-lower spread exceeds threshold, the ensemble meta-controller suppresses the DRL signal (high model uncertainty → don't trade).

## 9. Safetensors loader

- **Source:** model loading in `kronos.py`.
- **Essence:** deterministic, safe weight format; supports partial loads.
- **Destination:** standard dependency (`safetensors` in `requirements.txt`).

## 10. Gradio webui (dev-only)

- **Source:** `Kronos/webui/`.
- **Essence:** interactive demo for visual validation of forecasts.
- **Destination:** **not shipped**. Dev-only; developers who want it can run from the cloned source.

---

## Runtime dependency plan

- `torch`, `einops`, `huggingface_hub`, `safetensors` → `requirements.txt`.
- Weights loaded lazily at first inference call; cached under `data/cache/kronos/`.
- HF licence string is read and logged on first load — a compliance trail, not a blocker, per `compliance/topstep_audit_log.py`.

## Copy ledger

| Files to be ported (Step 3) | `ml/forecasting/{kronos_model,tokenizer,kronos_inference,finetune_predictor,finetune_tokenizer,preprocess}.py` |
| --- | --- |
| Copy style | **Attribution-marked port** (MIT → internal), clean-named Pydantic configs |
| Weights | Lazy HF download; never committed |
