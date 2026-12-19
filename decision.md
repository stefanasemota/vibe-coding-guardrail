# 📋 Architectural & Implementation Decision Log (`decision.md`)

Reverse-chronological ledger (newest at top, oldest at bottom) of all architectural, UX, and implementation choices governed by the `vibe-coder` protocol. Date format: `[DD.MM.YYYY]`.

---

### [19.12.2026] - Harden `aos-check-for-security-issues` Against Automated/AOF Attack Vectors & Populate CVE Audit
- **Origin:** Human Request
- **Context:** Auditing `skills/aos-check-for-security-issues/SKILL.md` against the Swiss BACS (16.12.2026) warning on Agentic Offensive Frameworks (AOFs) exposed that Section 4 (`Dependency & Hook Governance Audit`) had no checklist items and the skill lacked checks for internet-facing attack surfaces, MFA/Passkey hardening, rate limiting/abuse protection, cloud/container/CI least privilege, PII leakage, and security headers.
- **Decision:** Expanded `skills/aos-check-for-security-issues/SKILL.md` using 100% free, native, and open-source checks (no paid tools required): populated stack-native/OSS CVE audits (`npm audit`, `pnpm audit`, `yarn audit`, `pip-audit`, `govulncheck`, `cargo audit`, `bundle-audit`, optional `osv-scanner`/`trivy`), automated patch-pipeline checks (`.github/dependabot.yml` / `renovate.json`), hook/script governance, internet-facing route/CORS/MFA/rate-limit checks, cloud/container/CI least privilege, PII/header hygiene, and severity-grouped reporting. Synced `README.md`, `Architecture.md`, and added a regression test in `tests/test_guardrail.py`.
- **Impact:** `skills/aos-check-for-security-issues/SKILL.md`, `README.md`, `Architecture.md`, `tests/test_guardrail.py`, `decision.md`.

### [12.12.2026] - Fix `.firebase`/`.next` Traversal, Lock-Check False Positives & APFS Block Sizing in `clean_node_modules.py`
- **Origin:** Human Request
- **Context:** Auditing `skills/aos-vibecode-update/scripts/clean_node_modules.py` revealed five root causes behind missed `.firebase/*/functions/.next` & `functions/node_modules` caches and disk-usage discrepancies: (1) `.firebase` was pruned even under `--targets node_modules`, hiding `.firebase/*/functions/node_modules`; (2) `.firebase/` without a sibling `firebase.json` at the exact level and `.firebase/*/functions/.next` without a sibling `package.json` were skipped; (3) `list_running_dev_processes()` matched `"node"` as a substring of `clean_node_modules.py` in its parent shell and IDE/language-server processes, while `find_locking_pids()` lacked path-boundary matching, causing false-positive skips; (4) `delete_entries()` counted deleted size without verifying `not entry.path.exists()` post-`rmtree`; and (5) `dir_size_bytes()` summed logical `st_size` without hardlink deduplication instead of POSIX/APFS allocated blocks (`st_blocks * 512`).
- **Decision:** Updated `clean_node_modules.py` to prune `.firebase` only when `.firebase` itself is matched (`include_caches`), support ancestor `firebase.json` and Firebase cache markers (`functions`/`hosting`/`hosting.*.cache`) plus `.firebase` build context for nested `.next`/`node_modules`, match dev processes by executable basename + path-boundary regex (excluding self/parent PIDs and IDE helpers, with PID + command in skip logs), verify post-`rmtree` non-existence before counting freed space, and compute allocated disk blocks (`st_blocks * 512`) with `(st_dev, st_ino)` hardlink deduplication. Synced `skills/aos-vibecode-update/SKILL.md` and added regression tests in `tests/test_guardrail.py`.
- **Impact:** `skills/aos-vibecode-update/scripts/clean_node_modules.py`, `skills/aos-vibecode-update/SKILL.md`, `tests/test_guardrail.py`, `decision.md`.

