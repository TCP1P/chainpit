![Chainpit by TCP1P — Blockchain CTF infrastructure](docs/assets/chainpit.svg)

<p align="center">
  <strong>Write one challenge. Give every player a private blockchain.</strong>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> ·
  <a href="#play-a-challenge">Play</a> ·
  <a href="#player-view">Preview</a> ·
  <a href="#build-your-own">Authoring</a> ·
  <a href="#choose-a-chain">Chains</a> ·
  <a href="#run-an-event">Deploy</a>
</p>

Chainpit runs blockchain capture-the-flag challenges from a single Docker Compose
service. Keep your contracts, toolchain and tests. The Rust server starts a local
simulator for each player, checks the win condition and cleans up when time runs out.

## Quick start

Start with [Foundry](https://getfoundry.sh/) and a Python 3.11–3.13 virtual
environment. This installs the **CLI, SDK, Web3.py and pytest** on Windows x64,
Linux x64 (glibc 2.17+) and macOS 11+ on Apple Silicon.

```sh
python -m pip install -r https://github.com/TCP1P/chainpit/releases/latest/download/evm.txt
chainpit --version
```

The [latest installer](https://github.com/TCP1P/chainpit/releases/latest/download/evm.txt)
selects your platform's wheel and checks its SHA-256 digest. For repeatable
builds, use the versioned install command in the [release notes](https://github.com/TCP1P/chainpit/releases).
You can also install the [SDK and CLI from PyPI](https://pypi.org/project/chainpit/)
with `python -m pip install "chainpit[evm,test]"`.

<details>
<summary>Download a wheel or standalone binary</summary>

Open the [latest release](https://github.com/TCP1P/chainpit/releases/latest)
and match the filename ending to your system.

| System | CLI + SDK | Standalone CLI |
| --- | --- | --- |
| Windows x64 | `win_amd64.whl` | `windows-x64.tar.gz` |
| Linux x64 | `manylinux_2_17_x86_64.whl` | `linux-x64.tar.gz` |
| macOS Apple Silicon | `macosx_11_0_arm64.whl` | `macos-arm64.tar.gz` |

Verify your download against `SHA256SUMS` from the same release.
Run `python -m pip install "./FILENAME.whl[evm,test]"` with your downloaded
filename. The universal wheel contains only the SDK.

</details>

<details>
<summary>Install from a repository checkout</summary>

Install [Rust](https://rustup.rs/), then run these commands at the repository root.

```sh
cargo install --path crates/cli --locked
python -m pip install -e "./python[evm,test]"
```

</details>

Create a working Foundry project and start it locally.

```sh
chainpit new hello-world --chain evm
cd hello-world
chainpit run
```

Open **[localhost:8080](http://localhost:8080)**. Local development starts an instance automatically.
Foundry may download Solidity 0.8.28 on the first build.

> **Already have a project?** Run `chainpit init --dry-run` in its root to preview
> additions. Run `chainpit init` to add the missing files and keep your existing code.
> [See a Foundry import](docs/challenges.md#import-a-foundry-counter).

## Play a challenge

**New in 2.1.** Select **Play with CLI** on the challenge page or try the local
sample from a second terminal. Remote players only need Python and Chainpit.

```sh
python -m pip install "chainpit>=2.1"
chainpit play http://localhost:8080 --dir practice
cd practice
chainpit shell
```

The CLI handles proof of work and reconnects to your session. Inspect
`ctx.player.address` or `ctx.target`, then exit the shell, edit `solve.py`
and run `chainpit solve`. The server verifies completion. All ten chains
share the same [player commands and Python API](docs/player.md).

## Player view

At an event, launch a private instance in one click. The browser handles proof
of work and restores the session on refresh.

On `main`, open **How to play** for network-specific instructions. Tap a
connection row to copy it or use **Copy as** for `.env`, Bash, JSON or Python.
The masked test key has a separate button. **Include test key** applies to one
export only.

![Running Ethereum example with a private RPC endpoint, masked test key, countdown and completion button. All connection details are illustrative.](docs/assets/player.png)

In the practice challenge, call `finish()` on the **Target contract** from the
funded test account. Select **Check completion** to claim the practice flag.

## Build your own

Edit [Challenge.sol](templates/evm/src/Challenge.sol) to change the task and
[Setup.sol](templates/evm/src/Setup.sol) to define what counts as solved.
Run `chainpit run --watch` while editing. A failed build leaves your last
working instance available.

The [generated pytest suite](templates/evm/tests/test_challenge.py) plays through
the challenge as a player. Replace the sample move with your intended solution.

```python
def test_completion(challenge):
    setup = challenge.contract("Setup")
    challenge.transact(setup.functions.finish())
    assert challenge.is_solved()
```

| What you want to do | Run in the project |
| --- | --- |
| Check deployment and initial state | `chainpit check` |
| Inspect [funding transactions](docs/challenges.md#fund-accounts-and-send-transactions) on a running instance | `chainpit logs --receipts` |
| Run the completion test in isolation | `chainpit test -k completion` |
| Inspect accounts and contracts in Python | `chainpit shell` |
| Measure resource use at different player counts | `chainpit bench --json` |
| Validate and package for [Docker Compose](docs/deployment.md) | `chainpit build --release` |

<details>
<summary><strong>Customize the chain and fund an extra account</strong></summary>

Start with two fields in <code>chainpit.toml</code>. Add settings only when your challenge needs them.

```toml
name = "Hello World"
chain = "evm"
```

Replace the sample <code>deploy.py</code> to fund Alice with test ether and
show her address in the player's connection details.

```python
from chainpit import Context


def deploy(ctx: Context):
    # alice = ctx.account("alice", balance="100 ether")
    # ctx.publish("Alice", alice.address)
    return ctx.deploy("Setup")
```

Uncomment the two lines to fund Alice. To see an actual payment, try the
[EVM transfer and deposit](templates/evm/deploy.py) or the
[Solana transfer](templates/solana/deploy.py). The EVM deposit also needs
[`deposit()` in Setup.sol](templates/evm/src/Setup.sol).

[Network settings and fixtures](docs/configuration.md) · [Python SDK](docs/sdk.md) · [Debugging](docs/debugging.md)

</details>

## Choose a chain

**Ethereum is the primary target.** The other nine adapters are experimental.
Each template uses a local simulator. [Compare toolchains and simulation limits](docs/chains.md).

| Starter project | Local simulator |
| --- | --- |
| [Ethereum](templates/evm) | Anvil |
| [Aptos](templates/aptos) | Aptos Local Testnet |
| [Bitcoin](templates/bitcoin) | Bitcoin Core regtest |
| [Cosmos](templates/cosmos) | wasmd |
| [NEAR](templates/near) | NEAR Sandbox |
| [Polkadot](templates/polkadot) | Substrate Contracts Node |
| [Solana](templates/solana) | Surfpool |
| [Starknet](templates/starknet) | Starknet Devnet |
| [Sui](templates/sui) | Sui Localnet |
| [TON](templates/ton) | TON Sandbox |

## Run an event

Use one service per challenge. Set a time limit and a player cap in
[configuration](docs/configuration.md). The default session lasts 30 minutes.
The launcher keeps sessions in memory and starts simulators on demand.

In the [local benchmark](docs/deployment.md#sizing), the EVM service used **10 MiB**
at rest and **112 MiB** with five idle players. Measure your own contracts before
choosing a cap. Memory use varies considerably across chains.

[Build a local image and deploy](docs/deployment.md) · [Review the security model](docs/security.md) · [Check production readiness](docs/production.md)

---

Chainpit succeeds [TCP1P Blockchain Infra](https://github.com/TCP1P/TCP1P-CTF-Blockchain-Infra).
The [docs](docs) are the source of truth.

[Migration](docs/migration.md) · [Testing](docs/testing.md) · [Architecture](docs/architecture.md) · [Development](docs/development.md) · [CI](https://github.com/TCP1P/chainpit/actions/workflows/ci.yml) · [Releases](docs/release.md)
