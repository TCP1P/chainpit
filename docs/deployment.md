# Deploy one challenge

Install Docker with Compose and the [author tools](chains.md) for your chain.
`chainpit build` uses the GHCR runtime matching your CLI version. For example,
Chainpit 2.0.0 on Ethereum requests `ghcr.io/tcp1p/chainpit-evm:2.0.0`.
If the package is unavailable or you need an offline base, build a local
runtime in the Chainpit checkout. Replace evm with your chain in both commands.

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
| evm | 10.2 | 31.8 | 111.9 | 0.0 | 0.3 | 1210 | 12 | 316 |
| bitcoin | 9.8 | 69.0 | 299.3 | 2.0 | 86.2 | 2998 | 34 | 201 |
| solana | 10.1 | 102.9 | 426.7 | 2.0 | 0.3 | 1923 | 38 | 394 |
| near | 10.0 | 134.8 | 644.2 | 108.3 | 30.5 | 12224 | 176 | 303 |
| cosmos | 10.0 | 169.1 | 870.2 | 64.4 | 18.2 | 11891 | 77 | 413 |
| ton | 9.9 | 184.1 | 828.4 | 3.5 | 0.3 | 3184 | 56 | 392 |
| starknet | 9.8 | 201.7 | 959.8 | 0.0 | 0.3 | 8395 | 78 | 445 |
| polkadot | 10.0 | 194.9 | 758.9 | 1.0 | 9.6 | 7769 | 66 | 527 |
| sui | 9.9 | 412.4 | 2106.6 | 74.2 | 38.8 | 3332 | 174 | 439 |
| aptos | 9.8 | 981.0 | 5425.5 | 141.2 | 97.5 | 22944 | 568 | 471 |

All engines ran on Linux x64 in Docker Desktop with two CPUs and 3 GiB,
raised to 9 GiB for Aptos. Image sizes come from Docker's local size
for each packaged challenge.
The test raised the Sui and Aptos caps temporarily. Both still default to one.

These samples use the same source snapshot on a shared host. CPU and disk can round to zero
during idle periods. Allow room for compilation, startup peaks, concurrent
deployment and chain growth. Discard CPU readings from older Linux reports
without cpu_sample_ms. Those reports used an incomplete process refresh.
