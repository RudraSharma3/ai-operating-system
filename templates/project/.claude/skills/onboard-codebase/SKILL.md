---
name: onboard-codebase
description: Map an unfamiliar repository and record how it works before changing it. Use at the start of work on a new or inherited codebase, when the user asks how a project is structured, or when docs/architecture.md is empty or out of date.
---

# Onboard a codebase

Follow `.ai-os/playbooks/codebase-analysis.md` if it exists. In short:

1. Read the README, manifests, CI workflows and entry points. List the commands to install, run, test and build.
2. Run the test suite before touching anything. Record what already fails, so later failures are not blamed on new work.
3. Trace one real request or job from entry point to storage. Note each file it passes through.
4. Run the audit: `python3 .ai-os/scripts/ai_os.py scan .`
5. Write what you found:
   - `docs/architecture.md`: components, data flow, external services
   - `docs/conventions.md`: naming, structure, error handling, as the code does it today
   - `docs/graph.md`: which modules depend on which

Mark anything you inferred but did not confirm as "unconfirmed". Cite `file:line` for every claim about behavior.

Finish with: how to run it, the three riskiest areas, what already fails, and open questions for the owner.
