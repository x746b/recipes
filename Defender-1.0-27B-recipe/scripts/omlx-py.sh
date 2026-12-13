#!/bin/sh
# Run oMLX's bundled Python (it ships numpy, mlx, tokenizers, safetensors).
# Adjust the interpreter path to your install; this one is the Homebrew formula layout.
# Keep TMPDIR somewhere you control; the scripts write nothing large there.
TMPDIR="${TMPDIR:-/tmp}"
export TMPDIR
exec "$(brew --prefix omlx)/libexec/bin/python3" "$@"
