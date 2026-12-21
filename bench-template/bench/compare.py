#!/usr/bin/env python3
"""Side-by-side markdown table of two or more run_bench.py result files.

  python3 -I compare.py results/omlx.json results/oxil.json
Single tests with --repeat are summarised as the median per (pp) bucket.
Runs that hit a server-side cache (cached_tokens > CACHE_TOL, e.g. oxil's HYPIC chunk reuse,
which the harness's UUID prefix does not defeat) are excluded and counted in "cache-hit runs".
"""

CACHE_TOL = 64  # chat-template / system tokens may be legitimately cached

import json
import statistics
import sys
from pathlib import Path


def med(vals):
    vals = [v for v in vals if v is not None]
    return statistics.median(vals) if vals else None


def f(v, nd=0):
    return "-" if v is None else f"{v:,.{nd}f}"


def gib(b):
    return None if b is None else b / 2**30


def main() -> None:
    reports = [json.loads(Path(p).read_text()) for p in sys.argv[1:]]
    if not reports:
        raise SystemExit(__doc__)
    labels = [r["label"] for r in reports]

    print("Single request (median over repeats): PP tok/s | TG tok/s | TTFT ms | peak GiB\n")
    print("| Test | " + " | ".join(f"{l} PP | {l} TG | {l} TTFT | {l} GiB" for l in labels) + " |")
    print("|---|" + "---:|" * 4 * len(labels))
    skipped: dict[str, int] = {}
    pps = sorted({x["requested_pp"] for r in reports for x in r["results"] if x["test_type"] == "single"})
    for pp in pps:
        cells = []
        for r in reports:
            allx = [x for x in r["results"] if x["test_type"] == "single" and x["requested_pp"] == pp]
            xs = [x for x in allx if (x.get("cached_tokens") or 0) <= CACHE_TOL]
            skipped[r["label"]] = skipped.get(r["label"], 0) + len(allx) - len(xs)
            if not xs:
                cells.append("- | - | - | -")
                continue
            cells.append(
                f"{f(med([x['processing_tps'] for x in xs]))} | {f(med([x['gen_tps'] for x in xs]), 1)} | "
                f"{f(med([x['ttft_ms'] for x in xs]))} | {f(gib(med([x.get('peak_footprint_bytes') for x in xs])), 1)}"
            )
        print(f"| pp{pp}/tg{reports[0]['generation_length']} | " + " | ".join(cells) + " |")

    if any(skipped.values()):
        print("\ncache-hit runs excluded: " + ", ".join(f"{k} {v}" for k, v in skipped.items() if v))

    bss = sorted({x["batch_size"] for r in reports for x in r["results"] if x["test_type"] == "batch"})
    if bss:
        print("\nBatch (pp1024 each): total TG tok/s | avg TTFT ms\n")
        print("| Batch | " + " | ".join(f"{l} TG | {l} TTFT" for l in labels) + " |")
        print("|---|" + "---:|" * 2 * len(labels))
        for bs in bss:
            cells = []
            for r in reports:
                xs = [x for x in r["results"] if x["test_type"] == "batch" and x["batch_size"] == bs]
                cells.append(f"{f(xs[0]['tg_tps'], 1)} | {f(xs[0]['avg_ttft_ms'])}" if xs else "- | -")
            print(f"| {bs}x | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
