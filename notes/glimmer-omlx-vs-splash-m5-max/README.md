# Field note: Muse Glimmer 1.5 30B on M5 Max, oMLX vs Splash (oQ8e and official INT4)

MacBook Pro M5 Max 128 GB · oMLX 0.8.7 · Splash 1.9.0 · 2026-12-21

> **Result:** with the same oQ8e checkpoint and the same DFlash2 drafter, Splash decoded ~1.8× faster
> than oMLX 0.8.7 on chat requests. The gap comes from limits built into oMLX 0.8.7 (8+1 verify cap, no
> drafting in batches). Two oMLX settings (full-block verification and an 8-bit KV cache) **don't** close
> it on chat replies (repeated runs: no change); they help where the drafter is right most of the time:
> code continuation went from 56.5 to 78.1 tok/s at 8K in oMLX's GUI benchmark. In real agentic coding
> (mycli) the tuned oMLX runs at 25–34 tok/s for text replies and 39–65 tok/s for tool calls.
>
> **Splash + Meta's official INT4 QAD checkpoint** (served as-is, same BF16 drafter): **64–72 tok/s**
> decode at 1K–32K, 2.1–2.7× stock oMLX on the oQ8e, in 21.5 GiB. Meta states a 2.0% average accuracy
> loss for INT4 vs BF16.
>
> **Blackfrost DERISKED** (refusal-removal edit, audited: exactly the 70 published tensors differ) as oQ8e
> runs like the vanilla oQ8e: same speed in oMLX, 70–83 tok/s on longer code outputs in Splash with the
> vanilla drafter. **Bottom line:** for Glimmer, use Splash until oMLX ships the fixes listed below.
>
> **Correction (2026-12-21):** an earlier version of this note claimed the tuning lifted chat decode at 8K
> from 27 to 36 tok/s (+32%). That came from a single run; three repeats gave 25.0–25.9 tok/s.

<p align="center">
  <img src="cards/card-splash-combined.png" width="100%" alt="Muse Glimmer 1.5 30B on M5 Max: oMLX 0.8.7 on oQ8e vs Splash 1.9.0 on oQ8e and on Meta's official INT4; decode, batch, memory and an oMLX tune-up box" />
</p>
<p align="center">
  <img src="cards/card-omlx-vs-splash.png" width="100%" alt="Muse Glimmer 1.5 30B oQ8e: oMLX 0.8.7 stock vs Splash 1.9.0, prefill and decode by prompt length" />
</p>
<p align="center">
  <img src="cards/card-omlx-tuning.png" width="49%" alt="Tuning oMLX 0.8.7: helps code continuation (+38% at 8K, 1 run), not chat replies; tokens and ms per cycle vs Splash" />
  <img src="cards/card-final-setup.png" width="49%" alt="Final oMLX setup: decode speed by workload and settings to keep" />
</p>

Cards are rendered by [`cards/make_cards.py`](cards/make_cards.py) (Pillow only). Memory on the combined
card: oMLX = peak MLX memory from its GUI benchmark, Splash = `splash_memory_peak_bytes` from `/metrics`.

## Bottom line (2026-12-21)

| Use | Engine + checkpoint | Speed (real use, code) | Memory |
|---|---|---:|---:|
| daily driver, fastest | **Splash 1.9.0 + Meta's official INT4** (QAD, −2.0% avg accuracy vs BF16 per Meta) | 95–141 tok/s | ~23 GB |
| 8-bit precision / refusal-free | **Splash 1.9.0 + DERISKED oQ8e** | 70–83 tok/s (longer outputs) | ~39 GB |
| oMLX 0.8.7 (if you must) | oQ8e + DFlash2 drafter, tuned settings below | 39–65 tok/s (tool calls) | ~38 GB |

