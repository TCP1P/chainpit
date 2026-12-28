# Chainpit

Build and test blockchain capture-the-flag challenges with isolated local
simulators. Each player gets a fresh instance and a funded test account.

## Play a challenge

Use the challenge page's **Play with CLI** command. For a local sample
running in a separate terminal, use

```sh
chainpit play http://localhost:8080 --dir practice
cd practice
chainpit status
```

Edit `solve.py` and run `chainpit solve`. Use `chainpit connect` to resume.
For standalone scripts, `from chainpit import Challenge, Player` works
without the CLI. See the [player guide](https://github.com/TCP1P/chainpit/blob/main/docs/player.md)
for all ten chains, optional clients and browser imports.

## Try the Ethereum example

Install [Foundry](https://getfoundry.sh/) and activate a Python 3.11–3.13
virtual environment. The first build may download Solidity 0.8.28.

```sh
python -m pip install "chainpit[evm,test]"
chainpit new hello-world --chain evm
cd hello-world
chainpit test
chainpit run
```

Open [localhost:8080](http://localhost:8080) and select **Launch instance**.
Edit `src/Challenge.sol` and `tests/test_challenge.py` to change the task.
Use `chainpit run --watch` while editing.

The Windows x64, Linux x64 (glibc 2.17+) and macOS 11+ Apple Silicon wheels
include the Rust CLI. Other platforms get the Python SDK only. Native chain
tools are installed separately. Run `chainpit chains` to list the engines and
`chainpit doctor` in a project to check dependencies.

## Customize setup

In the EVM template, edit `deploy.py` to initialize the chain before player access.

```python
from chainpit import Context


def deploy(ctx: Context):
    alice = ctx.account("alice", balance="100 ether")
    ctx.publish("Alice", alice.address)
    return ctx.deploy("Setup")
```

Use `chainpit shell` in a second terminal to inspect `ctx` during development.
The `test` extra adds pytest support. The `evm` extra installs Web3.py.
Other client extras include `solana`, `starknet`, `bitcoin`, `near`, `sui`,
`aptos` and `polkadot`. Non-EVM adapters are experimental.
