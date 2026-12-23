---
name: scope-change
description: Compare a new request with the agreed scope and draft a change request with effort and impact. Use when a client asks for something extra, requirements shift mid-project, or the user asks whether something is in scope.
---

# Handle a scope change

1. Find the agreed scope: the proposal, contract or `docs/task-state.md`. If nothing is written down, say so and help write it first.
2. Classify the request:
   - **Included**: the agreed text covers it. Quote the line.
   - **Defect**: something agreed does not work. Fix it at no charge.
   - **Change**: new behavior, or a reversal of something accepted.
   - **Unclear**: the text can be read both ways. Offer a fair reading.
3. For a change, read the code it touches. Estimate as a range with the assumptions stated. Include testing, data changes and rework.
4. Draft for the client, in plain language:
   - what was asked, and what they will get
   - effort range, and effect on the delivery date
   - a smaller option that covers most of the need
   - what happens if they skip it
   - the decision needed, and by when

Leave price as `[rate]` unless the user gave one. Do not start the work until the user confirms that the client approved it.
