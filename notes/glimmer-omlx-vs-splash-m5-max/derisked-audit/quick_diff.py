#!/usr/bin/env python3
"""Which tensors of a modified checkpoint differ from its stock base? Raw byte compare, no model loading.

  python3 -I quick_diff.py <candidate_dir> <stock_dir>
Reads both sets of safetensors through mmap (no numpy/torch needed) and reports missing/extra tensors,
dtype/shape changes and the changed tensors grouped by module and layer. For a deeper audit (rank of the
edit, low-bit payloads) use ../../../scripts/diff_stock.py.
"""

import collections
import json
import mmap
import re
import sys
from pathlib import Path


def index(folder):
    out = {}
    for f in sorted(Path(folder).glob("*.safetensors")):
        with open(f, "rb") as fh:
            n = int.from_bytes(fh.read(8), "little")
            header = json.loads(fh.read(n))
        for k, v in header.items():
            if k != "__metadata__":
                a, b = v["data_offsets"]
                out[k] = (f, 8 + n + a, 8 + n + b, v["dtype"], v["shape"])
    return out


def main():
    cand, stock = index(sys.argv[1]), index(sys.argv[2])
    maps = {}

    def raw(t):
        if t[0] not in maps:
            fh = open(t[0], "rb")
            maps[t[0]] = mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
        return maps[t[0]][t[1]:t[2]]

    changed, meta = [], []
    for k in sorted(stock):
        if k not in cand:
            continue
        if (cand[k][3], cand[k][4]) != (stock[k][3], stock[k][4]):
            meta.append(k)
        elif raw(cand[k]) != raw(stock[k]):
            changed.append(k)

    print("tensors: stock", len(stock), "candidate", len(cand))
    print("missing in candidate:", sorted(set(stock) - set(cand))[:5], "| extra:", sorted(set(cand) - set(stock))[:5])
    print("dtype/shape changed:", meta[:5])
    print("changed tensors:", len(changed))
    for k, n in collections.Counter(re.sub(r"layers\.\d+\.", "layers.N.", k) for k in changed).most_common():
        print(f"  {n:3d} x {k}")
    layers = sorted({int(m.group(1)) for k in changed for m in [re.search(r"layers\.(\d+)\.", k)] if m})
    print("layers touched:", f"{layers[0]}-{layers[-1]} ({len(layers)} layers)" if layers else "none")


if __name__ == "__main__":
    main()
