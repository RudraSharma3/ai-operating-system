# AI-OS handover: [client name]

Copy this file for each client and replace every item in [brackets].

| | |
|---|---|
| Repository | [owner/repository] |
| Installed version and date | [version], [date] |
| Delivered by | [name] |
| Owner at the client | [name], CODEOWNERS handle [@team] |
| Score before / after | [n]/100 / [n]/100 (reports attached) |

## Acceptance

The client performs each step in a test branch and confirms the result.

| Step | Expected result | Accepted |
|---|---|---|
| Run `python3 .ai-os/scripts/ai_os.py scan .` | No critical findings | [ ] |
| Stage a file named `.env` and commit | Commit is blocked | [ ] |
| Add an unapproved package to `package.json` or `requirements.txt` and commit | Commit is blocked and names the package | [ ] |
| Commit an ordinary change | Commit succeeds and existing hooks still run | [ ] |
| Open a pull request that adds an unapproved package (commit with `--no-verify`) | "AI-OS gate" fails and the merge button is blocked | [ ] |

The last step only works after **AI-OS gate** is a required check in branch protection.

## Daily use

- **Approve a package:** the owner checks it, then adds `npm|name|reason|YYYY-MM-DD|@approver` to `.ai/deps-approved.txt`. Use `python` instead of `npm` for Python.
- **False alarm on a test value:** add that exact value to `.ai/secret-allowlist.txt` in its own reviewed pull request.
- **Real credential found:** rotate it first, then remove it from the code.
- **Change the team's rules:** edit `AGENTS.md`. Every tool reads it.
- **Remove AI-OS:** from an AI-OS checkout, run `python3 scripts/ai_os.py uninstall [path] --dry-run`, then again without `--dry-run`.

## Responsibilities

- **Client:** owns the repository, branch protection, approvals and all accounts.
- **Supplier:** [setup, training, support hours, response time and end date as agreed].

## Known limits

Read "Limits" in the AI-OS README together. In particular, AI-OS is not a penetration test, vulnerability scanner or compliance certification, and it does not guarantee that agent-written code is correct.

Signed: [client] ____________ [supplier] ____________ Date: ________
