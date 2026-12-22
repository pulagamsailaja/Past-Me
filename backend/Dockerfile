# Past Me API: multi-stage build
#
# Stage 1 (builder) has pip and build caches, installs everything and
# downloads the embedding model. Stage 2 (runtime) copies only the
# finished virtualenv and model, so none of the build leftovers ship.

ARG PYTHON_VERSION=3.12

# ---------------------------------------------------------------------
# Stage 1: builder
# ---------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy requirements alone first: this layer stays cached until they change.
# No PyTorch: the model runs on ONNX Runtime.
COPY requirements.txt .
RUN pip install -r requirements.txt

# Download the ONNX model and tokenizer now, at build time, so the container starts offline and fast.
ARG MODEL_REVISION=main
COPY scripts/fetch_model.py /tmp/fetch_model.py
RUN python /tmp/fetch_model.py --dest /opt/models/all-MiniLM-L6-v2 --revision "${MODEL_REVISION}"

# ---------------------------------------------------------------------
# Stage 2: runtime
# ---------------------------------------------------------------------
FROM python:${PYTHON_VERSION}-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    HF_HUB_OFFLINE=1 \
    EMBEDDING_MODEL_DIR=/opt/models/all-MiniLM-L6-v2

# A fixed, unprivileged user: if the app is ever compromised, it is not root.
RUN groupadd --system --gid 10001 app \
 && useradd --system --uid 10001 --gid app --no-create-home app

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/models /opt/models

WORKDIR /srv
COPY app ./app
COPY scripts ./scripts

USER app

EXPOSE 8000

# Docker marks the container unhealthy if /health stops answering.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD ["sh", "-c", "python -c \"import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:${PORT:-8000}/health', timeout=3).status == 200 else 1)\""]

# Hosts such as Render tell the app which port to listen on through $PORT; locally it is 8000.
# exec makes uvicorn PID 1, so it receives stop signals directly.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