### [12.12.2026] - Extend `aos-vibecode-update` Cleanup to Next.js (`.next`) and Firebase (`.firebase`) Build Caches
- **Origin:** Human Request
- **Context:** Next.js and Firebase projects accumulate large generated build caches (`.next`, `.firebase`, `.firebase/*/functions/.next`) alongside `node_modules` that consume significant disk space across repositories.
- **Decision:** Extended `skills/aos-vibecode-update/scripts/clean_node_modules.py` with `--targets {all,node_modules,caches}` (default `all`) to safely match real `.next` directories anchored by a sibling `package.json` and real `.firebase` directories anchored by a sibling `firebase.json` (pruning `.firebase` descent when anchored to avoid double-counting nested `.firebase/*/functions/.next`, while still matching standalone `.firebase/*/functions/.next` if no root `firebase.json` is present). Added `firebase` to active-process detection, lockfile-aware Next.js rebuild commands, and synced `skills/aos-vibecode-update/SKILL.md`, `README.md`, `Architecture.md`, and `tests/test_guardrail.py`.
- **Impact:** `skills/aos-vibecode-update/scripts/clean_node_modules.py`, `skills/aos-vibecode-update/SKILL.md`, `README.md`, `Architecture.md`, `tests/test_guardrail.py`, `decision.md`.

### [12.12.2026] - Add On-Demand `node_modules` Cleanup & Stale Unmerged Branch Reporting to `aos-vibecode-update`
- **Origin:** Human Request
- **Context:** JavaScript/TypeScript repositories and monorepo workspaces accumulate large `node_modules` directories across projects, while unmerged stale branches (>30 days old) accumulate silently without visibility. Ad-hoc deletion risks following symlinks, deleting non-package directories, interrupting active dev servers, or losing unmerged work.
- **Decision:** Added Section 3 (`On-Demand node_modules Cleanup`) and Section 2 step 4 (dry-run stale unmerged branch reporting) to `skills/aos-vibecode-update/SKILL.md`, backed by two zero-dependency Python helpers: `skills/aos-vibecode-update/scripts/clean_node_modules.py` (single-repo + multi-repo scan, real-directory + sibling `package.json` checks, active JS/TS dev-process warnings, strict `--advisory` dry-run, explicit confirmation defaulting to No, and lockfile-specific restore commands) and `skills/aos-vibecode-update/scripts/check_stale_branches.py` (strictly read-only dry-run report of local/remote unmerged branches >= `--days`, default `30`, never auto-deleting). Synced `README.md`, `Architecture.md`, and added unit tests in `tests/test_guardrail.py`.
- **Impact:** `skills/aos-vibecode-update/SKILL.md`, `skills/aos-vibecode-update/scripts/clean_node_modules.py`, `skills/aos-vibecode-update/scripts/check_stale_branches.py`, `README.md`, `Architecture.md`, `tests/test_guardrail.py`, `decision.md`.

### [06.12.2026] - Enforce Deterministic ADR Writes in `Stop` Hook (`hooks/adr_check.py`)
- **Origin:** Human Request
- **Context:** Agents exited the 3-Stage Loop twice without prepending an ADR to `decision.md`. An inversion audit found two root causes: `hooks/adr_check.py` short-circuited to `allow` whenever `decision.md` was unmodified in `git status --porcelain` (blind to untouched `decision.md`, committed branch changes, and whitespace-only edits), and `skills/vibe-coder/SKILL.md` was missing Stage 3 step 2 after v2.0 compression.
- **Decision:** Upgraded `hooks/adr_check.py` (wired to `Stop` in `hooks.json`) to detect tracked source changes across both the working tree and `<merge-base>..HEAD`, require a newly added `[DD.MM.YYYY]` ADR heading in `decision.md` when changes exceed the trivial threshold (`VIBE_CODER_ADR_MIN_LINES`, default `5`), emit a terse `stderr` diagnostic alongside Antigravity's `{"decision": "continue", "reason": "..."}` rejection payload, and support clean escape hatches (`NO_ADR:` marker in prompt/commit, `VIBE_CODER_NO_ADR=1`, trivial diffs, Stage 1 `docs/feature/*/plan.md` edits, and `continuationActive`). Restored Stage 3 step 2 in `skills/vibe-coder/SKILL.md`, synced `Architecture.md`, and added zero-dependency unit tests in `tests/test_guardrail.py`.
- **Impact:** `hooks/adr_check.py`, `skills/vibe-coder/SKILL.md`, `Architecture.md`, `tests/test_guardrail.py`, `docs/feature/adr-stop-gate/plan.md`, `decision.md`.

