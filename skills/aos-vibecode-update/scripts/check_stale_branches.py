#!/usr/bin/env python3
"""Read-only stale unmerged branch reporter for aos-vibecode-update.

Zero-dependency Python 3.9+ stdlib script.
Strictly dry-run: never deletes unmerged branches.
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import subprocess
import sys
from pathlib import Path

PROTECTED_BRANCHES = frozenset({"main", "master", "development", "develop"})


@dataclasses.dataclass(frozen=True)
class StaleBranch:
    repo: str
    scope: str  # "local" or "remote"
    name: str
    commit_date: str
    age_days: int
    subject: str


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )


def _detect_base_branch(repo: Path) -> str:
    for candidate in ("main", "master", "development", "develop"):
        res = _git(repo, "show-ref", "--verify", "--quiet", f"refs/heads/{candidate}")
        if res.returncode == 0:
            return candidate
    return "HEAD"


def _current_branch(repo: Path) -> str:
    res = _git(repo, "symbolic-ref", "--short", "HEAD")
    return res.stdout.strip() if res.returncode == 0 else ""


def _discover_repos(target: Path, multi: bool = False) -> list[tuple[str, Path]]:
    resolved = target.resolve()
    if not multi and (resolved / ".git").exists():
        return [(resolved.name, resolved)]
    children = sorted(
        (p.name, p)
        for p in resolved.iterdir()
        if p.is_dir() and not p.is_symlink() and (p / ".git").exists()
    )
    return children if children else ([(resolved.name, resolved)] if (resolved / ".git").exists() else [])


def _is_protected(branch_name: str, is_remote: bool) -> bool:
    if is_remote:
        if branch_name.endswith("/HEAD") or "/" not in branch_name:
            return True
        short = branch_name.split("/", 1)[1]
        return short in PROTECTED_BRANCHES
    return branch_name in PROTECTED_BRANCHES


def find_stale_unmerged_branches(
    target: Path,
    min_age_days: int = 30,
    multi: bool = False,
    now_ts: float | None = None,
) -> list[StaleBranch]:
    """Return unmerged local/remote branches older than min_age_days (read-only)."""
    now = dt.datetime.now().timestamp() if now_ts is None else now_ts
    stale: list[StaleBranch] = []
    fmt = "%(refname:short)\t%(committerdate:unix)\t%(committerdate:short)\t%(subject)"

    for repo_name, repo_path in _discover_repos(target, multi=multi):
        base = _detect_base_branch(repo_path)
        current = _current_branch(repo_path)
        for scope, extra_args, is_remote in (
            ("local", ("branch", "--no-merged", base, f"--format={fmt}"), False),
            ("remote", ("branch", "-r", "--no-merged", base, f"--format={fmt}"), True),
        ):
            res = _git(repo_path, *extra_args)
            if res.returncode != 0:
                continue
            for line in res.stdout.splitlines():
                parts = line.split("\t", 3)
                if len(parts) < 4:
                    continue
                name, ts_raw, date_str, subject = parts
                if not name or _is_protected(name, is_remote):
                    continue
                if not is_remote and name == current:
                    continue
                try:
                    age_days = max(0, int((now - int(ts_raw)) // 86400))
                except ValueError:
                    continue
                if age_days >= min_age_days:
                    stale.append(
                        StaleBranch(
                            repo=repo_name,
                            scope=scope,
                            name=name,
                            commit_date=date_str,
                            age_days=age_days,
                            subject=subject,
                        )
                    )
    return sorted(stale, key=lambda b: (-b.age_days, b.repo, b.scope, b.name))


def format_report(branches: list[StaleBranch], min_age_days: int) -> str:
    if not branches:
        return f"No unmerged branches older than {min_age_days} days found."
    lines = [f"Stale unmerged branches (>={min_age_days}d old, dry-run report only):"]
    for b in branches:
        lines.append(
            f"  - [{b.repo}] ({b.scope}) {b.name} | last commit {b.commit_date} "
            f"({b.age_days}d ago) | {b.subject}"
        )
    lines.append("Note: Unmerged branches are never auto-deleted. Review before removing manually.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Report unmerged stale git branches (dry-run only).")
    parser.add_argument("target", nargs="?", default=".", help="Git repo or parent folder to scan")
    parser.add_argument("--days", type=int, default=30, help="Minimum age in days (default: 30)")
    parser.add_argument("--multi", action="store_true", help="Force multi-repo parent folder scan")
    args = parser.parse_args(argv)

    target = Path(args.target)
    if not target.is_dir():
        print(f"Error: target directory not found: {target}", file=sys.stderr)
        return 1

    branches = find_stale_unmerged_branches(target, min_age_days=args.days, multi=args.multi)
    print(format_report(branches, args.days))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
