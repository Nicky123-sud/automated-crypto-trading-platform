# Stored market data image (S3-15, #324): the candle service and the recorder. Build from the root:
#   docker build -f engine/marketdata/Dockerfile -t tradeplat-marketdata:local .
# Same pinned base and uv as the other images. No exchange key, no published port, non-root user.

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
# Every workspace member is needed for `uv sync --locked` to verify the lock file.
COPY pyproject.toml uv.lock ./
COPY libs/tradecore libs/tradecore
COPY api api
COPY backtest backtest
# Research only (S5-02): its definition is in the lock file, its code is in no image.
COPY ml/pyproject.toml ml/pyproject.toml
COPY risk risk
RUN uv sync --locked --no-dev --no-install-project

FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --system --gid 10002 feed \
    && useradd --system --uid 10002 --gid feed --no-create-home --shell /usr/sbin/nologin feed
COPY --from=build /opt/venv /opt/venv
COPY engine/__init__.py /app/engine/__init__.py
COPY engine/recorder /app/engine/recorder
COPY engine/downloader /app/engine/downloader
COPY engine/marketdata /app/engine/marketdata
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER 10002:10002
CMD ["python", "-m", "engine.marketdata"]
