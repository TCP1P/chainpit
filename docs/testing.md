# Testing

| Command | Player workspace | Author project |
|---|---|---|
| `chainpit check` | Read completion from the server | Check a fresh deployment and reset |
| `chainpit test` | [Test the live session](player.md#check-the-result-with-pytest) with `player` | Run isolated tests with `challenge` |
| `chainpit test --player` | Use `chainpit solve` here | [Verify a private reference script](challenges.md#test-as-a-player) |

## Author checks

```sh
chainpit check
chainpit test
chainpit test -k initial_state
pytest
```

Check starts two fresh nodes and verifies setup, a readable unsolved condition
and a new player identity on reset. Adapters check configured initial funding.
Test runs the project's pytest suite. Install the SDK and put the matching CLI
on PATH for direct pytest.

In an author project, put a private `solve(ctx)` in `solve.py` and run
`chainpit test --player`. It launches a fresh loopback instance, runs the
script through the public gateway and independently checks completion.
Returning true is insufficient. The command tears down the instance on exit.
Keep the ordinary completion test for release builds. Exports exclude
`solve.py` and reject explicit inclusion.

In a [player workspace](player.md), `chainpit test` uses a live `player`
fixture. Transactions persist across tests.
Run `just verify evm` in the repository to exercise the full player flow,
including HTTPS and expiry. Substitute any chain ID for its offline player
and browser checks.

The `challenge` fixture restores an Anvil snapshot after each automining EVM
test and reloads the deployment context. Timed blocks and other engines use
a fresh simulator per test. A failed restore fails the suite.

```python
def test_initial_state(challenge):
    assert not challenge.is_solved()


def test_completion(challenge):
    challenge.transact(challenge.contract("Setup").functions.finish())
    assert challenge.is_solved()
```

Release builds require the full suite and a test named `test_completion`
using the fixture. Rust independently checks the final state on that instance.
Write regression tests for challenge-specific invariants, including timing
and starting allocations. Tests cannot establish that all possible solutions
are intended.

CI runs shared checks and selected template integrations. Scheduled jobs run
the entire matrix. `tests/player.py` launches five players concurrently against
a disposable EVM Compose sample. It signs four transactions, confirms the
fifth player remains unsolved, then completes and stops all five.

The Docker matrix first tries an exported context with a mismatched
source hash. It must fail at the runtime check. The original context must
then build with networking disabled.

## Reproduce the release checks

Run from a Git checkout with Docker Compose and Python 3.13. Image builds
need network access. The simulator and setup checks run offline.

```sh
just setup
uv pip install playwright
uv run python -m playwright install chromium
just verify evm
```

`just verify` runs all ten chains sequentially. Allow 9 GiB for the Aptos
benchmark. The runner snapshots Git-visible build inputs, templates and
tests. Each successful adapter writes a report under target/verification.
Use a single run directory when combining results.

```sh
python tests/revision.py collect target/verification/run-EXAMPLE/*/report.json > verification.json
```

The integration workflow also runs `tests/lifecycle.py` against each runtime
image with networking disabled. It checks a single-slot limit, session
restoration, unsolved state, automatic expiry, fresh identity and explicit stop.
A two-slot run then keeps one player online while another stops and relaunches.
All ten samples sign a transaction with the first player's credentials, submit
it through the player endpoint, retrieve the flag and confirm the second
session stays unsolved. The lifecycle image adds a Bitcoin client library.
It runs the production launcher. Mount tests at /testing and the
generated sample at /sample. tests/allocations.py checks custom amounts via
the SDK on two fresh instances per chain.
The Solana fixture test checks offline accounts, hook order and export.
Use the running HTTP server for browser testing. Opening web/index.html directly
only displays startup instructions.

Before startup, the matrix checks that the runtime rejects the author shell
command. It then checks the rendered Compose service and image.
It requires one challenge service, the production launcher and only TCP 8080
as a published container port. This checks packaging. It does not establish
which operations an emulator accepts through the gateway.

The matrix runs tests/connection.py on each packaged service over loopback
and a private HTTP origin mapped to the same port inside Chromium. It checks
the browser context, proof, exported endpoint and flag copy without putting
credentials on the host clipboard. Set `CHAINPIT_TEST_BROWSER=msedge` to
repeat these checks in an installed Edge browser. **Test connection**
sends one read to the player endpoint. The test restores a running session,
uses the matching lifecycle image to sign the sample transaction, checks the
flag at desktop and phone sizes and stops the instance. On every chain a
second one-slot service checks capacity, countdown, expiry and immediate retry.

The EVM Compose check runs tests/browser.py with Chromium at desktop and phone
sizes. It launches, reloads, checks unsolved state, submits a sample transaction,
retrieves the flag and verifies restart and stop. It also retries after losing
connectivity, reloads during launch and checks two tabs after stop.
The EVM job repeats the browser journey over HTTPS with a temporary local CA
and tests simulator exit, redacted setup failure and rollback. It checks all
five slots after recovery.
It then runs the [Counter workload](production.md#test-your-own-project) with
two concurrent players and a 25-second lifetime using the tested runtime.

The packaging job runs tests/native_project.py with networking disabled.
It rejects an unsolved completion test on every engine, imports an edited
project, compares init previews with actual writes, verifies custom settings
and receipts and inspects the exported files. The three Wasm samples use
nested Cargo workspace members.
The final image and test client share an offline Docker network namespace.

Scheduled and tag builds benchmark 0, 1 and 5 instances. The measurement
container alone raises the Sui and Aptos cap. tests/measurements.py rejects
missing samples, skipped counts and totals that disagree with process data.
