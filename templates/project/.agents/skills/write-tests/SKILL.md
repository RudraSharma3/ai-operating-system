---
name: write-tests
description: Add tests that would catch real failures. Use when the user asks for tests, when changed code has none, or before refactoring code that is not covered.
---

# Write tests

1. Find the test runner, folder layout and helpers the project already uses. Follow them.
2. Choose what to test by cost of failure: money, permissions, data loss and core journeys come first.
3. For each behavior cover the normal case, the boundary, the invalid input and the failure of whatever it depends on.
4. Test through the public interface. Mock only what is slow, paid or outside the project, never the code under test.
5. **Prove each test can fail.** Break the code on purpose, see the test fail, then restore the code. A test that cannot fail is worse than none.
6. Remove randomness, real clocks and real network calls.

If a test exposes an existing bug, report it. Do not write the test to match the bug.

Report which behaviors are now covered, which are not, and the command that runs the tests.

More detail: `.ai-os/playbooks/testing.md`.
