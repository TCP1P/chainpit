# Author a challenge

```sh
chainpit new hello --chain evm
cd hello
chainpit run --watch
```

1. Edit the contract in `src/`. The default target is `Setup`.
2. Make `isSolved()` return a boolean. Check that a fresh instance returns false.
3. Change `deploy.py` only for additional setup. See [SDK](sdk.md).
4. Replace the sample completion test with a private test for your challenge.
5. Run `chainpit check`, then `chainpit test` and [package](deployment.md).

For an existing project run `chainpit init` at its root. Review the additions.
Use `chainpit init --dry-run --json` to preview the chain and file list in CI,
then `chainpit init --yes` to add them. Use `--chain` for ambiguous manifests.
An existing chainpit.toml determines the chain. Init adds missing metadata,
schema, ignore rules and Compose. It preserves author files and tests.

The Aptos example uses Move.toml and sources/challenge.move. For NEAR,
Polkadot, Solana and Cosmos edit src/lib.rs, deploy.py and verify.py. Run Cargo once with network
access to cache the pinned toolchain and dependencies before an offline event.
The launcher builds once per author command and reuses the compiled program for each player.
For Starknet, edit src/lib.cairo. For Sui, edit sources/practice.move.
Both examples use deploy.py for setup and verify.py for the completion check.
TON uses contracts/Challenge.tolk and build.cjs. Bitcoin's verifier checks
the funding output, payment amount and session memo in a single transaction.
See the [capability table](chains.md) for toolchain versions and limitations.

## Import a Foundry Counter

In a standard Forge project with Counter.sol, run `chainpit init`.
Set `contract = "Counter"` under `[challenge]`. Keep the original Forge
tests and add these Python files.

```python
# deploy.py
async def deploy(ctx):
    return ctx.deploy("Counter")
```

```python
# verify.py
def verify(ctx):
    return ctx.contract("Counter").functions.number().call() == 42
```

```python
# tests/test_counter.py
def test_completion(challenge):
    counter = challenge.contract("Counter")
    challenge.transact(counter.functions.setNumber(41))
    assert not challenge.is_solved()
    challenge.transact(counter.functions.setNumber(42))
    assert challenge.is_solved()
```

Run `forge test`, then `chainpit build --release`.
