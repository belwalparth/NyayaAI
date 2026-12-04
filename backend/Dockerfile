# Build from the repository root: docker build -f backend/Dockerfile .
FROM ghcr.io/astral-sh/uv:0.13.8 AS uv
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    TIKTOKEN_CACHE_DIR=/opt/tiktoken_cache \
    PATH="/opt/venv/bin:$PATH"

COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app

# Install locked dependencies before copying source to reuse the dependency layer.
# pytest is intentional: this is the M1 development/test image.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --group dev --no-install-project --no-cache \
    && /opt/venv/bin/python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')" \
    && groupadd --gid 10001 nyaya \
    && useradd --uid 10001 --gid nyaya --create-home nyaya \
    && mkdir -p /app/data/raw /app/data/processed /app/data/reports \
    && chown nyaya:nyaya /app/data/processed /app/data/reports

# Explicit copies plus .dockerignore keep local credentials and data out of layers.
COPY backend/ ./backend/
COPY scripts/ ./scripts/

USER nyaya
CMD ["python", "-m", "scripts.extract_document"]
