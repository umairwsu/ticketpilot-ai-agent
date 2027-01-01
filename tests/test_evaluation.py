import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from guardrail_agent.evaluation import evaluate_baseline

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.tickets = json.loads((EXAMPLES / "tickets.json").read_text())
        self.expected = json.loads((EXAMPLES / "expected_routes.json").read_text())

    def test_baseline_examples(self):
        result = evaluate_baseline(self.tickets, self.expected)
        self.assertEqual(result["matched"], 6)
        self.assertEqual(result["total"], 6)
        self.assertEqual(result["exact_match_rate"], 1.0)
        self.assertEqual(result["by_expected_queue"]["billing"], {"matched": 2, "total": 2})

    def test_mismatch_reported(self):
        self.expected["T-103"] = {"queue": "billing", "priority": "normal"}
        result = evaluate_baseline(self.tickets, self.expected)
        self.assertEqual(result["matched"], 5)
        self.assertFalse(result["results"][2]["matched"])

    def test_missing_or_duplicate_ids_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_baseline(self.tickets[:-1], self.expected)
        with self.assertRaises(ValueError):
            evaluate_baseline(self.tickets + [self.tickets[0]], self.expected)

    def test_cli_does_not_create_operator_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "operator.db"
            result = subprocess.run(
                [sys.executable, "-m", "guardrail_agent", "--db", str(db), "evaluate"],
                capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout)["matched"], 6)
            self.assertFalse(db.exists())

    def test_cli_returns_nonzero_on_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            expected = Path(tmp) / "expected.json"
            self.expected["T-103"] = {"queue": "billing", "priority": "normal"}
            expected.write_text(json.dumps(self.expected))
            result = subprocess.run(
                [sys.executable, "-m", "guardrail_agent", "evaluate", "--expected", str(expected)],
                capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)["matched"], 5)
