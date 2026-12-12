# Deploy one challenge

Install Docker with Compose and the [author tools](chains.md) for your chain.
Until the versioned GHCR images are published, build a local runtime in the
Chainpit checkout. Replace evm with your chain in both commands.

```sh
docker build -f docker/Dockerfile --build-arg CHAIN=evm -t chainpit-base:evm .
export CHAINPIT_BASE=chainpit-base:evm
```

In the generated project, set FLAG through the event host's environment.
Use a disposable value for local testing. Bind to localhost behind an HTTPS
proxy and forward the full path. The browser needs HTTPS or localhost.

```sh
chainpit build --release
export PORT=127.0.0.1:8080
docker compose up -d
curl -fsS http://127.0.0.1:8080/health
docker compose logs --tail 50
docker compose down
```

The release gate compiles and checks the project and runs the full suite,
including the author's completion test. Use `--export bundle` with a fresh
directory to build the Docker context on a host without Docker. Build that
context under the image name in compose.yaml on the deployment host.
Restarting the service ends all sessions. Keep a single replica per challenge.

## Sizing

Run `chainpit bench --json` on the event host. It starts 0, 1 and 5
instances in separate runs, one simulator at a time, then samples the
launcher and live simulators for two seconds. Counts above capacity are skipped.

[Local measurements](benchmarks.json) from 2026-12-12 use development
launchers with no player traffic. RSS and temporary disk sizes are in MiB.
CPU is the total over five active instances, with 100% per logical core.
Startup is for one instance and cleanup for five, both in milliseconds.

| Chain | Idle RSS | 1 RSS | 5 RSS | CPU % | 5 disk | Start | Cleanup | Image MiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| evm | 14.9 | 36.0 | 107.4 | 0.8 | 0.3 | 12104 | 249 | 316 |
| bitcoin | 9.9 | 69.2 | 299.6 | 1.5 | 86.2 | 3358 | 70 | 201 |
| solana | 9.9 | 103.3 | 428.4 | 1.5 | 0.3 | 2231 | 43 | 394 |
| near | 9.2 | 134.4 | 642.9 | 87.1 | 27.2 | 6871 | 162 | 303 |
| cosmos | 9.0 | 163.3 | 906.1 | 130.1 | 19.3 | 11509 | 135 | 412 |
| ton | 9.9 | 184.0 | 835.9 | 2.0 | 0.2 | 1687 | 69 | 392 |
| starknet | 9.8 | 201.8 | 960.7 | 0.5 | 0.2 | 11231 | 79 | 445 |
| polkadot | 9.9 | 219.6 | 732.2 | 8.3 | 9.6 | 10792 | 59 | 527 |
| sui | 9.8 | 411.9 | 2058.1 | 65.5 | 33.1 | 2737 | 176 | 439 |
| aptos | 9.2 | 955.4 | 5564.4 | 137.2 | 99.7 | 40071 | 1084 | 471 |

EVM ran on Windows x64. Docker Desktop ran the other engines with two CPUs
and 3 GiB, raised to 9 GiB for Aptos. Image sizes come from Docker's
local size for each packaged challenge. The Aptos size was measured
separately after the resource run.
The test raised the Sui and Aptos caps temporarily. Both still default to one.

These samples span development builds on a shared host. CPU and disk can round to zero
during idle periods. Allow room for compilation, startup peaks, concurrent
deployment and chain growth. Discard CPU readings from older Linux reports
without cpu_sample_ms. Those reports used an incomplete process refresh.
