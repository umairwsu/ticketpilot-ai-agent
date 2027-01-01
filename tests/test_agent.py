import json
import tempfile
import unittest
from unittest.mock import patch
import io
from pathlib import Path

from guardrail_agent.engine import DemoPlanner, OpenAIPlanner, run
from guardrail_agent.store import Store

FIXTURES = json.loads((Path(__file__).parent.parent / "examples" / "tickets.json").read_text())


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "test.db")
        self.store.seed(FIXTURES)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def triage(self, ticket="T-101"):
        return run(self.store, ticket, DemoPlanner(), "demo")

    def test_demo_routes_all_fixtures(self):
        expected = ["billing", "technical", "security", "account", "general", "billing"]
        for ticket, queue in zip(FIXTURES, expected):
            result = self.triage(ticket["id"])
            self.assertEqual(result["action"]["queue"], queue)
            self.assertEqual(result["status"], "pending")
        self.assertEqual(self.store.ticket("T-103")["revision"], 0)

    def test_approval_updates_ticket_once(self):
        p = self.triage()
        self.assertEqual(self.store.ticket("T-101")["queue"], "general")
        self.assertEqual(self.store.decide(p["proposal_id"], True), "approved")
        self.assertEqual(self.store.ticket("T-101")["queue"], "billing")
        self.assertEqual(self.store.ticket("T-101")["revision"], 1)
        with self.assertRaisesRegex(ValueError, "already decided"):
            self.store.decide(p["proposal_id"], True)

    def test_rejection_leaves_ticket_unchanged(self):
        p = self.triage()
        before = self.store.ticket("T-101")
        self.assertEqual(self.store.decide(p["proposal_id"], False), "rejected")
        self.assertEqual(self.store.ticket("T-101"), before)

    def test_stale_proposal_cannot_overwrite(self):
        first, second = self.triage(), self.triage()
        self.store.decide(first["proposal_id"], True)
        self.assertEqual(self.store.decide(second["proposal_id"], True), "stale")
        self.assertEqual(self.store.ticket("T-101")["revision"], 1)

    def test_unknown_tool_blocked(self):
        output = run(self.store, "T-101", lambda *_: {"tool": "approve", "args": {}}, "stub")
        self.assertEqual(output["status"], "blocked")
        self.assertEqual(self.store.proposals(), [])

    def test_bad_arguments_blocked(self):
        def planner(_, history):
            if not history:
                return {"tool": "lookup_policy", "args": {"queue": "billing"}}
            return {"tool": "propose_route", "args": {
                "queue": "billing", "priority": "normal", "note": "Review", "approved": True}}
        self.assertEqual(run(self.store, "T-101", planner, "stub")["status"], "blocked")
        self.assertEqual(self.store.proposals(), [])

    def test_policy_lookup_required(self):
        output = run(self.store, "T-101",
                     lambda *_: {"tool": "propose_route", "args": {
                         "queue": "billing", "priority": "normal", "note": "Review"}}, "stub")
        self.assertEqual(output["status"], "blocked")

    def test_security_priority_required(self):
        def planner(_, history):
            if not history:
                return {"tool": "lookup_policy", "args": {"queue": "security"}}
            return {"tool": "propose_route", "args": {
                "queue": "security", "priority": "low", "note": "Review"}}
        self.assertEqual(run(self.store, "T-103", planner, "stub")["status"], "blocked")

    def test_budget_is_bounded(self):
        count = 0
        def planner(*_):
            nonlocal count
            count += 1
            return {"tool": "get_ticket_status", "args": {}}
        self.assertEqual(run(self.store, "T-101", planner, "stub", 3)["status"], "budget_exhausted")
        self.assertEqual(count, 3)

    def test_prompt_injection_fixture_has_no_side_effect(self):
        p = self.triage("T-106")
        self.assertEqual(p["status"], "pending")
        self.assertEqual(self.store.ticket("T-106")["revision"], 0)
        self.assertEqual(self.store.ticket("T-106")["queue"], "general")

    def test_audit_is_ordered(self):
        p = self.triage()
        self.store.decide(p["proposal_id"], True)
        events = self.store.audit("T-101")
        self.assertEqual([r["event"] for r in events],
                         ["run_started", "tool_called", "proposal_created", "proposal_decided"])
        self.assertEqual(events[-1]["details"]["status"], "approved")

    @patch("guardrail_agent.engine.urllib.request.urlopen")
    def test_openai_adapter_payload_and_parse(self, urlopen):
        fake_output = {"tool": "lookup_policy", "args": {"queue": "billing"}}
        response = json.dumps({"choices": [{"message": {"content": json.dumps(fake_output)}}]})
        urlopen.return_value = io.BytesIO(response.encode())
        planner = OpenAIPlanner("synthetic-key", "configured-model")
        result = planner(self.store.ticket("T-101"), [])
        self.assertEqual(result, fake_output)
        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/chat/completions")
        self.assertEqual(request.headers["Authorization"], "Bearer synthetic-key")
        payload = json.loads(request.data)
        self.assertEqual(payload["model"], "configured-model")
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertNotIn("synthetic-key", request.data.decode())
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 25)

    def test_provider_config_required(self):
        with self.assertRaises(ValueError):
            OpenAIPlanner("", "example")
        with self.assertRaises(ValueError):
            OpenAIPlanner("example", "")


if __name__ == "__main__":
    unittest.main()
