# chandra-ocr-2 as the public chandra-ocr package runs it, behind one port: vLLM serves the model,
# server.py runs the package's steps around it (start.sh). The adapter is providers/chandra_ocr.py:
#
#     docker build -t opb-chandra-ocr omni_parse_bench/harness/providers/serve/chandra-ocr
#     docker run --gpus all -p 8001:8001 -v ~/.cache/huggingface:/root/.cache/huggingface opb-chandra-ocr
#     opb init chandra-ocr > config.yaml
#     opb run --config config.yaml --set system.chandra-ocr.base_url=http://localhost:8001
#
# The weights download when it starts, into HF_HOME; mount a cache there to keep them. Set
# OPB_ENDPOINT_KEY (docker run -e) to require it as a bearer token, as opb sends it.
FROM vllm/vllm-openai:v0.33.0@sha256:d825baf9ce4b1b6bfc5ecc7b79880c7e6748c65a72d697ce3d47607aafa84c6e

RUN apt-get update && apt-get install -y --no-install-recommends git curl && rm -rf /var/lib/apt/lists/*
RUN ln -s "$(python3 -c 'import os, sys, vllm; print(os.path.realpath(sys.executable))')" /opt/vllm-python
# Note: the package runs in a Python of its own, as a user installs it beside a vLLM server.
RUN /opt/vllm-python -m pip install --no-cache-dir uv && /opt/vllm-python -m uv venv /opt/chandra --python 3.12 \
    && /opt/vllm-python -m uv pip install --python /opt/chandra/bin/python --no-cache httpx==0.28.1 \
        'chandra-ocr @ git+https://github.com/datalab-to/chandra@d4f7467435aa4137d9539f000ddf0b7ced3eb43f'

# Note: vLLM 0.33.0, not the 0.17 and 0.20 builds: on B200 GPUs those degenerated into "!!!!" replies after a few
# hundred pages. start.sh restarts vLLM when server.py reports that.
ENV PORT=8001
COPY server.py start.sh /srv/
EXPOSE 8001
ENTRYPOINT ["bash", "/srv/start.sh"]
