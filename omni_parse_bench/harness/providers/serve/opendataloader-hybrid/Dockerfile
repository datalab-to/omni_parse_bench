# OpenDataLoader PDF's hybrid backend as its vendor runs it, behind one port: the package's own
# `opendataloader-pdf-hybrid` server (a FastAPI app on uvicorn, running Docling's DocumentConverter), at its
# defaults (OCR on the scanned parts, EasyOCR, no formula or picture enrichment). It runs on the CPU and needs no
# GPU. The adapter is providers/opendataloader.py; its Java engine runs where `opb` runs and calls this server:
#
#     docker build -t opb-opendataloader-hybrid omni_parse_bench/harness/providers/serve/opendataloader-hybrid
#     docker run -p 8001:8001 opb-opendataloader-hybrid
#     opb init opendataloader > config.yaml
#     opb run --config config.yaml --set system.opendataloader.hybrid=full \
#         --set system.opendataloader.base_url=http://localhost:8001
#
# The server's models download into the image when it is built (see the warm-up below). Its flags are set by
# docker run -e (start.sh): FORCE_OCR=1 for `--force-ocr`, EXTRA_ARGS for any other server option. The vendor's
# server has no authentication; do not expose its port beyond the machine or network that runs the benchmark.
FROM python:3.12-slim@sha256:a6e34c598f2467ed0e9a8d349809fcd8b5c603269512df273a0bb1784edc11b1

# Note: torch's CPU build, as nothing here uses a GPU. libgl1 and libglib2.0-0 are what OpenCV needs; the JRE is for
# OpenDataLoader's Java engine, the client, when the benchmark runs in this same container.
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*
# Note: docling 2.153.0 is the version the docling row's server pins; fastapi and uvicorn are the newest the
# package's [hybrid] extra allows (fastapi<0.142, uvicorn<0.53).
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu \
        torch==2.11.0+cpu torchvision==0.26.0+cpu \
        "opendataloader-pdf[hybrid]==2.5.24" docling==2.153.0 fastapi==0.141.1 uvicorn==0.52.4
ENV PORT=8001 HF_HOME=/opt/hf
COPY start.sh /srv/
# Note: starts the server once, so that its models (Docling's layout and table models, EasyOCR's) are downloaded
# into the image: the server loads its models before it answers, and the build stops once it does.
RUN bash /srv/start.sh --warmup
EXPOSE 8001
ENTRYPOINT ["bash", "/srv/start.sh"]
