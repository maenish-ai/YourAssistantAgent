# YourAssistantAgent — Master Project Specification V3.0

**Repository:** `maenish-ai/YourAssistantAgent`  
**Development branch:** `codex/cognitive-development`  
**Integration target:** one final reviewed PR to `main` only after the complete project is accepted. All development remains on `codex/cognitive-development`; no intermediate milestone merges. Never push directly to `main`.  
**Status:** Active development; not yet accepted as production-ready

## 1. Product objective

Evolve the existing YourAssistantAgent repository into a secure, extensible AI assistant platform that supports natural-language conversation, reasoning and task planning, persistent contextual/semantic memory, research and retrieval, software development, automated testing/debugging, application packaging and delivery, Windows/Android operation, interchangeable cloud models, and continuity across development sessions.

Preserve existing verified capabilities. Extend the current codebase incrementally; do not restart or replace working subsystems without evidence and a migration plan.

## 2. Engineering organization

### Workstream 1 — Intelligence and Cognitive Architecture
Own conversational intelligence, reasoning, semantic/episodic memory, context management, planning, model-provider abstraction, tool selection, multimodal intelligence and long-term task continuity.

### Workstream 2 — Autonomous Software Factory
Own natural-language requirements analysis, project scaffolding, frontend/backend/database/API generation, tests, debugging, compilation, ZIP/EXE/installer/APK packaging and generated documentation.

### Workstream 3 — Platforms, Cloud and Infrastructure
Own Windows and Android clients, cloud backend, AI-provider integration, authenticated cross-device communication, secure file transfer, deployment, monitoring and build automation.

### Central supervisor — ChatGPT
Maintain shared specifications; assign and sequence work; review deliverables; prevent duplicate implementations; resolve interface conflicts; integrate changes; supervise regression and acceptance testing; maintain persistent records; approve publication.

**Execution honesty:** these are the three required ownership lanes. Claim three concurrently running independent agents only when an actual agent runtime has launched them and returned verifiable outputs. Otherwise, coordinate the lanes sequentially and record the limitation.

## 3. Model-agnostic cloud intelligence

Preserve the current Groq integration while designing a provider boundary that can support OpenAI, Anthropic, Google Gemini, other OpenAI-compatible APIs and supported self-hosted inference services.

Required capabilities:
- Provider/model discovery and explicit model selection.
- Streaming and structured tool calling with strict schema validation.
- Context-window management and bounded conversation context.
- Provider health, latency and usage monitoring.
- Configurable fallback with clear user-visible provider state.
- Secure credential storage and no secrets in logs or repository files.

Benchmark candidates on reasoning, Arabic quality, programming accuracy, tool-call reliability, context capacity, latency, cost, privacy and availability. Do not infer provider availability or quality without a real request and recorded evidence. Windows and Android clients must not need rewriting when the cloud model changes.

## 4. Autonomous software factory

For a natural-language software request, the platform should:
1. Clarify requirements and constraints.
2. Produce a plan and select an appropriate stack.
3. Generate a maintainable project structure and source.
4. Configure dependencies, data model, backend and frontend.
5. Generate and execute tests; diagnose and fix failures.
6. Build, package and checksum outputs.
7. Produce documentation and deliver actual files.

Target deliverables: source ZIP, Windows EXE, Windows installer, Android APK, supported app bundles and deployment packages. Never claim delivery without a generated artifact and verified path.

## 5. Secure build and execution

Build environments must provide sandbox isolation, CPU/memory/time limits, network and filesystem controls, dependency validation, secret and malware scanning, build logs, timeouts, artifact checksums and owner authorization for sensitive operations. Generated applications must not receive unrestricted host access by default.

## 6. User experience and platform integration

The product should provide conversation history, user-controlled persistent memory, uploads/document analysis, image understanding, voice interaction, code generation, research integrations, task progress, artifact delivery and export. Clearly distinguish planning, tool execution, build execution, approval, success and errors.

