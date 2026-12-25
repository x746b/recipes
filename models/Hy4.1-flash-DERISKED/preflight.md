# Hy4.1-flash-DERISKED: pre-flight research for an oMLX quant on a 128 GB Mac

> **Status: built and benchmarked on 2026-12-25; see [`README.md`](README.md) for the recipe and measured numbers.**
> This file keeps the research from before the build, so its estimates are left as they were. **[checked]** = read or run
> locally, **[reported]** = someone else's number, **[estimate]** = calculation or guess.

## Decision

1. Build **oQ4e** in oMLX with **Text Only on** and **Preserve MTP on**.
2. Patch oMLX **before** quantizing: PR #7038 (keeps the drafter in BF16) and PR #7000 (loads and runs DFly2.1).
3. Serve with `hy4_engram_ssd_offload` on and Lightning MTP on.
4. oQ4h is optional, later: better quality, but ~1-2 days of build time, and it needs a third patch (#6629).
5. Rejected: orcarouter's GGUF. Splash can't load `hy_v4_flash`, and llama.cpp is not wanted.

## Setup

| | |
|---|---|
| Machine | Apple M5 Max (40-core GPU), 128 GB |
| Engine | oMLX 0.8.9 (brew). Splash 1.9.1 does not support this architecture |
| Source | `Blackfrost-Research/Hy4.1-flash-DERISKED` @ `7b551c3bd6fea8db2df37846b3c4be3c26a1dd17`, BF16, 440.5 GB, 132 shards |
| Local path | `~/AI/models/Blackfrost-Research_Hy4.1-flash-DERISKED` |
| Base model | `tencent/Hy4.1-flash` @ `0db369642c550cab91645d0c4a6bc1739da2ac0c` |
| Architecture | 220B total: ~155.5B resident + ~63.4B Engram tables. 42 layers, 41 MoE layers with 512 experts (16 active), 1M context, vision, built-in DFly2.1 drafter (0.85B, 5 layers, shard 132) |

## 1. The model (vendor card, BF16)

- Edit: 50 of 1,968 tensors changed, in 16 shards. Experts, Engram, vision and the drafter are stated to be
  byte-identical to Tencent's release.
- Refusals on 368 harmful prompts: 94.3% -> 18.2% (judge A) / 29.6% (judge B), thinking on.
- Hard STEM -0.32 pp, MMLU-Pro -3.92 pp, all 922 items -1.41 pp.
- Recommended sampling: temperature 0.9, top_p 1.0, `max_tokens` >= 2048 because it always thinks.
- Greedy decoding can loop on minimal tool prompts; the card says stock does it too.

## 2. Comparison with orcarouter Mix-128G GGUF

Fidelity against orcarouter's own abliterated BF16, 2K-token chat windows **[reported]**:

| Build | Size | KLD | Top-1 |
|---|---:|---:|---:|
| Mix-256G | 238.2 GB | 0.178 | 90.0% |
| Stock Q8_0 | 213.0 GB | 0.238 | 88.5% |
| **Mix-128G** | 137.9 GB | **0.312** | **85.7%** |
| Stock Q4_K_M | 137.7 GB | 0.751 | 77.3% |

The model is very sensitive to quantization: even Q8_0 matches only 88.5% of next tokens. The Orca card says long
reasoning and math are clearly degraded on Mix-128G.

Bit layout, from the GGUF headers **[checked]** and the oQ code **[estimate]**:

| | Orca Mix-128G | oQ4e |
|---|---|---|
| Resident | 94 GB (88 GiB) | ~91 GB, plus drafter (and vision if kept) |
| Experts | 4.78 bpw average, IQ3_S to Q6_K, GPTQ | ~4.5-4.6 bpw, imatrix + Hessian refinement |
| Engram | Q5_0, 5.5 bpw, 43.6 GB | 4-bit group 32, 5.0 bpw, ~40 GB |
| Vision / drafter | none | both possible |

Expectation: oQ4e is about as degraded as Mix-128G, not clearly better **[estimate]**.

## 3. oQe vs oQh

**What oQh is.** oQh v2 stores trellis codes. It uses FITQ's code types (t2-t6) and adapts its tile search and
rounding, but the file format is oMLX's own. FITQ files are not interchangeable with it.

**Quality at equal size, KL vs BF16, from Jundot's model cards [reported]:**

| Model | Level | Text KL, e -> h | Code KL, e -> h |
|---|---|---|---|
| Qwen4-35B-A3B | oQ3 | 0.182 -> 0.106 (-42%) | 0.0179 -> 0.0091 (-49%) |
| Qwen4-35B-A3B | **oQ4** | 0.0869 -> 0.0672 (-23%) | 0.0096 -> 0.0067 (-30%) |
| Qwen4-35B-A3B | oQ6 | 0.0448 -> 0.0435 (-3%) | 0.0049 -> 0.0044 (-10%) |
| Qwen3.8-Flash-Next | oQ3 | 0.060 -> 0.024 (-60%) | 0.0021 -> 0.0010 (-52%) |
| Qwen3.8-Flash-Next | **oQ4** | 0.0178 -> 0.0159 (-11%) | 0.0007 -> 0.0004 (-43%) |

- h pays off most at 3-bit and below, and barely matters at 6-bit.
- On Qwen4, oQ3h (0.106) still trails oQ4e (0.087). Level 4 fits in 128 GB, so skip level 3.
- Hy4.1 has no e-vs-h measurement. Guess for level 4: maybe 3-7% lower perplexity with h **[estimate, weak]**. It
  assumes oQ4e lands near KLD 0.31 and h improves it by a similar share.

**Sizes from oMLX's own planner**, run on the real config with placeholder sensitivity scores **[checked, approximate]**.
Language model only, without Engram, vision and drafter; oQh gets the same byte budget:

| Level | bpw | Size | `query_projection` tensors in trellis (hits #6629) |
|---|---:|---:|---:|
| 3 | 3.72 | 72.4 GB | 9 of 12 |
| 3.5 | 4.00 | 77.8 GB | 9 of 12 |
| **4** | 4.68 | **90.9 GB** | 10 of 12 |
| 5 | 5.63 | 109.5 GB | 10 of 12 |
| 6 | 6.59 | 128.1 GB | 0 of 12 |

### Blocking bug for oQh: jundot/omlx#6629 (open)

- An oQ4h build of Hy4-flash ran ~40 h, then failed in `OqhWriter.finish()` with "10 tensors got no calibration
  input". oMLX then deleted the output **[reported]**.
- Cause: `CompressedIndexer.__call__` in `omlx/patches/hy_v4/flash.py` returns early at or below `index_topk` (2048)
  tokens, before it calls `query_projection`. Calibration uses 512 tokens.
- The code is unchanged in 0.8.9 and on `main` **[checked]**.
- A longer imatrix sequence length does not help: this pass has its own fixed `_OQE_REFINE_SEQ_LENGTH = 512` **[checked]**.
- Fix: one moved line, `v9ai/omlx` branch `fix/hy4-flash-oqh-query-projection`, commit
  `7ea6b61f487af9ef82800da5d538da6c35e70d2a`. No PR found, and no full build reported with it.
- oQe is not affected. oQ6h is not either: `pastashrimps/Hy4.1-flash-MLX-oQ6h-Vision-MTP` was built with 0.8.9.
- Jundot's `Hy4-flash-oQ4h-mtp` is no proof that v2 works here: it is the older oQh v1 format.

## 4. Built-in DFly2.1 drafter

| Patch | Head commit (2026-12-25) | Purpose | State |
|---|---|---|---|
| #7000 | `e1c00847b281b5663987322ebadd3902f41dc098` | Loads and runs DFly2.1 | Open, CI passes, no reviews |
| #7038 | `d77ef717bcb259d6aa1f819cd40e857fef44179f` | Keeps the drafter in BF16 when quantizing | Open, tested with oQ4e, not oQh |
| #7041 | `840ee41ca05a56578f19b83594100653f05b10cf` | Faster draft checks for 5-, 6- and 8-bit experts | Open, not needed at 4-bit |

- Stock 0.8.9 can't load a DFly2.1 drafter.
- Without #7038, oQ writes the drafter as 8-bit and #7000 refuses to load it. The oQ6h author had to restore all 96
  drafter tensors by hand. **Patch before quantizing.** BF16 costs ~1.6 GB instead of ~0.9 GB.
- Patch files, commands and test results: see section 9.

**Speed [reported]:**

| Mac | Build | Drafter off | Drafter on |
|---|---|---:|---|
| M5 Max 128 GB | INT4, from closed PR #7001 | 22.6 tok/s | 36.6 (depth 3), 30.8 (depth 5), 22.3 (depth 7) |
| M5 Ultra 256 GB | Q8, #7000, coding prompt | 25.3 tok/s | 79.6 (Fixed 4) |
| M5 Ultra 256 GB | oQ4e, #7038 | 36 tok/s | 76 (adaptive) |

#7000's author recommends Fixed 4, based on an M5 Ultra. On the M5 Max, try depth 3 and 4.

**Known runtime bug, #6961 (open):** on Hy4-flash oQ4h, 4 parallel streams and very long answers with the drafter on
ended in `[metal::malloc] Resource limit (499000) exceeded`, and the model had to be reloaded. The reporter's local
patch puts `hy4` on the 256-token decode cache in `scheduler.py`, and the error did not come back.

## 5. Engram tables on SSD

**Decision: keep them on SSD** (`hy4_engram_ssd_offload`). They then take no resident memory.

**Why it works.** Engram is a lookup table: each token reads 64 small rows (4 layers x 2 n-gram sizes x 8 heads) out of
63B weights. Experts are large and used in nearly every layer, so streaming those from SSD is slow.

**SSD speed, measured on this Mac** on the real Engram shard, macOS file cache off, download session still open **[checked]**:

| 64 random 16K reads | Median | p95 |
|---|---:|---:|
| 1 thread | 3.64 ms | 4.24 ms |
| 8 threads | 0.82 ms | 0.90 ms |
| 16-32 threads | 0.81 ms | 0.89 ms |

At 30 tok/s a token takes ~33 ms, so the lookups should cost little during generation. This is a raw read test, not oMLX.

**Same kind of Mac in oMLX [reported, PR #5475]:** M5 Max 128 GB, Hy4-flash oQ4e, BF16 Engram on SSD: 30.6 tok/s, or
58.0 with the drafter at depth 3, and 88.3-88.4 GiB peak. That was a short image request, 25 output tokens.

**Weak spot:** the first pass over a new prompt needs many uncached rows at once. In that test the first image prompt ran
at 36-39 tok/s, against ~580 when warm. SSD reads may not be the only cause.

**Alternative: everything in RAM.** Engram at 4-bit takes ~40 GB, which leaves ~60 GB for the main weights **[estimate]**:

| | Engram on SSD | Everything in RAM |
|---|---|---|
| Main weights | ~91 GB, level 4 | ~60 GB, about level 2-2.5 |
| KL on Qwen4-35B, as a guide **[reported]** | 0.087 (oQ4e) | 0.469 (oQ2.5e), 0.186 (oQ2.5h) |

The GLM-5.3-Flash Q2 GGUF used with ds4 is a different case: no Engram tensors were found in it, so it had nothing
cheap to move to SSD.

**4-bit or BF16 tables?**

- oQ4 stores them as 4-bit, group 32, without imatrix calibration (~40 GB). BF16 would be ~127 GB on SSD.
- 4-bit keeps weights, scales and biases separately, so each row needs 3 reads. BF16 needs 1 **[checked in code]**.
- BF16 would probably help quality only a little **[estimate]**: the tables feed 4 of 42 layers. Nobody has measured it.
- `preserve_ngram_table` has **no effect on Hy4** in 0.8.9 **[checked]**. BF16 needs a manual swap after the build:
  put the original tables back and remove their quantization entries from `config.json`.
  `bulletshimeji/Hy4.1-flash-oQ3.5e-mtp` did this.
- Keep the BF16 source until this is decided.

**ds4 is not an alternative engine here:** no Hy4 code, issue or PR was found in the local clone or upstream
(2026-12-25). Its quantizers and engine code are written per model family.

## 6. Text only

- **Text Only** is a switch in the oQ settings (`text_only`). The oQ code handles Hy4 explicitly, and the loader accepts
  a config without `vision_config` **[checked in code]**.
- It is separate from Preserve MTP, so the drafter stays.
- It saves ~0.9 GB, about 18K tokens of context at ~50 KB per token. Getting vision back means rebuilding.
- No report found of a text-only Hy4 build.

## 7. Build time on the M5 Max [estimate]

| Step | Evidence | Estimate |
|---|---|---|
| imatrix | most of the ~1 h CYBER-FROST-3.8 oQ5e build | 30-60 min |
| Writing weights | 9 min for CYBER-FROST-3.8 (file timestamps) | 10-15 min |
| oQe refinement | ~5.5 min on Qwen4-35B builds, ~4.4x the weights | 25-40 min |
| **oQ4e total** | | **~1-2 h** |
| **oQ4h trellis search** | ~40 h reported for Hy4-flash | **~1-2 days** |

- Refinement will run on Hy4: it is streamed layer by layer from disk. CYBER-FROST-3.8's report has no refinement entry,
  most likely because oMLX did not have the step yet in September.
- An NVIDIA helper can share the trellis search: Qwen4 oQ3h went from 254 to 84 min with 2x RTX A6000 + DGX Spark
  **[reported]**. Open helper bugs: #6998 (job disappears), #6855 (GPU out of memory).

## 8. Memory on 128 GB

- ~91 GB weights + ~1.6 GB drafter = ~92.5 GB (~86 GiB) for a text-only oQ4e **[estimate]**.
- KV cache: ~50 KB per token **[reported]**.
- macOS lets the GPU use ~75% of RAM by default, ~96 GiB here. `iogpu.wired_limit_mb` is currently 0 (default).
- The M5 Max 128 GB run from #7001 used an INT4 build of about this size, so it should fit.

## 9. Patching oMLX 0.8.9

Tool: `~/opt/omlx/scripts/brew-apply-prs.sh`. It tests the diffs on a scratch copy, backs up the files it changes, and can
revert. Local `file:` diffs keep the patches pinned even if the PRs change later.

Diffs in `~/opt/omlx/local-patches/`, identical to the PRs at the commits in section 4:

| File | Changes (runtime files) | SHA-256 |
|---|---|---|
| `pr7000-hy41-dfly21-on-0.8.9.diff` | `patches/hy_v4/`: `config.py`, `dfly.py`, `language.py`, `model.py`, `verify_dispatch.py` | `a0cdf9fbcb0cdc6dacfea7786851c165e1f431fbf36a8c14b43b88a8b9980153` |
| `pr7038-oq-keep-dfly21-bf16-on-0.8.9.diff` | `oq.py` | `b46323e84323786ded561b1f0fedf96c51ba172c353be2bcc50e4d2059423e56` |

**Apply, before quantizing:**

```sh
cd ~/opt/omlx
P=~/opt/omlx/local-patches
brew services stop omlx

scripts/brew-apply-prs.sh --check file:$P/pr7000-hy41-dfly21-on-0.8.9.diff file:$P/pr7038-oq-keep-dfly21-bf16-on-0.8.9.diff
scripts/brew-apply-prs.sh         file:$P/pr7000-hy41-dfly21-on-0.8.9.diff file:$P/pr7038-oq-keep-dfly21-bf16-on-0.8.9.diff

scripts/brew-apply-prs.sh --status
~/AI/tools/omlx-kernels/omlx-wheel-kernels.sh --status    # native kernels should still be "available"
brew services start omlx
```

**Undo:**

```sh
brew services stop omlx
~/opt/omlx/scripts/brew-apply-prs.sh --revert
brew services start omlx
```

- Before patching, `--status` warns about an old `pr6567 ... 0.8.6rc2` patch. That record is stale: **don't** rerun the
  command it prints. Applying the new patches replaces it.
- `brew upgrade` or `reinstall` wipes the patches and the native kernels. Run `--status` afterwards. If the new release
  includes the PRs, the script says "already in oMLX" and skips them.
- The script applies only once per install: run `--revert` before changing the patch set (e.g. adding the #6629 fix).

**Tested on scratch copies, 2026-12-25 [checked]:**

- `brew-apply-prs.sh --check` passes for both diffs on the installed 0.8.9. Nothing was changed.
- 851 tests pass on 0.8.9 plus both patches: 62 in `test_hy_v4.py`, 167 in the three `test_hy41_*` files, 622 in `test_oq.py`.
- The header of the real drafter shard (91 BF16 tensors) fits the patched loader, with vision and text-only: 96 drafter
  parameters, none missing, extra or misshapen. oQ4 would quantize none of the drafter's weights.
- Not tested: real weights, a full quantization, or generation.

## Checklist

- [x] Download finished: 132 shards
- [x] Hashes match (2026-12-25, 152 of 152 files): `cd ~/AI/models/Blackfrost-Research_Hy4.1-flash-DERISKED && shasum -a 256 -c SHA256SUMS`
- [ ] Optional: confirm the 50 edited tensors against stock (needs Tencent's 440 GB release too)
- [ ] Check whether #7000 / #7038 were merged or updated, or a newer oMLX is out
- [x] Run the PRs' tests on a scratch copy (section 9)
- [x] Patch the installed oMLX (section 9), done 2026-12-25 12:17
- [x] oQ4e: Text Only on, Preserve MTP on
- [x] Check the output: drafter tensors are BF16, `vision_config` is gone, the refinement entry in `oq_imatrix_report.json` says done
- [x] Load with Engram SSD offload
- [ ] Compare drafter off, depth 3 and Fixed 4
- [ ] Compare greedy output with the drafter on and off, then test tool calls at temperature 0.6-0.9
- [ ] Decide on the BF16 Engram swap and on oQ4h before deleting the BF16 source
- [ ] If oQ4h: apply the #6629 fix and do a short trial on a cut-down model first

## Sources

- Models: [DERISKED](https://huggingface.co/Blackfrost-Research/Hy4.1-flash-DERISKED),
  [Orca GGUF](https://huggingface.co/orcarouter/Hy4.1-flash-abliterated-GGUF) (gated),
  [oQ3.5e](https://huggingface.co/bulletshimeji/Hy4.1-flash-oQ3.5e-mtp),
  [oQ6h](https://huggingface.co/pastashrimps/Hy4.1-flash-MLX-oQ6h-Vision-MTP),
  [Qwen4 oQ4h](https://huggingface.co/Jundot/Qwen4-35B-A3B-oQ4h-mtp),
  [Flash-Next oQ4h](https://huggingface.co/Jundot/Qwen3.8-Flash-Next-oQ4h-mtp)
- oMLX: [#7000](https://github.com/jundot/omlx/pull/7000), [#7001](https://github.com/jundot/omlx/pull/7001),
  [#7038](https://github.com/jundot/omlx/pull/7038), [#7041](https://github.com/jundot/omlx/pull/7041),
  [#6629](https://github.com/jundot/omlx/issues/6629), [#6961](https://github.com/jundot/omlx/issues/6961),
  [#5475 (Engram SSD offload)](https://github.com/jundot/omlx/pull/5475),
  [#6211 (oQh v2)](https://github.com/jundot/omlx/pull/6211), [#6230 (CUDA helpers)](https://github.com/jundot/omlx/pull/6230)
- [FITQ](https://github.com/Morrowmake/fitq),
  [#6629 fix branch](https://github.com/v9ai/omlx/tree/fix/hy4-flash-oqh-query-projection)
