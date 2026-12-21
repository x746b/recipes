# Field note: tuning oMLX for Muse Glimmer 1.5 30B oQ8e, using Splash as the yardstick (M5 Max)

MacBook Pro M5 Max 128 GB · oMLX 0.8.7 · Splash 1.9.0 · 2026-12-21

> **Result:** with the same oQ8e checkpoint and the same DFlash2 drafter, Splash decoded ~1.8× faster
> than stock oMLX settings on chat requests. Two oMLX settings (full-block verification and an 8-bit KV
> cache) close part of that gap; the rest comes from limits built into oMLX 0.8.7. In real agentic
> coding (mycli) the tuned oMLX runs at 25–34 tok/s for text replies and 39–65 tok/s for tool calls.

## Final oMLX settings (keep these)

Model `meta-models_Muse-Glimmer-1.5-30B-oQ8e` (`~/AI/models/llms/`, 31 GB, plain affine 8-bit, group 64,
made with oMLX's oQ8e from the BF16 release `meta-models/Muse-Glimmer-1.5-30B@4bc2b40`).
Drafter `meta-models/Muse-Glimmer-1.5-30B-assistant` (`~/AI/models/drafters/`, 5.4 GB, BF16).

```sh
curl -X PUT http://localhost:8000/admin/api/models/meta-models_Muse-Glimmer-1.5-30B-oQ8e/settings \
  -H "Authorization: Bearer $OMLX_API_KEY" -H "Content-Type: application/json" --data '{
    "dflash_enabled": true,
    "dflash_draft_model": "/Users/xtk/AI/models/drafters/meta-models_Muse-Glimmer-1.5-30B-assistant",
    "dflash_draft_quant_enabled": false,
    "dflash_verify_mode": "dflash",
    "dflash_block_size": 16,
    "turboquant_kv_enabled": true, "turboquant_kv_scheme": "affine8", "turboquant_kv_bits": 8
  }'
```

| Setting | Why |
|---|---|
| `dflash_*` via the API | the GUI can't select this drafter (see gotchas) |
| `dflash_draft_quant_enabled: false` | the drafter costs ~2% of a cycle (1.8 of ~82 ms); 4-bit saves ~4 GB, not time, and risks acceptance |
| `dflash_verify_mode: "dflash"` | verify the whole block instead of the adaptive subset: more tokens per cycle |
| `affine8` KV cache | Splash's int8 KV counterpart; together with full verification it lifted 8K decode from 27 to 36 tok/s |

Loaded size: ~38 GB. Sampling stays at the release defaults (temperature 1.0, top_p 0.95, top_k 64).

## Results

### Splash vs stock oMLX (HTTP harness, chat requests, median of 3)

Same oQ8e folder, same BF16 drafter, temperature 0, `reasoning_effort: low`, tg128. oMLX on its
defaults (adaptive verification, BF16 KV); Splash on its defaults (int8 KV, Neural Engine FFN split).
Raw: [`results/run1-omlx.json`](results/run1-omlx.json), [`results/run1-splash.json`](results/run1-splash.json).

| Prompt | oMLX PP | Splash PP | oMLX TG | Splash TG | oMLX TTFT | Splash TTFT |
|---|---:|---:|---:|---:|---:|---:|
| 1K | 842 | 932 | 32.2 | **58.8** | 1,450 ms | 1,316 ms |
| 4K | 824 | 1,045 | 34.0 | **51.0** | 5,167 ms | 4,076 ms |
| 8K | 841 | 1,028 | 26.7 | **50.5** | 9,269 ms | 7,585 ms |
| 16K | 837 | 1,043 | 24.8 | **46.9** | 17,815 ms | 14,309 ms |
| 32K | 796 | 994 | 24.0 | **44.4** | 36,455 ms | 29,195 ms |
| 2× batch (total TG) | | | 32.2 | **76.3** | 3,185 ms | 2,529 ms |
| 4× batch (total TG) | | | 51.8 | **91.8** | 5,709 ms | 4,670 ms |

| Decode | oMLX | Splash |
|---|---:|---:|
| tokens per cycle | 2.31 | **3.83** |
| ms per cycle | 81.9 | **68.4** |
| peak memory | 44.8–46.3 GiB (process footprint; GUI: 38.9 GB MLX) | 36.6 GiB (Metal, from `/metrics`) |

Why Splash is faster (1.5 × 1.2 ≈ 1.8):
1. **More tokens per cycle:** Splash verifies the drafter's full 16-token block; oMLX verifies at most
   8 drafts + 1 (`MAX_LIGHTNING_MTP_DRAFT_TOKENS = 8`, a constant, not a setting), and in adaptive mode fewer.
2. **Shorter cycles:** int8 KV cache halves the cache reads per step; custom DFlash2 verify kernels.
3. **Prefill ~1.2×:** Splash puts part of each FFN on the Neural Engine (its calibration: 11.0 vs 13.7 ms
   per 1,024-row layer).
4. **Batches:** oMLX drafts single requests only for Glimmer; Splash keeps drafting in batches.

### oMLX tuning probes (HTTP harness, one run each)

| oMLX setup | TG 1K | TG 8K | tokens/cycle | ms/cycle |
|---|---:|---:|---:|---:|
| adaptive, BF16 KV (stock) | 31.5 | 27.0 | 2.36 | 80.1 |
| full verification, BF16 KV | 35.8 | 26.6 | 2.67 | 87.6 |
| **full verification + affine8 KV** (final) | **36.3** | **35.7** | **3.03** | 86.8 |
| adaptive + affine8 KV | 29.0 | 26.5 | 2.42 | 89.7 |

The tuned full run was stopped part-way (fan noise); its first 9 runs were 23–38 tok/s TG, ~830–890 PP.

### oMLX GUI benchmark (in-process, best case for drafting)

[`results/omlx-gui-tuned.txt`](results/omlx-gui-tuned.txt), final settings:

| Prompt | PP | TG stock | TG tuned |
|---|---:|---:|---:|
| 1K | 1,034 | 38.5 | 43.7 |
| 4K | 1,040 | 35.1 | 38.9 |
| 8K | 907 | 56.5 | **78.1** |
| 16K | 871 | 68.0 | **86.2** |
| 32K | 829 | 46.7 | 45.3 |
| 4× batch | | 64.3 | 62.9 |

### Real use (mycli, from `~/.omlx/logs/server.log`, tuned settings)

| Output | Requests | TG |
|---|---|---:|
| tool calls (edits, file writes) | 114–6,304 tokens, prompts 3–10K | **39–65 tok/s** |
| text replies (`finish_reason=stop`) | 15–173 tokens, prompts 2.7–10K | 25–34 tok/s |

The BF16 release with the same drafter: 32 tok/s on a short code prompt (oQ8e: 58), ~62 GB loaded.

## Gotchas

- **The drafter is DFlash2, not MTP.** The checkpoint has no MTP head. The `-assistant` repo is a
  separate drafter (`DFlash2DraftModel`, block 16, target layers 1/13/25/37/49), shipped with
  `model_type: qwen3`. oMLX's VLM MTP only takes Gemma 4 / Qwen drafters; use DFlash.
- **The oMLX GUI hides this drafter.** Its DFlash dropdown lists only `muse_glimmer_assistant` types or
  names containing "dflash". The server supports it (`dflash_compatible: true`): set it via the API.
- **`dflash_block_size: 16` still loads as `block=9`.** oMLX 0.8.7 caps verification at 8 drafts + 1.
- **oMLX's Splash engine refuses Glimmer** (only Qwen3.8/3.6/3.5, Flint, Qwen4, Inkling-2-Mini).
  Splash's own registry lists it, and standalone `splash serve --model-dir … --draft-model …` serves the
  oQ8e fine.
- **GUI benchmark ≠ chat.** The GUI feeds raw, repeated corpus tokens without a chat template, so the
  model copies (75–99% acceptance). The HTTP harness sends a chat message and the model answers in
  prose (50–70%). Real coding sits in between, depending on tool calls vs text.
- **Splash's acceptance ratio (16%) isn't comparable** with oMLX's: it counts every drafted position.
  Use tokens per cycle. Splash's memory comes from `/metrics`, not the front-end PID.
- **Don't use the model during a benchmark**, and wait for oMLX unloads to finish (`409 busy`).

## Reuse

The harness is now a template: [`../../bench-template/`](../../bench-template/)
(`bench.conf.example` is filled in with this test's settings).
