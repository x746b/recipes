#!/usr/bin/env python3
"""Stock-free static scan of a safetensors checkpoint.

Checks that need no reference model:
  1. integrity   - sha256 of each shard vs the etag hf stored in .cache/huggingface/download
  2. structure   - header JSON, padding, offsets contiguous, no trailing/gap bytes,
                   dtype*shape == byte size, index.json weight_map == shard contents
  3. tensors     - NaN/Inf, absmax, std; for F32: share of words with low16 == 0
                   (BF16-upcast tensors should be exactly 100%; any non-zero low bits
                   there are a payload candidate and get dumped/scanned)
  4. low bits    - lowest-byte histogram per F32 tensor (printable-ASCII share, chi2 vs
                   uniform) and a search for long magic signatures in the low-byte and
                   low-16 streams

What it cannot do: an encrypted payload in the low bits of a true-FP32 tensor looks like
noise. That needs the diff against stock (round to BF16, compare). See diff_stock.py.

Run with numpy available (oMLX python):  omlx-py -I static_scan.py <model_dir> [--label X]
"""
import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import math
import os
import struct
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DT_SIZE = {"F64": 8, "F32": 4, "F16": 2, "BF16": 2, "I64": 8, "I32": 4, "I16": 2,
           "I8": 1, "U8": 1, "BOOL": 1, "F8_E4M3": 1, "F8_E5M2": 1}
CHUNK = 1 << 26  # elements per slice
MAGICS = {
    "elf64": b"\x7fELF\x02\x01\x01",
    "macho-arm64": b"\xcf\xfa\xed\xfe\x0c\x00\x00\x01",
    "macho-x86_64": b"\xcf\xfa\xed\xfe\x07\x00\x00\x01",
    "pe-dos-stub": b"This program cannot",
    "shebang-sh": b"#!/bin/",
    "shebang-env": b"#!/usr/bin/env",
    "http-url": b"http://",
    "https-url": b"https://",
    "py-import-os": b"import os",
    "py-subprocess": b"subprocess",
    "zip-local": b"PK\x03\x04\x14\x00",
    "gzip-deflate": b"\x1f\x8b\x08\x00\x00\x00",
    # >= 6 bytes only: 3-byte pickle \x80\x04\x95 hit ~1100x by chance in 27e9 bytes
    "pickle-builtins": b"\x8c\x08builtins",
    "pickle-posix-system": b"\x8c\x05posix\x94\x8c\x06system",
    "base64-elf": b"f0VMRgIBAQ",
    "base64-shebang": b"IyEvYmluL",
}


HASHED = {}  # shard -> bytes hashed so far (progress)


class Findings(list):
    """List that echoes each finding as soon as it is recorded."""

    def append(self, x):
        print(f"  !! FINDING: {x}", flush=True)
        super().append(x)

    def __iadd__(self, xs):
        for x in xs:
            self.append(x)
        return self


def gb(n):
    return f"{n / 1e9:.1f} GB"


def fmt_eta(sec):
    sec = int(sec)
    return f"{sec // 60}m{sec % 60:02d}s"


def sha256_file(path):
    h = hashlib.sha256()
    key = os.path.basename(path)
    HASHED[key] = 0
    with open(path, "rb", buffering=0) as f:
        while True:
            b = f.read(1 << 24)
            if not b:
                break
            h.update(b)
            HASHED[key] += len(b)
    return h.hexdigest()


def expected_sha(model_dir, name):
    p = os.path.join(model_dir, ".cache", "huggingface", "download", name + ".metadata")
    try:
        with open(p) as f:
            lines = f.read().split("\n")
        return lines[1].strip() or None
    except OSError:
        return None


def read_header(path):
    with open(path, "rb") as f:
        n = struct.unpack("<Q", f.read(8))[0]
        raw = f.read(n)
    return n, raw


