# Risk service image (S4-02, ADR-003). Build from the repository root:
#   docker build -f risk/Dockerfile -t tradeplat-risk:local .
# Same pattern as the API image: dependencies from uv.lock in the build stage; the runtime stage holds
# only the virtual environment and runs as a non-root user. No secrets are baked in. Internal network
# only: compose publishes no port for it.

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
# The whole workspace definition is needed for `uv sync --locked` to verify the lock file; only
# riskengine and its dependencies are installed.
COPY pyproject.toml uv.lock ./
COPY libs/tradecore libs/tradecore
COPY api api
COPY backtest backtest
# Research only (S5-02): its definition is in the lock file, its code is in no image.
COPY ml/pyproject.toml ml/pyproject.toml
COPY risk risk
RUN uv sync --locked --no-dev --package riskengine --no-editable

FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --system --gid 10002 risk \
    && useradd --system --uid 10002 --gid risk --no-create-home --shell /usr/sbin/nologin risk
COPY --from=build /opt/venv /opt/venv
# S2-16: the bot's own start guard, so the environment check applies exactly its rules.
COPY engine/guard /app/engine/guard
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER 10002:10002
EXPOSE 8100
HEALTHCHECK --interval=10s --timeout=5s --start-period=10s --retries=6 \
    CMD ["python", "-c", "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8100/health',timeout=3)"]
CMD ["uvicorn", "riskengine.app:create_app_from_env", "--factory", "--host", "0.0.0.0", "--port", "8100", "--no-access-log", "--no-server-header", "--no-proxy-headers"]
