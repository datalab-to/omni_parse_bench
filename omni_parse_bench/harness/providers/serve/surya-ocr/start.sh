#!/usr/bin/env bash
# vLLM serves surya-ocr-2 on 8000 under the model id the package asks for, with the flags the package's
# launcher sets at VLLM_GPU_TYPE=h100 (MTP speculation, 2 tokens); server.py answers on $PORT once vLLM is up.
# MTP_TOKENS is how many draft tokens MTP speculation proposes (2, as the package sets); 0 serves without it.
# It changes speed only.
# vLLM is supervised: when it exits, or /v1/models fails FAILS times in a row, its last 200 log lines are echoed
# (prefixed "[vllm]") so the cause reaches the container log, and it is started again. After MAX_RESTARTS restarts
# the script stops server.py and exits 1, so a run ends on a gone server, not on pages that answer HTTP 500.
# server.py ending stops the container too.
set -euo pipefail
# Note: WEIGHTS and REVISION pick the checkpoint; the defaults are the pinned weights opb's numbers come from,
# so a run's record names the weights that answered.
: "${WEIGHTS:=datalab-to/surya-ocr-2}"
: "${REVISION:=3b3d4cdf88d6928b0acdc75181b13206ea67c4a3}"
: "${MTP_TOKENS:=2}"
: "${MAX_RESTARTS:=5}" "${FAILS:=3}" "${POLL:=5}" "${VLLM_LOG:=/tmp/vllm.log}"
: "${VLLM_PY:=/opt/vllm-python}" "${SERVER_PY:=/opt/surya/bin/python}" "${SERVER_SCRIPT:=/srv/server.py}"
VLLM_URL=http://127.0.0.1:8000/v1/models
export WEIGHTS REVISION
SPEC=()
[ "$MTP_TOKENS" -gt 0 ] && SPEC=(--speculative-config "{\"method\": \"mtp\", \"num_speculative_tokens\": $MTP_TOKENS}")
start_vllm() {
    "$VLLM_PY" -m vllm.entrypoints.cli.main serve "$WEIGHTS" \
        --revision "$REVISION" --served-model-name datalab-to/surya-ocr-2 \
        --no-enforce-eager --max-num-seqs 104 --dtype bfloat16 --max-model-len 18000 \
        --max-num-batched-tokens 16384 --gpu-memory-utilization 0.85 --enable-prefix-caching \
        --mm-processor-kwargs '{"min_pixels": 3136, "max_pixels": 6291456}' \
        "${SPEC[@]}" --host 127.0.0.1 --port 8000 > >(tee "$VLLM_LOG") 2>&1 &
    VLLM=$!
}
healthy() { curl -sf --max-time 10 "$VLLM_URL" > /dev/null; }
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
        if healthy; then BAD=0; continue; fi
        BAD=$((BAD + 1))
        [ "$BAD" -ge "$FAILS" ] || continue
        echo "vllm failed $BAD health checks in a row" >&2
    else
        echo "vllm exited" >&2
    fi
    reap
    [ "$RESTARTS" -lt "$MAX_RESTARTS" ] || give_up
    RESTARTS=$((RESTARTS + 1))
    BAD=0
    echo "restarting vllm ($RESTARTS of $MAX_RESTARTS)" >&2
    bring_up
done
echo "server.py exited" >&2
kill "$VLLM" 2>/dev/null || true
exit 1
