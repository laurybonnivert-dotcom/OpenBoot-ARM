"""Explicit network check only. Never fetch, change pins or run external code."""
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess as sp
import sys


def check(item):
    repo, expected = item
    url = f'https://github.com/{repo}.git'
    try:
        lines = sp.check_output(['git', 'ls-remote', url, *expected], text=True,
                                env=dict(os.environ, GIT_TERMINAL_PROMPT='0'), timeout=45)
    except (OSError, sp.SubprocessError) as error:
        return 2, [f'{repo} indisponible ({error})']
    observed = {ref: sha for sha, ref in map(str.split, lines.splitlines())}
    report = []
    code = 0
    for ref, sha in expected.items():
        remote = observed.get(ref)
        if remote == sha:
            report.append(f'{repo} {ref} stable {sha[:12]}')
        else:
            code = 1
            report.append(f'{repo} {ref} à examiner {sha} -> {remote or "absente"}')
    return code, report


def main():
    refs = {}
    for line in Path('audit/upstream-refs.txt').read_text().splitlines():
        repo, ref, sha = line.split()
        if not (re.fullmatch(r'[\w-]+/[\w.-]+', repo) and
                re.fullmatch(r'HEAD|refs/heads/[\w./-]+', ref) and
                re.fullmatch('[a-f0-9]{40}', sha)) or ref in refs.get(repo, {}):
            raise ValueError(line)
        refs.setdefault(repo, {})[ref] = sha
    if not refs:
        raise ValueError('liste de références vide')
    status = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for code, report in pool.map(check, refs.items()):
            print(*report, sep='\n')
            status = max(status, code)
    return status


if __name__ == '__main__':
    sys.exit(main())
