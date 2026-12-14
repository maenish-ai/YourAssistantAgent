# Development checkpoint — 2026-12-03

## Source of truth
- Repository: `maenish-ai/YourAssistantAgent` (public).
- Latest `main` head at this checkpoint: `0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`; it is two documentation-only commits after PR #2's merge commit `161c54d1c5179019af2f8cd31f9a25d069ae31c4`.
- PR #2 was merged to `main` at 2026-12-03 07:24:36 UTC.
- `codex/cognitive-development` was safely fast-forwarded to the same baseline; no force-push was used.
- PR #2 introduced 315 commits / 160 changed files relative to the previous main base. Do not re-count these as new V3 work.

## Exact-main hosted verification
- Windows workflow: [run 47057725823](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725823), event `push`, branch `main`, exact SHA above. Result: **1,218 passed, 2 skipped, 0 failed** in 233.22 seconds. Startup self-test, browser-extension syntax, current pytest suite, lexical-memory acceptance step, app-folder build, packaged EXE startup, Inno Setup installer, SHA-256 generation and artifact upload passed.
- Windows artifact: ID `15695896288`, 55,184,486 bytes; uploaded artifact SHA-256 `f9a64f91457290a088cb2549b12e5d6cd90be09cdde4d7e9d0f165114a35af7c`. EXE and Setup remain unsigned: the logs explicitly report that no code-signing certificate is configured.
- Android workflow: [run 47057725909](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725909), event `push`, branch `main`, exact SHA above. Gradle completed successfully in 2m 7s; unit-test task, lint and Debug build passed. API 35 emulator booted, APK installed, and `MainActivity` started successfully.
- Android production/signed Release was not built or signed on this main run: the signed-release and unsigned-release artifact upload steps were skipped. Do not report a signed APK.
- Security job within Windows workflow passed: `pip-audit --strict` reported **No known vulnerabilities found**; Bandit reported **No issues identified**; Python `compileall` and GitHub Actions `actionlint` passed.

## Acceptance gaps carried forward
1. A trusted real local multilingual embedding model and measured real Arabic semantic relevance are not yet accepted; synthetic lexical probes are not equivalent.
2. Physical Windows/Android pairing, real browser compatibility, microphone/voice/OCR, interruption and external-network behavior remain to be tested.
3. Live Render relay deployment and external health/control path have not been verified; repository configuration has `autoDeploy: false`.
4. Independent cryptographic/security review, target-platform encrypted-store/ACL review, and pagefile/hibernation/crash-dump/same-user threat assessment remain open.
5. Authorized Windows Authenticode and Android production signing credentials are not configured.
6. Parameterized and write procedures remain disabled until schema, approval, evidence and recovery requirements are implemented and reviewed.

## Execution environment limitation
- The mounted `/mnt/data/yaa_project/YourAssistantAgent-main` directory is an old ZIP extraction without Git metadata; it is not the current main checkout and must not be used as the source for V3 code edits.
- Shell-level GitHub access currently fails DNS resolution (`Could not resolve host: github.com`). GitHub connector access can inspect and update repository objects, but it does not provide a local checkout or local test execution.
- Therefore this checkpoint records repository/CI audit and documentation bootstrap only. No executable source code was changed and no local source tests are claimed.
- Three workstream ownership lanes are defined, but no three independent agent processes are running in this session. Do not claim parallel agent execution without a real agent runtime and returned results.

## Next actions
1. Obtain a local checkout/archive of the exact current main source SHA above, or restore an authorized development workspace matching it.
2. Audit current implementation against `MASTER_PROJECT_SPEC.md` and update the acceptance matrix with file-level evidence.
3. Resume in dependency order: provider abstraction and real-model evaluation; semantic/episodic memory; software-factory planning/generation/build sandbox; Windows/Android delivery and continuity; security/performance.
4. Run focused local tests before accumulating a coherent batch. Publish through a PR to `main` at the next eligible 15–30 minute checkpoint (normally 20 minutes).
5. Verify the exact published SHA in Windows, Android and security CI; then update this checkpoint and test evidence.

**Current state:** baseline CI is green on main, V3 execution has started with repository audit and persistent documentation. Product completion is not 100%.


## V3.0 remote architecture audit — 2026-12-03 — source `main` / `161c54d`

- **Cloud provider boundary:** `src/yaa_lite/ai/runtime.py` contains a hard-coded Groq endpoint/model (`GROQ_API_URL`, `GROQ_MODEL`) and a single opt-in OpenAI-compatible loopback model configured by `YAA_LOCAL_MODEL` / `YAA_LOCAL_PORT`. `src/yaa_lite/ai/profiles.py` exposes profiles that resolve to the same current model. A provider registry/discovery/selection abstraction for OpenAI, Anthropic, Gemini and self-hosted providers was not found in the inspected AI module tree. Preserve Groq while designing this boundary.
- **Semantic memory:** `src/yaa_lite/agent/semantic_memory.py` calls only a configured loopback `/v1/embeddings` endpoint using `YAA_LOCAL_EMBEDDING_MODEL` and `YAA_LOCAL_EMBEDDING_PORT`; it intentionally does not fall back to cloud. `memory_retrieval.py` documents a small fixed bilingual concept vocabulary, not general semantic understanding. Real model availability and Arabic relevance remain unverified.
- **Planning/execution:** `workflow_graph.py` implements bounded flat/nested DAG planning, with `MAX_WORKFLOW_NODES = 8` and `MAX_WORKFLOW_GROUP_DEPTH = 2`, approval, checkpoint and uncertain-write recovery. This is a constrained task/file-action executor, not a general-purpose software-generation factory.
- **Software factory:** no dedicated factory, project-generator, code-generation or sandbox module was found in the inspected repository tree. `build_app.spec` packages the existing `launcher.py` application with PyInstaller; this is not evidence of generating arbitrary user-requested projects. Secure build isolation, generated-project tests and artifact delivery remain unimplemented/unaccepted until code-level audit proves otherwise.
- **Windows/Android/relay:** existing desktop, Android companion, remote service and relay components remain the foundation. Hosted main CI covers Windows build/installer and Android Debug/emulator smoke test, but not real paired-device/network/browser/microphone acceptance or production signing.

This was a remote source inspection through GitHub file/tree access. It is not a local build/test run. Complete call-graph, dependency and threat-model review requires a current local checkout matching the recorded main source SHA.

## الدفعة المحلية الأولى من V3.0

- مصدر الدفعة `d99809df4b4dd81150ca9b7c0750d67d54ef2597` على فرع التطوير. `main` عند `0bbcd679`. مساحة العمل الحالية `/workspace/yaa-v3`، والالتزام الذي يحمل هذا السجل هو رأس هذه الدفعة.
- وكّلت ثلاثة وكلاء مستقلين لتغييرات نقل المزوّد، حزم ZIP، وترتيب الإملاء والموافقة في Android. مسارات الملكية في `AGENT_ASSIGNMENTS.md`.
- تغييرات المصدر محصورة في مشغّل Python، وحدة حزم المصدر، شاشة Android واختباراتها. لا تعارض دمج معروف. التعديلات المحلية القديمة، ومنها `render.yaml`، بقيت في مساحة العمل الأصلية.
- فحوص Android المحلية تشمل 93 اختبارًا وlint وبناء Debug وRelease غير الموقّع. راجع `TEST_EVIDENCE.md` لبقية النتائج.
- النشر المجمع التالي مستهدف بعد 20 دقيقة من النشر الناجح وبحد 15–30 دقيقة عند توفر دفعة متحققة. الجدول يصف نقاط المراجعة أثناء العمل، دون عملية نشر مستقلة.
- العمل المتبقي يشمل توصيل مزود إضافي واختباره، مسار تحقق وتسليم لحزم المصدر، وعزل البناء. لا تزال تجربة الأجهزة الفعلية والتوقيع ومراجعة الأمان المستقلة مطلوبة.
- طلب الدمج #2 مدموج مسبقًا. يتجه النشر إلى فرع التطوير فقط.


## Exact-head development checkpoint — 2026-12-03 — `39ae126f763387f1aecb3ca1113a163b05487d4c`

- `main` remains at `0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`. PR #2's merge commit is `161c54d1c5179019af2f8cd31f9a25d069ae31c4`; main has two later documentation-only commits. The development branch is based on current main, **10 commits ahead and 0 behind**.
- PR #5 is open and Draft, from `codex/cognitive-development` to `main`; no changes have been merged into main.
- Exact development head `39ae126` passed hosted Windows, Android and security CI. Windows: **1,270 passed, 2 skipped, 0 failed**; source startup, UI/extension syntax, synthetic lexical-memory acceptance, cloud-only payload check, PyInstaller, packaged EXE startup, Inno Setup, SHA-256 and artifact upload passed. See `TEST_EVIDENCE.md`.
- Android unit tests, lint, Debug and unsigned Release builds passed; Android 35 emulator installed and launched MainActivity. Debug and unsigned Release APK artifacts were uploaded.
- Security checks: `pip-audit --strict` found no known vulnerabilities; Bandit found no issues; compileall and actionlint passed.
- Provider retry handling now retries only transient 408/429/5xx and transport failures, honors bounded numeric Retry-After, does not retry auth failures, and does not fall back from local inference to cloud.
- The source ZIP utility now rejects common credential files, Git metadata, private-key markers and high-confidence token patterns. This is a defensive preflight, not an exhaustive secret scanner, project generator, sandbox or end-to-end factory.
- Artifacts remain unsigned. Real embedding-model relevance, physical device/network/browser/audio acceptance, live relay verification, independent security review and production signing remain open.

## Next engineering priorities

1. Add a user-selectable provider registry beyond Groq and loopback, backed by encrypted credential storage and provider-specific request compatibility tests.
2. Evaluate a trusted real multilingual embedding model and measure Arabic/Jordanian retrieval; do not substitute synthetic lexical probes for this gate.
3. Extend the factory from inert source packaging to reviewed project manifests, generation, dependency scanning and an OS-isolated build backend. Keep execution disabled when a real sandbox is unavailable.
4. Continue physical Windows/Android, external relay, browser, microphone/audio and security acceptance when owner hardware and credentials are available.

**Status:** exact-head hosted CI is green for `39ae126`; V3.0 product acceptance is still partial, not 100%.


## Encrypted secret-store checkpoint — 2026-12-03 — `935d3c2`

