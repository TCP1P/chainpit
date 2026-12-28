# Chainpit

**Play and build blockchain CTF challenges with one CLI and Python SDK.**
Players write `solve.py` with a funded test account. Authors write `deploy.py`
and define the win condition. Both workflows support ten chains.

## Play a challenge

Select **Play with CLI** on the challenge page or replace the example
origin below. The CLI handles proof of work and saves your session.

```sh
python -m pip install "chainpit>=2.1"
chainpit play https://challenge.example.org --dir practice
cd practice
chainpit status
chainpit shell
```

Inspect `ctx.player.address`, `ctx.target` and `ctx.published`. Exit with
`exit()`, edit `solve.py` and run `chainpit solve`. Use `chainpit connect` to
resume. The [player guide](https://github.com/TCP1P/chainpit/blob/main/docs/player.md)
includes signed EVM and Solana examples and browser imports.

## Author an Ethereum challenge

Install [Foundry](https://getfoundry.sh/) and activate a Python 3.11–3.13
virtual environment. The first build may download Solidity 0.8.28.

```sh
python -m pip install "chainpit[evm,test]"
chainpit new hello-world --chain evm
cd hello-world
chainpit test
chainpit run
```

Open [localhost:8080](http://localhost:8080) to see the running instance.
Edit `src/Challenge.sol` and `tests/test_challenge.py` to change the task.
Use `chainpit run --watch` while editing.

The Windows x64, Linux x64 (glibc 2.17+) and macOS 11+ Apple Silicon wheels
include the Rust CLI. Other platforms get the Python SDK only. Native chain
tools are installed separately. Run `chainpit chains` to list the engines and
`chainpit doctor` in a project to check dependencies.

## Play the local sample from Python

Leave the server running. Save this as `play.py` next to the `hello-world`
folder and run `python play.py` in a second terminal with the same environment.
It reads the public Foundry artifact, signs a call to `finish()` and checks
the result with the server.

```python
from chainpit import Challenge

with Challenge("http://localhost:8080") as game:
    ctx = game.start()
    print(ctx.player.address, ctx.balance())
    setup = ctx.contract("hello-world/out/Setup.sol/Setup.json")
    if not game.is_solved():
        ctx.transact(setup.functions.finish())
    assert game.is_solved()
```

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
