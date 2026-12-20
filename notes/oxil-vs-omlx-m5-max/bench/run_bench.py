#!/usr/bin/env python3
"""Run oMLX's external-endpoint throughput benchmark against any OpenAI-compatible server.

The measurement code (prompt corpus, prompt builder, streaming client, metric formulas,
batch aggregation) is oMLX's own, extracted verbatim into omlx_extbench/. This file only
re-creates the driver loop of omlx/admin/benchmark.py::_run_external_benchmark
(warmup -> single pp/tg tests -> batch tests with unique pp1024 prompts) without the
admin UI event plumbing.

Additions NOT in oMLX (opt-in, off by default):
  --repeat N   run each single test N times (oMLX does 1); all runs are reported
  --pid PID    sample that process's phys_footprint every 0.25 s; per-test peak reported
               (oMLX's in-process bench reports lifetime-max footprint; external mode none)

Use the SAME script for both servers (e.g. oMLX :8000 and oxil :18080) so both pay the
same HTTP/SSE + chat-template overhead. Do not compare with oMLX's in-process numbers.

Run with oMLX's Python (has httpx + pydantic):
  /opt/homebrew/opt/omlx/libexec/bin/python3 -I run_bench.py --base-url ... --model ...
"""

import argparse
import asyncio
import ctypes
import json
import os
import platform
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from omlx_extbench import OMLX_VERSION  # noqa: E402
from omlx_extbench.bench_core import (  # noqa: E402
    VALID_PROMPT_LENGTHS,
    VALID_BATCH_SIZES,
    BenchmarkContextProfile,
    BenchmarkWarmupMode,
    _RUSAGE_INFO_V4,
    _RusageInfoV4,
    _generate_external_prompt,
    _run_external_batch_test,
    _run_external_single_test,
    _warmup_prompt_tokens,
)
from omlx_extbench.external_api import ExternalAPIClient, ExternalEndpointConfig  # noqa: E402

_libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")


def phys_footprint(pid: int) -> int | None:
    info = _RusageInfoV4()
    if _libc.proc_pid_rusage(pid, _RUSAGE_INFO_V4, ctypes.byref(info)) != 0:
        return None
    return int(info.ri_phys_footprint)


class PeakSampler:
    """Addition: samples another process's phys_footprint during a test."""

    def __init__(self, pid: int | None, interval: float = 0.25):
        self.pid, self.interval, self.peak, self._task = pid, interval, None, None

    async def _loop(self):
        while True:
            v = phys_footprint(self.pid)
            if v is not None:
                self.peak = v if self.peak is None else max(self.peak, v)
            await asyncio.sleep(self.interval)

    def __enter__(self):
        if self.pid:
            self.peak = phys_footprint(self.pid)
            self._task = asyncio.get_running_loop().create_task(self._loop())
        return self

    def __exit__(self, *exc):
        if self._task:
            self._task.cancel()


def chip() -> str:
    """Hardware description for the results file (no hostname)."""
    import subprocess

    brand = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
    mem = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout or 0)
    return f"{brand or platform.machine()}, {mem // 2**30} GB"


def omlx_api_key() -> str:
    """Read oMLX's API key from ~/.omlx/settings.json without printing it."""
    data = json.loads(Path("~/.omlx/settings.json").expanduser().read_text())
    return data["auth"]["api_key"]


def int_list(s: str) -> list[int]:
    return [int(x) for x in re.split(r"[,\s]+", s.strip()) if x]


def fmt(v, nd=1):
    return "-" if v is None else (f"{v:,.{nd}f}" if isinstance(v, float) else f"{v:,}")


