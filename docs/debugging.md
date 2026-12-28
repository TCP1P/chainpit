# Debugging

**Playing?** From the player directory, run `chainpit status` to check the
remaining time, `chainpit connect` to resume and `chainpit shell` to inspect
`ctx.target` and `ctx.published`. After expiry, reconnecting creates new
state. For an imported session, [refresh the browser export](player.md#use-a-browser-instance).

## Author tools

```sh
chainpit doctor
chainpit config
chainpit check
chainpit debug
```

Use a second terminal in the project with the same Python environment.

In a source build, check tools before creating a project with
`chainpit doctor --chain solana`. Without `--chain`, doctor uses the nearest
project and falls back to EVM outside one. It reports executable paths.
Use `chainpit check` to exercise the tools together.

For automation, `chainpit run --port 0 --json` selects a free port and
prints a startup record with the URL, chain and status. Read the first
line while the server is running. Use `chainpit stop` from the same project.

```sh
chainpit status
chainpit logs
chainpit logs --receipts
chainpit shell
```

The shell provides `ctx`, `client` and `player`. For EVM, try
`ctx.balance("player")` and `ctx.contract("Setup").functions.isSolved().call()`.
The shell has provisioning privileges. Reset before testing as a player.

Use `chainpit logs --receipts --json` or `ctx.receipts` to inspect the
current deployment in order. The sample setup helpers record transaction
IDs with contract, height and gas when available. In debug mode, receipts
from completed hooks remain available if a later deployment fails.
These records are local to the current instance and disappear on reset.

EVM constructor errors list expected argument types and names. If Web3
returns a custom revert with matching ABI data, `ctx.deploy` and
`ctx.transact` attach its decoded arguments to the original Python exception.
Fix the script and run `chainpit reset` to retry.

- Missing compiler or simulator → check PATH and [versions](chains.md).
- Import error → install the extra in your active environment or set CHAINPIT_PYTHON.
- Deployment failed → follow the Python traceback. Debug keeps the node when a context exists.
- Slow startup → check engine logs and increase instance.startup_timeout if needed.
- Verification timeout → time the Python imports and read-only queries. Set instance.verify_timeout for slower hosts.
- Rebuild failed → watch keeps the last successful deployment.

If `chainpit.toml` contains an error, run `chainpit logs` for the diagnostic.
The source CLI can still show status and receipts, open the last working
shell and stop the server while the file is invalid. Reset checks the edited
file first. With `--watch`, saving a correction retries the deployment.

During a rebuild, **Stop** in the browser cancels the replacement and closes
the previous instance. The development server keeps watching. Edit a source
file or use `chainpit reset` to start again.

Use `chainpit reset` for clean state and `chainpit stop` or Ctrl+C to exit.
Local controls are available only on the development launcher.
Plain status shows public addresses. Treat JSON status and reset output as
private because they include the player test key and endpoint.
