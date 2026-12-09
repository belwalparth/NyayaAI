# Build from the repository root: docker build -f backend/Dockerfile .
FROM ghcr.io/astral-sh/uv:0.13.8 AS uv
FROM python:3.12-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    TIKTOKEN_CACHE_DIR=/opt/tiktoken_cache \
    PATH="/opt/venv/bin:$PATH"

COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app

# Runtime-only dependencies; development adds its test tools in a separate target.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache \
    && /opt/venv/bin/python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')" \
    && groupadd --gid 10001 nyaya \
    && useradd --uid 10001 --gid nyaya --create-home nyaya \
    && mkdir -p /app/data/raw /app/data/processed /app/data/reports \
    && chown nyaya:nyaya /app/data/processed /app/data/reports

FROM base AS development
RUN uv sync --locked --group dev --no-install-project --no-cache
COPY backend/ ./backend/
COPY scripts/ ./scripts/
USER nyaya
CMD ["python", "-m", "scripts.extract_document"]

# Assemble the public allowlist separately; rejected snapshots never enter runtime.
FROM base AS evidence
COPY backend/ ./backend/
COPY scripts/ ./scripts/
COPY data/raw/ ./data/raw/
COPY data/processed/ ./data/processed/
RUN python -m scripts.bundle_production /bundle/data

# Render builds the final target by default. No indexing/model calls at startup.
FROM base AS production
ENV API_CORPUS_RELEASE=everyday-2026-12-09
COPY backend/ ./backend/
COPY scripts/ ./scripts/
COPY --from=evidence /bundle/data ./data
USER nyaya
RUN python -m scripts.verify_production
EXPOSE 10000
CMD ["python", "-m", "scripts.start_api"]
