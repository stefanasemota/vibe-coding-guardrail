---
name: aos-vibecode-update
description: Updates the Vibe Coding Guardrail Antigravity plugin, runs on-demand Git branch pruning, obsolete merged branch cleanup, stale unmerged branch reporting, and safe node_modules / Next.js (.next) / Firebase (.firebase) build cache cleanup, and syncs AGENTS.md across the current project or all git repositories in a parent folder. Use when the user runs /aos-vibecode-update, asks to update vibe-coder, wants to clean up merged branches, or wants to clean node_modules or build caches.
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

## 3. On-Demand `node_modules` & Build Cache Cleanup (`.next`, `.firebase`)
Reclaim disk space safely using the bundled zero-dependency helper (`scripts/clean_node_modules.py`):

1. **Scan (Dry-Run First):**
   - **Single project:** Scans the repository root and workspace subdirectories (e.g., `functions/node_modules`, `.next`, `.firebase`, `.firebase/*/functions/.next`), skipping nested `node_modules/**/node_modules` and double-counted `.firebase` children when anchored by `firebase.json`.
   - **Parent folder of multiple git repos (e.g., `~/Developer`):** Automatically detects child git repositories (or pass `--multi`) and reports `node_modules`, `.next`, and `.firebase` caches per repo with size and last-modified date/age.
   - Use `--targets all` (default), `--targets node_modules`, or `--targets caches` to scope what is scanned.
   ```bash
   python3 "<plugin-root>/skills/aos-vibecode-update/scripts/clean_node_modules.py" "<target-dir>"
   ```
2. **Safety & Guardrails:**
   - Matches **real directories only** (never follows symlinks) with a valid anchor (`package.json` or `.firebase` build context for `node_modules` and `.next`; sibling/ancestor `firebase.json` or Firebase cache markers for `.firebase`).
   - Checks for active dev servers/emulators (`node`, `next`, `vite`, `firebase`, etc.) by executable basename and path boundary (excluding IDE/language-server helpers and the cleaner itself) and warns with exact PID + command (skipping locked folders with explicit reason unless `--force` is passed).
   - Sizes use **allocated disk blocks** (`st_blocks * 512`, deduplicating hardlinks) to match `du`/Finder/DiskLens on APFS (note: APFS copy-on-write clones shared with external stores may reduce net volume free-space delta).
   - **Unattended `advisory` mode:** Pass `--advisory`. Never delete silently — only report reclaimable size as a dry-run.
   - **Interactive mode:** Present the matched path(s), category (`node_modules`, `.next`, `.firebase`), size, last-modified date/age, and any active process warnings. Prompt for **explicit human confirmation** before deleting, defaulting to **No** unless the user confirms or explicitly requested cleanup (e.g., `"clean node_modules and build caches"`).
3. **Confirmed Deletion & Reclaim Summary:**
   - Uses permanent removal (`shutil.rmtree`, not macOS Trash), verifies each path no longer exists on disk before counting it toward freed space, logs any skipped paths with exact reasons, and prints total space freed plus the exact restore/rebuild command (`package-lock.json` -> `npm ci`, `pnpm-lock.yaml` -> `pnpm install`, `yarn.lock` -> `yarn install`, `bun.lockb`/`bun.lock` -> `bun install`; `.next` -> `<pm> run build`/`<pm> build`; `.firebase` -> `firebase deploy (rebuilt automatically)`):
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