### [27.11.2026] - Vendor `caveman` and `caveman-compress` Skills (Apache-2.0) with Guardrail Exemptions
- **Origin:** Human Request
- **Context:** Users wanted optional token-saving terse response mode (`caveman`) and local natural-language file compression (`caveman-compress`) bundled directly into the v2.0 Antigravity plugin without introducing external CLI/proxy binaries, telemetry, or compressed/degraded governance artifacts.
- **Decision:** Vendored only the pure Markdown `SKILL.md` definitions and upstream Apache-2.0 `LICENSE` from `https://github.com/JuliusBrussee/caveman` into `skills/caveman/` and `skills/caveman-compress/`; adapted `caveman-compress` to run 100% locally using Antigravity's native file tools with zero external CLI or API scripts; added explicit compression exemptions in `rules/AGENTS.md` and both vendored `SKILL.md` files prohibiting caveman prose/compression on `decision.md`, `docs/feature/*/plan.md`, and security/project audit reports (`aos-check-for-security-issues`, `aos-audit-project`, `aos-audit.md`); synced `plugin.json`, `README.md`, and `Architecture.md` to 8 skills; and added regression assertions in `tests/test_guardrail.py`.
- **Impact:** `skills/caveman/SKILL.md`, `skills/caveman/LICENSE`, `skills/caveman-compress/SKILL.md`, `skills/caveman-compress/LICENSE`, `AGENTS.md`, `plugin.json`, `README.md`, `Architecture.md`, `tests/test_guardrail.py`, `decision.md`.

### [27.11.2026] - Refactor `vibe-coding-guardrail` to v2.0 Antigravity-Native Python Plugin
- **Origin:** Human Request
- **Context:** v1.3.1 carried Node.js runtime plumbing (`package.json`, `bin/*.mjs`, `guardrail.test.mjs`), multi-vendor abstractions (`ai-rules.json`, Engine Profiles), a heavy 7-Phase/3-gate prompt loop, startup `git fetch --prune` calls that failed offline/in sandboxes, and recurring skill-count drift between `skills/` and docs.
- **Decision:** Refactored the repository into a zero-dependency Python (3.9+ / 3.11+ stdlib-only) Antigravity-native plugin (`v2.0.0`): removed Node.js CLIs and multi-vendor profile layers; relocated canonical skills to `skills/` and templates to `references/scaffolding-templates.md`; moved deterministic enforcement into root `hooks.json` (`hooks/session_start.py` read-only local branch check, `hooks/branch_guard.py` PreToolUse commit/push guard, `hooks/adr_check.py` Stop ADR validator); compressed `vibe-coder` into a 3-Stage Loop with a single configurable gate (`pause` vs `advisory`); moved on-demand remote pruning and branch cleanup into `aos-vibecode-update`; and replaced `guardrail.test.mjs` with `tests/test_guardrail.py` enforcing Single Source of Truth skill-drift checks and hook unit tests.
- **Impact:** `plugin.json`, `hooks.json`, `hooks/session_start.py`, `hooks/branch_guard.py`, `hooks/adr_check.py`, `skills/*/SKILL.md`, `references/scaffolding-templates.md`, `AGENTS.md`, `README.md`, `Architecture.md`, `dev.md`, `CHANGELOG.md`, `INITIATIVE.md`, `tests/test_guardrail.py`, `decision.md`.

