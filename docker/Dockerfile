# syntax=docker/dockerfile:1
ARG CHAIN=evm
FROM rust:1.94.1-slim-bookworm AS rust
ARG CHAIN
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY crates crates
COPY templates templates
COPY web web
COPY python/pyproject.toml python/
COPY python/src python/src

FROM rust AS launcher
# BuildKit can schedule launcher and cli together on an empty registry.
RUN --mount=type=cache,target=/usr/local/cargo/registry,sharing=locked \
    --mount=type=cache,target=/src/target,sharing=locked \
    cargo build --locked --release --no-default-features --features "$CHAIN" && cp target/release/chainpit /chainpit

FROM python:3.13-slim-bookworm AS wheels
ARG CHAIN
COPY python /sdk
RUN --mount=type=cache,target=/root/.cache/pip \
    case "$CHAIN" in evm|solana|near|sui|aptos|polkadot|starknet) deps="/sdk[$CHAIN]" ;; *) deps=/sdk ;; esac && \
    pip wheel --wheel-dir=/wheels "$deps"

FROM ghcr.io/foundry-rs/foundry:v1.5.1 AS foundry
FROM python:3.13-slim-bookworm AS common
ARG CHAIN
ENV PYTHONDONTWRITEBYTECODE=1
RUN --mount=type=bind,from=wheels,source=/wheels,target=/wheels \
    pip install --no-cache-dir --no-index /wheels/*.whl
COPY --from=launcher /chainpit /usr/local/bin/
WORKDIR /challenge
ENTRYPOINT ["chainpit","serve"]

FROM common AS evm
COPY --from=foundry /usr/local/bin/anvil /usr/local/bin/

FROM bitcoin/bitcoin:28.1 AS btc
FROM common AS bitcoin
COPY --from=btc /opt/bitcoin-28.1/bin/bitcoind /usr/local/bin/

FROM node:22-bookworm-slim AS node-tools
FROM node-tools AS tonbridge
WORKDIR /bridge
COPY crates/adapters/ton ./
RUN npm ci --omit=dev --ignore-scripts --no-audit --no-fund
FROM common AS ton
COPY --from=tonbridge /usr/local/bin/node /usr/local/bin/
COPY --from=tonbridge /bridge /bridge
ENV CHAINPIT_TON=/bridge/server.cjs

FROM python:3.13-slim-bookworm AS native
ARG CHAIN
COPY docker/fetch.py .
RUN python fetch.py "$CHAIN"
FROM common AS solana
COPY --from=native /bin-out/surfpool /usr/local/bin/
FROM common AS starknet
COPY --from=native /bin-out/starknet-devnet /usr/local/bin/

FROM cosmwasm/wasmd:v0.54.0 AS wasmd
FROM common AS cosmos
COPY --from=wasmd /usr/bin/wasmd /usr/local/bin/
FROM common AS near
COPY --from=native /bin-out/near-sandbox /usr/local/bin/
FROM common AS aptos
COPY --from=native /bin-out/aptos /usr/local/bin/
FROM common AS polkadot
COPY --from=native /bin-out/substrate-contracts-node /usr/local/bin/
FROM common AS sui
COPY --from=native /bin-out/sui /usr/local/bin/

FROM rust AS cli
RUN --mount=type=cache,target=/usr/local/cargo/registry,sharing=locked \
    --mount=type=cache,target=/src/target,sharing=locked \
    CARGO_PROFILE_DEV_DEBUG=0 cargo build --locked && cp target/debug/chainpit /dev-cli

FROM ${CHAIN} AS player-tools
ARG CHAIN
# Extra client libraries for signed transfer tests stay outside the runtime.
RUN --mount=type=bind,from=wheels,source=/wheels,target=/wheels \
    case "$CHAIN" in \
      bitcoin) pip install --no-cache-dir "$(echo /wheels/chainpit-*.whl)[$CHAIN]" ;; \
    esac

FROM player-tools AS lifecycle
ENV HOME=/tmp
USER 65532:65532

FROM python:3.13-slim-bookworm AS build-deps
ARG CHAIN
RUN --mount=type=bind,source=docker/sui_framework.py,target=/tmp/sui_framework.py \
    --mount=type=tmpfs,target=/tmp/build \
    mkdir -p /tools/usr/local/bin && if [ "$CHAIN" = sui ]; then cd /tmp/build && HOME=/tools/root python /tmp/sui_framework.py; fi
RUN --mount=type=bind,source=docker/fetch.py,target=/tmp/fetch.py \
    --mount=type=tmpfs,target=/tmp/build \
    if [ "$CHAIN" = starknet ]; then cd /tmp/build && python /tmp/fetch.py scarb && cp bin-out/scarb /tools/usr/local/bin/; fi
RUN --mount=type=bind,source=docker/fetch.py,target=/tmp/fetch.py \
    if [ "$CHAIN" = solana ]; then python /tmp/fetch.py sbf && rm engine.tar.gz; fi

FROM player-tools AS checks
ARG CHAIN
COPY --from=build-deps /tools/ /
ENV PATH="/opt/sbf/rust/bin:/opt/sbf/llvm/bin:${PATH}"
RUN --mount=type=bind,from=node-tools,source=/usr/local/lib/node_modules/npm,target=/tmp/npm \
    if [ "$CHAIN" = ton ]; then node /tmp/npm/bin/npm-cli.js ci --prefix /bridge --ignore-scripts --no-audit --no-fund; fi
RUN --mount=type=bind,from=rust,source=/usr/local/cargo/bin/rustup,target=/tmp/rustup \
    case "$CHAIN" in \
      sui) apt-get update && apt-get install -y --no-install-recommends git ;; \
      near|cosmos|polkadot) \
      apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev && \
      cp /tmp/rustup /usr/local/bin/rustup && \
      ln -s rustup /usr/local/bin/cargo && ln -s rustup /usr/local/bin/rustc && \
      rustup toolchain install 1.86.0 --profile minimal --target wasm32-unknown-unknown --no-self-update ;; \
    esac
COPY --from=cli /dev-cli /usr/local/bin/chainpit
COPY --from=foundry /usr/local/bin/forge /usr/local/bin/
RUN pip install --no-cache-dir pytest
WORKDIR /work
RUN chainpit new sample --chain "$CHAIN" && cd sample && \
    case "$CHAIN" in \
      evm) forge build ;; \
      solana) cargo build --locked --lib --release --target sbpf-solana-solana ;; \
      starknet) scarb --offline build ;; \
      sui) sui move build --skip-fetch-latest-git-deps ;; \
      ton) node build.cjs ;; \
      near|cosmos|polkadot) cargo build --locked --lib --release --target wasm32-unknown-unknown ;; \
    esac
ENV CARGO_NET_OFFLINE=true
WORKDIR /work/sample
ENTRYPOINT ["chainpit"]

FROM ${CHAIN} AS runtime
ENV HOME=/tmp
USER 65532:65532
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 CMD ["chainpit", "health"]
