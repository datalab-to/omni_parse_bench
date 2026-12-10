#!/usr/bin/env bash
# The vendor's server (`opendataloader-pdf-hybrid`) on $PORT, on the CPU (`--device cpu`), one process: it loads its
# models before it answers, and reads one page at a time. FORCE_OCR=1 adds `--force-ocr` (full-page OCR on every
# page; the default OCRs only the parts without text); EXTRA_ARGS adds other server options, such as
# `--ocr-lang ko,en` or `--enrich-formula`.
#
# `start.sh --warmup` (the image build) starts the server, waits until it answers /health, and stops it, so the
# models are in the image.
set -euo pipefail
args=(--host 0.0.0.0 --port "${PORT:-8001}" --device cpu)
[[ "${FORCE_OCR:-0}" == 1 ]] && args+=(--force-ocr)
# shellcheck disable=SC2206
args+=(${EXTRA_ARGS:-})
if [[ "${1:-}" == --warmup ]]; then
    opendataloader-pdf-hybrid "${args[@]}" &
    pid=$!
    for _ in $(seq 1 1200); do
        if python -c "import urllib.request, sys; urllib.request.urlopen('http://127.0.0.1:${PORT:-8001}/health', timeout=2)" 2>/dev/null; then
            kill "$pid"; wait "$pid" || true; exit 0
        fi
        kill -0 "$pid" 2>/dev/null || { echo "the server exited during warm-up" >&2; exit 1; }
        sleep 1
    done
    kill "$pid"; echo "the server did not answer in 20 minutes" >&2; exit 1
fi
exec opendataloader-pdf-hybrid "${args[@]}"
