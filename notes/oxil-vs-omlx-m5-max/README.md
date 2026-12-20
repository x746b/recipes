# Field note: oxil vs oMLX on an M5 Max

[oxil](https://github.com/zach0028/oxil) is a new inference server for Apple Silicon: Rust,
hand-written Direct Metal 4 kernels, libmlx underneath, OpenAI and Anthropic APIs. It supports
two model families, Qwen4-35B-A3B and Mistral 5 Nano 95B-A7B (NemoChonk). Its README reports
large wins over oMLX: 1.9× prefill, 2.3–2.9× decode, and a 128K-context cliff that oMLX falls
off. I built it and ran it against oMLX on the same machine, with the same models and the same
benchmark.

> **Result (M5 Max 128 GB, oxil v0.1.10 vs oMLX 0.8.7, MTP on, median of 3):**
>
> - **Mistral 5 Nano:** oMLX prefills **4.2–4.6× faster** (2.7–3.0k vs 615–685 tok/s) and
>   decodes 14–27% faster (86–93 vs 71–82 tok/s). At 4 parallel requests, decode throughput is
>   a tie (151 vs 157 tok/s), but oxil's time to first token is 5× worse (6.4 s vs 1.3 s).
> - **Qwen4-35B-A3B (Dark-Frost oQ8e-mtp):** oMLX prefills **1.4–1.7× faster** (3.9–5.4k vs
>   2.7–3.8k tok/s) and decodes 1.1–1.4× faster (121–145 vs 106–122 tok/s); 4× batch 206 vs 157 tok/s.
> - **Why the README numbers don't carry over:** every oxil benchmark was measured on an
>   **M1 Max 64 GB against oMLX 0.8.5**. The author has no M5 hardware; the Apple10 / NAX kernels
>   are only cross-compiled and checked against a CPU reference. oMLX 0.8.7 has had a lot of M5
>   work since 0.8.5. The claims may well hold on an M1 Max; they don't on an M5 Max.
> - **Where oxil is interesting:** its HYPIC cache reuses identical chunks *anywhere* in a prompt,
>   not just a shared prefix. That showed up by accident here as 12–13k tok/s "prefill" on repeated
>   benchmark text. For agents that resend long, mostly unchanged contexts, that is a real feature.

<p align="center">
  <img src="cards/card-mistral5-nano.png" width="49%" alt="Mistral 5 Nano: oMLX vs oxil on M5 Max" />
  <img src="cards/card-qwen4-dark-frost.png" width="49%" alt="Qwen4-35B-A3B Dark-Frost: oMLX vs oxil on M5 Max" />
</p>

---

## Setup

| | |
|---|---|
| Hardware | MacBook Pro, Apple M5 Max (40-core GPU), 128 GB, macOS 26.7.3 |
| oMLX | 0.8.7 (Homebrew), stock |
| oxil | v0.1.10 @ [`596c1aad`](https://github.com/zach0028/oxil/commit/596c1aad), built from source |
| libmlx (oxil) | 0.32.5, the copy bundled with oMLX 0.8.7 (same version oxil's README benchmarks used) |
| Mistral, oMLX side | `Blackfrost-Research/NemoChonk-Nano-95B-A7B-Preview-Derisked` converted with the [NemoChonk recipe](../../models/NemoChonk-Nano-95B-A7B/) (affine-8 trunk, MXFP4 experts bit-exact, 58.4 GB) |
| Mistral, oxil side | the same Derisked release in Mistral's native format (BF16 trunk + FP8 `qscale_weight`, MXFP4 experts, 63.3 GB) |
| Qwen4 | `Blackfrost-AI/Dark-Frost-35B` oQ8e-mtp (57.8 GB), the same folder on both servers |
| Settings | MTP on, no DFlash on either side, temperature 0, `reasoning_effort: low`, tg128 |

## Step 1: Build oxil without touching the system

oxil links against libmlx and its build script looks for `brew install mlx`. oMLX already ships
the headers and dylib inside its Python package, so I copied those into the work directory and
pointed `MLX_DIR` at the copy:

```sh
M=/opt/homebrew/opt/omlx/libexec/lib/python3.11/site-packages/mlx
mkdir -p mlx-sdk && cp -Rp $M/include $M/lib mlx-sdk/

curl -sSL -o oxil.tar.gz https://codeload.github.com/zach0028/oxil/tar.gz/596c1aad
tar -xzf oxil.tar.gz && cd oxil-596c1aad*
CARGO_HOME=../cargo-home MLX_DIR=$PWD/../mlx-sdk CARGO_TARGET_DIR=../oxil-target \
  cargo build --release --bin oxil-server --bin oxil-bench --bin oxil      # ~45 s
../oxil-target/release/oxil-server --check-mlx     # status=ok runtime=0.32.5 compiled=0.32.5
```

oxil writes caches to `~/.cache/oxil` (compiled metallib) and `~/.cache/oxil-hypic` (SSD KV
store). Running the server with `HOME=<workdir>/fakehome` and `--ssd-cache-dir <workdir>/...`
keeps everything in one place.

Quick code review before running it: no HTTP client crate in the server, which spawns only
`sips` and `ffmpeg` for media. The CLI calls `curl` only for the opt-in `oxil upgrade`.

## Step 2: Which checkpoints load

| Checkpoint | oxil | Why |
|---|---|---|
| Qwen4 oQ8e-mtp (vanilla, Cyber-Frost, Dark-Frost) | loads | `qwen4_moe`; affine 2–8 bit with group size 32/64/128 is on the Direct Metal whitelist; top-level `mtp.*` and `tiktoken.model` / `tokenizer.json` are recognised |
| Mistral 5 Nano, MLX conversion (`language_model.model.*`, affine-8 trunk) | **does not load** | the loader takes only Mistral-native names (`layers.N.attention_norm.weight`) and trunk formats BF16, FP8 E4M3 or BF16 + `qscale_weight` |
| Mistral 5 Nano, native release (`consolidated-*.safetensors`, `params.json`, `tekken.json`) | loads | quantizes the trunk to FP8 at load time ("format 2") |

oxil ignores `chat_template.jinja` and uses its own port of `encoding_qwen4.py` (or Tekken for
Mistral). For Mistral it can also quantize **down** from the native release: `oxil-bench
mistral5-quant` (3-bit experts, 44 GiB) or `oxil-bench fitq-quant --arch mistral5` (trellis t2–t3,
28–34 GiB). Those are for 32–64 GB Macs; on 128 GB they only cost quality.

## Step 3: A fair harness (oMLX's own benchmark, extracted)

oMLX's admin benchmark has an *external endpoint* mode that runs the same prompt corpus over HTTP
against any OpenAI-compatible server. [`bench/extract_omlx_bench.py`](bench/extract_omlx_bench.py)
copies it out of the installed oMLX package without changes:

- `omlx/admin/external_api.py`, whole file (byte-identical);
- `omlx/admin/bench_corpora/`, the prompt corpora (sha256 checked against oMLX's manifest);
- the prompt builder, metric formulas and batch aggregation from `benchmark.py`, pulled by name
  with `ast` and recorded with the source file's sha256.

[`bench/run_bench.py`](bench/run_bench.py) re-creates only the driver loop of
`_run_external_benchmark` (warmup, single PP/TG tests, batch tests at pp1024). It adds two opt-in
extras: `--repeat N` and `--pid` (peak `phys_footprint` of the server process).
[`bench/compare.py`](bench/compare.py) prints the side-by-side tables.

```sh
PY=/opt/homebrew/opt/omlx/libexec/bin/python3          # has httpx + pydantic
$PY -I bench/extract_omlx_bench.py                     # re-run after an oMLX upgrade
$PY -I bench/run_bench.py --base-url http://127.0.0.1:8000/v1 --omlx-key --model <id> \
  --label omlx --pp 1024,4096,8192,16384,32768 --batch 2,4 --repeat 3 \
  --extra-body '{"reasoning_effort":"low"}' --pid <server pid> --out results/omlx.json
python3 -I bench/compare.py results/omlx.json results/oxil.json
```

Rules that keep it fair:

- **Both servers go through this harness.** oMLX's in-process admin numbers feed exact token IDs
  and time prefill inside the engine, so they don't compare with any HTTP measurement.
- **One model resident at a time.** Two ~58 GB copies don't fit in 128 GB.
- **Same knobs:** MTP on, DFlash off, temperature 0, same reasoning effort. oxil's headline
  decode numbers use its DFlash2 drafter; that is a different setup.
- **Cache hits are excluded.** See the gotcha below.

## Step 4: Results

Full tables: [`results/compare.md`](results/compare.md); raw runs: [`results/`](results/).

### Qwen4-35B-A3B, Dark-Frost oQ8e-mtp (same checkpoint on both)

| Test | oMLX PP | oxil PP | oMLX TG | oxil TG | oMLX TTFT | oxil TTFT |
|---|---:|---:|---:|---:|---:|---:|
| pp1024 | 3,933 | 2,678 | 143.0 | 121.6 | 297 ms | 436 ms |
| pp4096 | 5,414 | 3,186 | 144.7 | 108.3 | 808 ms | 1,374 ms |
| pp8192 | 5,445 | 3,657 | 134.2 | 105.7 | 1,492 ms | 2,226 ms |
| pp16384 | 5,302 | 3,754 | 120.9 | 109.0 | 2,963 ms | 4,196 ms |
| pp32768 | 5,181 | 3,714 | 144.7 | 106.3 | 5,968 ms | 8,343 ms |
| 2× batch (total TG) | | | 156.5 | 140.2 | 689 ms | 701 ms |
| 4× batch (total TG) | | | 206.3 | 157.3 | 900 ms | 1,207 ms |

Peak `phys_footprint`: oMLX 60–64 GiB, oxil 63–66 GiB (oxil reserves extra for its session pool).

### Mistral 5 Nano 95B-A7B, Derisked (MLX build in oMLX, native release in oxil)

| Test | oMLX PP | oxil PP ¹ | oMLX TG | oxil TG ² | oMLX TTFT | oxil TTFT, cold |
|---|---:|---:|---:|---:|---:|---:|
| pp1024 | 2,661 | 639 | 93.1 | 81.9 | 416 ms | 1,731 ms |
| pp4096 | 2,751 | 615 | 92.1 | 76.6 | 1,534 ms | 6,373 ms |
| pp8192 | 3,038 | 683 | 86.3 | 71.6 | 2,567 ms | ~11.4 s ³ |
| pp16384 | 2,970 | 671 | 90.6 | 71.3 | 5,039 ms | ~22.3 s ³ |
| pp32768 | 2,954 | 645 | 86.6 | 71.7 | 9,913 ms | ~45.4 s ³ |
| 2× batch (total TG) | | | 106.8 | 89.6 | 1,100 ms | 3,276 ms |
| 4× batch (total TG) | | | 150.6 | 156.6 | 1,284 ms | 6,400 ms |

1. 11 of oxil's 15 single runs reused chunks from earlier runs, so this column is prefill speed on
   the uncached tokens: (prompt − cached) / TTFT, median of 3. It is flat at 615–685 tok/s at every
   length, so it stands in well for cold prefill.
2. Median of all 3 runs; decode speed doesn't depend on the prefix cache.
3. Estimated as prompt tokens ÷ uncached-token prefill. The measured TTFTs were shorter because
   part of each prompt came from the cache.

Memory isn't comparable for Mistral: oxil maps the weights from disk, and clean file-backed pages
aren't charged to `phys_footprint` (2.5–3.1 GiB reported), although they occupy about the same RAM.
oMLX reported 57.8–60.3 GiB.

For scale: oxil's own M1 Max numbers for this model are 223 tok/s prefill at 16K and 61 tok/s
decode. The M5 Max triples the prefill and adds 20–35% decode (vs their thinking-off figure), and oMLX is still 4.4× ahead.

### MTP acceptance

MTP was on in every run, with no DFlash anywhere. oMLX's per-model settings had `mtp_enabled: true`
and `dflash_enabled: false`; oxil enables MTP unless `--no-mtp` is passed, and its `/health`
reported `mtp_loaded: true`. The drafts were accepted at different rates:

| Model | oMLX (server log, all bench requests) | oxil (`x_oxil.mtp_acceptance_rate`) |
|---|---:|---:|
| Mistral 5 Nano (depth 3) | 63% (930/1,473, 15 requests) | ~40% (one 128-token request, different prompt) |
| Qwen4 Dark-Frost | 71% (2,107/2,950, 30 requests) | not recorded |

Lower acceptance would account for part of oxil's 14–27% decode deficit on Mistral. The oxil figure
is a single request, so treat it as a hint: `run_bench.py` doesn't yet record oxil's per-request
MTP telemetry.

## Gotchas

- **The UUID prefix doesn't defeat oxil's cache.** oMLX's harness starts every prompt with a random
  ID so that prefix caches miss. oxil's HYPIC cache matches identical *chunks* (4,096 tokens by
  default) after that point too, and the benchmark text after the ID is the same every time.
  The result was runs with `cached` 3k–23k tokens and up to 13.7k tok/s "prefill". `compare.py` drops
  every run with more than 64 cached tokens (oxil always reports ~13 for the chat-template prefix).
- **`--no-load` tells you nothing.** Discovery-only mode returns an empty `/v1/models`; the only
  real compatibility test is a load.
- **oxil auto-discovers drafters** in neighbouring folders. With `RadixArk_Qwen4-35B-A3B-Dflash2`
  next to the model it would switch DFlash2 on; pass `--no-dflash` for an MTP-only comparison.
- **Default reasoning for Mistral is `high`** on oxil when the request doesn't say otherwise.
- **`git clone` fails inside the Claude Code sandbox** (writes into `.git/` are blocked); a
  codeload tarball works.

## Not covered

- oxil's DFlash2 / dual-drafter mode for Qwen4 (the README's 102–132 tok/s headline).
- Contexts above 32K, the 4-bit `tq4` KV cache vs `bf16`, and the SSD session resume.
- Output quality. Both servers ran the same weights at the same nominal precision; no evals were run.
- 64 GB Macs, where oxil's mmap loading and 3-bit Mistral pack are aimed.

## Files

| Path | What |
|---|---|
| [`bench/extract_omlx_bench.py`](bench/extract_omlx_bench.py) | copies oMLX's external benchmark into `bench/omlx_extbench/` (not committed; regenerate) |
| [`bench/run_bench.py`](bench/run_bench.py) | driver loop + `--repeat` / `--pid` |
| [`bench/compare.py`](bench/compare.py) | side-by-side tables, drops cache-hit runs |
| [`bench/selftest/mock_sse.py`](bench/selftest/mock_sse.py) | fake SSE server to test the harness without a model |
| [`results/`](results/) | raw JSON for all four runs and `compare.md` |
| [`cards/`](cards/) | the two result cards and `make_cards.py` (Pillow only) |
