---
name: aos-vibecode-update
description: Updates the Vibe Coding Guardrail Antigravity plugin, runs on-demand Git branch pruning, obsolete merged branch cleanup, and safe node_modules cleanup, and syncs AGENTS.md across the current project or all git repositories in a parent folder. Use when the user runs /aos-vibecode-update, asks to update vibe-coder, wants to clean up merged branches, or wants to clean node_modules.
---

# `aos-vibecode-update` — Plugin Updater & On-Demand Workspace Hygiene

## 1. Update the Global Antigravity Plugin
1. Resolve the plugin root (`~/.gemini/config/plugins/vibe-coding-guardrail`, or the current repository if inside `vibe-coding-guardrail`).
   ```bash
   git -C "<plugin-root>" pull origin main
   python3 -c 'import json, pathlib; print(json.loads(pathlib.Path("plugin.json").read_text())["version"])'
   ```

---

## 2. On-Demand Obsolete Git Branch Cleanup
Remote network operations and branch deletions live here (never at `SessionStart` so offline/sandboxed sessions stay fast and read-only):

1. Prune stale remote tracking refs:
   ```bash
   git fetch --prune
   ```
2. Delete **local** branches already merged into the base branch (`main`/`master`/`development`), excluding protected branches (`main`, `master`, `development`, `develop`) and the currently checked-out branch:
   ```bash
   git branch --merged main | grep -Ev '^\*|^\s*(main|master|development|develop)$' | xargs -r git branch -d
   ```
3. List merged **remote** (`origin/*`) branches (excluding `HEAD` and protected branches) and **prompt for explicit human confirmation** before deleting (`git push origin --delete <branch>`). Skip remote deletion in unattended `advisory` runs.
4. Report **unmerged stale branches** older than a threshold (default `30` days, strictly **dry-run only** — never auto-deleted in interactive or `advisory` mode) across the current repo or all git repos in a parent folder:
   ```bash
   python3 "<plugin-root>/skills/aos-vibecode-update/scripts/check_stale_branches.py" "<target-dir>" --days 30
   ```

---

## 3. On-Demand `node_modules` Cleanup
Reclaim disk space safely using the bundled zero-dependency helper (`scripts/clean_node_modules.py`):

1. **Scan (Dry-Run First):**
   - **Single project:** Scans the repository root and workspace subdirectories (e.g., `functions/node_modules`), skipping nested `node_modules/**/node_modules`.
   - **Parent folder of multiple git repos (e.g., `~/Developer`):** Automatically detects child git repositories (or pass `--multi`) and reports `node_modules` per repo with size and last-modified date/age.
   ```bash
   python3 "<plugin-root>/skills/aos-vibecode-update/scripts/clean_node_modules.py" "<target-dir>"
   ```
2. **Safety & Guardrails:**
   - Matches **real directories only** (never follows symlinks) that have a sibling `package.json`.
   - Checks for active dev servers/processes referencing the project path and warns clearly (skipping locked folders unless explicitly forced after stopping the process).
   - **Unattended `advisory` mode:** Pass `--advisory`. Never delete silently — only report reclaimable size as a dry-run.
   - **Interactive mode:** Present the matched `node_modules` path(s), size, last-modified date/age, and any active process warnings. Prompt for **explicit human confirmation** before deleting, defaulting to **No** unless the user confirms or explicitly requested cleanup (e.g., `"clean node_modules"`).
3. **Confirmed Deletion & Reclaim Summary:**
   - Only after explicit confirmation, delete and print total disk space freed plus the exact restore command detected from the lockfile (`package-lock.json` -> `npm ci`, `pnpm-lock.yaml` -> `pnpm install`, `yarn.lock` -> `yarn install`, `bun.lockb`/`bun.lock` -> `bun install`):
   ```bash
   python3 "<plugin-root>/skills/aos-vibecode-update/scripts/clean_node_modules.py" "<target-dir>" --delete --yes
   ```

---

## 4. Sync Target Project(s)
When updating a single repository or all git repositories under a parent folder (e.g., `~/Developer`):


---

## 5. Session Termination
Read `version` from `plugin.json` and end the response with:
`Guardrail: aos Vibe Coding Guardrail v<version> | Skill: aos-vibecode-update`
*(Only append `| Tokens: <exact count or "N/A (not exposed by runtime)">` when `VIBE_CODER_SHOW_TOKENS=true`; default `false`.)*
