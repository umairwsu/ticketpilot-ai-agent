"""SQLite persistence; only explicit human decisions may apply a proposed route."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

QUEUES = frozenset({"account", "billing", "technical", "security", "general"})
PRIORITIES = frozenset({"low", "normal", "high"})


def timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, path: str | Path):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS tickets(
            id TEXT PRIMARY KEY, subject TEXT NOT NULL, body TEXT NOT NULL,
            queue TEXT NOT NULL DEFAULT 'general', priority TEXT NOT NULL DEFAULT 'normal',
            note TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS proposals(
            id TEXT PRIMARY KEY, ticket_id TEXT NOT NULL REFERENCES tickets(id),
            expected_revision INTEGER NOT NULL, action TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('pending','approved','rejected','stale')),
            created_at TEXT NOT NULL, decided_at TEXT
        );
        CREATE TABLE IF NOT EXISTS events(
            seq INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
            ticket_id TEXT NOT NULL REFERENCES tickets(id), event TEXT NOT NULL,
            details TEXT NOT NULL
        );
        """)

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def seed(self, tickets: list[dict]):
        for ticket in tickets:
            self.db.execute(
                "INSERT OR IGNORE INTO tickets(id, subject, body) VALUES(?,?,?)",
                (ticket["id"], ticket["subject"], ticket["body"]),
            )

    def ticket(self, ticket_id: str) -> dict:
        row = self.db.execute("SELECT * FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        if row is None:
            raise ValueError("unknown ticket")
        return dict(row)

    def tickets(self) -> list[dict]:
        return [dict(row) for row in self.db.execute("SELECT * FROM tickets ORDER BY id")]

    def audit(self, ticket_id: str) -> list[dict]:
        self.ticket(ticket_id)
        return [
            dict(row) | {"details": json.loads(row["details"])}
            for row in self.db.execute("SELECT * FROM events WHERE ticket_id=? ORDER BY seq", (ticket_id,))
        ]

    def event(self, ticket_id: str, event: str, details: dict):
        self.db.execute("INSERT INTO events(created_at,ticket_id,event,details) VALUES(?,?,?,?)",
                        (timestamp(), ticket_id, event, json.dumps(details, sort_keys=True)))

    def proposals(self, ticket_id: str | None = None) -> list[dict]:
        rows = self.db.execute(
            "SELECT * FROM proposals WHERE ticket_id=? ORDER BY created_at" if ticket_id
            else "SELECT * FROM proposals ORDER BY created_at",
            (ticket_id,) if ticket_id else (),
        )
        return [dict(row) | {"action": json.loads(row["action"])} for row in rows]

    def propose(self, ticket_id: str, expected_revision: int, action: dict) -> str:
        validate_action(action)
        proposal_id = uuid.uuid4().hex[:12]
        self.db.execute("BEGIN IMMEDIATE")
        try:
            if self.ticket(ticket_id)["revision"] != expected_revision:
                raise ValueError("ticket changed during triage; retry")
            self.db.execute("INSERT INTO proposals VALUES(?,?,?,?,?, ?,NULL)",
                            (proposal_id, ticket_id, expected_revision, json.dumps(action, sort_keys=True),
                             "pending", timestamp()))
            self.event(ticket_id, "proposal_created", {"proposal_id": proposal_id, "action": action})
            self.db.execute("COMMIT")
        except Exception:
            self.db.execute("ROLLBACK")
            raise
        return proposal_id

    def decide(self, proposal_id: str, approve: bool) -> str:
        """Atomic, single-use decision. Caller is the local human CLI, not the model."""
        self.db.execute("BEGIN IMMEDIATE")
        try:
            row = self.db.execute("SELECT * FROM proposals WHERE id=?", (proposal_id,)).fetchone()
            if row is None:
                raise ValueError("unknown proposal")
            if row["status"] != "pending":
                raise ValueError("proposal was already decided")
            ticket = self.ticket(row["ticket_id"])
            if not approve:
                status = "rejected"
            elif ticket["revision"] != row["expected_revision"]:
                status = "stale"
            else:
                action = json.loads(row["action"])
                validate_action(action)
                self.db.execute("UPDATE tickets SET queue=?, priority=?, note=?, revision=revision+1 WHERE id=?",
                                (action["queue"], action["priority"], action["note"], ticket["id"]))
                status = "approved"
            self.db.execute("UPDATE proposals SET status=?, decided_at=? WHERE id=?",
                            (status, timestamp(), proposal_id))
            self.event(ticket["id"], "proposal_decided", {"proposal_id": proposal_id, "status": status})
            self.db.execute("COMMIT")
            return status
        except Exception:
            self.db.execute("ROLLBACK")
            raise


def validate_action(action: dict):
    """A separate policy boundary, independent of the model prompt."""
    if not isinstance(action, dict) or set(action) != {"queue", "priority", "note"}:
        raise ValueError("action must contain exactly queue, priority and note")
    if not isinstance(action["queue"], str) or action["queue"] not in QUEUES:
        raise ValueError("queue is not allowed")
    if not isinstance(action["priority"], str) or action["priority"] not in PRIORITIES:
        raise ValueError("priority is not allowed")
    if action["queue"] == "security" and action["priority"] != "high":
        raise ValueError("security routes must use high priority")
    note = action["note"]
    if not isinstance(note, str) or not note.strip() or len(note) > 500:
        raise ValueError("note must be nonempty text of at most 500 characters")
    if any(ord(c) < 32 and c not in "\n\t" for c in note):
        raise ValueError("control characters are not allowed")
