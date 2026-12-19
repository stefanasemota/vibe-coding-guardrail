"""Zero-dependency unittest suite for vibe-coding-guardrail v2.0.

Enforces Single Source of Truth skill-drift checks across skills/*/SKILL.md,
plugin.json, README.md, and Architecture.md, validates decision.md, and tests
all Antigravity lifecycle hooks (session_start.py, branch_guard.py, adr_check.py).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOKS_DIR = REPO_ROOT / "hooks"
UPDATE_SCRIPTS_DIR = REPO_ROOT / "skills" / "aos-vibecode-update" / "scripts"
for _path in (HOOKS_DIR, UPDATE_SCRIPTS_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import adr_check  # noqa: E402
import branch_guard  # noqa: E402
import check_stale_branches  # noqa: E402
import clean_node_modules  # noqa: E402
import session_start  # noqa: E402

ALLOWED_PLUGIN_FIELDS = frozenset(
    {
        "name",
        "displayName",
        "version",
        "description",
        "logo",
        "author",
        "homepage",
        "repository",
        "suggestedPrompts",
        "disabled",
    }
)


def _discover_skills() -> list[str]:
    skills_dir = REPO_ROOT / "skills"
    return sorted(
        p.parent.name
        for p in skills_dir.glob("*/SKILL.md")
        if p.is_file()
    )


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("GIT_AUTHOR_NAME", "Test User")
    env.setdefault("GIT_AUTHOR_EMAIL", "test@example.com")
    env.setdefault("GIT_COMMITTER_NAME", "Test User")
    env.setdefault("GIT_COMMITTER_EMAIL", "test@example.com")
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        check=True,
    )


def _init_temp_repo(tmp_path: Path, default_branch: str = "main") -> Path:
    repo = tmp_path / "repo"
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", default_branch)
    (repo / "README.md").write_text("# Temp Repo\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "chore: initial commit")
    return repo


def _run_hook_subprocess(script: Path, payload: dict[str, object]) -> dict[str, object]:
    proc = subprocess.run(
        [sys.executable, str(script)],
        input=json.dumps(payload),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=True,
        timeout=10,
    )
    return json.loads(proc.stdout)


class TestSingleSourceOfTruth(unittest.TestCase):
    """Zero-drift assertions anchored to skills/*/SKILL.md on disk."""

    def test_legacy_node_and_vendor_files_removed(self) -> None:
        forbidden = [
            REPO_ROOT / "package.json",
            REPO_ROOT / "package-lock.json",
            REPO_ROOT / ".nvmrc",
            REPO_ROOT / "ai-rules.json",
            REPO_ROOT / "bin",
            REPO_ROOT / ".agent",
            REPO_ROOT / "tests" / "guardrail.test.mjs",
        ]
        for path in forbidden:
            self.assertFalse(path.exists(), f"Legacy path should be removed: {path}")

    def test_skills_frontmatter_and_structure(self) -> None:
        skills = _discover_skills()
        self.assertGreaterEqual(len(skills), 1, "Expected at least one skill in skills/")
        for skill_name in skills:
            skill_md = REPO_ROOT / "skills" / skill_name / "SKILL.md"
            text = skill_md.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\n"), f"{skill_md} missing YAML frontmatter")
            self.assertIn(f"name: {skill_name}\n", text, f"{skill_md} name mismatch")
            self.assertRegex(text, r"(?m)^description:\s+\S+", f"{skill_md} missing description")
            self.assertNotIn(
                "disable-model-invocation: true",
                text,
                f"{skill_md} must allow automatic model invocation",
            )

    def test_plugin_json_matches_skills_on_disk(self) -> None:
        skills = _discover_skills()
        plugin_data = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))

        unknown_fields = set(plugin_data.keys()) - ALLOWED_PLUGIN_FIELDS
        self.assertEqual(unknown_fields, set(), f"Unknown plugin.json fields: {unknown_fields}")
        self.assertEqual(plugin_data["name"], "vibe-coding-guardrail")
        self.assertEqual(plugin_data["version"], "2.3.0")

        desc = plugin_data["description"]
        self.assertRegex(
            desc,
            rf"\b{len(skills)}\s+skills\b",
            f"plugin.json description must state '{len(skills)} skills'",
        )
        for skill in skills:
            self.assertIn(skill, desc, f"plugin.json description missing skill '{skill}'")

    def test_readme_matches_skills_on_disk(self) -> None:
        skills = _discover_skills()
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        plugin_version = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))["version"]

        self.assertIn(f"version-{plugin_version}-blue.svg", readme)
        self.assertRegex(
            readme,
            rf"(?i)\b{len(skills)}\s+skills\b",
            f"README.md must list exact skill count ({len(skills)} skills)",
        )
        for skill in skills:
            self.assertIn(f"`{skill}`", readme, f"README.md missing skill `{skill}`")
        self.assertIn("Powered by <a href=\"https://github.com/stefanasemota/vibe-coding-guardrail\">", readme)

    def test_architecture_matches_skills_on_disk(self) -> None:
        skills = _discover_skills()
        arch = (REPO_ROOT / "Architecture.md").read_text(encoding="utf-8")

        self.assertRegex(
            arch,
            rf"(?i)\b{len(skills)}\s+skills\b",
            f"Architecture.md must state exact skill count ({len(skills)} skills)",
        )
        for skill in skills:
            self.assertIn(
                f"skills/{skill}/SKILL.md",
                arch,
                f"Architecture.md missing skill path skills/{skill}/SKILL.md",
            )

    def test_hooks_json_schema_and_targets(self) -> None:
        hooks_path = REPO_ROOT / "hooks.json"
        self.assertTrue(hooks_path.is_file(), "hooks.json must live at plugin root")
        data = json.loads(hooks_path.read_text(encoding="utf-8"))
        self.assertIn("vibe-coding-guardrail", data)

        bundle = data["vibe-coding-guardrail"]
        self.assertIn("SessionStart", bundle)
        self.assertIn("PreToolUse", bundle)
        self.assertIn("Stop", bundle)

        # Verify every command script exists on disk
        commands = [
            bundle["SessionStart"][0]["command"],
            bundle["PreToolUse"][0]["hooks"][0]["command"],
            bundle["Stop"][0]["command"],
        ]
        for cmd in commands:
            parts = cmd.split()
            script_rel = parts[-1]
            script_path = (REPO_ROOT / script_rel).resolve()
            self.assertTrue(script_path.is_file(), f"Hook script missing: {script_rel}")

    def test_decision_md_valid_and_preserves_history(self) -> None:
        content = (REPO_ROOT / "decision.md").read_text(encoding="utf-8")
        errors = adr_check.validate_decision_log(content)
        self.assertEqual(errors, [], f"decision.md validation errors: {errors}")
        headings = re.findall(r"^###\s+\[\d{2}\.\d{2}\.\d{4}\]\s+-\s+.+$", content, re.MULTILINE)
        self.assertGreaterEqual(len(headings), 18, "All 17 historical ADRs + v2.0 ADR must be preserved")

    def test_agents_md_has_no_backticked_local_hook_paths(self) -> None:
        agents_text = (REPO_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
        self.assertNotRegex(
            agents_text,
            r"`hooks(?:/[^`]+|\.json)`",
            "rules/AGENTS.md must reference guardrail hooks without backticked local paths",
        )

    def test_skills_session_termination_tokens_default_false(self) -> None:
        guardrail_skills = [
            s for s in _discover_skills() if s == "vibe-coder" or s.startswith("aos-")
        ]
        self.assertGreaterEqual(len(guardrail_skills), 6)
        for skill_name in guardrail_skills:
            text = (REPO_ROOT / "skills" / skill_name / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn(
                "VIBE_CODER_SHOW_TOKENS",
                text,
                f"skills/{skill_name}/SKILL.md must reference VIBE_CODER_SHOW_TOKENS toggle",
            )
            self.assertIn(
                "false",
                text.lower(),
                f"skills/{skill_name}/SKILL.md must default VIBE_CODER_SHOW_TOKENS to false",
            )

    def test_vendored_caveman_skills_license_exemptions_and_zero_cli(self) -> None:
        required_exemptions = (
            "decision.md",
            "docs/feature/*/plan.md",
            "aos-check-for-security-issues",
            "aos-audit-project",
        )
        agents_text = (REPO_ROOT / "rules" / "AGENTS.md").read_text(encoding="utf-8")
        for token in required_exemptions:
            self.assertIn(token, agents_text, f"rules/AGENTS.md missing exemption: {token}")

        for skill_name in ("caveman", "caveman-compress"):
            skill_dir = REPO_ROOT / "skills" / skill_name
            entries = sorted(p.name for p in skill_dir.iterdir())
            self.assertEqual(
                entries,
                ["LICENSE", "SKILL.md"],
                f"skills/{skill_name} must contain only pure Markdown SKILL.md and LICENSE",
            )
            lic_text = (skill_dir / "LICENSE").read_text(encoding="utf-8")
            self.assertIn("Apache License", lic_text)
            self.assertIn("Version 2.0", lic_text)

            skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
            for token in required_exemptions:
                self.assertIn(token, skill_text, f"skills/{skill_name}/SKILL.md missing exemption: {token}")
            self.assertNotIn("python3 -m scripts", skill_text)
            self.assertNotIn("scripts/compress.py", skill_text)

    def test_security_audit_skill_covers_aof_and_cve_checks(self) -> None:
        skill_text = (
            REPO_ROOT / "skills" / "aos-check-for-security-issues" / "SKILL.md"
        ).read_text(encoding="utf-8")
        required_tokens = (
            "npm audit",
            "pip-audit",
            "osv-scanner",
            "dependabot.yml",
            "rate limiting",
            "CORS",
            "MFA",
            "Content-Security-Policy",
            "hooks.json",
        )
        for token in required_tokens:
            self.assertIn(
                token,
                skill_text,
                f"aos-check-for-security-issues/SKILL.md missing required check: {token}",
            )


