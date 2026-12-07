#!/usr/bin/env bash
# vLLM serves the VLM (1.6 or 1.8) on 8000 with the flags PaddleOCR documents for its vllm-server backend; server.py
# answers on $PORT once the pipeline is loaded. Either exiting stops the container.
set -euo pipefail
export PADDLE_PDX_CACHE_HOME="${PADDLE_PDX_CACHE_HOME:-${HF_HOME:-/root/.cache/huggingface}/paddlex}"
# Note: WEIGHTS picks the checkpoint (1.6, the pinned weights opb's numbers come from, by default) and REVISION
# its revision, so a run's record names the weights that answered. Each checkpoint runs in the pipeline its
# vendor documents: 1.6 in paddleocr 3.7.0 (pipeline v1.6, PP-DocLayoutV3), 1.8 in paddleocr 3.8.0 (pipeline
# v1.8, PP-DocLayoutV4, layout deformation correction on, as the vendor's page benchmarks run it). The vLLM
# flags are the same for both (the 1.8 card's). Weights it doesn't know are refused.
: "${WEIGHTS:=PaddlePaddle/PaddleOCR-VL-1.6}"
case "$WEIGHTS" in
    PaddlePaddle/PaddleOCR-VL-1.6) : "${REVISION:=c5630abae1d940eafe0697512a0325494b02ab42}"
        PADDLE=/opt/paddle; PIPELINE_VERSION=v1.6; LAYOUT_DEFORM=0 ;;
    PaddlePaddle/PaddleOCR-VL-1.8) : "${REVISION:=ca6cbfe01cd8f7a226fdc4d0fcfed35f81695e0f}"
        PADDLE=/opt/paddle18; PIPELINE_VERSION=v1.8; LAYOUT_DEFORM=1 ;;
    *) echo "WEIGHTS is $WEIGHTS; this server knows PaddlePaddle/PaddleOCR-VL-1.6 and PaddlePaddle/PaddleOCR-VL-1.8" >&2
        exit 1 ;;
esac
export WEIGHTS REVISION PIPELINE_VERSION LAYOUT_DEFORM
/opt/vllm-python -m vllm.entrypoints.cli.main serve "$WEIGHTS" \
    --revision "$REVISION" --served-model-name paddleocr-vl --trust-remote-code \
    --max-num-batched-tokens 16384 --no-enable-prefix-caching --mm-processor-cache-gb 0 \
    --gpu-memory-utilization 0.8 --trust-request-mm-kwargs --host 127.0.0.1 --port 8000 &
VLLM=$!
until curl -sf http://127.0.0.1:8000/v1/models > /dev/null; do
    kill -0 "$VLLM" 2>/dev/null || { echo "vllm exited" >&2; exit 1; }
    sleep 5
done
# Note: 4 workers, one pipeline each, each reading one page at a time.
"$PADDLE"/bin/uvicorn server:app --app-dir /srv --host 0.0.0.0 --port "${PORT:-8001}" --workers 4 &
SERVER=$!
wait -n "$VLLM" "$SERVER"
