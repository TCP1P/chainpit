# Production readiness

**Goal** — An organizer can install a tagged Chainpit release on a small
Linux host, deploy one Compose service per challenge, run a full event at
the advertised player cap and recover from failure using the documented steps.

**Status: open.** The [source candidate](acceptance.md) passed the sample
workflows and EVM recovery drill. Player permissions, event sizing and
registry checks remain open.
Repeat the checks on the candidate being shipped. A skipped check stays open.

## Exit criteria

- [x] **Author workflow.** From a clean machine, generate and import projects,
  customize funding, run tests and build a release. Reject an unsolved
  completion test. Keep private tests and development controls out of images.
- [x] **Player workflow.** On all ten offline engines, verify launch, restoration,
  signed completion, flag retrieval and expiry at desktop and phone widths.
  Verify two concurrent players have independent balances, progress and cleanup.
- [ ] **Player permissions.** For each deployed engine version, record the
  approved player operations and the evidence that the event deployment
  enforces them. Keep development and provisioning controls private.
  [Packaging and gameplay checks](security.md#simulator-assumptions) cover
  only part of this requirement.
- [ ] **Capacity.** Measure CPU, peak memory, disk, startup and cleanup at 0, 1
  and 5 players. With the event's actual contracts, sustain the configured cap
  for a full session lifetime, then refill all slots. Record p95 latency and
  failures. Require no unexpected errors, leaked processes or lost capacity.
- [x] **Operations (EVM sample).** Test the HTTPS ingress, readiness, redacted logs, graceful
  shutdown, failed deployment, simulator failure, service restart and rollback.
  Confirm a fresh player can finish after recovery. Warn operators that a
  service restart discards all sessions.
- [ ] **Distribution.** Verify CI, CLI and SDK versions, published checksums,
  installation from PyPI, versioned GHCR pulls and the offline build path.
  A dry run only verifies staging. Record unavailable registries separately.

## Reproduce

Start with [developer setup](development.md), [the engine matrix](testing.md)
and [deployment](deployment.md). For the short EVM drill, activate the matching
SDK environment with EVM and test extras. Put the candidate CLI and Foundry on
PATH and set `CHAINPIT_BASE` if using a local runtime.

```sh
python tests/rehearsal.py
python tests/rehearsal.py --soak 1800
```

The drill creates a temporary project, runs its release checks, then starts a
dedicated Compose service on loopback with two CPUs and 1 GiB. A temporary
Caddy proxy provides HTTPS. Its CA stays local to the test process.
The drill runs three groups of five players,
restarts with one active session, checks that the session ended and runs five
more players. It removes the test service, network and challenge image.

The optional Linux cgroup v2 soak holds all five slots for the specified
lifetime, reads each chain once per second, signs transactions halfway
through, checks expiry and refills every slot. It reports RPC p95, CPU time,
peak memory and writable layer size for the challenge container.
Run `just verify evm` for failed provisioning and rollback.

## Test your own project

Add a private `tests/workload.py` to a trusted project. The
[Counter example](challenges.md#import-a-foundry-counter) shows both callbacks.
Run from the Chainpit checkout with the project's CLI, simulator and Python
dependencies on PATH. Install `requests` in the driver environment.

```sh
python tests/rehearsal.py --project ../counter --cpus 2 --memory 1g --report event.json
```

- `probe(rpc, instance)` performs a representative read. `complete(rpc, instance)`
  signs and confirms the intended transaction. Both run synchronously in
  player threads, raise on failure and return None. The arguments are the
  HTTPS endpoint and the public launch response. Keep private data out of logs.
- The drill runs the project's release gate, then uses a disposable image,
  flag and Compose service. The project's Compose overrides stay unused.
  It uses the configured lifetime and player cap. Allow time for startup and
  confirmation before expiry. Choose limits the host can handle.
- The report records the image ID, startup and refill times, probe p95 and
  container counters at idle, one player, capacity and after expiry. It is
  created only after all players complete, expire and complete again on fresh
  instances. Use a new output filename for each run.
