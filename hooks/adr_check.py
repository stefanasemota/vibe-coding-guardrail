#!/usr/bin/env python3
"""Antigravity Stop hook: enforce and validate [DD.MM.YYYY] ADR entries in decision.md."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any

HEADING_RE = re.compile(r"^###\s+(.+)$")
VALID_DATE_HEADING_RE = re.compile(r"^###\s+\[(\d{2})\.(\d{2})\.(\d{4})\]\s+-\s+\S.*$")
REQUIRED_FIELDS = (
    ("- **Origin:**", "Origin"),
    ("- **Context:**", "Context"),
    ("- **Decision:**", "Decision"),
    ("- **Impact:**", "Impact"),
)
PROTECTED_BRANCHES = frozenset({"main", "master", "development", "develop"})
BASE_CANDIDATES = ("main", "master")
BYPASS_TERMINATION_REASONS = frozenset(
    {"USER_CANCELED", "ERROR", "MAX_INVOCATIONS", "MAX_TOKEN_BUDGET_EXCEEDED"}
)
DEFAULT_MIN_CHANGED_LINES = 5
NO_ADR_MARKER = "NO_ADR:"


def _resolve_cwd(payload: dict[str, Any]) -> str:
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and cwd and Path(cwd).is_dir():
        return cwd
    workspaces = payload.get("workspacePaths")
    if isinstance(workspaces, list) and workspaces:
        first = workspaces[0]
        if isinstance(first, str) and first and Path(first).is_dir():
            return first
    return os.getcwd()


def _run_git(cwd: str, args: list[str]) -> tuple[int, str]:
    try:
        proc = subprocess.run(
            ["git", "-C", cwd, *args],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
            check=False,
        )
        return proc.returncode, proc.stdout
    except (OSError, subprocess.SubprocessError):
        return 1, ""


def _min_changed_lines() -> int:
    raw = os.environ.get("VIBE_CODER_ADR_MIN_LINES", "").strip()
    if raw:
        try:
            val = int(raw)
            if val >= 0:
                return val
        except ValueError:
            pass
    return DEFAULT_MIN_CHANGED_LINES


def _detect_merge_base(cwd: str) -> str | None:
    """Return merge-base SHA with main/master if on a non-protected branch ahead of base."""
    rc_b, branch_out = _run_git(cwd, ["branch", "--show-current"])
    branch = branch_out.strip()
    if rc_b != 0 or not branch or branch in PROTECTED_BRANCHES:
        return None

    for base in BASE_CANDIDATES:
        rc_v, _ = _run_git(cwd, ["rev-parse", "--verify", f"refs/heads/{base}"])
        if rc_v != 0:
            continue
        rc_cnt, cnt_out = _run_git(cwd, ["rev-list", "--count", f"{base}..HEAD"])
        if rc_cnt == 0 and cnt_out.strip().isdigit() and int(cnt_out.strip()) > 0:
            rc_mb, mb_out = _run_git(cwd, ["merge-base", base, "HEAD"])
            if rc_mb == 0 and mb_out.strip():
                return mb_out.strip()
    return None


def _is_exempt_path(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").lstrip("./")
    if norm in ("decision.md", "aos-audit.md"):
        return True
    if norm.startswith("docs/feature/") and norm.endswith("/plan.md"):
        return True
    if norm.endswith(".orig"):
        return True
    return False


def _parse_porcelain_paths(output: str) -> set[str]:
    """Return tracked (modified/staged/renamed/deleted) paths from `git status --porcelain`."""
    paths: set[str] = set()
    for line in output.splitlines():
        if len(line) < 4:
            continue
        status = line[:2]
        if status == "??":
            continue
        path_part = line[3:].strip()
        if " -> " in path_part:
            path_part = path_part.split(" -> ", 1)[1].strip()
        if path_part.startswith('"') and path_part.endswith('"'):
            path_part = path_part[1:-1]
        if path_part:
            paths.add(path_part)
    return paths


def _changed_source_files(cwd: str, merge_base: str | None) -> set[str]:
    """Return non-exempt tracked files changed in working tree or branch commits."""
    files: set[str] = set()
    rc_s, status_out = _run_git(cwd, ["status", "--porcelain"])
    if rc_s == 0:
        files.update(_parse_porcelain_paths(status_out))

    if merge_base:
        rc_d, diff_out = _run_git(cwd, ["diff", "--name-only", f"{merge_base}..HEAD"])
        if rc_d == 0:
            for line in diff_out.splitlines():
                p = line.strip()
                if p:
                    files.add(p)

    return {f for f in files if not _is_exempt_path(f)}


def _count_changed_lines(
    cwd: str, files: set[str], merge_base: str | None, min_lines: int
) -> int:
    """Count total added + deleted lines across changed source files."""
    if not files:
        return 0
    diff_ref = merge_base if merge_base else "HEAD"
    rc, out = _run_git(cwd, ["diff", "--numstat", diff_ref, "--", *sorted(files)])
    if rc != 0:
        return min_lines + 1

    total = 0
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        added, deleted = parts[0], parts[1]
        if added == "-" or deleted == "-":
            total += min_lines + 1
        elif added.isdigit() and deleted.isdigit():
            total += int(added) + int(deleted)
    return total


def _decision_md_modified(cwd: str, merge_base: str | None = None) -> bool:
    """Return True if decision.md changed in working tree or branch commits."""
    rc, out = _run_git(cwd, ["status", "--porcelain", "--", "decision.md"])
    if rc == 0 and bool(out.strip()):
        return True
    if merge_base:
        rc_d, diff_out = _run_git(
            cwd, ["diff", "--name-only", f"{merge_base}..HEAD", "--", "decision.md"]
        )
        if rc_d == 0 and bool(diff_out.strip()):
            return True
    return False


def _decision_md_has_new_adr(cwd: str, merge_base: str | None) -> bool:
    """Return True if decision.md diff adds at least one valid [DD.MM.YYYY] ADR heading."""
    diff_ref = merge_base if merge_base else "HEAD"
    rc_show, _ = _run_git(cwd, ["cat-file", "-e", f"{diff_ref}:decision.md"])
    if rc_show != 0:
        decision_path = Path(cwd) / "decision.md"
        if not decision_path.is_file():
            return False
        return any(
            VALID_DATE_HEADING_RE.match(line.strip())
            for line in decision_path.read_text(encoding="utf-8").splitlines()
        )

    rc, out = _run_git(cwd, ["diff", "-U0", diff_ref, "--", "decision.md"])
    if rc != 0:
        return False
    for line in out.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            if VALID_DATE_HEADING_RE.match(line[1:].strip()):
                return True
    return False


def _has_no_adr_escape(
    payload: dict[str, Any], cwd: str, merge_base: str | None
) -> bool:
    """Return True if an explicit NO_ADR escape hatch was provided."""
    if os.environ.get("VIBE_CODER_NO_ADR", "").strip().lower() in ("1", "true", "yes"):
        return True
    last_input = payload.get("lastUserInput")
    if isinstance(last_input, str) and NO_ADR_MARKER in last_input:
        return True
    if merge_base:
        rc, msg = _run_git(cwd, ["log", "-1", "--pretty=%B"])
        if rc == 0 and NO_ADR_MARKER in msg:
            return True
    return False


def validate_decision_log(content: str) -> list[str]:
    """Validate reverse-chronological [DD.MM.YYYY] headings and required ADR fields.

    Returns a list of human-readable error strings (empty list means valid).
    """
    errors: list[str] = []
    lines = content.splitlines()

    entry_indices: list[int] = [
        i for i, line in enumerate(lines) if HEADING_RE.match(line)
    ]
    if not entry_indices:
        return ["No ADR entries found (expected `### [DD.MM.YYYY] - <Title>`)."]

    parsed_dates: list[tuple[date, str]] = []

    for pos, start_idx in enumerate(entry_indices):
        end_idx = entry_indices[pos + 1] if pos + 1 < len(entry_indices) else len(lines)
        heading = lines[start_idx].strip()
        block = "\n".join(lines[start_idx + 1 : end_idx])

        match = VALID_DATE_HEADING_RE.match(heading)
        if not match:
            errors.append(
                f"Invalid ADR heading at line {start_idx + 1}: `{heading}` "
                "(expected `### [DD.MM.YYYY] - <Title>`)."
            )
        else:
            day_s, month_s, year_s = match.groups()
            try:
                entry_date = date(int(year_s), int(month_s), int(day_s))
                parsed_dates.append((entry_date, heading))
            except ValueError:
                errors.append(
                    f"Invalid calendar date in ADR heading at line {start_idx + 1}: `{heading}`."
                )

        missing = [label for marker, label in REQUIRED_FIELDS if marker not in block]
        if missing:
            errors.append(
                f"ADR `{heading}` is missing required field(s): {', '.join(missing)}."
            )

    for i in range(len(parsed_dates) - 1):
        newer_date, newer_heading = parsed_dates[i]
        older_date, older_heading = parsed_dates[i + 1]
        if newer_date < older_date:
            errors.append(
                f"ADR entries are not in reverse-chronological order: "
                f"`{newer_heading}` precedes newer `{older_heading}`."
            )

    return errors


def evaluate_stop(payload: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a Stop hook payload: enforce ADR presence on source changes and validate format."""
    if payload.get("continuationActive"):
        return {"decision": "allow"}

    termination_reason = payload.get("terminationReason", "")
    if termination_reason in BYPASS_TERMINATION_REASONS:
        return {"decision": "allow"}

    cwd = _resolve_cwd(payload)
    decision_path = Path(cwd) / "decision.md"
    if not decision_path.is_file():
        return {"decision": "allow"}

    rc_git, inside = _run_git(cwd, ["rev-parse", "--is-inside-work-tree"])
    if rc_git != 0 or inside.strip() != "true":
        return {"decision": "allow"}

    merge_base = _detect_merge_base(cwd)
    decision_modified = _decision_md_modified(cwd, merge_base)

    # Always validate format whenever decision.md was modified.
    if decision_modified:
        content = decision_path.read_text(encoding="utf-8")
        errors = validate_decision_log(content)
        if errors:
            bullet_list = "\n".join(f"- {err}" for err in errors)
            return {
                "decision": "continue",
                "reason": (
                    "[vibe-coding-guardrail] `decision.md` failed ADR validation:\n"
                    f"{bullet_list}\n"
                    "Fix `decision.md` so all entries use reverse-chronological `[DD.MM.YYYY]` "
                    "headings and include Origin, Context, Decision, and Impact."
                ),
            }

    source_files = _changed_source_files(cwd, merge_base)
    if not source_files:
        return {"decision": "allow"}

    if _has_no_adr_escape(payload, cwd, merge_base):
        return {"decision": "allow"}

    min_lines = _min_changed_lines()
    changed_lines = _count_changed_lines(cwd, source_files, merge_base, min_lines)
    if changed_lines <= min_lines:
        return {"decision": "allow"}

    if not decision_modified or not _decision_md_has_new_adr(cwd, merge_base):
        sample = ", ".join(sorted(source_files)[:5])
        extra = f" (+{len(source_files) - 5} more)" if len(source_files) > 5 else ""
        return {
            "decision": "continue",
            "reason": (
                f"[vibe-coding-guardrail] Blocked exit: source files changed ({sample}{extra}; "
                f"{changed_lines} lines) without a new ADR in `decision.md`. "
                "Prepend a `[DD.MM.YYYY]` ADR (Origin, Context, Decision, Impact) to `decision.md` "
                "before retrying exit, or use `NO_ADR: <reason>` for trivial changes."
            ),
        }

    return {"decision": "allow"}


def main() -> int:
    raw = sys.stdin.read().strip()
    try:
        payload = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}

    result = evaluate_stop(payload)
    if result.get("decision") == "continue":
        reason = result.get("reason", "ADR check blocked exit.")
        sys.stderr.write(f"{reason}\n")
    sys.stdout.write(json.dumps(result) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
