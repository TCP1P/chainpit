# Configuration

A minimal `chainpit.toml` contains two fields.

```toml
name = "Hello World"
chain = "evm"
```

Run `chainpit config` to inspect the effective settings, `chainpit config --default`
for defaults or `chainpit config --schema` for the generated editor schema.
The nearest parent configuration wins. Use `--config PATH` for an explicit file.
In a source build, `chainpit config --default` also works before creating a
project. It previews EVM unless you select a chain, for example
`chainpit config --default --chain sui`. An explicit `--chain` skips project discovery.

```toml
name = "Timed blocks"
chain = "evm"
objective = "Call finish() on the target contract."

[instance]
timeout = 1800
max_instances = 5
startup_timeout = 90
verify_timeout = 15

[network]
chain_id = 31337
hardfork = "cancun"
block_time = 12

[accounts.player]
balance = "10 ether"

[accounts.deployer]
balance = "100 ether"

[challenge]
contract = "Setup"
check = "isSolved()"
```

`objective` is optional public text of up to 500 characters. Replace the
sample objective when you change the goal. Never include private setup data.

Durations use seconds. All chains accept instance settings. Sui and Aptos
default to one instance and 240 seconds for setup. Set capacity from
local measurements. For EVM omit block_time for instant mining and use a
compatible compiler version. Cosmos accepts block_time from 1 to 20 seconds
for CometBFT's commit timeout. New Cosmos samples use 1 second. Omit the
setting for wasmd defaults. EVM and Solana support offline fixtures.
For Python completion checks, `verify_timeout` accepts 1–120 seconds
including interpreter startup. The initial check also counts toward startup_timeout.

## Allocations

Set `[accounts.player]` or any named account's `balance` before startup.
Amounts are exact decimal strings. Without a unit, use integer base units.
Names may contain ASCII letters, digits and underscores.

| Engine | Accepted units | Default player |
|---|---|---|
| EVM | wei, gwei, ether, ETH | 10 ether |
| Solana | lamports, SOL | 10 SOL |
| Starknet | fri, STRK | 1000 STRK |
| Bitcoin | sats, BTC | 1 BTC |
| NEAR | yoctoNEAR, NEAR | 10 NEAR |
| Aptos | octas, APT | 1 APT |
| Sui | MIST, SUI | 10 SUI |
| TON | nanoTON, TON | 10 TON |
| Cosmos | stake | 500000000 stake |
| Polkadot | planck | 1000000000000000000 planck |

Bitcoin and TON configure the player only. Their setup wallets belong to
the simulator. Cosmos adds validator stake outside the spendable allocation.
Starknet allocations apply to STRK. Network fees and native minimums still apply.

## Author settings

Keep challenge-specific constants in `[settings]`. Tables, arrays, strings,
booleans and finite numbers pass through to Python. Dates become ISO strings.

```toml
name = "Two pools"
chain = "evm"

[settings.pool]
amounts = [7, 11]
enabled = true
```

Read `ctx.settings["pool"]["amounts"]` in setup, tests, the shell or verify.py.
These values ship with the image. Keep secrets out of the file. Only publish
player-facing fields with `ctx.publish()`.

## Setup

- `network.fixture` loads an Anvil state file or a strict Surfpool snapshot. Supply all Solana account values offline. Remote references are rejected.
- `challenge.deploy` selects a Python file. Otherwise discover deploy.py.
- `challenge.before_deploy = ["seed.py", "tokens.py"]` runs each file's `setup(ctx)` in order after funding and before deploy.py. Return None. Sync and async hooks share the same context and process.
- `challenge.python = false` skips author scripts. EVM uses a native no-argument deployment. Some other simulators still require Python for account setup.
- `challenge.include` lists extra project files required by setup, such as local Python modules.
- `challenge.build` runs a trusted argument list such as `["anchor", "build"]` from the project root before deployment. EVM then runs Forge. Packaged servers skip compilation.
- `challenge.artifacts` lists required build outputs to copy into the image. For example, `["target/deploy/hello.so"]`. Load them from the same relative paths in your deployment hook.
- NEAR, Cosmos and Polkadot discover a single cdylib and its release Wasm. Workspaces use offline Cargo metadata to select the member package. For multiple cdylibs set build and artifacts explicitly.
- Solana cdylibs use `anchor build` with Anchor.toml, otherwise `cargo build-sbf` when installed or Cargo targeting `sbpf-solana-solana`. Only the compiled program goes into the image.
- Scarb projects with a Starknet target build offline. Enable both Sierra and CASM. Set `challenge.contract` to override the default Cairo name `Challenge`.
- Sui projects build Move bytecode. Set `challenge.contract` to override the default module `practice`. List build and artifacts explicitly for multiple modules.
- TON discovers contracts/Challenge.tolk with build.cjs and exports build/Challenge.boc. For Tact or Blueprint, set the build command and artifact paths explicitly.
- `challenge.verify` selects a Python completion file. By default discover verify.py unless an explicit check is set. See [SDK](sdk.md).
- Use relative paths with forward slashes. Keep tests and event secrets outside deployment files.
