---
name: fix-bug
description: Find the root cause of a defect and fix it with a regression test. Use when something is broken, a test fails, an error or stack trace is shared, or behavior differs from what was expected.
---

# Fix a bug

1. **Reproduce it.** Get the exact input, the expected result and the actual result. If you cannot reproduce it, say so and ask for what is missing. Do not patch a guess.
2. **Find the cause.** Follow the wrong value back to where it first becomes wrong. State the cause in one sentence with `file:line`.
3. **Write a failing test** that shows the bug. Run it and see it fail for the expected reason.
4. **Fix the cause**, with the smallest change that does it. Do not hide the symptom with a retry, a broad `catch` or a null check.
5. **Look for siblings.** Search for the same pattern elsewhere. Report what you find, and fix it only if it is the same bug.
6. **Run the full suite**, not only the new test.

Report the cause, the fix, the test, and anything related that you left alone.

Never delete or loosen a test to get a pass. If the test itself is wrong, explain why before changing it.

More detail: `.ai-os/playbooks/bug-fix.md`.
