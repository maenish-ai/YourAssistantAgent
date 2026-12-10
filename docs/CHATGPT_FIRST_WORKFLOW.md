# ChatGPT-First Development Workflow
## YourAssistantAgent — Cost-Optimized Engineering Policy

This document defines how development work is divided between ChatGPT, Codex, repository tools, local tools and AI providers. It is an operating policy, not a claim that tools are automatically connected to one another.

## 1. Operating principle

Use a **ChatGPT-first** workflow:

- ChatGPT is the primary architecture, reasoning, planning, code-review and integration partner.
- Use authorized GitHub/repository tools for source inspection and changes when they are available and suitable.
- Use Codex only when work genuinely requires its local execution environment or capabilities unavailable through the current ChatGPT/repository tools.
- Use deterministic local tools for exact calculations, file operations and other tasks that do not need an LLM.

The objective is to minimize Codex credit use and total operating cost without weakening testing, security, maintainability or delivery quality.

## 2. Responsibility split

### Prefer ChatGPT and repository tools for

- Reviewing repository state, issues, pull requests, commits and CI evidence.
- Architecture, technical design and milestone prioritization.
- Reading and explaining code and proposing focused changes.
- Documentation, specifications, test plans and acceptance criteria.
- Static reasoning, code review, security review and compatibility analysis.
- Preparing patches and applying repository changes through authorized GitHub tools when supported.
- Reviewing test logs and deciding the next engineering step.

### Use Codex only when necessary for

- Commands that must run in a local checkout.
- Windows-specific execution, debugging or packaging.
- Android Gradle builds, emulator runs or device-connected tests.
- Tests requiring local hardware, installed applications, drivers or OS permissions.
- Reproducing a failure that cannot be validated using available CI or repository evidence.
- Any other task whose required environment is not available through the current tools.

Do not send Codex work that can be completed reliably through ChatGPT and the authorized repository tools. Do not claim ChatGPT has run a local command, built an artifact or tested a physical device unless that action actually occurred.

## 3. Minimal Codex handoff

Before each Codex task, prepare one compact execution brief containing:

1. The exact objective and reason local execution is required.
2. The verified branch and starting commit.
3. The smallest relevant file/component scope.
4. Exact commands or test targets.
5. Acceptance criteria and expected outputs.
6. Any required safety constraints.

Ask Codex to return only the useful evidence: commands, changed paths, commit SHA, pass/fail/skip counts, relevant failure excerpts, artifact links/checksums and unresolved limitations.

Do not ask Codex to repeat repository-wide discovery, redesign settled architecture, regenerate documentation already prepared, or run unrelated test suites. Avoid parallel agents unless a real, authorized, isolated parallel task materially reduces total effort.

## 4. Cost and model routing

Choose the least expensive reliable method for each task, in this order where suitable:

1. Deterministic code, scripts and existing application functionality.
2. A suitable local open-source model already available on the owner's hardware.
3. A verified free-tier provider within its current limits.
4. An already configured provider such as Groq, subject to its actual quota and terms.
5. A paid model only when it materially improves a necessary result and the owner has explicitly authorized the cost.

Requirements:

- Check current provider limits and terms rather than assuming a service is free.
- Never enable billing, upgrade a plan, purchase credits or incur a new charge without explicit owner approval.
- Do not download large models or provision cloud infrastructure before checking hardware, storage, bandwidth, ongoing cost and free-tier constraints.
- Use bounded context, targeted retrieval, caching and concise task prompts.
- Reuse test evidence only when it matches the exact source commit and relevant environment.
- Record actual token/credit usage only when the provider exposes reliable measurements. Otherwise label estimates as estimates; never invent savings or exact credit counts.
- When cloud AI is unavailable, continue with deterministic tools and configured local models where possible, and clearly identify tasks that remain blocked.

## 5. Development cycle

For each coherent milestone:

1. Verify the latest GitHub branch, commit, working state and relevant CI.
2. Read the project instructions and current roadmap/checkpoint.
3. Select the highest-value task with clear acceptance criteria.
4. Design the smallest safe implementation.
5. Implement using ChatGPT and authorized repository tools where practical.
6. Delegate only unavoidable local execution to Codex.
7. Review the diff and run focused tests first.
8. Run broader regression, security and platform checks when the scope warrants them.
9. Commit/push the coherent, tested batch to `codex/cognitive-development`; keep all milestones there and do not merge partial work into `main`.
10. Update the project evidence and identify the next unblocked task. Use the existing Draft PR #8 as the single final integration PR, and merge to `main` only once after the complete project passes every acceptance gate.

Do not change unrelated components merely to increase the size of a batch. Do not suppress required checks to obtain a green result.

## 6. Repository and release safeguards

- Repository: `maenish-ai/YourAssistantAgent`.
- Development branch: `codex/cognitive-development`.
- Keep the repository public unless the owner explicitly changes that instruction.
- Preserve existing features, APIs, Groq integration, Windows and Android applications, browser integration, memory, recovery and ZIP open/edit/repack behavior.
- Keep all code, test, fix and documentation commits on `codex/cognitive-development` throughout development.
- Do not merge individual milestones/features into `main` and do not create intermediate PRs targeting `main`.
- Keep existing PR #8 Draft as the current candidate for the one final integration PR. After the entire project meets the full acceptance definition, complete one reviewed PR merge to `main` only; never push directly to `main`, force-push, rewrite shared history or overwrite another contributor's work.
- A green hosted workflow is evidence for that exact commit and runner only. It is not proof of physical-device acceptance, live provider quality, production signing or independent security review.
- Do not publish secrets, personal data or untrusted generated artifacts.

## 7. Reporting

After each completed batch, provide the owner with a concise Arabic report containing:

- What changed and why.
- Which work was completed through ChatGPT/repository tools.
- Which work required Codex and why.
- Exact branch, commit SHA and GitHub links.
- Commands and test results, including pass/fail/skip counts.
- Build artifacts and checksums when available.
- Measured AI/API cost, or a clearly labelled estimate when measurement is unavailable.
- Remaining defects, blockers and physical-device checks.
- The next recommended milestone.

Clearly distinguish code review, static analysis, mocked tests, hosted CI, local builds and real-device testing.

## 8. Product direction

This workflow supports the long-term goal of building YourAssistantAgent as a private, cost-efficient personal assistant with strong reasoning, planning, memory, software engineering, file/ZIP management, authorized Windows and Android control, browser workflows, voice and visual capabilities.

Build capabilities incrementally and verify them. Do not promise unrestricted device control, universal social-platform access, offline model quality or ChatGPT-equivalent performance unless the actual implementation and evidence support those claims.

**Core rule: Spend Codex credits on necessary local execution—not on work that ChatGPT and authorized repository tools can already complete.**


## Owner-facing reporting

Do not send routine progress-only messages after every small batch. Continue normal work autonomously and keep the handoff, decision log, progress, acceptance and test-evidence records current. Report only at a major verified milestone, a genuine blocker requiring owner action, or final completion. Never ask whether to continue or ask the owner to repeat an existing instruction.