### [19.11.2026] - Apply `skill-evaluation` Fixes to `vibe-coder` and `aos-vibecode`
- **Origin:** Human Request
- **Context:** Evaluating `.agent/skills/vibe-coder/SKILL.md` and `.agent/skills/aos-vibecode/SKILL.md` with `fabricioctelles/skills` (`skill-evaluation` v2.1.0) surfaced duplication with `AGENTS.md`, buried 7-Phase workflow steps, unconditional Next.js/Firebase & scaffolding boilerplate, description drift, and missing `Gotchas` / per-patch verification gates.
- **Decision:** Extracted conditional README badge, `package.json`, and ADR templates into `.agent/skills/vibe-coder/references/scaffolding-templates.md`; moved the 7-Phase FDD workflow to the top of `vibe-coder/SKILL.md`; deduplicated `AGENTS.md` execution rules into concise pointers; scoped Next.js/Firebase rules in `aos-vibecode/SKILL.md` behind a conditional check; tightened both frontmatter descriptions; and added `## Gotchas` + a per-patch verification gate.
- **Impact:** `.agent/skills/vibe-coder/SKILL.md`, `.agent/skills/vibe-coder/references/scaffolding-templates.md`, `.agent/skills/aos-vibecode/SKILL.md`, `decision.md`.

### [15.11.2026] - Add `/aos-vibecode-update` Skill and Simplify `README.md` Update Section
- **Origin:** Human Request
- **Context:** Manual `git pull` and CLI `init-guardrail.mjs` update commands in `README.md` were verbose compared to triggering updates directly via an Antigravity slash/skill prompt.
- **Decision:** Created `.agent/skills/aos-vibecode-update/SKILL.md` to pull the latest plugin, refresh global symlinks, and batch-update single or parent-folder repositories via `init-guardrail.mjs`; simplified `README.md` to use `/aos-vibecode-update` while keeping `init-guardrail.mjs --all` documented in `dev.md`; updated `Architecture.md` and `tests/guardrail.test.mjs`.
- **Impact:** `.agent/skills/aos-vibecode-update/SKILL.md`, `README.md`, `Architecture.md`, `tests/guardrail.test.mjs`, `decision.md`, `docs/feature/aos-vibecode-update-skill/plan.md`.

### [15.11.2026] - Extract `Architecture.md`, Restructure `README.md` & `dev.md`, and Add Session Termination Telemetry
- **Origin:** Human Request
- **Context:** `README.md` mixed architectural diagrams, profile creation, and runtime scripts with installation/prompts; Option 1 global plugin users lacked a clear update & version-check section; and `vibe-coder` + `aos-*` skills did not emit version/token metadata at session termination.
- **Decision:** Created `Architecture.md` for system diagrams, skill/profile tables, metadata contracts, and benchmarks; trimmed `README.md` and added **Updating the Global Plugin & Verifying Your Version**; consolidated custom AI model profiles (`aos-create-profile`) and runtime scripts into `dev.md` with zero AI slop; added a standardized **Session Termination** footer (`Guardrail: aos Vibe Coding Guardrail v<version> | Skill: <skill-name> | Tokens: <exact count or "N/A (not exposed by runtime)">`) to `vibe-coder` and all 4 `aos-*` sub-skills; and updated `tests/guardrail.test.mjs`.
- **Impact:** `Architecture.md`, `README.md`, `dev.md`, `.agent/skills/vibe-coder/SKILL.md`, `.agent/skills/aos-audit-project/SKILL.md`, `.agent/skills/aos-vibecode/SKILL.md`, `.agent/skills/aos-verify/SKILL.md`, `.agent/skills/aos-check-for-security-issues/SKILL.md`, `tests/guardrail.test.mjs`, `decision.md`, `docs/feature/docs-restructure-session-telemetry/plan.md`.

### [15.11.2026] - Enforce Session-Start Obsolete Merged Branch Cleanup
- **Origin:** Human Request
- **Context:** Starting a `vibe-coder` session in repositories with accumulated merged feature/chore/fix branches caused branch clutter and stale refs.
- **Decision:** Added a mandatory **Session-Start Obsolete Branch Cleanup** step to `vibe-coder` (`.agent/skills/vibe-coder/SKILL.md` Section 2 & Phase 1) and synced the rule into `AGENTS.md`: prune stale refs (`git fetch --prune`), auto-delete local merged branches (excluding protected and current branches), and prompt for human confirmation before deleting merged `origin/*` remote branches.
- **Impact:** `.agent/skills/vibe-coder/SKILL.md`, `AGENTS.md`, `tests/guardrail.test.mjs`, `decision.md`, `docs/feature/session-start-branch-cleanup/plan.md`.

