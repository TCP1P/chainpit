![Chainpit by TCP1P — Play and build blockchain CTFs](docs/assets/chainpit.svg)

<p align="center">
  <strong>One CLI and Python SDK for blockchain CTF players and challenge authors.</strong>
</p>

<p align="center">
  <a href="#play-a-challenge">Play</a> ·
  <a href="docs/challenges.md">Create</a> ·
  <a href="#try-both-roles-locally">Try both locally</a> ·
  <a href="#choose-a-chain">10 chains</a> ·
  <a href="docs/README.md">Guides</a> ·
  <a href="https://pypi.org/project/chainpit/">PyPI</a> ·
  <a href="https://github.com/TCP1P/chainpit/releases/latest">Downloads</a>
</p>

## Quick start

| I want to… | Start here | What I get |
|---|---|---|
| [Play a challenge](docs/player.md) | `chainpit play URL` | A funded test account, a private instance and a local `solve.py` |
| [Write a challenge](docs/challenges.md) | `chainpit new hello-world --chain evm` | Contracts, deployment script, pytest suite and Docker Compose project |
| [Host an event](docs/deployment.md) | `chainpit build --release` | One service per challenge with automatic instance cleanup |

Use Python 3.11–3.13 in a virtual environment. The [platform wheels](#installation-options)
include the CLI on Windows x64, Linux x64 and Apple Silicon.

## Play a challenge

**Have a challenge URL?** Select **Play with CLI** on the launch page or
replace the example URL below with the challenge origin. The remote server
runs the simulator, so you can play without installing Docker or a local node.

```sh
python -m pip install "chainpit>=2.1"
chainpit play https://challenge.example.org --dir round-one
cd round-one
chainpit status
chainpit shell
```

Chainpit handles proof of work and saves your session. In the shell, try
`ctx.player.address`, `ctx.target` and `ctx.published`. Type `exit()`, edit
`solve.py` and run `chainpit solve`. The server checks completion. Once solved,
use `challenge.flag()` in a private `chainpit shell` before the instance expires.

Run `chainpit connect` in the same folder to resume. Already launched in
the browser? [Import that instance](docs/player.md#use-a-browser-instance)
to keep playing with the same account.

[Signed EVM transaction](docs/player.md#evm-practice) · [Solana instruction](docs/player.md#solana-practice) · [Standalone Python](docs/player.md#use-python-directly)

## Try both roles locally

Play the included Ethereum challenge from start to finish. Its objective is
to call [`finish()`](templates/evm/src/Challenge.sol) from the funded player.

**Terminal 1 · Author** — Install [Foundry](https://getfoundry.sh/), then
generate the challenge and leave the server running.

```sh
python -m pip install "chainpit[evm,test]>=2.1"
chainpit new hello-world --chain evm
cd hello-world
chainpit run
```

**Terminal 2 · Player** — Open the parent folder of `hello-world` with the
same Python environment. Connect to the instance and copy the public contract
interface from Foundry's output.

```sh
chainpit play http://localhost:8080 --dir practice
cd practice
cp ../hello-world/out/Setup.sol/Setup.json abi/Setup.json
chainpit check
```

The first check reports **Unsolved**. Replace the generated `solve.py` with this
script. It signs a transaction with the assigned account and waits for a receipt.

```python
from chainpit import Player


def solve(ctx: Player):
    if ctx.is_solved():
        return
    setup = ctx.contract("Setup")
    receipt = ctx.transact(setup.functions.finish())
    ctx.log.info("Confirmed in block %s", receipt.blockNumber)
```

```sh
chainpit solve
chainpit check
```

Expect **Solved · verified by the server**. Try `chainpit reset` in the
author directory to practice again. In the player directory, `chainpit stop`
detaches. Press Ctrl+C in Terminal 1 to shut down the simulator.

## Player view

At an event, launch a private instance in one click. The browser handles proof
of work and restores the session on refresh.

Open **How to play** for network-specific instructions. Tap a
connection row to copy it or use **Copy as** for `.env`, Bash, JSON or Python.
The masked test key has a separate button. **Include test key** applies to one
export only.

![Running Ethereum example with a private RPC endpoint, masked test key, countdown and completion button. All connection details are illustrative.](docs/assets/player.png)

In the practice challenge, call `finish()` on the **Target contract** from the
funded test account. Select **Check completion** to claim the practice flag.

## Build your own

Start with the [author commands above](#try-both-roles-locally) or run
`chainpit init --dry-run` in an existing project. Review the proposed files,
then use `chainpit init` to add them. [See a Foundry import](docs/challenges.md#import-a-foundry-counter).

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
| Run a private `solve.py` through the player gateway | [`chainpit test --player`](docs/testing.md) |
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

Both modes support all ten chains. **Ethereum is the primary target.** The other nine adapters are experimental.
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

## Installation options

The [latest EVM installer](https://github.com/TCP1P/chainpit/releases/latest/download/evm.txt)
selects the platform wheel and verifies its SHA-256 digest. For a specific
version, use the installer in its [release notes](https://github.com/TCP1P/chainpit/releases).

```sh
python -m pip install -r https://github.com/TCP1P/chainpit/releases/latest/download/evm.txt
chainpit --version
```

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

---

Chainpit succeeds [TCP1P Blockchain Infra](https://github.com/TCP1P/TCP1P-CTF-Blockchain-Infra).
The [docs](docs) are the source of truth.

[Migration](docs/migration.md) · [Testing](docs/testing.md) · [Architecture](docs/architecture.md) · [Development](docs/development.md) · [CI](https://github.com/TCP1P/chainpit/actions/workflows/ci.yml) · [Releases](docs/release.md)
