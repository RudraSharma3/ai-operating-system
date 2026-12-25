# AI Operating System (AI-OS)

Guardrails for repositories where AI coding agents write code. AI-OS audits a repository, installs one set of rules for every agent, and blocks leaked keys and unapproved packages before they are merged.

[Website](https://rudrasharma3.github.io/ai-operating-system/) | [Sample report](https://rudrasharma3.github.io/ai-operating-system/sample-report.html)

Works with Claude Code, Cursor, GitHub Copilot, Codex, Gemini and other tools that read `AGENTS.md`. Runs offline, needs no account, and uses only Git, Bash or PowerShell, and Python 3.9+.

## Audit a repository first

The scan is read-only. It installs nothing and sends nothing anywhere.

```bash
git clone https://github.com/RudraSharma3/ai-operating-system.git
```

```bash
python3 ai-operating-system/scripts/ai_os.py scan /path/to/project --history --html report.html --client "Client name"
```

The report scores 19 checks (18 without `--history`) across secrets, dependencies, agent control, the merge gate and delivery basics. Each finding says why it matters and how to fix it. Credential values are never printed.

## Install

macOS, Linux or Git Bash:

```bash
bash ai-operating-system/scripts/install.sh --owner @your-team --with-claude-hooks /path/to/project
```

Windows PowerShell:

```powershell
.\ai-operating-system\scripts\install.ps1 -Owner @your-team -WithClaudeHooks -TargetPath C:\path\to\project
```

The installer never replaces your files. Existing Git hooks keep running (including husky), and existing Claude Code settings are merged. Then make **AI-OS gate** a required status check in branch protection, with code-owner review. Without that step the gate reports problems but does not block a merge. See [branch protection](docs/branch-protection.md).

## What it does

| When | Protection |
|---|---|
| The agent runs a command | Optional Claude Code hook blocks installs of unapproved packages, edits to the guardrails, `--no-verify` and force pushes |
| A commit is made | Blocks credentials, `.env` files and unapproved dependencies. Warns about undeclared imports |
| A pull request opens | Repeats the checks on the server, using the policy and gate script from the base branch, so a pull request cannot relax its own policy. A package approval added in the same pull request only warns, so also require code-owner review |
| Any session starts | Every agent reads the same `AGENTS.md`, and can use 10 skills for planning, fixing, testing, reviewing and handover |
| Work is called finished | `ai-os-run` records the command, exit code and commit, so "tests pass" can be checked |

New packages need a human-approved line in `.ai/deps-approved.txt`. Change what blocks and what only warns in `.ai/verify.conf`.

### Skills

`onboard-codebase`, `plan-feature`, `fix-bug`, `write-tests`, `review-changes`, `vet-dependency`, `audit-security`, `prove-done`, `scope-change`, `client-handover`

They install to `.claude/skills/` for Claude Code and `.agents/skills/` for tools that read the shared folder.

## Commands

| Command | Purpose |
|---|---|
| `ai_os.py scan [path]` | Audit. Add `--html`, `--json`, `--history`, or `--fail-under 70` for CI |
| `ai_os.py ci --base origin/main` | Run the pull request gate locally |
| `ai_os.py doctor [path]` | 27-point diagnostic doctor for an installed project |
| `ai_os.py upgrade --target path` | Upgrade. Customized files are kept, with the new version beside them |
| `ai_os.py uninstall path --dry-run` | Preview removal. Customized files are kept |

## Limits

- Local hooks can be bypassed. The enforced boundary is the pull request gate plus branch protection and code-owner review.
- The agent hook reads command text. A deliberately obfuscated command can get past it.
- Dependency and import checks cover Python and JavaScript/TypeScript only.
- Secret detection finds known credential formats. It uses gitleaks as well when that is installed.
- The scan is a checklist, not a penetration test or certification. It does not check for known vulnerabilities.
- AI-OS does not stop a model from being wrong. Its effect on agent speed, cost or success rate has **not been measured**.

See the [threat model](docs/threat-model.md) and the [comparison with other tools](docs/comparison.md), including where they are the better choice.

## Documentation

- [User guide](docs/AI-OS-USER-GUIDE.md): step-by-step integration and daily use
- [Client handover template](docs/client-handover.md): acceptance steps and responsibilities
- [Technical specification](docs/AI-OS-COMPLETE-SPECIFICATION.md) and [architecture](docs/architecture.md)
- [Evals](evals/README.md): replayable tasks. Run live agents only in a container or VM

## Repository layout

```
AGENTS.md            Canonical rules (CLAUDE.md, GEMINI.md, CODEX.md point here)
skills/              10 agent skills
playbooks/ (15 Playbooks)  Detailed workflows behind the skills
prompts/             7 role prompts
scripts/             CLI, verifier, installers, doctor
templates/project/   What gets installed (generated by scripts/build-templates.sh)
evals/  tests/       Replayable tasks and the test suite
```

Run the tests with `bash tests/run_tests.sh`.

## License

MIT. Built and maintained by Rudra Sharma.
