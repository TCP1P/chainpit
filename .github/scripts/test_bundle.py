import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from bundle import bundle


class BundleTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in (
            "chainpit-1.2.3-linux-x64.tar.gz",
            "chainpit-1.2.3-windows-x64.tar.gz",
            "chainpit-1.2.3-macos-arm64.tar.gz",
            "chainpit-1.2.3-py3-none-any.whl",
            "chainpit-1.2.3-py3-none-manylinux_2_17_x86_64.whl",
            "chainpit-1.2.3-py3-none-win_amd64.whl",
            "chainpit-1.2.3-py3-none-macosx_11_0_arm64.whl",
            "chainpit-1.2.3.tar.gz",
            "chainpit-ton.tar.gz",
        ):
            (self.root / name).write_bytes(name.encode())

    def test_checksums(self):
        bundle(self.root, "1.2.3")
        rows = (self.root / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(rows), 10)
        for line in rows:
            digest, name = line.split("  ")
            data = (self.root / name).read_bytes()
            self.assertEqual(digest, hashlib.sha256(data).hexdigest())

    def test_installer_pins_the_three_native_wheels(self):
        bundle(self.root, "1.2.3")
        lines = (self.root / "evm.txt").read_text().splitlines()
        self.assertEqual(len(lines), 3)
        for line in lines:
            url, marker = line.split(" ; ")
            self.assertIn("/releases/download/v1.2.3/", url)
            name, digest = url.rsplit("/", 1)[1].split("#sha256=")
            self.assertNotIn("-any.whl", name)
            self.assertEqual(
                hashlib.sha256((self.root / name).read_bytes()).hexdigest(), digest
            )
            self.assertIn("platform_machine", marker)

    def test_wrong_version(self):
        with self.assertRaisesRegex(ValueError, "Missing downloads"):
            bundle(self.root, "1.2.4")

    def test_empty(self):
        (self.root / "chainpit-ton.tar.gz").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "nonempty"):
            bundle(self.root, "1.2.3")
