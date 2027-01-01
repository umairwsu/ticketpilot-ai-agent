import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from guardrail_agent.evaluation import evaluate_baseline
from guardrail_agent.engine import run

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

    def test_queue_confusion_matrix_totals_and_mismatches(self):
        self.expected["T-103"] = {"queue": "billing", "priority": "normal"}
        # A priority-only mismatch remains on the queue diagonal.
        self.expected["T-102"]["priority"] = "high"
        result = evaluate_baseline(self.tickets, self.expected)
        matrix = result["queue_confusion_matrix"]
        self.assertEqual(matrix["billing"], {"billing": 2, "security": 1, "blocked_or_unmatched": 0})
        self.assertEqual(matrix["technical"], {"technical": 1, "blocked_or_unmatched": 0})
        self.assertEqual(result["matched"], 4)
        self.assertEqual(sum(sum(row.values()) for row in matrix.values()), result["total"])
        for queue, row in matrix.items():
            self.assertEqual(sum(row.values()), result["by_expected_queue"][queue]["total"])
        reversed_result = evaluate_baseline(list(reversed(self.tickets)), self.expected)
        self.assertEqual(json.dumps(matrix), json.dumps(reversed_result["queue_confusion_matrix"]))

    def test_no_pending_route_counted_in_blocked_or_unmatched_bucket(self):
        def maybe_block(store, ticket_id, planner, mode):
            if ticket_id == "T-101":
                return {"status": "blocked"}
            if ticket_id == "T-106":
                return {"status": "pending"}  # no action means no prediction
            return run(store, ticket_id, planner, mode)

        with patch("guardrail_agent.evaluation.run", side_effect=maybe_block):
            result = evaluate_baseline(self.tickets, self.expected)
        matrix = result["queue_confusion_matrix"]
        self.assertEqual(matrix["billing"], {"blocked_or_unmatched": 2})
        self.assertEqual(matrix["security"], {"security": 1, "blocked_or_unmatched": 0})
        self.assertEqual(result["matched"], 4)
        self.assertEqual(sum(sum(row.values()) for row in matrix.values()), result["total"])

    def test_cli_evaluation_preserves_existing_operator_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "operator.db"
            subprocess.run(
                [sys.executable, "-m", "guardrail_agent", "--db", str(db), "seed"],
                capture_output=True, text=True, check=True)
            before = db.read_bytes()
            result = subprocess.run(
                [sys.executable, "-m", "guardrail_agent", "--db", str(db), "evaluate"],
                capture_output=True, text=True, check=True)
            report = json.loads(result.stdout)
            self.assertEqual(report["queue_confusion_matrix"]["billing"],
                             {"billing": 2, "blocked_or_unmatched": 0})
            self.assertEqual(before, db.read_bytes())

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
