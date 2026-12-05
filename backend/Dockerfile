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

# Render builds the final target by default. Only curated public evidence ships.
FROM base AS production
COPY backend/ ./backend/
COPY scripts/ ./scripts/
COPY ["data/raw/CP Act 2019_1732700731.pdf", "data/raw/consumer_protection_2019.source.json", "./data/raw/"]
COPY data/raw/consumer_updates/manifest.json \
     data/raw/consumer_updates/corrigendum-2020.pdf \
     data/raw/consumer_updates/corrigendum-2020.transcript.txt \
     data/raw/consumer_updates/commencement-2351.pdf \
     data/raw/consumer_updates/commencement-2421.pdf \
     data/raw/consumer_updates/jurisdiction-2021.pdf \
     data/raw/consumer_updates/fees-2023.pdf \
     data/raw/consumer_updates/appointments-2026.pdf ./data/raw/consumer_updates/
COPY data/processed/consumer_protection_2019.pages.jsonl data/processed/consumer_protection_2019.sections.jsonl data/processed/consumer_protection_2019.chunks.jsonl ./data/processed/
USER nyaya
RUN python -m scripts.verify_production
EXPOSE 10000
CMD ["python", "-m", "scripts.start_api"]
