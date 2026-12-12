# Chain capabilities

Use `chainpit chains` to see the expected executable. The launcher needs the
selected engine on PATH. Images package just that engine and its dependencies.
All examples run against local state. None model public consensus or finality.

| Chain | Engine | Sample and limitations |
|---|---|---|
| evm | Anvil 1.5.1 + Forge | Solidity deployment, native or Python setup, boolean view checks |
| solana | Surfpool 1.10.0 | Rust SBF program, player-bound state, offline snapshots, transaction-driven blocks |
| bitcoin | Bitcoin Core 28.1 | Regtest payment with a session memo. Player receives a private wallet descriptor |
| starknet | Starknet Devnet 0.12.0 | Scarb 2.12.2, Cairo declaration and deployment, signed invocation |
| ton | TON Sandbox 0.45.0 | Tolk 1.5.0, signed Wallet V4 messages and no-argument integer getters |
| cosmos | wasmd 0.54.0 | Single validator, signed CosmWasm deployment, execution and queries |
| near | near-sandbox 2.10.0 | NEAR SDK contract, signed deployment, calls and finalized views |
| aptos | Aptos CLI 9.6.0 | Local testnet, Move package and view verifier, selected REST routes under /v1 |
| polkadot | Substrate Contracts Node 0.42.0 | Rust Wasm contract using pallet-contracts, local development chain without a relay network |
| sui | Sui 1.58.3 | Single-validator localnet, Move package and player-owned object |

EVM is the primary authoring target. Other adapters are experimental.
Use challenge.build and challenge.artifacts for native outputs and challenge.verify for custom win
conditions. Authors supply the chain-specific deployment code. The gateway supports HTTP.
Use a client that accepts an explicit endpoint. Subscriptions are unsupported.

Install the matching Python extra for evm, bitcoin, solana, starknet, near, aptos, polkadot
or sui in addition to test. For TON install Node 22 and run
`npm ci --prefix crates/adapters/ton --ignore-scripts`. Set CHAINPIT_TON
to the absolute path of server.cjs when using a released CLI.
Install development dependencies to compile Tolk. The runtime only uses
the compiled BOC. Sandbox processes messages locally without a masterchain.

The Wasm contract templates pin Rust 1.86.0 and wasm32-unknown-unknown through
rustup. Keep .cargo/config.toml with the project for VM-compatible output.
The compiler stays on the author host or in the checks image.
Polkadot uses the pallet-contracts host interface. The SDK keeps the
deploy and call exports when uploading a Rust cdylib.

Solana uses Cargo with cargo-build-sbf or the Solana platform-tools compiler
on PATH. The checks image pins platform-tools 1.58. Cache Cargo dependencies
before offline builds. The player image needs only the compiled program.

Starknet needs Scarb 2.12.2 and the starknet Python extra. The sample
builds with the bundled Starknet package. Cache additional dependencies
with `scarb fetch` before switching offline.

Sui needs Git and the sui Python extra. Run `sui move build` once online
to cache the pinned framework. The checks image caches the same framework.
Only compiled modules are required during launch.

Bitcoin mines the funding transaction before launch. The example checks
the spending transaction while it is in the mempool. No further blocks
are mined automatically. The launcher owns node settings. Init recognizes
bitcoin.conf but leaves it out of the image.

For Linux x86-64 the image build uses docker/fetch.py to fetch checksummed binaries.
Install only the selected runtime. Keep chain-specific tooling out of the launcher.
