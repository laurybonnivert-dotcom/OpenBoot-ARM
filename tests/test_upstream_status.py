"""Simulate GitHub responses without requiring a network connection."""
import runpy
import subprocess as sp
import unittest
from unittest.mock import patch

check = runpy.run_path('scripts/upstream-status.py')['check']
BRANCH = 'refs/heads/feature'
ITEM = ('example/project', {'HEAD': 'a'*40, BRANCH: 'b'*40})


class RemoteRefs(unittest.TestCase):
    @patch('subprocess.check_output')
    def test_exact_refs(self, git):
        git.return_value = f'{"b"*40}\t{BRANCH}\n{"a"*40}\tHEAD\n'
        code, report = check(ITEM)
        self.assertEqual((code, len(report)), (0, 2))
        self.assertEqual(git.call_args.args[0], ['git', 'ls-remote',
                         'https://github.com/example/project.git', 'HEAD', BRANCH])

    @patch('subprocess.check_output')
    def test_changed_and_missing(self, git):
        git.return_value = 'c'*40 + '\tHEAD\n'
        code, report = check(ITEM)
        self.assertEqual(code, 1)
        self.assertIn('c'*40, report[0])
        self.assertIn('absente', report[1])

    @patch('subprocess.check_output', side_effect=sp.TimeoutExpired('git', 45))
    def test_network_failure(self, git):
        self.assertEqual(check(ITEM)[0], 2)


if __name__ == '__main__':
    unittest.main()
