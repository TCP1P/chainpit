# Chainpit

Build, test and host blockchain CTF challenges. This is TCP1P's Rust successor to
[Blockchain Infra v1](https://github.com/TCP1P/TCP1P-CTF-Blockchain-Infra).

## Try the Ethereum example

Install Rust with rustup, Python 3.11–3.13 and [Foundry](https://getfoundry.sh/).
From this checkout, with your Python environment active, run

```sh
cargo install --path crates/cli --locked
python -m pip install -e "./python[evm,test]"
chainpit new hello-world --chain evm
cd hello-world
chainpit run
```

Open [localhost:8080](http://localhost:8080). The example is a practice contract.
Call `finish()` from the test account and click **Check completion**.
Foundry may download Solidity 0.8.28 during the first build.

Run `chainpit test` from another terminal. Edit `src/Challenge.sol` and
`tests/test_challenge.py` together. Use `chainpit run --watch` while iterating.

## Guides

- [Create or migrate a challenge](docs/challenges.md) · [v1 migration](docs/migration.md)
- [Configuration](docs/configuration.md) · [Python SDK](docs/sdk.md) · [Debugging](docs/debugging.md)
- [Chain support](docs/chains.md) · [Testing](docs/testing.md) · [Deployment](docs/deployment.md)
- [Architecture](docs/architecture.md) · [Development](docs/development.md) · [Security](docs/security.md)
- [Release process](docs/release.md) · [Open work and verification](docs/acceptance.md)

The guides in `docs/` are the source of truth. Build local images until a release is published.