async def main_async(a) -> dict:
    key = omlx_api_key() if a.omlx_key else os.environ.get(a.api_key_env, "")
    cfg = ExternalEndpointConfig(
        base_url=a.base_url, api_key=key, model=a.model, extra_body=json.loads(a.extra_body)
    )
    client = ExternalAPIClient(cfg)
    results: list[dict] = []
    t0 = time.perf_counter()
    try:
        # Warmup doubles as preflight (identical to oMLX).
        await client.stream_chat_completion(
            messages=[{"role": "user", "content": _generate_external_prompt(
                _warmup_prompt_tokens(a.warmup), a.profile)}],
            max_tokens=8,
            temperature=0.0,
        )
        print(f"[{a.label}] warmup ok", flush=True)

        for pp_len in a.pp:
            for rep in range(a.repeat):
                with PeakSampler(a.pid) as ps:
                    m = await _run_external_single_test(
                        client=client,
                        prompt=_generate_external_prompt(pp_len, a.profile),
                        max_tokens=a.tg,
                    )
                r = {"test_type": "single", "pp": m["prompt_tokens"], "requested_pp": pp_len,
                     "tg": a.tg, "rep": rep + 1, **m, "peak_footprint_bytes": ps.peak}
                results.append(r)
                print(f"[{a.label}] pp{pp_len} rep{rep+1}: PP {fmt(r['processing_tps'])} tok/s  "
                      f"TG {fmt(r['gen_tps'])} tok/s  TTFT {fmt(r['ttft_ms'])} ms  "
                      f"(prompt {r['prompt_tokens']}, gen {r['completion_tokens']}, cached {r['cached_tokens']})",
                      flush=True)

        for bs in a.batch:
            with PeakSampler(a.pid) as ps:
                m = await _run_external_batch_test(
                    client=client,
                    prompts=[_generate_external_prompt(1024, a.profile) for _ in range(bs)],
                    max_tokens=a.tg,
                    batch_size=bs,
                )
            r = {"test_type": "batch", "pp": m["prompt_tokens"], "requested_pp": 1024,
                 "tg": a.tg, **m, "peak_footprint_bytes": ps.peak}
            results.append(r)
            print(f"[{a.label}] batch {bs}x: PP {fmt(r['pp_tps'])}  TG {fmt(r['tg_tps'])} tok/s total  "
                  f"avg TTFT {fmt(r['avg_ttft_ms'])} ms", flush=True)
    finally:
        await client.aclose()

    return {
        "label": a.label,
        "harness": f"oMLX {OMLX_VERSION} external benchmark (extracted)",
        "base_url": a.base_url,
        "model": a.model,
        "extra_body": json.loads(a.extra_body),
        "context_profile": a.profile.value,
        "warmup_mode": a.warmup.value,
        "generation_length": a.tg,
        "date": datetime.now().isoformat(timespec="seconds"),
        "host": chip(),
        "total_time_s": round(time.perf_counter() - t0, 1),
        "results": results,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", required=True, help="e.g. http://127.0.0.1:8000/v1")
    ap.add_argument("--model", required=True)
    ap.add_argument("--label", default=None)
    ap.add_argument("--pp", type=int_list, default=[1024, 4096, 8192, 16384, 32768],
                    help=f"prompt lengths, subset of {VALID_PROMPT_LENGTHS}")
    ap.add_argument("--tg", type=int, default=128)
    ap.add_argument("--batch", type=int_list, default=[], help=f"subset of {VALID_BATCH_SIZES}")
    ap.add_argument("--profile", type=BenchmarkContextProfile, default=BenchmarkContextProfile.CODE_PYTHON)
    ap.add_argument("--warmup", type=BenchmarkWarmupMode, default=BenchmarkWarmupMode.QUICK)
    ap.add_argument("--extra-body", default="{}", help='JSON, e.g. \'{"reasoning_effort":"low"}\'')
    ap.add_argument("--omlx-key", action="store_true", help="send oMLX's API key (~/.omlx/settings.json)")
    ap.add_argument("--api-key-env", default="BENCH_API_KEY", help="env var holding an API key")
    ap.add_argument("--repeat", type=int, default=1, help="(addition) runs per single test")
    ap.add_argument("--pid", type=int, default=None, help="(addition) server PID for peak phys_footprint")
    ap.add_argument("--out", type=Path, default=None, help="write results JSON here")
    a = ap.parse_args()
    for p in a.pp:
        if p not in VALID_PROMPT_LENGTHS:
            ap.error(f"--pp {p} not in oMLX's VALID_PROMPT_LENGTHS {VALID_PROMPT_LENGTHS}")
    for b in a.batch:
        if b not in VALID_BATCH_SIZES:
            ap.error(f"--batch {b} not in oMLX's VALID_BATCH_SIZES {VALID_BATCH_SIZES}")
    a.label = a.label or a.base_url

    report = asyncio.run(main_async(a))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(report, indent=2))
        print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
