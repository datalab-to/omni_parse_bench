# Granite Docling V2 2B as its model card runs it, behind one port: vLLM serves the model with the card's server
# command, server.py asks it as the card's client does and converts the reply (DocLang) with docling-core
# (start.sh). The adapter is providers/granite_docling.py:
#
#     docker build -t opb-granite-docling omni_parse_bench/harness/providers/serve/granite-docling
#     docker run --gpus all -p 8001:8001 -v ~/.cache/huggingface:/root/.cache/huggingface opb-granite-docling
#     opb init granite-docling > config.yaml
#     opb run --config config.yaml --set system.granite-docling.base_url=http://localhost:8001
#
# The weights download when it starts, into HF_HOME; mount a cache there to keep them. Set OPB_ENDPOINT_KEY
# (docker run -e) to require it as a bearer token, as opb sends it. API_SERVER_COUNT (docker run -e) sets vLLM's
# --api-server-count (the card's 8, for a host of about 32 cores).
#
# Note: the model needs vLLM's transformers backend with multi-token-prediction drafting for a multimodal model
# (vllm-project/vllm#66581, merged 2026-11-24) and transformers 5.23.0, which is newer than vLLM 0.34.0 (released
# 2026-11-16, and it requires transformers below 5.23.0). The card says to install a nightly until a release has
# it, so this is the nightly wheel of one commit (74cb1dba2, after the merge). vLLM stopped building CUDA 12
# wheels after 0.32, so the wheel and its torch 2.14 are CUDA 13 builds. The image is CUDA 13.0 and carries NVIDIA's
# forward-compatibility package (cuda-compat-13-0), which start.sh puts on the library path when the host driver
# is older than CUDA 13 (a B200 host with a CUDA 12.9 driver); a data center GPU runs CUDA 13 code through it.
FROM nvidia/cuda:13.0.1-devel-ubuntu22.04@sha256:93a8d207db5aaa6384f834a6bf70d417433f709e61b57a91e7cc99c16172f49c

RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates libnuma1 cuda-compat-13-0 \
    && rm -rf /var/lib/apt/lists/*
# Note: vLLM kernels compile (flashinfer's, among others) with the ninja in its venv, so start.sh puts the venv on PATH.
RUN curl -LsSf https://astral.sh/uv/0.9.5/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh \
    && uv venv /venv --python 3.12 \
    && uv pip install --python /venv/bin/python --no-cache \
        'vllm @ https://wheels.vllm.ai/74cb1dba2f1c6684105fa55e88de2df4bd0244c8/vllm-0.35.0rc1.dev373%2Bg74cb1dba2-cp38-abi3-manylinux_2_28_x86_64.whl' \
        transformers==5.23.0 ninja
# Note: the server's client runs in an environment of its own, as a user installs docling-core beside a vLLM
# server: pillow 13.0.0 is what docling-core 2.109.0 resolves to, and pypdfium2 renders a PDF as the card does.
RUN uv venv /opt/docling --python 3.12 \
    && uv pip install --python /opt/docling/bin/python --no-cache \
        docling-core==2.109.0 pillow==13.0.0 pypdfium2==5.15.2 httpx==0.28.1

ENV PORT=8001
COPY server.py start.sh /srv/
EXPOSE 8001
ENTRYPOINT ["bash", "/srv/start.sh"]
