"""Read-only, offline verification of a windows-on-m1 Git checkout."""
from pathlib import Path
import subprocess
import sys

PINS = {
    "m1n1_windows": ("m1n1_windows", "57541fa9930776f68beefdf5470b7ac2a25faf73"),
    "mu": ("apple_silicon_platforms_mu", "4ffc47444fce1f6bdc31f5082278b5d023a537ef"),
}


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args], text=True, stderr=subprocess.STDOUT
    ).strip()


def check(root):
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root.resolve():
        raise ValueError("Le dossier doit être la racine du dépôt windows-on-m1")
    commit = git(root, "rev-parse", "HEAD")
    print("HEAD", commit)
    links = {}
    for entry in git(root, "ls-tree", "-r", commit).splitlines():
        meta, name = entry.split("\t", 1)
        mode, kind, oid = meta.split()
        if (mode, kind) == ("160000", "commit"):
            links[name] = oid
    if set(links) != set(PINS):
        raise ValueError(f"Sous-modules inattendus ou manquants {links}")
    for path, (repo, expected) in PINS.items():
        def values(field):
            return git(root, "config", "--blob", commit + ":.gitmodules",
                       "--get-all", f"submodule.{path}.{field}")
        print(path, links[path])
        if (values("path") != path or
                values("url") != f"https://github.com/paulsmir/{repo}.git" or
                links[path] != expected):
            raise ValueError(f"Révision ou origine différente pour {path}, réexaminer")
    print("Gitlinks et URL conformes au relevé du 21 décembre 2026")


if __name__ == "__main__":
    try:
        check(Path(sys.argv[1]) if len(sys.argv) == 2 else
              Path(__file__).resolve().parents[1] / "upstream/windows-on-m1")
    except (ValueError, subprocess.CalledProcessError) as error:
        sys.exit(error.output if isinstance(error, subprocess.CalledProcessError) else str(error))