Switch back to oMLX for Glimmer when it lands what Splash already does: verifying more than 8 drafts + 1 per
cycle (`MAX_LIGHTNING_MTP_DRAFT_TOKENS`), drafting inside batches (open PR #6662), and loading Meta's packed
INT4 directly. Re-run the comparison with [`bench-template`](../../bench-template/) after each oMLX release.

## Recommended setup: Splash commands and shell function

Apple silicon with ≥48 GB (the INT4 needs ~23 GB, an oQ8e ~39 GB), oMLX 0.8.7+ (Homebrew `jundot/omlx`) for
the oQ8e builds, Splash 1.9.0+ (Homebrew `incoai/tap/splash`) to serve.

```sh
M=~/AI/models   # wherever you keep models
# 1) the drafter (both paths) and the model you want
hf download meta-models/Muse-Glimmer-1.5-30B-assistant --local-dir $M/drafters/meta-models_Muse-Glimmer-1.5-30B-assistant
hf download meta-models/Muse-Glimmer-1.5-30B-INT4 --revision a40eef960bfbb0afd41ced4ba1fc168f46d968bf \
  --local-dir $M/llms/meta-models_Muse-Glimmer-1.5-30B-INT4
#   or the refusal-free BF16 (then oQ8e it in oMLX's quantizer: level 8, enhanced):
# hf download Blackfrost-Research/Muse-Glimmer-1.5-30B-DERISKED --revision 6161a64cebc788f653c3f2f06a8d487b6c1af7b7 \
#   --local-dir $M/llms/Blackfrost-Research_Muse-Glimmer-1.5-30B-DERISKED

# 2) check the download against the hub (any repo, pinned revision)
python3 -I int4-audit/hf_verify.py meta-models/Muse-Glimmer-1.5-30B-INT4 a40eef960bfbb0afd41ced4ba1fc168f46d968bf \
  $M/llms/meta-models_Muse-Glimmer-1.5-30B-INT4

# 3) serve with Splash (OpenAI-compatible API on :8000; local only unless you add --host, see below)
splash serve --model meta-models/Muse-Glimmer-1.5-30B \
  --model-dir $M/llms/meta-models_Muse-Glimmer-1.5-30B-INT4 \
  --draft-model $M/drafters/meta-models_Muse-Glimmer-1.5-30B-assistant \
  --language-only --offline --port 8000
#   DERISKED: --model-dir …-DERISKED-oQ8e and add --sampling-default temperature=0.9
```

`--model meta-models/Muse-Glimmer-1.5-30B` picks Splash's Glimmer family even with a local `--model-dir`.
Watch Splash's per-request lines: `tok/cycle` around 4–6 on code means the drafter is doing its job.

### Shell function (`~/.zshrc`)

```zsh
# usage: glimmer [--low|--medium|--high|--xhigh] [extra splash serve args]
unalias glimmer 2>/dev/null          # zsh expands an old alias of the same name inside "name() {"
function glimmer {                   # the "function" keyword is alias-proof
  local effort=()
  case "$1" in
    --low|--medium|--high|--xhigh) effort=(--default-reasoning-effort "${1#--}"); shift ;;
  esac
  if lsof -tiTCP:8000 -sTCP:LISTEN >/dev/null; then echo "port 8000 is busy"; return 1; fi
  splash serve --model meta-models/Muse-Glimmer-1.5-30B \
    --model-dir ~/AI/models/llms/meta-models_Muse-Glimmer-1.5-30B-INT4 \
    --draft-model ~/AI/models/drafters/meta-models_Muse-Glimmer-1.5-30B-assistant \
    --language-only --offline --port 8000 "${effort[@]}" "$@"
}
```

- **Reasoning effort:** Glimmer's template defaults to `xhigh` when a client sends none (many agents don't);
  `--default-reasoning-effort` sets that default. Glimmer accepts only low, medium, high and xhigh.
