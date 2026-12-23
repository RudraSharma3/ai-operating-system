---
name: review-changes
description: Review a diff, branch or pull request for bugs, security problems and missing tests before it is merged. Use when the user asks for a review, or before opening or merging a pull request.
---

# Review changes

1. Run the gate first: `python3 .ai-os/scripts/ai_os.py ci --base origin/main` (use the real base branch).
2. Read the request, then the whole diff, then the surrounding code. A diff alone hides broken callers.
3. Look for, in this order:
   - wrong behavior, including empty, large, repeated and simultaneous input
   - missing permission checks, unvalidated input, leaked data
   - changed or removed tests, and new behavior with no test
   - data changes that cannot be rolled back
   - new packages, and changes to agent rules or CI
4. Try to disprove each finding before you report it. Name the input that triggers the failure.

For each finding give `file:line`, what goes wrong, when, and a suggested fix. Label it **blocker**, **important** or **suggestion**. List blockers first.

If nothing is wrong, say so and state what you checked. Do not invent findings to look thorough. Leave out style points a formatter handles.

More detail: `.ai-os/playbooks/review.md`.
