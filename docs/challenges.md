# Author a challenge

Use an author project to define the initial state and win condition.
To join someone else's challenge, [start a player workspace](player.md).
For the Ethereum template, install [Foundry](https://getfoundry.sh/) and
activate a Python 3.11–3.13 virtual environment.

```sh
python -m pip install "chainpit[evm,test]>=2.1"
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

## Test as a player

Leave the author server running. Open a second terminal next to `hello`
and use the same Python environment.

```sh
chainpit play http://localhost:8080 --dir practice
cd practice
chainpit status
```

Try the [EVM practice script](player.md#evm-practice) in `practice/solve.py`.
Run `chainpit solve` there. To repeat from a clean state, run `chainpit reset`
in `hello`. A reset replaces the account and contract.

To verify the intended solution independently, save the same script as
`hello/solve.py` and run `chainpit test --player` from `hello`. This starts a
fresh instance, runs the script with player privileges and verifies completion.
Keep this file private. It stays out of exported images. Release builds
also require the [pytest completion test](testing.md).

## Fund accounts and send transactions

Set the player's initial balance in `chainpit.toml`. To start with 15 ETH,
add or edit the player section in the EVM project.

```toml
name = "Practice"
chain = "evm"

[accounts.player]
balance = "15 ether"
```

For a transfer with a sender, fee and receipt, uncomment the code under the
numbered instructions in `deploy.py`. The 2.0.0 CLI predates these examples.
With that release, copy the [Web3.py example](https://github.com/TCP1P/chainpit/blob/313443c729b2fa193890e7bde6d4012dcc173991/templates/evm/deploy.py)
or the Solana example linked below into your project first.

| Example | What to enable | Expected result |
|---|---|---|
| [EVM](../templates/evm/deploy.py) | Steps 1 and 2 | Alice starts with 2 ETH. The deployer pays her 0.5 ETH and covers gas. |
| EVM contract deposit | Step 3 and `deposit()` in [Setup.sol](../templates/evm/src/Setup.sol) after steps 1 and 2 | The contract holds 0.25 ETH. Alice keeps 2.25 ETH minus gas. |
| [Solana](../templates/solana/deploy.py) | Add `[accounts.alice]` with `balance = "2 SOL"` to the manifest and enable the transfer block | The deployer sends 500,000,000 lamports. Alice ends with 2.5 SOL. |

Run `chainpit test`, then `chainpit run`. In another terminal in the same
project, use `chainpit logs --receipts` to inspect the transactions and
`chainpit shell` to check `ctx.balance("alice")` in base units.
The default player balance test still passes because only the author accounts
pay for these transactions.

To pay the player in a source build after 2.0.0, use `ctx.player` or its
address. After creating Alice, try this in `deploy(ctx)`.

```python
payment = ctx.transfer(ctx.player.address, "0.25 ETH", sender=alice)
ctx.log.info("Payment confirmed in block %s", payment.block)
```

Alice pays gas. Update the player balance test to expect
`challenge.allocation() + challenge.ether("0.25")`.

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

For an optional [event rehearsal](production.md#test-your-own-project), keep
this workload beside the Counter tests. Each call uses only player information.

```python
# tests/workload.py
from web3 import Web3


def probe(rpc, instance):
    assert Web3(Web3.HTTPProvider(rpc)).eth.block_number > 0


def complete(rpc, instance):
    eth = Web3(Web3.HTTPProvider(rpc)).eth
    player = eth.account.from_key(instance["player"]["key"])
    abi = [{"type": "function", "name": "setNumber", "stateMutability": "nonpayable",
            "inputs": [{"name": "n", "type": "uint256"}], "outputs": []}]
    counter = eth.contract(address=Web3.to_checksum_address(instance["target"]), abi=abi)
    tx = counter.functions.setNumber(42).build_transaction(
        {"from": player.address, "nonce": eth.get_transaction_count(player.address)}
    )
    signed = player.sign_transaction(tx)
    tx_id = eth.send_raw_transaction(signed.raw_transaction)
    assert eth.wait_for_transaction_receipt(tx_id).status == 1
```
