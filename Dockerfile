# syntax=docker/dockerfile:1
# Both stages use the same Python image, so the packages built in the first are for the
# Python that runs them in the second (Dependabot bumps the two together).
FROM python:3.15-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project --no-dev
COPY README.md hatch_build.py ./
COPY src ./src
# The commit this is built from, shown in the app (see src/shelf/version.py); without it,
# the version reads "0.2.0+local". The GitHub workflow sets both; by hand:
#   docker build --build-arg SHELF_BUILD_COMMIT=$(git rev-parse HEAD) .
ARG SHELF_BUILD_COMMIT="" SHELF_BUILD_TAG=""
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

FROM python:3.15-slim-bookworm
RUN useradd --create-home --uid 1000 shelf \
 && mkdir -p /library /data && chown shelf:shelf /library /data
COPY --from=build --chown=shelf:shelf /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    SHELF_LIBRARY_DIR=/library \
    SHELF_DATA_DIR=/data \
    SHELF_PORT=8000
USER shelf
VOLUME ["/library", "/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"SHELF_PORT\"]}/healthz', timeout=4)"
CMD ["shelf"]
