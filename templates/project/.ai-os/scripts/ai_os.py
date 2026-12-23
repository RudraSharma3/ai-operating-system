#!/usr/bin/env python3
"""
AI-OS command line (scripts/ai_os.py). Standard library only, Python 3.9+.

  scan        read-only readiness audit of any repository (text, JSON, HTML report)
  ci          pull request gate: secrets, dependencies, imports, governance changes
  install     install AI-OS into a repository
  upgrade     upgrade an existing install
  uninstall   remove AI-OS, keeping every file the project customized
  doctor      health check of an installed repository
  wire-hooks  connect the commit guard without disabling existing hooks (used by install)

No command makes a network call.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import hashlib
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True  # never leave __pycache__ in a client repository
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ai_os_verify as verify  # noqa: E402

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".next", "out", "coverage", "vendor"}
MAX_SCAN_BYTES = 1_000_000
GUARD_START = "# AI-OS guard (start)"
GUARD_END = "# AI-OS guard (end)"
GUARD_BLOCK = (GUARD_START + "\n"
               'if [ -f .githooks/pre-commit ]; then bash .githooks/pre-commit "$@" || exit 1; fi\n'
               + GUARD_END + "\n")
LEGACY_CHAIN = re.compile(
    r"\n?# AI-OS Pre-Commit Guard Chained Delegation\n\[ -f \.githooks/pre-commit \] && \.githooks/pre-commit \"\$@\"\n?")


# --------------------------------------------------------------------------- helpers

def git(args: list, cwd: str, check: bool = False) -> "subprocess.CompletedProcess":
    return subprocess.run(["git"] + args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace", check=check)


def read_text(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def write_text(path: str, content: str) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def show(target: str, ref: str, path: str):
    """Content of path at a git ref, or None when it does not exist there."""
    res = git(["show", f"{ref}:{path}"], target)
    return res.stdout if res.returncode == 0 else None


def list_files(target: str) -> list:
    """Tracked files, or every file outside build and dependency folders when not a git repository."""
    res = git(["ls-files", "-z"], target)
    if res.returncode == 0:
        return [p for p in res.stdout.split("\0") if p and "node_modules" not in p.split("/")]
    found = []
    for root, dirs, files in os.walk(target):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        found.extend(os.path.relpath(os.path.join(root, f), target).replace(os.sep, "/") for f in files)
    return sorted(found)


# --------------------------------------------------------------------------- secrets

def bundled_patterns() -> str:
    for base in (os.path.dirname(SCRIPT_DIR), os.path.dirname(os.path.dirname(SCRIPT_DIR))):
        content = read_text(os.path.join(base, ".ai", "secret-patterns.txt"))
        if content:
            return content
    return ""


def parse_patterns(content: str) -> list:
    patterns = []
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        name, pattern = line.split("|", 1)
        try:
            patterns.append((name.strip(), re.compile(pattern.strip())))
        except re.error:
            sys.stderr.write(f"Warning: ignored invalid secret pattern '{name.strip()}'\n")
    return patterns


def parse_allowlist(content: str) -> list:
    return [tok for tok in (line.split("#")[0].strip() for line in content.splitlines()) if tok]


def is_placeholder(token: str) -> bool:
    t = token.strip().lower()
    return (not t or t in {"changeme", "password", "example", "xxx", "pass", "user", "root", "admin", "null", "none", "secret"}
            or t.startswith(("your_", "your-")) or bool(re.search(r"^x+$|^\*+$|<[^>]+>|\$\{[^}]+\}|^\$[a-z_]\w*$|^\{[^}]*\}$|^%s$|^%\(\w+\)s$", t)))


# Hosts reserved for documentation (RFC 2606), so a URL pointing at them is an example.
EXAMPLE_HOST = re.compile(r"(^|\.)(example\.(com|org|net|edu)|example|test|invalid)$", re.I)


def find_secrets(line: str, patterns: list, allowlist: list, skip_example_hosts: bool = False) -> list:
    """Names of the credential types on a line. Never returns the matched value.

    The gate stays as strict as the commit hook; only the audit skips example hosts."""
    if len(line) > 20_000:
        line = line[:20_000]
    if any(tok in line for tok in allowlist):
        return []
    names = []
    for name, rx in patterns:
        for m in rx.finditer(line):
            if "database" in name.lower():
                parts = re.search(r"://([^:@\s]+):([^@\s]+)@([a-zA-Z0-9.-]+)", m.group(0))
                if parts and (is_placeholder(parts.group(2)) or is_placeholder(parts.group(3))
                              or (skip_example_hosts and EXAMPLE_HOST.search(parts.group(3))) or (
                        parts.group(3).lower() in ("localhost", "127.0.0.1", "host")
                        and parts.group(1).lower() in ("user", "username", "root", "admin", "postgres")
                        and parts.group(2).lower() in ("user", "pass", "password", "admin", "root", "postgres"))):
                    continue
            names.append(name)
            break
    return names


def is_secret_config(path: str) -> bool:
    return path.endswith((".ai/secret-patterns.txt", ".githooks/pre-commit"))


def is_env_file(path: str) -> bool:
    base = path.rsplit("/", 1)[-1]
    return bool(re.match(r"^\.env($|\.)", base)) and not re.match(r"^\.env\.(example|sample|template|dist)$", base)


def added_lines(diff: str):
    """Yield (path, line_number, text) for added lines of a -U0 diff, using the hunk line counts."""
    path, number, removed, added = "", 0, 0, 0
    for line in diff.split("\n"):
        if removed > 0 and line.startswith("-"):
            removed -= 1
        elif added > 0 and line.startswith("+"):
            yield path, number, line[1:].rstrip("\r")
            number += 1
            added -= 1
        elif line.startswith("+++ "):
            path = line[4:].rstrip("\t\r").strip('"')
            path = path[2:] if path.startswith("b/") else path
        else:
            hunk = re.match(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            if hunk:
                removed = int(hunk.group(1) or 1)
                number = int(hunk.group(2))
                added = int(hunk.group(3) or 1)


# --------------------------------------------------------------------------- hooks

def chain_guard(hook: str) -> str:
    """Make an existing or missing pre-commit hook run the AI-OS guard first."""
    content = read_text(hook)
    if ".githooks/pre-commit" in content:
        return f"  = AI-OS guard already chained in {hook}"
    if not content:
        os.makedirs(os.path.dirname(hook), exist_ok=True)
        write_text(hook, "#!/bin/sh\n" + GUARD_BLOCK)
        message = f"  + Created {hook} with AI-OS guard"
    else:
        first, _, rest = content.partition("\n")
        if not first.startswith("#!"):
            write_text(hook, GUARD_BLOCK + content)
        elif re.search(r"\b(ba|da|z|k)?sh\b", first):
            write_text(hook, first + "\n" + GUARD_BLOCK + rest)
        else:
            # Not a shell script: keep it byte for byte and call it from a wrapper.
            original = hook + ".before-ai-os"
            if os.path.exists(original):
                return f"  ! {original} already exists. Guard NOT armed: add .githooks/pre-commit to {hook} by hand."
            os.replace(hook, original)
            write_text(hook, "#!/bin/sh\n" + GUARD_BLOCK + 'exec "$0.before-ai-os" "$@"\n')
        message = f"  + Chained AI-OS guard into {hook} (existing hook still runs)"
    with contextlib.suppress(OSError):
        os.chmod(hook, 0o755)
    return message


def pre_commit_location(target: str):
    """Return (configured hooksPath or None, path of the pre-commit file git will run)."""
    configured = git(["config", "core.hooksPath"], target).stdout.strip() or None
    if configured:
        directory = os.path.join(target, os.path.expanduser(configured))
        normalized = configured.replace("\\", "/").rstrip("/")
        # husky 9 regenerates .husky/_ on install; the project-owned hook is .husky/pre-commit.
        if normalized.endswith(".husky/_"):
            directory = os.path.dirname(directory.rstrip("/\\"))
    else:
        directory = os.path.join(target, git(["rev-parse", "--git-path", "hooks"], target).stdout.strip())
    return configured, os.path.join(directory, "pre-commit")


def wire_git_hooks(target: str) -> bool:
    top = git(["rev-parse", "--show-toplevel"], target)
    if top.returncode != 0:
        print("  ! Not a git repository: commit guard NOT armed. Run 'git init', then install again.")
        return False
    if os.path.realpath(top.stdout.strip()) != os.path.realpath(target):
        print(f"  ! Target is a subfolder of {top.stdout.strip()}: commit guard NOT armed. Install at the repository root.")
        return False
    guard = os.path.join(target, ".githooks", "pre-commit")
    if not os.path.isfile(guard):
        print("  ! .githooks/pre-commit is missing: commit guard NOT armed.")
        return False
    with contextlib.suppress(OSError):
        os.chmod(guard, 0o755)
    configured, hook = pre_commit_location(target)
    if configured and configured.rstrip("/") == ".githooks":
        print("  = core.hooksPath is already .githooks")
        return True
    if not configured:
        directory = os.path.dirname(hook)
        active = [f for f in (os.listdir(directory) if os.path.isdir(directory) else []) if not f.endswith(".sample")]
        if not active:
            git(["config", "core.hooksPath", ".githooks"], target, check=True)
            print("  + Set core.hooksPath to .githooks")
            return True
        print(f"  i Existing git hooks found ({', '.join(sorted(active))}). Keeping them active.")
    else:
        print(f"  i Detected existing core.hooksPath='{configured}'. Preserving it.")
    message = chain_guard(hook)
    print(message)
    return "NOT armed" not in message


def guard_is_armed(target: str) -> bool:
    if not os.path.isfile(os.path.join(target, ".githooks", "pre-commit")):
        return False
    configured, hook = pre_commit_location(target)
    if configured and configured.rstrip("/") == ".githooks":
        return True
    return ".githooks/pre-commit" in read_text(hook)


def merge_claude_settings(target: str, source: str) -> None:
    """Add AI-OS hook entries to .claude/settings.json without removing anything already there."""
    path = os.path.join(target, ".claude", "settings.json")
    ours = json.loads(read_text(source))
    if not os.path.isfile(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write_text(path, json.dumps(ours, indent=2) + "\n")
        print("  + Configured Claude Code settings in .claude/settings.json")
        return
    try:
        current = json.loads(read_text(path))
        hooks = current.setdefault("hooks", {})
        for event, entries in ours["hooks"].items():
            existing = hooks.setdefault(event, [])
            known = {h.get("command") for e in existing for h in e.get("hooks", [])}
            existing.extend(e for e in entries if not any(h["command"] in known for h in e["hooks"]))
    except (ValueError, AttributeError, TypeError):
        write_text(path + ".ai-os-update", json.dumps(ours, indent=2) + "\n")
        print("  ! .claude/settings.json could not be read, so it was left alone. Merge .claude/settings.json.ai-os-update by hand.")
        return
    if json.loads(read_text(path)) == current:
        print("  = .claude/settings.json already has the AI-OS hooks")
        return
    shutil.copy2(path, path + ".before-ai-os")
    write_text(path, json.dumps(current, indent=2) + "\n")
    print("  + Merged AI-OS hooks into .claude/settings.json (original saved as settings.json.before-ai-os)")


def cmd_wire_hooks(args: argparse.Namespace) -> int:
    target = os.path.abspath(args.target)
    if args.claude_settings:
        merge_claude_settings(target, args.claude_settings)
        return 0
    if args.check:
        return 0 if guard_is_armed(target) else 1
    return 0 if wire_git_hooks(target) else 1


# --------------------------------------------------------------------------- uninstall

def file_hash(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read().replace(b"\r\n", b"\n")).hexdigest()


def cmd_uninstall(args: argparse.Namespace) -> int:
    target = os.path.abspath(args.target)
    dry = args.dry_run
    manifest_path = os.path.join(target, ".ai-os", "manifest.json")
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            files = json.load(f)["files"]
    except (OSError, ValueError, KeyError):
        sys.stderr.write(f"No readable AI-OS manifest at {manifest_path}. Nothing was changed.\n")
        return 1
    if os.path.isfile(os.path.join(target, "templates", "project", ".ai-os", "manifest.json")):
        sys.stderr.write("This is the AI-OS source repository, not an install. Nothing was changed.\n")
        return 1

    removed, kept = [], []

    def remove(rel: str) -> None:
        removed.append(rel)
        if not dry:
            os.remove(os.path.join(target, rel))

    root = os.path.realpath(target) + os.sep
    for rel, digest in sorted(files.items()):
        path = os.path.join(target, rel)
        # The manifest is a file in the repository, so never follow it outside the target.
        if not os.path.realpath(path).startswith(root) or os.path.islink(path) or not os.path.isfile(path):
            continue
        (remove(rel) if file_hash(path) == digest else kept.append(rel))
    remove(".ai-os/manifest.json")

    # Claude Code hook scripts are copies of files shipped in the install.
    for name in ("session-start", "pre-compact", "pre-tool-use"):
        for ext in ("sh", "ps1"):
            rel = f".claude/hooks/{name}.{ext}"
            path = os.path.join(target, rel)
            if os.path.isfile(path):
                shipped = files.get(f".ai-os/optional/claude-hooks/{name}.{ext}")
                (remove(rel) if file_hash(path) == shipped else kept.append(rel))
    settings = os.path.join(target, ".claude", "settings.json")
    if os.path.isfile(settings):
        with contextlib.suppress(ValueError, AttributeError):
            data = json.loads(read_text(settings))
            before = json.dumps(data)
            hooks = data.get("hooks", {})
            for event in list(hooks):
                hooks[event] = [e for e in hooks[event] if not any(re.search(
                    r"\.claude/hooks/(session-start|pre-compact|pre-tool-use)\.sh", h.get("command", "")) for h in e.get("hooks", []))]
                if not hooks[event]:
                    del hooks[event]
            if not hooks:
                data.pop("hooks", None)
            if not data:
                remove(".claude/settings.json")
            elif json.dumps(data) != before:
                print("  ~ .claude/settings.json: AI-OS hook entries removed")
                if not dry:
                    write_text(settings, json.dumps(data, indent=2) + "\n")

    if git(["rev-parse", "--git-dir"], target).returncode == 0:
        configured, hook = pre_commit_location(target)
        if configured and configured.rstrip("/") == ".githooks":
            print("  ~ core.hooksPath unset")
            if not dry:
                git(["config", "--unset", "core.hooksPath"], target)
        content = read_text(hook)
        cleaned = LEGACY_CHAIN.sub("\n", content.replace(GUARD_BLOCK, ""))
        if cleaned != content:
            print(f"  ~ {hook}: AI-OS guard removed")
            original = hook + ".before-ai-os"
            if not dry:
                if os.path.isfile(original):
                    os.replace(original, hook)
                elif cleaned.strip() in ("", "#!/bin/sh"):
                    os.remove(hook)
                else:
                    write_text(hook, cleaned)

    ignore = os.path.join(target, ".gitignore")
    content = read_text(ignore)
    cleaned = re.sub(r"\n?# --- AI-OS START ---\n.*?# --- AI-OS END ---\n?", "", content, flags=re.DOTALL)
    if cleaned != content:
        print("  ~ .gitignore: AI-OS block removed")
        if not dry:
            write_text(ignore, cleaned)

    if not dry:
        for rel in removed:
            folder = os.path.dirname(os.path.join(target, rel))
            while folder.startswith(root.rstrip(os.sep) + os.sep) or folder.startswith(target + os.sep):
                try:
                    os.rmdir(folder)
                except OSError:
                    break
                folder = os.path.dirname(folder)

    print(f"{'Would remove' if dry else 'Removed'} {len(removed)} unmodified AI-OS files.")
    if kept:
        print(f"Kept {len(kept)} files that were customized or belong to the project:")
        for rel in kept:
            print(f"  = {rel}")
    print("Review by hand if present: .github/CODEOWNERS entries, .ai/evidence/, .ai/private-names.txt")
    return 0


# --------------------------------------------------------------------------- ci gate

GOVERNANCE = re.compile(
    r"^(AGENTS\.md|CLAUDE\.md|GEMINI\.md|CODEX\.md|\.ai/(rules/.*|deps-approved\.txt|verify\.conf|secret-[a-z]+\.txt|import-aliases\.txt)"
    r"|\.ai-os/scripts/.*|\.githooks/.*|\.claude/(settings.*\.json|hooks/.*)|\.github/(workflows/.*|CODEOWNERS)|CODEOWNERS|\.?mcp\.json)$")


def escape_annotation(text: str, is_property: bool = False) -> str:
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if is_property else text


def cmd_ci(args: argparse.Namespace) -> int:
    target = os.path.abspath(args.target)
    head = args.head
    merge_base = git(["merge-base", args.base, head], target)
    if merge_base.returncode != 0:
        sys.stderr.write(f"Cannot compare {args.base} with {head}. Check out full history (fetch-depth: 0) and pass a valid base.\n")
        return 2
    base = merge_base.stdout.strip()
    findings = []

    def add(level: str, check: str, message: str, path: str = "", line: int = 0) -> None:
        findings.append({"level": level, "check": check, "message": message, "path": path, "line": line})

    # Policy comes from the base commit, so a pull request cannot relax the rules it is judged by.
    def policy(path: str) -> str:
        content = show(target, base, path)
        if content is None:
            content = show(target, head, path)
        return content or ""

    config = {"deps": "block", "imports": "warn", "approvals_changed": "warn"}
    for line in policy(".ai/verify.conf").splitlines():
        key, sep, value = line.partition("=")
        if sep and not line.strip().startswith("#"):
            config[key.strip()] = value.strip().lower()

    changed_out = git(["diff", "--no-renames", "--name-status", "-z", base, head], target).stdout.split("\0")
    changed = dict(zip(changed_out[1::2], changed_out[0::2]))
    present = [p for p, status in changed.items() if status != "D"]

    for path in present:
        if is_env_file(path):
            add("error", "secrets", "Environment file must not be committed. Remove it and rotate anything it contained.", path)

    patterns = parse_patterns(policy(".ai/secret-patterns.txt") or bundled_patterns())
    if not patterns:
        add("error", "secrets", "No secret patterns available, so the secret check could not run.")
    allowlist = parse_allowlist(policy(".ai/secret-allowlist.txt"))
    diff = git(["-c", "core.quotePath=false", "diff", "--no-renames", "--no-color", "--no-ext-diff",
                "--src-prefix=a/", "--dst-prefix=b/", "-U0", base, head], target).stdout
    for path, number, text in added_lines(diff):
        if is_secret_config(path):
            continue
        for name in find_secrets(text, patterns, allowlist):
            add("error", "secrets", f"{name} found. Remove it, rotate it, and load it from the environment.", path, number)

    if config["deps"] != "off":
        level = "error" if config["deps"] == "block" else "warning"
        before = verify.get_manifest_deps_from_git_ref(target, base)
        after = verify.get_manifest_deps_from_git_ref(target, head)
        approvals_file = ".ai/deps-approved.txt"
        base_approved = verify.parse_approvals(show(target, base, approvals_file) or "")
        head_approved = verify.parse_approvals(show(target, head, approvals_file) or "")
        for eco in ("python", "npm"):
            for package in sorted(after[eco] - before[eco]):
                key = f"{eco}:{package}"
                if key in base_approved:
                    continue
                if key in head_approved:
                    strict = config["approvals_changed"] == "block"
                    add("error" if strict else "warning", "dependencies",
                        f"{key} is approved only inside this pull request. A code owner must confirm it.", approvals_file)
                else:
                    add(level, "dependencies", f"New dependency {key} has no entry in {approvals_file}.")

    sources = [p for p in present if re.search(r"\.(py|js|jsx|ts|tsx|mjs|cjs)$", p) and os.path.isfile(os.path.join(target, p))]
    if config["imports"] != "off" and sources:
        result = undeclared_imports(target, sources)
        for item in result:
            add("error" if config["imports"] == "block" else "warning", "imports",
                f"'{item['import']}' is imported but not declared in a manifest.", item["file"])

    governed = sorted(p for p in changed if GOVERNANCE.match(p))
    if governed:
        add("warning", "governance", "Agent rules or guardrails changed, needs a human review: " + ", ".join(governed))

    errors = sum(f["level"] == "error" for f in findings)
    if args.json:
        print(json.dumps({"status": "FAIL" if errors else "PASS", "base": base, "files_changed": len(changed), "findings": findings}, indent=2))
    else:
        print(f"AI-OS gate: {len(changed)} files changed since {base[:12]}")
        for f in findings:
            where = f"{f['path']}:{f['line']}" if f["line"] else f["path"]
            print(f" [{'FAIL' if f['level'] == 'error' else 'WARN'}] {f['check']}: {(where + ' - ') if where else ''}{f['message']}")
            if os.environ.get("GITHUB_ACTIONS") == "true":
                props = f"title=AI-OS {f['check']}"
                if f["path"]:
                    props += f",file={escape_annotation(f['path'], True)}" + (f",line={f['line']}" if f["line"] else "")
                print(f"::{f['level']} {props}::{escape_annotation(f['message'])}")
        print(f"Result: {'FAIL' if errors else 'PASS'} ({errors} blocking, {len(findings) - errors} warnings)")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as out:
            out.write(f"## AI-OS gate: {'failed' if errors else 'passed'}\n\n")
            out.write(f"{len(changed)} files changed, {errors} blocking, {len(findings) - errors} warnings.\n\n")
            if findings:
                out.write("| Level | Check | Where | Finding |\n|---|---|---|---|\n")
                for f in findings:
                    where = f"{f['path']}:{f['line']}" if f["line"] else f["path"]
                    cells = [f["level"], f["check"], where, f["message"]]
                    out.write("| " + " | ".join(html.escape(c).replace("|", "\\|").replace("\n", " ") for c in cells) + " |\n")
    return 1 if errors else 0


def undeclared_imports(target: str, files=None) -> list:
    """Run the import check and return its unguarded findings."""
    ns = argparse.Namespace(target=target, aliases=None, json=True,
                            files=[os.path.join(target, f) for f in files] if files is not None else None)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        verify.cmd_imports(ns)
    found = json.loads(out.getvalue())["undeclared"]
    return [dict(i, file=i["file"].replace(os.sep, "/")) for i in found if not i["guarded"]]


# --------------------------------------------------------------------------- scan

AREAS = ["Secrets", "Dependencies", "Agent control", "Merge gate", "Delivery basics"]


def singular(text: str) -> str:
    """'1 imports are not declared' -> '1 import is not declared'."""
    verbs = {"are": "is", "do": "does", "use": "uses", "run": "runs"}
    text = re.sub(r"\b1 (possible credential|file|environment file|import|manifest|workflow|action|MCP server|test file|source file|unpinned package)s\b", r"1 \1", text)
    return re.sub(r"\b(1 (?:environment file|import|workflow|action|MCP server|file)) (are|do|use|run)\b", lambda m: f"{m.group(1)} {verbs[m.group(2)]}", text)


class Scan:
    def __init__(self, target: str):
        self.target = target
        self.files = list_files(target)
        self.checks: list = []

    def read(self, path: str) -> str:
        return read_text(os.path.join(self.target, path))

    def add(self, area: str, title: str, weight: int, status: str, detail: str, why: str, fix: str = "", evidence=(), critical=False) -> None:
        self.checks.append({"area": area, "title": title, "weight": weight, "status": status, "detail": singular(detail),
                            "why": why, "fix": fix if status in ("fail", "warn") else "",
                            "evidence": list(evidence)[:12], "more": max(0, len(list(evidence)) - 12),
                            "critical": critical and status == "fail"})

    def score(self) -> int:
        counted = [c for c in self.checks if c["status"] != "na"]
        total = sum(c["weight"] for c in counted)
        value = {"pass": 1.0, "warn": 0.5, "fail": 0.0}
        return int(sum(c["weight"] * value[c["status"]] for c in counted) * 100 / total) if total else 0


def is_test_path(path: str) -> bool:
    return bool(re.search(r"(^|/)(tests?|__tests__|spec|fixtures?|e2e|sandbox|examples?|docs_src)(/|$)|(^|/)test_[^/]+$|[._-](test|spec)\.[a-z]+$", path, re.I))


def scan_secrets(s: Scan, history: bool) -> None:
    patterns = parse_patterns(s.read(".ai/secret-patterns.txt") or bundled_patterns())
    allowlist = parse_allowlist(s.read(".ai/secret-allowlist.txt"))
    real, in_tests, skipped = [], [], 0
    for path in s.files:
        full = os.path.join(s.target, path)
        if is_secret_config(path) or os.path.islink(full) or not os.path.isfile(full):
            continue
        if os.path.getsize(full) > MAX_SCAN_BYTES:
            skipped += 1
            continue
        with open(full, "rb") as f:
            raw = f.read()
        if b"\0" in raw[:8000]:
            continue
        for number, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
            for name in find_secrets(line, patterns, allowlist, True):
                (in_tests if is_test_path(path) else real).append(f"{path}:{number} ({name})")
    note = f" {skipped} files over 1 MB were not read." if skipped else ""
    status = "fail" if real or not patterns else "warn" if in_tests else "pass"
    detail = (f"{len(real)} possible credentials in tracked files" + (f", plus {len(in_tests)} in tests and examples." if in_tests else ".") if real or in_tests
              else f"No known credential format found in {len(s.files)} files.") if patterns else "No patterns available."
    s.add("Secrets", "No credentials in the code", 20, status, detail + note,
          "Anyone with read access to the code can use a committed key.",
          "Rotate each credential first, then move it to an environment variable or secret manager.", real + in_tests, critical=True)

    env = [p for p in s.files if is_env_file(p)]
    live = [p for p in env if not is_test_path(p)]
    s.add("Secrets", "No environment files committed", 10, "fail" if live else "warn" if env else "pass",
          f"{len(env)} environment files are tracked." if env else "No .env files are tracked.",
          "Environment files usually hold live credentials.",
          "Remove them with 'git rm --cached', add .env to .gitignore, and rotate the contents.", env, critical=True)

    ignored = git(["check-ignore", "-q", "--no-index", ".env"], s.target).returncode == 0
    s.add("Secrets", "Environment files are ignored", 5, "pass" if ignored else "fail",
          ".env is ignored by git." if ignored else ".env is not ignored by git.",
          "One careless 'git add .' would commit local credentials.", "Add .env and .env.* to .gitignore.")

    if history:
        log = subprocess.Popen(["git", "-c", "core.quotePath=false", "log", "--all", "-p", "-U0", "--no-color", "--no-ext-diff",
                                "--no-renames", "--format=%x00commit %h"], cwd=s.target, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace")
        hits, commit, path = {}, "", ""
        for line in log.stdout:
            if line.startswith("\0commit "):
                commit = line[8:].strip()
            elif line.startswith("+++ "):
                path = line[4:].strip()
                path = path[2:] if path.startswith("b/") else path
            elif line.startswith("+") and not is_secret_config(path):
                for name in find_secrets(line[1:], patterns, allowlist, True):
                    hits.setdefault((path, name), commit)
        failed = log.wait() != 0
        evidence = [f"{path} ({name}, commit {commit})" for (path, name), commit in sorted(hits.items())]
        s.add("Secrets", "No credentials in git history", 10, "na" if failed else "fail" if hits else "pass",
              "History could not be read." if failed else f"{len(hits)} possible credentials in past commits." if hits else "No known credential format in any commit.",
              "Deleting a key from the latest version does not remove it from history.",
              "Rotate each credential. Rewriting history is optional once the key is dead.", evidence, critical=True)


def scan_dependencies(s: Scan) -> None:
    names = {p.rsplit("/", 1)[-1] for p in s.files}
    problems, manifests = [], 0
    npm_locks = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lockb", "bun.lock", "npm-shrinkwrap.json"}
    python_locks = {"uv.lock", "poetry.lock", "pdm.lock", "Pipfile.lock"}
    for path in s.files:
        base = path.rsplit("/", 1)[-1]
        if base == "package.json" and verify.parse_package_json(s.read(path))[0]:
            manifests += 1
            if not names & npm_locks:
                problems.append(f"{path}: no lockfile")
        elif verify.is_requirements_file(path) and verify.parse_requirements_txt(s.read(path)):
            manifests += 1
            loose = [ln.strip() for ln in s.read(path).splitlines()
                     if re.match(r"^\s*[A-Za-z0-9]", ln) and "==" not in ln and "@" not in ln]
            if loose and not names & python_locks:
                problems.append(f"{path}: {len(loose)} unpinned packages")
        elif base == "pyproject.toml" and verify.parse_pyproject_toml(s.read(path)):
            manifests += 1
            if not names & python_locks and not any(verify.is_requirements_file(p) for p in s.files):
                problems.append(f"{path}: no lockfile")
    s.add("Dependencies", "Versions are locked", 8, "na" if not manifests else "fail" if problems else "pass",
          "No npm or Python dependencies found." if not manifests else f"{len(problems)} of {manifests} dependency files not locked." if problems else f"All {manifests} manifests are locked.",
          "Without a lockfile, each install can pull different, untested code.", "Commit a lockfile, or pin exact versions.", problems)

    workflows = "\n".join(s.read(p) for p in s.files if re.match(r"^\.github/workflows/.+\.ya?ml$", p))
    gate = (".ai/deps-approved.txt" in s.files and "ai_os.py" in workflows) or "dependency-review-action" in workflows
    partial = ".ai/deps-approved.txt" in s.files
    s.add("Dependencies", "New packages are reviewed before merge", 8, "na" if not manifests else "pass" if gate else "warn" if partial else "fail",
          "No dependencies to review." if not manifests else "A pull request check covers new packages." if gate else "Checked on developer machines only." if partial else "Nothing stops a new package from being merged unreviewed.",
          "Coding agents sometimes invent package names, and attackers register those names.",
          "Require an approval entry for each new package and check it on every pull request.")

    try:
        missing = undeclared_imports(s.target)
    except Exception as exc:  # a scan must finish even if one source file defeats the parser
        s.add("Dependencies", "Imports match declared packages", 6, "na", f"Could not run: {type(exc).__name__}.", "")
        missing = None
    if missing is not None:
        evidence = [f"{i['file']}: {i['import']}" for i in missing]
        s.add("Dependencies", "Imports match declared packages", 6, "warn" if missing else "pass",
              f"{len(missing)} imports are not declared in a manifest. Some may be false positives." if missing else "Every Python and JavaScript import is declared.",
              "Undeclared imports break clean installs and can hide invented packages.", "Declare each package, or remove the import.", evidence)

    configs = [p for p in s.files if p.rsplit("/", 1)[-1] in ("mcp.json", ".mcp.json")]
    loose = []
    for path in configs:
        with contextlib.suppress(ValueError, AttributeError):
            for name, server in json.loads(s.read(path)).get("mcpServers", {}).items():
                command = os.path.basename(str(server.get("command", "")))
                spec = next((a for a in map(str, server.get("args", [])) if not a.startswith("-")), "")
                if command in ("npx", "bunx", "uvx") and not re.search(r".(@|==)\d", spec):
                    loose.append(f"{path}: {name}")
    s.add("Dependencies", "Agent tool servers are pinned", 4, "na" if not configs else "fail" if loose else "pass",
          "No MCP servers configured." if not configs else f"{len(loose)} MCP servers run whatever version is latest." if loose else "Every MCP server has an exact version.",
          "An unpinned tool server runs new third-party code on developer machines without review.", "Pin an exact version for each server.", loose)


def scan_agents(s: Scan) -> None:
    known = ["AGENTS.md", "CLAUDE.md", "GEMINI.md", "CODEX.md", ".cursorrules", ".windsurfrules", ".github/copilot-instructions.md"]
    present = [p for p in s.files if p in known or p.startswith(".cursor/rules/")]
    s.add("Agent control", "Agents have written instructions", 8, "pass" if present else "fail",
          f"Found {', '.join(present[:4])}." if present else "No instruction file for any coding agent.",
          "Without instructions, every session guesses the project's conventions.", "Add an AGENTS.md with conventions, commands and limits.")
    stray = [p for p in present if p != "AGENTS.md" and "AGENTS.md" not in s.read(p)]
    drift = len(present) > 1 and bool(stray)
    s.add("Agent control", "All agents share one set of rules", 4, "na" if len(present) < 2 else "warn" if drift else "pass",
          "Only one instruction file." if len(present) == 1 else "No instruction files." if not present else f"{len(stray)} files do not point to AGENTS.md." if drift else "Every tool file points to AGENTS.md.",
          "Separate copies drift apart, so different tools follow different rules.", "Keep the rules in AGENTS.md and make the other files point to it.", stray)

    risky, configs = [], [p for p in s.files if re.match(r"^\.claude/settings(\.local)?\.json$", p)]
    for path in configs:
        with contextlib.suppress(ValueError, AttributeError, TypeError):
            permissions = json.loads(s.read(path)).get("permissions", {})
            if permissions.get("defaultMode") == "bypassPermissions":
                risky.append(f"{path}: permission checks are switched off")
            risky.extend(f"{path}: allows any shell command ({rule})" for rule in permissions.get("allow", []) if rule in ("Bash", "Bash(*)", "Bash(*:*)", "*"))
    s.add("Agent control", "Agent permissions are limited", 8, "na" if not configs else "fail" if risky else "pass",
          "No shared Claude Code settings to check." if not configs else "Shared settings give agents unrestricted access." if risky else "No blanket permissions in shared settings.",
          "A hijacked or mistaken agent can do anything the developer can.", "Allow specific commands only, and never commit a bypass mode.", risky)

    hook_files = [p for p in s.files if p.startswith((".githooks/", ".husky/")) or p in (".pre-commit-config.yaml", "lefthook.yml", "lefthook.yaml")]
    scanner = [p for p in hook_files if re.search(r"gitleaks|detect-secrets|trufflehog|ggshield|git-secrets|AI-OS Guard|detect-private-key", s.read(p))]
    s.add("Agent control", "Commits are checked for credentials", 8, "pass" if scanner else "warn" if hook_files else "fail",
          f"Secret scanning configured in {scanner[0]}." if scanner else "Commit hooks exist but do not scan for credentials." if hook_files else "No commit hook in the repository.",
          "Catching a key before the commit avoids having to rotate it.", "Add a pre-commit secret scan.")


def scan_merge_gate(s: Scan) -> None:
    workflows = {p: s.read(p) for p in s.files if re.match(r"^\.github/workflows/.+\.ya?ml$", p)}
    other = [p for p in s.files if p in (".gitlab-ci.yml", "azure-pipelines.yml", "bitbucket-pipelines.yml", "Jenkinsfile", ".circleci/config.yml")]
    on_pr = [p for p, c in workflows.items() if re.search(r"\bpull_request\b|\bmerge_group\b", c)]
    s.add("Merge gate", "Checks run on every pull request", 8, "pass" if on_pr else "warn" if other or workflows else "fail",
          f"{len(on_pr)} workflows run on pull requests." if on_pr else f"Found {(other or list(workflows))[0]}, but could not confirm it runs on pull requests." if other or workflows else "No CI configuration found.",
          "Local checks can be skipped. Checks on the server cannot.", "Add a workflow triggered by pull_request.")
    text = "\n".join(workflows.values()) + "\n".join(s.read(p) for p in other)
    runs = re.search(r"\b(pytest|unittest|tox|nox|jest|vitest|playwright test|cypress|go test|cargo test|mvn|gradlew?|rspec|phpunit|dotnet test|make test|run_tests)\b|(npm|pnpm|yarn|bun)( run)? test", text)
    s.add("Merge gate", "CI runs the tests", 6, "na" if not text.strip() else "pass" if runs else "fail",
          "No CI to check." if not text.strip() else "A test command runs in CI." if runs else "No test command found in CI.",
          "'All tests pass' only means something when a neutral machine ran them.", "Run the test suite in the pull request workflow.")
    loose = []
    for path, content in workflows.items():
        for use in re.findall(r"^\s*-?\s*uses:\s*[\"']?([^\s\"'#]+)", content, re.M):
            if not use.startswith(("./", "docker://")) and not re.search(r"@[0-9a-f]{40}$", use):
                loose.append(f"{path}: {use}")
    s.add("Merge gate", "Third-party CI actions are pinned", 5, "na" if not workflows else "fail" if loose else "pass",
          "No GitHub Actions workflows." if not workflows else f"{len(loose)} actions use a movable tag." if loose else "Every action is pinned to a commit.",
          "A tag can be moved to malicious code after you reviewed it.", "Pin each action to a full commit SHA.", loose)
    broad = [p for p, c in workflows.items() if not re.search(r"^\s*permissions:", c, re.M) or re.search(r"permissions:\s*write-all", c)]
    s.add("Merge gate", "CI permissions are limited", 4, "na" if not workflows else "warn" if broad else "pass",
          "No GitHub Actions workflows." if not workflows else f"{len(broad)} workflows do not limit their token." if broad else "Every workflow limits its token.",
          "A compromised step can do whatever the CI token allows.", "Add 'permissions: contents: read' and raise it only where needed.", broad)
    owners = next((p for p in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS") if p in s.files), None)
    named = bool(owners) and any(re.search(r"\S\s+\S*@\S", ln) for ln in s.read(owners).splitlines() if not ln.strip().startswith("#"))
    s.add("Merge gate", "Someone owns the sensitive files", 5, "pass" if named else "warn" if owners else "fail",
          f"{owners} assigns owners." if named else f"{owners} names no owners." if owners else "No CODEOWNERS file.",
          "Without an owner, nobody is asked to review a change to the guardrails.", "Add a CODEOWNERS file and require code-owner review.")


def scan_basics(s: Scan) -> None:
    code = [p for p in s.files if re.search(r"\.(py|js|jsx|ts|tsx|mjs|cjs|go|rs|java|kt|rb|php|cs|swift)$", p)]
    tests = [p for p in s.files if is_test_path(p) and not re.search(r"\.(md|txt|json)$", p)]
    s.add("Delivery basics", "Automated tests exist", 8, "na" if not code and not tests else "pass" if tests else "fail",
          "No source code found." if not code and not tests else f"{len(tests)} test files for {len(code)} source files." if tests else f"No tests for {len(code)} source files.",
          "Tests are the cheapest way to catch an agent's mistake.", "Start with tests for the paths that make or lose money.")
    readme = next((p for p in s.files if re.match(r"^readme(\.\w+)?$", p, re.I)), None)
    long_enough = bool(readme) and len(s.read(readme)) > 300
    s.add("Delivery basics", "The project explains itself", 3, "pass" if long_enough else "warn" if readme else "fail",
          "README found." if long_enough else "README is nearly empty." if readme else "No README.",
          "New people and new agent sessions both start from the README.", "Document setup, run and test commands.")


NOT_CHECKED = [
    "Branch protection and review rules, which live in the hosting platform and not in the code.",
    "Logic errors, access control flaws and other bugs in the application itself.",
    "Known vulnerabilities in dependencies. Use a dependency scanner for those.",
    "Languages other than Python and JavaScript in the import and dependency checks.",
]


def cmd_scan(args: argparse.Namespace) -> int:
    target = os.path.abspath(args.target)
    if not os.path.isdir(target):
        sys.stderr.write(f"Not a folder: {target}\n")
        return 2
    s = Scan(target)
    scan_secrets(s, args.history)
    scan_dependencies(s)
    scan_agents(s)
    scan_merge_gate(s)
    scan_basics(s)
    score = s.score()
    commit = git(["rev-parse", "--short", "HEAD"], target).stdout.strip()
    result = {
        "project": args.project or os.path.basename(target), "client": args.client, "prepared_by": args.prepared_by,
        "date": datetime.date.today().isoformat(), "commit": commit, "score": score,
        "critical": sum(c["critical"] for c in s.checks),
        "counts": {k: sum(c["status"] == k for c in s.checks) for k in ("pass", "warn", "fail", "na")},
        "checks": s.checks, "not_checked": NOT_CHECKED,
    }
    if args.html:
        write_text(args.html, render_html(result))
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"AI readiness: {result['project']}  score {score}/100, {result['critical']} critical")
        for area in AREAS:
            print(f"\n{area}")
            for c in (c for c in s.checks if c["area"] == area):
                print(f"  [{c['status'].upper():4}] {c['title']}: {c['detail']}")
                for e in c["evidence"]:
                    print(f"           {e}")
                if c["fix"]:
                    print(f"         Fix: {c['fix']}")
        if args.html:
            print(f"\nReport written to {args.html}")
    if args.fail_under is not None and (score < args.fail_under or result["critical"]):
        return 1
    return 0


REPORT_CSS = """
:root{--ink:#17211c;--soft:#56635c;--line:#d5dbd6;--paper:#fff;--wash:#f3f5f2;--pass:#1c6b45;--warn:#8a5a00;--fail:#a32b20}
*{box-sizing:border-box}body{margin:0;background:var(--wash);color:var(--ink);font:16px/1.55 "Segoe UI",system-ui,-apple-system,Roboto,sans-serif}
main{max-width:880px;margin:0 auto;background:var(--paper);padding:56px 64px}
h1{font-size:30px;line-height:1.2;margin:0 0 6px;letter-spacing:-.01em}h2{font-size:20px;margin:44px 0 12px}
p{margin:0 0 12px}.meta{color:var(--soft);margin:0}
.verdict{display:grid;grid-template-columns:auto 1fr;gap:32px;align-items:center;margin:36px 0 0;padding:28px 0;border-top:2px solid var(--ink);border-bottom:1px solid var(--line)}
.score{font-size:68px;line-height:1;font-weight:650;font-variant-numeric:tabular-nums}.score small{font-size:20px;color:var(--soft);font-weight:400}
.verdict p{margin:0;font-size:18px}
.areas{width:100%;border-collapse:collapse;margin-top:20px}.areas td{padding:7px 0}.areas td:first-child{width:170px}
.bar{display:flex;gap:3px}.bar i{height:12px;flex:1;background:var(--line)}.bar .pass{background:var(--pass)}.bar .warn{background:#d59b2d}.bar .fail{background:var(--fail)}
.key{color:var(--soft);font-size:14px;margin-top:8px}
ol{padding-left:22px;margin:0}ol li{margin:0 0 14px;padding-left:6px}
.check{display:grid;grid-template-columns:104px 1fr;gap:4px 16px;padding:14px 0;border-top:1px solid var(--line);break-inside:avoid}
.check h3{font-size:16px;margin:0}.check p{margin:2px 0 0}.why{color:var(--soft)}
.tag{font-weight:600;font-size:14px;padding-top:2px}.tag.pass{color:var(--pass)}.tag.warn{color:var(--warn)}.tag.fail{color:var(--fail)}.tag.na{color:var(--soft)}
code,.ev{font:13px/1.6 ui-monospace,Consolas,Menlo,monospace}.ev{margin:8px 0 0;padding:8px 12px;background:var(--wash);list-style:none;overflow-wrap:anywhere}
.foot{color:var(--soft);font-size:14px}
@media(max-width:640px){main{padding:32px 20px}.verdict{grid-template-columns:1fr;gap:12px}.check{grid-template-columns:1fr}.areas td:first-child{width:120px}}
@media print{body{background:#fff}main{max-width:none;padding:0}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""


def render_html(r: dict) -> str:
    e = html.escape
    label = {"pass": "Pass", "warn": "Improve", "fail": "Fix", "na": "Not relevant"}
    todo = sorted((c for c in r["checks"] if c["status"] in ("fail", "warn")),
                  key=lambda c: (not c["critical"], c["status"] != "fail", -c["weight"]))
    if r["critical"]:
        verdict = f"{r['critical']} critical {'problem needs' if r['critical'] == 1 else 'problems need'} attention now, before any other work."
    elif todo:
        verdict = f"No critical problems. {len(todo)} {'item' if len(todo) == 1 else 'items'} to improve."
    else:
        verdict = "Every check that applies to this project passed."
    out = ["<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">",
           f"<title>AI readiness report: {e(r['project'])}</title><style>{REPORT_CSS}</style></head><body><main>",
           f"<h1>AI readiness report: {e(r['project'])}</h1>"]
    meta = [f"For {e(r['client'])}" if r["client"] else "", f"Prepared by {e(r['prepared_by'])}" if r["prepared_by"] else "",
            r["date"], f"Version {e(r['commit'])}" if r["commit"] else ""]
    out.append(f"<p class=\"meta\">{' &nbsp;|&nbsp; '.join(m for m in meta if m)}</p>")
    out.append(f"<div class=\"verdict\"><div class=\"score\">{r['score']}<small> / 100</small></div>"
               f"<p>{verdict} The score shows how well this repository is set up for safe work with AI coding agents.</p></div>")
    out.append("<table class=\"areas\">")
    for area in AREAS:
        checks = [c for c in r["checks"] if c["area"] == area]
        bars = "".join(f"<i class=\"{c['status']}\"></i>" for c in checks)
        good = sum(c["status"] == "pass" for c in checks)
        used = sum(c["status"] != "na" for c in checks)
        out.append(f"<tr><td>{area}</td><td><div class=\"bar\" role=\"img\" aria-label=\"{good} of {used} passed\">{bars}</div></td>"
                   f"<td style=\"text-align:right;width:70px\">{good} of {used}</td></tr>")
    out.append("</table><p class=\"key\">One block per check. Green passed, amber can improve, red needs a fix, grey does not apply.</p>")
    if todo:
        out.append("<h2>What to fix first</h2><ol>")
        out.extend(f"<li><strong>{e(c['detail'])}</strong> {e(c['fix'])}</li>" for c in todo[:5])
        out.append("</ol>")
    for area in AREAS:
        out.append(f"<h2>{area}</h2>")
        for c in (c for c in r["checks"] if c["area"] == area):
            tag = "Critical" if c["critical"] else label[c["status"]]
            out.append(f"<div class=\"check\"><div class=\"tag {c['status']}\">{tag}</div><div><h3>{e(c['title'])}</h3><p>{e(c['detail'])}</p>")
            if c["status"] in ("fail", "warn"):
                out.append(f"<p class=\"why\">{e(c['why'])} {e(c['fix'])}</p>")
            if c["evidence"]:
                more = f"<li>and {c['more']} more</li>" if c["more"] else ""
                out.append("<ul class=\"ev\">" + "".join(f"<li>{e(x)}</li>" for x in c["evidence"]) + more + "</ul>")
            out.append("</div></div>")
    out.append("<h2>What this report does not cover</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in r["not_checked"]) + "</ul>")
    out.append("<p class=\"foot\">Generated by AI-OS from the files in the repository, without running the code or sending it anywhere. "
               "The score is a weighted checklist and not a security certification. Credential values are never printed.</p></main></body></html>\n")
    return "".join(out)


# --------------------------------------------------------------------------- wrappers

def run_script(name: str, extra: list) -> int:
    """Run the bash script, or its PowerShell twin on Windows when bash is not available."""
    if not os.path.isfile(os.path.join(SCRIPT_DIR, name + ".sh")):
        sys.stderr.write(f"'{name}' runs from a checkout of the AI-OS repository, not from an installed project.\n")
        return 2
    bash = shutil.which("bash")
    if not bash:
        sys.stderr.write(f"bash was not found. On Windows, run: powershell -File scripts\\{name}.ps1\n")
        return 2
    return subprocess.run([bash, os.path.join(SCRIPT_DIR, name + ".sh").replace("\\", "/")] + extra).returncode


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] in ("install", "upgrade", "doctor"):
        return run_script(sys.argv[1], sys.argv[2:])
    parser = argparse.ArgumentParser(prog="ai-os", description="Guardrails and audits for repositories that use AI coding agents.",
                                     epilog="Also: install, upgrade, doctor (arguments are passed to scripts/<name>.sh)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("scan", help="Read-only readiness audit of any repository")
    p.add_argument("target", nargs="?", default=".")
    p.add_argument("--html", metavar="FILE", help="Write a client-ready report")
    p.add_argument("--json", action="store_true", help="Print the result as JSON")
    p.add_argument("--project", default="", help="Project name shown in the report")
    p.add_argument("--client", default="", help="Client name shown in the report")
    p.add_argument("--prepared-by", default="", help="Your name or company shown in the report")
    p.add_argument("--history", action="store_true", help="Also search every past commit for credentials (slower)")
    p.add_argument("--fail-under", type=int, metavar="N", help="Exit 1 when the score is below N or a critical problem exists")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("ci", help="Pull request gate")
    p.add_argument("--base", required=True, help="Base commit or branch to compare with")
    p.add_argument("--head", default="HEAD")
    p.add_argument("--target", default=".")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_ci)

    p = sub.add_parser("uninstall", help="Remove AI-OS and keep customized files")
    p.add_argument("target", nargs="?", default=".")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_uninstall)

    p = sub.add_parser("wire-hooks", help="Connect the commit guard next to existing hooks")
    p.add_argument("target", nargs="?", default=".")
    p.add_argument("--check", action="store_true", help="Exit 0 when the guard runs on commit")
    p.add_argument("--claude-settings", metavar="FILE", help="Merge these Claude Code hook settings instead")
    p.set_defaults(func=cmd_wire_hooks)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
