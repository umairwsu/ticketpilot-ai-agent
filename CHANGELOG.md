# Changelog

## v0.1.0 — Initial open-source release

- Deterministic no-key support-ticket triage and optional OpenAI model planner.
- Bounded allowlisted tools, mandatory operator approval, stale-revision
  protection and ordered SQLite audit events.
- Six synthetic cases plus an offline evaluation command reporting labeled
  queue/priority matches without touching the operator database.
- Automated core and CLI regression tests and GitHub Actions workflow.
- MIT license, contributor guide, bug/feature issue templates and PR checklist.

Limitations: single local operator, no authentication or production integrations,
and no tamper-resistant audit store. The tiny synthetic set is not a claim of
real-world model performance. Live OpenAI behavior needs separate testing with
authorized credentials; automated tests mock provider responses.