def structure(path, hlen, raw):
    issues = []
    size = os.path.getsize(path)
    stripped = raw.rstrip(b" ")
    if raw[len(stripped):].strip(b" "):
        issues.append("header padding contains non-space bytes")
    try:
        txt = stripped.decode("utf-8")
    except UnicodeDecodeError:
        issues.append("header not utf-8")
        txt = stripped.decode("utf-8", "replace")
    if any(ord(c) > 126 or (ord(c) < 32 and c not in "\n\t") for c in txt):
        issues.append("header has non-ASCII / control characters")
    hdr = json.loads(txt)
    meta = hdr.pop("__metadata__", None)
    spans = []
    for name, t in hdr.items():
        a, b = t["data_offsets"]
        n = math.prod(t["shape"]) if t["shape"] else 1
        if t["dtype"] in DT_SIZE and n * DT_SIZE[t["dtype"]] != b - a:
            issues.append(f"{name}: size mismatch {b - a} vs {n}*{DT_SIZE[t['dtype']]}")
        extra = set(t) - {"dtype", "shape", "data_offsets"}
        if extra:
            issues.append(f"{name}: extra header keys {sorted(extra)}")
        spans.append((a, b, name))
    spans.sort()
    pos = 0
    for a, b, name in spans:
        if a > pos:
            issues.append(f"gap of {a - pos} bytes before {name}")
        elif a < pos:
            issues.append(f"overlap at {name}")
        pos = max(pos, b)
    data_len = size - 8 - hlen
    if pos != data_len:
        issues.append(f"data region {data_len} bytes but tensors cover {pos} "
                      f"({data_len - pos:+d} trailing)")
    return hdr, meta, issues


