import os
import unittest
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from auto_release import MANIFESTS, git, prepare


class AutoReleaseTests(unittest.TestCase):
    def setUp(self):
        # A real, isolated history also exercises runners without a global Git identity.
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.enterContext(patch.dict(os.environ, env, clear=True))
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        git("init", "-b", "main")
        git("config", "user.name", "Test")
        git("config", "user.email", "test@example.org")
        git("config", "commit.gpgsign", "false")
        self.manifests("2.0.9")
        self.base = self.commit()
        git("tag", "v2.0.9")

    def manifests(self, version):
        for name, section in zip(MANIFESTS, ("[package]", "[[package]]", "[project]")):
            path = Path(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'{section}\nname = "chainpit"\nversion = "{version}"\n')
        with Path("Cargo.lock").open("a") as f:
            f.write('[[package]]\nname = "other"\nversion = "2.0.9"\n')

    def commit(self):
        git("add", ".")
        git("commit", "-m", "change")
        git("update-ref", "refs/remotes/origin/main", "HEAD")
        return git("rev-parse", "HEAD")

    def change(self, name="web/app.js"):
        path = Path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("changed")
        return self.commit()

    def test_patch_updates_only_chainpit(self):
        git("tag", "v2.0.8")
        git("tag", "v3.0.0-rc1")
        self.change()
        self.assertEqual(prepare(self.base), "v2.0.10")
        for name in MANIFESTS:
            self.assertIn('version = "2.0.10"', Path(name).read_text())
        self.assertIn('version = "2.0.9"', Path("Cargo.lock").read_text())

    def test_explicit_minor_is_preserved(self):
        self.manifests("2.1.0")
        self.commit()
        self.assertEqual(prepare(self.base), "v2.1.0")
        self.assertFalse(git("diff"))

    def test_maintenance_push(self):
        for name in (
            "docs/guide.md",
            "python/tests/test.py",
            ".github/workflows/ci.yml",
        ):
            self.change(name)
        self.assertIsNone(prepare(self.base))

    def test_workflow_repair_preserves_pending_minor(self):
        self.manifests("2.1.0")
        pending = self.commit()
        docs = self.change("docs/guide.md")
        self.assertIsNone(prepare(pending))
        self.change(".github/workflows/distribution.yml")
        self.assertEqual(prepare(docs), "v2.1.0")
        self.assertFalse(git("diff"))

    def test_rerun_and_superseded_head(self):
        sha = self.change()
        git("update-ref", "refs/remotes/origin/main", self.base)
        self.assertIsNone(prepare(self.base))
        git("update-ref", "refs/remotes/origin/main", sha)
        git("tag", "v2.0.10")
        with self.assertRaisesRegex(ValueError, "behind"):
            prepare(self.base)

    def test_already_tagged(self):
        self.manifests("2.1.0")
        self.commit()
        git("tag", "v2.1.0")
        self.assertIsNone(prepare(self.base))
