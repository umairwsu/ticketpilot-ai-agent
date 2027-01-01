"""Repeatable baseline regression evaluation; never mutates an operator's DB."""
from __future__ import annotations

from .engine import DemoPlanner, run
from .store import Store


def evaluate_baseline(tickets: list[dict], expected: dict) -> dict:
    """Return exact-match metrics and queue counts on labeled fictional tickets."""
    ids = [t["id"] for t in tickets]
    if not ids or len(set(ids)) != len(ids) or set(ids) != set(expected):
        raise ValueError("unique, nonempty fixture IDs must exactly match expected route IDs")
    if any(not isinstance(label, dict) or set(label) != {"queue", "priority"}
           for label in expected.values()):
        raise ValueError("each expected route needs exactly queue and priority")

    results = []
    with Store(":memory:") as store:
        store.seed(tickets)
        for ticket_id in ids:
            result = run(store, ticket_id, DemoPlanner(), "demo")
            action = result.get("action")
            actual = ({"queue": action["queue"], "priority": action["priority"]}
                      if result["status"] == "pending" and action else None)
            results.append({"ticket_id": ticket_id, "expected": expected[ticket_id],
                            "actual": actual, "matched": actual == expected[ticket_id]})
            if store.ticket(ticket_id)["revision"] != 0:
                raise RuntimeError("evaluation unexpectedly modified a ticket")

    matched = sum(r["matched"] for r in results)
    queues = sorted({label["queue"] for label in expected.values()})
    by_queue = {}
    queue_confusion_matrix = {}
    for queue in queues:
        group = [r for r in results if r["expected"]["queue"] == queue]
        by_queue[queue] = {"matched": sum(r["matched"] for r in group), "total": len(group)}
        counts = {"blocked_or_unmatched": 0}
        for r in group:
            predicted = r["actual"]["queue"] if r["actual"] is not None else "blocked_or_unmatched"
            counts[predicted] = counts.get(predicted, 0) + 1
        queue_confusion_matrix[queue] = dict(sorted(counts.items()))
    return {"mode": "demo", "matched": matched, "total": len(results),
            "exact_match_rate": matched / len(results), "by_expected_queue": by_queue,
            "queue_confusion_matrix": queue_confusion_matrix, "results": results,
            "limitation": "Synthetic regression fixtures, not real-world model accuracy."}
