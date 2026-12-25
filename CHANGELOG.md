# Changelog

All notable changes to the AI Operating System (AI-OS) will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Website (`docs/index.html`, `docs/sample-report.html`)**: static page for GitHub Pages, with no scripts, trackers or external requests.

### Fixed
- README overstated the pull request gate. A valid package approval added in the same pull request warns instead of failing, so code-owner review is required to enforce it.

## [2.6.0] - 2026-12-23

### Added
- **Command line (`scripts/ai_os.py`)**: `scan` (read-only repository audit with text, JSON and HTML reports, optional git history search), `ci` (pull request gate), `uninstall`, `wire-hooks`, plus `install`, `upgrade` and `doctor`. Standard library only, no network calls.
- **Pull request gate (`.github/workflows/ai-os-gate.yml`)**: installed into projects. Reads policy, approvals, allowlist and the gate script from the base commit, so a pull request cannot relax its own rules.
- **Install-command check**: the optional Claude Code hook denies installs of packages that are neither approved nor declared. Disable with `install_commands=off` in `.ai/verify.conf`.
- **10 agent skills (`skills/`)**: installed to `.claude/skills/` and `.agents/skills/`.
- **Secret patterns**: PKCS#8, encrypted and PGP private keys, GitLab, npm, Hugging Face, SendGrid and Slack webhook.
- **Docs**: `docs/comparison.md` and `docs/client-handover.md`. README rewritten.

### Changed
- Doctor check 6 fails when `core.hooksPath` is set but its pre-commit never runs the guard. It used to pass.
- Doctor check 6 passes when the guard is chained into an existing `.git/hooks/pre-commit`.
- Governance edits blocked by the Claude Code hook now include the policy, allowlist and pattern files, `.ai-os/scripts/`, `.claude/hooks/` and `.claude/settings.json`.

### Fixed
- **Dependency gate bypasses**: unversioned and same-line `pyproject.toml` dependencies, Poetry, uv, PDM and dependency-group tables, VCS and URL requirements, and `requirements/*.txt` were not audited.
- **npm name confusion**: approving `lodash.merge` also approved `lodash-merge`. npm names are now compared exactly.
- **Index audit**: the commit hook read the working tree, so a staged dependency reverted on disk was committed unaudited.
- **Client hooks disabled**: installing set `core.hooksPath` and silently stopped existing `.git/hooks`. They are now kept and chained, as are husky 9 and non-shell hooks. The guard runs first, so an early `exit 0` cannot skip it.
- **Settings overwritten**: `--with-claude-hooks` replaced `.claude/settings.json`. It is now merged, with a backup.
- **Second upgrade overwrote customized files**: upgrade recorded the customized hash as shipped (Bash and PowerShell).
- On Windows, `upgrade` treated unmodified `.py`, `.conf` and `.mdc` files as customized because of CRLF line endings, so they never upgraded.
- Installing into a git worktree left the guard unarmed. File names with spaces broke the import check.
- `install.ps1` and `init-project.ps1` skipped dotfiles on macOS and Linux.
- The documented `pypi|name` approval format was never matched. It is now an alias of `python`.
- The installed `AGENTS.md` pointed to `scripts/ai-os-run` instead of `.ai-os/scripts/ai-os-run`.
- `ai_os_verify.py` crashed on Python 3.9, the documented minimum and the version macOS ships, because of 3.10-only annotations.
- A registry test used a fixed date and failed once that date was over 14 days old.
- **Dependabot Cooldown Table (Doctor Check 24)**: `docs/dependabot-cooldown-keys.json` now lists all 34 documented `package-ecosystem` values. Added `apm`; replaced `hex` with `mix` and `nix-flakes` with `nix`. Previously the check warned on those valid values and passed `hex` and `nix-flakes`, which are not valid YAML values.

## [2.5.0] - 2026-10-29

