"""Offline Git fixtures for check_windows.py. Run with python3 -B audit/test_windows.py."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from check_windows import PINS, check, git


class Gitlinks(unittest.TestCase):
    def setUp(self):
        cache = Path(__file__).resolve().parents[1] / "cache"
        cache.mkdir(exist_ok=True)
        tmp = TemporaryDirectory(dir=cache)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        git(self.root, "init", "-q")
        self.modules = self.root / ".gitmodules"
        self.modules.write_text("".join(
            f'[submodule "{k}"]\npath = {k}\nurl = https://github.com/paulsmir/{v}.git\n'
            for k, (v, s) in PINS.items()))
        for k, (v, s) in PINS.items():
            git(self.root, "update-index", "--add", "--cacheinfo", f"160000,{s},{k}")

    def commit(self):
        git(self.root, "add", ".gitmodules")
        git(self.root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "commit", "-m", "test")

    def test_valid(self):
        self.commit()
        check(self.root)

    def test_origin(self):
        self.modules.write_text(self.modules.read_text().replace("paulsmir", "other"))
        self.commit()
        with self.assertRaises(ValueError):
            check(self.root)

    def test_revision(self):
        git(self.root, "update-index", "--cacheinfo", "160000," + "1" * 40 + ",mu")
        self.commit()
        with self.assertRaises(ValueError):
            check(self.root)


if __name__ == "__main__":
    unittest.main()
