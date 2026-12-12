# Migrating from v1

Run `chainpit init --chain evm` in a copy of the author project.
Keep the original contracts and port setup code to `deploy.py`.

| v1 | Chainpit |
|---|---|
| sandbox.run_launcher(deploy) | Export deploy(ctx) |
| web3 parameter | ctx.client |
| deployer_address | ctx.deployer.address |
| player_address | ctx.player.address |
| Compiled Setup JSON | ctx.deploy("Setup") |
| Return contract address | Return contract or address |
| EVM_VERSION | network.hardfork |
| Per-challenge Compose | Generated compose.yaml |
| 30-minute lifetime | instance.timeout = 1800 |

Move initialization logic into deployment. Live transaction callbacks and the
old HTTP routes are outside the v2 interface. Recheck assumptions about fees,
accounts and block timing. Port the private completion test before packaging.