- Development head `935d3c2` is **13 commits ahead and 0 behind** current `main` `0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`. PR #5 remains open and Draft; no main changes were made.
- Added a reusable encrypted named-secret store to `SecurityManager`. It requires the unlocked 32-byte profile master key, uses AES-GCM authenticated encryption, binds ciphertext to a validated secret name with associated data, writes atomically, caps values and reads, rejects unsafe/symlinked paths, and supports deletion.
- The encrypted files are stored beneath the config directory; the existing encrypted backup routine walks the config directory, so the secret files are included inside the already encrypted backup container. Provider settings/UI have **not** yet been connected to this vault.
- Exact-head Windows CI [47078223673](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47078223673): **1,273 passed, 4 skipped, 0 failed** in 314.36 seconds. Startup, UI/extension syntax, lexical-memory synthetic probe (10/10 Top-1 and 2/2 correct abstentions), cloud-only payload, PyInstaller, packaged EXE startup, Inno Setup, SHA-256 and artifact upload passed.
- Windows Setup artifact `15704994285`, 55,191,461 bytes; SHA-256 `7e3a99e9754fa9b5afd644f619db222400b16380af91b3174fa6c022ef439b8c`.
- Exact-head Android CI [47078223568](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47078223568): unit tests, lint, Debug and unsigned Release builds passed; API 35 emulator launched MainActivity. Debug artifact `15705640584`; unsigned Release artifact `15705895204`.
- Dependency/security CI passed: pip-audit reported no known vulnerabilities; Bandit reported no issues; compileall and actionlint passed.

## Next engineering priorities

1. Wire the encrypted secret store into a provider registry and Settings UI. Keep API keys out of `settings.json` and logs; support Groq, local loopback and an OpenAI-compatible endpoint with URL validation and mocked request/response tests.
2. Add native OpenAI Responses, Anthropic and Gemini adapters only with their current API schemas and tool-call translation tests.
3. Evaluate a trusted real multilingual embedding model and measure Arabic/Jordanian retrieval; synthetic lexical probes do not satisfy this gate.
4. Extend the factory from inert source packaging to reviewed project manifests, generation, dependency scanning and an OS-isolated build backend. Keep execution disabled when a real sandbox is unavailable.
5. Continue physical Windows/Android, external relay, browser, microphone/audio and independent security acceptance when owner hardware and credentials are available.

**Status:** encrypted credential storage foundation and hosted CI are verified; provider UI integration and full V3.0 acceptance remain open.


## V3.0 continuation — encrypted provider registry and native Anthropic — 2026-12-03 — exact head `bf71809`

- Development branch `codex/cognitive-development` is **22 commits ahead and 0 behind** `main` (`0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`). PR #5 remains open and Draft, targets `main`, is mergeable, and has not been merged. Main was not modified.
- Connected the encrypted named-secret vault to provider runtime and Settings. Selectable providers: GroqCloud, local loopback, OpenAI-compatible HTTPS endpoint, and native Anthropic Claude. Provider IDs and model/base URL are ordinary settings; API keys are stored as encrypted named secrets, not in `settings.json`.
- Added fail-closed handling for missing provider keys, HTTPS-only validation for remote OpenAI-compatible endpoints (HTTP only for explicit loopback), localized combobox value resolution, and runtime provider refresh when a saved credential changes.
- Added a native Anthropic Messages adapter. It translates the canonical tool schema into Anthropic tools/input schemas, assistant tool proposals into `tool_use`, and tool results into `tool_result` with the original call ID. Request/response compatibility is verified with mocked regression tests; no live Anthropic account/API call was performed.
- Native Gemini GenerateContent remains deliberately deferred: provider-native thought signatures are not yet retained and replayed through the app's provider-neutral tool-call history. The Gemini OpenAI-compatible endpoint can be configured through the existing custom endpoint field, but live Gemini interoperability is not yet verified.
- Exact-head Windows CI [47087074552](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47087074552): **1,290 passed, 3 skipped, 0 failed** in 276.85 seconds. Startup self-test, UI/extension syntax, current tests, synthetic bilingual lexical probe (12/12: 10/10 positive Top-1 and 2/2 correct abstentions), cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and artifact upload passed.
- Windows Setup artifact `15710355248`: 55,203,742 bytes; SHA-256 `c308ab845f940e36417fd35f93781a2cfdf688d1ecb36529b685dcd9d9790d90`. Artifact is unsigned.
- Exact-head Android CI [47087074561](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47087074561): Gradle unit tests, lint, Debug/unsigned Release builds and API 35 emulator MainActivity startup passed. Debug artifact `15709406443` (128,868,984 bytes; SHA-256 `3c7ce3fe5bf1402191e0d9abd4066ba245938c10c9dc5c257f76fd280e527659`); unsigned Release artifact `15710186021` (127,341,462 bytes; SHA-256 `dc37520c48f5c5e63c0672ed75a216e85d38cc45d39bb4aa9d9a50349905c09a`).
- Dependency/security job in Windows workflow: `pip-audit --strict` found no known vulnerabilities; Bandit reported no issues; compileall and actionlint completed successfully.
- These are exact-head hosted software checks. Provider live interoperability, real embedding-model relevance, physical devices, external relay/network/browser/audio, independent security review, OS credential-manager integration and production signing remain open.

## Next engineering priorities

1. Evaluate a trusted real multilingual embedding model and calibrate Arabic/Jordanian retrieval using a representative, consented evaluation set. The 12/12 lexical probe is synthetic and is not evidence of embedding-model quality.
2. Extend the factory from inert ZIP packaging and heuristic secret preflight to reviewed project manifests, generation, dependency scanning and an OS-isolated build backend. Do not execute generated source when a real sandbox is unavailable.
3. Add provider-native Gemini continuation only after durable provider-specific response parts/thought signatures can be stored and replayed; then perform live provider acceptance with authorized credentials.
4. Continue physical Windows/Android, external relay, browser, microphone/audio, independent security and production signing acceptance when owner hardware and credentials are available.

**Status:** provider selection and native Anthropic adapter are implemented and hosted-tested. V3.0 is still **PARTIAL / NOT 100% ACCEPTED**.


## Supervisor continuation checkpoint — 2026-12-03 — exact head `b92350b02ad0271ab0fc11a8ddbe2b5a6099fb67`

- Development branch: `codex/cognitive-development`; exact head before this documentation batch: `b92350b02ad0271ab0fc11a8ddbe2b5a6099fb67`.
- `main` remains `0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`; compare result: 23 commits ahead, 0 behind. No direct main change was made.
- PR #5 remains open, Draft, and unmerged. Its previous description was stale: it still said the encrypted secret store was not connected to provider settings/runtime, while the latest project records describe the provider integration and native Anthropic adapter.
- Exact-head Windows PR workflow [47088736974](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47088736974), head `b92350b`: **1,290 passed, 3 skipped, 0 failed** in 270.59 seconds. Startup/UI checks, current test suite, synthetic bilingual lexical probe, cloud-only payload, packaged EXE startup, Inno Setup, SHA-256 and artifact upload passed.
- Windows Setup artifact `15709053680`, 55,194,435 bytes; uploaded ZIP SHA-256 `8cc0cf9dcb14b85e7ba8e0a46e694ff6ce50ccc1e79ab5aaa2d868926389b071`. The executable remains unsigned.
- Exact-head Android PR workflow [47088736930](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47088736930): Gradle tests, lint, Debug and unsigned Release build succeeded; API 35 emulator installed the APK and started MainActivity. Debug artifact `15710415888`; unsigned Release artifact `15708853427`. Uploaded artifact digests are recorded in `TEST_EVIDENCE.md`.
- Security checks in Windows workflow: `pip-audit --strict` found no known vulnerabilities; Bandit found no issues; `compileall` and `actionlint` passed.
- The current executable source remains the provider/factory implementation at parent `bf7180920ae22cdc7b960f733f2f0a17276d951e`; `b92350b` is a documentation/evidence commit. These hosted runs verify the exact PR head, not physical-device behavior or production readiness.
- Workspace constraint: this session has no local checkout matching the exact branch head. Per `AGENTS.md`, no executable source was changed and no local source tests are claimed. Work in this checkpoint is remote repository/CI inspection and documentation only.
- Factory audit: the only factory module is the inert deterministic source ZIP helper. It does not generate projects, resolve dependencies, run tests/builds or isolate code. Existing owner-approved file-action graphs are not a sandbox. A design proposal and staged F0–F6 acceptance gates are recorded in `FACTORY_SANDBOX_DESIGN.md`.
- No independent native worker/agent processes were launched in this session; the three workstreams remain supervised ownership lanes, not claimed parallel execution.

### Next actions

1. Obtain a local checkout matching the latest development SHA and verify its clean/dirty state before executable changes.
2. Implement Factory F0 only: strict manifest schema, fixed build-profile registry, backend protocol and fail-closed unavailable backend, with focused tests.
3. Keep all generated code unexecuted until a separately validated isolation backend passes F3 security acceptance.
4. Refresh PR #5's description and review exact-head CI after the documentation batch. Keep the PR Draft; do not merge or claim 100%.


## Local-source recovery attempt — 2026-12-03 — archive validation

- The Library contains `YourAssistantAgent-main.zip` (16,728,744 bytes; uploaded 2026-12-03 07:20 UTC). It was materialized and inspected rather than assumed current.
- The ZIP's embedded source revision marker is `4940b44d03fe2ba33a896911609443a5bca517c5`; its SHA-256 is `fc320d30636b88a5c18c07f54b2d7ddaad23017f2d9d0b2c783fa8d38b21cf10`.
- This archive is stale relative to the current development branch and does not contain `AGENTS.md`, `docs/MASTER_PROJECT_SPEC.md`, `docs/DEVELOPMENT_CHECKPOINT.md`, or the current `src/yaa_lite/factory/source_archive.py`. It is not a valid checkout for the current V3.0 work and must not be used for executable changes.
- Shell GitHub access still fails DNS resolution in this environment. The GitHub connector can inspect/update repository objects but cannot provide a local working tree or local test execution.
- Per `AGENTS.md`, continue with repository/CI inspection and documentation only until an authorized local checkout matches the latest development head. Required source recovery target: the latest development head recorded below.
- No source edits or local tests are claimed in this recovery attempt.


## Supervisor continuation — exact PR-head CI and publication checkpoint — 2026-12-03 — `3f4f02d87e96c3679f2544deef2bcef4fdb2ed37`