Windows scope includes conversational/cloud intelligence, secure local integrations, development, file management, installation, sandboxed execution, voice and screen features where supported. Android scope includes conversation, cloud intelligence, secure file transfer, ZIP/APK delivery, voice, task monitoring, notifications and desktop integration. Pairing must be authenticated and task state consistent across devices.

## 7. Persistent continuity records

Maintain these authoritative files:
- `docs/MASTER_PROJECT_SPEC.md`
- `docs/CODEX_PROGRESS.md`
- `docs/ACCEPTANCE_MATRIX.md`
- `docs/COGNITIVE_ROADMAP.md`
- `docs/AGENT_ASSIGNMENTS.md`
- `docs/DEVELOPMENT_CHECKPOINT.md`
- `docs/DECISIONS_LOG.md`
- `docs/TEST_EVIDENCE.md`

Each checkpoint records current phase, completed/incomplete capabilities, source branch/SHA, ownership, modified files, conflicts, exact test evidence, known failures, next actions, next publication window and release/security blockers. Never rely on chat memory as the sole project state.

## 8. Development and publication lifecycle

1. Inspect repository and exact source state.
2. Analyze requirements and acceptance criteria.
3. Coordinate the three workstreams and establish clear file/interface ownership.
4. Implement in an authorized local checkout; parallelize only where safe and actually supported.
5. Integrate coherent changes within `codex/cognitive-development`.
6. Run focused tests, security/static checks and regression tests on the development branch.
7. Review the complete diff and artifact integrity.
8. Commit and publish each coherent development batch to `codex/cognitive-development`; preserve a single Draft integration PR as the eventual final review vehicle.
9. Verify applicable CI on the exact development-branch head and record evidence.
10. Update the checkpoint and continue to the next unblocked task automatically.

All code, tests, fixes, documentation and milestones remain on `codex/cognitive-development` while the project is being built. Do not merge individual milestones or standalone features into `main`, and do not create intermediate PRs targeting `main`. Keep existing PR #8 Draft as the current candidate for the single final integration PR. Only after the complete product satisfies the full definition of completion—including F0–F6, physical/platform acceptance, independent F3 security review, verified artifacts and all required checks—prepare one final reviewed PR from `codex/cognitive-development` to `main` and merge it once after exact-head CI, reviews and branch protection pass. Verify post-merge `main` build/smoke checks and record the final merge SHA and artifacts. Never push directly to `main` or bypass required reviews. Production releases/deployments/signing, purchases, destructive actions and external submissions still require separate approval.

## 9. Testing and final acceptance

Every capability needs explicit acceptance criteria and reproducible evidence: unit, integration, security and regression tests; platform builds; artifact integrity; cross-platform compatibility; and real-device tests where relevant. A successful CI build is not equivalent to product acceptance.

Production readiness additionally requires real local/Arabic embedding-model evaluation, physical Windows/Android/browser/network/audio acceptance, live relay verification, independent security review, target-platform storage/ACL and OS-memory threat assessment, and authorized production signing. Keep unsafe or incomplete write/parameterized procedures disabled until their schemas, approvals and recovery evidence are reviewed.

## 10. Roadmap

1. Repository and architecture audit.
2. Three-workstream coordination and shared contracts.
3. Cloud intelligence and interchangeable models.
4. Advanced reasoning and memory.
5. Autonomous software factory.
6. Secure build and packaging.
7. Windows/Android integration.
8. Multimodal intelligence and voice.
9. Security and performance.
10. Integrated release candidate.
11. Real-device acceptance.
12. Production readiness.

A phase is complete only when its acceptance criteria have reproducible evidence.


## 11. Canonical development prompt and cross-chat continuity

The single full operating prompt is `docs/CONTINUOUS_DEVELOPMENT_PROMPT.md`. Root `AGENTS.md` is the automatic repository-workspace entry point and requires every new session to read that prompt and then `docs/SESSION_HANDOFF.md`. The master prompt defines enduring requirements and execution rules; the handoff defines the changing current state and next action. Do not maintain competing prompt copies or rely on chat history as the project memory.
