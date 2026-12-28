# Player mode

**2.1 release goal** — One CLI and SDK for authors and players. Require a real
player journey on EVM, Solana, Starknet, Bitcoin, Sui, Aptos, TON, Cosmos,
Polkadot and NEAR before shipping. Keep the base SDK dependency-free.

## Play in a terminal

On Python 3.11+, run `python -m pip install "chainpit>=2.1"`.
See [installation options](../README.md#quick-start) for supported platforms.
Copy **Play with CLI** from a challenge page or use the service origin directly.
To practice, leave `chainpit run` open in an author project and use another terminal.

```sh
chainpit play http://localhost:8080 --dir practice
cd practice
chainpit status
chainpit shell
```

The CLI detects the chain, completes the normal proof of work when required
and creates a new workspace. Existing directories are never overwritten.
The shell exposes `ctx`, `player`, `client` and `challenge`. It loads the native
client on first use. Exit with `exit()`.

Edit the generated `solve.py`. Write your own sync or async function.

```python
from chainpit import Player


def solve(ctx: Player):
    ctx.log.info("Player %s on %s", ctx.player.address, ctx.chain)
    ctx.log.info("Target %s", ctx.target)
    # Use ctx.published for public metadata and ctx.client for native calls.
```

| Command | What happens |
|---|---|
| `chainpit solve` | Run the script and ask the server to verify completion |
| `chainpit solve --watch` | Rerun on script edits, keeping the same live state |
| `chainpit test` | Run pytest with a `player` fixture against the current instance |
| `chainpit check` | Check completion without running the script |
| `chainpit connect` | Resume the saved session or launch again after expiry |
| `chainpit stop` | Release the remote instance or detach from local practice or an import |

On success, use `challenge.flag()` in a private shell before expiry.
CLI summaries and JSON omit secrets. Keep `.chainpit/` private. Run only trusted
local scripts and tests. Their output and transactions are your responsibility.

## Use Python directly

```python
from chainpit import Challenge

with Challenge("http://localhost:8080") as challenge:
    ctx = challenge.start()
    print(ctx.chain, ctx.player.address, challenge.remaining)
    # The context manager stops only instances it launched.
```

`ctx.balance()` reads base units. Bitcoin reports the sample funding output.
`ctx.rpc(method, params)` calls the public JSON-RPC gateway where supported.
Player contexts have no deployer or setup methods.

| Chain | Client and optional tools |
|---|---|
| EVM | `chainpit[evm]` for Web3.py. Put a public ABI in `abi/Setup.json` or use Foundry output, then call `ctx.contract("Setup")`. Use `ctx.transact(call)` to sign with the disposable player. |
| Solana, Starknet, Aptos, Polkadot | Install the matching extra, e.g. `chainpit[solana]`, for the native client |
| Bitcoin, Sui, NEAR | JSON-RPC. The matching extra adds signing libraries for the samples |
| Cosmos, TON | JSON-RPC. Cosmos balance queries use wasmd. The TON sample uses Node and TON libraries |

Install `chainpit[test]` for pytest. No local simulator is required to play remotely.
See `tests/test_challenge.py` in each [template](../templates) for a working
transaction. To try the EVM sample, copy the author's public
`out/Setup.sol/Setup.json` to `abi/Setup.json` and use this `solve.py`.

```python
def solve(ctx):
    setup = ctx.contract("Setup")
    if not ctx.is_solved():
        ctx.transact(setup.functions.finish())
```

## Use a browser instance

The CLI starts a separate session by default. To reuse an existing browser
instance, choose **Copy as → JSON** and save it outside the project.

```sh
chainpit play --chain evm --dir imported
cd imported
chainpit connect --from-json ../connection.json
```

Alternatively, use `chainpit connect --env` or `Player.from_env()` with
`CHAIN`, `RPC_URL`, `PLAYER_ADDRESS` and `TARGET`. The test key is optional.
Only the file path or import mode is saved. Keep the file private or the
variables set. Check completion, retrieve the flag and stop in the browser.

## Release checks

Each [matrix run](../tests/matrix.py) runs [player mode](../tests/player_mode.py)
offline on that chain's real simulator. Require launch, restore, balance, pytest,
signed sample completion, server verification, stop and a private author
[reference test](testing.md). Run browser handoff and clean wheel tests too.
Track results in [acceptance](acceptance.md).
