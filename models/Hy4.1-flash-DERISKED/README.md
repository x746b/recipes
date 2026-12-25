# Hy4.1-flash-DERISKED (220B) on Apple Silicon with oMLX

| **Bench card** | **Hy4.1-flash-DERISKED oQ4e-mtp** |
|---|---|
| Machine | M5 Max (40-core GPU), 128 GB |
| Engine | oMLX 0.8.9 + PRs #7000 and #7038, Lightning MTP on, Engram on SSD |
| Model | 220B MoE, text only, 132.4 GB on disk |
| **Generation** | **50–65 tok/s** (1k–32k prompts) |
| **Prefill** | 724 tok/s at 1k, 1,161 at 4k, **~1,290 from 8k to 32k** |
| **Time to first token** | 1.4 s at 1k, 6.4 s at 8k, 25.3 s at 32k |
| **Peak memory** | **87–89 GiB** |
| Load time | 7–11 s |
| Build time | 51 min 33 s from the BF16 release |

*oMLX bench, "Code (Python)", 128 output tokens, second run, 2026-12-25. Full table in
[Step 6](#step-6-benchmark-omlx-bench-code-python-lightning-mtp-on).*

`Blackfrost-Research/Hy4.1-flash-DERISKED` is a refusal-reduced edit of Tencent's
`Hy4.1-flash`: 220B parameters, a 1M-token context and a built-in DFly2.1 drafter. The BF16
release is 440.5 GB, and even a 4-bit build is larger than the RAM of a 128 GB Mac.

It fits because 63B of those parameters are Engram lookup tables, which oMLX can leave on
the SSD. This recipe patches oMLX for the drafter, builds a text-only oQ4e and serves it
with about 87 GiB in memory. The research behind each choice (oQ4e vs oQ4h, a GGUF
alternative, SSD read tests) is in [`preflight.md`](preflight.md).

---

## Setup

| | |
|---|---|
| Machine | Apple M5 Max (40-core GPU), 128 GB, macOS 26.7.5, `iogpu.wired_limit_mb` = 122880 |
| Server | [oMLX](https://github.com/jundot/omlx) 0.8.9 (Homebrew) + two patches from [x746b/omlx](https://github.com/x746b/omlx) |
| Source | `Blackfrost-Research/Hy4.1-flash-DERISKED` @ `7b551c3bd6fea8db2df37846b3c4be3c26a1dd17` (BF16, 440.5 GB) |
| Base model | `tencent/Hy4.1-flash` @ `0db369642c550cab91645d0c4a6bc1739da2ac0c` |
| Served build | `Blackfrost-Research_Hy4.1-flash-DERISKED-oQ4e-mtp` (132.4 GB, 20 shards) |
| License | Tencent Hy License 1.0, not gated |

---

## Step 0: What is in the release

- **Main model:** ~155.5B parameters, 42 layers. 41 of them are MoE layers with 512 experts,
  16 active per token.
- **Engram tables:** ~63.4B parameters, used by 4 layers. Each token reads only 64 small rows,
  so they work from SSD.
- **DFly2.1 drafter:** 0.85B, 5 layers, in shard 132. It drives Lightning MTP.
- **Vision encoder:** dropped in this build.
- **The edit, according to the card:** 50 of 1,968 tensors changed; experts, Engram, vision
  and drafter are the same as Tencent's. Refusals on harmful prompts fall from 94.3% to 18.2%
  or 29.6%, depending on the judge. MMLU-Pro drops by 3.9 points and hard STEM by 0.3.

The card's claims were not checked here. Unlike the
[NemoChonk recipe](../NemoChonk-Nano-95B-A7B/), there was no tensor diff against stock.

---

## Step 1: Download and verify

```sh
HF_HUB_DISABLE_XET=1 hf download Blackfrost-Research/Hy4.1-flash-DERISKED \
  --revision 7b551c3bd6fea8db2df37846b3c4be3c26a1dd17 \
  --local-dir ~/AI/models/Blackfrost-Research_Hy4.1-flash-DERISKED

cd ~/AI/models/Blackfrost-Research_Hy4.1-flash-DERISKED
shasum -a 256 -c SHA256SUMS
```

All 152 files were OK, including the 132 shards.

---

## Step 2: Patch oMLX 0.8.9

Patch **before** quantizing. Both PRs were still open on 2026-12-25.

| PR | Commit | Why |
|---|---|---|
| [#7000](https://github.com/jundot/omlx/pull/7000) | `e1c00847` | Loads and runs the DFly2.1 drafter. Stock 0.8.9 can't. |
| [#7038](https://github.com/jundot/omlx/pull/7038) | `d77ef717` | Keeps the drafter in BF16. Without it, oQ writes 8-bit and #7000 refuses to load it. |

```sh
git clone https://github.com/x746b/omlx ~/opt/omlx && cd ~/opt/omlx
P=~/opt/omlx/local-patches
A=file:$P/pr7000-hy41-dfly21-on-0.8.9.diff
B=file:$P/pr7038-oq-keep-dfly21-bf16-on-0.8.9.diff

brew services stop omlx
scripts/brew-apply-prs.sh --check "$A" "$B"
scripts/brew-apply-prs.sh "$A" "$B"
scripts/brew-apply-prs.sh --status    # undo: scripts/brew-apply-prs.sh --revert
brew services start omlx
```

- **Tests:** 851 passed on a scratch copy of 0.8.9 with both patches (Hy4, Hy4.1 and oQ tests).
- **A `brew upgrade` removes the patches.** Check first whether the new release includes the PRs.

---

## Step 3: Quantize to oQ4e

In the oMLX UI, under oQ Quantization:

| Setting | Value | Why |
|---|---|---|
| Level | oQ4 | Highest level that fits; level 5 needs ~110 GB before the drafter |
| Enhanced (oQe) | on | imatrix calibration plus refinement |
| Text Only | on | Drops the vision encoder, saves ~0.9 GB |
| Preserve MTP | on | Keeps the drafter |
| Non-quant dtype | bfloat16 | Matches the source |
| Calibration | default (128 × 512 tokens) | |

To keep the Mac awake during the build, run `caffeinate -i` in another terminal.

| Phase | Time |
|---|---:|
| imatrix | 9 min 43 s |
| Sensitivity and bit planning | 7 min 56 s |
| Writing weights | ~12 min |
| Refinement (573 tensors, Hessian error −10%) | ~22 min |
| **Total** | **51 min 33 s** |

- **Memory:** calibration streams layers from disk, so the 440 GB source is no problem. The
  UI's "620.4 GB memory" estimate can be ignored.
- **Why not oQ4h:** it should be better, but would take an estimated 1–2 days here, and
  [#6629](https://github.com/jundot/omlx/issues/6629) makes it fail at the very end.

---

## Step 4: Check the build

| Part | Size | Format |
|---|---:|---|
| Experts | 83.6 GB | 4-bit, group 64 |
| Engram tables | 39.6 GB | 4-bit, group 32 |
| Drafter | 1.7 GB | BF16, 96 tensors |
| Everything else | 7.5 GB | mixed |
| **Total** | **132.4 GB** | 2,989 tensors |

- The tensors match the index, and no vision tensors or `vision_config` are left.
- 86 drafter tensors are exact copies of the source. The other 10 come from 5 tensors that
  oMLX splits in two; their values were not compared.
- `oq_imatrix_report.json` shows `"refine": {"status": "done"}`, and calibration reached
  every expert.

---

## Step 5: Model settings

**Turn on the Engram offload before the first load.** It is off by default, and the full
model does not fit:

```sh
curl -X PUT http://127.0.0.1:8000/admin/api/models/Blackfrost-Research_Hy4.1-flash-DERISKED-oQ4e-mtp/settings \
  -H "Authorization: Bearer $OMLX_API_KEY" -H "Content-Type: application/json" \
  -d '{"hy4_engram_ssd_offload": true, "mtp_enabled": true, "temperature": 0.9, "top_p": 1.0}'
```

| Setting | Value | Why |
|---|---|---|
| `hy4_engram_ssd_offload` | `true` | "SSD N-gram Offload" in the UI. Keeps 36.9 GiB of tables on SSD. |
| `mtp_enabled` | `true` | Lightning MTP with the built-in drafter; adaptive depth, up to 3 |
| `temperature` / `top_p` | 0.9 / 1.0 | Model card |
| `max_tokens` (per request) | 2048 or more | Model card: it thinks before it answers |
| `reasoning_effort` (per request) | `high` or `no_think` | The only values the template accepts; `high` is the default |

The server log confirms it: `Hy4 Engram SSD offload: 4 tables, 36.88 GiB`, then
`actual: 86.67GB ... full model: 129.48GB`.

---

## Step 6: Benchmark (oMLX bench, "Code (Python)", Lightning MTP on)

Run it twice and use the second run.

| Test | PP tok/s | TG tok/s | TTFT | Peak | Drafts accepted |
|---|---:|---:|---:|---:|---:|
| PP1024/TG128 | 724 | 51.4 | 1.41 s | 87.4 GiB | 75% |
| PP4096/TG128 | 1,161 | 49.8 | 3.53 s | 88.5 GiB | 71% |
| PP8192/TG128 | 1,287 | 52.5 | 6.37 s | 88.6 GiB | 75% |
| PP16384/TG128 | 1,293 | **65.4** | 12.67 s | 88.8 GiB | 84% |
| PP32768/TG128 | **1,295** | 51.9 | 25.31 s | 89.1 GiB | 77% |

| Batching, PP1024/TG128 | 1x | 2x | 4x |
|---|---:|---:|---:|
| Total TG tok/s | 51.4 | 54.7 | 54.4 |
| Average TTFT | 1.41 s | 1.69 s | 3.37 s |

- **Prefill stays flat** at ~1,290 tok/s from 8k to 32k.
- **Generation is about 50 tok/s.** The 65 at 16k comes from more accepted drafts (3.2 tokens
  per step instead of 2.3–2.5), not from the longer prompt.
- **Batching doesn't help.** Total speed stays at ~54 tok/s, so four parallel requests get
  about 14 tok/s each. Use this build for one request at a time.
- **Memory is tight.** The whole system peaked at 112 of 128 GiB during the run.

**First run vs second run:**

| | PP tok/s, first | PP tok/s, second | TG tok/s, first | TG tok/s, second |
|---|---:|---:|---:|---:|
| 1k | 459 | 724 | 31.4 | 51.4 |
| 4k | 841 | 1,161 | 36.1 | 49.8 |
| 8k | 1,251 | 1,287 | 56.8 | 52.5 |
| 16k | 1,302 | 1,293 | 54.6 | 65.4 |

Only the first two tests were slow. The model was reloaded between the runs, so loading
alone is not the reason. The cause was not isolated.

---

## Gotchas

- **`does not fit under the static memory ceiling (120.00GB)`** means the Engram offload is
  off. Turn it on; the memory guard tier that the message suggests is not the fix.
- **The GPU memory limit was raised to 120 GiB** with
  `sudo sysctl iogpu.wired_limit_mb=122880`, which resets on reboot. The macOS default was
  not tested.
- **Very long answers may crash.** [#6961](https://github.com/jundot/omlx/issues/6961) (open)
  reports a Metal resource limit error on Hy4-flash with 4 parallel streams and the drafter
  on. It was not seen here, but the bench only generates 128 tokens per request.
- **Splash and ds4 can't run this model.** Splash 1.9.1 can't load `hy_v4_flash`, and ds4 has
  no Hy4 code.
- **The oMLX benchmark uploads its results** (model name and numbers) to the public oMLX site.

## Not covered yet

- Answer quality, refusals and tool calls
- Loss against BF16 (KLD)
- Drafter off, and Fixed 3 / Fixed 4 against the adaptive depth
- Long generations and contexts above 32k
- Engram tables in BF16 instead of 4-bit
- Tensor diff of the 50 edited tensors against Tencent's release
