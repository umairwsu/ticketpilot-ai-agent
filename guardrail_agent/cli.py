"""Executable CLI for synthetic tickets, proposals and audit events."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .evaluation import evaluate_baseline
from .engine import DemoPlanner, OpenAIPlanner, run
from .store import Store

DEFAULT_FIXTURES = Path(__file__).resolve().parent.parent / "examples" / "tickets.json"
DEFAULT_EXPECTED = DEFAULT_FIXTURES.with_name("expected_routes.json")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="TicketPilot: bounded human-approved ticket triage")
    parser.add_argument("--db", default="ticketpilot.db", help="local SQLite file")
    commands = parser.add_subparsers(dest="command", required=True)
    seed = commands.add_parser("seed", help="load synthetic example tickets")
    seed.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    commands.add_parser("list", help="list current tickets")
    evaluate = commands.add_parser("evaluate", help="evaluate the no-key baseline against labeled fictional tickets")
    evaluate.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    evaluate.add_argument("--expected", type=Path, default=DEFAULT_EXPECTED)
    triage = commands.add_parser("triage", help="produce a pending route, never apply it")
    triage.add_argument("ticket_id")
    triage.add_argument("--mode", choices=("demo", "openai"), default="demo")
    triage.add_argument("--send-synthetic-data", action="store_true",
                        help="acknowledge synthetic ticket content is sent to OpenAI in model mode")
    show = commands.add_parser("proposals", help="inspect exact proposed actions before deciding")
    show.add_argument("ticket_id", nargs="?")
    for verb in ("approve", "reject"):
        command = commands.add_parser(verb, help=f"{verb} a specific proposal")
        command.add_argument("proposal_id")
    audit = commands.add_parser("audit", help="view ordered decision and tool-call events")
    audit.add_argument("ticket_id")
    args = parser.parse_args(argv)

    try:
        if args.command == "evaluate":
            if args.fixtures.stat().st_size > 100_000 or args.expected.stat().st_size > 100_000:
                raise ValueError("evaluation fixture too large")
            report = evaluate_baseline(json.loads(args.fixtures.read_text()),
                                       json.loads(args.expected.read_text()))
            print(json.dumps(report, indent=2, ensure_ascii=True))
            return 0 if report["matched"] == report["total"] else 1
        with Store(args.db) as store:
            if args.command == "seed":
                if args.fixtures.stat().st_size > 100_000:
                    raise ValueError("fixture too large")
                store.seed(json.loads(args.fixtures.read_text()))
                result = {"seeded_or_existing": len(store.tickets())}
            elif args.command == "list":
                result = store.tickets()
            elif args.command == "triage":
                if args.mode == "openai" and not args.send_synthetic_data:
                    raise ValueError("model mode sends ticket data to OpenAI; pass --send-synthetic-data only for fictional tickets")
                planner = OpenAIPlanner.from_env() if args.mode == "openai" else DemoPlanner()
                result = run(store, args.ticket_id, planner, args.mode)
            elif args.command == "proposals":
                result = store.proposals(args.ticket_id)
            elif args.command in ("approve", "reject"):
                result = {"proposal_id": args.proposal_id,
                          "status": store.decide(args.proposal_id, args.command == "approve")}
            else:
                result = store.audit(args.ticket_id)
        print(json.dumps(result, indent=2, ensure_ascii=True))
        return 2 if isinstance(result, dict) and result.get("status") in {"blocked", "budget_exhausted", "stale"} else 0
    except (ValueError, OSError, KeyError, TypeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
