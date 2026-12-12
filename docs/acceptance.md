# Chainpit v2 acceptance

Keep each row open until the named evidence covers its full scope. A generated
project, a simulator smoke test and a published supported adapter are separate milestones.

| Plan | Evidence in the checkout | Still to demonstrate |
|---|---|---|
| 1–2 · Author experience | All ten edited sample imports passed init, release checks and Compose. Native Forge Counter retained both original tests and passed two-player Compose with a Python verifier | Broader third-party workspace layouts |
| 3 · Configuration | Editor schema, exact allocations across ten engines, custom builds, ordered hooks, verifier tests and Solana snapshots | More fixture formats, execution versions and diagnostics |
| 4 · SDK | Python bridge, native balances, signed deployments or payments across ten engines, async verification | Broader native clients, typed helpers, installed package compatibility |
| 5–6 · CLI and debugging | All 16 commands expose global flags. JSON startup, config discovery, local shell, reset, deployment receipts and watch tested | Broader failure diagnostics and recovery |
| 7 · Testing | Anvil snapshot isolation, fresh nodes, release completion gate | Check snapshot support and release regressions on other engines |
| 8 · Engines | [Engine matrix](chains.md), nine offline contract or program deployments and a Bitcoin payment with a required memo | Repeat full engine suite on one revision |
| 9 · Player interface | Chromium at 1280×720 and 375×812 passed connection, restore, signed completion, flag and stop for all ten engines. EVM also passed restart, offline retry, capacity and expiry | Run browser tests across CI matrix |
| 9 · Integrity | All ten samples passed public signed completion with a second unsolved player, independent stop and replacement | Rerun the production matrix from one frozen revision |
| 10 · Resources | [Measured all ten engines](deployment.md) at 0/1/5 including per-process CPU, memory, disk, startup, cleanup and image sizes | Repeat on one release revision with production limits |
| 11 · Maintenance | Fresh Windows source copy passed just setup, just ci (10 Rust, 10 SDK, 37 author tests) and just test-chain evm (3 tests). Incremental build took 1.19 s | Repeat on clean Linux and macOS hosts |
| 12 · Delivery | Workflow lint, local Windows and Linux x64 binaries, offline wheel installation, ten generated projects and EVM suite. EVM runtime archive restored with matching ID | Hosted CI matrix, macOS installation, GitHub release, GHCR images and PyPI package |
| 13–14 · Release | Signed player transactions and flag checks against all ten Compose deployments. Extracted Windows CLI passed the two-player EVM release flow and offline TON tests | Repeat new and existing author journeys with released artifacts on clean hosts |

Local evidence from 2026-12-12 used Windows x64 and Linux Docker Desktop
images built during development of 2.0.0. The lifecycle runs used both
one-slot expiry tests and two-slot replacement tests. They span multiple
builds. Release evidence requires a single revision. Keep skipped checks visible.
