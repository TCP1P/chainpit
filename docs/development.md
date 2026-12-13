# Development

Use the pinned Rust toolchain and a Python virtual environment. Foundry is required
for the Ethereum integration tests. Install just and uv for the shortcuts.

| Command | Purpose |
|---|---|
| just setup | Create .venv and build the CLI |
| just check | Compile without linking |
| just lint | Rust and Python formatting, lint and typing |
| just test | Rust unit and Python SDK tests |
| just test-chain solana | Run one template with its installed engine and extras |
| just verify evm | Run Docker, browser, import and resource checks for one chain |
| just dev evm | Launch a temporary sample |
| just bench evm | Collect process measurements |
| just build evm | Build a local runtime base |
| just ci | Run shared checks, author tests, docs, version and benchmark validation |

Direct equivalents from the checkout, with an activated Python environment

```sh
python -m pip install -e "./python[evm,test]" ruff mypy jsonschema
cargo build --locked
cargo test --locked
cargo clippy --locked --all-targets -- -D warnings
python -m pytest python/tests
python tests/template.py author
python tests/template.py evm
```

Rebuild the CLI after editing templates, SDK code or web assets. Cargo embeds
these for development. The production launcher uses the installed SDK.
Use `cargo check --locked --no-default-features --features evm` for a runtime
build. Select exactly one chain. Author commands and benchmark dependencies
are excluded. Add a chain in the adapter registry, gateway policy, template,
image and CI matrix.
Keep the protocol and typed settings in sync with the Python package.

## Player animation

Edit `web/scene.js`, run `npm ci --prefix web` then `npm run --prefix web build`
and commit `web/scene.min.js` with the source. Only rebuilding the Three.js
scene needs Node. One perspective camera projects the cube, debris and
orbits onto a full-screen canvas. The renderer targets 30 fps and caps the
drawing buffer at about two million pixels. It pauses in hidden tabs and
on request. Reduced motion starts with a still frame.

The Latin variable font comes from `@fontsource-variable/space-grotesk@5.3.1`.
Keep its [OFL license](../web/space-grotesk-OFL.txt) alongside the font.
