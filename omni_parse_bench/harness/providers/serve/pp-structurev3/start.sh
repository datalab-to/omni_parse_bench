#!/usr/bin/env bash
# server.py answers on $PORT with PP-StructureV3's pipeline. Each pipeline loads its own models (WORKERS, docker run
# -e, sets how many pipelines); no vLLM is used.
#
# DEVICE says where it runs (docker run -e DEVICE=gpu:0 --gpus all, with a GPU build of paddlepaddle); unset, it is
# gpu:0 where the container has an NVIDIA GPU and cpu where it has not.
#  - On the CPU: WORKERS uvicorn workers (2 by default) share the port.
#  - On a GPU: WORKERS separate servers (6 by default, which a 180 GB GPU holds; use about 3 on 80 GB) each run one
#    pipeline on a port of their own, spread over the container's GPUs, behind balance.py on $PORT. $PORT answers
#    only once every server has loaded its pipeline. A server that ran out of CUDA memory or fails pages is
#    restarted (server.py ends it), and each is restarted after about MAX_REQUESTS requests (400 by default; a pipeline's
#    memory grows with the pages it reads), so a run never ends on a server that answers HTTP 500.
set -euo pipefail
SRV="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${PORT:-8001}"
if [[ -z "${DEVICE:-}" ]]; then
    if [[ -e /dev/nvidiactl ]]; then DEVICE=gpu:0; else DEVICE=cpu; fi
fi
if [[ "$DEVICE" != gpu* ]]; then
    exec uvicorn server:app --app-dir "$SRV" --host 0.0.0.0 --port "$PORT" --workers "${WORKERS:-2}"
fi

export DEVICE
WORKERS="${WORKERS:-6}"
MAX_REQUESTS="${MAX_REQUESTS:-400}"
STARTUP_WAIT="${STARTUP_WAIT:-1500}"
GPUS="$(nvidia-smi -L 2>/dev/null | grep -c '^GPU' || true)"
[[ "${GPUS:-0}" -ge 1 ]] || GPUS=1
FIRST=$((PORT + 100))
PORTS=()
for ((i = 0; i < WORKERS; i++)); do PORTS+=($((FIRST + i))); done

# One server: restarted whenever it exits, until this script ends.
supervise() {
    local port="$1" gpu="$2" limit="$3" child=""
    trap '[[ -z "$child" ]] || kill "$child" 2>/dev/null; exit 0' TERM INT
    while true; do
        DEVICE="gpu:$gpu" RETIRE_ON_ERROR=1 uvicorn server:app --app-dir "$SRV" --host 127.0.0.1 --port "$port" \
            --workers 1 --limit-max-requests "$limit" > >(sed -u "s/^/[$port] /") 2>&1 &
        child=$!
        wait "$child" || true
        echo "[$port] exited; restarting in 3 s"
        sleep 3
    done
}

ready() {
    python -c 'import json, sys, urllib.request
sys.exit(0 if json.load(urllib.request.urlopen(f"http://127.0.0.1:{sys.argv[1]}/health", timeout=5)).get("ready") else 1)' \
        "$1" 2>/dev/null
}

PIDS=()
cleanup() { for p in "${PIDS[@]}"; do kill "$p" 2>/dev/null || true; done; }
trap cleanup EXIT
trap 'exit 143' TERM INT
for i in "${!PORTS[@]}"; do
    # Note: the limits differ, so the servers are not all restarting (and reloading their models) at once.
    supervise "${PORTS[$i]}" $((i % GPUS)) $((MAX_REQUESTS + MAX_REQUESTS * i / (2 * WORKERS))) &
    PIDS+=($!)
done

# Every server is healthy before the port opens: a run starts on the port, and a missing server would go unseen.
deadline=$((SECONDS + STARTUP_WAIT))
for port in "${PORTS[@]}"; do
    until ready "$port"; do
        if ((SECONDS > deadline)); then
            echo "server on $port not ready after ${STARTUP_WAIT} s" >&2
            exit 1
        fi
        sleep 3
    done
    echo "server on $port is ready"
done

python "$SRV/balance.py" "$PORT" "${PORTS[@]}" &
BALANCER=$!
PIDS+=("$BALANCER")
wait "$BALANCER"
