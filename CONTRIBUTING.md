# Contributing to TicketPilot

Contributions are welcome, including first-time open-source contributions!
TicketPilot is a small, standard-library Python project aimed at transparent,
human-approved AI workflows.

## Set up and test

1. Fork this repository on GitHub, then clone your fork.
2. Create a descriptive branch, e.g. `git switch -c add-fixture`.
3. From the repository root, run the no-key demo:

   ```bash
   python -m guardrail_agent --db local-demo.db seed
   python -m guardrail_agent --db local-demo.db triage T-103
   python -m guardrail_agent --db local-demo.db proposals T-103
   python -m guardrail_agent evaluate
   python -m unittest discover -s tests -v
   ```

No dependencies or API keys are needed to run tests. Use Python 3.10 or newer.

## What to work on

- Review open [issues](https://github.com/umairwsu/ticketpilot-ai-agent/issues).
- Propose small changes with a clear user-facing outcome.
- Add synthetic fixtures, tests, documentation, or focused guardrail improvements.
- For larger changes, discuss the intended interface and security boundary in an
  issue before opening a pull request.

## Security and privacy

- Do not add real customer tickets, personal data, secrets, or database files.
- Keep the model's tools allowlisted and independent of operator approvals.
- Never give a planner the authority to execute its own write-like proposal.
- Any networked provider experiment should be opt-in and use only synthetic
  data. Keep regression tests deterministic; mock network calls.
- If you suspect a security vulnerability, avoid publishing sensitive details
  in a public issue. See [GitHub's private reporting page](https://github.com/umairwsu/ticketpilot-ai-agent/security/advisories/new) if available.

## Pull requests

Explain the problem, demonstrate the change with a repeatable command or test,
and list any limitations. Add regression tests when behavior changes, run the
full suite, and update the README when interfaces change. Keep unrelated
refactors separate.

Disclose material AI assistance, and review and understand your own changes.
By contributing, you agree that your contributions may be distributed under
the project's [MIT License](LICENSE).