- **Remote clients:** add `--host 0.0.0.0 --api-key "$YOUR_KEY"` (never expose it without a key), plus
  `--allowed-host "$(hostname -s).local"` to reach it by name. Reusing an existing server's port and key
  (e.g. oMLX's 8000) means clients need no change; only one server can hold the port.
- **Vision:** drop `--language-only` for image and video input (more memory).
- **Don't name a zsh variable `path`:** it is zsh's `$PATH` array.

---

*The rest of this note is the detail behind the bottom line: oMLX settings and tuning, the benchmarks, and the checkpoint audits.*

## oMLX settings in use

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
| `dflash_verify_mode: "dflash"` | verify the whole 9-position block every cycle instead of the adaptive subset. Pays off when most drafts are accepted (code, tool calls); costs ~8 ms per cycle when they aren't (prose) |
| `affine8` KV cache | Splash's int8 KV counterpart: less KV to read per step |

Together: GUI code continuation +38% at 8K and +27% at 16K (single runs); chat replies unchanged
(25.8 vs 26.7 tok/s at 8K, median of 3 each). Kept because this machine mostly runs agentic coding.
For a prose-heavy workload, oMLX's defaults (adaptive, BF16 KV) are marginally better.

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

### Splash on Meta's official INT4 (HTTP harness, median of 3)

`meta-models/Muse-Glimmer-1.5-30B-INT4@a40eef9` (16 GB, QAD-trained W4A8, packed `fractional_q4`,
group 256; SHA-256 of every file checked against the hub). Splash 1.9.0 reads it as-is:

```sh
splash serve --model meta-models/Muse-Glimmer-1.5-30B \
  --model-dir ~/AI/models/llms/meta-models_Muse-Glimmer-1.5-30B-INT4 \
  --draft-model ~/AI/models/drafters/meta-models_Muse-Glimmer-1.5-30B-assistant --offline
```

The drafter stays the BF16 `-assistant`: Splash loads drafts only from BF16 tensors and quantizes them
itself, so Meta's `-INT4-assistant` isn't used. Raw: [`results/run3-splash-int4.json`](results/run3-splash-int4.json),
[`results/run3-splash-int4-stats.txt`](results/run3-splash-int4-stats.txt).

| Prompt | Splash oQ8e TG | **Splash INT4 TG** | INT4 PP | vs Splash oQ8e | vs stock oMLX oQ8e |
|---|---:|---:|---:|---:|---:|
| 1K | 58.8 | **71.8** | 1,055 | 1.22× | 2.2× |
| 4K | 51.0 | **70.4** | 1,058 | 1.38× | 2.1× |
| 8K | 50.5 | **69.6** | 1,067 | 1.38× | 2.6× |
| 16K | 46.9 | **67.0** | 1,021 | 1.43× | 2.7× |
| 32K | 44.4 | **63.6** | 992 | 1.43× | 2.6× |
| 2× batch (total) | 76.3 | **100.4** | | 1.32× | 3.1× |
| 4× batch (total) | 91.8 | **107.9** | | 1.18× | 2.1× |

| Decode, chat | Splash oQ8e | Splash INT4 |
|---|---:|---:|
| tokens per cycle | 3.83 | **4.78** |
| ms per cycle | 68.4 | **62.9** |
| peak Metal memory | 36.6 GiB | **21.5 GiB** |

Half the weight bytes doesn't halve the cycle: verifying 16 rows at once is partly compute-bound, so a
cycle only got 8% shorter. Most of the gain is acceptance (4.78 vs 3.83 tokens per cycle with the same
drafter). Prefill is compute-bound and doesn't change. Splash ran the INT4 with the same int8 KV cache
and BF16 activations as the oQ8e run (its log: `KV cache int8`, `activations bf16`), so the QAD scheme's
INT8 activations and 4-bit global KV are not used; the gain growing with context is observed, not explained.

oMLX 0.8.7 on the same INT4 weights (the MLX repack below, same BF16 drafter, runs stopped part-way):
27–46 tok/s at 1–8K, stock or tuned. About +15–25% over oMLX on the oQ8e, still ~2× behind Splash on
identical weights: 2.4 vs 4.8 tokens per cycle (tuned run), at 74 vs 63 ms.

### oMLX tuning: chat replies (HTTP harness)

Stock = adaptive verification, BF16 KV. Tuned = `dflash_verify_mode: "dflash"` + affine8 KV.
Raw: [`results/run2-omlx-tuned.json`](results/run2-omlx-tuned.json),
[`results/run2-omlx-tuned-8k.json`](results/run2-omlx-tuned-8k.json),
[`results/run2-omlx-tuned-stats.txt`](results/run2-omlx-tuned-stats.txt).

| Prompt | Stock TG (median of 3) | Tuned TG |
|---|---:|---:|
| 1K | 32.2 | 33.4 (1 run) |
| 4K | 34.0 | 28.8 (1 run) |
| 8K | 26.7 | **25.8** (median of 3: 25.9 / 25.0 / 25.8) |
| 16K | 24.8 | 25.4 (1 run) |
| 32K | 24.0 | 21.7 (1 run) |

| Decode, chat | Stock | Tuned | Splash |
|---|---:|---:|---:|
| tokens per cycle | 2.31 | 2.29–2.34 | 3.83 |
| ms per cycle | 81.9 | 88.9–89.8 | 68.4 |
| drafts accepted | 59.5% | 55.5–56.5% | – |

On prose the drafter is right only about half the time, so verifying all 9 positions adds cost without
adding accepted tokens. The verify cap (8+1) is what separates oMLX from Splash here, and no setting
changes it.

Single-run probes (kept for the record; they misled me into the +32% claim):

| oMLX setup | TG 1K | TG 8K | tokens/cycle | ms/cycle |
|---|---:|---:|---:|---:|
| adaptive, BF16 KV (stock) | 31.5 | 27.0 | 2.36 | 80.1 |
| full verification, BF16 KV | 35.8 | 26.6 | 2.67 | 87.6 |
| full verification + affine8 KV | 36.3 | 35.7 | 3.03 | 86.8 |
| adaptive + affine8 KV | 29.0 | 26.5 | 2.42 | 89.7 |

### oMLX GUI benchmark (in-process, best case for drafting)

Final settings (acceleration flags: DFlash with `meta-models_Muse-Glimmer-1.5-30B-assistant`, Affine8 KV 8-bit),
also in [`results/omlx-gui-tuned.txt`](results/omlx-gui-tuned.txt):

```
Benchmark Model: meta-models_Muse-Glimmer-1.5-30B-oQ8e
Engine: Auto
Context: Code (Python)
================================================================================

Single Request Results
--------------------------------------------------------------------------------
Test                                TTFT(ms)    TPOT(ms)        PP TPS        TG TPS      E2E(s)    Throughput    Peak MLX
PP1024/TG128                           990.4       23.06  1033.9 tok/s    43.7 tok/s       3.921   293.8 tok/s    38.22 GB
PP4096/TG128                          3939.3       25.93  1039.8 tok/s    38.9 tok/s       7.236   583.8 tok/s    38.64 GB
PP8192/TG128                          9029.7       12.91   907.2 tok/s    78.1 tok/s      10.671   779.7 tok/s    38.67 GB
PP16384/TG128                        18810.8       11.69   871.0 tok/s    86.2 tok/s      20.297   813.5 tok/s    38.75 GB
PP32768/TG128                        39544.3       22.27   828.6 tok/s    45.3 tok/s      42.375   776.3 tok/s    38.86 GB

Continuous Batching
PP1024 / TG128
--------------------------------------------------------------------------------
Batch           TG TPS   Speedup        PP TPS    PP TPS/req    TTFT(ms)      E2E(s)
1x          43.7 tok/s     1.00x  1033.9 tok/s  1033.9 tok/s       990.4       3.921
2x          34.7 tok/s     0.79x   850.6 tok/s   425.3 tok/s      2300.5       9.699
4x          62.9 tok/s     1.44x   818.8 tok/s   204.7 tok/s      4851.8      12.988
```

Before tuning (DFlash only, adaptive verification, BF16 KV), the same benchmark gave TG 38.5 / 35.1 / 56.5 /
68.0 / 46.7 tok/s at 1K / 4K / 8K / 16K / 32K and 35.0 / 64.3 tok/s at 2× / 4× batch.

### Real use (mycli agentic coding)

oMLX 0.8.7, tuned settings, oQ8e (from `~/.omlx/logs/server.log`):

| Output | Requests | TG |
|---|---|---:|
| tool calls (edits, file writes) | 114–6,304 tokens, prompts 3–10K | **39–65 tok/s** |
| text replies (`finish_reason=stop`) | 15–173 tokens, prompts 2.7–10K | 25–34 tok/s |

Splash 1.9.0, same drafter (from Splash's per-request log lines):

| Checkpoint | Requests | TG | tokens/cycle | time to first token |
|---|---|---:|---:|---|
| official INT4 | 7, outputs 24–3,067 tokens, prompts 2.7–9.7K | **95–141 tok/s** | 3.9–5.7 | 2.1 s cold, **64–407 ms** when the prompt prefix is cached |
| DERISKED oQ8e | 6, outputs 20–2,474 tokens, prompts 2.7–6.5K | **70–83 tok/s** on outputs ≥295 tokens, 47–62 on short ones (20–89) | 2.9–5.1 | 2.1 s cold, **97–424 ms** cached |

Splash's prefix cache reuses almost the whole conversation between agent turns, which matters as much as
decode speed for how fast an agent feels; the HTTP harness deliberately defeats it with a random prefix.

The BF16 release with the same drafter: 32 tok/s on a short code prompt (oQ8e: 58), ~62 GB loaded.

## INT4 MLX repack x-ray

oMLX 0.8.7 can't load Meta's packed INT4 (no PR for it; oMLX's Splash engine can, from `main`, PR #6681).
The oMLX path is a third-party MLX repack, `seudonym/Muse-Glimmer-1.5-30B-QAD-INT4-MLX-4bit@08e9b81` and
its drafter `…-QAT-INT4-DFlash2-MLX-4bit@dc2988f`, so it was checked against Meta's files before use with
[`int4-audit/xray`](int4-audit/xray), written from Meta's `packed_quant_config.json` rather than the
uploader's converter:

| Check | Result |
|---|---|
| download integrity (SHA-256 vs hub) | all files match |
| static scan ([`static_scan.py`](../../scripts/static_scan.py)) | clean: structure OK, no NaN/Inf, no payload signatures, no low-byte outliers |
| custom code / remote code | none (`auto_map` absent); bundled converter uses only numpy, mlx and file I/O |
| tokenizer, chat template, generation/processor config | byte-identical to Meta's |
| quantization codes | identical in all 718 target and 36 drafter modules, same row order |
| everything else | byte-identical (2 drafter codebooks only renamed with `.weight`) |
| dequantized weights | scales/biases stored as BF16 instead of FP16: ≤⅛ quantization step on the language model, ≤1 step on the 100 vision int8 layers (−128·scale bias) |

Verdict: faithful, safe to use; "lossless" is slightly overstated. Reports: [`int4-audit/`](int4-audit/).

## Blackfrost-Research DERISKED: preparation

[`Blackfrost-Research/Muse-Glimmer-1.5-30B-DERISKED@6161a64`](https://huggingface.co/Blackfrost-Research/Muse-Glimmer-1.5-30B-DERISKED)
is a refusal-removal edit of the stock BF16 (`@4bc2b40`) with Blackfrost's curvature-weighted DWM, published with
its full recipe (`DWM_RECIPE/`: direction bank, run config, evidence). Because the method and recipe are public,
it got a light check, not the full x-ray: is the release exactly the edit the card describes?

| Check | Result |
|---|---|
| download integrity (SHA-256 vs hub, every file) | all match ([`derisked-hash.log`](derisked-audit/derisked-hash.log)) |
| tensors vs stock BF16, raw byte compare ([`quick_diff.py`](derisked-audit/quick_diff.py)) | **exactly 70 changed**: 35 `mlp.down_proj` + 35 `self_attn.o_proj`, layers 13–47, as the card states ([`derisked-quickdiff.log`](derisked-audit/derisked-quickdiff.log)) |
| everything else | the other 1,366 tensors byte-identical: vision tower, norms, embeddings, `lm_head`, layers 0–12 and 48–51 (incl. the DFlash2 drafter's tap layer 49) |
| tokenizer, chat template, `config.json`, processor config | identical to stock |
| `generation_config.json` | temperature **0.9** instead of 1.0: Blackfrost's calibrated operating temperature (their LT-01) |

Because the drafter's tap layers are untouched, the vanilla BF16 `-assistant` is used as the drafter.
Preparation: oQ8e in oMLX from the BF16, then standalone Splash (oMLX 0.8.7 drafts ~2× less per cycle, see above):

```sh
splash serve --model meta-models/Muse-Glimmer-1.5-30B \
  --model-dir ~/AI/models/llms/Blackfrost-Research_Muse-Glimmer-1.5-30B-DERISKED-oQ8e \
  --draft-model ~/AI/models/drafters/meta-models_Muse-Glimmer-1.5-30B-assistant \
  --language-only --offline --sampling-default temperature=0.9
```

Splash takes its sampling defaults from its built-in Glimmer profile (temperature 1.0), not from the model's
`generation_config.json`; `--sampling-default temperature=0.9` applies Blackfrost's value.

**Results.** oMLX GUI benchmark, same settings on both (DFlash with the vanilla BF16 drafter, full verify,
affine8 KV), single runs:

| TG tok/s | 1K | 4K | 8K | 16K | 32K | 2× batch | 4× batch |
|---|---:|---:|---:|---:|---:|---:|---:|
| vanilla oQ8e | 43.7 | 38.9 | 78.1 | 86.2 | 45.3 | 34.7 | 62.9 |
| DERISKED oQ8e | 46.9 | 48.9 | 66.7 | 85.9 | 40.6 | 34.8 | 63.3 |

Prefill (1,034 → 811 tok/s from 1K to 32K) and memory (38.2–38.9 GB) are identical; decode differs within
single-run noise. On Splash the vanilla drafter keeps 4.3–5.1 tokens per cycle on longer code outputs (vanilla
INT4: 3.9–5.7), so the edit, which leaves the drafter's tap layers alone, doesn't hurt drafting.

## Gotchas

- **The drafter is DFlash2, not MTP.** The checkpoint has no MTP head. The `-assistant` repo is a
  separate drafter (`DFlash2DraftModel`, block 16, target layers 1/13/25/37/49), shipped with
  `model_type: qwen3`. oMLX's VLM MTP only takes Gemma 4 / Qwen drafters; use DFlash.
- **The oMLX GUI hides this drafter.** Its DFlash dropdown lists only `muse_glimmer_assistant` types or
  names containing "dflash". The server supports it (`dflash_compatible: true`): set it via the API.
- **`dflash_block_size: 16` still loads as `block=9`.** oMLX 0.8.7 caps verification at 8 drafts + 1.
- **One run proves nothing for speculative decoding.** Each request starts with a random ID, so the model
  writes a different reply and acceptance swings by ±30%. Repeat at least 3× before believing a gain.
- **Meta's INT4 is packed (`fractional_q4`, group 256).** Splash 1.9.0 reads it natively; oMLX 0.8.7's
  own engine can't. Splash only takes BF16 drafters (it quantizes them itself).
- **oMLX 0.8.7's Splash engine refuses Glimmer** (fixed on `main` by PR #6681).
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
