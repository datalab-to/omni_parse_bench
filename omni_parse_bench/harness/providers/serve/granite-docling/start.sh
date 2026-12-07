#!/usr/bin/env bash
# vLLM serves the weights on 8000 with the model card's server command; server.py answers on $PORT once vLLM is
# up. Either exiting stops the container.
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
vllm serve "$WEIGHTS" --revision "$REVISION" --served-model-name granite-docling \
    --model-impl transformers \
    --max-model-len 32768 \
    --max-num-batched-tokens 16384 \
    --limit-mm-per-prompt '{"image": 1}' \
    --speculative-config '{"method": "mtp", "num_speculative_tokens": 3}' \
    --api-server-count "${API_SERVER_COUNT:-8}" \
    --host 127.0.0.1 --port 8000 &
VLLM=$!
until curl -sf http://127.0.0.1:8000/v1/models > /dev/null; do
    kill -0 "$VLLM" 2>/dev/null || { echo "vllm exited" >&2; exit 1; }
    sleep 5
done
/opt/docling/bin/python /srv/server.py --port "${PORT:-8001}" &
SERVER=$!
wait -n "$VLLM" "$SERVER"
