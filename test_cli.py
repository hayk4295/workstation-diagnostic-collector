import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from diagnostics import query_service

ROOT = Path(__file__).resolve().parent


def run(*args):
    return subprocess.run([sys.executable, str(ROOT / "diagnostics.py"), *map(str, args)],
                          capture_output=True, text=True, timeout=7)


class CliTests(unittest.TestCase):
    def test_real_base_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = run("--disk-path", tmp)
            self.assertEqual(r.returncode, 0, r.stderr)
            report = json.loads(r.stdout)
            self.assertGreater(report["filesystem"]["total_bytes"], 0)
            self.assertGreaterEqual(report["filesystem"]["free_percent"], 0)
            self.assertEqual(report["selected_services"], [])
            self.assertNotIn(tmp, r.stdout)

    def test_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "report.json"
            self.assertEqual(run("--output", file).returncode, 0)
            before = file.read_bytes()
            self.assertEqual(run("--output", file).returncode, 2)
            self.assertEqual(file.read_bytes(), before)

    def test_rejects_wildcard_and_invalid_path(self):
        self.assertEqual(run("--service", "*").returncode, 2)
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(run("--disk-path", Path(tmp) / "missing").returncode, 2)

    @patch("diagnostics.subprocess.run")
    def test_service_command_and_normalization(self, mock):
        mock.return_value = subprocess.CompletedProcess([], 0, b"LoadState=loaded\nActiveState=active\n")
        self.assertEqual(query_service("example", "linux")["status"], "active")
        self.assertEqual(mock.call_args.args[0][-2:], ["--", "example.service"])
        mock.return_value = subprocess.CompletedProcess([], 0, b"Running\r\n")
        self.assertEqual(query_service("Spooler", "win32")["status"], "running")
        self.assertIn("Get-Service -Name 'Spooler'", mock.call_args.args[0][-1])

    @patch("diagnostics.subprocess.run", side_effect=subprocess.TimeoutExpired("example", 3))
    def test_service_timeout_reported(self, _mock):
        self.assertEqual(query_service("example", "linux")["status"], "timed_out")