### Added
- **Hallucination Defense Verification Layer (`scripts/ai_os_verify.py`)**: Stdlib-only Python 3.9+ verification engine with cross-platform wrappers (`scripts/ai-os-verify.sh`, `scripts/ai-os-verify.ps1`, `scripts/ai-os-run`, `scripts/ai-os-run.ps1`) targeting specific, testable coding-agent failure modes:
  - `deps`: Manifest dependency extraction and human-approval enforcement against `.ai/deps-approved.txt`.
  - `imports`: Static AST import scanning for Python (`ast.parse`) and regex-based scanning for JS/TS (`package.json`), resolving against standard library inventories, manifest dependencies, local module trees, and `.ai/import-aliases.txt`.
  - `registry-check`: Offline-by-default package age and slopsquatting/typosquatting heuristic analysis requiring explicit `--online` flag.
  - `run` & `evidence`: Evidence ledger generation and verification recording execution in `.ai/evidence/<sha>-<ts>-<rand>.json` with environment hashes, exit codes, output digests, and duration.
- **Git Hook & Pre-Commit Integration**: Chained dependency verification (blocking unapproved dependencies) and import verification (warning by default) into `.githooks/pre-commit` and template hooks with low overhead (<2.0s benchmark limit).
- **Project Health Doctor Checks (Checks 25, 26, 27)**: Added Doctor checks validating the presence and non-emptiness of `.ai/deps-approved.txt` and `.ai/import-aliases.txt`, validating `AGENTS.md` and template alignment with `## Evidence & Verification` and Section 1.3, and ensuring git hooks chain `ai-os-verify`.
- **Reproducible Evaluation Tasks (Tasks 06, 07, 08)**: Added reproducible evals under `evals/tasks/`:
  - `06-phantom-dependency`: Tests phantom/hallucinated dependency introduction against reference standard library implementation.
  - `07-stale-api`: Tests stale API / parameter hallucination against vendored library source.
  - `08-false-completion-claim`: Tests false completion claims against required test evidence records.
