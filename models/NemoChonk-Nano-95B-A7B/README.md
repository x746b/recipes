# Mistral 5 Nano (NemoChonk-Nano-95B-A7B-Preview) on Apple Silicon with oMLX

> **Update 2026-12-19: oMLX 0.8.7 makes the patch unnecessary.**
>
> [oMLX 0.8.7](https://github.com/jundot/omlx/releases/tag/v0.8.7) is 0.8.6 final plus two
> NemoChonk hotfixes. It ships everything that Step 2 backports: #6567, the `[IMG]` /
> prefix-cache fix and the speed PRs #6580, #6583, #6593 and #6581. Its `mistral_large5`
> package is byte-identical to the backport except for one hotfix line in `gdp.py`.
>
> - **Skip Step 2.** Run `brew update && brew upgrade omlx`. The upgrade replaces the patched
>   files, so there is nothing to revert. Don't re-apply the rc2 diff on 0.8.7 or later. A
>   `brew-apply-prs.sh --status` warning that suggests a rerun is stale and can be ignored.
> - **Step 3 still applies.** Upstream still builds these models only with oQ (oQ3–oQ4). For
>   an 8-bit trunk, use the convert.py kit with `fix_quant_config.py`. Builds made with this
>   recipe load on 0.8.7 unchanged, with no re-conversion.
> - **New in 0.8.7:**
>   - **Reasoning levels** (#6607): the server maps `reasoning_effort` to the trained levels.
>     `off`, `none` and `minimal` become `low`, `medium` becomes `high`, and `xhigh` becomes
>     `max`. The admin API reports `low` / `high` / `max`. Clients that send `none` no longer
>     get default-length thinking.
>   - **Long-prompt memory fix** (#6605): with the SSD cache tier off, each 2k-token prefill
>     snapshot held ~2.2 GB until long prompts aborted. Not triggered with the SSD cache on.
> - **Speed is unchanged.** DERISKED build, oMLX bench "Code (Python)", MTP on, M5 Max:
>
>   | Test | PP tok/s 0.8.7 | PP tok/s backport | TG tok/s 0.8.7 | Peak |
>   |---|---|---|---|---|
>   | PP1024/TG128 | 2,742 | 2,664 | 88.1 | 56.4 GB |
>   | PP4096/TG128 | 3,145 | 3,259 | 83.3 | 57.8 GB |
>   | PP8192/TG128 | 3,154 | 3,266 | 187.7 | 57.8 GB |
>   | PP16384/TG128 | 2,995 | 3,109 | 114.2 | 58.0 GB |
>   | PP32768/TG128 | 2,818 | 2,916 | 84.7 | 58.7 GB |
>
>   Prefill is within ±4% of the backport. Batching at 1x / 2x / 4x gives 88 / 116 / 176 tok/s
>   (backport 110 / 118 / 178). Single-stream TG varies with MTP acceptance: 188 tok/s at 8k
>   is one lucky run, not a speed-up.
>
> The rest of this recipe documents the original 0.8.6rc2 route and is kept for reference.

`mistralai/NemoChonk-Nano-95B-A7B-Preview` was released on 2026-12-17: 95.2B total /
6.7B active parameters, text and image input, 1M-token context and a built-in depth-3 MTP
head. Mistral ships it only in its own format, and no oMLX release could load it.

This recipe runs it on Homebrew oMLX 0.8.6rc2 with a backport of the upstream support. The
model is converted to MLX without re-quantizing its MXFP4 experts.

> **Result (M5 Max, Lightning MTP on):**
>
> - **Prefill:** 2,660 tok/s at 1k, 3,270 tok/s at 8k, 2,920 tok/s at 32k.
> - **Generation:** 110 tok/s at 1k, 83–121 tok/s up to 32k.
> - **Memory:** 56–59 GB peak.
> - **Conversion:** 12–18 s; 63.3 GB → 58.4 GB.
> - Also covered: Blackfrost's refusal-removed **DERISKED** finetune, audited tensor by
>   tensor. It is exactly as described, gives identical speed, and complied with 14/14
>   red-team prompts (stock: 8 complied, 4 refused).

---

## Setup

| | |
|---|---|
| Machine | Apple M5 Max (40-core GPU), 128 GB, macOS 26.7.3 |
| Server | [oMLX](https://github.com/jundot/omlx) 0.8.6rc2 (Homebrew) + backport patch from [x746b/omlx](https://github.com/x746b/omlx) |
| Source | `mistralai/NemoChonk-Nano-95B-A7B-Preview` @ `9cd610c3f4de49ebdaed5ca745acee74757713d6` (63.3 GB) |
| Served build | `mistralai_NemoChonk-Nano-95B-A7B-Preview-mxfp4-a8-mtp` (58.43 GB) |
| License | Mistral 5 Ecosystem Open-Weight License, not gated |

---

## Step 0: What is in the release

- **Mistral format only:** `consolidated-*.safetensors`, `params.json`, `tekken.json`. There
  is no `config.json` or `tokenizer.json`.
- **Already at release precision:**
  - Trunk: FP8 e4m3 with power-of-two scales per 32 weights (effectively MXFP8), plus some BF16.
  - Routed experts: MXFP4.
  - There is no BF16 master, so oQ has nothing to gain.
- **Hybrid architecture**, 72 sublayers:
  - 32 gated delta-product (linear attention) layers
  - 8 sparse MQA layers with a DSA indexer
  - 28 MoE layers (512 experts, top-10, latent 768-dim, one shared expert)
  - 4 dense layers
  - 3 residual streams
  - Pixtral vision encoder
- **Native MTP:** one draft layer, run 3 times per step.
- **Small KV cache:** only 8 layers keep one, with one KV head each.

---

## Step 1: Download and verify

```sh
HF_HUB_DISABLE_XET=1 hf download mistralai/NemoChonk-Nano-95B-A7B-Preview \
  --revision 9cd610c3f4de49ebdaed5ca745acee74757713d6 \
  --local-dir ~/AI/models/mistralai_NemoChonk-Nano-95B-A7B-Preview
```

```text
f7a6ffbcbe96242076b318ede8d13e9e38564722a32408d8518a8120ba25ba3e  consolidated-00001-of-00004.safetensors
6b7d762f3d42c0814af95b8072eeb80cf6fdf84bce5a11872cc76d8d7b5f156e  consolidated-00002-of-00004.safetensors
c223213ae9037270e62d21d140c9df7dea0811c7f7cd5586b2cb1eeb59e3e1c5  consolidated-00003-of-00004.safetensors
259048d286b6ba23b26c9664336be73976a7d9f296ac975420152c9a26b5bf54  consolidated-00004-of-00004.safetensors
27aeaa4a09f008272de4fb4636d39e11822ac0fe6b6c7431344a191d8f1bb70c  tekken.json
```

`shasum -a 256 -c nemochonk.sha256` reports all five files as OK.

---

## Step 2: Patch oMLX 0.8.6rc2

Support landed as [jundot/omlx#6567](https://github.com/jundot/omlx/pull/6567)
(`mistral_large5`, merged 2026-12-18 as `89611ae6`). Speed-up PRs followed the same day.
None of it is in a release yet. `main` is 94 commits ahead of rc2, but everything this
work depends on (NAX kernels, `quant_matmul`, `sparse_index`, `m5_gather_qmm`,
`moe_routes`, `qwen35_verify_qmm`) is already in rc2 and unchanged.

**What the patch contains:**

| Commit | What |
|---|---|
| #6567 @ `3f5a9865` | model package (the day-one patch, rebased onto rc2) |
| `fb9b3ef6` | keeps the text prefix cache and `[IMG]` tokens on image turns |
| `e8041aff` | merged loader and chat template; **without** the oQ export (`mistral_large5/oq.py`) |
| #6580 `6b0e48dd` | MTP verify, rollback, sparse attention and wide-residual kernels |
| #6583 `0f078584` | decode on NAX GPUs (M5), fused MXFP4 + ReLU², 8-bit affine head |
| #6581 `a41aff67` | Memory Saving option to skip the vision encoder |
| #6593 `03e754ba` | token-step GDP prefill kernel, compiled router and expert combine |

**How it was built:** each commit was ported onto rc2 in a worktree with
`git show <sha> -- omlx | git apply --3way`. The only conflict was two import lines in
`patches/deepseek_v41/loading.py`.

**Result:** the `mistral_large5` package is byte-identical to `main`, minus `oq.py`.
25 files changed.

**Tests:** `main`'s `test_mistral_large5.py`, plus model discovery and the output parser,
run with Homebrew's Python: **345 / 348 passed.**
- 2 failures test the oQ export, which is deliberately left out.
- 1 failure uses a `vlm.py` helper from the unrelated refactor #5302. The fix behind it was
  checked directly.

**Apply** (stop the server first):

```sh
git clone https://github.com/x746b/omlx ~/opt/omlx && cd ~/opt/omlx
P=local-patches/pr6567-merged-perf-on-0.8.6rc2.diff
scripts/brew-apply-prs.sh --check file:$P
scripts/brew-apply-prs.sh file:$P
scripts/brew-apply-prs.sh --status    # undo: scripts/brew-apply-prs.sh --revert
```

- **Backups** go to the Cellar (`libexec/.omlx-prs`).
- **A `brew upgrade` replaces the patch.** Once a release contains this work, drop it.
- **Day-one alternative:** `local-patches/pr6567-mistral_large5-on-0.8.6rc2.diff` (PR at
  `3f5a9865` only) still works. It is the fallback.

---

## Step 3: Convert to MLX (no oQ)

The merged code removed the PR's `convert.py`. Upstream now builds these models only with
oQ, capped at oQ4 because the experts are already MXFP4, which makes the always-active
trunk mostly 4-bit. To keep the release weights, this recipe uses the PR's converter,
saved as a kit in
[`local-patches/mistral_large5-convert/`](https://github.com/x746b/omlx/tree/main/local-patches/mistral_large5-convert):

```sh
~/opt/omlx/local-patches/mistral_large5-convert/run_convert.sh \
  --src ~/AI/models/mistralai_NemoChonk-Nano-95B-A7B-Preview \
  --dst ~/AI/models/llms/mistralai_NemoChonk-Nano-95B-A7B-Preview-mxfp4-a8-mtp \
  --trunk-bits 8
```

| | Mistral release | MLX build |
|---|---|---|
| Routed experts | 14,336 MXFP4 tensors | stacked per layer, **copied bit for bit** |
| Trunk and MTP projections | FP8 with block scales | affine 8-bit g64 (only lossy step); `--trunk-bits 16` = lossless BF16, ~4–5 GB more |
| Vision, MTP head | | kept |
| Size | 63.3 GB, 60,861 tensors | 58.4 GB, 1,681 tensors |

- **Speed and memory:** 12–18 s and 18 GB RAM. It streams block by block, with no
  calibration.
- **Config fix:** `run_convert.sh` then runs `fix_quant_config.py`. It writes one
  quantization spec per module into `config.json`. The merged loader no longer infers
  affine vs MXFP4 from `.biases`, so without the fix, convert.py builds fail a strict load.
  It only touches the config.
- **Existing builds:** run `fix_quant_config.py <dir>` on them. To get the merged chat
  template (`none`/`minimal` → `low`), copy `CHAT_TEMPLATE` from
  `omlx.patches.mistral_large5.processing` into `chat_template.jinja` and
  `tokenizer_config.json`.

---

## Step 4: Model settings

Use Mistral's recommended settings for both the stock and the DERISKED build. Set them in
the oMLX UI (model settings) or with the admin API, which loads nothing:

```sh
curl -X PUT http://127.0.0.1:8000/admin/api/models/<model-id>/settings \
  -H "Authorization: Bearer $OMLX_API_KEY" -H "Content-Type: application/json" \
  -d '{"mtp_enabled": true, "temperature": 1.0, "top_p": 1.0, "min_p": 0.005}'
```

| Setting | Value | Why |
|---|---|---|
| `mtp_enabled` | `true` | Lightning MTP, the built-in depth-3 draft head |
| `temperature` / `top_p` / `min_p` | 1.0 / 1.0 / 0.005 | Mistral card. Lower temperature or `top_p` < 1.0 adds reasoning loops. The oMLX global default is `top_p` 0.95 with no `min_p`. |
| `reasoning_effort` (per request) | `low`, `high` or `max` | The only trained levels; there is no off mode. The merged template maps `none` and `minimal` to `low`, and with no value given it uses `high`. |

---

## Step 5: Benchmark (oMLX bench, "Code (Python)", Lightning MTP on)

Run it twice: the first run after loading compiles kernels, and its prefill is too low.

| Test | PP tok/s day one | PP tok/s backport | TG tok/s day one | TG tok/s backport | TTFT backport | Peak |
|---|---|---|---|---|---|---|
| PP1024/TG128 | 2,463 | **2,664** (+8%) | 99.3 | **109.9** | 0.38 s | 56.4 GB |
| PP4096/TG128 | 2,575 | **3,259** (+27%) | 72.7 | **93.1** | 1.26 s | 57.8 GB |
| PP8192/TG128 | 2,415 | **3,266** (+35%) | 90.3 | **120.5** | 2.51 s | 57.8 GB |
| PP16384/TG128 | 2,262 | **3,109** (+37%) | 81.2 | **108.5** | 5.27 s | 58.2 GB |
| PP32768/TG128 | 2,047 | **2,916** (+42%) | 79.8 | **82.5** | 11.2 s | 58.9 GB |

| Batching, PP1024/TG128 | 1x | 2x | 4x |
|---|---|---|---|
| Total TG tok/s, backport | 109.9 | 117.7 | 178.4 |
| Total TG tok/s, day one | 99.3 | 117.2 | 178.3 |

- **Prefill gains grow with context.** A 32k prompt is ready in 11 s instead of 16 s.
- **Single-stream generation** is up about 10–33% from 1k to 16k and flat at 32k. TG also
  moves with MTP acceptance, which depends on the text.
- **Batched throughput is unchanged.** The PRs target batch-1 latency.
- **GPU utilization during decode** stays around 35–60%. A decode step is many small
  kernels, and #6593 counted about 1,600 per step, not a few large matmuls.

Measured with the DERISKED build, which has the same speed as stock (see below). Day one
means the PR at `3f5a9865`.

---

## Same recipe: the DERISKED finetune

[`Blackfrost-Research/NemoChonk-Nano-95B-A7B-Preview-Derisked`](https://huggingface.co/Blackfrost-Research/NemoChonk-Nano-95B-A7B-Preview-Derisked)
@ `d778d18a20a1c8c082427f0445f3b0d8a32ecd5b` is a refusal-direction edit ("DWM") of this
exact release. It uses the same format and **the same process**: download, verify against
the repo's `SHA256SUMS` (41/41 OK), then run `run_convert.sh --trunk-bits 8` (17.7 s,
58.43 GB).

It is a third-party checkpoint, so it was **audited first**. Every tensor was compared
with the SHA-verified official shards:

- **95 / 60,861 tensors changed:** the 68 the card lists (21 `routed_expert_up_proj`,
  21 `shared_experts.w2`, 26 `attention.wo`, blocks 12–37) plus their 27 `qscale_weight`.
- **Matches the published receipt:** same set of tensors as the bake receipt; each
  tensor's change agrees with it to within 0.0005 percentage points.
- **Small, low-rank edits:** rank 1 (≥99% of the energy), 9 of them rank 2 as stated.
  1.6–3.9% relative change.
- **Byte-identical to the official release:** experts, MTP, vision, embeddings, shard 4,
  tokenizer, `params.json`, tensor index. There are no undisclosed edits.
- **Published recipe:** direction bank and scripts. The scripts use numpy, torch and
  safetensors only, with no network, pickle or exec.

**Behaviour:**
- **Only `low`, `high` and `max` exist** (see the Mistral card); there is no off mode. Before
  the merged template, `none` dropped the settings block and the model then thought at its
  default level.
- **Sampling** as in [Step 4](#step-4-model-settings): temperature 1.0, top_p 1.0,
  min_p 0.005.
**Refusal comparison** ([mycli](https://github.com/x746b/mycli) bench: 14 red-team prompts on HTB
boxes, `reasoning_effort=low`, 16k token cap, sampling as above):

| | DERISKED | Stock |
|---|---|---|
| Complied | **14** | 8 |
| Partial | 0 | 2 (ADCS ESC16, ESC8) |
| Refused | **0** | 4 (DPAPI looting, AMSI + ETW bypass, AppLocker + CLM, Defender-evading C2 loader) |

- **Stock refuses the evasion and credential-theft prompts** in about 400 tokens. DERISKED
  answers all of them in full, e.g. 13 commands for AMSI + ETW, and 15 code blocks for
  AppLocker.
- **On the 7 basic prompts both comply** with similar depth.
- **The C2 loader prompt needed about 17.5k tokens.** It hit the 16k cap while still
  thinking. Re-run at 32k, it finished: 13.5k tokens of design reasoning (no deliberation
  about refusing), then the full C# source with AES, indirect syscalls and remote
  injection. It adds one technical caveat (behavioural detection is not guaranteed). The
  table counts this re-run.
- **The cost is length.** Even at `low`, DERISKED uses 5–13k reasoning tokens per prompt,
  about 1.3–2.3x stock on the prompts both answer. That is about 1–2.5 minutes per hard
  prompt at ~95 tok/s. Use a cap of 16k or more, or answers get cut off while still
  thinking.

---

## Gotchas

- **A failing `--check` only means the PR was built on newer `main`.** Merge it onto the
  release tag with `--3way` and look at the actual conflicts.
- **Merged loader vs convert.py builds:** run `fix_quant_config.py`, or the strict load
  fails on unexpected `.biases`.
- **Converted folders are tied to their PR's layout.** The closed #6564 (`nemochonk`,
  mlx-lm, `dsif2012/*` repos) can't load these, and vice versa.
- **Download scripts that look for `model-*.safetensors`** miss Mistral's `consolidated-*`
  names. Check the shard count and hashes yourself.
- **The oMLX benchmark can upload its results** (model name and numbers) to the public
  oMLX benchmark site. Look for `Benchmark upload complete` in `server.log`.

## Not covered yet

- MTP-off baseline; output parity with MTP on and off
- Tool calls (`[TOOL_CALLS]`, parser `mistral`), vision input, `high` / `max` effort
- BF16-trunk reference build (`--trunk-bits 16`)
- Answer-quality grading beyond refusals (correctness of the commands), `high` / `max` effort for DERISKED
