"""Trois dépôts artificiels sous build, sans réseau."""
from pathlib import Path
import tempfile
import unittest
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]


class CompareTest(unittest.TestCase):
    def test_compare(self):
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as root:
            repos = []
            for name in ("asahi", "nt", "paul"):
                repo = Path(root) / name
                repos.append(repo)
                (repo / "src").mkdir(parents=True)
                (repo / "src/soc.h").write_text("T6040\n")
                (repo / "src/aic.c").write_text(name)
                for args in [["init", "-q"], ["add", "src"], [
                        "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                        "commit", "-qm", "Fixture"]]:
                    subprocess.run(["git", "-C", repo, *args], check=True)
                (repo / "src/soc.h").write_text("uncommitted")
            report = json.loads(subprocess.check_output(
                [sys.executable, "-B", ROOT / "scripts/compare_m1n1.py", *repos]))
            self.assertEqual(len(report["differences"]), 3)
            for pair in report["differences"].values():
                self.assertEqual(pair["src/aic.c"], "différent")
                self.assertEqual(pair["src/soc.h"], "identique")
                self.assertEqual(pair["src/smp.c"], "incomplet")
            self.assertEqual(report["reports"]["asahi"]["files"]["src/soc.h"]["evidence"],
                             {"1": "T6040"})


if __name__ == "__main__":
    unittest.main()