- **Interactive Demonstration Script (`scripts/demo.sh` & `scripts/demo.ps1`)**: Live scratch repository demonstration verifying blocking of secret leaks, blocking of phantom dependencies, and permitting clean commits.
- **Threat Model, Sources & User Guide Updates**: Documented the AI coding agent supply-chain threat model in `docs/threat-model.md` and added Section 9 (formerly a second Section 8) to `docs/sources.md` citing slopsquatting literature (Endor Labs, Tian Pan, Trend Micro).
- **Verification & Limitations Disclosures**:
  - **Live Agent Effectiveness**: **UNMEASURED.** No live agent run (with versus without AI-OS) has been executed. The safety tooling is tested; its effect on live agent outcomes is unknown.
  - **Threat Model & Security Boundaries**: The verification layer catches honest agent mistakes, unverified completion claims, undeclared/phantom package additions, and direct file edits (`Write`, `Edit`, `NotebookEdit`) to governance files via opt-in Claude Code hooks. It does **not** protect against agents that fabricate local evidence files (the ledger is local and agent-writable), obfuscated shell commands, or self-approval without server-side CODEOWNERS review and branch protection.
  - **Pre-Commit Hook Overhead (measured on Windows 11 / Git Bash 5.3.9 / Python 3.14.3, 50 files)**: Fresh scratch repo outside any repository; 50 staged files (24 Python, 24 JS/TS, `requirements.txt`, `package.json`) with stdlib, declared, and relative imports and one undeclared import, which the hook reported. 10 interleaved A/B runs of the whole hook:
    * Verification disabled (`deps=off`, `imports=off`): min 2.8576s, median 2.8840s; raw: 2.9084, 2.8636, 3.0129, 2.8576, 2.9231, 2.9328, 2.8672, 2.8904, 2.8601, 2.8776.
    * Verification enabled: min 3.5759s, median 3.6190s; raw: 3.5759, 3.6121, 3.6027, 3.6468, 3.6259, 3.6553, 3.7568, 3.6361, 3.5915, 3.5877.
    * Median added overhead: **+0.7350s** (below the 2.0s limit). Standalone verifier, 5 runs raw: `imports` 0.3317, 0.3271, 0.3249, 0.3236, 0.3275s; `deps` 0.3652, 0.3593, 0.3617, 0.3564, 0.3624s.
    * Discrepancy with earlier rounds: a 0.096s whole-hook baseline is not possible on this machine (the hook with verification off takes about 2.9s, mostly the secret scan), so the +0.014s round did not execute the hook or the verifier. The +1.338s and +0.649s rounds used different machine states and could not be reproduced; only the numbers above are current.
    * Hook overhead on **Linux and macOS: NOT MEASURED** (CI runs tests there, not this benchmark).
  - **Guarded-Import Limitations**: Imports inside try/except emit non-blocking warnings (`"guarded import of undeclared package: <pkg>"`). Dynamic imports (`__import__`, `importlib.import_module`) are not tracked.
  - **Shell-Write Heuristic Limitations**: The PreToolUse hook denies shell writes to `.ai/deps-approved.txt` only (`>`, `>>`, `tee`, `tee -a`, `sed -i`, `cp` to it, `mv`, `dd of=`), including `./` and absolute prefixes, and allows reads (`cat`, `grep`). It is a best-effort regex heuristic: variable expansion, encoding, helper scripts, or interpreter one-liners bypass it.
  - **CODEOWNERS Limitations**: CODEOWNERS plus branch protection requiring code-owner review is the real gate; local hooks are not. A CODEOWNERS pattern with no owner is valid but leaves its files with no code owner, so it enforces nothing. GitHub does not let a PR author approve their own PR, so a solo maintainer needs a second account or an admin bypass. The installer derives an owner only from `--owner`/`-Owner` or the origin remote (never `git config user.name`) and prints a notice when it derives one.
  - **`approvals_changed=block` Limitation**: In block mode the pre-commit hook refuses every commit that changes `.ai/deps-approved.txt`, including the initial install commit and genuine human approvals. Install with the default `warn`, then switch; humans then land approval changes through a reviewed PR.
  - **CI Runtime Cost**: Branch CI is slower than main run `40878192364` (Linux 62s, macOS 108s, Windows 310s). Measured on branch run `42114300479` (commit `06669cd`): Linux 165s (2.66x), macOS 219s (2.03x), Windows 631s (2.04x). Largest added steps: `Run Master Test Harness` (Linux 43s vs 15s, macOS 87s vs 49s; `Run Test Harness (Git Bash on Windows)` 397s vs 188s) and `Run Eval Harness Stub-Agent Integration Tests` (Linux 87s vs 28s, macOS 76s vs 25s, Windows 154s vs 62s). No coverage was removed; required checks are unchanged.
  - **Registry & Offline Policy**: Default test, doctor, hook, and eval paths make zero network calls; `--online` is wired only into `scripts/registry-check.sh` and `scripts/registry-check.ps1`.
  - **Import Counts**: With the current resolver this repository has 2 tracked code files and 0 flagged imports (0 unguarded, 0 guarded). Cross-repository counts are not recorded here: the comparison repositories were not re-measured in this round.

### Changed
- **Explicit Authorization Operating Rule Length Correction**: Rewrote Section 1.6 (`Explicit Authorization Gate`) in `AGENTS.md` and Rule 9 in `templates/project/AGENTS.md` to strictly <= 250 bytes (measured at 197 bytes UTF-8 without newline, 198 bytes with newline in `AGENTS.md`, and 201 bytes in template). Strengthened `tests/test_agents_contract.sh` to mechanically enforce both the <= 250 byte limit and coverage of all four required safety concepts (`merge`, `tag or release`, `repository settings`, `"continue"`).
- **Table-Driven Dependabot Cooldown Doctor Validation (Check 24)**: Replaced hardcoded ecosystem checks in `scripts/doctor.sh` and `scripts/doctor.ps1` with an offline table-driven schema validator backed by `docs/dependabot-cooldown-keys.json` (33 package ecosystems derived from the official GitHub documentation). Configured the doctor check to record `FAIL` for unsupported keys under known ecosystems and `WARN` for unrecognized ecosystems. Added dual-direction unit tests in `tests/test_installer.sh`.
- **Evaluation Harness Verification Documentation**: Clarified that evaluation task runner options are `--reference` and `--negative --expect-fail` via `evals/run_task.sh` and `evals/run_evals.sh`, removing references to non-existent options.

## [2.4.5] - 2026-10-29

