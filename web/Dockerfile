# Web dashboard image (S2-09). Build from the repository root:
#   docker build -f web/Dockerfile --build-arg API_ORIGIN=http://api:8000 -t tradeplat-web:local .
# Multi-stage: dependencies come from pnpm-lock.yaml (frozen); the runtime stage holds only the
# Next.js standalone server and static files, and runs as the non-root "node" user. API_ORIGIN is
# a build argument because Next.js fixes rewrites at build time. No secrets are baked in.

ARG NODE_IMAGE=node:22.24.0-trixie-slim@sha256:45721e27b64d8e502e2f73c1662ecc4ec1e21da6c750402cbff7b508b4e42298

FROM ${NODE_IMAGE} AS build
ARG API_ORIGIN=http://api:8000
ENV NEXT_TELEMETRY_DISABLED=1 \
    API_ORIGIN=${API_ORIGIN}
WORKDIR /src
RUN corepack enable
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY web/package.json web/package.json
RUN pnpm install --frozen-lockfile
COPY web web
RUN pnpm --filter web build

FROM ${NODE_IMAGE} AS runtime
# TD-11: the price-socket proxy (ws-proxy.mjs) reads the same API origin the rewrites were built with.
ARG API_ORIGIN=http://api:8000
ENV NODE_ENV=production \
    API_ORIGIN=${API_ORIGIN} \
    NEXT_TELEMETRY_DISABLED=1 \
    HOSTNAME=0.0.0.0 \
    PORT=3000
WORKDIR /app
COPY --from=build --chown=node:node /src/web/.next/standalone ./
COPY --from=build --chown=node:node /src/web/.next/static ./web/.next/static
# TD-03: overwrite X-Forwarded-For with this server's TCP peer before Next.js proxies /api/* (Next.js
# itself forwards the browser's value unchanged). Loaded with --import below. TD-11: the same preload
# proxies the price WebSocket (/api/v1/ws/prices only) to API_ORIGIN, instead of Next.js forwarding
# every /api/* upgrade with the browser's headers. TD-55: it also sets the headers every answer carries.
COPY --from=build --chown=node:node /src/web/forwarded-for.mjs /src/web/forwarded-for-preload.mjs /src/web/response-rules.mjs /src/web/ws-proxy.mjs ./web/
# TD-14: the runtime runs `node` only. npm, npx and corepack, and the dependencies npm bundles (which
# Trivy flags: tar, pacote, sigstore, cross-spawn, brace-expansion, picomatch, ip-address), are
# removed from this stage; the build stage keeps them (pnpm needs corepack there).
RUN rm -rf /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
        /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack \
    && ! command -v npm && ! command -v npx && ! command -v corepack \
    && node --version > /dev/null
USER node
EXPOSE 3000
CMD ["node", "--import", "/app/web/forwarded-for-preload.mjs", "web/server.js"]
