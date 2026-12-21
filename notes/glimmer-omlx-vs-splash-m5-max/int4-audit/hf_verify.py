#!/usr/bin/env python3
"""Check a downloaded HF repo against the hub: size + SHA-256 of every LFS file at a pinned revision.
  python3 -I hf_verify.py <repo_id> <revision> <local_dir>"""
import hashlib, json, sys, urllib.request
from pathlib import Path
repo, rev, folder = sys.argv[1], sys.argv[2], Path(sys.argv[3])
meta = json.load(urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}/revision/{rev}?blobs=true"))
bad = 0
for s in meta["siblings"]:
    lfs = s.get("lfs")
    if not lfs: continue
    p = folder / s["rfilename"]
    if not p.exists(): print("MISSING", s["rfilename"]); bad += 1; continue
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 24), b""): h.update(chunk)
    ok = h.hexdigest() == lfs["sha256"] and p.stat().st_size == lfs["size"]
    bad += not ok
    print("ok  " if ok else "BAD ", s["rfilename"], f"{p.stat().st_size/1e9:.2f} GB")
print("ALL MATCH" if not bad else f"{bad} PROBLEM(S)")