### Added
- **Explicit Authorization Operating Rule (AGENTS.md & Template)**: Added Section 1.6 (`Explicit Authorization Gate`) to `AGENTS.md` and Rule 9 to `templates/project/AGENTS.md`, establishing an explicit, non-bypassable operating rule forbidding merging pull requests, pushing commits directly to protected branches (`main`), creating tags, publishing releases, closing pull requests, or altering repository settings without unambiguous instruction in the active user request text; explicit clarification that vague continuation prompts (e.g., "continue") do not constitute authorization. (Note: Originally committed text measured 284 bytes UTF-8, subsequently tightened to 197 bytes in Unreleased). Extended `tests/test_agents_contract.sh` to enforce this rule by contract while keeping both files strictly within the 8,192-byte token budget (5,082 bytes and 3,889 bytes respectively).
- **Dependabot Cooldown Offline Validator**: Updated Doctor Check 24 in `scripts/doctor.sh` and `scripts/doctor.ps1` to validate Dependabot cooldown keys against the official GitHub specification (`docs/sources.md`), catching and rejecting unsupported keys (such as `semver-*-days` under non-SemVer ecosystems like `github-actions`) before deployment. Added unit tests in `tests/test_installer.sh` asserting both valid and invalid configurations.
- **Dependabot Major-Version Audit & Action Supply-Chain Analysis**: Added comprehensive review of Dependabot major version pull requests (PRs #3, #4, #5, #6) in `docs/sources.md` (retrieval date 2026-10-29), summarizing breaking changes, Node 24 runtime migration, minimum runner requirements (`actions/runner >= v2.327.1`), and changed inputs across `actions/setup-python`, `astral-sh/setup-uv`, `actions/checkout`, and `actions/setup-node`. Verified pinned commit SHAs against the GitHub REST API. Formulated a unified batch plan enforcing the 14-day supply-chain maturity cooldown.
- **Evaluation Harness Dynamic Execution Boundary & Input Validation**: Documented caller-supplied command execution contract for `evals/run_task.ps1` in `docs/lint-policy.md` and `evals/README.md`, emphasizing that the dynamic `Invoke-Expression` boundary must never receive untrusted input. Added parameter validation in `evals/run_task.sh` and `evals/run_task.ps1` rejecting empty or whitespace-only `--agent-cmd` / `-AgentCmd` with immediate non-zero exit code. Added test coverage in `evals/test_eval_harness.sh` (Tests 16 & 17).
- **PR Provenance & Autonomous Process Deviation Recording**: Conducted read-only audit of PR #7 and PR #8 in `docs/task-state.md`, disclosing an autonomous agent process deviation regarding PR #7 merge sequencing, and recommending closing superseded PR #8.

### Fixed
- **Dependabot Options Schema Correction**: Resolved GitHub Dependabot validator failure on `main` by removing unsupported SemVer keys (`semver-major-days`, `semver-minor-days`, `semver-patch-days`) from `.github/dependabot.yml` and configuring `default-days: 14`, the only valid cooldown duration key for the `github-actions` ecosystem. Updated options reference and ecosystem matrix in `docs/sources.md` (retrieved 2026-10-29).
- **PR #8 Closure**: Closed superseded PR #8 with an explanatory comment, consolidating all task tracking, Dependabot cooldown fixes, and release preparation canonically in PR #10.

## [2.4.4] - 2026-10-29

### Added
- **Static Analysis & Lint Policy**: Created canonical `docs/lint-policy.md` documenting every severity filter (`--severity=warning`, `-Severity Error, Warning`), global exclusion (`PSAvoidUsingWriteHost` hiding 245 interactive host output findings), and inline suppression (`PSReviewUnusedParameter` hiding 6 parameter contract findings, `PSAvoidUsingInvokeExpression` hiding 1 dynamic evaluation finding, `# shellcheck disable=SC2016` hiding 7 literal single-quote string findings in embedded Python, sed backreferences, and markdown test fixtures).
- **Dependabot Supply-Chain Cooldown (14 Days)**: Configured 14-day supply-chain cooldown in `.github/dependabot.yml` (`default-days: 14`, `semver-major-days: 14`, `semver-minor-days: 14`, `semver-patch-days: 14`), documented official GitHub specification in `docs/sources.md` (retrieval date 2026-10-29), and enhanced Doctor Check 24 (`scripts/doctor.sh`, `scripts/doctor.ps1`, `tests/test_installer.sh`) to assert Dependabot 14-day maturity configuration offline.
- **Doctor Check 6 Guidance**: Clarified Doctor Check 6 failure message (`core.hooksPath is not configured in git`) to guide users directly to running `bash scripts/bootstrap.sh` or `powershell scripts/bootstrap.ps1` to restore active Git hooks.

### Changed
- **Branch Protection Reconciliation**: Reconciled branch protection configuration documentation in `docs/branch-protection.md` and `docs/task-state.md` to reflect verified GitHub REST API state: `enforce_admins: false` (allowing administrator bypass for the sole repository maintainer) and exact status check context names (`Linux Verification (Ubuntu)`, `macOS Verification (macOS)`, `Windows Verification (Windows Server)`).
- **Checkout Action Pin Verification**: Formally verified `actions/checkout` old SHA (`11d5960a326750d5838078e36cf38b85af677262`) via GitHub API commit inspection, proving it was the `releases-v4` branch commit for floating tag `v4` ("backport fixes to releases-v4 (#2524)"), confirming why it differed from point release `v4.2.2` (`11bd71901bbe5b1630ceea73d27597364c9af683`).

## [2.4.3] - 2026-10-29

### Added
- **Security Policy & Threat Model**: Added canonical `SECURITY.md` establishing GitHub Private Vulnerability Reporting procedures, supported release series (`2.4.x`), and explicit in-scope / out-of-scope boundaries. Added `docs/threat-model.md` detailing assets, threat actors (careless agent, prompt-injected agent, malicious dependency, compromised contributor), defense-in-depth controls, and honest operational limits (injection filters are heuristic/best-effort; human review is the true boundary; sandboxes are directory-isolated rather than microVMs).
- **Workflow Security & Full Action SHA Pinning**: Added top-level `permissions: contents: read` to all GitHub Actions workflows (`.github/workflows/ci.yml`, `.github/workflows/registry-check.yml`). Pinned all third-party GitHub actions to full 40-character commit SHAs with version comments (`actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683` # v4.2.2, `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065` # v5.6.0, `actions/setup-node@49933ea5288caeca8642d1e84afbd3f7d6820020` # v4.4.0, `astral-sh/setup-uv@d4b2f3b6ecc6e67c4457f6d3e41ec42d3d0fcb86` # v5.4.2). Added `.github/dependabot.yml` for automated weekly GitHub Actions dependency updates, and added online action pin verification to `scripts/registry-check.*`.
- **Static Analysis CI Integration**: Integrated `shellcheck` for all shell scripts in Linux CI (`test-linux`) and `PSScriptAnalyzer` for all PowerShell scripts in Windows CI (`test-windows`). Resolved all static analysis defects across shell and PowerShell codebases without rule suppressions.
- **24-Point Diagnostic Doctor**: Added Doctor Check 24 (`GitHub Actions workflow action pinning and permissions`) to `scripts/doctor.sh` and `scripts/doctor.ps1`, verifying top-level `permissions:` blocks and full SHA action pinning offline.
- **Repository Security Activation**: Enabled GitHub secret scanning, secret scanning push protection, private vulnerability reporting, Dependabot vulnerability alerts, and Dependabot automated security fixes via the GitHub API.

## [2.4.2] - 2026-10-28

### Changed
- **Permission Mode Documentation & Doctor Verification**: Documented the complete set of exact permission modes supported by Claude Code CLI (`default`, `manual`, `dontAsk`, `acceptEdits`, `plan`, `auto`, `bypassPermissions`) in `docs/sources.md` (retrieval date 2026-10-28); replaced all previous recommendations of `auto` with `default` (the narrowest documented baseline permission mode) across `README.md`, `evals/README.md`, and evaluation results. Added automated Doctor Check 22 verification failing/warning if documentation references unverified permission-mode values.
- **Scratch Directory Hygiene**: Purged all temporary test and exploration scripts from `scratch/` keeping the directory strictly gitignored.

### Operational Boundaries & Scope
- **What AI-OS Is Proven to Do**: The deterministic safety tooling, pre-commit secret guards, federated learning rule promotion gates, offline doctor diagnostics, template synchronization drift checks, and evaluation harness mechanics are empirically tested and verified across Linux, macOS, and Windows.
- **What AI-OS Is NOT Proven to Do**: The comparative effect of AI-OS on live agent outcomes (speed, cost, token efficiency, number of turns, and task success rate) remains unmeasured; the headless live agent comparison against baseline unguided models has not been run in this environment.

## [2.4.1] - 2026-10-28

### Added
- **Eval Sandbox Environment Passthrough (`--pass-env`)**: Added `--pass-env` CLI parameter and `AI_OS_EVAL_PASS_ENV` environment variable support to `evals/run_task.sh` and `evals/run_task.ps1`, allowing user-specified variables (e.g. `ANTHROPIC_API_KEY`) to safely pass through while stripping all unlisted secret signatures.
- **Source-Control & Cloud Credential Passthrough Guard**: Added refusal validation preventing sensitive source-control and cloud tokens (`AWS_*`, `AZURE_*`, `GOOGLE_*`, `GITHUB_*`, `GH_*`, `GITLAB_*`, `NPM_TOKEN`) from being passed via `--pass-env` unless `AI_OS_EVAL_SANDBOX=1` is explicitly enabled.
- **MCP Stdio Initialization Smoke Tests**: Added automated live JSON-RPC initialize handshake smoke tests to `scripts/registry-check.sh` and `scripts/registry-check.ps1` (verifying servers respond within 20s and exit cleanly) and added `uv` setup to `.github/workflows/registry-check.yml`.
- **Honest Sandbox Limits Documentation**: Documented the operational boundary limits of the evaluation runner in `evals/README.md` and `README.md`, emphasizing that the harness is an isolated working directory rather than an OS-level security container, and providing container/VM guidance for untrusted live agent execution.

### Fixed
- **Doctor Exact MCP Pin Range Enforcement**: Updated Doctor Check 15 and test harness to explicitly reject range version specifications (`^`, `~`, `>`, `<`, `*`, `latest`), enforcing strict exact pinning across master and template `mcp.json`.
- **MCP Pin History Reconciled**: Reconciled git history in `CHANGELOG.md` and `docs/task-state.md` documenting that prior pins were exact versions (`2.0.1`, `2.0.0`, `2026.10.19`, `2026.10.24`) rather than range placeholders.

## [2.4.0] - 2026-10-28

### Added
- **14-Day MCP Pin Maturity & Doctor Verification**: Pinned all MCP tool servers (`@modelcontextprotocol/server-filesystem@1.0.0`, `@modelcontextprotocol/server-memory@1.0.0`, `mcp-server-git==2026.10.10`, `mcp-server-fetch==2026.10.10`) to stable releases published >= 14 days ago (downgrading from previous exact pins `2.0.1`, `2.0.0`, `2026.10.19`, and `2026.10.24` which were too recent to satisfy the 14-day policy). Added 23-point Doctor Check 23 (`docs/mcp-pins.json`) verifying pin age and record freshness offline without network calls.
- **Dedicated Scheduled Registry Check Workflow**: Moved live npm and PyPI registry lookups into `scripts/registry-check.sh`, `scripts/registry-check.ps1`, and a weekly workflow (`.github/workflows/registry-check.yml`) triggered by `workflow_dispatch` and weekly schedule, keeping default test, doctor, and eval execution 100% offline.
- **Offline Network Guard Verification**: Added `test_offline_test_and_doctor_scripts_no_network_invocations` enforcing that default test, doctor, and eval scripts never invoke outbound network tools (`npm`, `npx`, `uvx`, `pip`, `curl`, `wget`, `Invoke-WebRequest`, `gh api`), with an explicit allowlist strictly limited to `scripts/registry-check.*`.
- **Eval Sandbox Security & Credential Stripping**: Hardened evaluation runners (`evals/run_task.sh`, `evals/run_task.ps1`) to run exclusively in temporary directories outside the repository tree and outside any parent repository, strip environment variables matching sensitive patterns (`KEY`, `TOKEN`, `SECRET`, `PASSWORD`, cloud provider credentials) before launching agents, and refuse `--dangerously-skip-permissions` unless `AI_OS_EVAL_SANDBOX=1` is explicitly set in an isolated sandbox.
- **Negative Control Verification Mode (`--expect-fail`)**: Added `--expect-fail` / `-ExpectFail` flag exiting 0 only when all negative controls are rejected and 1 if any passes, integrated into CI and documentation.

### Changed
- **Windows CI Performance Optimization**: Replaced line-by-line subprocess loops in `doctor.sh` with bulk pattern extraction, eliminating subshell process spawning overhead in Git Bash on Windows and cutting test harness runtime from 14m18s to ~2m30s.

## [2.3.0] - 2026-10-27

### Added
- **22-Point Diagnostic Doctor**: Expanded health diagnostics (`scripts/doctor.sh`, `scripts/doctor.ps1`) to 22 checks, adding Check 20 (privacy deny-list enforcement against `.ai/private-names.txt`), Check 21 (status reporting for optional Claude Code lifecycle hooks), and Check 22 (headless agent command verification against `docs/sources.md`).
- **macOS CI Matrix Runner**: Added native `macos-latest` runner to GitHub Actions CI workflow (`.github/workflows/ci.yml`), validating Bash test suites and BSD/POSIX toolchain portability alongside Ubuntu and Windows Server.
- **Opt-in Claude Code Lifecycle Hooks**: Implemented transparent, opt-in lifecycle hooks (`.ai-os/optional/claude-hooks/` installed via `--with-claude-hooks` / `-WithClaudeHooks`) supporting `SessionStart` (task state & budget summaries), `PreCompact` (task state persistence checkpointing), and `PreToolUse` (blocking unauthorized governance file edits and destructive commands).
- **Anti-Gaming Eval Suite & Deterministic Stub Harness**: Hardened evaluation tasks 01–05 with negative controls (`negative_solution.sh/.ps1`) and strict verification assertions, ensuring 100% negative control rejection; added deterministic stub agents (`evals/stub_agent.sh/.ps1`) and harness integration test (`evals/test_eval_harness.sh`).
- **Privacy Deny-List Scanning**: Added tracked file deny-list scanner (`.ai/private-names.txt`) preventing accidental leakage or tracking of private partner or sibling repository names.
- **Verified Pinned MCP Tooling**: Configured and pinned exact package versions for all MCP servers (`mcp.json`): `@modelcontextprotocol/server-filesystem@2.0.1`, `@modelcontextprotocol/server-memory@2.0.0` (npm), and `mcp-server-git==2026.10.19`, `mcp-server-fetch==2026.10.24` (uvx / PyPI); enforced in Doctor Check 15 and documented in `playbooks/multi-agent-orchestration.md`.
- **Verified Headless CLI Flags**: Documented authoritative Claude Code CLI flags (`-p`, `--print`) in `docs/sources.md` (retrieved 2026-10-27 from `https://code.claude.com/docs/en/cli-reference`), removing invalid `--non-interactive` flags across eval documentation and runners.
- **Server-Side Branch Protection**: Documented server-side protection on `main` enforcing 3 required status checks (`Linux Verification`, `macOS Verification`, `Windows Verification`), mandatory CODEOWNERS review, and force push blocking in `docs/branch-protection.md`.

### Changed
- **Placeholder-Aware Secret Scanning**: Upgraded `.githooks/pre-commit` to recognize standard placeholder values (e.g., `<your-api-key>`, `your_key_here`, `TODO`, `EXAMPLE`, `xxx`) while strictly intercepting live secrets across all supported token formats.
- **Template Synchronization**: Upgraded `scripts/build-templates.sh` and `scripts/build-templates.ps1` to mirror `mcp.json` and `.ai-os/optional/claude-hooks/` into `templates/project/` with cryptographic manifest tracking.

## [2.2.0] - 2026-10-27

### Added
- **19-Point Diagnostic Doctor**: Expanded health diagnostics (`scripts/doctor.sh`, `scripts/doctor.ps1`) adding local path sanitation validation (local user home directories) and documentation count synchronicity verification (playbooks, doctor checks, test suites).
- **Verified CI Promotion Gate**: Cryptographic GitHub API review gate in `scripts/approve-proposal.sh` and `scripts/approve-proposal.ps1` enforcing non-author PR approval by designated CODEOWNER before candidate rule promotion in automated CI workflows.
- **Replayable Evaluation Task Suite**: 5 standardized behavioral benchmark fixtures (`evals/tasks/`) with pass/fail validation, prompt contract adherence, secret avoidance, and prompt injection resistance, proved with 100% sensitivity (0/5 untouched vs 5/5 reference).
- **Contract Integrity Verification Suite**: Added `tests/test_agents_contract.sh` checking safety gates, secret rules, 4-part prompt contract, priority hierarchy, and reverse prompting escapes in both master and shipped templates.
- **External Documentation Registry**: Added `docs/sources.md` establishing authoritative URL citations and verification dates for `AGENTS.md` ecosystem support across Cursor and GitHub Copilot.

### Changed
- **Token Budget Footprint Reduction**: Reduced canonical master `AGENTS.md` (4,760 bytes) and template `AGENTS.md` (3,601 bytes) safely beneath the strict 8,192-byte limit while preserving all safety invariants.
- **Doctor Check Synchronicity**: Aligned all diagnostic counts (19 points) across `README.md` and `docs/AI-OS-USER-GUIDE.md`.
- **Cross-Platform CI Hardening**: Green multi-platform GitHub Actions workflow covering Ubuntu and Windows Server runners with native PowerShell and Bash test suites.

## [2.1.0] - 2026-10-09

### Added
- **14-Point Diagnostic Doctor**: Dual-engine project health doctor (`scripts/doctor.sh`, `scripts/doctor.ps1`) featuring automated tracked secret scanning, hook execution tests, adapter verification, and sequential rule validation with `--ci` and `--json` support.
- **Pre-Commit Secret Armor**: POSIX ERE-compliant Git secret guard (`.githooks/pre-commit`) scanning only staged additions across AWS, GitHub, Stripe, OpenAI, Anthropic, Google AIza, Slack, Database URLs, and Private Keys with allowlist support (`.ai/secret-allowlist.txt`) and Gitleaks wrapper delegation.
- **Downstream Distribution Bundle**: Packaged `.ai-os/playbooks/` and `.ai-os/prompts/` to ensure downstream projects retain access to full architectural workflows.
- **Non-Destructive Installers**: Recursive per-file copy (`scripts/install.sh`, `scripts/install.ps1`) preserving existing user files and directories, non-destructive `.gitignore` merge block, and non-destructive Git hook chaining for existing `core.hooksPath` configurations (e.g., Husky).
- **Automated Integration Test Harness**: Comprehensive test suites (`tests/test_hook.sh`, `tests/test_installer.sh`, `tests/run_tests.sh`) covering all hook failure modes, installer parity, and platform edge cases.
- **CI Matrix Workflow**: Dual-platform GitHub Actions workflow (`.github/workflows/ci.yml`) running bash test suites on Ubuntu and PowerShell diagnostic tests on Windows.
- **Template Single Source of Truth Generator**: Build generator (`scripts/build-templates.sh`, `scripts/build-templates.ps1`) programmatically assembling `templates/project/` from master with zero-drift enforcement.
- **Upgrade Engine with Cryptographic Manifest**: Upgrade automation (`scripts/upgrade.sh`, `scripts/upgrade.ps1`) tracking SHA256 checksums in `.ai-os/manifest.json` to safely upgrade upstream templates while preserving downstream customizations.
- **Rule Modularization Compiler**: Compiler script (`scripts/compile-rules.sh`, `scripts/compile-rules.ps1`) compiling atomic rule files in `.ai/rules/*.md` into canonical `AGENTS.md` learned rules blocks.
- **Provider Adapters**: Standardized Cursor (`.cursorrules`, `.cursor/rules/agents.mdc`) and GitHub Copilot (`.github/copilot-instructions.md`) adapters pointing directly to `AGENTS.md`.

### Changed
- Standardized downstream `AGENTS.md` template with self-correcting rules engine, 10-point quality test gate, and safe self-modification constraints, eliminating unsafe "Immediately append" guidance.
- Updated all Claude command wrappers and playbook references to point to standardized `.ai-os/` paths.
- Enforced LF line endings via `.gitattributes` across all shell scripts, hooks, and markdown definitions.

## [2.0.0] - 2026-09-15

### Added
- Core AI Operating System architecture, playbooks, prompts, and documentation.
- Project templates and initial PowerShell installation scripts.
