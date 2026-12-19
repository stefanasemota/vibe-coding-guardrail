---
name: aos-check-for-security-issues
description: Defensive security audit sub-skill for the vibe-coder protocol. Use before committing or opening a pull request (or in scheduled advisory runs) to scan for hardcoded secrets, unvalidated inputs, exposed internet-facing endpoints, missing auth/MFA or rate limiting, overly broad permissions, PII leakage, insecure security rules, and unpatched CVEs using free/open-source tools.
---

# `aos-check-for-security-issues` — Defensive Security Audit

## Purpose
Prevents credential leaks, injection vectors, unpatched CVEs, exposed internet-facing attack surfaces, privilege escalations, and PII exfiltration from entering version control or production. Designed to counter both conventional exploits and high-velocity automated attacks (e.g., Agentic Offensive Frameworks / AOFs) using **100% free, native, or open-source tooling** — no paid security SaaS required. Supports interactive review and unattended `advisory` scheduled sweeps.

*(Exempt from `caveman` / `caveman-compress` prose compression per `AGENTS.md`.)*

---

## Security Audit Checklist

1. **Secrets & Credential Hygiene:**
   * Scan staged and untracked files for hardcoded API keys, tokens, `.pem`/`.key` certificates, or service account files (`*service-account*.json`, `*key*.json`).
   * Confirm `.gitignore` excludes `.env*`, `.firebase/`, `.genkit/*`, and key/certificate files.
   * Ensure test configurations inject dummy keys (`mock-key-for-testing`) rather than real credentials.
   * If `gitleaks` or `trufflehog` (free OSS) is installed locally, optionally run a read-only secret scan on staged/recent commits.

2. **Server/Client Boundary & Input Sanitization:**
   * Verify server-only modules (admin SDKs, repositories, AI flows) never leak credentials or backend SDKs into client bundles.
   * Validate all external inputs, AI outputs, and user mutations against strict schemas before persisting to storage, constructing SQL/NoSQL queries, resolving file paths (path traversal), making outbound fetches (SSRF), or executing shell commands.

3. **Internet-Facing Attack Surface, Auth & Abuse Protection:**
   * **Exposed routes & unused surface:** Check HTTP/API routes, webhooks, Cloud Functions, and server actions for missing authentication, leftover debug/admin/Swagger/metrics endpoints, or unused legacy services left publicly reachable.
   * **CORS & origin policy:** Flag wildcard CORS (`Access-Control-Allow-Origin: *`) on authenticated or state-changing endpoints.
   * **Auth & MFA hardening:** Verify privileged, admin, and internet-facing login flows enforce strong authentication (MFA / Passkeys where supported by the auth provider), secure cookies (`HttpOnly`, `Secure`, `SameSite`), and strict JWT/session validation.
   * **Automated-attack resilience:** Check public endpoints (login, password reset, search, webhooks, AI/LLM endpoints) for rate limiting, brute-force throttling, request body size limits, and bot/App Check protections so high-velocity automated scanners cannot abuse them before human triage.

4. **Database, Cloud, Container & CI/CD Least Privilege:**
   * **Database & BaaS rules (e.g., `firestore.rules`, `storage.rules`):**
     * Verify every collection/bucket enforces authentication (`request.auth != null`).
     * Enforce strict ownership checks (`request.auth.uid == resource.data.ownerId` on read/write and `request.resource.data.ownerId == request.auth.uid` on create).
     * Restrict shared catalog or privileged writes to verified admin roles.
   * **Cloud & IAM:** Flag public storage buckets, unauthenticated public functions (`allUsers`), or overly broad IAM/service-account roles (e.g., `Editor`/`Owner`/`*` wildcards).
   * **Containers (`Dockerfile`, `docker-compose.yml`):** Flag containers running as `root` (missing `USER`), unpinned `:latest` base images, or unnecessarily published host ports.
   * **CI/CD workflows (`.github/workflows/*`):** Verify `permissions:` follows least privilege (no default write-all `GITHUB_TOKEN`) and third-party actions are pinned to versions/SHAs.

5. **Data Exfiltration & Transport Hygiene:**
   * Check API responses, error handlers, and structured logs to ensure PII, stack traces, tokens, or internal infrastructure details are not over-fetched or leaked.
   * Verify security headers (`Content-Security-Policy`, `Strict-Transport-Security`, `X-Content-Type-Options`, `X-Frame-Options` / `frame-ancestors`) and HTTPS/TLS enforcement on web apps and APIs.

6. **Dependency, CVE & Automated Patch Governance Audit (Zero Paid Tools):**
   * **Stack-native CVE audits (run read-only when matching manifest/lockfile exists):**
     * Node.js: `npm audit`, `pnpm audit`, or `yarn audit`
     * Python: `pip-audit` (or `uv pip list` / `osv-scanner` if installed)
     * Go: `govulncheck ./...`
     * Rust: `cargo audit`
     * Ruby: `bundle-audit check`
     * Optional free multi-ecosystem / container scanners if installed locally: `osv-scanner --lockfile=...` or `trivy fs .` / `trivy config .`
   * **Rapid-patch triage:** Classify Critical/High CVEs in internet-facing dependencies as immediate blockers (target ≤ 24h remediation or temporary exposure restriction, per "patch first, fix later" guidance). Never install or upgrade packages automatically without explicit human approval (`AGENTS.md` Dependency Lockdown).
   * **Automated patch pipeline check:** Verify whether free automated dependency updates are configured (e.g., `.github/dependabot.yml` or `renovate.json`) and note their absence as a Medium finding on internet-facing repos.
   * **Hook & script governance:** Audit `hooks.json`, `hooks/*`, `.husky/*`, and `package.json` lifecycle scripts (`postinstall`, `prepare`) for unreviewed external fetches, obfuscated commands, or supply-chain risks.

7. **Report Format:**
   * Group findings by severity (**Critical**, **High**, **Medium**, **Low**) with exact file paths, line references, concrete exploit impact, and minimal remediation steps.
   * Explicitly list which native/OSS CVE tools were run and which were unavailable locally (without failing silently).

8. **Session Termination:**
   - Read `version` from `plugin.json` and end the response with:
     `Guardrail: aos Vibe Coding Guardrail v<version> | Skill: aos-check-for-security-issues`
     *(Only append `| Tokens: <exact count or "N/A (not exposed by runtime)">` when `VIBE_CODER_SHOW_TOKENS=true`; default `false`.)*
