# Python SDK

| Your task | Entry point | Example |
|---|---|---|
| Play in a workspace | `solve(ctx: Player)` in `solve.py` | [Sign a transaction](player.md#evm-practice) |
| Play from a Python program | `Challenge(url).start()` returns a `Player` | [Manage a session](player.md#use-python-directly) |
| Prepare an instance | `deploy(ctx: Context)` in `deploy.py` | [Fund accounts](challenges.md#fund-accounts-and-send-transactions) |

Players use `ctx.balance()` for their assigned account. Authors use
`ctx.balance("player")` and can configure other accounts during setup.

## Author setup

Install the matching SDK and only the extras you need. From a checkout use
`python -m pip install -e "./python[evm,test]"`. From PyPI use
`python -m pip install "chainpit[evm,test]"`.

A trusted `deploy.py` exports one sync or async function returning a native
contract object or the target address. For the Ethereum sample

```python
from chainpit import Context


def deploy(ctx: Context):
    # Optional: set Alice's starting balance and publish only her address.
    # alice = ctx.account("alice", balance="2 ether")
    # ctx.publish("Alice", alice.address)
    return ctx.deploy("Setup")
```

`ctx.account(name, balance=...)` sets an absolute EVM balance without a transaction.
Omit `balance` to reuse the account without changing its funds. In a source
build, both `balance` and `ctx.transfer` accept integer wei or exact strings
such as `"0.5 ETH"`, `"2 ether"` and `"1 gwei"`. See the
[transfer examples](challenges.md#fund-accounts-and-send-transactions).

| Member | Use |
|---|---|
| ctx.player, ctx.deployer | Ephemeral account objects |
| ctx.client | Web3, Solana AsyncClient, Aptos RestClient, Starknet FullNodeClient, SubstrateInterface or local RPC transport |
| ctx.native(Web3) | Return the same client with a checked type for autocomplete. Import the expected class from its native SDK |
| ctx.settings | Custom [author settings](configuration.md#author-settings), empty by default |
| ctx.rpc | Synchronous transport for JSON-RPC chains |
| ctx.deploy(name, *args, alias=None) | Deploy a Foundry artifact |
| ctx.contract(name) | Resolve a deployed Web3 contract |
| ctx.account(name, balance=None) | Find a configured account. Dynamic funding is EVM-only |
| ctx.transfer(recipient, amount, sender=...) | Sign an EVM payment to an account or address and return a confirmed Receipt. Defaults to the deployer. Available after 2.0.0 |
| ctx.ether("0.25") | Convert an exact ETH amount to wei |
| ctx.transact(call, sender=None, value=0) | Sign an EVM call with a value in wei. Defaults to the player, so specify the sender in setup. |
| ctx.balance(account) | Current native balance in base units. Bitcoin counts confirmed outputs |
| ctx.allocation(name="player") | Configured amount before deployment and fees |
| ctx.target | Current target address |
| ctx.publish(label, value) | Publish a public string to players |
| ctx.config, ctx.log | Resolved settings and Python logger |
| ctx.receipts, ctx.record_receipt(receipt) | Inspect or append a confirmed setup transaction |
| ctx.is_solved() | Query the template's completion condition |
| await ctx.is_solved_async() | Run a custom async verifier on the current event loop in author tests. Available after 2.0.0 |

For ordered initialization, set `before_deploy` under `[challenge]`. Each
file exports `setup(ctx)` and may deploy contracts or fund accounts. Return
the final target only from `deploy(ctx)`. Async hooks reuse one event loop.

### Custom verification

Set `verify = "verify.py"` under `[challenge]` to override the default condition
on any chain. Omit `check`. For the EVM sample, verify.py can read the public getter.

```python
def verify(ctx):
    return ctx.contract("Setup").functions.complete().call()
```

Use a read-only sync or async function. The launcher runs it in a fresh
process with private context at startup and on completion requests. Return
an actual boolean within instance.verify_timeout (15 seconds by default).
Errors never award a flag. Keep secrets
out of scripts and logs. Avoid calling ctx.is_solved() inside verify.

For Aptos, import `publish` from `chainpit.aptos`. Calling
`await publish(ctx, "challenge")` compiles a
self-contained Move package with that named address bound to the deployer.
It uses a private build directory per player. Keep dependencies offline.
The launcher includes Move.toml and sources/*.move in Aptos images.
The Aptos client budgets 200,000 gas units at 100 octas each (0.2 APT).
For larger packages, adjust `ctx.client.client_config.max_gas_amount`
before publishing. The sender must cover the full budget up front.

For NEAR and Cosmos, the first entry in `ctx.config["challenge"]["artifacts"]`
is the compiled Wasm path. Both helpers support multiple deployments.

```python
from chainpit.near import Near


def deploy(ctx):
    wasm = ctx.config["challenge"]["artifacts"][0]
    return Near.from_context(ctx).deploy(ctx.deployer, wasm, init="new", args={"player": ctx.player.address})
```

Near.call signs with an account and waits for finality. Near.view decodes
a JSON result. Use a separate funded signer for each contract account.

```python
from chainpit.cosmos import CosmWasm


def deploy(ctx):
    client = CosmWasm.from_context(ctx)
    code_id = client.store(ctx.config["challenge"]["artifacts"][0])
    return client.instantiate(code_id, {"player": ctx.player.address})
```

Use CosmWasm.query for smart queries and execute for signed messages.
Select another local signer with `CosmWasm.from_context(ctx, "alice")`.

For Starknet, `ctx.client` is a starknet-py FullNodeClient. In an async
deployment, use `await deploy_contract(ctx, [int(ctx.player.address, 16)])`
from `chainpit.starknet`. The helper declares the compiled class and returns
its deployed address. Use `call(address, "is_solved")` with
`await ctx.client.call_contract(...)` to read the raw result.

For Sui, `package, objects = publish(ctx)` from `chainpit.sui` publishes
the compiled modules. Look up created IDs by full Move type. Use
`transfer(ctx, object_id, ctx.player.address)` to assign an owned object.
Pass `modules` and `dependencies` to override the artifacts and framework IDs.

For Bitcoin, `chainpit.bitcoin.pending_spend(ctx, txid, index)` reads the
regtest mempool. Use `paid_sats(tx, address)` to count payments and
`memo_script(message)` to encode an OP_RETURN memo of 1–75 bytes.

For TON, `chainpit.ton.deploy_contract(ctx)` uses the first compiled BOC.
The default state holds the player address and a false bit. Pass `data`
and `body` as serialized BOC bytes for a custom layout. The setup wallet
closes before verification. Use `get_int(ctx, "is_solved")` to read a getter.

For Polkadot, `chainpit.polkadot.deploy_contract(ctx, data)` takes raw
constructor bytes. Set salt for multiple instances of the same contract.
Use `call(ctx.client, ctx.player, ctx.target, data)` for signed calls and
`storage(ctx, key)` for local verification. Calls wait for block inclusion.

For Solana, `chainpit.solana.deploy_program(ctx)` uploads the first SBF
artifact and revokes upgrade authority. Use `allocate(ctx, key, owner, size)`
to prepare a rent-exempt account creation instruction. Pass instructions to
`send(ctx.rpc, ctx.deployer, instructions, *signers)` for a signed transaction.

Use native chain libraries for other engines. The setup worker exits before
the launcher hands out the instance. Protocol v1 uses a private JSON file.