### [01.11.2026] - Enforce Explicit Step 5 (Branch, Commit, Push & Open Draft PR) in `aos-audit-project`
- **Origin:** Human Request
- **Context:** Standalone invocations of `aos-audit-project` stopped at Step 4 after applying optimizations and generating `aos-audit.md` without automatically creating an isolated branch, committing, pushing, and opening a Draft PR.
- **Decision:** Added Step 5 (`Branch, Commit, Push & Open Draft PR`) to `.agent/skills/aos-audit-project/SKILL.md` (which also updates the symlinked global skill and plugin copy automatically) and added test verification in `tests/guardrail.test.mjs`.
- **Impact:** `.agent/skills/aos-audit-project/SKILL.md`, `skills/aos-audit-project/SKILL.md`, `tests/guardrail.test.mjs`, `decision.md`, `aos-audit.md`.

### [01.11.2026] - Bundle as Antigravity Plugin (`plugin.json`), Add Stack-Aware `package.json` Check & Release `v1.2.0`
- **Origin:** Human Request | Agent Proposal
- **Context:** Not all repositories are Node.js projects with a `package.json`, and loose global skills do not automatically activate `AGENTS.md` rules across new workspaces. Additionally, previously audited repositories needed a migration check for legacy date formats and entry ordering in `decision.md`.
- **Decision:** Packaged the repository as an Antigravity Plugin (`plugin.json`, `rules/AGENTS.md`, `assets/logo.svg`, `skills/`), updated `vibe-coder/SKILL.md` and `aos-audit-project/SKILL.md` for stack-aware `package.json` checks and legacy date/order migration, updated all READMEs and `dev.md`, and bumped version to `1.2.0`.
- **Impact:** `plugin.json`, `assets/logo.svg`, `rules/AGENTS.md`, `skills`, `.agent/skills/vibe-coder/SKILL.md`, `.agent/skills/aos-audit-project/SKILL.md`, `README.md`, `.agent/skills/README.md`, `dev.md`, `package.json`, `CHANGELOG.md`, `decision.md`, `aos-audit.md`, `tests/guardrail.test.mjs`.

### [01.11.2026] - Add `profile-automation.md`, Weekly Wednesday Automations & Release `v1.1.0`
- **Origin:** Human Request | Agent Proposal
- **Context:** Unattended scheduled runs in the Antigravity Automations tab require a profile that does not pause waiting for interactive human confirmation (`gate_behavior: "advisory"`), along with clear recipes for weekly Wednesday audits (`aos-audit-project` & `aos-check-for-security-issues`) and creating custom profiles for specific AI models.
- **Decision:** Created `.agent/skills/vibe-coder/profiles/profile-automation.md`, documented Weekly Wednesday Automations and custom AI model profile creation in `README.md`, `.agent/skills/README.md`, and `dev.md`, bumped version to `1.1.0` (`package.json`, `README.md`, `CHANGELOG.md`), and expanded `tests/guardrail.test.mjs`.
- **Impact:** `.agent/skills/vibe-coder/profiles/profile-automation.md`, `README.md`, `.agent/skills/README.md`, `dev.md`, `package.json`, `CHANGELOG.md`, `decision.md`, `aos-audit.md`, `tests/guardrail.test.mjs`.

### [01.11.2026] - Symlink Global Skills for Live Cross-Project Updates
- **Origin:** Human Request
- **Context:** Static copies (`cp -R`) in `~/.gemini/antigravity/skills/` and `~/.gemini/config/skills/` required manual re-copying after skill updates and did not resolve `../vibe-coder/profiles/profile-antigravity.md` relative to global skill directories when used in external repositories without a local `.agent/skills/` copy.
- **Decision:** Replaced static copies in `~/.gemini/antigravity/skills/` and `~/.gemini/config/skills/` with direct symlinks (`ln -sfn`) to `.agent/skills/*`, updated `README.md` and `dev.md` global installation instructions to use symlinks, and updated all `aos-*` sub-skills to resolve `../vibe-coder/profiles/profile-antigravity.md` relative to the skill directory.
- **Impact:** `README.md`, `dev.md`, `.agent/skills/*/SKILL.md`, `decision.md`.

