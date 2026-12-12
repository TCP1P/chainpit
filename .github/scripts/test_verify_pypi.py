import hashlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from verify_pypi import verify


class TestPublication(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.entries = []
        for extension in (
            ".tar.gz",
            "-py3-none-any.whl",
            "-py3-none-win_amd64.whl",
            "-py3-none-manylinux_2_17_x86_64.whl",
            "-py3-none-macosx_11_0_arm64.whl",
        ):
            name = "chainpit-2.0.0" + extension
            data = name.encode()
            (self.root / name).write_bytes(data)
            self.entries.append(
                {
                    "filename": name,
                    "digests": {"sha256": hashlib.sha256(data).hexdigest()},
                    "yanked": False,
                }
            )

    def check_files(self):
        def fetch(url, timeout):
            self.assertEqual(url, "https://pypi.org/pypi/chainpit/2.0.0/json")
            return io.StringIO(json.dumps({"urls": self.entries}))

        verify("2.0.0", self.root, fetch=fetch, pause=lambda _: None)

    def test_exact_files(self):
        self.check_files()

    def test_replaced_wheel(self):
        self.entries[1]["digests"]["sha256"] = "different"
        with self.assertRaises(ValueError):
            self.check_files()

    def test_missing_source(self):
        self.entries.pop(0)
        with self.assertRaises(TimeoutError):
            self.check_files()

    def test_missing_cli(self):
        self.entries.pop()
        with self.assertRaises(TimeoutError):
            self.check_files()

    def test_yanked_source(self):
        self.entries[0]["yanked"] = True
        with self.assertRaises(TimeoutError):
            self.check_files()
