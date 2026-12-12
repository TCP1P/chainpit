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
        self.assertEqual(len(rows), 9)
        for line in rows:
            digest, name = line.split("  ")
            self.assertEqual(digest, hashlib.sha256(name.encode()).hexdigest())

    def test_wrong_version(self):
        with self.assertRaisesRegex(ValueError, "Missing downloads"):
            bundle(self.root, "1.2.4")

    def test_empty(self):
        (self.root / "chainpit-ton.tar.gz").write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "nonempty"):
            bundle(self.root, "1.2.3")
