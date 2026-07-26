FROM python:3.12-slim AS builder

WORKDIR /build
COPY requirements.txt pyproject.toml ./
COPY src/ ./src/

RUN pip install --upgrade pip \
 && pip install --no-cache-dir build \
 && python -m build --wheel --outdir /dist

# ─── Runtime ──────────────────────────────────────────────────────────────────
FROM python:3.12-slim

LABEL org.opencontainers.image.title="Marlinspike" \
      org.opencontainers.image.description="Universal file parsing engine" \
      org.opencontainers.image.source="https://github.com/woodyardae/sws-multitool"

# System deps: Tesseract OCR, libheif for HEIC, libmagic for format detection
RUN apt-get update && apt-get install -y --no-install-recommends \
        tesseract-ocr \
        tesseract-ocr-eng \
        libheif1 \
        libmagic1 \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY --from=builder /dist/*.whl /tmp/
RUN pip install --no-cache-dir /tmp/*.whl

# Data directory structure
# /app/data/
#   queue/   — incoming files to parse
#   output/  — canonical Markdown output
#   corpus/  — processed originals (optional)
#   logs/    — parse run logs

RUN mkdir -p /app/data/queue /app/data/output /app/data/corpus /app/data/logs

VOLUME ["/app/data"]

EXPOSE 4823

ENV MARLINSPIKE_DATA_PATH=/app/data \
    MARLINSPIKE_OUTPUT_PATH=/app/data/output \
    MARLINSPIKE_QUEUE_PATH=/app/data/queue \
    MARLINSPIKE_LOG_PATH=/app/data/logs \
    MARLINSPIKE_PORT=4823 \
    MARLINSPIKE_WORKERS=2 \
    MARLINSPIKE_LOCAL_ONLY=true

HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:4823/health || exit 1

CMD ["python", "-m", "fid.server"]
