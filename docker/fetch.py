"""Fetch pinned simulator releases during the image build."""

import hashlib
import shutil
import sys
import tarfile
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

releases = {
    "sbf": (
        "anza-xyz/platform-tools/releases/download/v1.58/platform-tools-linux-x86_64.tar.bz2",
        "7b82eb420b5aebd1e5590db0ae25c523eca06724d4238ae02139690535636c37",
        "sbf",
    ),
    "scarb": (
        "software-mansion/scarb/releases/download/v2.12.2/scarb-v2.12.2-x86_64-unknown-linux-gnu.tar.gz",
        "de71c82f95e5b16a8bba87432235f90e920502293fb42f0ca084be975e20e750",
        "scarb",
    ),
    "near": (
        "https://s3-us-west-1.amazonaws.com/build.nearprotocol.com/nearcore/Linux-x86_64/2.10.0/near-sandbox.tar.gz",
        "bf8bf2bdbed9cf4222cf459a4075b53f81d5448ae0f841879bee60fc9d44eff1",
        "near-sandbox",
    ),
    "polkadot": (
        "paritytech/substrate-contracts-node/releases/download/v0.42.0/substrate-contracts-node-linux.tar.gz",
        "a631b4e83dd05e4beaccbd770be709ac41914183d443116c2e4d244161590265",
        "substrate-contracts-node",
    ),
    "aptos": (
        "aptos-labs/aptos-core/releases/download/aptos-cli-v9.6.0/aptos-cli-9.6.0-Ubuntu-22.04-x86_64.zip",
        "f8494d72e3e537479143e70251363f69e8364ac2a9cd3b92d636c928482f29ba",
        "aptos",
    ),
    "sui": (
        "MystenLabs/sui/releases/download/mainnet-v1.58.3/sui-mainnet-v1.58.3-ubuntu-x86_64.tgz",
        "1737b155a69a07c4aa8337333f18b388569fdb1548e4ebdcfa2b8b75c93400f0",
        "sui",
    ),
    "starknet": (
        "starknet-io/starknet-devnet/releases/download/v0.12.0/starknet-devnet-x86_64-unknown-linux-musl.tar.gz",
        "84ce36b0d19606fa2cfa8f2eb140ef25048c6c86e7e182ffa0a3ebe8e52099c5",
        "starknet-devnet",
    ),
    "solana": (
        "solana-foundation/surfpool/releases/download/v1.10.0/surfpool-linux-x64.tar.gz",
        "7176fc4aef3dc5bc04890fb1a1e97521f02a4057e237bfd450c348c632b10d8e",
        "surfpool",
    ),
}
url, digest, name = releases[sys.argv[1]]
archive = Path("engine.tar.gz")
urlretrieve(url if url.startswith("https:") else "https://github.com/" + url, archive)
with archive.open("rb") as stream:
    if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
        raise ValueError(f"Checksum mismatch for {name}")
dest = Path("bin-out") / name
dest.parent.mkdir(exist_ok=True)
if name == "aptos":
    with zipfile.ZipFile(archive) as z:
        dest.write_bytes(z.read("aptos"))
    dest.chmod(0o755)
    sys.exit(0)
with tarfile.open(archive) as tar:
    if name == "sbf":
        tar.extractall("/tools/opt/sbf", filter="data")
        sys.exit(0)
    item = next(m for m in tar if m.isfile() and Path(m.name).name == name)
    with dest.open("wb") as output:
        shutil.copyfileobj(tar.extractfile(item), output)
dest.chmod(0o755)
