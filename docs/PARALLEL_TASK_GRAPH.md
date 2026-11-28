# Parallel task graph

Status vocabulary is READY, RUNNING, DEPENDENT, BLOCKED, UNDER_REVIEW, VERIFIED and COMPLETED. Acceptance status and implementation status are tracked independently.

| Task | Owner | Depends on | Status |
| --- | --- | --- | --- |
| Inspect current branch and preserve the unrelated Render edit | Orchestrator | Existing checkout | COMPLETED |
| Validate model tool results at provider boundaries | Cognitive | Existing contracts | RUNNING |
| Enforce durable memory privacy and preserve provenance | Memory | Existing SQLite migrations | RUNNING |
| Improve recovery of interrupted Windows input | Windows | Existing desktop tools | RUNNING |
| Recover event state across companion restarts and stop requests | Android | Compatible paired event protocol | RUNNING |
| Improve a voice or visual path with measurable evidence | Multimodal | Existing permission boundaries | RUNNING |
| Harden browser inputs and add defensive checks | Security | Existing extension protocol | RUNNING |
| Review interfaces and run combined Linux and Android checks | Orchestrator | Agent checkpoints and toolchains | DEPENDENT |
| Build Windows installer and validate actual Android and Windows behavior | Orchestrator | Supported Windows environment and physical Android and Windows devices | BLOCKED |

The source audit and earlier regression checkpoints remain in the repository. This graph covers the current parallel batch. [Progress](CODEX_PROGRESS.md) · [Acceptance](ACCEPTANCE_MATRIX.md)
