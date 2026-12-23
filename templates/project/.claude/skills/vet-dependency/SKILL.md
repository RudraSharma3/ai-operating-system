---
name: vet-dependency
description: Check that a package is real, maintained and needed before adding it. Use before any npm, pnpm, yarn, bun, pip, uv or poetry install of a new package, or when an install or commit is blocked as unapproved.
---

# Vet a dependency

Coding agents sometimes invent package names, and attackers register those names. Check before you install, because install scripts run immediately.

1. **Is it needed?** Look in the standard library and the packages already declared. A few lines of code beat a new package.
2. **Is it real?** Open its registry page. The name must match the project's own documentation letter by letter.
3. **Is it healthy?** Note the first release date, the last release, the maintainers, the repository link and the license. Be suspicious of a package that is days old, has one release, or is one letter away from a popular name.
4. **What does it bring?** Check its own dependencies and whether it runs install scripts.

Then ask the user to approve it, with your findings and this line ready to paste:

```text
ecosystem|package|why it is needed|YYYY-MM-DD|@approver
```

`ecosystem` is `npm` or `python`. A human adds the line to `.ai/deps-approved.txt`. **Never edit that file yourself**, and never work around a blocked install.

After approval, install an exact version and commit the lockfile. `python3 .ai-os/scripts/ai_os_verify.py registry-check --online` checks approved packages against the public registries.
