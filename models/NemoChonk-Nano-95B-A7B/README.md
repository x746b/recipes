# Mistral 5 Nano (NemoChonk-Nano-95B-A7B-Preview) on Apple Silicon: day-one oMLX patch + MLX conversion

`mistralai/NemoChonk-Nano-95B-A7B-Preview` ("Mistral 5 Nano Preview") was released on
2026-12-17: 95.2B total / 6.7B active parameters, text and image input, 1M-token context
and a built-in depth-3 MTP head. Mistral publishes it only in its own format for its vLLM
fork, and no released oMLX could load it on day one.

This recipe gets it running in oMLX the same evening:

1. Check what the release actually contains.
2. Download it pinned to the release commit and verify the hashes.
3. Patch Homebrew oMLX 0.8.6rc2 with upstream PR #6567, rebased onto the release.
4. Convert the Mistral checkpoint to MLX (12 seconds).
5. Benchmark it with Lightning MTP.

It is an **official release from Mistral**, so there is no zero-trust weight audit here
(compare the [Defender-1.0-27B recipe](../Defender-1.0-27B/)). Integrity is checked
against the hashes Hugging Face lists for each file.

> **Result:**
>
> - **Runs in oMLX 0.8.6rc2** with a rebased copy of upstream PR #6567 applied
>   through [`brew-apply-prs.sh`](https://github.com/x746b/omlx/blob/main/scripts/brew-apply-prs.sh).
>   The patch is reversible and goes away with the next `brew upgrade`.
> - **Conversion:** 12 s and 18 GB of RAM turn the 63.3 GB Mistral checkpoint into a
>   58.4 GB MLX folder. The MXFP4 experts are copied as they are, the FP8 trunk becomes
>   affine 8-bit, and the MTP head and vision tower are kept.
> - **Speed (M5 Max, Lightning MTP on):** **86 tok/s** generation and **~2,460 tok/s**
>   prefill at PP1024/TG128, still ~2,040 tok/s prefill at 32k. 178 tok/s total with 4
>   parallel requests. Peak memory is 56–59 GB, which leaves plenty of room on 128 GB.

---

## Setup

| | |
|---|---|
| Machine | Apple M5 Max (40-core GPU), 128 GB unified memory, macOS 26.7.3 |
| Server | [oMLX](https://github.com/jundot/omlx) 0.8.6rc2 (Homebrew), patched with PR #6567 rebased onto the release ([x746b/omlx](https://github.com/x746b/omlx)) |
| Source | `mistralai/NemoChonk-Nano-95B-A7B-Preview` @ `9cd610c3f4de49ebdaed5ca745acee74757713d6` (4 shards, 63.3 GB) |
| Served build | `mistralai_NemoChonk-Nano-95B-A7B-Preview-mxfp4-a8-mtp` (14 shards, 58.43 GB) |
| License | Mistral 5 Ecosystem Open-Weight License, not gated |

---

## Step 0: What is in the release

Read from `params.json` and `consolidated.safetensors.index.json` (both small) before
downloading the weights:

- **Mistral-native format only:** `consolidated-0000N-of-00004.safetensors`,
  `params.json` and `tekken.json`. There is no `config.json` and no `tokenizer.json`, so
  mlx-lm, mlx-vlm and oMLX cannot open it as is.
- **It is already quantized; this is the release precision.** The trunk is FP8 e4m3 with
  one shared power-of-two scale per 32 weights (UE8M0, so effectively MXFP8). The 512
  routed experts per MoE layer are MXFP4. There is no BF16 master, so re-quantizing it
  with oQ has nothing to gain.
- **A new hybrid architecture** (72 sublayers):
  - 32 gated delta-product layers (linear attention with 3 Householder steps)
  - 8 sparse attention layers (multi-query with one KV head, a DSA indexer picks 2,048
    positions)
  - 28 MoE layers (512 experts, top-10, a latent 768-dim expert space, one shared expert)
  - 4 dense layers
  - 3 residual streams, a Pixtral vision encoder
- **Native MTP:** one draft layer (with its own 512 experts), run 3 times to propose 3
  tokens per step. No separate draft model is needed.
- **Small KV cache.** Only 8 layers keep a KV cache, with one KV head each. The
  delta-product layers have a fixed-size state, so long contexts fit easily.

---

## Step 1: Download and verify

Pinned to the release commit, using the plain HTTP path rather than Xet (Xet throttled
to about 1 Mbit on this line):

```sh
HF_HUB_DISABLE_XET=1 hf download mistralai/NemoChonk-Nano-95B-A7B-Preview \
  --revision 9cd610c3f4de49ebdaed5ca745acee74757713d6 \
  --local-dir ~/AI/models/mistralai_NemoChonk-Nano-95B-A7B-Preview
```

Verify against the LFS SHA256 values shown on Hugging Face (also in
`https://huggingface.co/api/models/<repo>?blobs=true`):

```text
f7a6ffbcbe96242076b318ede8d13e9e38564722a32408d8518a8120ba25ba3e  consolidated-00001-of-00004.safetensors
6b7d762f3d42c0814af95b8072eeb80cf6fdf84bce5a11872cc76d8d7b5f156e  consolidated-00002-of-00004.safetensors
c223213ae9037270e62d21d140c9df7dea0811c7f7cd5586b2cb1eeb59e3e1c5  consolidated-00003-of-00004.safetensors
259048d286b6ba23b26c9664336be73976a7d9f296ac975420152c9a26b5bf54  consolidated-00004-of-00004.safetensors
27aeaa4a09f008272de4fb4636d39e11822ac0fe6b6c7431344a191d8f1bb70c  tekken.json
```

```sh
shasum -a 256 -c nemochonk.sha256   # all five: OK
```

---

## Step 2: Patch oMLX 0.8.6rc2

On release day there were two competing oMLX pull requests, both open and both built on
upstream `main`:

| PR | `model_type` | Path | Notes |
|---|---|---|---|
| [jundot/omlx#6564](https://github.com/jundot/omlx/pull/6564) | `nemochonk` | mlx-lm | text only; pairs with [ml-explore/mlx-lm#2203](https://github.com/ml-explore/mlx-lm/pull/2203); needs the author's pre-converted MLX repos |
| [jundot/omlx#6567](https://github.com/jundot/omlx/pull/6567) | `mistral_large5` | mlx-vlm | vision, Lightning MTP, fused Metal kernels, and its own converter from the official files |

The two use different weight layouts, so a converted folder only works with the PR it
was made for. This recipe uses **#6567**, because it converts the official checkpoint
itself and keeps vision.

### Rebase onto the release

Neither PR applies to the Homebrew 0.8.6rc2 files directly, because `main` was 81
commits ahead of the tag. A three-way merge onto `v0.8.6rc2` shows that the only
conflicts are model-type lists that `main` had grown since rc2:

| File | Conflict | Resolution |
|---|---|---|
| `omlx/models/vlm.py` | `_SKIP_LOGITS_MODEL_TYPES` | rc2's set plus `mistral_large5` |
| `omlx/patches/mlx_vlm_mtp/__init__.py` | the model-types table | rc2's entries plus `"mistral_large5": ()` |

Everything else, including `engine/vlm.py` and `utils/model_loading.py`, merges cleanly.
The MTP rollback helpers the PR uses already exist in rc2. Every import resolves in the
Homebrew environment, and the sparse-index kernel falls back to plain MLX when the
compiled custom kernels are not installed.

```sh
cd ~/opt/omlx                      # fork of jundot/omlx
git fetch upstream --tags
git fetch upstream pull/6567/head:pr-6567
git worktree add -b nc-rc2 "$TMPDIR/omlx-nc" v0.8.6rc2
cd "$TMPDIR/omlx-nc"
git diff "$(git merge-base pr-6567 upstream/main)" pr-6567 > /tmp/pr-6567.diff
git apply --3way /tmp/pr-6567.diff  # resolve the two list conflicts above, then commit
git diff v0.8.6rc2 HEAD -- omlx > pr6567-mistral_large5-on-0.8.6rc2.diff
```

**Tests:** the PR's own tests (`test_mistral_large5.py`) plus model discovery and the
output parser, run against the rebased tree with Homebrew's Python and a throwaway venv
that only adds pytest: **344 passed**.

```sh
uv venv --python /opt/homebrew/opt/omlx/libexec/bin/python3 "$TMPDIR/ncvenv"
uv pip install --python "$TMPDIR/ncvenv/bin/python3" pytest pytest-asyncio
PYTHONPATH="$TMPDIR/omlx-nc:/opt/homebrew/opt/omlx/libexec/lib/python3.11/site-packages" \
  "$TMPDIR/ncvenv/bin/python3" -m pytest -q tests/test_mistral_large5.py \
  tests/test_model_discovery.py tests/test_output_parser.py
```

### Apply to Homebrew

The rebased diff is published in the fork:
**[`local-patches/pr6567-mistral_large5-on-0.8.6rc2.diff`](https://github.com/x746b/omlx/blob/main/local-patches/pr6567-mistral_large5-on-0.8.6rc2.diff)**
(runtime files only, 20 files). The fork's
[`scripts/brew-apply-prs.sh`](https://github.com/x746b/omlx/blob/main/scripts/brew-apply-prs.sh)
normally applies open PRs by number. For this, it gained a `file:PATH` option that sends
a local diff through the same check, backup, status and revert steps:

```sh
git clone https://github.com/x746b/omlx ~/opt/omlx && cd ~/opt/omlx
# stop the oMLX server first
scripts/brew-apply-prs.sh --check file:local-patches/pr6567-mistral_large5-on-0.8.6rc2.diff
scripts/brew-apply-prs.sh file:local-patches/pr6567-mistral_large5-on-0.8.6rc2.diff
scripts/brew-apply-prs.sh --status   # Applied: file:...pr6567-mistral_large5-on-0.8.6rc2.diff
# undo:    scripts/brew-apply-prs.sh --revert
```

The original files are backed up inside the Cellar (`libexec/.omlx-prs`). The patch only
adds a new model type and a few list entries, so existing models are not affected. A
`brew upgrade` to 0.8.6 final replaces the patched files, and `--status` reports that.
The diff only works on **0.8.6rc2**. For a later release, re-check whether #6567 was
merged, or rebase it again.

---

## Step 3: Convert the Mistral checkpoint to MLX

The patched oMLX loads only its own layout. The loader stops with
`Missing config.json in ...` on the official folder. PR #6567 ships the converter:

```sh
/opt/homebrew/opt/omlx/libexec/bin/python3 -I -m omlx.patches.mistral_large5.convert \
  --src ~/AI/models/mistralai_NemoChonk-Nano-95B-A7B-Preview \
  --dst ~/AI/models/llms/mistralai_NemoChonk-Nano-95B-A7B-Preview-mxfp4-a8-mtp \
  --trunk-bits 8
```

```text
Converting Mistral Large 5 (40 blocks, 512 experts, trunk_bits=8) ...
  Converted vision tower (1.0s)
  Converted block 8/40 (full_attention/moe, 2.9s)
  ...
  Converted block 40/40 (linear_attention/dense, 10.1s)
  Converted MTP layers (10.6s)
  Converting tekken.json -> tokenizer.json (10.8s)
Done! Wrote 14 shards (58.43 GB) in 11.9s
```

Peak memory was 18 GB. It streams one block at a time and runs no calibration or forward
passes, so it is mostly file copying. The source files were probably still in the page
cache from the hash check.

What the conversion does:

| | Mistral checkpoint | MLX build |
|---|---|---|
| Config | `params.json` | `config.json`, `model_type: mistral_large5`, MTP config kept (1 layer, depth 3) |
| Tokenizer | `tekken.json` | `tokenizer.json` + `chat_template.jinja` (keeps `tekken.json` too) |
| Routed experts | 14,336 separate MXFP4 tensors | stacked per layer, **still MXFP4, copied bit for bit** |
| Trunk and MTP projections | FP8 with block scales | **affine 8-bit, group 64** (the only lossy step) |
| Result | 63.3 GB, 60,861 tensors | 58.4 GB, 1,681 tensors (1,361 language model, 270 vision, 41 MTP) |

MLX has no FP8 weight format of this kind, so the trunk must change format. The choice:

- `--trunk-bits 8`: affine 8-bit with a very small loss. It has the fused kernels and is
  the fast path, so this build uses it.
- `--trunk-bits 16`: BF16, lossless, about 4–5 GB more memory and slower. It is a good
  reference build if quality ever looks wrong.

The official folder can then go to the archive (NAS) as the source of truth.

---

## Step 4: Benchmark (oMLX bench, context "Code (Python)")

oMLX 0.8.6rc2 + rebased #6567, Lightning MTP **on**, sampling and everything else at
oMLX defaults. Reload the model list after the conversion (UI "Reload models", or
`POST /admin/api/reload`, which unloads every model).

| Test | TTFT (ms) | TPOT (ms) | PP tok/s | TG tok/s | E2E (s) | Peak MLX |
|---|---|---|---|---|---|---|
| PP1024/TG128 | 415.5 | 11.72 | 2464.4 | 86.0 | 1.904 | 56.30 GB |
| PP4096/TG128 | 1621.2 | 13.45 | 2526.6 | 74.9 | 3.330 | 57.78 GB |
| PP8192/TG128 | 3377.0 | 9.60 | 2425.8 | 104.9 | 4.597 | 57.82 GB |
| PP16384/TG128 | 7224.7 | 11.09 | 2267.8 | 90.9 | 8.634 | 58.07 GB |
| PP32768/TG128 | 16089.3 | 12.34 | 2036.6 | 81.6 | 17.658 | 58.80 GB |

| Continuous batching (PP1024/TG128) | TG tok/s | Speedup | PP tok/s per request | TTFT (ms) |
|---|---|---|---|---|
| 1x | 86.0 | 1.00x | 2464.4 | 415.5 |
| 2x | 117.0 | 1.36x | 1203.5 | 840.6 |
| 4x | 178.1 | 2.07x | 572.3 | 1726.4 |

- **Prefill is the standout.** With 6.7B active parameters it prefills about 2,460
  tok/s and still about 2,040 tok/s at 32k context, about 2.4x the 27B dense
  [Defender](../Defender-1.0-27B/) build on the same machine. A 32k prompt is ready in
  16 s, which makes long agent contexts practical.
- **86 tok/s single stream with MTP.** PR #6567 reports 69 tok/s without MTP and about
  106 with it on an M3 Ultra. The MTP-off baseline was not measured here.
- **The TG numbers jump around with context length (75–105 tok/s).** This is the usual
  speculative-decoding effect of the bench's "Code (Python)" context: how many drafted
  tokens are accepted depends on how predictable the next 128 tokens are. Expect the
  lower end on varied real work.
- **Batching still pays off with MTP on.** 2.07x at 4 requests (178 tok/s total), close
  to the dense Defender build's 2.16x, but from twice the single-stream speed. As usual,
  the MTP gain shrinks as more requests share the GPU.
- **Memory stays flat with context:** 56.3 GB at 1k and 58.8 GB at 32k, because only 8
  layers keep a KV cache.

---

## Gotchas collected along the way

- **"Doesn't apply" isn't "doesn't work".** A `brew-apply-prs.sh --check` failure only
  means the PR is built on a newer `main`. A three-way merge onto the release tag showed
  three one-line list conflicts. Look at the conflicts before writing your own
  implementation.
- **Converted folders are tied to a PR.** `nemochonk` (#6564, mlx-lm, e.g. the
  `dsif2012/*-MLX-MXFP4-MXFP8-MTP` repos) and `mistral_large5` (#6567) don't load each
  other's weights. If upstream merges the other PR, convert again.
- **The download looked too big (80 GB for a 63 GB repo).** An earlier interrupted `hf
  download` left three ~8 GB `.incomplete` files in `.cache/huggingface/download/`. The
  next run started fresh partial files instead of resuming those. The leftovers were
  removed after the download finished, and the hashes were fine.
- **Download scripts that check for `model-*.safetensors`** won't recognise Mistral's
  `consolidated-*` names when deciding whether a download is complete. Verify the shard
  count and hashes yourself.

## Not covered yet

- MTP-off baseline and a check that output matches with MTP on and off on this machine
- Tool calls (Mistral `[TOOL_CALLS]` through the chat template, `parser=mistral`),
  reasoning effort `low` / `high` / `max`, vision input
- A BF16-trunk build (`--trunk-bits 16`) as a quality reference
