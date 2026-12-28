# Play a challenge

Use the same CLI for all [ten chains](chains.md). Chainpit 2.1+ handles proof
of work, launch and session restoration. You write the transactions in Python
on your machine. The server decides whether they satisfy the objective.

**Have a URL?** Start below. **Already playing in a browser?** [Import your
instance](#use-a-browser-instance). **Want a practice target?** Run the
[EVM sample](#evm-practice) or try the [Solana sample](#solana-practice).

## Join a game

Use Python 3.11–3.13 and a [supported CLI platform](../README.md#installation-options).
Choose **Play with CLI** before launching in the browser, or substitute the
challenge page's origin below. Use the page address, never the private RPC URL.

```sh
python -m pip install "chainpit>=2.1"
chainpit play https://challenge.example.org --dir round-one
cd round-one
chainpit status
chainpit shell
```

The server picks the chain. The CLI creates a new directory and refuses
to overwrite an existing one. In the shell, inspect your assigned account,
the target, public hints and remaining time.

```pycon
>>> ctx.player.address
>>> ctx.target
>>> ctx.published
>>> challenge.remaining
>>> exit()
```

Edit `solve.py` in that directory. Define `def solve(ctx)` or
`async def solve(ctx)`. Run `chainpit solve` to execute the file and check
the result. When solved, open `chainpit shell` and use `challenge.flag()`
privately before expiry. Stop the instance only after recording the result.

## EVM practice

This example sends a real transaction on a disposable Anvil chain. The
[sample contract](../templates/evm/src/Challenge.sol) sets `complete` when
you call `finish()`. You can run both sides on one machine.

**Terminal 1 · Author** — With [Foundry](https://getfoundry.sh/) installed, start
in an empty parent folder. Leave this terminal open.

```sh
python -m pip install "chainpit[evm,test]>=2.1"
chainpit new hello-world --chain evm
cd hello-world
chainpit run
```

**Terminal 2 · Player** — Use the same Python environment and parent folder.
Local development already has an instance running.

```sh
chainpit play http://localhost:8080 --dir practice
cd practice
chainpit check
```

Expect **Unsolved**. Replace `practice/solve.py` with the following.
The minimal ABI describes the one function this example calls.

```python
from chainpit import Player

ABI = [{
    "type": "function",
    "name": "finish",
    "inputs": [],
    "outputs": [],
    "stateMutability": "nonpayable",
}]


def solve(ctx: Player):
    if ctx.is_solved():
        return
    setup = ctx.contract(ABI)
    before = ctx.balance()
    receipt = ctx.transact(setup.functions.finish())
    ctx.log.info("Block %s, fee %s wei", receipt.blockNumber, before - ctx.balance())
```

`ctx.contract` binds the ABI to `ctx.target`. `ctx.transact` signs with the
assigned test account, submits the transaction and waits for its receipt.
The balance difference is the fee here because `finish()` transfers no ether.

```sh
chainpit solve
chainpit check
```

Expect **Solved · verified by the server**. A successful receipt tells you the
transaction executed. The completion check tells you the objective was met.

Have the public Foundry artifact? Put it in `abi/Setup.json` and replace
`ctx.contract(ABI)` with `ctx.contract("Setup")`. The [README walkthrough](../README.md#try-both-roles-locally)
shows both terminals. For a new attempt, run `chainpit reset` in `hello-world`.

### Check the result with pytest

After solving, add this test to `practice/tests/test_solution.py` and run
`chainpit test`. Player tests share the live session. They can spend funds
and change state. Author tests use a [separate fixture](testing.md).

```python
def test_finish_recorded(player):
    assert player.chain == "evm"
    assert player.is_solved()
```

### Use Python directly

Save this as `practice/play.py` next to the EVM `solve.py` above. After an
author reset, run `python play.py` to play the sample without the CLI.

```python
from chainpit import Challenge
from solve import solve

with Challenge("http://localhost:8080") as game:
    ctx = game.start()
    print(ctx.chain, ctx.player.address, game.remaining)
    solve(ctx)
    assert game.is_solved()
```

On a hosted challenge, a new `Challenge` opens a separate session. Retrieve
the result with `game.flag()` inside the block if needed. Exiting stops only
an instance the block launched. The local author server stays running.

## Solana practice

For a challenge running the [Solana template](../templates/solana), use its
origin in place of the example below.

```sh
python -m pip install "chainpit[solana]>=2.1"
chainpit play https://solana.example.org --dir sol-practice
cd sol-practice
```

In `solve.py`, use the state account the author published at deployment.
The [sample program](../templates/solana/src/lib.rs) expects a
writable state account, the assigned player's signature and instruction byte `1`.

```python
from chainpit import Player
from chainpit.solana import send
from solders.instruction import AccountMeta, Instruction
from solders.pubkey import Pubkey


def solve(ctx: Player):
    if ctx.is_solved():
        return
    state = Pubkey.from_string(ctx.published["State account"])
    player = Pubkey.from_string(ctx.player.address)
    program = Pubkey.from_string(ctx.target)
    accounts = [
        AccountMeta(state, is_signer=False, is_writable=True),
        AccountMeta(player, is_signer=True, is_writable=False),
    ]
    send(ctx.rpc, ctx.player, [Instruction(program, b"\x01", accounts)])
```

Run `chainpit solve` inside `sol-practice`. This instruction and the label
`State account` belong to this template. Check the supplied program and
`ctx.published` for each new challenge.

## Use a browser instance

A hosted browser and a fresh `chainpit play URL` get separate accounts.
To keep your browser's progress, choose **Copy as → JSON** and save the
export as `connection.json` outside your project. The default export omits
the test key. For signing, use **Include test key** for that export only.

```sh
chainpit play --chain evm --dir imported
cd imported
chainpit connect --from-json ../connection.json
chainpit status
```

Use the adapter name shown on the page, such as `solana` or `evm`.
Alternatively, use `chainpit connect --env` or `Player.from_env()` with
`CHAIN`, `RPC_URL`, `PLAYER_ADDRESS` and `TARGET`. Keep the file available
or the variables set. The workspace stores just the file path or import mode.

**Check completion and claim the flag in the browser.** Imports carry the
RPC connection only. Omit `ctx.is_solved()` from imported scripts and use
the browser to stop the instance. Never commit exports or `.chainpit/`.
Use only disposable accounts and run only scripts you trust.

## Session commands

| In your player directory | What happens |
|---|---|
| `chainpit status` | Show the player, target and remaining time for a managed session |
| `chainpit connect` | Resume the session or request a fresh instance after expiry |
| `chainpit solve --watch` | Rerun on edits against the same state. Guard against duplicate payments |
| `chainpit check` | Ask the server to check completion without rerunning the script |
| `chainpit stop` | Release a hosted CLI instance, or detach from local practice or an import |

## Chain clients

`ctx.client` loads the native client on first use. `ctx.rpc(method, params)`
calls public JSON-RPC where supported. `ctx.balance()` returns base units.
Player contexts have no deployer or provisioning methods.

| Chain | What to install |
|---|---|
| EVM | `chainpit[evm]` for Web3.py |
| Solana, Starknet, Aptos, Polkadot | Matching extra, e.g. `chainpit[solana]`, for the native client |
| Bitcoin, Sui, NEAR | Public JSON-RPC. Matching extras add signing libraries. Bitcoin balance tracks the sample funding output |
| Cosmos, TON | Public JSON-RPC. Cosmos balances use wasmd. The TON sample uses Node and TON libraries |

See each [template's](../templates) `tests/test_challenge.py` for the sample
transaction. Authors can [test a private solution](challenges.md#test-as-a-player)
through the same public gateway.