class TestSessionStartHook(unittest.TestCase):
    """Tests for hooks/session_start.py (offline/read-only safety + branch detection)."""

    def test_non_git_directory_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            res = _run_hook_subprocess(HOOKS_DIR / "session_start.py", {"cwd": tmp})
            self.assertEqual(res, {})

    def test_warns_on_main_and_never_creates_fetch_head(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            res = _run_hook_subprocess(HOOKS_DIR / "session_start.py", {"cwd": str(repo)})
            self.assertIn("injectSteps", res)
            msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("main", msg)
            self.assertFalse((repo / ".git" / "FETCH_HEAD").exists())

    def test_clean_feature_branch_returns_empty(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            _git(repo, "checkout", "-b", "feature/new-work")
            res = session_start.evaluate_session_start({"cwd": str(repo)})
            self.assertEqual(res, {})

    def test_warns_on_already_merged_branch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            _git(repo, "checkout", "-b", "feature/old-work")
            (repo / "old.txt").write_text("done\n", encoding="utf-8")
            _git(repo, "add", "old.txt")
            _git(repo, "commit", "-m", "feat: old work")
            _git(repo, "checkout", "main")
            _git(repo, "merge", "--no-ff", "feature/old-work", "-m", "Merge feature/old-work")
            _git(repo, "checkout", "feature/old-work")

            res = session_start.evaluate_session_start({"cwd": str(repo)})
            self.assertIn("injectSteps", res)
            msg = res["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn("already merged", msg)

    def test_no_network_git_commands_in_source(self) -> None:
        source = (HOOKS_DIR / "session_start.py").read_text(encoding="utf-8")
        self.assertNotIn('"fetch"', source)
        self.assertNotIn('"pull"', source)


class TestBranchGuardHook(unittest.TestCase):
    """Tests for hooks/branch_guard.py (PreToolUse commit/push guard)."""

    def test_blocks_commit_and_push_on_main(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            for cmd in ("git commit -m 'feat: x'", "git push", "git add . && git commit -m 'x'"):
                payload = {
                    "cwd": str(repo),
                    "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
                }
                res = _run_hook_subprocess(HOOKS_DIR / "branch_guard.py", payload)
                self.assertEqual(res["decision"], "deny", f"Expected deny for: {cmd}")

    def test_allows_commit_and_push_on_feature_branch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            _git(repo, "checkout", "-b", "feature/safe")
            for cmd in (
                "git commit -m 'feat: safe'",
                "git push -u origin feature/safe",
                "git push origin --delete feature/obsolete",
                "python3 -m unittest discover -s tests -v",
            ):
                payload = {
                    "cwd": str(repo),
                    "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
                }
                res = branch_guard.evaluate_tool_call(payload)
                self.assertEqual(res["decision"], "allow", f"Expected allow for: {cmd}")

    def test_blocks_explicit_push_to_main_or_no_verify_from_feature_branch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            _git(repo, "checkout", "-b", "feature/safe")
            for cmd in (
                "git push origin main",
                "git push origin HEAD:master",
                "git push origin --delete main",
                "git commit --no-verify -m 'chore: bypass'",
                "git commit -n -m 'chore: bypass'",
            ):
                payload = {
                    "cwd": str(repo),
                    "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
                }
                res = branch_guard.evaluate_tool_call(payload)
                self.assertEqual(res["decision"], "deny", f"Expected deny for: {cmd}")


class TestAdrCheckHook(unittest.TestCase):
    """Tests for hooks/adr_check.py (Stop hook ADR validator)."""

    def test_valid_reverse_chronological_entries(self) -> None:
        sample = (
            "# Decision Log\n\n"
            "### [27.11.2026] - Second Decision\n"
            "- **Origin:** Human Request\n"
            "- **Context:** C2\n"
            "- **Decision:** D2\n"
            "- **Impact:** I2\n\n"
            "### [19.11.2026] - First Decision\n"
            "- **Origin:** Agent Proposal\n"
            "- **Context:** C1\n"
            "- **Decision:** D1\n"
            "- **Impact:** I1\n"
        )
        self.assertEqual(adr_check.validate_decision_log(sample), [])

    def test_invalid_date_order_and_missing_fields(self) -> None:
        bad_format = (
            "### [2026-11-27] - Wrong Date Format\n"
            "- **Origin:** Human Request\n"
            "- **Context:** C\n"
            "- **Decision:** D\n"
        )
        errors = adr_check.validate_decision_log(bad_format)
        self.assertTrue(any("Invalid ADR heading" in e for e in errors))
        self.assertTrue(any("Impact" in e for e in errors))

        wrong_order = (
            "### [01.11.2026] - Older First\n"
            "- **Origin:** Human Request\n"
            "- **Context:** C1\n"
            "- **Decision:** D1\n"
            "- **Impact:** I1\n\n"
            "### [27.11.2026] - Newer Second\n"
            "- **Origin:** Human Request\n"
            "- **Context:** C2\n"
            "- **Decision:** D2\n"
            "- **Impact:** I2\n"
        )
        order_errors = adr_check.validate_decision_log(wrong_order)
        self.assertTrue(any("reverse-chronological" in e for e in order_errors))

    def test_stop_hook_blocks_invalid_modified_decision_md_and_respects_continuation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            # Unmodified -> allow
            self.assertEqual(
                adr_check.evaluate_stop({"cwd": str(repo), "continuationActive": False})["decision"],
                "allow",
            )

            # Modified with invalid ADR -> continue (block stop)
            (repo / "decision.md").write_text("### [2026-11-27] - Bad\n", encoding="utf-8")
            res_bad = _run_hook_subprocess(
                HOOKS_DIR / "adr_check.py",
                {"cwd": str(repo), "continuationActive": False, "terminationReason": "NO_TOOL_CALL"},
            )
            self.assertEqual(res_bad["decision"], "continue")
            self.assertIn("ADR validation", res_bad["reason"])

            # continuationActive=True -> allow (prevent infinite loop)
            res_loop = adr_check.evaluate_stop({"cwd": str(repo), "continuationActive": True})
            self.assertEqual(res_loop["decision"], "allow")

            # Modified with valid ADR -> allow
            (repo / "decision.md").write_text(
                "### [27.11.2026] - Good ADR\n"
                "- **Origin:** Human Request\n"
                "- **Context:** Context\n"
                "- **Decision:** Decision\n"
                "- **Impact:** Impact\n",
                encoding="utf-8",
            )
            res_good = adr_check.evaluate_stop({"cwd": str(repo), "continuationActive": False})
            self.assertEqual(res_good["decision"], "allow")

    def test_stop_hook_blocks_source_changes_without_adr_and_passes_once_added(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            initial_adr = (
                "# Decision Log\n\n"
                "### [01.12.2026] - Initial Architecture\n"
                "- **Origin:** Human Request\n"
                "- **Context:** Initial setup\n"
                "- **Decision:** Bootstrap repo\n"
                "- **Impact:** app.py\n"
            )
            (repo / "decision.md").write_text(initial_adr, encoding="utf-8")
            (repo / "app.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")
            _git(repo, "add", "decision.md", "app.py")
            _git(repo, "commit", "-m", "chore: seed decision log and app")
            _git(repo, "checkout", "-b", "feature/adr-gate-test")

            # Non-trivial source edit (> 5 lines) without touching decision.md -> block + stderr
            (repo / "app.py").write_text(
                "def hello(name: str = 'world') -> str:\n"
                "    cleaned = name.strip()\n"
                "    if not cleaned:\n"
                "        cleaned = 'world'\n"
                "    greeting = f'hello, {cleaned}!'\n"
                "    return greeting\n",
                encoding="utf-8",
            )
            proc_block = subprocess.run(
                [sys.executable, str(HOOKS_DIR / "adr_check.py")],
                input=json.dumps({"cwd": str(repo), "continuationActive": False, "terminationReason": "NO_TOOL_CALL"}),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True,
                timeout=10,
            )
            res_block = json.loads(proc_block.stdout)
            self.assertEqual(res_block["decision"], "continue")
            self.assertIn("decision.md", res_block["reason"])
            self.assertIn("decision.md", proc_block.stderr)

            # Whitespace-only touch to decision.md (no new ADR heading) -> still block
            (repo / "decision.md").write_text(initial_adr + "\n", encoding="utf-8")
            res_ws = adr_check.evaluate_stop({"cwd": str(repo), "continuationActive": False})
            self.assertEqual(res_ws["decision"], "continue")

            # Commit source change without ADR -> still block via branch delta check
            (repo / "decision.md").write_text(initial_adr, encoding="utf-8")
            _git(repo, "add", "app.py")
            _git(repo, "commit", "-m", "feat: expand hello greeting")
            res_committed_no_adr = adr_check.evaluate_stop({"cwd": str(repo), "continuationActive": False})
            self.assertEqual(res_committed_no_adr["decision"], "continue")

            # Prepend valid new ADR -> allow
            updated_adr = (
                "# Decision Log\n\n"
                "### [06.12.2026] - Parameterize Greeting\n"
                "- **Origin:** Human Request\n"
                "- **Context:** Needed customizable greeting.\n"
                "- **Decision:** Added name argument with fallback.\n"
                "- **Impact:** app.py, decision.md\n\n"
                "### [01.12.2026] - Initial Architecture\n"
                "- **Origin:** Human Request\n"
                "- **Context:** Initial setup\n"
                "- **Decision:** Bootstrap repo\n"
                "- **Impact:** app.py\n"
            )
            (repo / "decision.md").write_text(updated_adr, encoding="utf-8")
            res_pass = adr_check.evaluate_stop({"cwd": str(repo), "continuationActive": False})
            self.assertEqual(res_pass["decision"], "allow")

    def test_stop_hook_escape_hatches_and_exemptions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            (repo / "decision.md").write_text(
                "### [01.12.2026] - Seed\n"
                "- **Origin:** Human Request\n"
                "- **Context:** C\n"
                "- **Decision:** D\n"
                "- **Impact:** I\n",
                encoding="utf-8",
            )
            (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
            _git(repo, "add", "decision.md", "app.py")
            _git(repo, "commit", "-m", "chore: seed")
            _git(repo, "checkout", "-b", "fix/typo")

            # 1. Planning-only file (Stage 1 pause) -> allow
            plan_path = repo / "docs" / "feature" / "demo" / "plan.md"
            plan_path.parent.mkdir(parents=True, exist_ok=True)
            plan_path.write_text("# Plan\n" + ("line\n" * 20), encoding="utf-8")
            _git(repo, "add", str(plan_path))
            self.assertEqual(
                adr_check.evaluate_stop({"cwd": str(repo), "continuationActive": False})["decision"],
                "allow",
            )

            # 2. Trivial diff (<= 5 lines changed) -> allow
            (repo / "app.py").write_text("x = 2\n", encoding="utf-8")
            self.assertEqual(
                adr_check.evaluate_stop({"cwd": str(repo), "continuationActive": False})["decision"],
                "allow",
            )

            # 3. Non-trivial diff with explicit NO_ADR: in user input -> allow
            (repo / "app.py").write_text("\n".join(f"v{i} = {i}" for i in range(10)) + "\n", encoding="utf-8")
            self.assertEqual(
                adr_check.evaluate_stop({"cwd": str(repo), "continuationActive": False})["decision"],
                "continue",
            )
            self.assertEqual(
                adr_check.evaluate_stop(
                    {"cwd": str(repo), "continuationActive": False, "lastUserInput": "NO_ADR: formatting only"}
                )["decision"],
                "allow",
            )

            # 4. Non-trivial committed diff with NO_ADR: in commit message -> allow
            _git(repo, "add", "app.py")
            _git(repo, "commit", "-m", "style: reformat app\n\nNO_ADR: formatting only")
            self.assertEqual(
                adr_check.evaluate_stop({"cwd": str(repo), "continuationActive": False})["decision"],
                "allow",
            )


class TestCleanNodeModules(unittest.TestCase):
    """Tests for skills/aos-vibecode-update/scripts/clean_node_modules.py."""

    def test_single_repo_workspace_symlink_nested_and_orphan_filtering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            # Root package + nested node_modules inside it (must not double-count nested)
            (repo / "package.json").write_text('{"name":"root"}\n', encoding="utf-8")
            (repo / "package-lock.json").write_text("{}\n", encoding="utf-8")
            nested = repo / "node_modules" / "pkg" / "node_modules"
            nested.mkdir(parents=True)
            (repo / "node_modules" / "pkg" / "package.json").write_text("{}\n", encoding="utf-8")
            (nested / "index.js").write_text("x" * 2048, encoding="utf-8")

            # Workspace subdirectory with pnpm-lock.yaml
            fn_dir = repo / "functions"
            (fn_dir / "node_modules").mkdir(parents=True)
            (fn_dir / "package.json").write_text('{"name":"fn"}\n', encoding="utf-8")
            (fn_dir / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n", encoding="utf-8")
            (fn_dir / "node_modules" / "a.js").write_text("y" * 1024, encoding="utf-8")

            # Orphan node_modules without sibling package.json -> ignored
            (repo / "orphan" / "node_modules").mkdir(parents=True)

            # Symlinked node_modules -> ignored
            real_target = Path(tmp) / "external_nm"
            real_target.mkdir()
            sym_pkg = repo / "symlinked"
            sym_pkg.mkdir()
            (sym_pkg / "package.json").write_text('{"name":"sym"}\n', encoding="utf-8")
            os.symlink(real_target, sym_pkg / "node_modules")

            entries = clean_node_modules.scan_node_modules(repo, check_processes=False)
            rel_paths = [str(e.path.relative_to(repo.resolve())) for e in entries]
            self.assertEqual(rel_paths, ["node_modules", "functions/node_modules"])
            cmds = {str(e.path.relative_to(repo.resolve())): e.restore_cmd for e in entries}
            self.assertEqual(cmds["node_modules"], "npm ci")
            self.assertEqual(cmds["functions/node_modules"], "pnpm install")

    def test_multi_repo_lockfiles_advisory_and_confirmed_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            parent = Path(tmp) / "Developer"
            parent.mkdir()

            for name, lockfile, expected_cmd in (
                ("repo-yarn", "yarn.lock", "yarn install"),
                ("repo-bun", "bun.lock", "bun install"),
            ):
                r = parent / name
                r.mkdir()
                _git(r, "init", "-b", "main")
                (r / "package.json").write_text(f'{{"name":"{name}"}}\n', encoding="utf-8")
                (r / lockfile).write_text("# lock\n", encoding="utf-8")
                (r / "node_modules").mkdir()
                (r / "node_modules" / "bundle.js").write_text("z" * 4096, encoding="utf-8")

            # Advisory mode must never delete even when --delete is passed
            script = UPDATE_SCRIPTS_DIR / "clean_node_modules.py"
            adv = subprocess.run(
                [sys.executable, str(script), str(parent), "--advisory", "--delete", "--yes"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True,
            )
            self.assertIn("repo-yarn", adv.stdout)
            self.assertIn("repo-bun", adv.stdout)
            self.assertIn("yarn install", adv.stdout)
            self.assertIn("bun install", adv.stdout)
            self.assertTrue((parent / "repo-yarn" / "node_modules").is_dir())
            self.assertTrue((parent / "repo-bun" / "node_modules").is_dir())

            # Confirmed delete frees space and prints restore commands
            dele = subprocess.run(
                [sys.executable, str(script), str(parent), "--delete", "--yes"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                check=True,
            )
            self.assertIn("Freed", dele.stdout)
            self.assertIn("yarn install", dele.stdout)
            self.assertIn("bun install", dele.stdout)
            self.assertFalse((parent / "repo-yarn" / "node_modules").exists())
            self.assertFalse((parent / "repo-bun" / "node_modules").exists())

    def test_delete_skips_active_dev_process_unless_forced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            (repo / "package.json").write_text('{"name":"active"}\n', encoding="utf-8")
            nm = repo / "node_modules"
            nm.mkdir()
            entry = clean_node_modules.NodeModulesEntry(
                repo="repo",
                path=nm,
                size_bytes=128,
                mtime=nm.lstat().st_mtime,
                restore_cmd="npm ci",
                active_pids=("99999",),
            )
            deleted, skipped = clean_node_modules.delete_entries([entry], force=False)
            self.assertEqual(deleted, [])
            self.assertEqual(len(skipped), 1)
            self.assertIn("99999", skipped[0][1])
            self.assertTrue(nm.is_dir())

    def test_update_skill_documents_node_modules_cleanup_guardrails(self) -> None:
        skill_text = (REPO_ROOT / "skills" / "aos-vibecode-update" / "SKILL.md").read_text(
            encoding="utf-8"
        )
        for token in (
            "clean_node_modules.py",
            "check_stale_branches.py",
            "package.json",
            "firebase.json",
            ".next",
            ".firebase",
            "symlinks",
            "--advisory",
            "npm ci",
            "pnpm install",
            "yarn install",
            "bun install",
        ):
            self.assertIn(token, skill_text, f"aos-vibecode-update/SKILL.md missing '{token}'")

    def test_nextjs_and_firebase_build_caches_scan_filter_and_delete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")
            (repo / "package.json").write_text('{"name":"web"}\n', encoding="utf-8")
            (repo / "pnpm-lock.yaml").write_text("lockfileVersion: '9.0'\n", encoding="utf-8")
            (repo / "firebase.json").write_text('{"hosting":{}}\n', encoding="utf-8")

            # Root .next cache
            (repo / ".next").mkdir()
            (repo / ".next" / "BUILD_ID").write_text("abc123\n", encoding="utf-8")

            # .firebase cache containing nested functions/.next (must be counted once as .firebase)
            nested_fb_next = repo / ".firebase" / "demo-site" / "functions" / ".next"
            nested_fb_next.mkdir(parents=True)
            (repo / ".firebase" / "demo-site" / "functions" / "package.json").write_text(
                '{"name":"fn"}\n', encoding="utf-8"
            )
            (nested_fb_next / "trace").write_text("t" * 512, encoding="utf-8")

            # Orphan .next without sibling package.json -> ignored
            (repo / "orphan" / ".next").mkdir(parents=True)

            # --targets caches finds .next and .firebase (and no node_modules)
            caches = clean_node_modules.scan_node_modules(
                repo, check_processes=False, targets="caches"
            )
            by_rel = {str(e.path.relative_to(repo.resolve())): e for e in caches}
            self.assertEqual(sorted(by_rel.keys()), [".firebase", ".next"])
            self.assertEqual(by_rel[".next"].kind, ".next")
            self.assertEqual(by_rel[".next"].restore_cmd, "pnpm build")
            self.assertEqual(by_rel[".firebase"].kind, ".firebase")
            self.assertIn("firebase", by_rel[".firebase"].restore_cmd)

            # --targets node_modules excludes build caches
            nm_only = clean_node_modules.scan_node_modules(
                repo, check_processes=False, targets="node_modules"
            )
            self.assertEqual(nm_only, [])

            # Confirmed deletion removes both .next and .firebase safely
            deleted, skipped = clean_node_modules.delete_entries(caches, force=False)
            self.assertEqual(len(deleted), 2)
            self.assertEqual(skipped, [])
            self.assertFalse((repo / ".next").exists())
            self.assertFalse((repo / ".firebase").exists())
            self.assertTrue((repo / "orphan" / ".next").is_dir())

    def test_firebase_monorepo_with_and_without_firebase_json_and_node_modules_target(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Case 1: With firebase.json, --targets node_modules must still find nested .firebase/*/functions/node_modules
            repo_with = Path(tmp) / "with-fb"
            repo_with.mkdir()
            _git(repo_with, "init", "-b", "main")
            (repo_with / "firebase.json").write_text('{"hosting":{}}\n', encoding="utf-8")
            (repo_with / "package.json").write_text('{"name":"with-fb"}\n', encoding="utf-8")
            fb_fn = repo_with / ".firebase" / "prod-site" / "functions"
            (fb_fn / ".next").mkdir(parents=True)
            (fb_fn / ".next" / "BUILD_ID").write_text("1\n", encoding="utf-8")
            (fb_fn / "node_modules").mkdir(parents=True)
            (fb_fn / "node_modules" / "pkg.js").write_text("x" * 1024, encoding="utf-8")

            nm_only = clean_node_modules.scan_node_modules(
                repo_with, check_processes=False, targets="node_modules"
            )
            self.assertEqual(
                [str(e.path.relative_to(repo_with.resolve())) for e in nm_only],
                [".firebase/prod-site/functions/node_modules"],
            )

            all_entries = clean_node_modules.scan_node_modules(
                repo_with, check_processes=False, targets="all"
            )
            # .firebase is matched once (no double-counting of nested .next or node_modules)
            self.assertEqual(
                [str(e.path.relative_to(repo_with.resolve())) for e in all_entries],
                [".firebase"],
            )

            # Case 2: Without firebase.json and without functions/package.json
            repo_no_fb = Path(tmp) / "no-fb-json"
            repo_no_fb.mkdir()
            _git(repo_no_fb, "init", "-b", "main")
            (repo_no_fb / "package.json").write_text('{"name":"no-fb"}\n', encoding="utf-8")
            fb_fn2 = repo_no_fb / ".firebase" / "staging" / "functions"
            (fb_fn2 / ".next").mkdir(parents=True)
            (fb_fn2 / ".next" / "trace").write_text("a" * 512, encoding="utf-8")
            (fb_fn2 / "node_modules").mkdir(parents=True)
            (fb_fn2 / "node_modules" / "mod.js").write_text("b" * 512, encoding="utf-8")

            entries_no_fb = clean_node_modules.scan_node_modules(
                repo_no_fb, check_processes=False, targets="all"
            )
            self.assertEqual(
                [str(e.path.relative_to(repo_no_fb.resolve())) for e in entries_no_fb],
                [".firebase"],
            )
            deleted, skipped = clean_node_modules.delete_entries(entries_no_fb, force=False)
            self.assertEqual(len(deleted), 1)
            self.assertEqual(skipped, [])
            self.assertFalse((repo_no_fb / ".firebase").exists())

    def test_lock_check_avoids_false_positives_and_matches_real_dev_servers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            app.mkdir()
            app_str = str(app.resolve())
            fake_ps = [
                ("101", f"zsh -c python3 /plugins/clean_node_modules.py {app_str} --delete --yes"),
                ("102", f"/usr/local/bin/node /ide/tsserver.js --project {app_str}"),
                ("103", f"/usr/local/bin/node {app_str}-v2/server.js"),
                ("104", f"/usr/local/bin/node {app_str}/server.js"),
                ("105", f"/usr/bin/env firebase emulators:start --config {app_str}/firebase.json"),
            ]
            filtered = [(pid, cmd) for pid, cmd in fake_ps if clean_node_modules._is_dev_server_command(cmd)]
            pids, labels = clean_node_modules.find_locking_processes(app, filtered)
            self.assertEqual(pids, ("104", "105"))
            self.assertTrue(any("104" in lbl and "node" in lbl for lbl in labels))
            self.assertTrue(any("105" in lbl and "firebase" in lbl for lbl in labels))

    def test_dir_size_bytes_deduplicates_hardlinks_and_uses_allocated_blocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            nm = Path(tmp) / "node_modules"
            nm.mkdir()
            f1 = nm / "a.js"
            f1.write_bytes(b"x" * 8192)
            f2 = nm / "b.js"
            os.link(f1, f2)
            st = f1.lstat()
            expected = (st.st_blocks * 512) if hasattr(st, "st_blocks") else st.st_size
            self.assertEqual(clean_node_modules.dir_size_bytes(nm), expected)


class TestCheckStaleBranches(unittest.TestCase):
    """Tests for skills/aos-vibecode-update/scripts/check_stale_branches.py."""

    def test_reports_only_unmerged_stale_branches_and_never_deletes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = _init_temp_repo(Path(tmp), default_branch="main")

            # Old unmerged branch (45 days ago relative to fixed now_ts)
            now_ts = 1_800_000_000
            old_ts = now_ts - (45 * 86400)
            recent_ts = now_ts - (5 * 86400)

            _git(repo, "checkout", "-b", "feature/stale-experiment")
            (repo / "stale.txt").write_text("wip\n", encoding="utf-8")
            _git(repo, "add", "stale.txt")
            env_old = os.environ.copy()
            env_old.update(
                {
                    "GIT_AUTHOR_NAME": "Test User",
                    "GIT_AUTHOR_EMAIL": "test@example.com",
                    "GIT_COMMITTER_NAME": "Test User",
                    "GIT_COMMITTER_EMAIL": "test@example.com",
                    "GIT_AUTHOR_DATE": f"{old_ts} +0000",
                    "GIT_COMMITTER_DATE": f"{old_ts} +0000",
                }
            )
            subprocess.run(
                ["git", "-C", str(repo), "commit", "-m", "wip: old experiment"],
                env=env_old,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=True,
            )

            # Recent unmerged branch (5 days ago) -> should NOT be flagged
            _git(repo, "checkout", "main")
            _git(repo, "checkout", "-b", "feature/fresh-work")
            (repo / "fresh.txt").write_text("fresh\n", encoding="utf-8")
            _git(repo, "add", "fresh.txt")
            env_recent = env_old.copy()
            env_recent["GIT_AUTHOR_DATE"] = f"{recent_ts} +0000"
            env_recent["GIT_COMMITTER_DATE"] = f"{recent_ts} +0000"
            subprocess.run(
                ["git", "-C", str(repo), "commit", "-m", "feat: fresh work"],
                env=env_recent,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=True,
            )

            _git(repo, "checkout", "main")
            stale = check_stale_branches.find_stale_unmerged_branches(
                repo, min_age_days=30, now_ts=float(now_ts)
            )
            self.assertEqual([b.name for b in stale], ["feature/stale-experiment"])
            self.assertEqual(stale[0].age_days, 45)
            self.assertEqual(stale[0].scope, "local")

            # Verify branch was NOT deleted (strictly dry-run)
            branches_out = _git(repo, "branch", "--list", "feature/stale-experiment").stdout
            self.assertIn("feature/stale-experiment", branches_out)

            report = check_stale_branches.format_report(stale, 30)
            self.assertIn("feature/stale-experiment", report)
            self.assertIn("45d ago", report)
            self.assertIn("never auto-deleted", report)


if __name__ == "__main__":
    unittest.main()
