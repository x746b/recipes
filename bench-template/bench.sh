#!/bin/bash
# Reusable A/B throughput harness: oMLX's own external-endpoint benchmark (extracted unchanged into
# bench/omlx_extbench/) run over HTTP against oMLX, Splash or any OpenAI-compatible server.
# One model resident at a time. Settings live in bench.conf (copy bench.conf.example).
#
#   ./bench.sh setup              # extract oMLX's benchmark (again after every oMLX upgrade)
#   ./bench.sh check              # harness self-test against a fake server, ports, oMLX model visible
#   ./bench.sh omlx   [label]     # apply OMLX_SETTINGS, run, decode stats from server.log
#   ./bench.sh splash [label]     # start Splash on SPLASH_PORT, run, stats from /metrics, stop it
#   ./bench.sh url    [label]     # any other OpenAI-compatible server (URL_BASE, URL_MODEL)
#   ./bench.sh compare [label...] # side-by-side tables (default: every results/*.json)
#
# Env overrides PP, BATCH, REPEAT, OMLX_ID, OMLX_SETTINGS for one run, e.g.  PP=1024,8192 REPEAT=1 BATCH= ./bench.sh omlx quick
set -euo pipefail
cd "$(dirname "$0")"

[[ -f bench.conf ]] || { echo "no bench.conf: cp bench.conf.example bench.conf and edit it"; exit 1; }
# shellcheck source=/dev/null
_env_pp=${PP-__unset}; _env_batch=${BATCH-__unset}; _env_repeat=${REPEAT-__unset}
_env_id=${OMLX_ID-__unset}; _env_set=${OMLX_SETTINGS-__unset}
source bench.conf
[[ $_env_pp != __unset ]] && PP=$_env_pp
[[ $_env_batch != __unset ]] && BATCH=$_env_batch
[[ $_env_repeat != __unset ]] && REPEAT=$_env_repeat
[[ $_env_id != __unset ]] && OMLX_ID=$_env_id
[[ $_env_set != __unset ]] && OMLX_SETTINGS=$_env_set

PY=/opt/homebrew/opt/omlx/libexec/bin/python3     # oMLX's Python has httpx + pydantic for the harness
LOG=~/.omlx/logs/server.log
mkdir -p results

auth() { : "${OMLX_API_KEY:?export OMLX_API_KEY (it is in ~/.zshrc)}"; echo "Authorization: Bearer $OMLX_API_KEY"; }
api() { curl -sf -m 60 -H "$(auth)" -H "Content-Type: application/json" "$@"; }
pid_on() { lsof -tiTCP:"$1" -sTCP:LISTEN 2>/dev/null | head -1; }

bench() {  # bench <label> <base-url> <model> <pid> [extra run_bench args...]
    local label=$1 url=$2 model=$3 pid=$4; shift 4
    local args=(--base-url "$url/v1" --model "$model" --label "$label" --pp "$PP" --repeat "$REPEAT"
                --profile "$PROFILE" --extra-body "$EXTRA" --out "results/$label.json")
    [[ -n "$BATCH" ]] && args+=(--batch "$BATCH")
    [[ -n "$pid" ]] && args+=(--pid "$pid")
    $PY -I bench/run_bench.py "${args[@]}" "$@"
}

omlx_loaded() {  # IDs of models oMLX has loaded or is loading
    api "$OMLX_URL/admin/api/models" | $PY -I -c '
import json,sys; d=json.load(sys.stdin); ms=d.get("models",d)
print(" ".join(m["id"] for m in ms if m.get("loaded") or m.get("is_loading")))'
}

omlx_unload_all() {  # one model resident at a time; unloads are asynchronous (a request sent too early gets 409 busy)
    pid_on "${OMLX_URL##*:}" >/dev/null || return 0
    for id in $(omlx_loaded); do
        echo "unloading $id from oMLX"; api -X POST "$OMLX_URL/admin/api/models/$id/unload" >/dev/null || true
    done
    for _ in $(seq 120); do [[ -z "$(omlx_loaded)" ]] && return 0; sleep 1; done
    echo "warning: oMLX still has models loaded after 120 s"
}

need_extract() { [[ -d bench/omlx_extbench ]] || { echo "run ./bench.sh setup first"; exit 1; }; }

case "${1:-}" in
setup)
    $PY -I bench/extract_omlx_bench.py
    ;;
