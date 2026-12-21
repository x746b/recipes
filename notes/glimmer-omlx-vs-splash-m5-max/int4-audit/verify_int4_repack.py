#!/usr/bin/env python3
"""X-ray an MLX repack of Meta's Muse Glimmer 1.5 INT4 against the official packed checkpoint.

Independent of the repack's own converter: the reference is Meta's packed_quant_config.json.
  official LM   : uint4 codes (2 per byte, low nibble = even column), FP16 scale + fractional offset per
                  256 columns; w = (q + offset) * scale
  official vis. : int4_affine (codes, FP16 scale + min per 32) and int8_symmetric (int8, FP16 scale per 32)
  repack (MLX)  : uint32-packed codes (8 x 4-bit or 4 x 8-bit, lowest bits first), BF16 scales + biases;
                  w = q * scales + biases

Per module it checks:
  codes   - every quantization code identical (q/k rows: also tries the half-split <-> interleaved order)
  weights - both sides dequantized to BF16 the way their runtime does; share of identical elements,
            max |diff| in units of the group's quantization step, relative error ||d|| / ||w||
and for everything else: tensor inventory (missing / extra) and unquantized tensors byte-for-byte.

  /opt/homebrew/opt/omlx/libexec/bin/python3 -I verify_int4_repack.py <official_dir> <repack_dir> [--limit N]
Runs on the CPU (MLX), one tensor at a time. Writes a JSON report next to this script.
"""

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import mlx.core as mx

mx.set_default_device(mx.cpu)
BF16, F32 = mx.bfloat16, mx.float32


class Shards:
    """Lazy tensor access across safetensors shards (one shard in memory at a time)."""

    def __init__(self, folder):
        self.folder = Path(folder)
        index = self.folder / "model.safetensors.index.json"
        if index.exists():
            self.map = json.loads(index.read_text())["weight_map"]
        else:  # single-file checkpoint: read the safetensors header (8-byte length + JSON)
            single = self.folder / "model.safetensors"
            with open(single, "rb") as f:
                header = json.loads(f.read(int.from_bytes(f.read(8), "little")))
            self.map = {k: single.name for k in header if k != "__metadata__"}
        self._name, self._data = None, None

    def has(self, name):
        return name in self.map

    def present(self, name):
        return (self.folder / self.map[name]).exists()

    def get(self, name):
        shard = self.map[name]
        if shard != self._name:
            self._data, self._name = None, None
            self._data, self._name = mx.load(str(self.folder / shard)), shard
        return self._data[name]


def repack_name(official):
    """Official tensor prefix -> repack prefix (MLX / mlx-vlm naming)."""
    for a, b in (("model.language_model.", "language_model.model."), ("model.vision_tower.", "vision_tower.")):
        if official.startswith(a):
            return b + official[len(a):]
    if official.startswith("model."):
        return official[len("model."):]
    return official


def candidates(prefix, rp):
    names = [repack_name(prefix), "language_model." + prefix, prefix]
    return [n for n in names if rp.has(n + ".weight") or rp.has(n)] or names[:1]


def unpack_nibbles_u8(p):          # official: [N, K/2] uint8 -> [N, K]
    p = p.astype(mx.uint8)
    lo, hi = mx.bitwise_and(p, 0x0F), mx.right_shift(p, 4)
    return mx.stack([lo, hi], axis=-1).reshape(p.shape[0], -1)


def unpack_mlx(w, bits):           # repack: [N, K*bits/32] uint32 -> [N, K]
    per = 32 // bits
    mask = (1 << bits) - 1
    parts = [mx.bitwise_and(mx.right_shift(w, bits * j), mask) for j in range(per)]
    return mx.stack(parts, axis=-1).reshape(w.shape[0], -1).astype(mx.uint8)


def expand(g, group):              # [N, K/group] -> [N, K]
    return mx.repeat(g, group, axis=1)