### [01.11.2026] - Prepare `v1.0.0` Release & `CHANGELOG.md`
- **Origin:** Human Request
- **Context:** With the 7-Phase FDD Orchestrator, Engine Profile architecture, 4 `aos-*` sub-skills, CLI utilities, and strict AI workflow rules complete and verified, the project is ready for its first tagged release (`v1.0.0`).
- **Decision:** Created `CHANGELOG.md` (`[1.0.0] - 01.11.2026`), added `CHANGELOG.md` verification to `tests/guardrail.test.mjs`, and prepared annotated tag `v1.0.0` and GitHub Release.
- **Impact:** `CHANGELOG.md`, `decision.md`, `aos-audit.md`, `docs/feature/release-v1.0.0/plan.md`, `tests/guardrail.test.mjs`.

### [01.11.2026] - Decouple Engine-Neutral 7-Phase FDD Workflow Chassis from Engine Profiles
- **Origin:** Human Request | Agent Proposal
- **Context:** The `.agent/skills/` suite needed to separate engine-neutral workflow orchestration (7-phase FDD loop, checkpoint gates, Git isolation, `decision.md`) from model-specific engine parameters (`max_patch_size`, `patch_strategy`, `type_safety`, `review_depth`, `gate_behavior`).
- **Decision:** Created `.agent/skills/vibe-coder/profiles/_schema.md` and default production profile `.agent/skills/vibe-coder/profiles/profile-antigravity.md`, refactored `vibe-coder/SKILL.md` and all 4 `aos-*` sub-skills to consume profile parameters dynamically without hardcoded model dependencies, added `aos-create-profile` (`bin/aos-create-profile.mjs`), documented the architecture in `.agent/skills/README.md` and root `README.md`, and expanded `tests/guardrail.test.mjs`.
- **Impact:** `.agent/skills/vibe-coder/profiles/_schema.md`, `.agent/skills/vibe-coder/profiles/profile-antigravity.md`, `.agent/skills/README.md`, `.agent/skills/*/SKILL.md`, `bin/aos-create-profile.mjs`, `package.json`, `README.md`, `decision.md`, `aos-audit.md`, `tests/guardrail.test.mjs`.

### [01.11.2026] - Standardize `DD.MM.YYYY` Date Format Across All Docs, Skills & Tests
- **Origin:** Human Request
- **Context:** The date format needed to be corrected from `MM.DD.YYYY` to `DD.MM.YYYY` (e.g., `[01.11.2026]` and `[31.10.2026]`) across `decision.md`, `aos-audit.md`, `README.md`, all `.agent/skills/`, and `tests/guardrail.test.mjs`.
- **Decision:** Updated all dates and templates to `DD.MM.YYYY` (`### [DD.MM.YYYY] - Title` in `decision.md`, `DD.MM.YYYY` in `aos-audit.md`), updated the date parser in `tests/guardrail.test.mjs` to parse `DD.MM.YYYY` (`dd`, `mm`, `yyyy`) while verifying newest-to-oldest order, and synced global skills.
- **Impact:** `decision.md`, `aos-audit.md`, `README.md`, `.agent/skills/vibe-coder/SKILL.md`, `.agent/skills/aos-audit-project/SKILL.md`, `.agent/skills/aos-vibecode/SKILL.md`, `docs/feature/date-format-and-readme-prompts/plan.md`, `tests/guardrail.test.mjs`.

