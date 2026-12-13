set windows-shell := ["powershell.exe", "-NoProfile", "-Command"]

default:
    @just --list

setup:
    uv venv --allow-existing
    uv pip install -e "./python[evm,test]" mypy ruff jsonschema
    cargo build --locked

check:
    cargo check --locked --all-targets

fmt:
    cargo fmt --all
    rustfmt --edition 2024 templates/near/src/lib.rs templates/cosmos/src/lib.rs templates/polkadot/src/lib.rs
    rustfmt --edition 2021 templates/solana/src/lib.rs
    uv run --no-project ruff format python crates/cli/src/shell.py templates tests docker .github/scripts

lint:
    cargo fmt --all --check
    rustfmt --edition 2024 --check templates/near/src/lib.rs templates/cosmos/src/lib.rs templates/polkadot/src/lib.rs
    rustfmt --edition 2021 --check templates/solana/src/lib.rs
    cargo clippy --locked --all-targets -- -D warnings
    uv run --no-project ruff check python crates/cli/src/shell.py templates tests docker .github/scripts
    uv run --no-project ruff format --check python crates/cli/src/shell.py templates tests docker .github/scripts
    uv run --no-project mypy --ignore-missing-imports python/src

test-python:
    uv run --no-project pytest python/tests -q

test: test-python
    cargo test --locked

test-chain chain="evm":
    cargo build --locked
    uv run --no-project python tests/template.py {{chain}}

integration:
    cargo build --locked
    uv run --no-project python tests/template.py all

verify chain="all":
    uv run --no-project python tests/matrix.py {{chain}} --bench

dev chain="evm":
    cargo build --locked
    uv run --no-project python tests/template.py {{chain}} run

bench chain="evm":
    cargo build --locked
    uv run --no-project python tests/template.py {{chain}} bench

build chain="evm":
    docker build --build-arg CHAIN={{chain}} -t chainpit-base:{{chain}} -f docker/Dockerfile .

ci: check lint test
    cargo build --locked
    uv run --no-project python -m unittest discover -s .github/scripts
    uv run --no-project python tests/version.py
    uv run --no-project python tests/template.py author
    uv run --no-project python tests/doc_examples.py
    uv run --no-project python tests/measurements.py docs/benchmarks.json
