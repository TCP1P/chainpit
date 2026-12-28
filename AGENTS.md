# Chainpit

Read the relevant page in [docs](docs/architecture.md) before changing behavior.
Treat those pages as the specification. Update them with public changes.
Track open plan requirements and verification in [acceptance](docs/acceptance.md).
Use [production readiness](docs/production.md) for event release criteria.

## Find the code

- Start at `crates/cli/src/main.rs` for commands.
- See [player mode](docs/player.md) for CLI sessions and the public Python client.
- Use `crates/core` for TOML, scaffolding and tool lookup.
- Use `crates/adapters` for simulator lifecycle and completion checks.
- Use `crates/server`, `crates/gateway` and `web` for player behavior.
- Use `python/src/chainpit` for the SDK and pytest plugin.
- Keep examples in `templates/<chain>` runnable.

## Work locally

- `just setup` installs development dependencies.
- `just check` and `just test` run fast checks.
- `just test-chain evm` tests one simulator.
- `just verify evm` runs the offline runtime, Compose, browser and benchmark checks.
- `just dev evm` runs a disposable local project.
- `just ci` runs the shared checks. See docs/development.md for direct commands.

## Review

- Prefer explicit control flow, small modules and existing dependencies.
- Keep player routes separate from provisioning and local debugging.
- Never log keys, flags or complete RPC URLs. Keep private tests out of images.
- Add a regression test for behavior changes. Run affected adapters.
- Verify startup, cleanup and resource use after lifecycle changes.
- Match CLI and Python versions on release. Never publish from a local test.
