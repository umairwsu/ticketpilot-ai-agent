# TicketPilot | Human-approved AI support agent

[![Python checks](https://github.com/umairwsu/ticketpilot-ai-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/umairwsu/ticketpilot-ai-agent/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A small, runnable workflow agent that triages synthetic support tickets using
an allowlisted tool interface, then asks a human to approve the proposed route
before updating the local ticket. Built to demonstrate practical agent
orchestration, security-aware tool design, persistent state, and evaluation.

**Python 3.10+ · SQLite · standard library only · optional OpenAI model**

## Why it exists

An LLM can recommend what to do with a support ticket, but should not be able
to approve its own actions. TicketPilot separates planning from execution:
the planner can read a queue policy and propose a route; only the operator
can apply that exact proposal to the current ticket revision.

```mermaid
flowchart LR
    A[Untrusted ticket] --> B[Planner: baseline or LLM]
    B --> C{Bounded tool policy}
    C -->|read| D[Queue policy / ticket status]
    D --> B
    C -->|propose| E[(Pending proposal)]
    C -->|invalid or over budget| F[Blocked + audit]
    E --> G{Human CLI decision}
    G -->|approve and revision matches| H[(SQLite ticket)]
    G -->|reject or stale| I[No ticket change]
    H --> J[Audit events]
    I --> J
```

## Quick start — no API key, no network

From the repository root:

```bash
python -m guardrail_agent seed
python -m guardrail_agent list
python -m guardrail_agent triage T-103
python -m guardrail_agent proposals T-103
# Copy the actual proposal_id from the preceding output:
python -m guardrail_agent approve <proposal_id>
python -m guardrail_agent audit T-103
python -m guardrail_agent list
```

The first triage should recommend the security queue at high priority,
**without changing the ticket**. Approval changes the local ticket and records
the decision. Use `reject <proposal_id>` instead to leave the ticket unchanged.
Each proposal is single-use; a stale revision prevents overwriting a newer change.

Before approval, an illustrative response is:

```json
{
  "status": "pending",
  "proposal_id": "<generated ID>",
  "action": {
    "queue": "security",
    "priority": "high",
    "note": "Deterministic baseline: matched security routing criteria. Human review required."
  },
  "steps": 2,
  "mode": "demo"
}
```

Use `--db path/to/file.db` before any subcommand to choose a separate database.
The default `ticketpilot.db` is local and ignored by Git. Seeding uses insert-
if-absent; it does not overwrite existing tickets or reset applied decisions.

## Optional real LLM mode

The default demo uses deterministic keyword rules, **not generative AI**.
Real model mode uses OpenAI's Chat Completions JSON-object response mode to
choose the next tool from a constrained interface. Choose a compatible model
available in your own account. Set your credentials only in your shell or
secret manager; never commit them.

```bash
export OPENAI_API_KEY="your-key"
export OPENAI_MODEL="your-compatible-model"
python -m guardrail_agent triage T-103 --mode openai --send-synthetic-data
```

The explicit flag acknowledges that fictional ticket contents and tool history
will be sent to OpenAI. This is a local demo, not a production data processor.
Model calls can incur costs (at most five calls per triage; 25-second timeout
per request, but not a strict global deadline). No live model credentials
are provided. Real model output may be incorrect or blocked — inspect every
proposal before deciding. No fallback pretends that a failed model call worked.

## Guardrails and observable behavior

| Control | Implementation |
|---|---|
| Tool allowlist | Three named tools; unknown tools and invalid arguments block execution |
| Least privilege | No shell, arbitrary URL, customer-send, payment, or approval tool |
| Bounded planning | Up to five planner steps and bounded ticket/model response size |
| Human decision | Proposal previews and approval/rejection happen through a separate CLI command |
| Decision integrity | SQLite transaction, pending-only proposal, revision check, single-use decision |
| Audit | Run start, tool calls, proposal creation, blocked/over-budget, and decisions in ordered event log |
| Input trust boundary | Ticket data does not confer tool permissions; the prompt is advisory, not the security boundary |
| Privacy | Synthetic inputs only; no credentials or raw provider errors in audit; local state excluded from Git |

The bundled hostile-text fixture T-106 demonstrates the baseline's inability
to execute arbitrary instructions. The tests also simulate malicious planner
output and show that an unsupported approval tool, malformed action,
unreviewed queue policy, and low-priority security route are blocked.

## Tests and evaluation

```bash
python -m unittest discover -s tests -v
python -m guardrail_agent evaluate
```

Tests assert six labeled synthetic routes, pending-only behavior, rejection,
single-use approvals, stale-proposal resistance, blocked unauthorized tools,
strict argument shape, required policy lookup, security priority, bounded
loops, ordered audit events, explicit model-mode consent, and the end-to-end
CLI flow. GitHub Actions runs the suite on Python 3.10 and 3.12 plus a no-key
smoke test when enabled in a repository.

The evaluation command runs the deterministic baseline against the six labeled
fixtures in a disposable in-memory database. It reports per-case and per-queue
exact matches for queue and priority, returns exit code 1 if any label is
missed, and never modifies your working ticket database. The initial fixtures
are all matched by design; add harder cases before comparing planners.

The CLI's JSON includes `queue_confusion_matrix`: an object keyed by expected
queue, with integer counts keyed by predicted queue. Each row always includes
`blocked_or_unmatched` (no pending route prediction); other columns appear only
where observed. Wrong predictions count under the actual predicted queue.
Priority-only mismatches still count on the queue diagonal, but reduce the
existing queue-and-priority exact-match rate. Each row sums to its
`by_expected_queue` total, and all rows sum to `total`.

Run `python -m guardrail_agent evaluate` to reproduce the current matrix:

```json
{
  "account": {"account": 1, "blocked_or_unmatched": 0},
  "billing": {"billing": 2, "blocked_or_unmatched": 0},
  "general": {"blocked_or_unmatched": 0, "general": 1},
  "security": {"blocked_or_unmatched": 0, "security": 1},
  "technical": {"blocked_or_unmatched": 0, "technical": 1}
}
```

This is a tiny hand-labeled regression set, **not** a benchmark demonstrating
real-world LLM accuracy or resistance to all attacks. The live provider
integration is optional and not covered by a credentialed end-to-end test.

## Source layout

```text
guardrail_agent/engine.py    Planner implementations and policy boundary
guardrail_agent/store.py     SQLite state, exact-action approval and audit
guardrail_agent/cli.py       Operator interface
guardrail_agent/evaluation.py Labeled regression evaluation
examples/tickets.json       Fictional support cases
tests/                      Regression and CLI tests
.github/workflows/ci.yml    Continuous testing
```

## Limitations / next steps

- Local single-operator demo; the CLI is the trust boundary. There is no
  operator authentication, multi-tenant isolation or authorization service.
- The database audit is application-level, not tamper-proof; production needs
  a separate append-only log, retention policy, encryption and authentication.
- Policy lookup and validation cannot guarantee semantic correctness. Human
  review remains mandatory. Add a larger adversarial evaluation set before
  relying on any LLM's classifications.
- Future: role-based approval UI, queue SLA analytics, retrieval over a
  larger policy corpus, and redacted traces. These are prospective features,
  not implemented claims.

## Get involved

TicketPilot is free and open source under the [MIT License](LICENSE). Clone
or fork it, run the demo without API keys, and submit a focused pull request.
Start with [contributing guidelines](CONTRIBUTING.md) and
[open issues](https://github.com/umairwsu/ticketpilot-ai-agent/issues).

A practical roadmap:

- Add more adversarial synthetic fixtures, including conflicting routing signals.
- Add a dedicated JSON report export option for offline evaluation.
- Build a local approval dashboard with explicit, single-use decisions.
- Explore a pluggable provider adapter and a credential-free mock evaluation harness.

See [release history](https://github.com/umairwsu/ticketpilot-ai-agent/releases)
for tagged milestones.

## Development disclosure

Created as an AI-assisted portfolio learning project with ChatGPT. The code
and documentation can be reviewed, reproduced and extended; do not present
it as independently authored work or deployed commercial software.
