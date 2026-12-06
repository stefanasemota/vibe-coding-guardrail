# Implementation Plan: Deterministic ADR Stop Gate (`fix/adr-stop-gate`)

## 1. Scope & Root Cause
Recurring failure: during the 3-Stage Loop, agents exited twice without prepending an ADR entry to `decision.md`.

Inversion audit identified two primary root causes:
1. **`hooks/adr_check.py` (Structural Blind Spot):** Lines 119–120 short-circuit with `{"decision": "allow"}` whenever `decision.md` is unmodified in `git status --porcelain`. It never checks whether tracked source files were modified (either uncommitted in the working tree or committed on a feature branch ahead of `main`/`master`), and it never verifies that a *new* ADR heading was added.
2. **`skills/vibe-coder/SKILL.md` (Missing Stage 3 Step):** Stage 3 jumps from step `1.` directly to step `3.`; the explicit step to prepend a reverse-chronological `[DD.MM.YYYY]` ADR to `decision.md`, commit, push, and open a Draft PR was omitted during v2.0 compression.

## 2. Affected Files
- `hooks/adr_check.py` — Upgrade the `Stop` hook to enforce ADR writes deterministically whenever non-trivial tracked source changes exist without a corresponding new ADR entry in `decision.md`.
- `skills/vibe-coder/SKILL.md` — Restore missing Stage 3 step 2 (prepend ADR to `decision.md`, commit, push, and open Draft PR).
- `tests/test_guardrail.py` — Add zero-dependency `unittest` coverage proving `adr_check.py` blocks exit when source files change without an ADR, allows exit once a valid ADR is prepended, and honors all escape hatches (`NO_ADR:`, trivial diff threshold, planning-only edits, `continuationActive`, non-guardrail repos).
- `Architecture.md` — Sync `adr_check.py` responsibility description.
- `decision.md` — Prepend reverse-chronological `[06.12.2026]` ADR documenting this deterministic gate.

*(Note: `hooks.json` already wires `Stop` → `python3 ./hooks/adr_check.py` with `timeout: 10`; no `hooks.json` schema change is required.)*

## 3. Deterministic Gate Design (`hooks/adr_check.py`)
1. **Guardrail Repo Check:** Only enforce ADR presence when `decision.md` exists at the repository root (so non-guardrail repos using the global plugin are never blocked).
2. **Safety Valves:** Immediately return `{"decision": "allow"}` when:
   - `continuationActive` is `True` (prevents infinite loops on the retry turn), or
   - `terminationReason` is in `("USER_CANCELED", "ERROR", "MAX_INVOCATIONS", "MAX_TOKEN_BUDGET_EXCEEDED")`.
3. **Change Detection (Working Tree + Branch Commits):**
   - Collect modified/staged tracked files from `git status --porcelain` AND, when on a non-protected branch ahead of local `main`/`master`, files changed in `git diff --name-only <base>...HEAD`.
   - Exclude non-source/planning paths from triggering ADR enforcement: `decision.md`, `docs/feature/*/plan.md`, `aos-audit.md`, `*.orig`, and lock/cache artifacts.
4. **Escape Hatches (No Infinite Loops on Trivial Edits):**
   - **Explicit `NO_ADR:` marker:** Allow if `NO_ADR:` appears in `payload.get("lastUserInput", "")`, in the latest branch commit message (`git log -1 --pretty=%B` when ahead of base), or when `VIBE_CODER_NO_ADR=1` is set in the environment.
   - **Trivial-change threshold:** Compute total added + deleted lines across tracked source files (`git diff --numstat` across working tree + branch delta). If total changed lines `<= VIBE_CODER_ADR_MIN_LINES` (default `5`), allow exit without an ADR.
5. **ADR Verification:**
   - If non-trivial source changes exist and `decision.md` was NOT modified (or its diff does not add at least one valid `+### [DD.MM.YYYY] - ...` heading):
     - Emit a terse diagnostic to `stderr` **and** return Antigravity's native `Stop` rejection JSON on `stdout`:
       `{"decision": "continue", "reason": "[vibe-coding-guardrail] Source files changed without a new ADR in decision.md. Prepend a [DD.MM.YYYY] ADR (Origin, Context, Decision, Impact) to decision.md before exiting, or include NO_ADR: <reason> in the commit/prompt for trivial changes."}`
   - Whenever `decision.md` *is* modified (working tree or branch delta), run `validate_decision_log(content)` to enforce reverse-chronological `[DD.MM.YYYY]` ordering and all 4 required fields (`Origin`, `Context`, `Decision`, `Impact`).

## 4. Key Trade-Offs & Edge Cases
- **Antigravity `Stop` protocol (`decision: "continue"` vs. non-zero exit):** Per Antigravity's `hooks.md` contract, `Stop` hooks communicate blocks via exit `0` + stdout JSON `{"decision": "continue", "reason": "..."}` (where `reason` is injected as a system message). We also write a terse one-line summary to `stderr` for log visibility without breaking the JSON contract.
- **Stage 1 Pause Compatibility:** Editing only `docs/feature/<slug>/plan.md` during Stage 1 will not trigger the ADR gate, so interactive `gate_mode: pause` remains frictionless.
- **Committed-Before-Stop Coverage:** Checking both working-tree status and `<base>...HEAD` prevents agents from bypassing the gate by committing source changes before stopping.

## 5. Verification Commands
- `python3 -m py_compile hooks/adr_check.py tests/test_guardrail.py`
- `python3 -m unittest discover -s tests -v`