check)
    need_extract
    python3 -I bench/selftest/mock_sse.py 18999 & mp=$!; sleep 1
    $PY -I bench/run_bench.py --base-url http://127.0.0.1:18999/v1 --model mock --label mock \
        --pp 1024 --batch 2 --repeat 1 --pid $mp --out /tmp/bench-template-selftest.json >/dev/null \
        && echo "harness self-test: ok"; kill $mp; wait $mp 2>/dev/null || true
    echo "oMLX on ${OMLX_URL##*:}: pid $(pid_on "${OMLX_URL##*:}" || echo none)   Splash port $SPLASH_PORT: $(pid_on "$SPLASH_PORT" || echo free)"
    if pid_on "${OMLX_URL##*:}" >/dev/null; then
        api "$OMLX_URL/admin/api/models" | $PY -I -c '
import json,sys; d=json.load(sys.stdin); ms=d.get("models",d)
m=[m for m in ms if m["id"]==sys.argv[1]]
print("oMLX sees", sys.argv[1], "->", {k:m[0].get(k) for k in ("engine_type","config_model_type","dflash_compatible","mtp_compatible")} if m else "NOT FOUND (Reload models in the GUI)")' "$OMLX_ID"
    fi
    [[ -n "${OMLX_SETTINGS// /}" ]] && { echo "$OMLX_SETTINGS" | jq -e . >/dev/null && echo "OMLX_SETTINGS: valid JSON"; }
    ;;
omlx)
    need_extract; label=${2:-omlx}
    pid=$(pid_on "${OMLX_URL##*:}"); [[ -n "$pid" ]] || { echo "oMLX not running at $OMLX_URL"; exit 1; }
    pid_on "$SPLASH_PORT" >/dev/null && { echo "Splash still running on $SPLASH_PORT: stop it first"; exit 1; }
    if [[ -n "${OMLX_SETTINGS// /}" ]]; then
        bak=~/.omlx/model_settings.json.bak-$(date +%Y%m%d-%H%M%S)-bench
        cp ~/.omlx/model_settings.json "$bak"; echo "settings backup: $bak"
        api -X PUT "$OMLX_URL/admin/api/models/$OMLX_ID/settings" --data "$OMLX_SETTINGS" >/dev/null
    fi
    omlx_unload_all
    start=$(($(wc -l < "$LOG") + 1))
    bench "$label" "$OMLX_URL" "$OMLX_ID" "$pid" --omlx-key
    tail -n +"$start" "$LOG" > "results/$label-server.log"
    # MTP / DFlash decode stats: tokens per cycle is what compares across servers
    grep -E "accept=" "results/$label-server.log" | grep -oE "tokens=[0-9]+|cycles=[0-9]+|accept=[0-9]+/[0-9]+|backbone=[0-9.]+|mtp=[0-9.]+" \
        | awk -F'[=/]' '{if($1=="accept"){a+=$2;d+=$3;n++} else s[$1]+=$2}
          END{if(s["cycles"]) printf "oMLX: %.2f tokens/cycle, %.1f ms/cycle, %.1f%% of verified drafts accepted (%d/%d), %d requests\n",
              s["tokens"]/s["cycles"],(s["backbone"]+s["mtp"])/s["cycles"],100*a/d,a,d,n; else print "oMLX: no speculative-decoding stats in the log"}' \
        | tee "results/$label-stats.txt"
    grep -m4 -E "DFlash drafter (quantized|loaded|attached)|KV cache compression|MTP .*loaded" "results/$label-server.log" | sed 's/^.* - INFO - \[-\] - /  /' || true
    ;;
splash)
    need_extract; label=${2:-splash}
    pid_on "$SPLASH_PORT" >/dev/null && { echo "port $SPLASH_PORT busy"; exit 1; }
    omlx_unload_all
    splash serve --model "$SPLASH_MODEL" "${SPLASH_ARGS[@]}" --port "$SPLASH_PORT" > "results/$label-server.log" 2>&1 &
    sp=$!; trap 'kill $sp 2>/dev/null; wait $sp 2>/dev/null' EXIT
    echo "waiting for Splash (log: results/$label-server.log)"
    for _ in $(seq 600); do
        curl -sf "http://127.0.0.1:$SPLASH_PORT/ready" >/dev/null && break
        kill -0 $sp 2>/dev/null || { echo "Splash exited:"; tail -20 "results/$label-server.log"; exit 1; }
        sleep 2
    done
    curl -sf "http://127.0.0.1:$SPLASH_PORT/ready" >/dev/null || { echo "Splash not ready after 20 min"; exit 1; }
    # no --pid: the listening process is Splash's front end, not the engine; memory comes from /metrics
    bench "$label" "http://127.0.0.1:$SPLASH_PORT" "$SPLASH_MODEL" ""
    curl -sf "http://127.0.0.1:$SPLASH_PORT/metrics" > "results/$label-metrics.txt" || true
    # Splash counts every position of every drafted block: cycles ~ drafted / block
    awk -v blk="$SPLASH_DRAFT_BLOCK" '$1=="splash_drafted_tokens_total"{d=$2} $1=="splash_accepted_draft_tokens_total"{a=$2}
        $1=="splash_decode_output_tokens_total"{t=$2} $1=="splash_decode_cycle_milliseconds_total"{ms=$2}
        $1=="splash_memory_peak_bytes"{m=$2}
        END{if(d){c=d/blk; printf "Splash: %.2f tokens/cycle, %.1f ms/cycle (~%d cycles of %d), peak Metal memory %.1f GiB\n", t/c, ms/c, c, blk, m/2^30}
            else printf "Splash: no draft stats; peak Metal memory %.1f GiB\n", m/2^30}' \
        "results/$label-metrics.txt" | tee "results/$label-stats.txt"
    ;;
url)
    need_extract; label=${2:-url}
    keyargs=(); [[ -n "${URL_API_KEY_ENV:-}" ]] && keyargs=(--api-key-env "$URL_API_KEY_ENV")
    bench "$label" "$URL_BASE" "$URL_MODEL" "${URL_PID:-}" "${keyargs[@]}"
    ;;
compare)
    shift
    if (( $# )); then files=(); for l in "$@"; do files+=("results/$l.json"); done
    else files=(results/*.json); fi
    python3 -I bench/compare.py "${files[@]}" | tee results/compare.md
    cat results/*-stats.txt 2>/dev/null | tee -a results/compare.md || true
    ;;
*) sed -n 2,13p "$0"; exit 1 ;;
esac