### [01.11.2026] - Fuse Strict AI Workflow & Git Rules into `AGENTS.md` and Vendor-Neutral `ai-rules.json`
- **Origin:** Human Request
- **Context:** The guardrail needed strict operational rules (*Never work on main*, *Test on the branch*, *Push, do not merge*, *Verify before writing*, *Look Before You Leap*, *Dependency Lockdown*, *Fix your own bugs*, *Commit atomicity*, *Documentation Sync*, *Explain the Fix*, and *Zero AI Slop*) fused into `AGENTS.md` alongside a vendor-neutral JSON manifest (`ai-rules.json`) and enforced across `vibe-coder`, `aos-audit-project`, and `aos-vibecode`.
- **Decision:** Fused the rules into `AGENTS.md` and `ai-rules.json`, embedded them in `.agent/skills/vibe-coder/SKILL.md`, `.agent/skills/aos-audit-project/SKILL.md`, and `.agent/skills/aos-vibecode/SKILL.md`, updated `bin/init-guardrail.mjs` to distribute `ai-rules.json`, updated `aos-audit.md`, expanded `tests/guardrail.test.mjs` (`7/7` passing), and synced global skills.
- **Impact:** `AGENTS.md`, `ai-rules.json`, `.agent/skills/vibe-coder/SKILL.md`, `.agent/skills/aos-audit-project/SKILL.md`, `.agent/skills/aos-vibecode/SKILL.md`, `bin/init-guardrail.mjs`, `README.md`, `dev.md`, `aos-audit.md`, `decision.md`, `docs/feature/strict-ai-workflow-rules/plan.md`, `tests/guardrail.test.mjs`.

### [31.10.2026] - Enforce Default 5-Badge Header Row in `README.md`, `vibe-coder`, `aos-audit-project`, and `aos-vibecode`
- **Origin:** Human Request
- **Context:** Audited and vibecoded repositories needed a standardized 5-badge header row (`Version`, `License`, `Build Status`, `Firebase`/Stack, and `Gemini` or whichever AI provider is used) enforced by `vibe-coder`, `aos-audit-project`, and `aos-vibecode`.
- **Decision:** Added the 5-badge header row to `README.md`, codified the 5-badge requirement into `.agent/skills/vibe-coder/SKILL.md`, `.agent/skills/aos-audit-project/SKILL.md`, and `.agent/skills/aos-vibecode/SKILL.md`, updated `tests/guardrail.test.mjs` and `aos-audit.md`, and synced the updated skills into `~/.gemini/antigravity/skills/` and `~/.gemini/config/skills/`.
- **Impact:** `README.md`, `.agent/skills/vibe-coder/SKILL.md`, `.agent/skills/aos-audit-project/SKILL.md`, `.agent/skills/aos-vibecode/SKILL.md`, `aos-audit.md`, `decision.md`, `docs/feature/readme-default-badges/plan.md`, `tests/guardrail.test.mjs`, `~/.gemini/antigravity/skills/`, `~/.gemini/config/skills/`.

### [31.10.2026] - Enable Automatic Model Invocation in `vibe-coder` Frontmatter & Global Config Root
- **Origin:** Agent Proposal
- **Context:** The YAML frontmatter snippet included `disable-model-invocation: true`, which prevented Antigravity from exposing `vibe-coder` in `<skills>` for automatic model activation, and Antigravity's global discovery also scans `~/.gemini/config/skills/`.
- **Decision:** Removed `disable-model-invocation: true` from `.agent/skills/vibe-coder/SKILL.md`, added a regression assertion in `tests/guardrail.test.mjs`, and synced all 5 skills to both `~/.gemini/antigravity/skills/` and `~/.gemini/config/skills/`.
- **Impact:** `.agent/skills/vibe-coder/SKILL.md`, `README.md`, `dev.md`, `decision.md`, `tests/guardrail.test.mjs`, `~/.gemini/antigravity/skills/`, `~/.gemini/config/skills/`.