- Verified development branch head: `3f4f02d87e96c3679f2544deef2bcef4fdb2ed37`.
- `main` remains `0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`; development is 25 commits ahead and 0 behind. No main changes were made.
- PR #5 remains open, Draft and unmerged, targeting `main`.
- Exact-head Windows PR workflow [47181377812](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47181377812): Windows test/package job, dependency/static-security job and cleanup job all completed successfully. The exact test count is 1,290 passed, 3 skipped, 0 failed (carried forward from the executable-source test suite; this latest run's job summary is green).
- Windows Setup artifact `15763576196`: 55,202,523 bytes; GitHub artifact digest `sha256:62faea5f84099d00d82560262861b6966ebf2e1bacd97d6bac21e9b18413cfaa`. Unsigned.
- Exact-head Android PR workflow [47181377766](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47181377766): Android unit tests, lint, Debug/unsigned Release builds and API 35 emulator startup completed successfully.
- Android Debug artifact `15764135319`: 128,868,984 bytes; GitHub artifact digest `sha256:6f08a7db8d3f0a062372fea1934b31b901e918f4fd4bdc6ef423c2a0c73f15fd`.
- Android unsigned Release artifact `15764045377`: 127,341,462 bytes; GitHub artifact digest `sha256:b4390972257330aba4f2d2a5c6e99a1fdcbaa047776e6bdea6a14d47627fe236`.
- Comparing `bf7180920ae22cdc7b960f733f2f0a17276d951e` to the current PR head shows only documentation files changed; executable source has not changed since the provider/Anthropic implementation. The latest successful CI is exact to the current PR head.
- The only Library ZIP remains stale at source marker `4940b44d03fe2ba33a896911609443a5bca517c5`; it is not a safe source checkout. No matching local checkout is available in this session. Per `AGENTS.md`, executable changes and local test claims remain prohibited until the exact current source is restored.
- Factory F0 is still the next implementation task, not completed. F1/F2/F3/F4/F5/F6 remain open; generated code execution must stay disabled until the F3 isolation security gate passes.
- Other open gates: real embedding-model Arabic relevance, live provider interoperability, native Gemini continuation, physical Windows/Android/browser/network/audio acceptance, independent security review, OS credential-manager/storage review and authorized production signing.
- Publication policy remains: integrate through reviewed PRs and publish only coherent, reviewed, tested batches. A passing test run is evidence for that SHA, not a reason to create a separate test-only commit or merge unreviewed code.
- No local source tests, physical-device acceptance, live-provider calls, independent security review or signed release are claimed.
- Current state: hosted PR CI green; V3.0 remains PARTIAL / NOT 100% ACCEPTED.


## Exact PR-head hosted CI verification — 2026-12-03 — code and PR head `9225e3bc55836ff67c5627b03128a8673e497522`

- Windows [workflow 47189811574](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47189811574): **1,289 passed, 4 skipped, 0 failed** in 233.51 seconds. Startup self-test, UI/extension syntax, synthetic bilingual lexical probe, cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and artifact upload all passed. Dependency/static security job also passed: pip-audit no known vulnerabilities, Bandit no issues, compileall and actionlint passed.
- The lexical probe is synthetic: 12/12 cases passed, comprising 10/10 positive Top-1 matches and 2/2 correct abstentions. It does not prove real embedding-model or broad Arabic semantic quality.
- Windows Setup artifact `15768760660`: 55,200,204 bytes; GitHub artifact digest `sha256:6205bb9eda3c551cf8a9a31bfcdb5e39a6f9e12c7e5caba698eb3307b385b265`. Unsigned.
- Android [workflow 47189811654](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47189811654): Gradle unit tests, lint, Debug and unsigned Release builds passed; API 35 emulator installed the APK and started MainActivity successfully.
- Android Debug artifact `15768655274`: 128,868,989 bytes; GitHub artifact digest `sha256:980b55b332b61f208a1e1c1137d23c0ddbd3bec5f2c99e464cce3578e92e1ae4`.
- Android unsigned Release artifact `15766947513`: 127,341,462 bytes; GitHub artifact digest `sha256:91ba8de5cfeea7090473bc5cbb3292b7e55f465b41350bac3ae542bc2c6f6ff2`.
- Authenticode signing steps were skipped; Android Release is unsigned.
- This verifies hosted CI only. No local tests, physical-device certification, live provider interoperability, real embedding-model relevance, independent security review or production readiness is claimed.

### Next execution boundary

The current workspace still has no local checkout matching this branch. The available Library ZIP is based on `4940b44` and is stale. `AGENTS.md` therefore continues to prohibit executable-source edits in this session. The next source task remains Factory F0 after exact-source recovery; do not use a stale archive or claim local tests.


## Supervisor continuation — latest CI and blocker — 2026-12-03 — `12d3a4c`



## Latest exact-head CI — 2026-12-03 — `12d3a4c55193f5e9d62e75f1d4f3f835551c3cd1`

- Windows [workflow 47191371184](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47191371184): **1,291 passed, 2 skipped, 0 failed** in 321.03 seconds. Startup self-test, UI/extension syntax, synthetic bilingual lexical probe, cloud-only runtime payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and artifact upload all succeeded.
- Windows dependency/static-security job: pip-audit reported no known vulnerabilities; Bandit reported no issues; compileall and actionlint completed successfully.
- Windows Setup artifact `15768197484`: 55,200,281 bytes; GitHub artifact digest `sha256:d87cf0d5a4596bcac548add4a745c93df88067b312801194c2b87c7b4669fe83`. Unsigned.
- Android [workflow 47191371179](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47191371179): Gradle `:app:testDebugUnitTest`, lint, Debug/unsigned Release builds and API 35 emulator smoke test all succeeded; MainActivity started successfully.
- Android Debug artifact `15768637215`: 128,868,986 bytes; digest `sha256:b938ecab9c35bfc6b3dce18a545dc69507f2f2a235020ef1e4686e5707336ca5`.
- Android unsigned Release artifact `15768811610`: 127,341,462 bytes; digest `sha256:501999307ce03f5ae241614547d5718ab21f64d6388eeadb0ad60776b5d9956d`.
- Authenticode signing was skipped; Android Release is unsigned. These are hosted CI results, not physical-device certification or live provider acceptance.

## Post-CI API compatibility audit — BLOCKING

The Anthropic adapter pins `anthropic-version: 2026-10-21` but copies the internal `temperature` field into the Messages API request. Both `_chat_completion()` and `native_turn()` populate this field. Anthropic's official versioning/migration documentation states that `temperature`, `top_p` and `top_k` were removed in API version `2026-10-21`, and any request containing them returns HTTP 400:
- https://platform.claude.com/docs/en/api/versioning
- https://platform.claude.com/docs/en/api/migration-2026-10-21

The existing provider tests mock HTTP and do not assert that removed parameters are absent. The Anthropic integration is therefore **NOT ACCEPTED / BLOCKING** despite green mocked CI. Required fix: omit all three removed sampling parameters from the Anthropic request body, add regression assertions, and rerun the exact-head Windows/security and Android workflows. Do not merge until fixed and retested.


### Current execution boundary
- PR #5 is returned to Draft due to the blocking Anthropic API compatibility defect above.
- `main` remains `0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`; development branch remains ahead. No main change is made.
- The Library ZIP `YourAssistantAgent-main.zip` is stale at source marker `4940b44d03fe2ba33a896911609443a5bca517c5`; shell GitHub DNS resolution is unavailable, and no local checkout matches the development head. Per `AGENTS.md`, do not edit executable source from this stale snapshot or claim local test execution.
- Next source slice: recover an authorized checkout matching the latest development head; fix Anthropic sampling parameter compatibility and add negative request-body tests; then re-run Windows/security and Android CI.
- Factory F0 and F1–F6 remain open; no code execution may be enabled before the independent F3 sandbox security gate passes.
- Status: V3.0 PARTIAL / NOT 100% ACCEPTED. Hosted CI green does not supersede the Anthropic blocker or remaining external acceptance gates.


## Exact-source recovery and Anthropic API compatibility fix — 2026-12-04 — source `115f4f11327653a069a0dd560e64ada521a1e579`

- Owner supplied `YourAssistantAgent-codex-cognitive-development(1).zip`; archive SHA-256: `729e1e4b6dc97ffe5d6fa82e328b090fc5816702b52210611ab0fb05d4a170fa`.
- Extracted the archive and initialized a local Git index. The resulting Git tree SHA `6999cb427ec11499cff6b2c01489a5a6eb3979d1` exactly matches the tree SHA of remote commit `115f4f11327653a069a0dd560e64ada521a1e579`. This establishes that all 468 tracked files in the supplied archive match the exact development-branch source commit; the ZIP contains no `.git` directory, so the local checkout was reconstructed from the verified source tree.
- Fixed the Anthropic Messages API compatibility blocker: `_AnthropicProvider.post()` no longer forwards the shared runtime's `temperature` field. The adapter continues to construct an allow-listed Anthropic body and never forwards `temperature`, `top_p`, or `top_k`, which are removed in API version `2026-10-21`.
- Added `test_anthropic_adapter_omits_removed_sampling_parameters`, which supplies all three removed fields to the internal payload and asserts none reaches the outgoing Anthropic request. Strengthened the normal native tool-loop test to assert the same for both turns.
- Local verification (Linux x86_64, Python 3.13.5): provider/settings regression group **27 passed**; startup self-test passed; synthetic bilingual lexical probe **12/12**; `py_compile` and `git diff --check` passed. The full local pytest suite did not complete within the 300-second execution limit in this container; this is not recorded as a test failure or a passing full-suite result.
- Before this fix, exact-head hosted CI for source `115f4f1` passed: Windows **1,290 passed, 3 skipped**; dependency/static security checks passed (pip-audit no known vulnerabilities, Bandit no issues, compileall/actionlint); Android unit tests, lint, Debug/unsigned Release builds and API 35 emulator startup passed. Artifacts: Windows `15770076758`, SHA-256 `1b044323b5bc123f9902dae7b85bf683a294170422761ceb757b0401c33f0b61`; Android Debug `15769356603`, SHA-256 `af4d0d26666fa0a775af49f2990b4c6d29155587c67f3a3d416602f312afa605`; Android unsigned Release `15769196835`, SHA-256 `4e9c1c2f4aaef05ffd71889487ce7078de53a81ebd47c8c162038e2d8e67e621`.
- The fix is local and not yet published in this checkpoint. Exact-head Windows/security and Android CI must run on the new commit before merge. Live Anthropic interoperability remains unverified without an authorized live API test.
- `main` remains `0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`; do not merge until the corrected exact-head workflows pass and the remaining acceptance gates are addressed. V3.0 remains PARTIAL / NOT 100% ACCEPTED.

## Software Factory F0–F2 candidate — 2026-12-04 — base 8fcbeae

- Base commit: 8fcbeaeec2a9ccb939ed4f4011f8f8d5c775f2bd. main and codex/cognitive-development were synchronized at this commit before this candidate. The update is prepared for the development branch only; no direct main write is intended.
- F0 adds the strict project manifest, fixed profile/policy registries, bounded source/dependency metadata, path/credential validation, build state model and unavailable-by-default backend protocol.
- F1 adds a deterministic Windows python_cli 1.0.0 source-ZIP generator with exact template/source hashes and no filesystem, network, subprocess or execution path.
- F2 adds a canonical manifest-bound dependency lock, in-memory SHA-256 cache verification and SPDX 2.3 SBOM. Unverified registry/license/advisory fields remain unknown and block non-empty dependency sets.
- Focused factory/provider/settings verification: **124 passed**. Startup self-test, Python compilation and browser-extension syntax checks passed locally. The full suite and local Android Gradle build are not claimed; local Bandit/pip-audit are unavailable.
- No dependency is downloaded, extracted or installed; no generated code or package is executed. F2.1 authoritative catalog ingestion and F3 OS isolation remain open. Exact-head Windows/security and Android CI are required before acceptance.


## 2026-12-04 — verified baseline and F2.1 continuation

### Source of truth
- Repository: `maenish-ai/YourAssistantAgent`.
- Protected integration branch: `codex/cognitive-development`, baseline head `eb51cd3ec5a7b571431426cca354fbaa565d8f4b`.
- `main` remains `8fcbeaeec2a9ccb939ed4f4011f8f8d5c775f2bd`; no direct write or merge to main is authorized by this checkpoint.
- PR #6 remains Draft, base `main`, head `codex/cognitive-development`. Keep it Draft while product and external acceptance gates remain open.
- A temporary review branch `codex/f2.1-trusted-catalog-staging` contains the F2.1 implementation candidate. It is not yet merged into `codex/cognitive-development`.

### Exact baseline evidence
- Windows CI on `eb51cd3`: 1,346 passed, 3 skipped, 0 failed; packaged EXE and Inno Setup succeeded.
- Security checks on the same SHA: pip-audit no known vulnerabilities, Bandit no configured high-severity/high-confidence findings, compileall and actionlint passed.
- Android CI on the same SHA: Gradle tests, lint, Debug/unsigned Release builds and API 35 emulator MainActivity startup passed.
- Artifact IDs and archive digests are recorded in `TEST_EVIDENCE.md`. Authenticode was skipped and Android Release remains unsigned.

### F2.1 implementation candidate
- Added an offline Ed25519 verifier for a strict signed catalog, with explicit caller-managed trust keys/revocations, mandatory anti-rollback floor, 30-day maximum catalog validity, seven-day advisory freshness, canonical PyPI source URLs, exact version/digest matching and bounded SPDX-expression syntax.
- Connected verified catalog data to the dependency release gate and SPDX SBOM output. Missing/mismatched/affected/unknown metadata remains fail-closed.
- Local focused verifier and explicit SPDX license-policy tests: 20 passed; module compileall passed. Four integrated regression tests were added but await the exact staging-head CI.
- This is a verifier core, **not** a live authoritative publisher. No production key custody, persistent sequence store, ingestion pipeline, independent source reconciliation or emergency revocation service exists yet.

### Remaining gates and next action
1. Run exact-head Windows/security and Android CI on the complete F2.1 staging candidate.
2. Fix any regression and repeat CI on the corrected exact SHA.
3. Only after green exact-head evidence, merge the staging PR into `codex/cognitive-development` using a normal non-force update; keep `main` untouched.
4. Implement authoritative catalog ingestion and durable trust-root lifecycle as separate gates.
5. Keep F3 OS isolation, F4 orchestration, F5 delivery, F6 UX, live model/embedding evaluation, physical-device tests, independent security review and production signing open until evidence exists.

No production readiness or 100% completion is claimed.


## 2026-12-04 — F2.1 license-policy hardening

The release gate now requires a caller-supplied immutable LicensePolicy with a non-empty SPDX identifier allowlist. A missing policy blocks dependency release; any identifier outside the allowlist blocks; no implicit default license approval exists. SPDX SBOM output may still record signed declared-license metadata and advisory findings without hiding them.

The prior staging candidate `c4da6e5` passed 1,368 Windows tests (3 skipped), security checks and Android Debug/API 35 smoke, but that run predates this LicensePolicy change. The current staging head must pass a fresh exact-head CI run before integration into `codex/cognitive-development`.


## 2026-12-04 — F2.1 integrated and exact-head verified

- PR #7 was squash-merged into `codex/cognitive-development`; exact code head: `01468df836b7bcd37d2f5086487a5df823d3e85b`.
- Windows/security run `47291797495`: 1,370 passed, 3 skipped, 0 failed; EXE startup and Inno Setup succeeded; pip-audit, Bandit, compileall and actionlint passed.
- Android run `47291795302`: Gradle unit tests, lint, Debug and Release builds passed; MainActivity startup passed on API 35 emulator.
- Windows Setup artifact `15821011343`; Android Debug `15819074600`; Android unsigned Release `15819159346`. Exact sizes/digests are recorded in `TEST_EVIDENCE.md`.
- Authenticode signing and Android release signing were skipped. The Android Release APK is unsigned.
- `main` remains `8fcbeaeec2a9ccb939ed4f4011f8f8d5c775f2bd`; after tested code commit `01468df`, subsequent branch commits only update documentation and do not alter runtime code. PR #6 remains Draft and unmerged.
- F2.1 verifier/policy core is integrated and CI-verified. Production catalog publisher/live feed, source reconciliation, production key custody, durable anti-rollback, audited rotation/revocation and F3 OS isolation remain open. No dependency execution is enabled and no 100% completion claim is made.


## 2026-12-04 — strict SPDX parser hardening candidate

The grammar-only parser was replaced with pinned `license-expression==30.4.4` and `boolean.py==5.0`. Catalog expressions are validated against SPDX License List 3.26 in strict mode; aliases are canonicalized and WITH exceptions are included in policy evaluation. Custom LicenseRef/DocumentRef expressions are intentionally rejected in schema v1. The earlier `01468df` CI does not cover this dependency/code change. Run exact-head Windows/security and Android CI before accepting it.

## 2026-12-05 — دفعة التطوير الجاهزة لتجربة صاحب المشروع

الالتزام البرمجي المختبَر هو `881d54ef488f15979e1f1d781d679c00381c306a` على `codex/cognitive-development`، في [طلب الدمج #6](https://github.com/maenish-ai/YourAssistantAgent/pull/6). تضم الدفعة اختيار وفحص الكابل من ويندوز، وفحص الجاهزية قبل التسجيل، والتحقق من إيصال الصوت، وإدخال مسودة ChatGPT، والحساب والرد المحليين، وتحسينات الأرشيف والكتالوج.

- [مثبت ويندوز 6.0.0](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47484786953/artifacts/15917808359). نجح 1416 اختبارًا وتُخطّي اثنان، ونجحت فحوص الاعتماديات والأمان والبناء. SHA-256 للمثبت: `07f4ac24173012d61e831c6b27a05a2c833e49576730d521989a4aa5ab1bc4ff`.
- [أندرويد 1.8.10 التجريبي](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47484787009/artifacts/15917657963). نجح البناء والاختبارات وفحص بدء التطبيق في محاكي API 35. SHA-256 لملف APK: `70a078aaaf702c0d6259b7cf0ac908db561d00d983df18c83df05b18453448c0`.

طابقت حزم التنزيل بصمات GitHub، وطابقت بصمة المثبت ملف التحقق المرفق. هذه نسخة تطوير، وتجربة النص والصوت على الأجهزة الفعلية لصاحب المشروع. لم يُعتمد القبول الكامل لخطة التطوير، بما فيه اختيار النموذج آليًا حسب الكلفة وعزل تشغيل الأكواد المولّدة ومراجعته. يبقى طلب الدمج في حالة مسودة إلى أن تنطبق شروط قبول الدفعة.


## 2026-12-06 — authoritative cross-chat handoff and exact-head CI

The compact current state is now maintained in [`docs/SESSION_HANDOFF.md`](SESSION_HANDOFF.md). New sessions must read it immediately after root `AGENTS.md`; it supersedes older status statements when they conflict, while live GitHub state remains authoritative.

- Development branch exact head: `95e1080d1387f3a1f2307649b1a73788d6ffaff5`.
- `main` / PR #8 base: `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`.
- PR #8 remains open and Draft, base `main`, head `codex/cognitive-development`. Physical-device acceptance remains open.
- Exact-head Windows/security workflow [47614695366](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695366): 1,436 passed, 3 skipped, 0 failed; security/static checks passed.
- Exact-head Android workflow [47614695333](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695333): unit tests, lint, Debug/unsigned Release builds and API 35 emulator startup passed.
- Artifact IDs, sizes and GitHub digests are recorded in `docs/SESSION_HANDOFF.md` and `docs/TEST_EVIDENCE.md`.
- These are hosted CI results only. Windows and Android release artifacts are unsigned; no physical-device acceptance, live-provider acceptance, independent security review or production readiness is claimed.
- The root `AGENTS.md` now requires automatic cross-chat resumption and checkpointing. See `docs/CONTINUOUS_DEVELOPMENT_PROMPT.md` for the reusable new-chat prompt.
- Next: review PR #8's exact diff and acceptance; then continue F2.1 production trust operations and the F3 isolated-worker gate. Generated-code execution remains disabled until F3 passes.


### Documentation-only continuity commit — 2026-12-06

The current branch head is now documentation-only commit `d4f0c201c39fae69e8f9a6474dd30573b998af3f`; the last code-bearing commit and the source tested by the completed evidence above is `95e1080d1387f3a1f2307649b1a73788d6ffaff5`. PR #8 now points to `d4f0c20`. New exact-head PR workflows `47617814127` (Windows/security) and `47617814120` (Android) were in progress when this note was written. No application source or test code changed in the continuity commit.


### Cross-chat handoff SHA clarification

The continuity commits `d4f0c20` and `a9bae8839e8c2646365a298a62e83c23df6a7f6a` update documentation only. The last verified code-bearing commit remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`. Because each handoff update itself advances the branch, always resolve the current branch/PR head live rather than hardcoding the handoff commit SHA. Recheck exact-head PR CI after the latest documentation-only update.


## 2026-12-06 — consolidated master prompt and automatic workspace bootstrap

- Consolidated the full autonomous-development requirements and cross-chat continuity rules into the single canonical `docs/CONTINUOUS_DEVELOPMENT_PROMPT.md`.
- Updated root `AGENTS.md` to load the canonical master prompt first, then `docs/SESSION_HANDOFF.md`, and then the specification, roadmap, acceptance and test records.
- Clarified that selecting/opening this repository as the active Codex workspace loads repository instructions; a fresh session still requires a user start message. A bare URL in a chat without repository access cannot guarantee automatic access or execution.
- Reconciled `MASTER_PROJECT_SPEC.md` with the reviewed-PR publication policy: develop on `codex/cognitive-development`, integrate through reviewed PRs to `main`, never push directly to `main`.
- This is a documentation-only batch. Last code-bearing/tested source remains `95e1080`; new exact-head CI must be checked for the new documentation commit.
- Next: verify new PR-head Windows/security and Android workflows, then continue PR #8 review and F2.1/F3 in the established order.


### 2026-12-06 — master prompt cleanup and exact-head CI checkpoint

The canonical master prompt is stored in `docs/CONTINUOUS_DEVELOPMENT_PROMPT.md`; root `AGENTS.md` now explicitly loads it before the mutable session handoff. The current documentation-only parent before this cleanup is `975a9ebff99e592f477267807edd8bd0a59da686`. PR-head Windows/security workflow `47618570758` and Android workflow `47618570727` were in progress for that SHA. The cleanup changes documentation only; verify CI on its new exact head. The last verified code-bearing source remains `95e1080`.


## 2026-12-06 — standing authorization for milestone integration into main

The owner has instructed that every major development milestone and independently complete, ready feature/fix be published to GitHub and integrated into `main` promptly. This is standing authorization to merge the milestone PR once the exact current PR-head checks, applicable acceptance criteria, required reviews and branch-protection conditions pass. No direct push to `main`; use a reviewed PR from `codex/cognitive-development`. If checks are pending/cancelled/failed or tied to a different SHA, fix and rerun before merging. After merge, verify `main` build/smoke checks and record PR, merge SHA, workflow IDs and artifact evidence. Production release/deployment/signing and other sensitive external actions still require separate approval. Existing PR #8 remains Draft until its own acceptance criteria pass.


### 2026-12-06 — clarify milestone publication exception

Clarified that the standing authorization in Section 9 applies to routine milestone code publication to GitHub and reviewed PR merges into `main`, while public product announcements/releases, deployments, purchases and other sensitive external actions still require separate approval. Before this clarification, PR head `265f02f` had Windows/security run `47619305686` and Android run `47619305715` in progress; the previous head `b85f8ae` had both corresponding workflows complete successfully. Documentation only.


## 2026-12-06 — F2.1 strict SPDX CI reconciliation and next gate

The prior note that the pinned `license-expression==30.4.4` / `boolean.py==5.0` parser was awaiting CI is superseded for the code-bearing source `95e1080d1387f3a1f2307649b1a73788d6ffaff5`: exact PR-head hosted CI on `ee8eb7e65d5cccebe06d6a2896c873aae528df40` passed Windows/security (1,437 passed, 2 skipped, 0 failed; `pip-audit --strict`, Bandit, compileall and actionlint passed) and Android (Gradle tests/lint/builds plus API 35 emulator startup). The latest subsequent branch updates are documentation-only and require fresh exact-head CI.

The next F2.1 task is not another verifier-only change. First implement the artifact-aware PyPI catalog schema and publisher, using per-file SHA-256 and verified PEP 658/714 Core Metadata; license expression is distribution-specific. Then add authoritative advisory ingestion, durable per-catalog sequence plus payload-digest anti-rollback/equivocation state, protected trust-root/online signer separation, audited rotation and emergency revocation. Keep package installation and generated-code execution disabled. F3 OS isolation remains the next independent mandatory gate. No local Windows/Android command or physical-device test was run in this session.


## 2026-12-06 — exact-head CI and F2.1 execution boundary

The documentation-only development head `4c0bc9fe2d9b1a27b1ecf418785e74c675d7fece` passed exact-head hosted CI: Windows/security workflow `47624651731` passed **1,435 tests, 4 skipped, 0 failed**, including pip-audit (no known vulnerabilities), Bandit (no configured-threshold findings), compileall, actionlint, app startup, packaging, EXE startup and Inno Setup. Android workflow `47624651743` passed Gradle unit tests, lint, Debug/Release builds and API 35 emulator startup. Artifact hashes and sizes are in `TEST_EVIDENCE.md`.

This head changes documentation only; the latest code-bearing source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`. PR #8 remains Draft pending physical-device acceptance. F2.1 production publisher/trust lifecycle and F3 OS isolation remain open; generated-code and dependency execution remain disabled.

No exact local checkout is exposed in this session. Per root `AGENTS.md`, further executable-code changes wait until a checkout matching the live development head is restored. Next: implement artifact-aware F2.1 catalog/publisher and persistent trust state with deterministic tests, then independent F3 isolation review.


## 2026-12-06 — one-time final main integration policy and exact-head CI

The owner has superseded the earlier milestone-to-main instruction. All development work remains on `codex/cognitive-development`; no partial milestone or standalone feature is merged to `main`. Existing PR #8 remains Draft as the candidate for one final integration PR. Perform one reviewed merge to `main` only after the entire project satisfies F0–F6 and all required physical/platform, independent F3/security, artifact, exact-head CI, review and branch-protection gates. `main` remains unchanged until then.

At development head `244bf441dc6bde7c1be9f54bedafd75d78fde682`, exact-head Windows/security workflow `47626673142` passed 1,436 tests (3 skipped, 0 failed), pip-audit, Bandit, compileall, actionlint and Windows packaging/EXE/installer checks. Android workflow `47626673174` passed Gradle tests, lint, Debug/Release builds and API 35 emulator startup. Artifact evidence is in `TEST_EVIDENCE.md`.

This governance/evidence batch changes documentation only; latest code-bearing source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`. F2.1 production publisher/trust lifecycle and F3 isolation remain open. The current runtime has no exact local checkout, so executable-code changes must wait for that checkout; no local tests are claimed.


## 2026-12-06 — exact-head CI and F2.1 rollback-anchor requirement

At development head `36502651588c7458168c746a43b50824b928d93e`, Windows/security CI `47628369982` passed 1,436 tests (3 skipped, 0 failed), pip-audit, Bandit, compileall, actionlint, Windows startup, packaging, EXE startup and installer. Android CI `47628369981` passed Gradle tests, lint, Debug/Release builds and API 35 emulator startup. Artifact IDs/digests are in `TEST_EVIDENCE.md`. Signing and physical-device acceptance remain open.

The latest owner integration policy is binding: all development remains on `codex/cognitive-development`; no partial milestone merges to `main`; one final reviewed merge only after full project acceptance. PR #8 remains Draft and `main` remains unchanged.

F2.1 design review found that profile-local encrypted files/SQLite are included in authenticated app backups and can be rolled back together. Require an independent monotonic anchor outside app backups plus a local transactional sequence+payload-digest ledger; no dependency release until rollback/equivocation behavior and key lifecycle pass. See `FACTORY_TRUSTED_CATALOG.md`. F3 OS isolation remains mandatory.

This is a documentation/review checkpoint only. Latest code-bearing source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`; no local code changes or local test runs are claimed because an exact checkout is unavailable in this runtime.



## 2026-12-06 — Windows workflow-list test regression on live head
Live development head `9d8761b87fe44907d2699d2e8b90350acf7419ac`; `main` unchanged at `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; PR #8 Draft. Android run `47652674785` passed. Windows run `47652674670` failed one test (1,436 passed, 1 failed, 2 skipped): test `test_android_and_windows_have_separate_nonduplicated_workflows` assumes only two YAML workflow files and rejects the added bootstrap workflow. Packaging and installer were skipped. Fix the test after restoring an exact checkout; then rerun Windows and all required checks. No code/test change is claimed in this review.


## 2026-12-06 — exact-head recovery and CI checkpoint


- Code-bearing head: `b4e35a657fde6a890391ec2df9a02639b75e8fc9` on `codex/cognitive-development`. The only non-document change since the restored source snapshot `9d8761b87fe44907d2699d2e8b90350acf7419ac` is `tests/test_packaging_branding_v143.py`.
- Fixed the brittle inventory assertion: require `build-android.yml` and `build-windows.yml`, read those workflows by name, and permit independent workflows such as `bootstrap-development-checkout.yml`. No workflow was removed.
- Local focused packaging/branding tests: 4 passed. Local factory suite: 126 passed. Full local Linux suite: 1,426 passed, 13 skipped, 1 third-party pytest deprecation warning. `launcher.py --self-test`, both browser-extension Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows run `47665155873` (run 533): success. Python suite: 1,437 passed, 2 skipped. Dependency audit: `pip-audit --strict` reported no known vulnerabilities; Bandit reported no issues. Startup self-test, cloud-only payload check, packaged EXE startup check, installer build and SHA-256 generation all passed.
- Windows artifact `15994393800` (`YourAssistantAgent-Windows-Setup-v6.0.0`): 55,224,421 bytes; uploaded archive SHA-256 `2f9e0ff95861b51eb8b8b93adc7e7623470f199e3a99af1c0458e551d0f01363`. Downloaded and re-hashed the archive; digest matched. Inner installer EXE SHA-256 `373aca9210d0c095d0155e032bbb6a4909e996591712307614e9293dfc811baf` matched its sidecar. Authenticode signing was skipped; this is not a signed production release.
- Exact-head Android run `47665155869` (run 456): success. Gradle tests, lint, build and Android 35 emulator startup smoke test passed. Debug artifact `15994148716` archive SHA-256 `c874239061295e85a7426488fa7cfde200e26450336140996eb786b69f8b8d8c`; unsigned release artifact `15994651097` archive SHA-256 `19fe0395e3da450b38341e81362eb2cfae11dc8af96995e7ffd58399e3cf5e8c`. Both downloaded archives matched GitHub artifact digests and both APK ZIPs passed integrity checks.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; PR #8 remains Draft. No merge or production release was performed. Physical-device acceptance and signing remain open.
- Next: continue F2.1 with artifact-specific PyPI metadata, authoritative PyPI/OSV ingestion and an independently protected anti-rollback/equivocation anchor; then F3 OS isolation and remaining platform acceptance. Keep dependency acquisition and execution disabled until F2.1 and F3 are independently accepted.


## 2026-12-06 — source evidence parser checkpoint


- Code-bearing branch head: `937891687e6b08046ad65e0b15a3e864ec5814c9` (PR #8 remains Draft). Added `src/yaa_lite/factory/catalog_sources.py`, public SPDX expression normalization, factory exports, and 22 parser/collector tests.
- PyPI parser: strict bounded JSON, duplicate-key rejection, exact files.pythonhosted.org HTTPS URL validation, per-artifact file and Core Metadata SHA-256, Core Metadata 2.4–2.6, exact normalized Name/Version, mandatory SPDX License-Expression, and duplicate filename/URL/digest rejection. Legacy project-level License is not used.
- Lock matching now has a pure helper that resolves exact normalized name/version/SHA-256 to one artifact and rejects yanked artifacts.
- OSV querybatch collector validates result counts and advisory IDs, follows per-query page tokens with a 32-page cap, records response hashes, and fails closed on incomplete pagination. Reconciliation reports clear only when both complete sources are empty; mismatches or incomplete evidence remain unknown.
- The parser performs no network I/O, archive download, installation, or code execution. HTTP/TLS/redirect allowlisting, source retrieval timestamps, OSV alias-detail reconciliation, signed schema v2, publisher key custody, and an independently protected anti-rollback anchor are not implemented yet.
- Local validation: 22 new tests passed; all factory tests: 148 passed; full Linux suite: 1,448 passed, 13 skipped, 1 third-party pytest warning. `launcher.py --self-test`, browser-extension Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows and Android CI for `937891687e6b08046ad65e0b15a3e864ec5814c9` was triggered and is pending/in progress at this checkpoint. Do not claim hosted CI success until both workflows complete.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; no merge or release. Keep dependency acquisition and execution disabled until the signed artifact-level catalog, anti-rollback/equivocation protection and F3 OS isolation are implemented and accepted.


## 2026-12-06 — F2.1 source parser CI checkpoint


- Code-bearing head: `c8d1c5a635219c9de44ba7090558c16e9cd31824`. `catalog_sources.py` adds bounded, strict PyPI release parsing with artifact-specific Core Metadata sidecar hash verification and SPDX License-Expression checks; exact lock name/version/SHA-256 matching rejects yanked artifacts. OSV querybatch parsing follows per-query pagination, hashes source responses, and leaves incomplete or disagreeing source evidence unknown.
- The source parser remains deliberately offline: no HTTP client, archive download, package installation or execution. Publisher timestamps/provenance envelope, redirect-safe transport, OSV alias-detail reconciliation, signed schema v2, protected signing-key custody and independent anti-rollback/equivocation anchor remain open.
- Local Linux full suite: 1,451 passed, 13 skipped. Factory suite: 151 passed. New PyPI/OSV parser and bounds tests passed. Launcher self-test, Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows run `47670350977`: success; Python suite `1,461 passed, 3 skipped`; `pip-audit --strict` reported no known vulnerabilities; Bandit reported no issues; compileall and actionlint passed; startup self-test, cloud-only check, packaged EXE startup, installer build and SHA-256 generation passed.
- Windows artifact `15996772286`, 55,225,489 bytes: archive SHA-256 `769c43a6e63402495d5481f830eeb2fd0dc0aaf6219ad315b3625743d6570a70`. Downloaded archive hash matched. Inner installer EXE SHA-256 `46f1e461d1b0b313011af1b8ab8a67030a085489b340093a5628e97c2b556215` matched its sidecar. The installer is not Authenticode-signed.
- Exact-head Android run `47670350867`: success; Gradle checks/build and Android 35 emulator startup smoke test passed. Debug artifact `15996087501`, SHA-256 `d28f60397647960b4362204584f014f1cd70c2d78a1597b276608d33bd563f8c`; unsigned Release artifact `15996965305`, SHA-256 `3d50780078a837e8786fcad8734edac8957580ca8635c9c530b83f4f1769a3d8`. Downloaded archives matched their GitHub digests and APK ZIP integrity checks passed.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; PR #8 remains Draft. No merge or production release. Physical-device acceptance and signing remain open.
- Next: implement the redirect-safe PyPI/OSV transport and source timestamps, OSV alias resolution, artifact-specific signed catalog v2, publisher signing through managed key custody, and an independent monotonic anti-rollback/equivocation anchor. Then continue F3 OS isolation. Keep dependency acquisition and execution disabled until F2.1 and F3 are independently accepted.

## 2026-12-06 — F2.1 artifact-specific catalog v2 candidate

- Source base: `daac5381a8de0d8ef052148a5423d714d7619dbd` on `codex/cognitive-development`.
- Schema-v2 artifact-specific verifier and dependency-gate/SBOM integration implemented; v1 compatibility retained.
- Local verification: 201 factory tests and 136 ZIP/file/backup regression tests passed; compileall, launcher self-test, browser-extension syntax, wheelhouse checksum and `git diff --check` passed.
- Corrected bootstrap workflow ShellCheck `SC2035` issue from exact-base Windows/security workflow `47685515625`. New exact-head Windows/security and Android runs are required before treating the batch as hosted-CI verified.
- Production trust publisher/key custody, trust-bundle lifecycle, independent anti-rollback/equivocation anchor, F3 OS isolation and independent review remain open. Keep package acquisition and execution disabled.

## 2026-12-06 — F2.1 exact-head CI verified

- Tested source SHA: `53a33916bb98872a33a1b15e429470f7af0a1984`.
- Windows/security: PASS, 1511 passed / 3 skipped; `pip-audit`, Bandit, `actionlint` and packaged startup self-test passed.
- Android: PASS, Gradle build and API 35 emulator startup smoke test passed; physical device testing remains open.
- Local focused regression: 201 factory tests + 136 ZIP/file/backup tests passed.
- Next: trust-bundle lifecycle and independent monotonic anti-rollback/equivocation anchor; require anchored acceptance in the v2 release gate. Keep acquisition and execution disabled pending F3 OS isolation and independent review.


## 2026-12-06 — anchored catalog release-gate foundation

- Development source/test batch: implementation commits 56b24eaa36ee0e0f89b282f46e06798dff79d54a, 77086f29036e240e2090c42078b43746998f372b, 1d4696300e325c74672f6bb4bda5cc6c1fa682a, 25a6f26defeeb0ab4f0389a0537cac7112c2f3e4.
- Added encrypted local sequence/digest ledger and injected independent monotonic-anchor CAS contract. Added safe repair for interrupted anchor-first publication and restored older profile ledger snapshots, but only when the exact signed catalog matches the current anchor.
- Dependency release gate now rejects raw v2 and legacy v1 catalogs; it accepts v2 only through an anchor-receipt object created by the acceptance function.
- Local focused validation: 206 factory tests passed; 136 ZIP/file/backup tests passed. compileall, launcher self-test, Node syntax checks and git diff check passed.
- Full Linux suite exceeded the 300-second execution limit before completion; no full-suite pass is claimed.
- Exact-head Windows and Android workflows for 25a6f26 are running; verify their final results before treating the batch as hosted-CI accepted.
- Production anchor adapter, trust-bundle lifecycle/key custody/rotation/revocation, independent review and F3 remain open. No package acquisition, installation or generated-code execution.


## 2026-12-06 — anchored catalog gate regression checkpoint

- Exact source checkout restored from bootstrap artifact at baseline `d68ca0ec605a5e27c1e69e6d3389bac8c22f3e69`; the bundle checksum and pinned test-wheelhouse manifest verified.
- Corrected two stale test expectations following the anchor-accepted v2 release-gate change and added an explicit anchored-v2 artifact-hash mismatch regression.
- Local factory/ZIP/file/backup regression selection: **344 passed**; compileall, launcher self-test, browser-extension syntax and diff checks passed.
- New exact-head hosted CI is required after publishing this test-only batch. The production trust-bundle lifecycle, genuine independent monotonic anchor and F3 OS isolation remain open.

## 2026-12-06 — local trust-bundle lifecycle implementation checkpoint

- Local worktree `trust-bundle-work` is based on hosted-green source `8b8a94b8c65ac9573702b7e5d5a80111562cae9b`; changes are not yet published.
- Implemented signed trust-bundle v1 verification with offline root pins, root fingerprint/revocation revalidation, signer scopes and validity windows, signer revocation/rotation, out-of-band root rotation, and emergency higher-sequence recovery.
- Trust-bundle sequence and canonical full-envelope digest now use the same encrypted-ledger/independent-CAS protocol as catalog v2. Catalog release authorization requires current bundle and catalog receipts plus current root pin and signer policy.
- Local evidence: 217 factory tests and 353 combined factory/ZIP/file/backup regressions passed; compileall, launcher self-test, Node syntax checks and diff checks passed.
- Next: publish the batch and verify exact-head Windows/security and Android CI. Production publisher, production key custody, real independent monotonic anchor and F3 OS isolation remain blockers.

## 2026-12-06 — trust-bundle batch CI green; catalog publisher preparation local

- Trust-bundle commit `3a8f46ecc46f62ec3a19d731d114607b5854c2ee` is on `codex/cognitive-development`; exact-head Windows/security and Android CI passed. PR #8 remains Draft; `main` unchanged.
- Windows/security: 1,528 passed, 2 skipped, 0 failed. Android: Gradle tests/lint/build and API 35 emulator startup passed.
- A separate local worktree branch `catalog-publisher-work` adds `prepare_catalog_v2_release`, which consumes typed PyPI/OSV acquisitions, enforces exact OSV coverage, builds/signs/verifies/anchors a catalog release and returns signed bytes plus provenance/receipt metadata. It performs no remote upload or package execution.
- Local publisher candidate evidence: 220 factory tests and 356 combined regressions passed; compileall, launcher self-test, Node checks and diff check passed. Exact-head hosted CI is pending publication.
- Remaining blockers: operational publication/refresh, production key custody/distribution, real independent monotonic anchor, independent security review and F3 OS isolation.

## 2026-12-07 — live F2.1 refresh-orchestration checkpoint

- Live baseline before this batch: branch `codex/cognitive-development`, code head `64aacf8`; documentation-only handoff head `3df6b63`; PR #8 Draft; `main` unchanged at `f238b2d`.
- The signed artifact-aware catalog v2, trust-bundle lifecycle and publisher preparation are now in the development branch. A new local follow-up adds bounded `acquire_and_prepare_catalog_v2_release` orchestration across PyPI, OSV querybatch pagination and OSV vulnerability-detail aliases.
- Local verification: 123 focused catalog/trust/source tests; 359 combined factory/ZIP/file/backup regressions; compileall, launcher self-test, browser-extension syntax and diff checks passed. Pinned wheelhouse checksums and exact checkout bundle checksum verified.
- Still open: remote publisher/refresh operations, production root and signer custody/distribution, genuine independent monotonic anti-rollback anchor, independent security review and F3 OS isolation. Physical Windows/Android device checks and production signing remain open.
- This checkpoint is local until the new coherent batch is committed to the live development branch and exact-head Windows/security and Android CI pass. Keep `main` unchanged and PR #8 Draft.

## 2026-12-07 — exact-head source-refresh CI green; public export follow-up

- Development head `2b05ff2` now has bounded PyPI/OSV source-refresh orchestration. Exact-head Windows/security CI passed 1,533 tests (3 skipped, 0 failed); Android tests/lint/build and API 35 emulator startup passed. Windows Setup, Android Debug and unsigned Release artifacts were produced, all unsigned.
- Local exact-checkout validation restored the pinned bundle and wheelhouse and passed 123 focused and 359 combined regressions.
- A small local follow-up fixes the public API surface by exporting `acquire_and_prepare_catalog_v2_release` from `yaa_lite.factory`, with a regression, and asserts duplicate package rejection happens before transport activity. Local results on the exact `2b05ff2` checkout plus patch: 124 focused and 360 combined tests passed; compileall, launcher self-test, Node syntax and diff checks passed.
- The follow-up is not yet published or hosted-tested. Production remote publication, key custody, genuine independent monotonic anchor, F3 isolation/security review and physical-device acceptance remain open. Keep `main` unchanged and PR #8 Draft.

## 2026-12-07 — exact-head public API correction accepted

- Code-bearing head `a26b51d` exports the catalog refresh orchestration function from the public factory package. Public import and duplicate-no-fetch regressions are included.
- Exact-head Windows/security CI passed 1,534 tests, 3 skipped, 0 failed. `pip-audit --strict`, Bandit and actionlint passed; Windows setup/installer built successfully, but Authenticode signing was skipped.
- Exact-head Android tests/lint/build and API 35 emulator startup passed. Debug and unsigned Release artifacts were produced; this is not physical-device acceptance.
- Exact local checkout and wheelhouse verified; 124 focused and 360 combined tests passed with static/startup checks.
- Remaining gates: remote publication/refresh operations, production root/signer custody, genuine independent anchor, independent security review and F3 isolation. PR #8 stays Draft; `main` unchanged.

## 2026-12-07 — anchor feasibility decision record

- Added docs/ANCHOR_FEASIBILITY.md with current Windows TPM/TBS, Android Keystore/StrongBox and Sigstore Rekor findings.
- Do not claim TBS/TPM or StrongBox provides a portable application monotonic counter. Rekor is a transparency/audit log and requires independent monitoring; it is not an atomic CAS database.
- Keep the injected anchor protocol. Further evaluate a separate remote atomic-CAS witness and transparency audit only after owner provider selection. No production anchor adapter is implemented or accepted.


## F3 trust and host-preflight checkpoint — 2026-12-07

Added non-executing prototypes for envelope-bound scoped Ed25519 attestations, an empty code-owned backend registry with no-follow source measurement, an injected external review-epoch CAS protocol, read-only Windows Hyper-V/Linux KVM host preflight, and bounded non-extracting worker-output ZIP verification. The verifier does not authenticate transport or publish/extract output.

Exact local offline regression: **267 factory tests passed; 403 combined factory/ZIP/file/backup tests passed**. Compileall, launcher self-test, Node syntax, pip check and diff checks passed. Full Linux suite timed out; no full-suite pass is claimed. F3 remains OPEN / NOT ACCEPTED; no backend is registered and execution remains disabled.


## F3 authenticated worker-channel checkpoint — 2026-12-07

Added a per-run HMAC guest-key binding proof and Ed25519-signed output receipt verifier, bound to run ID, nonce, project manifest, worker image/policy, transport transcript and exact output file list. Added protocol/threat-model documentation for Hyper-V sockets and AF_VSOCK.

Local exact-checkout results with this prototype: **281 factory tests passed; 417 combined factory/ZIP/file/backup tests passed**. Compileall, launcher self-test, Node syntax, pip check and diff checks passed. The transport adapter, VM identity verification, session-secret delivery, durable one-use nonce store and VM lifecycle broker remain unimplemented; F3 is not accepted.


## F3 source measurement and worker-run replay checkpoint — 2026-12-07

Windows backend source measurement now rejects reparse points, devices and hard links, denies concurrent writes/deletes during hashing, and rechecks file identity. Nested Windows paths fail closed. POSIX root and path traversal use O_NOFOLLOW. A new worker-run anchor interface atomically consumes the nonce only after authenticated receipt and archive validation, before any future publication. It has no production provider. No VM, transport adapter or artifact publication journal exists; F3 remains NOT ACCEPTED.


## F3 worker publication state machine checkpoint — 2026-12-07

The worker-run anchor protocol now models monotonic `consumed → publishing → published` transitions in the same injected CAS record used for one-use nonce consumption. It binds run/manifest/receipt/archive identity, deterministic artifact ID and verified published digest; exact retries and lost-CAS responses reconcile without duplicate publication. This is protocol/test code only. A production independent CAS provider, exclusive no-overwrite host writer, quarantine/export path, publication journal adapter, VM transport and worker runtime remain unimplemented. F3 remains NOT ACCEPTED.


## 2026-12-07 — host-side worker artifact quarantine prototype

A POSIX-only prototype now publishes authenticated worker ZIP bytes as inert data to an existing owner-only quarantine directory. It validates the exact archive digest, reserves the deterministic artifact ID through the injected worker-run CAS protocol, uses no-follow directory-relative operations and atomic no-overwrite hard-link publication, fsyncs, verifies final bytes and only then marks the journal published. Pending-file/hard-link crash recovery and conflict rejection have 13 focused tests. Local exact-base-plus-patch regression: 300 factory tests (1 skipped), 436 combined file/ZIP/backup tests (1 skipped), plus compileall/startup/Node/pip checks.

This is not a production publisher: it fails closed on Windows, uses a fake anchor in tests, is not connected to the application, and does not extract or execute output. A native Windows writer, production independent CAS provider, real VM transport/lifecycle, resource/network enforcement and independent review remain required.


## 2026-12-07 — publisher platform-conditional test correction

The POSIX no-follow/hard-link publisher suite is explicitly skipped on Windows, and a separate Windows-only test asserts fail-closed behavior until a native handle-based implementation exists. Linux exact-source regression after the correction: 300 factory tests passed / 2 skipped; 436 combined file/ZIP/backup tests passed / 2 skipped. Exact-head Windows/Android CI for the follow-up remains required.


## 2026-12-07 — F3 quarantine publisher exact-head result

The POSIX quarantine publisher prototype and platform-specific test boundary are on `734e1c2`. Exact-head Windows CI passed 1,599 tests / 16 skipped; Android Gradle/lint/build and API 35 emulator passed. Artifacts were downloaded and re-hashed. The POSIX filesystem tests now skip on Windows, where a separate test asserts the publisher fails closed. This does not mean a native Windows writer exists. Production CAS, real VM transport/lifecycle, network/resource proof and independent review remain blockers.


## 2026-12-07 — native Windows quarantine publisher and workflow cleanup (local; exact-head CI pending)

- Restored the exact `77debbff3dbca59f9c9b518649ea7c3d75c56fb7` checkout from bootstrap artifact `16038465516`; verified the outer ZIP and embedded Git bundle SHA-256. Restored wheelhouse artifact `16037487534`; all 39 pinned wheel hashes passed and the Python 3.13.5 environment installed offline.
- Added a native Windows host quarantine publisher. It validates local fixed-drive paths, opens directory components without following reparse points, requires protected owner-only DACLs, creates an exclusive pending file, flushes and re-hashes exact archive bytes, and uses an atomic no-replace write-through rename before completing the publication journal.
- Added Windows integration tests for publish/retry, conflicts, partial pending files, broad ACLs, unavailable anchor and symlinked roots. They are Windows-only and have not run locally in Linux.
- Extended cleanup retention to include bootstrap runs and to promote in-progress runs to the current green evidence slot only after all required build/test/security jobs succeed. Older completed duplicates are deleted; bootstrap cleanup is limited to the development branch; active runs and unrelated branches/workflows are preserved.
- Local broad regression: **464 passed, 7 skipped**. Compileall, launcher self-test, browser-extension syntax, pip check, wheelhouse checksums and diff checks passed. No full repository suite or Windows-native local execution is claimed.
- Next: publish one coherent fast-forward batch to `codex/cognitive-development`, require exact-head Windows/security and Android CI, and verify the workflow cleanup actually reduces the 33-run history to the intended small retained set. Keep PR #8 Draft and `main` unchanged.


## 2026-12-07 — Windows publisher exact-head CI and archive-input preflight follow-up

- Parent source c4307ef644401f8105c53563d380ccbf5d3d3ad7 passed exact-head Windows/security CI: **1,630 passed, 16 skipped, 0 failed**. Native Windows quarantine writer integration tests ran on Windows and passed. pip-audit: no known vulnerabilities; Bandit: no issues; actionlint passed.
- Exact-head Android CI passed Gradle tests/lint, Debug/unsigned Release builds and API 35 emulator startup. Bootstrap run succeeded.
- Cleanup removed 30 old completed workflow runs in total and left six protected runs. No active runs or unrelated branches/workflows were deleted.
- Downloaded artifacts and verified outer/inner SHA-256 digests. The Windows Setup EXE's embedded sidecar matched the actual EXE digest. Android Debug and unsigned Release APK digests were calculated.
- Follow-up safety correction: validate archive type/size/SHA-256 before root access and before publication-anchor reservation. Added a cross-platform regression for the Windows function's early rejection path.
- Local focused selection: **59 passed, 6 skipped**; broad selection: **466 passed, 7 skipped**. Compileall, launcher self-test, Node syntax, pip check and diff checks passed. The follow-up source SHA still requires exact-head hosted CI.


## 2026-12-07 — 192e2a2 exact-head CI and artifact acceptance; anchor harness local

- Windows/security run 47780080540: **1,632 passed, 15 skipped, 0 failed**; dependency audit, Bandit, actionlint, Windows EXE startup and installer packaging passed.
- Android run 47780080543 passed Gradle tests/lint/Debug/unsigned Release/API 35 emulator. Bootstrap run 47780072647 passed. Cleanup retained six protected runs.
- Downloaded and verified Windows Setup artifact 16042342051 and Android artifacts 16042104222/16041753219. Windows sidecar matched the Setup EXE digest. Authenticode and Android Release signing remain skipped.
- Provider-neutral conformance helper and persistent SQLite test-only adapter pass locally: focused 60/6, broad 467/7. Exact-head CI for this helper is pending.
## 2026-12-07 — anchor conformance stress follow-up (local)

Expanded the reusable worker-run anchor conformance suite to 32 independent SQLite clients racing conflicting publication states and added nonce-key/state binding checks. Local exact-base-plus-patch results: 106 focused worker/anchor/publisher/cleanup tests passed / 7 skipped; 471 broad factory/worker/ZIP/file/backup tests passed / 7 skipped. The stress test passed 10 consecutive runs. This patch requires exact-head Windows/security and Android CI; the SQLite adapter remains test-only and is not an independent production anchor.
## 2026-12-07 — 32-client anchor conformance stress follow-up (local)

The parent source head `2ee8a81` passed exact-head Windows/security (**1,632 passed, 16 skipped**) and Android Gradle/lint/build/API 35 emulator startup; bootstrap passed. Exact artifact hashes are in `TEST_EVIDENCE.md`. The local follow-up expands anchor conformance to 32 independent clients and adds nonce-key/state binding rejection. Local exact-base-plus-patch: 106 focused worker/anchor/publisher/cleanup passed / 7 skipped; 471 broad factory/worker/ZIP/file/backup passed / 7 skipped. Ten repeated stress runs passed. This patch requires its own exact-head CI; SQLite remains test-only.


## 2026-12-07 — signed worker-run anchor receipt verifier and VM broker design (local; exact-head CI pending)

- Restored exact base `920ef86f9236cd5b86b698d73d69f6e8aca760eb` and verified the checkout bundle and all 39 pinned Python wheels; offline Python 3.13.5 test environment prepared.
- Added a provider-neutral Ed25519 worker-run anchor receipt verifier with strict schema/key scope/revocation, record and transition digest checks, per-nonce sequence validation and complete lifecycle-chain verification. Added 18 adversarial tests.
- Added provider receipt and Hyper-V/VSOCK lifecycle broker specifications. The broker remains design-only; no provider, credentials, VM, guest agent or transport adapter is selected or deployed.
- Local focused tests: 112 passed / 7 skipped. Broad factory/worker/ZIP/file/backup tests: 472 passed / 7 skipped. Compileall, launcher self-test, Node syntax, pip check and diff checks passed.
- Parent `920ef86` Windows/security CI passed 1,632 / 17 skipped; Android Gradle/lint/build/API 35 emulator and bootstrap passed. Artifact outer/inner hashes and Windows sidecar match are recorded in `TEST_EVIDENCE.md`. These parent results do not test this patch.
- Next: publish one fast-forward batch to `codex/cognitive-development`; require new exact-head Windows/security, Android and bootstrap CI; verify artifact hashes and six-run retention. Keep PR #8 Draft and `main` unchanged.

## 2026-12-07 — F3 signed receipt and VM lifecycle reducer exact-head acceptance

Development head `838ce7117c5c3040652c829673dc3139a263dd12` passed exact-head hosted acceptance. Windows/security run 47810908222: **1,680 passed, 17 skipped, 0 failed**; dependency audit, Bandit and actionlint passed; source tests, app-folder packaging, packaged EXE startup and installer passed. Android run 47810908195 passed Gradle tests/lint/build and API 35 emulator MainActivity startup. Bootstrap run 47810897722 passed. Artifact hashes and Windows sidecar match are in `TEST_EVIDENCE.md`; cleanup retained six protected runs.

Local exact-checkout regression: focused worker/anchor/publisher/security **155 passed, 7 skipped**; broad factory/worker/ZIP/file/backup **502 passed, 7 skipped**. Compileall, launcher self-test, Node syntax, pip check and diff checks passed.

The Ed25519 receipt verifier and pure VM lifecycle reducer are exact-head CI-verified prototypes, not production F3 acceptance. No production CAS provider, independent witness, Hyper-V/VSOCK adapter, real VM, enforced runtime isolation or independent security review exists. Authenticode and production Android signing remain skipped; physical-device checks remain open. Keep the backend registry empty and dependency/generated-code execution disabled.

## 2026-12-07 — signed provider adapter conformance harness (published; exact-head CI pending)

A test-only provider-neutral signed client protocol and persistent SQLite signer adapter now exercise exact signed reads/CAS, 32-client artifact reservation contention, complete receipt-chain continuity, idempotent retries and both lost-response timing cases. Local exact-base: focused **158 passed, 7 skipped**; broad factory/worker/ZIP/file/backup **505 passed, 7 skipped**; 10 isolated race repetitions passed. This is not production provider evidence. Exact-head Windows/security, Android and bootstrap CI is required.

## Checkpoint — 2026-12-07 (commit 4d627b6)

**Verified state:** PR #8 is still Draft on `codex/cognitive-development`; `main` remains unchanged at `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`.

**CI:** Windows full suite 1,686 passed / 17 skipped; installer and packaged startup passed. Security gates passed. Android Gradle tests/lint/build and API 35 emulator startup passed. Artifact digests and Windows EXE sidecar were independently verified.

**Current blockers:** Android signing requires an owner-provided signing key/secret. F3 host broker requires an actual Windows/Hyper-V environment and independent review. Production CAS/witness selection and deployment require explicit owner approval.

**Next checkpoint:** this docs update triggers the exact Git checkout bootstrap. Restore the resulting bundle/wheelhouse at the new commit, verify manifests, then continue Windows nested source-path measurement with no-follow directory traversal and dedicated Windows tests. Worker execution remains disabled.


## 2026-12-07 — F3 exact-head checkpoint — `d94f7d1d6c74edb772e18bcd24746ee6b9b8b576`

The latest development head contains a test-only F3 source-measurement hardening batch plus checkout-bootstrap workflow and continuity updates. Exact local F3 tests are 32 passed/4 skipped; factory/ZIP/file/backup regressions 508 passed/10 skipped; cleanup tests 16 passed. Hosted Windows full suite is 1,694 passed/15 skipped with package/installer success; Android unit/lint/build/API 35 emulator is green. No source-runtime code changed after test commit 370ddc.

The measurement code remains a pre-execution integrity check only. It does not bind later code loading to the exact measured bytes and does not provide an execution sandbox. Keep F3 unaccepted and the backend registry empty until real Windows Hyper-V/VSOCK broker lifecycle, independent anchor/witness/rollback recovery, worker conformance and independent security review pass. Physical device and production signing gates remain open.


## 2026-12-08 — T0/S0 implementation checkpoint

- Recovered exact development checkout from the pinned bootstrap artifact for base `9985881935d822f37ac7247546df20b0c1a23ebd`; checksum, clean tree and wheelhouse checksums verified.
- Implemented and published the T0 capability registry/zero-cost contract and S0 unified goal/task/receipt contract plus deterministic baseline on `codex/cognitive-development`. Source candidate: `e6bed6a8ddeaecebec95b7631c70cafce202dc95`.
- Local focused integration selection: 265 passed / 1 skipped. S0 baseline: 13/13. Compileall, pip check, launcher self-test and diff checks passed. Full Linux suite did not finish within 300 seconds (12%, no final summary); inconclusive.
- T0/S0 exact-head Windows, Android and bootstrap CI passed on `e6bed6a`. T1 provenance/fetch/discovery-boundary commit `1480cec` has fresh exact-head CI pending. T1 dynamic discovery and S1–S7 remain open. T0 does not yet discover or execute providers; S0 is a contract/adapter layer and does not replace the current planner/executor.
- Keep PR #8 Draft, `main` unchanged, no provider/account/paid fallback, no third-party/generated-code execution, and no F3 worker activation.


## 2026-12-08 — T1 provenance-validation checkpoint

- Published `1d3600d3a30a60c241deaa5104392d3c777e7931` after the T0/S0 source commit `e6bed6a8ddeaecebec95b7631c70cafce202dc95`.
- T1 source-validation foundation: exact publisher-domain allowlists, bounded redirects, HTTPS/no credentials or query parameters, safe content type/size/hash/freshness, docs/pricing/terms/license/privacy evidence binding, exact GitHub repository allowlists, pinned revision, approved license, dependency-lock hash and resource limits. Metadata-only; no fetcher, installation or execution.
- Focused local regression: 295 passed / 1 skipped; S0 baseline 13/13; compileall, pip check, launcher self-test and diff checks passed. Full Linux suite remains inconclusive after the 300-second limit at 12%.
- T0/S0 hosted Windows, Android and bootstrap passed. T1 exact-head Windows/Android/bootstrap workflows are pending. Keep PR #8 Draft, main unchanged, no provider/account/paid fallback, and F3 execution disabled.


## 2026-12-08 — T1 read-only fetch boundary

- Current source head: `7d6df627a2979656263f5c09b53c04f2ee357973`.
- Added exact-host provider provenance validation, terms/privacy/pricing/license evidence, exact GitHub repository allowlists, pinned revisions, approved licenses, dependency-lock SHA-256 bound to the revision, owner/revision verification and resource/freshness limits.
- Added anonymous GET-only fetcher for known URLs; TLS verification is enabled, environment credentials/proxies, auth, cookies and client certificates are disabled, redirects are manual and bounded, MIME/size/content length are checked, and response bodies are not retained.
- Focused tests: 307 passed / 1 skipped; S0 baseline 13/13. T0/S0 hosted Windows/Android/bootstrap passed on `e6bed6a`; current T1 head CI runs `47999051633`, `47999051590`, `47999044194` are pending/in progress.
- T1 has a URL-only candidate discovery boundary but no concrete search backend; dynamic candidate search remains open. No provider/account/paid fallback, no code install/execution, and F3 remains closed.


## 2026-12-08 — URL-only discovery boundary checkpoint

- Current source head: `1480cec8f882c9c386bd1f465f71aafbc4a690e3`.
- `ReadOnlySourceDiscovery` accepts URL-only results from an injected search adapter, bounds candidate count, deduplicates and filters exact publisher hosts before fetching. Search titles/snippets are not accepted; no concrete search backend is wired.
- Local focused regression: 307 passed / 1 skipped; S0 baseline 13/13. At pre-handoff docs-only branch head `25ef485` (code-bearing source `1480cec`), exact-head CI runs Windows `47999921174`, Android `47999921226`, bootstrap `47999912471` were pending/in progress.

## 2026-12-10 — S1 iteration checkpoint
Base `2771e1a4ff3369dc4c9fd17f63aefc0ad35049aa` CI green, restored exact checkout. Fixed-count read iteration and receipt checkpoint checks implemented and tested: 493 passed, 1 skipped; S0 13/13. New exact-head CI pending. Next: explicit conditional branching and durable goal evidence; keep PR #8 Draft, T1 live discovery disabled and F3 closed.
