#!/usr/bin/env python3
"""Explain a non-uniform low-bit pattern in an F32 [vocab, hidden] tensor (embed_tokens).

Hypothesis (benign): rows of tokens that never got a gradient were only touched by weight
decay (w <- w * (1 - lr*wd)), so their F32 low bits are a deterministic function of the
original BF16 value -> few distinct values per row, no capacity for hidden data.
Rows of trained tokens look like noise (every value distinct).

Per row: number of distinct u32 values (out of hidden), lo8 chi2 vs uniform.
Then for "stale" rows: global distinct u32 vs distinct hi16 -> if ~equal, low16 is a
function of hi16 (zero payload capacity).

Usage: omlx-py -I embed_probe.py <model_dir> [tensor_name] [--tokenizer tokenizer.json]
"""
import argparse
import json
import os
import struct
import sys
import time

import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("model_dir")
ap.add_argument("tensor", nargs="?", default="model.language_model.embed_tokens.weight")
ap.add_argument("--rows-per-chunk", type=int, default=4096)
args = ap.parse_args()
md = os.path.abspath(args.model_dir)
idx = json.load(open(os.path.join(md, "model.safetensors.index.json")))["weight_map"]
shard = os.path.join(md, idx[args.tensor])
with open(shard, "rb") as f:
    hl = struct.unpack("<Q", f.read(8))[0]
    hdr = json.loads(f.read(hl))
t = hdr[args.tensor]
assert t["dtype"] == "F32", t["dtype"]
V, H = t["shape"]
a, _ = t["data_offsets"]
print(f"{args.tensor}: [{V}, {H}] in {os.path.basename(shard)}", flush=True)
mm = np.memmap(shard, dtype="<u4", mode="r", offset=8 + hl + a, shape=(V, H))

t0 = time.time()
distinct = np.empty(V, dtype=np.int32)
chi2 = np.empty(V, dtype=np.float64)
exp = H / 256
for r0 in range(0, V, args.rows_per_chunk):
    blk = np.asarray(mm[r0:r0 + args.rows_per_chunk])
    s = np.sort(blk, axis=1)
    distinct[r0:r0 + len(blk)] = 1 + np.count_nonzero(np.diff(s, axis=1), axis=1)
    lo8 = (blk & 0xFF).astype(np.int64)
    rows = np.arange(len(blk))[:, None] * 256
    hist = np.bincount((rows + lo8).ravel(), minlength=len(blk) * 256).reshape(len(blk), 256)
    chi2[r0:r0 + len(blk)] = ((hist - exp) ** 2 / exp).sum(axis=1)
    if (r0 // args.rows_per_chunk) % 10 == 0:
        print(f"  [{time.time() - t0:5.0f}s] rows {r0 + len(blk)}/{V}", flush=True)

frac = distinct / H
print("\nDistinct-values-per-row histogram (share of row that is distinct):")
edges = [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, .99, 1.0001]
cnt, _ = np.histogram(frac, bins=edges)
for lo, hi, c in zip(edges[:-1], edges[1:], cnt):
    print(f"  {lo:4.2f}-{min(hi, 1):4.2f}: {c:7d} rows")
stale = frac < 0.9
print(f"\nstale rows (distinct < 90%): {int(stale.sum())} / {V}; "
      f"median chi2 stale {np.median(chi2[stale]) if stale.any() else float('nan'):.0f} "
      f"vs live {np.median(chi2[~stale]):.0f} (uniform ~255)")

# Is low16 a function of hi16 in stale rows?
if stale.any():
    sel = np.flatnonzero(stale)
    sample = sel if len(sel) <= 20000 else np.sort(np.random.default_rng(0).choice(sel, 20000, replace=False))
    vals = np.asarray(mm[sample]).ravel()
    u_all = np.unique(vals)
    u_hi = np.unique(u_all >> 16)
    print(f"stale sample {len(sample)} rows, {vals.size:,} values: distinct u32 {u_all.size:,}, "
          f"distinct hi16 {u_hi.size:,} -> {u_all.size / u_hi.size:.3f} low16 variants per hi16")
    live = np.flatnonzero(~stale)[:len(sample)]
    lv = np.unique(np.asarray(mm[live]).ravel())
    print(f"live  sample {len(live)} rows: distinct u32 {lv.size:,}, distinct hi16 "
          f"{np.unique(lv >> 16).size:,} -> {lv.size / np.unique(lv >> 16).size:.1f} per hi16")

tok = os.path.join(md, "tokenizer.json")
if os.path.exists(tok):
    vocab = json.load(open(tok, encoding="utf-8"))["model"]["vocab"]
    inv = {i: s for s, i in vocab.items()}
    for added in json.load(open(tok, encoding="utf-8")).get("added_tokens", []):
        inv[added["id"]] = added["content"]
    def show(ids):
        return " ".join(repr(inv.get(int(i), f"<{i}>"))[:24] for i in ids)
    st = np.flatnonzero(stale)
    lv = np.flatnonzero(~stale)
    rng = np.random.default_rng(1)
    print("\nsample stale-row tokens:", show(rng.choice(st, min(25, len(st)), replace=False)) if len(st) else "-")
    print("\nsample live-row tokens: ", show(rng.choice(lv, min(25, len(lv)), replace=False)))
    print(f"\nlive rows among ids < 256 (byte tokens): {int((~stale[:256]).sum())}/256; "
          f"ids >= {len(vocab)} (added/special): live {int((~stale[len(vocab):]).sum())}"
          f"/{V - len(vocab)}")
np.save(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "embed_distinct.npy"), distinct)
print(f"\ndone in {time.time() - t0:.0f}s")