def head_interleave_perm(n_rows, head_dim=128):
    """Row order half-split [0..63 | 64..127] -> interleaved [0, 64, 1, 65, ...] within each head."""
    half = head_dim // 2
    one = [i // 2 + (half if i % 2 else 0) for i in range(head_dim)]
    return mx.array([h * head_dim + j for h in range(n_rows // head_dim) for j in one])


def compare_weights(w_off, w_rep, step):
    """Both [N, K] float32 already rounded through BF16; step = quantization step per element."""
    d = mx.abs(w_off - w_rep)
    equal = float(mx.mean((d == 0).astype(F32)).item())
    max_steps = float(mx.max(d / mx.maximum(mx.abs(step), 1e-30)).item())
    rel = float((mx.sqrt(mx.sum(d * d)) / mx.maximum(mx.sqrt(mx.sum(w_off * w_off)), 1e-30)).item())
    return {"equal": equal, "max_diff_steps": max_steps, "rel_err": rel}


def check_module(prefix, kind, op, rp):
    rname = candidates(prefix, rp)[0]
    rw, rs, rb = rname + ".weight", rname + ".scales", rname + ".biases"
    if not (rp.has(rw) and rp.has(rs) and rp.has(rb)):
        return {"status": "MISSING_IN_REPACK", "repack_name": rname}
    if not rp.present(rw):
        return {"status": "NOT_DOWNLOADED"}

    if kind == "lm":
        q = unpack_nibbles_u8(op.get(prefix + ".weight_packed"))
        sc, off = op.get(prefix + ".weight_scale").astype(F32), op.get(prefix + ".weight_offset").astype(F32)
        group, bits = 256, 4
        w_off = ((q.astype(F32) + expand(off, group)) * expand(sc, group)).astype(BF16).astype(F32)
        step = expand(sc, group)
    elif kind == "vis4":
        q = unpack_nibbles_u8(op.get(prefix + ".weight_packed"))
        sc, mn = op.get(prefix + ".weight_scale").astype(F32), op.get(prefix + ".weight_min").astype(F32)
        group, bits = 32, 4
        w_off = (q.astype(F32) * expand(sc, group) + expand(mn, group)).astype(BF16).astype(F32)
        step = expand(sc, group)
    else:  # vis8: int8 symmetric; repack stores u8 = int8 + 128
        w8 = op.get(prefix + ".weight").astype(mx.int16)
        q = (w8 + 128).astype(mx.uint8)
        sc = op.get(prefix + ".weight_scale").astype(F32)
        group, bits = 32, 8
        w_off = (w8.astype(F32) * expand(sc, group)).astype(BF16).astype(F32)
        step = expand(sc, group)

    rq = unpack_mlx(rp.get(rw), bits)
    r_s, r_b = rp.get(rs).astype(F32), rp.get(rb).astype(F32)
    rgroup = q.shape[1] // r_s.shape[1]
    res = {"status": "ok", "repack_name": rname, "shape": list(q.shape), "repack_group": rgroup, "bits": bits}

    order = "same"
    codes_equal = q.shape == rq.shape and bool(mx.array_equal(q, rq).item())
    if not codes_equal and q.shape == rq.shape and prefix.endswith(("q_proj", "k_proj")):
        perm = head_interleave_perm(q.shape[0])
        inv = mx.argsort(perm)
        for name, p in (("interleaved", perm), ("de-interleaved", inv)):
            if bool(mx.array_equal(q[p], rq).item()):
                codes_equal, order = True, name
                q, w_off, step = q[p], w_off[p], step[p]
                break
    res["codes_identical"] = codes_equal
    res["row_order"] = order
    if not codes_equal:
        res["status"] = "CODES_DIFFER"
        if q.shape == rq.shape:
            res["code_mismatch_share"] = float(mx.mean((q != rq).astype(F32)).item())
        return res

    w_rep = (rq.astype(F32) * expand(r_s, rgroup) + expand(r_b, rgroup)).astype(BF16).astype(F32)
    res.update(compare_weights(w_off, w_rep, step))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("official")
    ap.add_argument("repack")
    ap.add_argument("--limit", type=int, default=0, help="check only the first N quantized modules (smoke test)")
    a = ap.parse_args()
    op, rp = Shards(a.official), Shards(a.repack)
    t0 = time.time()

    # quantized modules from the official tensor names
    mods = []
    for n in op.map:
        if n.endswith(".weight_packed"):
            p = n[: -len(".weight_packed")]
            mods.append((p, "vis4" if op.has(p + ".weight_min") else "lm"))
        elif n.endswith(".weight") and op.has(n[: -len(".weight")] + ".weight_scale") and not op.has(n[: -len(".weight")] + ".weight_packed"):
            mods.append((n[: -len(".weight")], "vis8"))
    quant_names = {p + s for p, _ in mods for s in (".weight_packed", ".weight_scale", ".weight_offset", ".weight_min", ".weight")}
    plain = [n for n in op.map if n not in quant_names]
    if a.limit:
        mods = mods[: a.limit]

    report = {"official": str(a.official), "repack": str(a.repack), "modules": {}, "plain": {}}
    for i, (p, kind) in enumerate(mods, 1):
        r = check_module(p, kind, op, rp)
        report["modules"][p] = {"kind": kind, **r}
        if r["status"] != "ok" or i % 50 == 0:
            print(f"[{i}/{len(mods)}] {kind:4} {p}: {r['status']}"
                  + (f" equal={r['equal']:.6f} max_steps={r['max_diff_steps']:.4f}" if r["status"] == "ok" else ""), flush=True)

    if not a.limit:
        for n in plain:
            rn = repack_name(n)
            if not rp.has(rn):
                report["plain"][n] = "MISSING_IN_REPACK"
            elif not rp.present(rn):
                report["plain"][n] = "NOT_DOWNLOADED"
            else:
                x, y = op.get(n), rp.get(rn)
                report["plain"][n] = "identical" if (x.shape == y.shape and x.dtype == y.dtype and bool(mx.array_equal(x, y).item())) \
                    else f"DIFFERS ({x.dtype}{list(x.shape)} vs {y.dtype}{list(y.shape)})"
        expected = {repack_name(p) + s for p, _ in mods for s in (".weight", ".scales", ".biases")} | {repack_name(n) for n in plain}
        report["extra_in_repack"] = sorted(set(rp.map) - expected)

    st = Counter(m["status"] for m in report["modules"].values())
    ok = [m for m in report["modules"].values() if m["status"] == "ok"]
    summary = {
        "quantized_modules": dict(st),
        "codes_identical": sum(m.get("codes_identical", False) for m in report["modules"].values()),
        "row_orders": dict(Counter(m.get("row_order") for m in ok)),
        "min_equal_share": min((m["equal"] for m in ok), default=None),
        "max_diff_steps": max((m["max_diff_steps"] for m in ok), default=None),
        "max_rel_err": max((m["rel_err"] for m in ok), default=None),
        "plain_tensors": dict(Counter(v if not v.startswith("DIFFERS") else "DIFFERS" for v in report["plain"].values())),
        "extra_in_repack": len(report.get("extra_in_repack", [])),
        "seconds": round(time.time() - t0),
    }
    report["summary"] = summary
    out = Path(__file__).resolve().parent / f"report-{Path(a.repack).name}.json"
    out.write_text(json.dumps(report, indent=1))
    print(json.dumps(summary, indent=1))
    print("report:", out)


if __name__ == "__main__":
    sys.exit(main())
