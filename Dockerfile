# syntax=docker/dockerfile:1

FROM python:3.12-slim-bookworm AS uv
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

FROM uv AS dev
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:${PATH}"
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --extra dev --no-install-project
COPY src ./src
COPY tests ./tests
COPY docs ./docs
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --extra dev
CMD ["pytest"]

FROM uv AS prod
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:${PATH}"
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app /opt/venv
USER 10001
ENTRYPOINT ["lexsentinel"]
CMD ["--help"]

FROM prod AS api
ENTRYPOINT ["uvicorn"]
CMD ["lexsentinel.api:app", "--host", "0.0.0.0", "--port", "8000"]
