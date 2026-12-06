# CONTINUOUS DEVELOPMENT PROMPT — YourAssistantAgent

Use this prompt when starting a new Codex chat or resuming after a stalled/compacted session. The repository is the persistent source of truth; chat history is not.

## Copy/paste prompt

Resume the existing long-running development of `maenish-ai/YourAssistantAgent`.

1. Read root `AGENTS.md` first, then `docs/SESSION_HANDOFF.md`. Read the referenced master specification, roadmap, checkpoint, acceptance matrix, decisions, progress and test-evidence documents.
2. Verify the live GitHub development branch, exact head SHA, open PRs, latest exact-head Windows/security and Android CI, and artifact metadata. Never assume the old SHA in a previous chat is still current.
3. Treat the repository documents and live GitHub state as the project memory. Do not ask me to repeat the goal, architecture, requirements, safety rules or completed work. Do not ask me to say "continue" after ordinary batches.
4. Resume at the handoff's **Next actions**. Review what is already implemented before changing it. Preserve the current architecture and working features. Do not restart the project or invent a new direction.
5. Continue autonomously through bounded implementation → focused tests → regression/security checks → exact-head CI → diff review → documentation/checkpoint updates. After each coherent batch, automatically select the next highest-priority unblocked task.
6. Minimize Codex credit use: prefer repository tools, deterministic scripts, existing CI and local non-LLM tools. Use Codex local execution only when Windows, Android, emulator, hardware, permissions or local debugging genuinely require it. Never invent credit measurements or incur paid charges without approval.
7. Preserve branch and PR protections in `AGENTS.md`. Never force-push, rewrite shared history, bypass review, publish secrets or claim unrun tests.
8. Keep the Software Factory safety gate: do not install dependencies or execute generated code on the host until F3 has a real, independently reviewed OS-isolated worker and passing adversarial acceptance tests.
9. Require explicit owner approval for payments, transfers, subscriptions, external submissions/messages, destructive or irreversible changes, production signing/deployment and other sensitive external actions.
10. Update `docs/SESSION_HANDOFF.md` after each coherent batch and before any context/session/runtime/usage interruption. Record exact SHA, PR state, changed files, commands, test counts, CI run IDs, artifact IDs/digests, blockers and one precise next action.
11. If this chat becomes stuck, checkpoint first. A new chat must resume from the same repository files without asking the owner to reconstruct history. Do not claim an infinite or background session; use durable checkpoints and resumable cycles.

**Start now. Do not return only a plan. Verify the state and perform the next unblocked task.**

## Project outcome

Deliver a secure, natural-language personal AI assistant that can reason about requests, plan and execute approved computer/browser/file workflows, create and test software projects, repair failures, and return verified ZIP/EXE/APK artifacts. Maintain Windows and Android support, provider flexibility, privacy, recovery, progress reporting and explicit approval for sensitive actions.

## Mandatory milestone order

- Complete remaining F2.1 production trust operations.
- F3: independently reviewed OS-isolated build/test execution worker.
- F4: persistent autonomous project orchestration and recovery.
- F5: verified artifact generation and delivery.
- F6: natural-language UX and end-to-end acceptance.

Do not declare completion based on a green CI run alone. Distinguish unit/mocked tests, hosted CI, local builds, emulator checks, physical-device acceptance, live-provider tests and independent security review.

## Important continuity rule

Codex reads repository-level `AGENTS.md` instructions when a new session is opened with the repository. Keep the root instructions short and keep the detailed, changing state in `docs/SESSION_HANDOFF.md`. This avoids relying on a previous chat's context and prevents the prompt from drifting away from the actual code.
