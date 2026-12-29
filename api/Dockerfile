# API service image (S2-01). Build from the repository root:
#   docker build -f api/Dockerfile -t tradeplat-api:local .
# Multi-stage: dependencies are installed from uv.lock in the build stage; the runtime stage holds
# only the virtual environment and the migration scripts (read by the readiness check), and runs as
# a non-root user. No secrets are baked in: every setting comes from the environment at run time.

ARG PYTHON_IMAGE=python:3.12.16-slim-trixie@sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76

FROM ${PYTHON_IMAGE} AS build
ENV UV_VERSION=0.11.32 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN pip install --no-cache-dir "uv==${UV_VERSION}"
WORKDIR /src
# The whole workspace definition is needed for `uv sync --locked` to verify the lock file.
COPY pyproject.toml uv.lock ./
COPY libs/tradecore libs/tradecore
COPY api api
# Workspace member since S3-02: needed only so `uv sync --locked` can verify the lock file;
# tradeapi does not depend on it and it is not installed into the runtime image.
COPY backtest backtest
# Research only (S5-02): its definition is in the lock file, its code is in no image.
COPY ml/pyproject.toml ml/pyproject.toml
# S4-02: the risk service is a workspace member too (lock verification only).
COPY risk risk
RUN uv sync --locked --no-dev --package tradeapi --no-editable

FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --system --gid 10001 api \
    && useradd --system --uid 10001 --gid api --no-create-home --shell /usr/sbin/nologin api
COPY --from=build /opt/venv /opt/venv
COPY db/migrations /app/db/migrations
# S2-16: the bot's own start guard, so GET /environment applies exactly its rules.
COPY engine/guard /app/engine/guard
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    API_MIGRATIONS_DIR=/app/db/migrations
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=6 \
    CMD ["python", "-c", "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health',timeout=3)"]
# 0.0.0.0 inside the container only, so the published port works; compose publishes it on
# 127.0.0.1. uvicorn's access log is off: the API writes its own redacted access line.
# TD-03: --no-proxy-headers keeps request.client the real socket peer; forwarded headers are read
# only by tradeapi.client_ip, and only from TRUSTED_PROXIES.
CMD ["uvicorn", "tradeapi.app:create_app_from_env", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-server-header", "--no-proxy-headers"]
