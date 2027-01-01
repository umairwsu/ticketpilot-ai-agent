import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CliTests(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / "cli.db")
            def cli(*args):
                return json.loads(subprocess.check_output(
                    [sys.executable, "-m", "guardrail_agent", "--db", db, *args], text=True))
            self.assertEqual(cli("seed")["seeded_or_existing"], 6)
            result = cli("triage", "T-103")
            self.assertEqual(cli("list")[2]["queue"], "general")
            self.assertEqual(cli("approve", result["proposal_id"])["status"], "approved")
            self.assertEqual(cli("list")[2]["queue"], "security")
            self.assertEqual(cli("audit", "T-103")[-1]["details"]["status"], "approved")

    def test_model_mode_requires_explicit_ack(self):
        with tempfile.TemporaryDirectory() as tmp:
            command = [sys.executable, "-m", "guardrail_agent", "--db", str(Path(tmp)/"cli.db")]
            subprocess.check_call(command + ["seed"], stdout=subprocess.DEVNULL)
            output = subprocess.run(command + ["triage", "T-101", "--mode", "openai"],
                                    capture_output=True, text=True)
            self.assertEqual(output.returncode, 2)
            self.assertIn("--send-synthetic-data", output.stderr)