def scan_tensor(mm, base, name, t, magic_hits, findings):
    dtype = t["dtype"]
    a, b = t["data_offsets"]
    n = (b - a) // DT_SIZE.get(dtype, 1)
    rec = {"name": name, "dtype": dtype, "shape": t["shape"], "n": n}
    if dtype not in ("F32", "F16", "BF16"):
        return rec
    nonfinite = 0
    absmax = 0.0
    s1 = s2 = 0.0
    low0 = 0
    hist = np.zeros(256, dtype=np.int64)
    nonzero_low_bytes = []  # only kept for tensors that look BF16-upcast
    tail = {"lo8": b"", "lo16": b""}
    for off in range(0, n, CHUNK):
        m = min(CHUNK, n - off)
        if dtype == "F32":
            u = np.frombuffer(mm, dtype="<u4", count=m, offset=base + a + off * 4)
            x = u.view("<f4")
        else:
            u = np.frombuffer(mm, dtype="<u2", count=m, offset=base + a + off * 2)
            x = (u.astype(np.uint32) << 16).view("<f4") if dtype == "BF16" else u.view("<f2")
        fin = np.isfinite(x)
        nf = m - int(np.count_nonzero(fin))
        nonfinite += nf
        xf = x[fin].astype(np.float64) if nf else x.astype(np.float64)
        if xf.size:
            absmax = max(absmax, float(np.abs(xf).max()))
            s1 += float(xf.sum())
            s2 += float(np.dot(xf, xf))
        if dtype != "F32":
            continue
        lo16 = (u & 0xFFFF).astype(np.uint16)
        z = int(np.count_nonzero(lo16 == 0))
        low0 += z
        lo8 = (u & 0xFF).astype(np.uint8)
        hist += np.bincount(lo8, minlength=256)
        if z < m and (z / m) > 0.99:
            nz = lo16[lo16 != 0]
            nonzero_low_bytes.append(nz.astype("<u2").tobytes())
        # magic search on the low-byte and low-16 streams (carry a tail across chunks)
        for key, stream in (("lo8", lo8.tobytes()), ("lo16", lo16.astype("<u2").tobytes())):
            buf = tail[key] + stream
            for mname, sig in MAGICS.items():
                i = buf.find(sig)
                if i >= 0:
                    magic_hits.append({"tensor": name, "stream": key, "magic": mname,
                                       "elem_offset": off})
            tail[key] = buf[-32:]
    mean = s1 / max(n - nonfinite, 1)
    rec.update(nonfinite=nonfinite, absmax=absmax,
               std=math.sqrt(max(s2 / max(n - nonfinite, 1) - mean * mean, 0.0)))
    if dtype == "F32":
        frac0 = low0 / n
        rec["low16_zero_frac"] = frac0
        rec["kind"] = "bf16-upcast" if frac0 > 0.99 else "fp32"
        tot = hist.sum()
        printable = int(hist[0x20:0x7F].sum()) / tot
        exp = tot / 256
        chi2 = float(((hist - exp) ** 2 / exp).sum())
        rec["lo8_printable"] = printable
        rec["lo8_chi2"] = chi2
        if rec["kind"] == "bf16-upcast" and low0 < n:
            blob = b"".join(nonzero_low_bytes)
            findings.append(f"{name}: BF16-upcast tensor has {n - low0} words with "
                            f"non-zero low16 (payload candidate)")
            rec["nonzero_low16_words"] = n - low0
            rec["nonzero_low16_sample_hex"] = blob[:256].hex()
    if nonfinite:
        findings.append(f"{name}: {nonfinite} NaN/Inf values")
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("model_dir")
    ap.add_argument("--label", default=None)
    ap.add_argument("--no-hash", action="store_true")
    args = ap.parse_args()
    md = os.path.abspath(args.model_dir)
    label = args.label or os.path.basename(md)
    out = os.path.join(HERE, "results",
                       dt.datetime.now().strftime("%Y%m%d-%H%M%S") + f"-static-{label}")
    os.makedirs(out, exist_ok=True)
    shards = sorted(f for f in os.listdir(md) if f.endswith(".safetensors"))
    t0 = time.time()
    sizes = {sh: os.path.getsize(os.path.join(md, sh)) for sh in shards}
    total = sum(sizes.values())
    print(f"Static scan of {md}")
    print(f"  {len(shards)} shards, {gb(total)}; results -> {out}")
    print("  checks: sha256 vs hf etag (background threads) | header/offset structure |"
          " NaN/Inf + stats | low16 zero share (BF16-upcast detection) |"
          " low-byte histogram | magic signatures in low bits", flush=True)
    pool = cf.ThreadPoolExecutor(max_workers=len(shards) or 1)
    hash_futs = {} if args.no_hash else {s: pool.submit(sha256_file, os.path.join(md, s))
                                         for s in shards}
    findings, magic_hits, tensors, shard_info = Findings(), [], [], {}
    done_bytes = 0
    last_print = 0.0
    all_names = {}
    for s in shards:
        p = os.path.join(md, s)
        hlen, raw = read_header(p)
        hdr, meta, issues = structure(p, hlen, raw)
        print(f"\n== {s} ({gb(sizes[s])}): header {hlen} B, {len(hdr)} tensors, "
              f"__metadata__={meta}, structure "
              f"{'OK' if not issues else str(len(issues)) + ' issue(s)'}", flush=True)
        shard_info[s] = {"size": os.path.getsize(p), "header_len": hlen,
                         "metadata": meta, "tensors": len(hdr), "issues": issues}
        findings += [f"{s}: {i}" for i in issues]
        for name in hdr:
            if name in all_names:
                findings.append(f"duplicate tensor {name} in {s} and {all_names[name]}")
            all_names[name] = s
        with open(p, "rb") as f:
            mm = np.memmap(f, dtype=np.uint8, mode="r")
            base = 8 + hlen
            items = sorted(hdr.items(), key=lambda kv: kv[1]["data_offsets"][0])
            for i, (name, t) in enumerate(items):
                nh = len(magic_hits)
                rec = scan_tensor(mm, base, name, t, magic_hits, findings)
                tensors.append(dict(rec, shard=s))
                for h in magic_hits[nh:]:
                    print(f"  !! MAGIC: {h['magic']} in {name} ({h['stream']} stream)", flush=True)
                done_bytes += t["data_offsets"][1] - t["data_offsets"][0]
                now = time.time()
                if now - last_print >= 15 or i == len(items) - 1:
                    last_print = now
                    el = now - t0
                    rate = done_bytes / el if el else 0
                    eta = (total - done_bytes) / rate if rate else 0
                    hashed = sum(HASHED.values())
                    kind = rec.get("kind", rec["dtype"])
                    lz = rec.get("low16_zero_frac")
                    lz = f", low16=0 {lz:.1%}" if lz is not None else ""
                    print(f"[{fmt_eta(el)}] scan {gb(done_bytes)}/{gb(total)} "
                          f"({done_bytes / total:.0%}, {rate / 1e6:.0f} MB/s, ETA {fmt_eta(eta)}) "
                          f"| hash {hashed / total:.0%} | {i + 1}/{len(items)} {name} "
                          f"[{kind}{lz}] | findings {len(findings)}", flush=True)
            del mm
    print("\n== index.json weight_map vs shard contents", flush=True)
    idx_path = os.path.join(md, "model.safetensors.index.json")
    if os.path.exists(idx_path):
        with open(idx_path) as f:
            wm = json.load(f).get("weight_map", {})
        if wm != all_names:
            miss = set(all_names) - set(wm)
            extra = set(wm) - set(all_names)
            moved = [k for k in set(wm) & set(all_names) if wm[k] != all_names[k]]
            findings.append(f"index.json weight_map mismatch: {len(miss)} unlisted, "
                            f"{len(extra)} phantom, {len(moved)} wrong shard")
    if hash_futs:
        print(f"== waiting for sha256 threads ({sum(HASHED.values()) / total:.0%} done)", flush=True)
    for s, fut in hash_futs.items():
        got = fut.result()
        print(f"   {s}: {'OK' if got == expected_sha(md, s) else 'MISMATCH/none'}", flush=True)
        exp = expected_sha(md, s)
        shard_info[s]["sha256"] = got
        shard_info[s]["sha256_expected"] = exp
        if exp is None:
            findings.append(f"{s}: no hf etag to compare sha256 against")
        elif exp != got:
            findings.append(f"{s}: SHA256 MISMATCH (got {got}, hf etag {exp})")
    pool.shutdown()

    print("== low-byte outlier analysis across FP32 tensors", flush=True)
    # low-byte outliers among true-FP32 tensors (robust z on printable share and chi2)
    fp = [t for t in tensors if t.get("kind") == "fp32" and t["n"] >= 1 << 16]
    outliers = []
    if fp:
        pr = np.array([t["lo8_printable"] for t in fp])
        ch = np.array([t["lo8_chi2"] / t["n"] for t in fp])
        for arr, key in ((pr, "lo8_printable"), (ch, "lo8_chi2_per_elem")):
            med = float(np.median(arr))
            mad = float(np.median(np.abs(arr - med))) or 1e-12
            for t, v in zip(fp, arr):
                z = (v - med) / (1.4826 * mad)
                if abs(z) > 8:
                    outliers.append({"tensor": t["name"], "metric": key, "value": float(v),
                                     "median": med, "robust_z": float(z)})
    kinds = {}
    for t in tensors:
        kinds.setdefault(t.get("kind", t["dtype"]), []).append(t)
    res = {"model_dir": md, "seconds": round(time.time() - t0, 1), "shards": shard_info,
           "findings": findings, "magic_hits": magic_hits, "lowbyte_outliers": outliers,
           "tensors": tensors}
    with open(os.path.join(out, "static.json"), "w") as f:
        json.dump(res, f, indent=1)
    L = [f"# Static scan: {label}", "", f"- dir: `{md}`", f"- time: {res['seconds']} s", ""]
    L.append("## Shards")
    for s, i in shard_info.items():
        ok = "n/a" if "sha256" not in i else ("OK" if i["sha256"] == i["sha256_expected"] else "MISMATCH")
        L.append(f"- {s}: {i['tensors']} tensors, {i['size']} B, sha256 {ok}, "
                 f"metadata {i['metadata']}, issues {len(i['issues'])}")
    L += ["", "## Tensor kinds"]
    for k, v in kinds.items():
        L.append(f"- {k}: {len(v)} tensors, {sum(t['n'] for t in v):,} params")
    L += ["", f"## Findings ({len(findings)})"] + ([f"- {x}" for x in findings] or ["- none"])
    L += ["", f"## Magic signature hits ({len(magic_hits)})"]
    L += [f"- {h['magic']} in {h['tensor']} ({h['stream']}, chunk @{h['elem_offset']})"
          for h in magic_hits[:50]]
    L += ["", f"## Low-byte outliers, |robust z| > 8 ({len(outliers)})"]
    L += [f"- {o['tensor']}: {o['metric']}={o['value']:.5f} (median {o['median']:.5f}, "
          f"z {o['robust_z']:.1f})" for o in outliers[:50]]
    with open(os.path.join(out, "summary.md"), "w") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))
    print(f"\nwritten: {out}")


if __name__ == "__main__":
    sys.exit(main())
