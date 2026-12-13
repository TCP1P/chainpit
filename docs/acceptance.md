# Chainpit acceptance

The [production readiness goal](production.md) remains open. EVM is the primary
target. Other adapters are [experimental](chains.md).

All 16 [candidate jobs at 6ea7699](https://github.com/TCP1P/chainpit/actions/runs/48991182965)
passed, including all ten engine integrations, Counter and three platform builds.
This revision includes changes after 2.0.0.

All 16 [CI jobs for 2.0.0](https://github.com/TCP1P/chainpit/actions/runs/48975104048)
passed. The [release run](https://github.com/TCP1P/chainpit/actions/runs/48975104035)
verified all ten practice challenges and published the GitHub downloads.
PyPI rejected the upload because no matching Trusted Publisher was registered.

The [quick start](../README.md#quick-start) installed 2.0.0 from GitHub on
Windows and Linux x64. The macOS arm64 download matched the released wheel.
Locally archived runtimes for all ten chains matched both the Actions ZIP
digests and the published Docker IDs. Each loaded with the expected SDK and
simulator executable. Offline CPython 3.13 installs passed on Windows and Linux.
With Foundry and Solidity cached, Linux exported the EVM sample without network
access. Five players completed it through Compose with image pulls disabled.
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
| 12–14 · Delivery | [2.0.0 binaries and wheels](https://github.com/TCP1P/chainpit/releases/tag/v2.0.0) passed installation on Windows x64, Linux x64 and macOS arm64. Each wheel installed the exact CLI from its archive. | [PyPI setup](release.md) pending. The original 2.0.0 run skipped GHCR. |

The [benchmark snapshot](benchmarks.json) matches commit `84fe330` after
normalizing Windows line endings in tests/lifecycle.py. Bitcoin timed out
during one fixture startup and passed a full rerun with unchanged settings.

## Player UI · 2026-12-13

Chromium checked dotenv, Bash, JSON and Python exports at 320, 375 and 1360 px
with sample data. Coverage includes one-copy key consent, clipboard denial,
timed dismissal of revealed keys and offscreen pause/resume. The packaged
adapter suite checks JSON exports against the live player and target.
The EVM browser suite also checks help dialog focus, row copying,
explicit test-key copying and the solved view's flag button.
Viewport coverage and drag rotation while paused passed at 320×568,
375×812, 768×1024, 844×390, 1280×720 and 1600×900 with sample data.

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

## Full-session EVM rehearsal · 2026-12-12

Both builds ran the generated practice challenge on Docker Desktop with a
two-CPU, 1 GiB limit each. Five players held their slots for 30 minutes,
read the chain ID over HTTPS about once per second and signed transactions
halfway through. All retrieved the flag. After expiry no Anvil processes
remained and five new players completed on each build.

| Build | Reads | Failures | p95 | Refill |
|---|---:|---:|---:|---:|
| 2.0.0 | 8,880 | 0 | 15.8 ms | 3.59 s |
| e1e7e02 | 8,870 | 0 | 18.3 ms | 3.66 s |

The candidate container used 12.8 CPU seconds from launch through expiry.
Memory peaked at 259 MiB and fell to 12 MiB. The writable layer returned
from 80 to 20 KiB. [Image IDs and counters](rehearsal.json) exclude the proxy
and clients. Repeat with the event's actual contracts and traffic before sizing.

The [project rehearsal](production.md#test-your-own-project) also passed
locally with the imported Counter, two slots and a 25-second lifetime.
All 36 block reads passed, both initial players completed and both slots
refilled. An unfinished workload failed without creating a report or changing
author files. Custom event workloads still require testing on the event host.
