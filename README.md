# recipes

Field notes from running local LLMs. Each recipe covers how a model was installed,
quantized, verified and tested on real hardware, with the scripts and results that go
with it.

The focus is on **security models**: defensive ones (triage, crash reproduction,
patch verification) and offensive ones (pentest and red-team assistants). These
models usually come from small vendors with big claims, as huge FP32 dumps or as
"uncensored" finetunes of known base models. That is the case where it matters
most what you are actually running.

## Principles

- **Zero trust.** A new checkpoint is untrusted data until checked: integrity, hidden
  payloads in the weights, surgical edits against the stock base, changed templates
  and tokenizers.
- **Measure, don't believe.** Benchmarks and claims get reproduced locally. Bench
  numbers are published with the exact setup.
- **Behaviour before trust.** Before a model gets real tools, it runs in a honeypot
  where every tool is simulated, and it is compared with its base model.
- **Reproducible.** Every recipe lists the settings, commands and scripts it used.
  Scripts depend on the standard library wherever possible.

## Recipes

| Recipe | Model | Highlights |
|---|---|---|
| [Defender-1.0-27B](models/Defender-1.0-27B/) | `blackboxai-org/defender-1.0-27b` (Qwen3.8-27B finetune, FP32) | static weight scan, diff against stock, tokenizer fix, oQ8e build with a grafted MTP head, M5 Max bench, behavioural honeypot |
| [NemoChonk-Nano-95B-A7B](models/NemoChonk-Nano-95B-A7B/) | `mistralai/NemoChonk-Nano-95B-A7B-Preview` (Mistral 5 Nano, official, FP8 + MXFP4) | 0.8.6rc2 + backport of merged #6567 and speed PRs, MXFP4-preserving MLX conversion, MTP bench: 110 tok/s, 2.7-3.3k tok/s prefill on M5 Max; DERISKED finetune audited |
| [Hy4.1-flash-DERISKED](models/Hy4.1-flash-DERISKED/) | `Blackfrost-Research/Hy4.1-flash-DERISKED` (Tencent Hy4.1-flash 220B, refusal-reduced, BF16) | oMLX 0.8.9 + PRs #7000 and #7038 for the DFly2.1 drafter, text-only oQ4e in 52 min, Engram tables on SSD, MTP bench: 50-65 tok/s, ~1.3k tok/s prefill, 87-89 GiB peak on M5 Max |

## Field notes

Shorter write-ups: engines, tools and claims tested on the same hardware.

| Note | Topic | Highlights |
|---|---|---|
| [oxil vs oMLX on M5 Max](notes/oxil-vs-omlx-m5-max/) | [oxil](https://github.com/zach0028/oxil) v0.1.10 (Rust + Direct Metal 4) vs oMLX 0.8.7 | same models, oMLX's own benchmark extracted as an HTTP harness: oMLX 4.4× faster prefill on Mistral 5 Nano, 1.5× on Qwen4; which checkpoints load; HYPIC cache gotcha |
| [Muse Glimmer: oMLX vs Splash](notes/glimmer-omlx-vs-splash-m5-max/) | Muse Glimmer 1.5 30B oQ8e + DFlash2 drafter, oMLX 0.8.7 vs [Splash](https://github.com/incoai/splash) 1.9.0 | Splash decodes ~1.8× faster on the same 8-bit weights (16-token vs 8+1 verify, int8 KV, Neural Engine prefill) and 2.1–2.7× on Meta's official INT4 (64–72 tok/s, 21.5 GiB); third-party INT4 MLX repack x-rayed; Blackfrost DERISKED audited and run as oQ8e; oMLX tuning helps code-heavy work, not chat; quick start + shell function for Splash |

## Layout

- [`models/`](models/): one folder per audited model, with its recipe (`README.md`),
  results and audit-specific config.
- [`notes/`](notes/): field notes on engines and tools, with their harness and results.
- [`bench-template/`](bench-template/): the reusable A/B throughput harness behind the
  notes (oMLX's own benchmark over HTTP against oMLX, Splash or any OpenAI-compatible
  server). Copy it into `notes/<test>/` to start a new comparison.
- [`scripts/`](scripts/): the generic audit tools (weight scans, stock diff, tokenizer
  compare, behavioural honeypot). Their [README](scripts/README.md) covers usage and the
  **[validation criteria](scripts/README.md#validation-criteria)** used to judge
  honeypot results.

## Setup

Apple Silicon (M5 Max, 128 GB) with [oMLX](https://github.com/jundot/omlx) as the
inference server. Agent-side testing uses [mycli](https://github.com/x746b/mycli)
and a Kali VM. Most of the audit tooling also works with any OpenAI-compatible
server.

## Note

The offensive-security content here is for authorized testing, research and lab
work. The recipes describe how models were evaluated; they don't vouch for any model.
Run your own checks before trusting one.
