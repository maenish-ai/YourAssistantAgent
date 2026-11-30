# Cognitive architecture

## Source audit

| Boundary | Current implementation | Gap |
| --- | --- | --- |
| Startup | launcher.py and yaa_lite.bootstrap apply ordered compatibility layers | Runtime behavior must be checked through the configured entry point |
| Models | ai/runtime.py implements Groq chat and native tools using a fixed Groq model | Verified optional local provider and a provider contract |
| Command routing | agent/intent.py and remote/desktop_intent.py recognize direct requests. remote/service.py gates execution and delegates desktop work | Structured intent, uncertainty and independently verifiable outcomes |
| Context | text_first_v300.chat_context bounds session messages. SQLite ChatDB keeps explicit owner notes, approvals and task events | Relevance, provenance, correction and richer memory types |
| Execution | remote/desktop_agent.py uses a bounded loop. desktop.py, app_control.py, window_control.py and files.py implement Windows tools | Recovery across process restart and durable step receipts |
| Windows lifecycle | ui/app.py initializes voice, browser, model and paired phone services after unlock and stops workers on exit | Verify restart and Windows-specific runtime behavior on a supported host |
| Android | MainActivity, DesktopActivity and FilesActivity provide chat, approvals, screen control and files. SecureStore uses Android Keystore | Durable synchronized task state and physical usability tests |
| Permissions | Android declares Internet, camera and microphone. Only the launcher Activity is exported. Cleartext and app backup are disabled | Physical permission and lifecycle tests |
| Network | remote/mobile.py serves authenticated local/HTTPS endpoints. Direct mode pins a certificate; relay_bridge.py and RelayTransport use authenticated encrypted envelopes | Durable task and event semantics across connector restarts |
| Browser | browser_bridge/server.py queues allowlisted commands on loopback. Manifest V3 extension executes fixed DOM operations | Stronger separation of page data from owner authority and verified website workflows |
| Voice and vision | PhoneDictation, Windows/Groq transcription, bundled phone voice and desktop frame/accessibility APIs exist | Streaming duplex audio, OCR and measurable interpretation |
| Build | Python requirements, Windows PyInstaller/Inno and Android Gradle/SDK build workflows. CI definitions target main and can be dispatched | Fresh local release artifacts for supported platforms without production signing |

## Intended data flow

Input → intent and bounded context → proposed step → permission check → tool → evidence → decision → checkpoint and user-facing status.

## Active development interfaces

The provider boundary validates proposed calls against the current tool definitions. SQLite owns source-chat memory policy and captures a committed snapshot for encrypted backup. The paired event API reports the companion process epoch, allowing Android to recognize a replacement event stream even when numeric cursors overlap. [Architecture decisions](ARCHITECTURE_DECISIONS.md)


## Natural-language read graph planning — 2026-11-30

Remote desktop requests that clearly ask for current-state inventory can enter a schema-constrained planner. The model proposes a dependency DAG, the application validates it against the read-only allowlist, and the owner reviews the plan before execution. The graph executor uses the existing durable step ledger and permission/cancellation checks. Supported observations are windows, Start Menu applications, active UI element count, browser-tab titles and permitted file-area metadata. This does not replace the separate model-driven write-task loop or make write actions resumable.
