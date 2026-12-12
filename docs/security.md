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
