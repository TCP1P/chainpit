# Trust boundaries

- Run only trusted organizer projects. Build scripts and Python hooks execute author code.
- Use disposable test accounts. Never supply real keys, real funds or live upstream endpoints.
- Give each player independent state. Start with the configured allocation.
- Only the launcher provisions accounts. Keep engine ports private.
- Expose explicitly permitted player operations. Validate every JSON-RPC batch member.
- Keep flags in the launcher environment. Return a flag only after Rust confirms completion.
- Treat the player key, session cookie and RPC URL as confidential.
- Set capacity and expiry for the host. Browser proof of work adds a launch cost.
- Use HTTPS for public events and publish only the launcher port.
- Keep development controls, logs, tests and local state out of published challenges.

Process isolation separates chain state within one service. It does not provide
a dedicated host boundary for each player. Use separate deployments where
stronger tenant isolation is required. Review custom hooks and the selected
simulator before an event.

## Simulator assumptions

Only the Chainpit launcher belongs on the player network. The [packaging
check](testing.md) verifies the published port and entrypoint. It cannot
establish which operations reach an engine through the player gateway.

| Upstream guide | What challenge authors should assume |
|---|---|
| [Anvil](https://github.com/foundry-rs/foundry/blob/v1.5.1/README.md#anvil) | Local EVM execution. Test timing with the challenge's configured block interval. |
| [Surfpool](https://github.com/solana-foundation/surfpool/blob/v1.10.0/README.md) | The default simulator assumes trusted clients. Keep its own interfaces private. |
| [Starknet Devnet](https://github.com/software-mansion/starknet-devnet/blob/v0.12.0/website/docs/intro.md) | Block and state commitment semantics differ from public networks. |
| [Bitcoin Core](https://github.com/bitcoin/bitcoin/blob/v28.1/doc/JSON-RPC-interface.md) | Direct node RPC belongs on a trusted network. Specify whether payment requires confirmation. |
| [Sui Localnet](https://github.com/MystenLabs/sui/blob/mainnet-v1.58.3/docs/content/guides/developer/getting-started/local-network.mdx) | Local transactions still cost gas. Test ownership and balances after fees. |
| [Aptos CLI](https://github.com/aptos-labs/aptos-core/blob/aptos-cli-v9.6.0/crates/aptos/README.md) | Use the private local network's deployed package and accounts for verification. |
| [TON Sandbox](https://github.com/ton-blockchain/sandbox/blob/v0.45.0/README.md) | Check the resulting contract state after message processing. |
| [wasmd](https://github.com/CosmWasm/wasmd/blob/v0.54.0/README.md) | Upstream local setup scripts target testing and CI. Keep validator setup private. |
| [Substrate Contracts Node](https://github.com/paritytech/substrate-contracts-node/blob/v0.42.0/README.md) | The development runtime has different consensus and contract limits. |
| [NEAR Sandbox](https://github.com/near/near-sandbox) | This [specialized build](https://github.com/near/nearcore/blob/2.10.0/Makefile) runs locally. Verify the final contract result in the sandbox. |

For a funding objective, test the intended recipient, asset and amount after
fees. For every objective, show that fresh players start unsolved, one
player can complete it, the other stays unsolved and reset restores the
configured allocation. See [author tests](testing.md).
