"""Offline Aptos Move packages with a per-instance publisher address."""

import asyncio
import shutil
import subprocess
import tempfile
from pathlib import Path

from .context import Context, Receipt


async def publish(ctx: Context, address_name: str, package: str = ".") -> str:
    """Compile a self-contained Move project and publish it as the deployer."""
    from aptos_sdk.account import Account
    from aptos_sdk.package_publisher import PackagePublisher

    source = Path(package)
    sender = Account.load_key(ctx.deployer.key)
    with tempfile.TemporaryDirectory() as temp:
        # The same challenge can be launching for another player at the same time.
        work = Path(temp)
        shutil.copyfile(source / "Move.toml", work / "Move.toml")
        shutil.copytree(source / "sources", work / "sources")
        await asyncio.to_thread(
            subprocess.run,
            [
                "aptos",
                "move",
                "compile",
                "--save-metadata",
                "--skip-fetch-latest-git-deps",
                "--named-addresses",
                f"{address_name}={sender.address()}",
            ],
            cwd=work,
            stdout=subprocess.DEVNULL,
            check=True,
        )
        transactions = await PackagePublisher(ctx.client).publish_package_in_path(sender, temp)
        for tx in transactions:
            await ctx.client.wait_for_transaction(tx)
            ctx.record_receipt(Receipt("publish", str(tx), contract=str(sender.address())))
            ctx.log.info("Published Move package in %s", tx)
    return str(sender.address())
