---
name: plan-feature
description: Turn a feature request into testable acceptance criteria and a short build plan before coding. Use when the user asks for a new feature, module, page or endpoint, especially when the request is brief or leaves business rules open.
---

# Plan a feature

Skip this for a change that fits in one obvious edit.

1. Read the code the feature touches. Find an existing feature with the same shape and copy its structure.
2. List what is undecided. Ask only about business rules and choices that are costly to undo, at most five questions, each with a default you will use if nobody answers.
3. Write in `docs/task-state.md`:
   - **Goal**: one sentence, from the user's side
   - **Done when**: criteria someone else could test, including empty, error and no-permission cases
   - **Not included**: what a reader might wrongly expect
   - **Steps**: each one small enough to run and check by itself
4. Check data changes: does this need a migration, and can it be rolled back?
5. If a new package seems necessary, use the `vet-dependency` skill first.

Get agreement on the criteria, then build one step at a time. Finish with the `prove-done` skill.

More detail: `.ai-os/playbooks/feature.md` and `.ai-os/playbooks/prompt-refinement.md`.
