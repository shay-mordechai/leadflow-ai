# syntax=docker/dockerfile:1.7
# ==============================================================================
# Stage 1: Builder (Fast, wheel-only dependency install via uv)
# ==============================================================================
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=0 \
    UV_LINK_MODE=copy

# Copy uv binary for fast, deterministic dependency resolution
COPY --from=ghcr.io/astral-sh/uv:0.6 /uv /usr/local/bin/uv

# Create an isolated virtual environment
RUN uv venv /opt/venv

WORKDIR /build
COPY requirements.txt .

# Install dependencies from prebuilt wheels using a BuildKit cache mount
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --python /opt/venv/bin/python -r requirements.txt

# ==============================================================================
# Stage 2: Runtime (Minimal, hardened non-root production image)
# ==============================================================================
FROM python:3.12-slim AS runtime

ARG CURRENT_IMAGE_SHA=unknown
ARG DEBIAN_FRONTEND=noninteractive

ENV CURRENT_IMAGE_SHA=${CURRENT_IMAGE_SHA} \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    HF_HOME=/app/data/huggingface_cache \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# Install only libmagic1 (required by python-magic for MIME type validation)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libmagic1 \
    && rm -rf /var/lib/apt/lists/*

# SECURITY: Create a non-root user with interactive login disabled
RUN useradd --uid 1000 --user-group --create-home --shell /usr/sbin/nologin leadflowuser

# Copy virtual environment owned by root:root (read-only to leadflowuser)
COPY --from=builder /opt/venv /opt/venv

WORKDIR /app

# SECURITY: Keep application source code owned by root:root (read-only at runtime)
COPY . .

# Grant write permissions only to explicit runtime storage directories
RUN mkdir -p storage/audio storage/kyc data/huggingface_cache models \
    && chown -R leadflowuser:leadflowuser storage data models

# Drop privileges to the non-root user
USER leadflowuser

EXPOSE 8000
STOPSIGNAL SIGTERM

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live', timeout=3)" || exit 1

CMD ["gunicorn", "src.main:app", \
    "--workers", "1", \
    "--worker-class", "uvicorn.workers.UvicornWorker", \
    "--bind", "0.0.0.0:8000", \
    "--timeout", "120", \
    "--graceful-timeout", "30", \
    "--max-requests", "1000", \
    "--max-requests-jitter", "100", \
    "--access-logfile", "-", \
    "--error-logfile", "-", \
    "--log-level", "info"]
