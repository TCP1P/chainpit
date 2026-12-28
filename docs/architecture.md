# Architecture

One Compose service hosts one challenge. Each active session owns a temporary
directory, a simulator process and a random RPC URL. Restarting the service
discards instances. The launcher indexes each node by session and by RPC ID.
Requests lock only the selected node after lookup. No database is required.

The [player CLI](player.md) and browser use the same public routes below.
The CLI recognizes `mode = "player"` before loading author settings. Its
short-lived Python worker shares the standalone SDK's session and RPC code.
No player script is uploaded or run by the remote server.

1. The CLI loads the nearest project and invokes Forge, Cargo, Scarb, Sui or an explicit build command.
2. The launcher allocates local ports and starts the selected engine.
3. The adapter waits for readiness and funds the sandbox. Optional Python setup runs once.
4. Rust verifies the initial state and exposes player data only when ready.
5. Stop, expiry or shutdown ends the simulator and releases temporary storage.

The generated Dockerfile compares the expected version, chain and source
hash with the runtime's `chainpit --version`. The hash covers the launcher,
shared Rust code, lockfile, SDK and player assets. Pin the image digest for
the exact simulator and system dependencies. See [deployment](deployment.md).

Source builds separate author tools at compile time. The Rust `dev` feature
includes the local control routes, file watcher and embedded Python shell.
Chain images build without `dev`. Their Python worker accepts only `deploy`
and `verify`. This separation applies to Chainpit. See the
[simulator assumptions](security.md#simulator-assumptions) for upstream tools.

## HTTP interface

| Method and route | Purpose |
|---|---|
| GET / | Browser client |
| GET /player.css, /player.js | Embedded player UI |
| GET /space-grotesk.woff2, /space-grotesk-OFL.txt | Local typeface and its license |
| GET /health | Service readiness |
| GET /api/status | Session, proof challenge and current instance |
| POST /api/start | Submit a proof nonce and launch |
| POST /api/flag | Check authoritative completion |
| POST /api/stop | Stop the current instance and cancel a pending launch or replacement |
| POST /rpc/{id} | Chain-specific JSON-RPC |
| GET or POST /rpc/{id}/v1/... | Selected Aptos REST operations |

Use the same session cookie and `X-Chainpit: 1` for actions. Send JSON objects.
The browser computes the proof automatically with Web Crypto. Where it is
unavailable, the embedded script computes the same SHA-256 proof locally.
Both paths use the same server verification. Development launches one local
instance immediately and skips proof of work.

Status includes the public objective and lifetime in seconds. While a launch
is pending, poll status for `stage` (compiling, starting, initializing,
deploying or verifying). A reload can resume this view. If the launch response
is lost, a running instance in status restores the workspace and clears the
launch error without repeating the request. A successful watch
rebuild replaces the displayed configuration and credentials together.
Stop waits for the pending launch to exit. A cancelled start returns HTTP 409.
Shutdown stops the watcher and cancels outstanding deployments.
During play, the browser refreshes status every 15 seconds to clear ended
sessions after another tab stops the instance or the service restarts.

**Copy as** formats `RPC_URL`, `CHAIN`, optional `CHAIN_ID`, `PLAYER_ADDRESS`
and `TARGET` for dotenv, Bash, JSON or Python. Extra fields are serialized
as `PUBLISHED_JSON`. The player must opt in to `PLAYER_KEY` for each copy.
Without the Clipboard API, the click handler copies a temporary selection
and immediately removes it. If copying fails, the manual dialog selects
the text locally and clears it on dismissal.

**How to play** shows network-specific instructions without leaving the
session. Tapping a connection row copies its value, except for the masked
test key which has a dedicated button. A successful completion check replaces
the check button with the flag and a copy action. Reloading clears the
displayed flag. Check completion again to retrieve it while the session lasts.

Before launch, show the objective, network, duration and private instance status.
After launch, put the countdown and completion check above the connection rows.
Use brief transitions for state changes and interactions. Respect reduced motion
and keep the workspace still during status refreshes.

See [chain limits](chains.md) and [trust boundaries](security.md).
