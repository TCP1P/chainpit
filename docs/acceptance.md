# Chainpit acceptance

The [production readiness goal](production.md) remains open. EVM is the primary
target. Other adapters are [experimental](chains.md).

All 16 [candidate jobs at 93f0833](https://github.com/TCP1P/chainpit/actions/runs/49058758553)
passed, including all ten engine integrations, Counter and three platform builds.
The platform wheels matched the archived binaries. All nine bundle files
matched their checksums. This run predates the watch cancellation change.

All 16 [CI jobs for 2.0.0](https://github.com/TCP1P/chainpit/actions/runs/48975104048)
passed. The [release run](https://github.com/TCP1P/chainpit/actions/runs/48975104035)
verified all ten practice challenges and published the GitHub downloads.
The [GHCR run](https://github.com/TCP1P/chainpit/actions/runs/49056815077)
published all ten saved 2.0.0 images and verified the pulled IDs against
the release on December 13. Package visibility was unchanged. These images
predate the black player UI. PyPI rejected the upload because no matching
Trusted Publisher was registered.

The [quick start](../README.md#quick-start) installed 2.0.0 from GitHub on
Windows and Linux x64. The macOS arm64 download matched the released wheel.
Locally archived runtimes for all ten chains matched both the Actions ZIP
digests and the published Docker IDs. Each loaded with the expected SDK and
simulator executable. Offline CPython 3.13 installs passed on Windows and Linux.
With Foundry and Solidity cached, Linux exported the EVM sample without network
access. Five players completed it through Compose with image pulls disabled.
The Windows 2.0.0 CLI passed the [Web3 payment example](challenges.md#fund-accounts-and-send-transactions)
and exported the EVM Dockerfile with its [GHCR digest](install/images-2.0.0.txt).
Anonymous GHCR pulls and PyPI installation remain open.

| Plan | Evidence | Scope |
|---|---|---|
| 1–2 · Authoring | Ten generated projects and ten edited imports passed init, release and Compose. Native Forge Counter retained its tests and passed two-player Compose. | Preview additions with `init --dry-run`. Multiple cdylibs need explicit build settings. |
| 3 · Configuration | Schema, exact allocations, custom builds, ordered hooks, nested settings and verifier tests | Offline engine fixtures cover Anvil and Surfpool. See [configuration](configuration.md). |
| 4 · SDK | Native balances, signed deployments or payments and async verification. Windows EVM wheel tests passed on Python 3.11–3.13. | [SDK](sdk.md) lists native clients and RPC fallbacks. |
| 5–6 · CLI | All 16 commands expose global flags. Tests cover config discovery, a failed constructor, decoded custom revert, retained shell and receipts, reset and watch recovery. | Decode requires a matching ABI and revert data. |
| 7 · Testing | All ten engines rejected release with a test that left the instance unsolved. | Automining Anvil restores snapshots. Other modes start fresh nodes. |
| 8 · Engines | Nine offline deployments and one Bitcoin payment with a required memo | Non-EVM adapters remain [experimental](chains.md). |
| 9 · Player | All ten passed Chromium connection, restoration, signed completion, flag, stop, capacity, retry and expiry at desktop and phone widths. EVM also passed two-tab cleanup. | Verify event-specific objectives and completion conditions separately. |
| 9 · Isolation | Ten two-player runs covered independent state, stop, replacement and expiry. Five concurrent EVM players completed through one Compose service. | Repeat under the event's expected traffic. |
| 10 · Resources | [Local measurements](deployment.md) cover all ten engines at 0/1/5, process CPU, memory, temporary disk, startup, cleanup and image size. | Size the event host with its actual contracts. |
| 11 · Maintenance | Windows just ci and hosted Linux validation passed. A clean copy passed setup and the EVM template. | See [development](development.md) for reproduction. |
| 12–14 · Delivery | [2.0.0 binaries and wheels](https://github.com/TCP1P/chainpit/releases/tag/v2.0.0) passed installation on Windows x64, Linux x64 and macOS arm64. Each wheel installed the exact CLI from its archive. | Authenticated GHCR pulls passed. [PyPI setup](release.md) pending. |

The [benchmark snapshot](benchmarks.json) matches commit `84fe330` after
normalizing Windows line endings in tests/lifecycle.py. Bitcoin timed out
during one fixture startup and passed a full rerun with unchanged settings.

## EVM authoring and player UI · 2026-12-13

A Windows CLI exported a context that built offline with its matching
Linux runtime. Docker rejected the tagged 2.0.0 runtime, a different chain
and an altered source hash. The Windows wheel installed its exact CLI and
generated all ten projects.

One Compose browser stop left an Anvil process running. The next five-player
run hit capacity. Thirty repetitions of the original sequence at `93f0833`
each ended with zero Anvil processes and five successful player launches.
The cause remains unconfirmed. The matrix now checks the process list.

Separately, Stop during a watch rebuild used to leave the replacement active.
On Windows, the local cancellation test stopped both instances, launched
a fresh one and removed both temporary directories on mid-build shutdown.
The fix passed `just ci`, all ten production feature checks and the offline
EVM matrix (input hash `f6360a915074`). Five players used 110 MiB of resident
memory in total. Cleanup took 10 ms.

The source build passed `just ci` and the offline EVM matrix with benchmarks
(input hash `7c3e9fe7a572`). Anvil confirmed deployer and Alice payments,
contract deposit, player balance and gas costs. Async author tests checked
the verifier before and after completion. The Compose image was 316 MiB.
Idle RSS at 0, 1 and 5 players was 10.5, 31.7 and 109.9 MiB. All five slots
recovered after simulator exit and the rollback drill passed. The imported
Counter served 36 HTTPS reads with zero failures and refilled both slots.

The black player passed Chromium layout checks at 320×568, 375×812,
768×1024, 844×390, 1280×720 and 1600×900 with sample data.
With a light system preference, the local EVM browser suite passed at
1280×720 and 375×812. It covered all four copy formats, one-copy key
consent, clipboard denial, completion, restart and stop. Offline retry,
launch restoration and cleanup across two tabs also passed.

## EVM restart rehearsal · 2026-12-12

The 2.0.0 Windows x64 wheel and its verified Linux x64 runtime from
[release run 48975104035](https://github.com/TCP1P/chainpit/actions/runs/48975104035)
passed `python tests/rehearsal.py` on Docker Desktop. All 20 players completed
in groups of five. Group startup took 1.33–1.63 s. Restart ended a separate
active session and the next five launches all succeeded.

The source build passed a separate HTTPS drill with a temporary Caddy CA.
The service detected a stopped Anvil process and released its slot. A broken
deployment hook failed before player access. Logs identified the stage and
omitted the hook's private error. Restoring the original service configuration
on the same image brought back all five slots. Both groups of five completed.
The [documented rollback](deployment.md#roll-back-a-local-build) also restored
the original image ID and objective after a second build. Five players finished.

## Full-session EVM rehearsals · 2026-12-12–13

All three builds ran the generated practice challenge on Docker Desktop with a
two-CPU, 1 GiB limit each. Five players held their slots for 30 minutes,
read the chain ID over HTTPS about once per second and signed transactions
halfway through. All retrieved the flag. After expiry no Anvil processes
remained and five new players completed on each build.

| Build | Reads | Failures | p95 | Refill |
|---|---:|---:|---:|---:|
| 2.0.0 | 8,880 | 0 | 15.8 ms | 3.59 s |
| e1e7e02 | 8,870 | 0 | 18.3 ms | 3.66 s |
| 93f0833 | 8,735 | 0 | 36.0 ms | 4.09 s |

The `93f0833` container used 13.8 CPU seconds from launch through expiry.
Memory peaked at 258 MiB and fell to 13 MiB. The writable layer returned
from 80 to 20 KiB. [Image IDs and counters](rehearsal.json) exclude the proxy
and clients. Repeat with the event's actual contracts and traffic before sizing.

The [project rehearsal](production.md#test-your-own-project) also passed
locally with the imported Counter, two slots and a 25-second lifetime.
All 36 block reads passed, both initial players completed and both slots
refilled. An unfinished workload failed without creating a report or changing
author files. Custom event workloads still require testing on the event host.
