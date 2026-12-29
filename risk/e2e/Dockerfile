# The practice test programs in a container (S7-09 Part C, #335), so that they run on Windows too.
# Built and started only by `afrikafx practice-test` (scripts/afrikafx_practice.py), without any
# network, beside a throwaway database and the pinned bot. Never part of the platform.
#   docker build -f risk/e2e/Dockerfile -t afrikafx-practice-test:local .
# Same pattern as the other images: dependencies from uv.lock in the build stage; the runtime stage
# runs as a non-root user. No secrets are baked in.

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
COPY pyproject.toml uv.lock ./
COPY libs/tradecore libs/tradecore
COPY api api
COPY backtest backtest
COPY ml/pyproject.toml ml/pyproject.toml
COPY risk risk
RUN uv sync --locked --no-dev --no-editable

FROM ${PYTHON_IMAGE} AS runtime
RUN groupadd --system --gid 10006 practice \
    && useradd --system --uid 10006 --gid practice --no-create-home --shell /usr/sbin/nologin practice
COPY --from=build /opt/venv /opt/venv
WORKDIR /app
COPY config config
COPY db db
COPY engine engine
# S4-28: hashed with engine/strategy, as the code the bot runs.
COPY libs/tradecore/src/tradecore libs/tradecore/src/tradecore
COPY backtest/markets backtest/markets
COPY risk/e2e risk/e2e
# The folders shared with the bot: a new volume takes their owner.
RUN mkdir -p /work/bot_config /work/user_data && chown -R practice:practice /work
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1
USER 10006:10006
# The programs are started one at a time with `docker exec`.
CMD ["sleep", "infinity"]
