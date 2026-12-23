"""Tests for scripts/ai_os.py, the dependency parsers, installer safety and the skills. Offline."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
sys.path.insert(0, SCRIPTS)
import ai_os  # noqa: E402
import ai_os_verify as verify  # noqa: E402

BASH = shutil.which("bash")
# Built at run time so that this file never contains a credential-shaped string.
FAKE_AWS = "AKIA" + "ABCDEFGHIJKLMNOP"
DB = "postgres:" + "//"
FAKE_KEY = "-----BEGIN " + "PRIVATE KEY-----"


def run(args, cwd, **kw):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", **kw.pop("env", {}))
    for name in ("GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY", "AI_OS_ALLOW_GOVERNANCE_EDIT"):
        if name not in kw.get("keep", ()):
            env.pop(name, None)
    kw.pop("keep", None)
    return subprocess.run(args, cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace",
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **kw)


class RepoCase(unittest.TestCase):
    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="aios-"))
        self.repo = os.path.join(self.dir, "client app")  # the space is deliberate
        os.makedirs(self.repo)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Tester")
        self.git("config", "user.email", "tester@example.com")
        self.git("config", "core.autocrlf", "false")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def git(self, *args, ok=True):
        res = run(["git", *args], self.repo)
        if ok:
            self.assertEqual(res.returncode, 0, res.stdout)
        return res

    def write(self, path, content, mode=None):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
        if mode:
            os.chmod(full, mode)

    def read(self, path):
        with open(os.path.join(self.repo, path), encoding="utf-8") as f:
            return f.read()

    def exists(self, path):
        return os.path.exists(os.path.join(self.repo, path))

    def commit(self, message="c"):
        self.git("add", "-A")
        self.git("commit", "-q", "--no-verify", "-m", message)
        return self.git("rev-parse", "HEAD").stdout.strip()

    def cli(self, *args, **kw):
        return run([sys.executable, os.path.join(SCRIPTS, "ai_os.py"), *args], self.repo, **kw)

    def install(self, *flags):
        res = run([BASH, os.path.join(SCRIPTS, "install.sh").replace("\\", "/"), *flags, self.repo.replace("\\", "/")], self.dir)
        self.assertEqual(res.returncode, 0, res.stdout)
        return res.stdout


class Parsers(unittest.TestCase):
    PYPROJECT = '''
[project]
name = "demo"
dependencies = ["requests", "httpx[http2]>=0.27", 'rich']  # "not-a-dep"
[project.optional-dependencies]
dev = [
  "pytest",  # comment with ] bracket
  "ruff==0.5",
]
[dependency-groups]
docs = ["mkdocs", {include-group = "x"}]
[tool.poetry.dependencies]
python = "^3.11"
django = "^5"
celery = {version = "^5", extras = ["redis"]}
[tool.poetry.group.test.dependencies]
factory_boy = "*"
[tool.uv]
dev-dependencies = ["mypy"]
[tool.other]
names = ["ignored"]
'''
    EXPECTED = {"requests", "httpx", "rich", "pytest", "ruff", "mkdocs", "django", "celery", "factory-boy", "mypy"}

    def test_pyproject_all_tables(self):
        self.assertEqual(verify.parse_pyproject_toml(self.PYPROJECT), self.EXPECTED)

    def test_pyproject_without_tomllib(self):
        saved, verify.tomllib = verify.tomllib, None
        try:
            self.assertEqual(verify.parse_pyproject_toml(self.PYPROJECT), self.EXPECTED)
        finally:
            verify.tomllib = saved

    def test_requirements_forms(self):
        text = ("requests==2.0  # pin\n-r base.txt\n-e .\n-e git+https://x.test/a/evil.git#egg=evil_pkg\n"
                "git+https://x.test/a/other.git@v1\nflask @ https://x.test/flask.whl\n./local\nuvicorn[standard]>=0.1 ; python_version>'3'\n")
        self.assertEqual(verify.parse_requirements_txt(text), {"requests", "evil-pkg", "other", "flask", "uvicorn"})

    def test_npm_punctuation_is_significant(self):
        approved = verify.parse_approvals("npm|lodash.merge|x|2026-01-01|@me\npypi|Factory_Boy|x|2026-01-01|@me\n")
        self.assertIn("npm:lodash.merge", approved)
        self.assertNotIn("npm:lodash-merge", approved)
        self.assertIn("python:factory-boy", approved)

    def test_install_command_parsing(self):
        cases = {
            "npm install left-pad": [("npm", "left-pad")],
            "npm i -D @scope/pkg@1.2 other": [("npm", "@scope/pkg"), ("npm", "other")],
            "cd app && pnpm add zod": [("npm", "zod")],
            "npm --prefix web install zod": [("npm", "zod")],
            "npm install nice@npm:evil@1": [("npm", "evil")],
            "FOO=1 sudo pip3 install 'flask>=2' > log.txt": [("python", "flask")],
            "python3 -m pip install -r requirements.txt": [],
            "uv pip install rich; uv add httpx": [("python", "rich"), ("python", "httpx")],
            'bash -c "npm install hidden"': [("npm", "hidden")],
            "npm install": [], "npm ci": [], "npm run install-things": [], "pip install -e .": [],
            "echo npm install x": [], "git commit -m 'npm install x'": [],
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                self.assertEqual(verify.parse_install_packages(command), expected)


    def test_no_pattern_matches_its_own_definition(self):
        # The pattern file is committed on install, so a self-match would block that commit.
        text = ai_os.bundled_patterns()
        patterns = ai_os.parse_patterns(text)
        self.assertGreaterEqual(len(patterns), 16)
        for line in text.splitlines():
            self.assertEqual(ai_os.find_secrets(line, patterns, []), [], line)


class Gate(RepoCase):
    def setUp(self):
        super().setUp()
        self.write("app.py", "print('hi')\n")
        self.write("requirements.txt", "requests==2.0\n")
        self.write(".ai/deps-approved.txt", "python|flask|web|2026-01-01|@me\n")
        self.base = self.commit("base")

    def gate(self, **kw):
        res = self.cli("ci", "--base", self.base, "--json", **kw)
        return res.returncode, json.loads(res.stdout)

    def test_clean_change_passes(self):
        self.write("app.py", "print('hello')\n")
        self.commit()
        code, out = self.gate()
        self.assertEqual((code, out["findings"]), (0, []))

    def test_secret_reports_location_and_hides_value(self):
        self.write("src/my cfg.py", "a = 1\nKEY = '%s'\n" % FAKE_AWS)
        self.commit()
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertEqual((out["findings"][0]["path"], out["findings"][0]["line"]), ("src/my cfg.py", 2))
        self.assertNotIn(FAKE_AWS, json.dumps(out))

    def test_secret_on_line_that_looks_like_a_diff_header(self):
        self.write("notes.txt", "++ b/x %s\n" % FAKE_AWS)
        self.commit()
        self.assertEqual(self.gate()[0], 1)

    def test_pkcs8_key_and_env_file_block(self):
        self.write("k.txt", FAKE_KEY + "\n")
        self.write("deploy/.env.production", "A=1\n")
        self.commit()
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertEqual({f["path"] for f in out["findings"]}, {"k.txt", "deploy/.env.production"})

    def test_unapproved_blocks_approved_passes(self):
        self.write("requirements.txt", "requests==2.0\nflask==3\nphantom-pkg==1\n")
        self.commit()
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertEqual([f["message"].split()[2] for f in out["findings"]], ["python:phantom-pkg"])

    def test_self_approval_is_flagged_and_blocks_when_strict(self):
        self.write("requirements.txt", "requests==2.0\nnewpkg==1\n")
        self.write(".ai/deps-approved.txt", "python|newpkg|x|2026-01-01|@me\n")
        self.commit()
        code, out = self.gate()
        self.assertEqual(code, 0)
        self.assertIn("approved only inside this pull request", out["findings"][0]["message"])
        self.git("checkout", "-q", "-b", "strict", self.base)
        self.write(".ai/verify.conf", "approvals_changed=block\n")
        self.base = self.commit("strict policy")
        self.write("requirements.txt", "requests==2.0\nnewpkg==1\n")
        self.write(".ai/deps-approved.txt", "python|newpkg|x|2026-01-01|@me\n")
        self.commit()
        self.assertEqual(self.gate()[0], 1)

    def test_pull_request_cannot_relax_its_own_policy(self):
        self.write(".ai/verify.conf", "deps=block\n")
        self.write(".ai/secret-allowlist.txt", "\n")
        self.write(".ai/secret-patterns.txt", ai_os.bundled_patterns())
        self.base = self.commit("policy")
        self.write(".ai/verify.conf", "deps=off\n")
        self.write(".ai/secret-allowlist.txt", "KEY\n")
        self.write(".ai/secret-patterns.txt", "x|zzz\n")
        self.write("requirements.txt", "requests==2.0\nphantom-pkg==1\n")
        self.write("c.py", "KEY = '%s'\n" % FAKE_AWS)
        self.commit()
        code, out = self.gate()
        self.assertEqual(code, 1)
        self.assertEqual({f["check"] for f in out["findings"] if f["level"] == "error"}, {"secrets", "dependencies"})

    def test_github_output(self):
        self.write("k.py", "K = '%s'\n" % FAKE_AWS)
        self.commit()
        summary = os.path.join(self.dir, "summary.md")
        res = self.cli("ci", "--base", self.base, keep=("GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY"),
                       env={"GITHUB_ACTIONS": "true", "GITHUB_STEP_SUMMARY": summary})
        self.assertIn("::error title=AI-OS secrets,file=k.py,line=1::", res.stdout)
        with open(summary, encoding="utf-8") as f:
            self.assertIn("AI-OS gate: failed", f.read())

    def test_unknown_base_is_an_error_not_a_pass(self):
        self.assertEqual(self.cli("ci", "--base", "nope").returncode, 2)


class Scan(RepoCase):
    def scan(self, *args):
        res = self.cli("scan", ".", "--json", *args)
        out = json.loads(res.stdout)
        return res.returncode, out, {c["title"]: c for c in out["checks"]}

    def test_scan_writes_nothing_and_never_prints_the_value(self):
        self.write("cfg.py", "K = '%s'\n" % FAKE_AWS)
        self.write("package.json", '{"dependencies": {"zod": "^3"}}')
        self.commit()
        report = os.path.join(self.dir, "r.html")
        code, out, checks = self.scan("--html", report, "--client", "<script>alert(1)</script>", "--fail-under", "0")
        self.assertEqual(code, 1, "a critical finding must fail the threshold")
        self.assertEqual(out["critical"], 1)
        self.assertEqual(checks["No credentials in the code"]["evidence"], ["cfg.py:1 (AWS Access Key ID)"])
        self.assertEqual(checks["Versions are locked"]["status"], "fail")
        with open(report, encoding="utf-8") as f:
            page = f.read()
        self.assertNotIn(FAKE_AWS, page + json.dumps(out))
        self.assertNotIn("<script", page)
        self.assertEqual(self.git("status", "--porcelain").stdout, "")

    def test_history_finds_deleted_secret(self):
        self.write("cfg.py", "K = '%s'\n" % FAKE_AWS)
        self.commit()
        self.write("cfg.py", "K = None\n")
        self.commit()
        _, _, checks = self.scan("--history")
        self.assertEqual(checks["No credentials in the code"]["status"], "pass")
        self.assertEqual(checks["No credentials in git history"]["status"], "fail")

    def test_placeholders_are_not_reported(self):
        self.write("a.py", "U='%suser:changeme@db.prod/x'\nV='%sapp:${DB_PASS}@db/x'\nW='%sapp:Real9@db.example.com/x'\n" % (DB, DB, DB))
        self.commit()
        self.assertEqual(self.scan()[2]["No credentials in the code"]["status"], "pass")

    def test_url_encoded_password_is_reported(self):
        self.write("a.py", "U='%sapp:p%%40ssW0rd9@db.prod.internal/x'\n" % DB)
        self.commit()
        self.assertEqual(self.scan()[2]["No credentials in the code"]["status"], "fail")

    def test_risky_agent_settings(self):
        self.write(".claude/settings.json", '{"permissions": {"defaultMode": "bypassPermissions", "allow": ["Bash"]}}')
        self.write(".mcp.json", '{"mcpServers": {"a": {"command": "npx", "args": ["-y", "some-server"]}, "b": {"command": "npx", "args": ["-y", "@x/y@1.2.3"]}}}')
        self.commit()
        _, _, checks = self.scan()
        self.assertEqual(len(checks["Agent permissions are limited"]["evidence"]), 2)
        self.assertEqual(checks["Agent tool servers are pinned"]["evidence"], [".mcp.json: a"])

    def test_empty_folder_and_missing_folder(self):
        self.assertEqual(self.scan()[0], 0)
        self.assertEqual(self.cli("scan", "missing").returncode, 2)


@unittest.skipUnless(BASH, "bash is required")
class InstallSafety(RepoCase):
    def setUp(self):
        super().setUp()
        self.write("a.txt", "a\n")
        self.commit()

    def try_commit(self, ok):
        self.git("add", "-A")
        res = self.git("commit", "-m", "x", ok=False)
        self.assertEqual(res.returncode == 0, ok, res.stdout)
        return res.stdout

    def assert_guard_and(self, marker):
        self.commit("install")
        self.write("b.txt", "b\n")
        self.assertIn(marker, self.try_commit(True))
        self.write("requirements.txt", "phantom-pkg==1\n")
        self.assertIn("phantom-pkg", self.try_commit(False))

    def test_existing_local_hook_keeps_running(self):
        # 'exit 0' at the end would skip anything appended after it
        self.write(".git/hooks/pre-commit", "#!/bin/sh\necho CLIENT-HOOK\nexit 0\n", 0o755)
        self.install()
        self.assert_guard_and("CLIENT-HOOK")

    def test_non_shell_hook_is_wrapped(self):
        self.write(".git/hooks/pre-commit", "#!%s\nprint('PY-HOOK')\n" % sys.executable.replace("\\", "/"), 0o755)
        self.install()
        self.assert_guard_and("PY-HOOK")

    def test_husky_generated_folder(self):
        self.write(".husky/_/pre-commit", '#!/usr/bin/env sh\nsh -e "$(dirname "$0")/../pre-commit"\n', 0o755)
        self.write(".husky/pre-commit", "echo HUSKY-HOOK\n", 0o755)
        self.git("config", "core.hooksPath", ".husky/_")
        self.install()
        self.assertNotIn(".githooks", self.read(".husky/_/pre-commit"))
        self.assert_guard_and("HUSKY-HOOK")

    def test_fresh_install_can_be_committed(self):
        self.install("--with-claude-hooks")
        self.try_commit(True)

    @unittest.skipUnless(shutil.which("pwsh") or shutil.which("powershell"), "PowerShell is required")
    def test_powershell_installer_and_agent_hook(self):
        shell = [shutil.which("pwsh") or shutil.which("powershell"), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
        self.write(".git/hooks/pre-commit", "#!/bin/sh\necho CLIENT-HOOK\nexit 0\n", 0o755)
        self.write(".claude/settings.json", '{"model": "x"}')
        res = run([*shell, os.path.join(SCRIPTS, "install.ps1"), "-WithClaudeHooks", "-TargetPath", self.repo], self.dir)
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertEqual(json.loads(self.read(".claude/settings.json"))["model"], "x")
        self.assert_guard_and("CLIENT-HOOK")
        res = run([*shell, os.path.join(self.repo, ".claude/hooks/pre-tool-use.ps1")], self.repo,
                  input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "npm install phantom-pkg"}}),
                  env={"CLAUDE_PROJECT_DIR": self.repo})
        self.assertIn("npm:phantom-pkg", res.stdout)

    def test_worktree_is_armed(self):
        tree = os.path.join(self.dir, "wt")
        self.git("worktree", "add", "-q", tree)
        self.repo = tree
        self.install()
        self.assertEqual(self.cli("wire-hooks", tree, "--check").returncode, 0)

    def test_claude_settings_are_merged(self):
        self.write(".claude/settings.json", json.dumps({"permissions": {"deny": ["Read(./x)"]}, "hooks": {
            "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "mine.sh"}]}]}}))
        self.install("--with-claude-hooks")
        self.install("--with-claude-hooks")
        data = json.loads(self.read(".claude/settings.json"))
        self.assertEqual(data["permissions"], {"deny": ["Read(./x)"]})
        self.assertEqual(len(data["hooks"]["PreToolUse"]), 2, "merged once, original kept")

    def test_staged_content_is_what_gets_audited(self):
        self.install()
        self.commit("install")
        self.write("package.json", '{"dependencies": {"phantom-pkg": "1"}}')
        self.git("add", "package.json")
        self.write("package.json", "{}")
        self.assertNotEqual(self.git("commit", "-m", "x", ok=False).returncode, 0)

    def test_second_upgrade_keeps_customized_file(self):
        self.install()
        self.write("docs/conventions.md", "OUR RULES\n")
        for _ in range(2):
            res = run([BASH, os.path.join(SCRIPTS, "upgrade.sh").replace("\\", "/"), "--target", self.repo.replace("\\", "/")], self.dir)
            self.assertEqual(res.returncode, 0, res.stdout)
        self.assertEqual(self.read("docs/conventions.md"), "OUR RULES\n")
        self.cli("uninstall", ".")
        self.assertEqual(self.read("docs/conventions.md"), "OUR RULES\n")

    def test_upgrade_ignores_windows_line_endings(self):
        # git on Windows checks text files out with CRLF, which is not a customization
        self.install()
        paths = (".ai-os/scripts/ai_os_verify.py", ".ai/verify.conf", ".github/workflows/ai-os-gate.yml", ".cursor/rules/agents.mdc")

        def check(output):
            self.assertIn("Upgrade Summary", output)
            for path in paths:
                self.assertNotIn("Preserved customized: " + path, output)
        for path in paths:
            full = os.path.join(self.repo, path)
            with open(full, "rb") as f:
                data = f.read()
            with open(full, "wb") as f:
                f.write(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        res = run([BASH, os.path.join(SCRIPTS, "upgrade.sh").replace("\\", "/"), "--target", self.repo.replace("\\", "/")], self.dir)
        check(res.stdout)
        shell = shutil.which("pwsh") or shutil.which("powershell")
        if shell:
            res = run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(SCRIPTS, "upgrade.ps1"), "-Target", self.repo], self.dir)
            check(res.stdout)

    def test_uninstall_restores_the_project(self):
        self.write(".gitignore", "dist/\n")
        self.write("CLAUDE.md", "client file\n")
        self.write(".claude/settings.json", '{\n  "model": "x"\n}\n')
        self.write(".git/hooks/pre-commit", "#!/bin/sh\necho CLIENT-HOOK\n", 0o755)
        before = self.commit("client state")
        self.install("--with-claude-hooks", "--owner", "@client")
        dry = self.cli("uninstall", ".", "--dry-run")
        self.assertIn("Would remove", dry.stdout)
        self.assertTrue(self.exists("AGENTS.md"))
        res = self.cli("uninstall", ".")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertEqual(self.git("diff", "--name-only", before).stdout, "")
        self.assertEqual(self.read(".git/hooks/pre-commit"), "#!/bin/sh\necho CLIENT-HOOK\n")
        left = self.git("status", "--porcelain", "-uall").stdout.split()
        self.assertEqual(sorted(x for x in left if x != "??"),
                         [".ai/private-names.txt", ".claude/settings.json.before-ai-os", ".github/CODEOWNERS"])

    def test_uninstall_ignores_manifest_paths_outside_the_project(self):
        victim = os.path.join(self.dir, "victim.txt")
        with open(victim, "w", encoding="utf-8") as f:
            f.write("keep")
        self.write(".ai-os/manifest.json", json.dumps({"files": {"../victim.txt": ai_os.file_hash(victim)}}))
        self.cli("uninstall", ".")
        self.assertTrue(os.path.exists(victim))

    def test_agent_hook_blocks_unapproved_install(self):
        self.install("--with-claude-hooks")
        hook = os.path.join(self.repo, ".claude/hooks/pre-tool-use.sh").replace("\\", "/")

        def ask(tool_input, tool="Bash"):
            return run([BASH, hook], self.repo, input=json.dumps({"tool_name": tool, "tool_input": tool_input}),
                       env={"CLAUDE_PROJECT_DIR": self.repo.replace("\\", "/")}).stdout
        self.assertIn("npm:phantom-pkg", json.loads(ask({"command": "npm install phantom-pkg"}))["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertEqual(ask({"command": "npm install"}), "")
        self.write(".ai/deps-approved.txt", "npm|phantom-pkg|x|2026-01-01|@me\n")
        self.assertEqual(ask({"command": "npm install phantom-pkg"}), "")
        self.assertIn("deny", ask({"file_path": self.repo + "/.ai/verify.conf"}, "Edit"))


class Skills(unittest.TestCase):
    def test_every_skill_is_valid_and_shipped(self):
        folder = os.path.join(ROOT, "skills")
        names = sorted(os.listdir(folder))
        self.assertGreaterEqual(len(names), 10)
        for name in names:
            with self.subTest(skill=name):
                with open(os.path.join(folder, name, "SKILL.md"), encoding="utf-8") as f:
                    text = f.read()
                m = re.match(r"^---\nname: ([a-z0-9]+(?:-[a-z0-9]+)*)\ndescription: ([^\n]+)\n---\n", text)
                self.assertTrue(m, "front matter")
                self.assertEqual(m.group(1), name)
                self.assertLessEqual(len(m.group(2)), 1024)
                self.assertNotRegex(m.group(2), r": | #", "would need YAML quoting")
                for ref in re.findall(r"\.ai-os/(?:playbooks|scripts)/[\w.-]+", text):
                    self.assertTrue(os.path.exists(os.path.join(ROOT, "templates/project", ref.rstrip("."))), ref)
                for target in (".claude/skills", ".agents/skills"):
                    with open(os.path.join(ROOT, "templates/project", target, name, "SKILL.md"), encoding="utf-8") as f:
                        self.assertEqual(f.read(), text)


if __name__ == "__main__":
    unittest.main(verbosity=1)
