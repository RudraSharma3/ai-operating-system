---
name: prove-done
description: Verify work with real evidence before calling it finished. Use before saying that a task is done, tests pass, a bug is fixed or something is ready to ship.
---

# Prove it is done

1. Go back to the original request and list each thing it asked for.
2. For each, run something that shows it works, in this session. Reading the code is not proof.
3. Run the full test suite through the recorder: `.ai-os/scripts/ai-os-run -- <test command>`
4. For anything with a screen, open it and use it. Try the empty state and an error.
5. Read the final diff. Look for debug output, leftover TODOs, unrelated edits and disabled tests.

Then report in three groups:

- **Verified**: what you ran and what it showed
- **Not verified**: what you could not run, why, and the command for the user to run
- **Not done**: what is missing or was left out

If something fails, say so first. Never write "should work". The record in `.ai/evidence/` guards against honest mistakes. CI is the final authority.
