"""Rapport JSON sur trois HEAD locaux, sans récupération ni extraction de fichiers."""
import argparse
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import subprocess

FILES = ["src/" + f for f in "soc.h midr.h chickens.c smp.c pcie.c aic.c".split()]
TOKENS = re.compile(r"604[01x]|8103|brava|M4(?:_|\b)|H16S", re.I)


def git(repo, *args):
    return subprocess.check_output(
        ["git", "-C", str(repo), *args],
        env=dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    )


def inspect(repo):
    if Path(git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve() != repo.resolve():
        raise ValueError(f"{repo} doit être la racine d’un clone")
    rev = git(repo, "rev-parse", "HEAD").decode().strip()
    tree = git(repo, "ls-tree", "-r", rev).decode().splitlines()
    paths = {r.split("\t", 1)[1] for r in tree}
    result = {
        "commit": rev,
        "shallow": git(repo, "rev-parse", "--is-shallow-repository").strip() == b"true",
        "branches": git(repo, "branch", "-a", "--format=%(refname) %(objectname)").decode().splitlines(),
        "submodules": [r for r in tree if r.startswith("160000 ")],
        "history": git(repo, "log", "-12", "--format=%H %cs %s", rev, "--", *FILES).decode().splitlines(),
        "files": {},
    }
    for path in FILES + ["LICENSE", "LICENSE.MIT", ".gitmodules", "Makefile"]:
        if path not in paths:
            result["files"][path] = None
            continue
        data = git(repo, "cat-file", "blob", f"{rev}:{path}")
        lines = data.decode(errors="replace").splitlines()
        result["files"][path] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "evidence": {n: line.strip() for n, line in enumerate(lines, 1)
                         if TOKENS.search(line) or path == ".gitmodules"
                         or (path.startswith("LICENSE") and n <= 8)},
        }
    return result


def compare(repos):
    reports = {name: inspect(path) for name, path in repos.items()}
    differences = {}
    for a, b in itertools.combinations(reports, 2):
        left, right = reports[a]["files"], reports[b]["files"]
        differences[f"{a}/{b}"] = {
            p: "incomplet" if left[p] is None or right[p] is None else
            ("identique" if left[p] == right[p] else "différent") for p in left
        }
    return {"reports": reports, "differences": differences}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("asahi", "nt", "paulsmir"):
        parser.add_argument(name, type=Path)
    print(json.dumps(compare(vars(parser.parse_args())), indent=2, ensure_ascii=False))
