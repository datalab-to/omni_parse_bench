#!/usr/bin/env bash
# vLLM serves the weights on 8000 with the model card's server command; server.py answers on $PORT once vLLM is
# up.
# vLLM is supervised: when it exits, or /v1/models fails FAILS times in a row, its last 200 log lines are echoed
# (prefixed "[vllm]") so the cause reaches the container log, and it is started again. After MAX_RESTARTS
# restarts the script stops server.py and exits 1, so a run ends on a gone server. server.py ending stops the
# container too; it runs with faulthandler, so a crash prints its traceback.
set -euo pipefail
# Note: WEIGHTS and REVISION are the pinned checkpoint opb's numbers come from, so a run's record names the
# weights that answered. Any other weights or revision are refused.
: "${WEIGHTS:=ibm-granite/granite-docling-v2-2b}"
: "${REVISION:=1188de9c73d1944d15bbd03ea8691fffe9d1ac09}"
if [ "$WEIGHTS" != ibm-granite/granite-docling-v2-2b ] || [ "$REVISION" != 1188de9c73d1944d15bbd03ea8691fffe9d1ac09 ]; then
    echo "WEIGHTS@REVISION is $WEIGHTS@$REVISION; this server serves ibm-granite/granite-docling-v2-2b@1188de9c73d1944d15bbd03ea8691fffe9d1ac09 alone" >&2
    exit 1
fi
export WEIGHTS REVISION
# Note: the venv first on PATH: vLLM's JIT kernel builds call `ninja` by name, and a binary called by path does not
# put its venv on PATH.
export PATH="/venv/bin:$PATH"
# Note: the image is CUDA 13; on a host whose driver is older (nvidia-smi's "CUDA Version" below 13) NVIDIA's
# forward-compatibility libraries (the cuda-compat-13-0 package) go first on the library path, as NVIDIA documents.
# A driver that already supports CUDA 13 uses its own.
HOST_CUDA="$(nvidia-smi 2>/dev/null | sed -n 's/.*CUDA Version: *\([0-9][0-9]*\)\..*/\1/p' | head -1 || true)"
if [ -n "$HOST_CUDA" ] && [ "$HOST_CUDA" -lt 13 ] && [ -d /usr/local/cuda/compat ]; then
    export LD_LIBRARY_PATH="/usr/local/cuda/compat${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    echo "host driver supports CUDA $HOST_CUDA: using cuda-compat-13-0" >&2
fi
# The card's command, with these differences: --revision pins the checkpoint, --served-model-name is the name
# server.py asks for, and the host and port keep vLLM behind server.py. --api-server-count is the card's 8, set
# by API_SERVER_COUNT so a host with fewer than its 32 cores can lower it.
: "${MAX_RESTARTS:=5}" "${FAILS:=3}" "${POLL:=5}" "${VLLM_LOG:=/tmp/vllm.log}"
: "${VLLM_PY:=vllm}" "${SERVER_PY:=/opt/docling/bin/python}" "${SERVER_SCRIPT:=/srv/server.py}"
VLLM_URL=http://127.0.0.1:8000/v1/models
start_vllm() {
    "$VLLM_PY" serve "$WEIGHTS" --revision "$REVISION" --served-model-name granite-docling \
        --model-impl transformers \
        --max-model-len 32768 \
        --max-num-batched-tokens 16384 \
        --limit-mm-per-prompt '{"image": 1}' \
        --speculative-config '{"method": "mtp", "num_speculative_tokens": 3}' \
        --api-server-count "${API_SERVER_COUNT:-8}" \
        --host 127.0.0.1 --port 8000 > >(tee "$VLLM_LOG") 2>&1 &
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
"$SERVER_PY" -X faulthandler "$SERVER_SCRIPT" --port "${PORT:-8001}" &
SERVER=$!
BAD=0
while kill -0 "$SERVER" 2>/dev/null; do
    sleep "$POLL"
    if kill -0 "$VLLM" 2>/dev/null; then
        if healthy; then BAD=0; continue; fi
        BAD=$((BAD + 1))
        [ "$BAD" -ge "$FAILS" ] || continue
        echo "vllm failed $BAD health checks in a row (not answering)" >&2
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