### [31.10.2026] - Integrate 7-Phase FDD Workflow, `aos-audit-project` Sub-Skill, and Standard Package/README Metadata
- **Origin:** Human Request | Agent Proposal
- **Context:** The guardrail needed a dedicated project structure auditor (`aos-audit-project` generating `aos-audit.md`), the 7-Phase Feature-Driven Development (FDD) loop with explicit gateway checkpoints integrated into `vibe-coder`, global `~/.gemini/antigravity/skills/` installation instructions and attribution/support footer in `README.md`, and standardized `author`, `keywords`, and `repository` fields in `package.json` across all audited and vibecoded projects.
- **Decision:** Selected Approach C (Pragmatic Balance): created `.agent/skills/aos-audit-project/SKILL.md`, merged the 7-Phase FDD protocol and `package.json` / `README.md` standards into `.agent/skills/vibe-coder/SKILL.md`, updated `README.md` and `package.json` (`v1.0.0`), synced all 5 skills to `~/.gemini/antigravity/skills/`, and expanded `tests/guardrail.test.mjs` (`6/6` tests).
- **Impact:** `.agent/skills/vibe-coder/SKILL.md`, `.agent/skills/aos-audit-project/SKILL.md`, `README.md`, `package.json`, `decision.md`, `docs/feature/fdd-workflow-and-audit/plan.md`, `tests/guardrail.test.mjs`, `~/.gemini/antigravity/skills/`.

### [31.10.2026] - Add `init-guardrail` CLI Installer (`bin/init-guardrail.mjs`)
- **Origin:** Human Request
- **Context:** Users adopting `vibe-coding-guardrail` needed a single command (`npx` / CLI script) to copy `.agent/skills/` and `AGENTS.md` into a target repository without manual file copying.
- **Decision:** Implemented a zero-dependency ES module CLI script in `bin/init-guardrail.mjs` (≤ 35 lines), registered `"bin": { "init-guardrail": "./bin/init-guardrail.mjs" }` in `package.json`, updated `initiative.md` and `dev.md`, and added an isolated temporary-directory unit test in `tests/guardrail.test.mjs`.
- **Impact:** `bin/init-guardrail.mjs`, `package.json`, `initiative.md`, `dev.md`, `decision.md`, `tests/guardrail.test.mjs`.

### [31.10.2026] - Standardize Repository Scaffolding & Community Documentation
- **Origin:** Human Request | Agent Proposal
- **Context:** Section 1 and Section 2 of the `vibe-coder` protocol require a Git repository initialized on an isolated branch (`chore/vibe-coder-scaffold`), core documentation files (`README.md`, `initiative.md`, `dev.md`, `decision.md`), a hardened `.gitignore`, and a standardized `package.json` (`dev`, `build`, `test`, `test:unit`, `lint`) sanitized for public community release.
- **Decision:** Initialized Git on branch `chore/vibe-coder-scaffold`, documented the Shift-Left Repository pattern, RSC performance rules, Zod grounding schemas, and dual-environment Vitest/ESLint gates from `stefanasemota` reference projects, added an Antigravity installation and usage guide to `dev.md`, and created a zero-dependency Node.js test suite (`tests/guardrail.test.mjs`) to verify protocol compliance automatically.
- **Impact:** `README.md`, `initiative.md`, `dev.md`, `decision.md`, `docs/reference-architecture.md`, `.nvmrc`, `AGENTS.md`, `.gitignore`, `package.json`, `tests/guardrail.test.mjs`, `.agent/skills/aos-*/SKILL.md`.

### [31.10.2026] - Initialize `vibe-coder` Skill and Sub-Skill Triad
- **Origin:** Human Request
- **Context:** The workspace contained a draft `SKILL.md` describing the `vibe-coder` protocol and needed to be structured into a valid Antigravity workspace skill directory (`.agent/skills/vibe-coder/SKILL.md`) alongside its three orchestrated sub-skills (`aos-vibecode`, `aos-verify`, `aos-check-for-security-issues`).
- **Decision:** Extracted the clean YAML frontmatter and protocol specification into `.agent/skills/vibe-coder/SKILL.md`, removed the temporary root `SKILL.md` wrapper, and authored dedicated `SKILL.md` definitions for `aos-vibecode`, `aos-verify`, and `aos-check-for-security-issues`.
- **Impact:** `.agent/skills/vibe-coder/SKILL.md`, `.agent/skills/aos-vibecode/SKILL.md`, `.agent/skills/aos-verify/SKILL.md`, `.agent/skills/aos-check-for-security-issues/SKILL.md`.
