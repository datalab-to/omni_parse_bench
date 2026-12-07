#!/usr/bin/env bash
# vLLM serves chandra-ocr-2 on 8000 with the flags of the package's own launcher (chandra/scripts/vllm.py
# at --gpu h100, MTP off as it defaults); server.py answers on $PORT once vLLM is up.
# vLLM is supervised: when it exits, or /v1/models fails FAILS times in a row, or server.py's /health answers 503
# FAILS times in a row (it does so after OPB_DEGENERATE_PAGES pages in a row whose reply is one repeated
# character, the way a vLLM gone bad answers), its last 200 log lines are echoed (prefixed "[vllm]") so the cause
# reaches the container log, and it is started again; server.py is then told to forget the degenerate pages.
# After MAX_RESTARTS restarts the script stops server.py and exits 1, so a run ends on a gone server, not on pages
# that answer HTTP 500. server.py ending stops the container too.
set -euo pipefail
# Note: WEIGHTS and REVISION pick the checkpoint; the defaults are the pinned weights opb's numbers come from,
# so a run's record names the weights that answered.
: "${WEIGHTS:=datalab-to/chandra-ocr-2}"
: "${REVISION:=af93b47dba1b47b6640c86ccf487ed2260ab9a09}"
: "${MAX_RESTARTS:=5}" "${FAILS:=3}" "${POLL:=5}" "${VLLM_LOG:=/tmp/vllm.log}"
: "${VLLM_PY:=/opt/vllm-python}" "${SERVER_PY:=/opt/chandra/bin/python}" "${SERVER_SCRIPT:=/srv/server.py}"
VLLM_URL=http://127.0.0.1:8000/v1/models
SERVER_URL=http://127.0.0.1:${PORT:-8001}
export WEIGHTS REVISION
start_vllm() {
    "$VLLM_PY" -m vllm.entrypoints.cli.main serve "$WEIGHTS" \
        --revision "$REVISION" --served-model-name chandra --no-enforce-eager \
        --max-num-seqs 64 --dtype bfloat16 --max-model-len 18000 --max-num-batched-tokens 8192 \
        --gpu-memory-utilization .85 --enable-prefix-caching \
        --mm-processor-kwargs '{"min_pixels": 3136, "max_pixels": 6291456}' \
        --host 127.0.0.1 --port 8000 > >(tee "$VLLM_LOG") 2>&1 &
    VLLM=$!
}
healthy() { curl -sf --max-time 10 "$VLLM_URL" > /dev/null; }
# server.py answers 503 on /health while its recent pages are degenerate; no answer yet is not that.
degenerate() { [ "$(curl -s --max-time 10 -o /dev/null -w '%{http_code}' "$SERVER_URL/health" || true)" = 503 ]; }
forget() {
    curl -s --max-time 10 -X POST ${OPB_ENDPOINT_KEY:+-H "Authorization: Bearer $OPB_ENDPOINT_KEY"} \
        "$SERVER_URL/reset" > /dev/null || true
}
# Waits until vLLM answers; fails when it exits first.
ready() {
    until healthy; do
        kill -0 "$VLLM" 2>/dev/null || return 1
        sleep "$POLL"
    done
}
# Ends the current vLLM and echoes the end of its log.
reap() {
    kill "$VLLM" 2>/dev/null || true
    wait "$VLLM" 2>/dev/null || true
    sleep 1
    echo "[vllm] stopped; last 200 log lines:"
    tail -n 200 "$VLLM_LOG" 2>/dev/null | sed 's/^/[vllm] /' || true
}
give_up() {
    echo "vllm could not be kept up after $RESTARTS restarts; stopping" >&2
    [ -z "${SERVER:-}" ] || kill "$SERVER" 2>/dev/null || true
    [ -z "${SERVER:-}" ] || wait "$SERVER" 2>/dev/null || true
    exit 1
}
trap 'kill "$VLLM" ${SERVER:-} 2>/dev/null || true; exit 0' TERM INT
RESTARTS=0
# Starts vLLM until one start becomes ready, or MAX_RESTARTS restarts are spent.
bring_up() {
    start_vllm
    until ready; do
        reap
        [ "$RESTARTS" -lt "$MAX_RESTARTS" ] || give_up
        RESTARTS=$((RESTARTS + 1))
        echo "vllm exited before it was ready; restart $RESTARTS of $MAX_RESTARTS" >&2
        start_vllm
    done
}
bring_up
"$SERVER_PY" "$SERVER_SCRIPT" --port "${PORT:-8001}" &
SERVER=$!
BAD=0
while kill -0 "$SERVER" 2>/dev/null; do
    sleep "$POLL"
    if kill -0 "$VLLM" 2>/dev/null; then
        if healthy && ! degenerate; then BAD=0; continue; fi
        BAD=$((BAD + 1))
        [ "$BAD" -ge "$FAILS" ] || continue
        echo "vllm failed $BAD health checks in a row (not answering, or only degenerate replies)" >&2
    else
        echo "vllm exited" >&2
    fi
    reap
    [ "$RESTARTS" -lt "$MAX_RESTARTS" ] || give_up
    RESTARTS=$((RESTARTS + 1))
    BAD=0
    echo "restarting vllm ($RESTARTS of $MAX_RESTARTS)" >&2
    bring_up
    forget
done
echo "server.py exited" >&2
kill "$VLLM" 2>/dev/null || true
exit 1
