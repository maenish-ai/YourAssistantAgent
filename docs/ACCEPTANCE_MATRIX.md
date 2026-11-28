# Acceptance matrix

| Capability | Evidence required | Current status |
| --- | --- | --- |
| Baseline | Startup, browser syntax and existing regression results | Linux baseline passed 585, skipped 12. Launcher and browser syntax passed. |
| Model and reasoning | Groq compatibility tests, structured evidence and real local-provider probe when configured | Opt-in local text inference verified with llama.cpp on Linux; Groq request regression passes. Qwen3-0.6B missed both Jordanian Arabic inventory prompts. The companion now handles both via approved direct Windows reads in regression tests. Broader dialect recognition and structured planning remain open. |
| Memory | Consent, relevance, corrections, deletion and persistence after database reopen | Explicit note deduplication, ranked search, correction, reopen and deletion pass. Versioned window count retains one timestamped observation. Broader episodic memory pending. |
| Task recovery | Restart mid-task and distinguish safe read retry from uncertain write | Desktop text receipts and approved model step evidence survive SQLite reopen. Older runs are addressable by ID. An explicit recheck can count current windows; mutating steps cannot be replayed from the ledger. A reviewed two-step inventory plan records planned and skipped dependencies. General plan resumption remains open. |
| Cross-device | Authenticated Android/Windows protocol interoperability and physical transfer | Authenticated capability response drives Android desktop control availability. Local relay regression passes; physical transfer pending. |
| Voice and vision | Real microphone, screen, speech round trip, language accuracy and measurable latency | Android audio cancellation and editable transcript lifecycle covered by simulated regressions. WASAPI endpoint selection and two-tone capture detection pass with a simulated backend. Direct HTTPS preview tested with simulated WASAPI. Physical cable routing, browser audio, latency and relay streaming remain pending. |
| Learning | Versioned procedure, verified outcome and owner review | Built-in window inventory count uses per-chat version review, fresh run approval and verified-use evidence. Parameterized and multi-step procedures pending. |
| Security | Adversarial input, authorization, replay and leakage regressions | Existing guards identified; broader evaluation pending |
| Builds | Fresh test-signed Android and supported Windows artifacts for the development revision | Local Android test-signed debug and unsigned release APKs built. Lint and unit tests passed. Windows build pending. |
