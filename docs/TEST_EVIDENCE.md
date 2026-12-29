# Test evidence — exact source and workflow records

## Main baseline: `161c54d1c5179019af2f8cd31f9a25d069ae31c4`

| Platform / check | Exact evidence | Result |
| --- | --- | --- |
| Windows Python suite | [Workflow 47057725823](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725823), job `Build Windows v6.0.0` | 1,218 passed, 2 skipped, 0 failed; 233.22 seconds |
| Windows startup / extension | Same workflow: launcher self-test and browser-extension syntax steps | Passed |
| Windows packaging | Same workflow: PyInstaller app folder, packaged EXE startup, Inno Setup installer, SHA-256 and upload | Passed |
| Windows security | Same workflow: `pip-audit --strict`, Bandit, `compileall`, actionlint | Passed; no known dependency vulnerabilities; no Bandit issues |
| Android unit tests / lint / Debug | [Workflow 47057725909](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47057725909) | Passed; Gradle BUILD SUCCESSFUL |
| Android API 35 emulator smoke test | Same Android workflow | Emulator booted; app installed; MainActivity startup verified |
| Production signing | Windows signing log says no certificate configured; Android signed Release step skipped | Not done / blocked |

## Windows artifact integrity
- Artifact ID: `15695896288`.
- Size: `55,184,486` bytes.
- Uploaded archive SHA-256: `f9a64f91457290a088cb2549b12e5d6cd90be09cdde4d7e9d0f165114a35af7c`.
- The EXE and Setup installer are unsigned. A successful unsigned installer build is not a production-signed release.

## Evidence boundaries
- The Windows and Android results above are hosted CI evidence for the exact merge commit, not local tests.
- The Android main workflow did not produce a signed Release artifact; its Release upload steps were skipped.
- A previous synthetic lexical-memory acceptance step passed in CI, but this is not a substitute for real embedding-model or real-world Arabic semantic relevance evaluation.
- No physical Windows/Android, live external relay, real browser/microphone/audio, independent security review or production signing result is claimed.
- The main source baseline has not been locally checked out in this execution environment; the mounted ZIP is stale. No local code-test result is claimed.

## الدفعة المحلية الأولى من V3.0

- Linux، Python 3.12، pytest 9.2، Pillow 13، cryptography 50.0.2 وXvfb. نجح 1,246 اختبارًا وتخطّى اختبار RichEdit المخصص لـWindows. فشل تشغيل أولي لفحص OCR بسبب نسخة Pillow أقدم من متطلبات الفرع؛ أعيد الاختبار بالإصدار المطلوب.
- نجح 50 اختبارًا موجّهًا للمزوّد بما فيه خادم HTTP محلي وGroq محاكى، و25 اختبارًا لـZIP.
- نجح فحص المشغّل الذاتي و`compileall` وفحص JavaScript. أعاد Bandit عند مستوى الخطورة والثقة المرتفعين صفر نتائج مطابقة.
- Android محليًا: 93 اختبارًا، وlint وبناء Debug وRelease غير الموقّع. لا قياس على هاتف فعلي أو اتصال بمزوّد سحابي حقيقي في هذه الدفعة.


## Exact-head V3.0 provider resilience and source archive preflight — 2026-12-03 — `39ae126`

| Platform / check | Exact evidence | Result |
| --- | --- | --- |
| Windows Python suite | [Workflow 47075731499](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47075731499), job `Build Windows v6.0.0` | **1,270 passed, 2 skipped, 0 failed** in 248.01 seconds |
| Windows startup / UI / extension | Same workflow: launcher self-test and JavaScript syntax | Passed |
| Synthetic bilingual lexical-memory probe | Same workflow: `tools/evaluate_lexical_memory.py` | 10/10 expected Top-1 results and 2/2 correct abstentions (12/12); synthetic lexical evidence only |
| Windows package | Same workflow: cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and upload | Passed |
| Windows Setup artifact | Artifact ID `15702814571` | 55,190,657 bytes; SHA-256 `ae9340471c809ad8d711fee70b879cf9155ec170850e6d26e91c84bd74aa5993`; unsigned |
| Android unit tests / lint / Debug / unsigned Release | [Workflow 47075731382](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47075731382) | Passed; Gradle `BUILD SUCCESSFUL` |
| Android API 35 emulator | Same Android workflow | Emulator booted; APK installed; `MainActivity` started successfully |
| Android Debug artifact | Artifact ID `15704403162` | 128,868,987 bytes; SHA-256 `44f115a8e25327e63af418a99f98ab25bad466ee4086044e9b777c64744c048c` |
| Android unsigned Release artifact | Artifact ID `15702829239` | 127,341,462 bytes; SHA-256 `b7fcf2c56bdcfe852825a6e80642b4fdc3296453aa34bce55cae2feaf0157032` |
| Dependency / static security | Security job in Windows workflow 47075731499 | `pip-audit --strict`: no known vulnerabilities; Bandit: no issues; compileall and actionlint passed |

## Source archive preflight scope and limitations

The exact-head regression suite verifies rejection of common credential filenames, `.git` metadata, private-key PEM markers and high-confidence AWS, GitHub, Google, Slack, Stripe and OpenAI token patterns. It also verifies that a non-secret `.env.example` and a public certificate can be included. These are high-confidence heuristics only: they do not replace a full secret scanner, malware scan, manual source review, or OS-isolated build. The archive utility consumes only explicitly supplied bytes and does not read the project filesystem or execute source files.

The cited hosted results are for exact code head `39ae126`; they are not local tests or physical-device certification. Windows Setup and Android APK artifacts are unsigned. Production signing, real local embedding-model relevance, physical devices, external relay/network/browser/audio tests and independent security review remain open.


## Exact-head encrypted secret-store verification — 2026-12-03 — `935d3c2`

| Platform / check | Exact evidence | Result |
| --- | --- | --- |
| Windows Python suite | [Workflow 47078223673](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47078223673) | **1,273 passed, 4 skipped, 0 failed** in 314.36 seconds |
| Encrypted secret-store regressions | Same Windows suite; `tests/test_security_secret_store.py` | Included in passing suite: encrypted round trip, no plaintext in stored file, name-bound AAD, profile-key isolation, invalid names, size bounds, deletion and unsafe path checks |
| Windows startup / UI / extension | Same workflow | Passed |
| Synthetic bilingual lexical-memory probe | Same workflow: `tools/evaluate_lexical_memory.py` | 10/10 expected Top-1 results and 2/2 correct abstentions; synthetic lexical evidence only |
| Windows Setup | Same workflow | PyInstaller, packaged EXE startup, Inno Setup, SHA-256 and upload passed; unsigned |
| Windows Setup artifact | Artifact ID `15704994285` | 55,191,461 bytes; SHA-256 `7e3a99e9754fa9b5afd644f619db222400b16380af91b3174fa6c022ef439b8c` |
| Android unit tests / lint / Debug / unsigned Release | [Workflow 47078223568](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47078223568) | Passed; Gradle `BUILD SUCCESSFUL` |
| Android API 35 emulator | Same Android workflow | Emulator booted; APK installed; `MainActivity` started successfully |
| Android Debug artifact | Artifact ID `15705640584` | 128,868,981 bytes; SHA-256 `d609757e81ff6b27bc09fd063e139f7b49fa2fd9cf5a2dffcc774e4b932436e7` |
| Android unsigned Release artifact | Artifact ID `15705895204` | 127,341,462 bytes; SHA-256 `5fe16a199a89c212cddccb495d0b853432694cf278f4b1a3ae965e2017958454` |
| Dependency / static security | Security job in Windows workflow 47078223673 | `pip-audit --strict`: no known vulnerabilities; Bandit: no issues; compileall and actionlint passed |

## Secret-store integration boundary

The named-secret vault is a reusable SecurityManager primitive. It is not yet used by Groq, OpenAI-compatible providers or Settings UI; existing provider credentials still follow their current configuration path until that integration is completed. AES-GCM at-rest storage and hosted regression tests do not constitute OS credential-manager integration, provider interoperability testing, or production security certification.


## Exact-head provider integration and native Anthropic verification — 2026-12-03 — `bf71809`

| Platform / check | Exact evidence | Result |
| --- | --- | --- |
| Windows Python suite | [Workflow 47087074552](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47087074552) | **1,290 passed, 3 skipped, 0 failed** in 276.85 seconds |
| Provider registry regressions | Same Windows suite; `tests/test_completion_provider_routing.py` and `tests/test_settings_provider_choice.py` | Passed: provider URL validation, local profile readiness, no Groq fallback for custom/Anthropic, encrypted-key refresh, Groq-to-Anthropic switching, localized provider selection, Anthropic Messages tool_use/tool_result translation and startup probe |
| Synthetic bilingual lexical probe | Same Windows workflow: `tools/evaluate_lexical_memory.py` | 12/12 synthetic cases; 10/10 positive Top-1 and 2/2 correct abstentions. This is not real embedding-model relevance evidence. |
| Windows startup / UI / extension | Same Windows workflow | Passed |
| Cloud-only payload and Windows packaging | Same Windows workflow | Passed: cloud-only runtime payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and artifact upload |
| Windows Setup artifact | Artifact ID `15710355248` | 55,203,742 bytes; SHA-256 `c308ab845f940e36417fd35f93781a2cfdf688d1ecb36529b685dcd9d9790d90`; unsigned |
| Android unit tests / lint / Debug / unsigned Release | [Workflow 47087074561](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47087074561) | Passed; Gradle `BUILD SUCCESSFUL` |
| Android API 35 emulator | Same Android workflow | Emulator booted; APK installed; `MainActivity` started successfully |
| Android Debug artifact | Artifact ID `15709406443` | 128,868,984 bytes; SHA-256 `3c7ce3fe5bf1402191e0d9abd4066ba245938c10c9dc5c257f76fd280e527659` |
| Android unsigned Release artifact | Artifact ID `15710186021` | 127,341,462 bytes; SHA-256 `dc37520c48f5c5e63c0672ed75a216e85d38cc45d39bb4aa9d9a50349905c09a` |
| Dependency / static security | Security job in Windows workflow 47087074552 | `pip-audit --strict`: no known vulnerabilities; Bandit: no issues; compileall and actionlint passed |
| Live provider interoperability | No real Anthropic/OpenAI-compatible/Gemini API credentials or live request used | NOT VERIFIED; mocked transport tests only |
| Native Gemini tool continuation | Provider-native thought signatures are not preserved in current generic conversation state | DEFERRED |
| Production signing | Authenticode and Android signing secrets are not configured | BLOCKED; all generated artifacts above are unsigned |

The exact-head results above are hosted CI evidence, not a physical-device certificate, live provider interoperability test, independent security review, or production-readiness approval.


## Exact PR-head verification — 2026-12-03 — `b92350b02ad0271ab0fc11a8ddbe2b5a6099fb67`

| Platform / check | Exact evidence | Result |
| --- | --- | --- |
| Windows Python suite | [Workflow 47088736974](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47088736974), job `Build Windows v6.0.0` | **1,290 passed, 3 skipped, 0 failed** in 270.59 seconds |
| Windows startup / UI / extension | Same workflow | Passed |
| Windows packaging | Same workflow: cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and upload | Passed |
| Windows Setup artifact | Artifact `15709053680` | 55,194,435 bytes; uploaded ZIP SHA-256 `8cc0cf9dcb14b85e7ba8e0a46e694ff6ce50ccc1e79ab5aaa2d868926389b071`; unsigned |
| Android unit tests / lint / builds | [Workflow 47088736930](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47088736930) | Gradle BUILD SUCCESSFUL; Debug and unsigned Release builds passed |
| Android API 35 emulator | Same Android workflow | Emulator booted; APK installed; MainActivity started successfully |
| Android Debug artifact | Artifact `15710415888` | 128,868,986 bytes; uploaded artifact SHA-256 `3289b907d36a418927da18d3d3763740f3eed102a4e33a4d941b22281c4e1fd1` |
| Android unsigned Release artifact | Artifact `15708853427` | 127,341,462 bytes; uploaded artifact SHA-256 `31f711b7d1350a392cd2c98876744725f2edf42b861ca1a2b271e36d50213cd7` |
| Dependency/static security | Security job in Windows workflow | `pip-audit --strict`: no known vulnerabilities; Bandit: no issues; compileall and actionlint passed |
| Physical devices / live providers / independent review | Not exercised by these workflows | OPEN / BLOCKED |
| Production signing | Signing credentials not configured | BLOCKED; artifacts above are unsigned |

These are hosted CI results for the exact PR head. They are not local tests, a physical-device certificate, live provider interoperability, independent sandbox/security review or production-readiness approval.


## Latest exact PR-head hosted verification — 2026-12-03 — `3f4f02d87e96c3679f2544deef2bcef4fdb2ed37`

| Platform / check | Exact evidence | Result |
| --- | --- | --- |
| Windows workflow | [Run 47181377812](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47181377812) | Windows build/test/package, dependency/static-security and cleanup jobs all succeeded |
| Windows test suite | Same workflow | 1,290 passed, 3 skipped, 0 failed for the unchanged executable-source test suite |
| Windows Setup artifact | Artifact `15763576196` | 55,202,523 bytes; GitHub ZIP digest `sha256:62faea5f84099d00d82560262861b6966ebf2e1bacd97d6bac21e9b18413cfaa`; unsigned |
| Android workflow | [Run 47181377766](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47181377766) | Unit tests, lint, Debug/unsigned Release builds and API 35 emulator startup succeeded |
| Android Debug artifact | Artifact `15764135319` | 128,868,984 bytes; GitHub ZIP digest `sha256:6f08a7db8d3f0a062372fea1934b31b901e918f4fd4bdc6ef423c2a0c73f15fd` |
| Android unsigned Release artifact | Artifact `15764045377` | 127,341,462 bytes; GitHub ZIP digest `sha256:b4390972257330aba4f2d2a5c6e99a1fdcbaa047776e6bdea6a14d47627fe236` |
| Exact-head source delta | Compare `bf71809` to `3f4f02d` | Documentation-only; no executable source changes |
| Physical devices / live providers / independent review | Not exercised by hosted CI | OPEN / BLOCKED |
| Production signing | Authorized credentials not configured | BLOCKED; artifacts above are unsigned |

These results are hosted GitHub Actions evidence for the exact PR head. The test count refers to the unchanged executable-source suite; the current documentation-only commit did not alter test code. No local tests, physical-device certification, live provider interoperability, independent security review or production readiness is claimed.


## Exact PR-head hosted CI verification — 2026-12-03 — code and PR head `9225e3bc55836ff67c5627b03128a8673e497522`

- Windows [workflow 47189811574](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47189811574): **1,289 passed, 4 skipped, 0 failed** in 233.51 seconds. Startup self-test, UI/extension syntax, synthetic bilingual lexical probe, cloud-only payload, PyInstaller app folder, packaged EXE startup, Inno Setup, SHA-256 and artifact upload all passed. Dependency/static security job also passed: pip-audit no known vulnerabilities, Bandit no issues, compileall and actionlint passed.
- The lexical probe is synthetic: 12/12 cases passed, comprising 10/10 positive Top-1 matches and 2/2 correct abstentions. It does not prove real embedding-model or broad Arabic semantic quality.
- Windows Setup artifact `15768760660`: 55,200,204 bytes; GitHub artifact digest `sha256:6205bb9eda3c551cf8a9a31bfcdb5e39a6f9e12c7e5caba698eb3307b385b265`. Unsigned.
- Android [workflow 47189811654](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47189811654): Gradle unit tests, lint, Debug and unsigned Release builds passed; API 35 emulator installed the APK and started MainActivity successfully.
- Android Debug artifact `15768655274`: 128,868,989 bytes; GitHub artifact digest `sha256:980b55b332b61f208a1e1c1137d23c0ddbd3bec5f2c99e464cce3578e92e1ae4`.
- Android unsigned Release artifact `15766947513`: 127,341,462 bytes; GitHub artifact digest `sha256:91ba8de5cfeea7090473bc5cbb3292b7e55f465b41350bac3ae542bc2c6f6ff2`.
- Authenticode signing steps were skipped; Android Release is unsigned.
- This verifies hosted CI only. No local tests, physical-device certification, live provider interoperability, real embedding-model relevance, independent security review or production readiness is claimed.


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


## Exact-source recovery and Anthropic API compatibility fix — 2026-12-04 — source `115f4f11327653a069a0dd560e64ada521a1e579`

- Owner supplied `YourAssistantAgent-codex-cognitive-development(1).zip`; archive SHA-256: `729e1e4b6dc97ffe5d6fa82e328b090fc5816702b52210611ab0fb05d4a170fa`.
- Extracted the archive and initialized a local Git index. The resulting Git tree SHA `6999cb427ec11499cff6b2c01489a5a6eb3979d1` exactly matches the tree SHA of remote commit `115f4f11327653a069a0dd560e64ada521a1e579`. This establishes that all 468 tracked files in the supplied archive match the exact development-branch source commit; the ZIP contains no `.git` directory, so the local checkout was reconstructed from the verified source tree.
- Fixed the Anthropic Messages API compatibility blocker: `_AnthropicProvider.post()` no longer forwards the shared runtime's `temperature` field. The adapter continues to construct an allow-listed Anthropic body and never forwards `temperature`, `top_p`, or `top_k`, which are removed in API version `2026-10-21`.
- Added `test_anthropic_adapter_omits_removed_sampling_parameters`, which supplies all three removed fields to the internal payload and asserts none reaches the outgoing Anthropic request. Strengthened the normal native tool-loop test to assert the same for both turns.
- Local verification (Linux x86_64, Python 3.13.5): provider/settings regression group **27 passed**; startup self-test passed; synthetic bilingual lexical probe **12/12**; `py_compile` and `git diff --check` passed. The full local pytest suite did not complete within the 300-second execution limit in this container; this is not recorded as a test failure or a passing full-suite result.
- Before this fix, exact-head hosted CI for source `115f4f1` passed: Windows **1,290 passed, 3 skipped**; dependency/static security checks passed (pip-audit no known vulnerabilities, Bandit no issues, compileall/actionlint); Android unit tests, lint, Debug/unsigned Release builds and API 35 emulator startup passed. Artifacts: Windows `15770076758`, SHA-256 `1b044323b5bc123f9902dae7b85bf683a294170422761ceb757b0401c33f0b61`; Android Debug `15769356603`, SHA-256 `af4d0d26666fa0a775af49f2990b4c6d29155587c67f3a3d416602f312afa605`; Android unsigned Release `15769196835`, SHA-256 `4e9c1c2f4aaef05ffd71889487ce7078de53a81ebd47c8c162038e2d8e67e621`.
- The fix is local and not yet published in this checkpoint. Exact-head Windows/security and Android CI must run on the new commit before merge. Live Anthropic interoperability remains unverified without an authorized live API test.
- `main` remains `0bbcd6798cc9ebed33aff43eca5e25d8d9ed5358`; do not merge until the corrected exact-head workflows pass and the remaining acceptance gates are addressed. V3.0 remains PARTIAL / NOT 100% ACCEPTED.

## Software Factory F0–F2 local candidate — 2026-12-04 — base 8fcbeae

| Check | Scope | Result |
| --- | --- | --- |
| Factory + provider/settings regression group | F0 contract/hardening, source archive, F1 generator, F2 dependency lock/cache/SBOM, provider and settings tests | **124 passed** in 20.42 s |
| Application startup | python launcher.py --self-test | Passed |
| Python compilation | compileall and factory py_compile | Passed |
| Browser extension syntax | Node syntax checks for background.js and options.js | Passed |
| Full Python suite | Not completed in this candidate | INCOMPLETE / NOT CLAIMED |
| Bandit / pip-audit | Not installed in local environment | NOT RUN LOCALLY |
| Android Gradle / exact-head CI | Candidate must be published first | PENDING |

The default build backend is unavailable. No network/dependency acquisition, package extraction/installation, generated-code execution, physical-device acceptance, independent sandbox review or production signing is claimed.


## Exact PR #6 head CI — 2026-12-04 — `eb51cd3ec5a7b571431426cca354fbaa565d8f4b`

- Windows [workflow 47283035432](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47283035432): **1,346 passed, 3 skipped, 0 failed** in 247.35 seconds. App startup self-test, UI/extension syntax, lexical-memory probe, packaged EXE startup, Inno Setup, SHA-256 and artifact upload succeeded.
- Windows dependency/static-security job: pip-audit reported no known vulnerabilities; Bandit reported no issues at the configured `-lll -iii` threshold; Python compileall and actionlint passed.
- Windows Setup artifact `15815889369`: 55,205,223 bytes; GitHub artifact archive digest `sha256:3d8c3d8989ad67499385cacc050a01ab000594631aeaf0c562b60698e96ace5`. Authenticode signing was skipped.
- Android [workflow 47283035411](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47283035411): Gradle unit tests, lint, Debug and unsigned Release builds, plus API 35 emulator startup/MainActivity smoke test succeeded.
- Android Debug artifact `15815484770`: 128,868,983 bytes; GitHub artifact archive digest `sha256:038486c63d6bb07b8125a94cd88de14210c4d156a02e501f210fda08515c5626`.
- Android unsigned Release artifact `15816741167`: 127,341,462 bytes; GitHub artifact archive digest `sha256:4b429c968abd440bb2816dde7abde7b57e908c114122838ac2e17fa6f2b0e499`.
- These are exact-head hosted CI results for `eb51cd3`. They are not evidence for later commits, physical-device certification, production signing, live provider interoperability or overall V3.0 acceptance.

## F2.1 signed catalog verifier — local focused evidence and pending integration

- Added an offline Ed25519 signed-catalog verifier with strict duplicate-key JSON parsing, canonical-payload signature verification, explicit caller-supplied trust keys, revoked-key rejection, required anti-rollback sequence floor, bounded expiry, fresh advisory metadata, canonical PyPI source URLs, exact versions/SHA-256, SPDX-expression syntax checks and PEP 503 package-name normalization.
- Added fail-closed integration to the dependency release gate and optional signed metadata enrichment for SPDX 2.3 output. Affected/unknown advisory findings remain visible and block release.
- Focused standalone verifier and license-policy suite: **20 passed** on Python 3.13.5 in an isolated local harness; module compileall passed. Local cryptography runtime was 46.0.4, not the repository's pinned CI environment. Bandit is not installed in this local harness.
- Four integration regression tests were added for the real manifest/lock/gate/SBOM path. They have **not yet run** locally; the staging candidate must pass exact-head Windows/security and Android CI before it is merged into the development branch.
- No production catalog publisher, authoritative live metadata feed, protected signing key, durable sequence store, or key-rotation/revocation service is included. A signature authenticates the configured publisher only; it does not establish that publisher data is complete or correct.
- Staging work is isolated on `codex/f2.1-trusted-catalog-staging`; `codex/cognitive-development` and `main` are not changed by this staging work.


## F2.1 pre-policy integration candidate — exact head `c4da6e5eb27da41a2051cb0eb688c414a6ddbd1e`

- Windows [run 47289218512](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47289218512): **1,368 passed, 3 skipped, 0 failed** in 268.49 seconds. EXE startup, installer build and artifact upload succeeded.
- Security job in the same run: pip-audit reported no known vulnerabilities; Bandit reported no issues at `-lll -iii`; compileall and actionlint passed.
- Windows Setup artifact `15819943490`: 55,197,412 bytes; archive digest `sha256:756229b5130660fa20b52b23d758d27e017e6e608c888728dac8ecbe4296b61c`. Authenticode signing was skipped.
- Android [run 47289218586](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47289218586): Gradle build/tests/lint succeeded and MainActivity started on API 35 emulator.
- Android Debug artifact `15819016526`: 128,868,990 bytes; archive digest `sha256:b92dcdc717573d308a0fd665cfc17b71a14b2c91dfc30dd4cd0d3a6908991592`. Release APK was not built on this temporary staging head.
- **Important:** these hosted results belong to `c4da6e5`, before the subsequent explicit LicensePolicy hardening. They are not evidence for the current staging head. The current candidate has 20 focused standalone tests passing locally; its four integrated regression tests and full Windows/security/Android workflows must pass again on its exact SHA before merge.


## Integrated F2.1 development-branch head — 2026-12-04 — `01468df836b7bcd37d2f5086487a5df823d3e85b`

- PR #7 was squash-merged into `codex/cognitive-development`; this is the exact tested development-branch head. PR #6 remains Draft.
- Windows [run 47291797495](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47291797495): **1,370 passed, 3 skipped, 0 failed** in 247.81 seconds. App-folder build, packaged EXE startup, Inno Setup installer and artifact upload succeeded.
- Windows security job in the same run: pip-audit reported no known vulnerabilities; Bandit reported no findings at `-lll -iii`; Python compileall and actionlint passed.
- Windows Setup artifact `15821011343`: 55,200,541 bytes; GitHub artifact archive digest `sha256:bb7867e99454cfab05a90231e1c5885036b02553ffd02ae7f1074912eaadcafc`. Both optional Authenticode signing steps were skipped.
- Android [run 47291795302](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47291795302): Gradle unit tests, lint, Debug and Release APK builds succeeded; MainActivity started successfully on the API 35 emulator.
- Android Debug artifact `15819074600`: 128,868,986 bytes; archive digest `sha256:4ae9e9c156e0cc90e1ca69d2d38b749ccc96bdf810d29021674490276fafd6a3`.
- Android unsigned Release artifact `15819159346`: 127,341,462 bytes; archive digest `sha256:20f3403f00d739fb0e92952000235e6757c3be40c91d32bdb43997473383ee8e`. Android signing-key restore and signed-release upload were skipped; the Release APK is unsigned.
- The exact tested head is `01468df`. Later documentation-only commits do not change this code evidence. No physical-device certification, production signing, authoritative live catalog feed or overall V3.0 acceptance is claimed.


## Strict SPDX parser follow-up — current candidate pending CI

- Replaced the grammar-only SPDX parser with pinned `license-expression==30.4.4` and `boolean.py==5.0`.
- Strict parsing validates SPDX identifiers against the bundled SPDX License List 3.26, canonicalizes aliases and includes WITH exception identifiers in the allowlist check.
- Unknown identifiers, malformed expressions and custom LicenseRef/DocumentRef expressions are rejected by catalog schema v1.
- PyPI reports no provenance attestation for these two parser distributions. Exact versions are pinned; the next pip-audit run is required. This is recorded as a supply-chain caveat, not as verified provenance.
- The prior green results for `01468df` predate this dependency/parser change and must not be reused. The new exact-head Windows/security and Android CI is pending.

## احترام مهلة إعادة المحاولة للمزوّد

نجح 29 اختبارًا موجّهًا باستخدام `pytest -q tests/test_completion_provider_routing.py tests/test_local_model_provider.py tests/test_runtime.py tests/test_groq_cloud_v230.py` بملف مستخدم مؤقت. شملت الاختبارات مهلة رقمية وتاريخ HTTP، وتحقق الاختبار من إرسال طلب واحد فقط إذا تجاوزت مهلة المزوّد حد الانتظار التلقائي. لا طلبات API مدفوعة في هذا الفحص. البناء المستضاف والقبول على الأجهزة يعتمدان على فحوص منفصلة.

## الحساب المحلي من محادثة الهاتف

نجح 16 اختبارًا موجّهًا عبر `pytest -q tests/test_local_calculator.py tests/test_remote_service.py -k 'calculator or arithmetic'`. تغطي الاختبارات الأرقام العربية والفارسية، الحساب العشري، الطلبات غير الصالحة والحفاظ على الموافقة المعلقة. يتحقق اختبار التكامل من تجاوز مسار النموذج. يدعم الأمر العمليات الأربع والأقواس بدقة عشرية تصل إلى 34 رقمًا معنويًا.

## فترة تهدئة المزوّد واختيار مزوّد المحادثة

تستخدم الردود المتدفقة لـGroq بيانات الاعتماد نفسها التي يستخدمها مشغّل Groq. الطلبات ذات إشعار تقدّم تحترم المزوّد المختار أيضًا. إذا طلب المزوّد مهلة أطول من حد المحاولة التلقائية، يحتفظ المشغّل بها في الذاكرة ويمنع الطلبات اللاحقة خلال المهلة. اختبارات المحاكاة تغطي انتقال التهدئة بين المسارين العادي والمتدفق، واستئناف الطلب عند انقضائها، وتمنع الاتصال بـGroq عند اختيار مزوّد آخر.

### حفظ المهلات القصيرة

تُحفظ مهلة `Retry-After` الإيجابية للأخطاء المؤقتة داخل المشغّل حتى عند تعطيل إعادة المحاولة التلقائية. نجح 75 اختبارًا موجّهًا في `test_completion_provider_routing` و`test_model_tool_contract` و`test_groq_failure_diagnostics` و`test_local_model_provider`. اختُبرت مهلة 3 ثوانٍ و60 ثانية بساعة محاكاة، دون اتصال مدفوع.

## سؤال محلي صريح من الهاتف

`/local السؤال` يستخدم خادم إكمال محليًا على Windows عبر `127.0.0.1`. أدخل اسم النموذج والمنفذ في إعدادات الذكاء الاصطناعي، ضمن قسم «المحادثة المحلية». إذا تركت الحقول فارغة، يستخدم التطبيق متغيري البيئة `YAA_LOCAL_CHAT_MODEL` و`YAA_LOCAL_PORT` عند توفرهما. المنفذ الافتراضي هو 8080. لا يُستدعى أي مزوّد آخر لهذه العملية، ولا تُرسل بيانات المحادثة السابقة أو مخطط الأدوات. لا يُضاف السؤال ولا الرد إلى سجل SQLite بواسطة خدمة الهاتف، ويظل الرد مرئيًا في أحداث المحادثة. لا يتغيّر اختيار المزوّد المعتاد.

نجح 192 اختبارًا عبر `pytest -q --import-mode=importlib tests/test_completion_provider_routing.py tests/test_remote_service.py tests/test_local_model_provider.py tests/test_local_calculator.py` مع ملف مستخدم مؤقت. يشمل الاختبار طلب loopback محاكى، وبقاء الموافقة المعلّقة، ومسارات المزودين الحالية. لم تُختبر جودة نموذج محلي فعلي أو هاتف Windows/Android في هذه الدفعة.

### إعداد المحادثة المحلية من ويندوز

تغطي اختبارات التعديل `39f0789` الحقول المحفوظة، وتطبيقها أثناء تشغيل التطبيق، والرجوع إلى متغيرات البيئة. نجح 1389 اختبارًا محليًا وتُخطّي 12. نجح بناء مثبت ويندوز وفحوص الأمان في [Windows CI](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47379314783)، وبناء التطبيق في [Android CI](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47379314876). لم تُستخدم أجهزة فعلية في هذا الفحص.

### حماية توجيه الطلب عند تبديل المزوّد

نجح 1391 اختبارًا محليًا وتُخطّي 12 باستخدام `pytest -q --import-mode=importlib` مع ملف مستخدم مؤقت. شمل الفحص حالتي تبديل المزوّد قبل الإرسال، مع الرد العادي والمتدفّق. يستدعي الاختبار إعادة ضبط المزود إلى نموذج محلي من إشعار التقدّم ويتحقق من إيقاف الطلب. لم تُستخدم أجهزة فعلية أو خدمات مدفوعة في هذا الفحص.

### الحساب المحلي بصياغة طبيعية

نجح 170 اختبارًا في `test_local_calculator.py` و`test_remote_service.py`. تشمل الحالات «احسب لي» و«كم يساوي» و«قديش بيطلع» مع عملية رقمية، وتتحقق من تجاوز النموذج وبقاء موافقة سابقة معلّقة. الطلبات التي تحتوي على أسعار أو أسماء ملفات تصل إلى مسار المحادثة المعتاد. نُفذت الاختبارات دون طلبات API مدفوعة أو أجهزة فعلية.

اكتملت فحوص التعديل السابق `630de48` بنجاح على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47414679635) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47414679623).

### كتابة مسودة ChatGPT من الهاتف

نجح 191 اختبارًا محليًا في `test_browser_extension_worker.py` و`test_remote_service.py` و`test_remote_computer.py`، وفحص `node --check browser_extension/background.js`. تحاكي الاختبارات الخانة القابلة للتحرير وخانة النص العادية، والتحقق من التركيز قبل إدخال النص، ورفض الطلب المنتهي قبل الإدخال. لم تُجرَ تجربة على موقع ChatGPT الحي أو هاتف ولابتوب فعليين.

نجح بناء تعديل الحساب السابق `563f2a4` على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47476103913) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47476103862).

### نتيجة بث الميكروفون المباشر

نجح 94 اختبار Android باستخدام `gradlew --offline :app:testDebugUnitTest` مع JDK 17 وAndroid SDK محليين وبيئة Python لحزم الصوت. نجح 15 اختبارًا وتُخطّي 5 في `test_home_hosting.py` و`test_windows_audio_route.py`. يرفض الهاتف تأكيد اكتمال البث إذا كان رد ويندوز ناقصًا أو غير صالح. لم يُختبر مدخل صوت ChatGPT على أجهزة فعلية.

نجح بناء التعديل السابق `0cb8824` على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47479748809) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47479748811).

### فحص مخرج الصوت قبل بدء بث الميكروفون

نجحت 46 حالة وتُخطّي 5 في `test_home_hosting.py` و`test_windows_audio_route.py` و`test_relay.py`. يشمل الفحص طلب HTTPS الموثّق، ورفض الفحص عند تعطيل التحكم أو غياب المخرج، وفتح المخرج وإغلاقه دون إرسال صوت. نجح أيضًا `gradlew --offline :app:testDebugUnitTest` مع بيئة Android المحلية. اختبار نقل الملفات عبر الوسيط نجح محليًا بعد أن انتهت مهلته في بناء ويندوز السابق `47482090512`.

### فحص مخرج الصوت عبر الوسيط المشفّر

نجح 46 اختبارًا محليًا وتُخطّي 5 في `test_relay.py` و`test_home_hosting.py` و`test_windows_audio_route.py`. وفّرت محاكاة WASAPI فحص فتح المخرج وإغلاقه دون تشغيل صوت أو حجز جلسة تسجيل، وفحص رفض الطلب عند تعطيل التحكم أو غياب المخرج. نجح أيضًا `gradlew --offline :app:testDebugUnitTest`. لا تشمل هذه النتائج اختبار شبكة خارجية على أجهزة فعلية.

### حفظ مخرج المايك من إعدادات ويندوز

نجح 63 اختبارًا محليًا وتُخطّي 5 في `test_home_hosting.py` و`test_remote_settings.py` و`test_relay.py` و`test_windows_audio_route.py`. يغطي الاختبار توصيل الإعداد المحفوظ إلى الاستضافة المباشرة والوسيط، وأولوية الاسم المحفوظ، وتعطيل معاينة الوسيط عند عدم منح الإذن، وعدم إتاحة المايك عبر اتصال HTTP المحلي. لم تُستخدم أجهزة فعلية.

### اختيار الكابل وفحصه من واجهة ويندوز

نجحت 78 حالة في الاختبارات الموجّهة، ونجح 1417 اختبارًا وتُخطّي واحد في المجموعة الكاملة `pytest -q --import-mode=importlib` مع Xvfb وملف مستخدم مؤقت. اختبر Tk اختيار مخرج WASAPI فريد وفتح المخرج وإغلاقه وحفظ اختيار المستخدم. استخدم الاختبار جهاز صوت محاكى. نجح بناء الدفعة السابقة `87ecbf3` على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47483648535) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47483648609).

### فحص وصول الصوت بين طرفي الكابل

نجح 1417 اختبارًا محليًا وتُخطّي واحد في `pytest -q --import-mode=importlib` مع Xvfb. غطّت الاختبارات تمرير مدخل ومخرج صريحين من واجهة الإعدادات، والتحقق من نمط الإشارتين بالترتيب وفشل التحقق عند غياب الإشارة. أجهزة WASAPI في الفحص محاكاة، وأمر التشخيص القديم ما زال متاحًا.

### اختيار النموذج المحلي لأسئلة الرأي

نجح 190 اختبارًا محليًا في `test_remote_service.py` و`test_completion_provider_routing.py` و`test_settings_provider_choice.py`. تحقّق الاختبار من إجابة سؤال رأي محليًا، ومن عدم الاتصال بالمزوّد المعتاد أو بدء مهمة إذا تعطل النموذج المحلي، ومن الحفاظ على الموافقة المعلقة وعدم كتابة المحادثة في السجل. لم تُستخدم خدمات مدفوعة أو أجهزة فعلية.

### فحص النموذج المحلي من محادثة الهاتف

نجح 192 اختبارًا في `test_remote_service.py` و`test_completion_provider_routing.py` و`test_local_model_provider.py`. يرسل `/local_check` جملة اختبار ثابتة إلى النموذج المحلي فقط ويعرض حالة الرد، من دون إظهار محتوى الرد أو تمرير المحادثة أو محاولة الاتصال بمزوّد سحابي. الاختبارات آلية دون أجهزة فعلية أو خدمات مدفوعة.

### مهلة إعادة المحاولة للنموذج المحلي

نجح 215 اختبارًا في `test_completion_provider_routing.py` و`test_model_tool_contract.py` و`test_local_model_provider.py` و`test_remote_service.py`. تتحقق المحاكاة من منع الطلبات المحلية قبل انقضاء مهلة الخادم، واستئناف وصولها بعدها، واستمرار المسار المعتاد بشكل مستقل. استُخدمت ساعة وردود محاكية دون طلبات مدفوعة.

### أوامر اللغة المحلية

نجح 196 اختبارًا في `test_remote_service.py` و`test_completion_provider_routing.py` و`test_local_model_provider.py`. شملت الاختبارات مسارات التلخيص والترجمة إلى العربية والإنجليزية مع إبقاء الموافقة المعلقة. نجح بناء الدفعة السابقة `2a5e560` على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47487581305) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47487581385).

### صيغ عربية مباشرة للتلخيص والترجمة

نجح 198 اختبارًا في `test_remote_service.py` و`test_completion_provider_routing.py` و`test_settings_provider_choice.py`. تشمل المحاكاة اللهجة الأردنية والتلخيص والترجمة إلى العربية والإنجليزية. تُعالج النصوص كمادة للترجمة أو التلخيص، دون استدعاء أدوات الكمبيوتر أو مزود سحابي. نجح بناء الدفعة السابقة `f447490` على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47507639033) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47507639031).

### شفافية مسار المحادثة

نجح 198 اختبارًا في `test_remote_service.py` و`test_completion_provider_routing.py`. يتحقق اختبار التكامل من أن `/route` لا يستدعي النموذج ولا يغير الموافقة المعلقة ولا يعرض مسار محادثة أخرى. نجح بناء `292282e` السابق على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47521994872) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47521994755).

### النسب المئوية وإعادة الصياغة

نجح 222 اختبارًا في `test_remote_service.py` و`test_completion_provider_routing.py` و`test_local_calculator.py` و`test_settings_provider_choice.py`. غطّت الاختبارات علامة النسبة العربية والإنجليزية، والنسب العشرية، وإعادة صياغة نص يحمل صيغة أمر مع بقاء الموافقة المعلّقة وعدم استدعاء أدوات أو مزود سحابي.

### استرجاع قائمة المهام والذاكرة العرضية

نجح 212 اختبارًا في `test_remote_service.py` و`test_workflow_graph.py`. تحققت المحاكاة بعد إعادة فتح قاعدة البيانات من ترتيب الإجراءات غير المحسومة، وعرض أحدث سجل متابعة دون تكرار السجل الأصلي، وتصفية التجارب، ومنع وصول الجلسة الخاصة أو المختلفة للبيانات. لم تُستخدم أجهزة فعلية.

نجح أيضًا `gradlew --offline :app:testDebugUnitTest` باستخدام JDK 17 وAndroid SDK المحليين، وشمل تجميع واجهة أندرويد المحدّثة.

### قراءة سجل المهام خارج الطابور

نجح 1436 اختبارًا وتُخطّي واحد في `pytest -q --import-mode=importlib` مع Xvfb وملف مستخدم مؤقت، ونجح `gradlew --offline :app:testDebugUnitTest`. يختبر التكامل وصول القائمة عبر الوسيط بينما عامل المحادثة محجوب، ورفض تحديد جلسة من الرابط، والتحقق من مفتاح الاقتران على HTTPS. نجح بناء الدفعة السابقة `7e23564` على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47538498284) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47538498272).

### فتح سجل المهمة من قائمة أندرويد

نجح 209 اختبارات وتُخطّي 6 في `test_remote_service.py` و`test_relay.py` و`test_home_hosting.py`، ونجح `gradlew --offline :app:testDebugUnitTest`. تغطي الاختبارات فتح سجل المتابعة، ورفض السجلات خارج المحادثة، وقراءة التفاصيل عبر الوسيط أثناء انشغال عامل الأوامر. نجح بناء الدفعة السابقة `db90b4a` على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47546836189) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47546836192).

### لقطة متسقة لتفاصيل المهمة

نجح 246 اختبارًا في `test_remote_service.py` و`test_relay.py` و`test_workflow_graph.py`، ونجح `gradlew --offline :app:testDebugUnitTest`. يغطي الاختبار إعادة فتح سجل مهمة من 12 خطوة على قاعدة عادية وقاعدة مشفّرة، وإبراز الخطوة الثانية غير المحسومة رغم خروجها من قائمة آخر ثماني خطوات، ومنع القراءة عبر محادثة أخرى أو خاصة.

### التنقل في سجل المهام الطويل

نجح 246 اختبارًا في `test_remote_service.py` و`test_relay.py` و`test_workflow_graph.py`، ونجح `gradlew --offline :app:testDebugUnitTest`. تتحقق الاختبارات من الصفحات دون تكرار على قاعدة عادية ومشفّرة، ومن تمرير طلب الصفحات عبر الوسيط. نجح بناء الدفعة السابقة `6ff825c` على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47568224986) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47568225094).

### ربط سجل الاسترجاع بطلب المعاينة

نجح 246 اختبارًا في `test_remote_service.py` و`test_relay.py` و`test_workflow_graph.py`، ونجحت اختبارات Android عبر `gradlew --offline :app:testDebugUnitTest`. يغطي الفحص إظهار خيار المعاينة لسجل حصر غير مكتمل وإخفاءه للحالات النشطة وذات المتابعة والكتابة غير المحسومة. نجح بناء الدفعة السابقة `a71b265` على [ويندوز](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47613618074) و[أندرويد](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47613618084).


## 2026-12-06 — exact-head hosted CI for `95e1080`

Development source: [`95e1080d1387f3a1f2307649b1a73788d6ffaff5`](https://github.com/maenish-ai/YourAssistantAgent/commit/95e1080d1387f3a1f2307649b1a73788d6ffaff5) on `codex/cognitive-development`.

### Windows and security

- [Workflow 47614695366](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695366): **1,436 passed, 3 skipped, 0 failed**.
- Startup/application checks, Python tests and Windows packaging succeeded.
- `pip-audit`: no known vulnerabilities; Bandit: no findings at configured thresholds; `compileall` and `actionlint` passed.
- Windows Setup artifact [15973131518](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695366/artifacts/15973131518): 55,228,655 bytes; GitHub artifact digest `sha256:bf4478615705b34fd01855c4a52958535ec0108ec0cb3016058d809dbbd1fd78`.

### Android

- [Workflow 47614695333](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695333): Gradle unit tests, lint, Debug and unsigned Release builds passed; API 35 emulator installed the app and started `MainActivity`.
- Android unsigned Release artifact [15973395198](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695333/artifacts/15973395198): 127,338,762 bytes; digest `sha256:3e4d914e361bb808b71f07920e11cdc37437abbd5cf0c1c287603aba5d993de3`.
- Android Debug artifact [15973245845](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47614695333/artifacts/15973245845): 128,870,877 bytes; digest `sha256:c5e781da9c303857d06a07dabc8bdce23bb06f5489b011e04f2674ec3108cc65`.

These results are for the exact SHA above and are hosted CI evidence. Release artifacts are unsigned. Emulator startup is not physical-device acceptance. No local test execution, live-provider acceptance, independent security review or production-readiness claim is made by this record.


### Documentation-only continuity commit — `d4f0c20`

Commit [`d4f0c201c39fae69e8f9a6474dd30573b998af3f`](https://github.com/maenish-ai/YourAssistantAgent/commit/d4f0c201c39fae69e8f9a6474dd30573b998af3f) changes documentation only; the runtime/test source remains the code-bearing parent `95e1080d1387f3a1f2307649b1a73788d6ffaff5`. The completed run IDs and artifact digests above therefore describe the code-bearing parent. Fresh PR workflows for the documentation-only head were `47617814127` (Windows/security) and `47617814120` (Android), both in progress at the time of this note; check their final status separately.


### Continuity documentation commits

The commits `d4f0c201c39fae69e8f9a6474dd30573b998af3f` and `a9bae8839e8c2646365a298a62e83c23df6a7f6a` changed documentation only. The runtime/test source remains at code-bearing commit `95e1080d1387f3a1f2307649b1a73788d6ffaff5`. The completed test evidence above applies to that code-bearing source. Re-query Windows/security and Android PR workflows for the live branch head after the most recent docs-only commit; do not infer green status from the parent commit.


## 2026-12-06 — master prompt documentation consolidation

This commit consolidates the master prompt, workspace bootstrap and handoff rules only. It changes no application source or test code. The last verified code-bearing/tested source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`. Before this documentation batch, PR #8 head was `99fb4eb0ae29dda549932c2d5fff3132999c0293`, with Windows/security workflow `47617946007` and Android workflow `47617946017` in progress. Do not claim the new head is green until its exact-head Windows/security and Android workflows complete successfully.


### 2026-12-06 — master prompt cleanup and exact-head CI

The canonical master-prompt consolidation and formatting cleanup are documentation-only; no application or test source changed. Pre-cleanup PR head: `975a9ebff99e592f477267807edd8bd0a59da686`. Its Windows/security run `47618570758` and Android run `47618570727` were in progress. The last verified code-bearing/tested source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`. Verify the new exact-head workflows before describing the current PR head as green.


## 2026-12-06 — milestone-to-main publication policy (documentation only)

This change records the owner's standing instruction to integrate each independently accepted major milestone through a reviewed PR to `main`, without waiting for final project completion. A milestone may merge only after exact-head tests/CI, acceptance criteria, required reviews and branch-protection checks pass. Post-merge `main` build/smoke checks and the merge SHA must be recorded. This policy update itself changes documentation only; no application or test source was changed. The pre-update PR head was `b85f8ae6872a2977593be6c1d6b8f46f3bca32af`; Windows/security run `47618696476` and Android run `47618696439` were in progress. Verify the new exact-head runs after this commit.


### 2026-12-06 — milestone publication approval boundary clarification

Documentation-only clarification to avoid ambiguity between the owner's standing authorization for normal GitHub milestone PR merges and the separate approval required for public product releases/deployments or other sensitive external actions. Previous head `b85f8ae`: Windows/security `47618696476` and Android `47618696439` succeeded. Pre-clarification head `265f02f`: Windows/security `47619305686` and Android `47619305715` were in progress. New exact-head runs must be checked after this update.


## 2026-12-06 — exact-head PR #8 hosted CI: `ee8eb7e65d5cccebe06d6a2896c873aae528df40`

The following runs completed successfully on the exact PR/development head shown above. They supersede earlier notes that these workflows were still in progress.

### Windows and security

- [Workflow 47619391505](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47619391505): **1,437 passed, 2 skipped, 0 failed**.
- Dependency/static-security job succeeded, including `pip-audit --strict`, Bandit at the configured thresholds, Python `compileall` and `actionlint`.
- Windows app startup self-test, current Python test suite, packaged EXE startup, Inno Setup installer and SHA-256 sidecar generation succeeded.
- Authenticode signing was skipped; the installer is not a signed production release.
- Windows Setup artifact [15975380835](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47619391505/artifacts/15975380835): 55,228,713 bytes; GitHub artifact digest `sha256:ab6300d9c237fdb4176bfc76530a12ef91843caec78b444ceb95ef9b2dc89256`.

### Android

- [Workflow 47619391466](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47619391466): Gradle unit tests, lint, Debug and unsigned Release builds succeeded; API 35 emulator installed and started the application.
- Android release signing and signed release upload were skipped because no release key was configured.
- Android unsigned Release artifact [15974732189](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47619391466/artifacts/15974732189): 127,338,762 bytes; GitHub artifact digest `sha256:4c4ec765c33f10240e5d0ceb1433c7591f17564045aaa3af846317b28ae24133`.
- Android Debug artifact [15974619019](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47619391466/artifacts/15974619019): 128,870,878 bytes; GitHub artifact digest `sha256:e867f90c101cbe6b011ff83f2f5ca60d905c67835119f96bcb8b5eb54b1c01a6`.

### Scope and limitations

- Both runs identify `ee8eb7e65d5cccebe06d6a2896c873aae528df40` on `codex/cognitive-development`; evidence is exact-head hosted CI, not evidence transferred from an older SHA.
- Emulator startup is not physical Android acceptance. No physical-device, live-provider, production-signing or independent security-review claim is made.
- The current PR #8 code diff was reviewed; no obvious blocking issue was found by static review. PR #8 remains Draft pending its documented acceptance, including owner physical-device checks.
- The latest code-bearing source is `95e1080d1387f3a1f2307649b1a73788d6ffaff5`; the exact head above is documentation-only relative to that source.


## 2026-12-06 — exact-head hosted CI for `4c0bc9fe2d9b1a27b1ecf418785e74c675d7fece`

Development branch: `codex/cognitive-development`. This was a documentation-only head; the last code-bearing source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`.

### Windows and security

- [Workflow 47624651731](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47624651731): **1,435 passed, 4 skipped, 0 failed**.
- Source startup self-test, text-only UI/extension syntax, Python suite, bilingual lexical-memory acceptance probe and cloud-only runtime payload check passed.
- Windows app-folder build, packaged EXE startup, Inno Setup installer and SHA-256 generation passed.
- Security job: `pip-audit` reported no known vulnerabilities; Bandit reported no issues at configured thresholds; `compileall` and `actionlint` passed.
- Windows Setup artifact [15977286638](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47624651731/artifacts/15977286638): 55,232,608 bytes; digest `sha256:2bcda83322ebde0125a12afd20da2e91a145e9fd4c10f5157c114d5dd452206f`.

### Android

- [Workflow 47624651743](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47624651743): Gradle `:app:testDebugUnitTest`, `:app:lintDebug`, `:app:assembleDebug` and `:app:assembleRelease` passed.
- API 35 emulator installed and launched `ai.maenish.yourassistant/.MainActivity`.
- Android Debug artifact [15977032991](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47624651743/artifacts/15977032991): 128,870,877 bytes; digest `sha256:42f6d69cd72c90421b8e10fd4e16c149a7f4528c6f67b40da579264eedb5594a`.
- Android unsigned Release artifact [15976958577](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47624651743/artifacts/15976958577): 127,338,762 bytes; digest `sha256:7d0988e1eb8b075ab411e5b12fd95358c0c1505ab40b2d5f145c91e3590f8cb6`.

### Evidence limits

- Both workflows completed successfully on the exact SHA `4c0bc9fe2d9b1a27b1ecf418785e74c675d7fece`; no evidence was transferred from a different head.
- The Windows artifact is unsigned; the Android Release artifact is unsigned because no release key was configured.
- API 35 emulator startup does not equal physical-device acceptance. No local Windows/Android execution, live-provider acceptance or independent security review is claimed.
- GitHub Actions artifacts expire 2027-01-05.


## 2026-12-06 — exact-head hosted CI for `244bf441dc6bde7c1be9f54bedafd75d78fde682`

This documentation-only development head completed both hosted workflows successfully. The latest code-bearing source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`.

### Windows and security

- [Windows/security workflow 47626673142](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47626673142): **1,436 passed, 3 skipped, 0 failed**.
- `pip-audit` reported no known vulnerabilities; Bandit reported no issues at configured thresholds; Python `compileall` and `actionlint` passed.
- Application startup checks, app-folder packaging, packaged EXE startup, Inno Setup installer and SHA-256 generation passed.
- Authenticode signing of the application and Setup EXE was skipped; do not describe the Windows artifact as production-signed.
- Windows Setup artifact [15978282215](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47626673142/artifacts/15978282215): 55,233,151 bytes; GitHub digest `sha256:5ea0302f6918a6d20bb6b3b42626b87f6b6657e7524187013944d2c4a85a5fb3`.

### Android

- [Android workflow 47626673174](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47626673174): Gradle `:app:testDebugUnitTest`, `:app:lintDebug`, `:app:assembleDebug`, `:app:assembleRelease` and API 35 emulator startup of `MainActivity` passed.
- Android release signing and signed release upload were skipped because no release key was configured.
- Android Debug artifact [15977672485](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47626673174/artifacts/15977672485): 128,870,879 bytes; digest `sha256:6df388457df03fd252eb6caae3ed837ca078322674167d31a649fc9045ee2cae`.
- Android unsigned Release artifact [15977851998](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47626673174/artifacts/15977851998): 127,338,762 bytes; digest `sha256:ab181ec8a8241f92b4673ea86bcf866ca713e9f00c18bc9b34c4f34e47a93713`.

### Evidence limits

- Both workflows ran and completed successfully on exact development head `244bf441dc6bde7c1be9f54bedafd75d78fde682`.
- These are hosted CI and emulator results, not local Windows execution, physical-device acceptance, live-provider validation, production signing or independent security review.
- The artifacts expire 2027-01-05.


## 2026-12-06 — exact-head hosted CI for `36502651588c7458168c746a43b50824b928d93e`

This documentation-only head completed all Windows/security and Android hosted workflows successfully. The latest code-bearing source remains `95e1080d1387f3a1f2307649b1a73788d6ffaff5`.

### Windows and security

- [Workflow 47628369982](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47628369982): **1,436 passed, 3 skipped, 0 failed**.
- `pip-audit` reported no known vulnerabilities; Bandit reported no issues at configured thresholds; `compileall` and `actionlint` passed.
- Source startup checks, lexical-memory acceptance probe, cloud-only runtime payload check, app-folder build, packaged EXE startup, Inno Setup installer and SHA-256 generation passed.
- Authenticode signing of the application EXE and Setup EXE was skipped; this is not a production-signed release.
- Windows Setup artifact [15978976977](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47628369982/artifacts/15978976977): 55,231,599 bytes; GitHub digest `sha256:c2dbdba92c9fe8e6bfa5e06665fa600c443b8895b1605b66b6990e06b434cf52`.

### Android

- [Workflow 47628369981](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47628369981): Gradle `:app:testDebugUnitTest`, `:app:lintDebug`, `:app:assembleDebug`, `:app:assembleRelease` and API 35 emulator startup passed.
- Android release signing and signed release upload were skipped because no release key was configured.
- Android Debug artifact [15978369560](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47628369981/artifacts/15978369560): 128,870,876 bytes; digest `sha256:07fd18b565c369d3b1fdc38cf54fee392a6c515274c59ac337bc0bb497596ddc`.
- Android unsigned Release artifact [15979141058](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47628369981/artifacts/15979141058): 127,338,762 bytes; digest `sha256:f0c2174a5702d472c39268670c51739be43d0b21d2b221b7d174d09bf3945480`.

### Evidence limits

- All jobs completed successfully on exact development head `36502651588c7458168c746a43b50824b928d93e`.
- These are hosted CI and emulator results, not local Windows execution, physical-device acceptance, live-provider validation, production signing or independent security review.
- Artifacts expire 2027-01-05.



## 2026-12-06 — latest live head `9d8761b87fe44907d2699d2e8b90350acf7419ac`
- Android [47652674785](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47652674785): success; Gradle tests/lint, Debug/Release builds and API 35 emulator startup passed. Release signing/upload skipped (no configured key).
- Windows [47652674670](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47652674670): failed at `tests/test_packaging_branding_v143.py::test_android_and_windows_have_separate_nonduplicated_workflows`; **1,436 passed, 1 failed, 2 skipped**. The test hard-codes exactly two workflow files and fails because the new legitimate `bootstrap-development-checkout.yml` is present. Packaging/installer steps were skipped after the test failure; no Windows installer artifact is claimed for this head.
- Windows dependency/static-security job passed. The platform workflow-list test must be relaxed to require both platform workflows and validate their separation without rejecting the bootstrap workflow.


## 2026-12-06 — workflow inventory regression fixed; exact-head CI green


- Code-bearing head: `b4e35a657fde6a890391ec2df9a02639b75e8fc9` on `codex/cognitive-development`. The only non-document change since the restored source snapshot `9d8761b87fe44907d2699d2e8b90350acf7419ac` is `tests/test_packaging_branding_v143.py`.
- Fixed the brittle inventory assertion: require `build-android.yml` and `build-windows.yml`, read those workflows by name, and permit independent workflows such as `bootstrap-development-checkout.yml`. No workflow was removed.
- Local focused packaging/branding tests: 4 passed. Local factory suite: 126 passed. Full local Linux suite: 1,426 passed, 13 skipped, 1 third-party pytest deprecation warning. `launcher.py --self-test`, both browser-extension Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows run `47665155873` (run 533): success. Python suite: 1,437 passed, 2 skipped. Dependency audit: `pip-audit --strict` reported no known vulnerabilities; Bandit reported no issues. Startup self-test, cloud-only payload check, packaged EXE startup check, installer build and SHA-256 generation all passed.
- Windows artifact `15994393800` (`YourAssistantAgent-Windows-Setup-v6.0.0`): 55,224,421 bytes; uploaded archive SHA-256 `2f9e0ff95861b51eb8b8b93adc7e7623470f199e3a99af1c0458e551d0f01363`. Downloaded and re-hashed the archive; digest matched. Inner installer EXE SHA-256 `373aca9210d0c095d0155e032bbb6a4909e996591712307614e9293dfc811baf` matched its sidecar. Authenticode signing was skipped; this is not a signed production release.
- Exact-head Android run `47665155869` (run 456): success. Gradle tests, lint, build and Android 35 emulator startup smoke test passed. Debug artifact `15994148716` archive SHA-256 `c874239061295e85a7426488fa7cfde200e26450336140996eb786b69f8b8d8c`; unsigned release artifact `15994651097` archive SHA-256 `19fe0395e3da450b38341e81362eb2cfae11dc8af96995e7ffd58399e3cf5e8c`. Both downloaded archives matched GitHub artifact digests and both APK ZIPs passed integrity checks.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; PR #8 remains Draft. No merge or production release was performed. Physical-device acceptance and signing remain open.
- Next: continue F2.1 with artifact-specific PyPI metadata, authoritative PyPI/OSV ingestion and an independently protected anti-rollback/equivocation anchor; then F3 OS isolation and remaining platform acceptance. Keep dependency acquisition and execution disabled until F2.1 and F3 are independently accepted.


## 2026-12-06 — PyPI/OSV parser local evidence; hosted CI pending


- Code-bearing branch head: `937891687e6b08046ad65e0b15a3e864ec5814c9` (PR #8 remains Draft). Added `src/yaa_lite/factory/catalog_sources.py`, public SPDX expression normalization, factory exports, and 22 parser/collector tests.
- PyPI parser: strict bounded JSON, duplicate-key rejection, exact files.pythonhosted.org HTTPS URL validation, per-artifact file and Core Metadata SHA-256, Core Metadata 2.4–2.6, exact normalized Name/Version, mandatory SPDX License-Expression, and duplicate filename/URL/digest rejection. Legacy project-level License is not used.
- Lock matching now has a pure helper that resolves exact normalized name/version/SHA-256 to one artifact and rejects yanked artifacts.
- OSV querybatch collector validates result counts and advisory IDs, follows per-query page tokens with a 32-page cap, records response hashes, and fails closed on incomplete pagination. Reconciliation reports clear only when both complete sources are empty; mismatches or incomplete evidence remain unknown.
- The parser performs no network I/O, archive download, installation, or code execution. HTTP/TLS/redirect allowlisting, source retrieval timestamps, OSV alias-detail reconciliation, signed schema v2, publisher key custody, and an independently protected anti-rollback anchor are not implemented yet.
- Local validation: 22 new tests passed; all factory tests: 148 passed; full Linux suite: 1,448 passed, 13 skipped, 1 third-party pytest warning. `launcher.py --self-test`, browser-extension Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows and Android CI for `937891687e6b08046ad65e0b15a3e864ec5814c9` was triggered and is pending/in progress at this checkpoint. Do not claim hosted CI success until both workflows complete.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; no merge or release. Keep dependency acquisition and execution disabled until the signed artifact-level catalog, anti-rollback/equivocation protection and F3 OS isolation are implemented and accepted.


## 2026-12-06 — exact-head PyPI/OSV parser validation


- Code-bearing head: `c8d1c5a635219c9de44ba7090558c16e9cd31824`. `catalog_sources.py` adds bounded, strict PyPI release parsing with artifact-specific Core Metadata sidecar hash verification and SPDX License-Expression checks; exact lock name/version/SHA-256 matching rejects yanked artifacts. OSV querybatch parsing follows per-query pagination, hashes source responses, and leaves incomplete or disagreeing source evidence unknown.
- The source parser remains deliberately offline: no HTTP client, archive download, package installation or execution. Publisher timestamps/provenance envelope, redirect-safe transport, OSV alias-detail reconciliation, signed schema v2, protected signing-key custody and independent anti-rollback/equivocation anchor remain open.
- Local Linux full suite: 1,451 passed, 13 skipped. Factory suite: 151 passed. New PyPI/OSV parser and bounds tests passed. Launcher self-test, Node syntax checks, Python compileall and `git diff --check` passed.
- Exact-head Windows run `47670350977`: success; Python suite `1,461 passed, 3 skipped`; `pip-audit --strict` reported no known vulnerabilities; Bandit reported no issues; compileall and actionlint passed; startup self-test, cloud-only check, packaged EXE startup, installer build and SHA-256 generation passed.
- Windows artifact `15996772286`, 55,225,489 bytes: archive SHA-256 `769c43a6e63402495d5481f830eeb2fd0dc0aaf6219ad315b3625743d6570a70`. Downloaded archive hash matched. Inner installer EXE SHA-256 `46f1e461d1b0b313011af1b8ab8a67030a085489b340093a5628e97c2b556215` matched its sidecar. The installer is not Authenticode-signed.
- Exact-head Android run `47670350867`: success; Gradle checks/build and Android 35 emulator startup smoke test passed. Debug artifact `15996087501`, SHA-256 `d28f60397647960b4362204584f014f1cd70c2d78a1597b276608d33bd563f8c`; unsigned Release artifact `15996965305`, SHA-256 `3d50780078a837e8786fcad8734edac8957580ca8635c9c530b83f4f1769a3d8`. Downloaded archives matched their GitHub digests and APK ZIP integrity checks passed.
- `main` remains `f238b2d7b5833b3b6d3c2dbe3b9a3e2228ed2131`; PR #8 remains Draft. No merge or production release. Physical-device acceptance and signing remain open.
- Next: implement the redirect-safe PyPI/OSV transport and source timestamps, OSV alias resolution, artifact-specific signed catalog v2, publisher signing through managed key custody, and an independent monotonic anti-rollback/equivocation anchor. Then continue F3 OS isolation. Keep dependency acquisition and execution disabled until F2.1 and F3 are independently accepted.


## 2026-12-06 — exact-head F2.1 acquisition/alias batch: 8c54ee18f02945ed1dd7786bcb9ad52a17795cc2

### Windows/security
- Workflow [47675691932](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47675691932): all jobs succeeded; Python suite **1,501 passed, 2 skipped**.
- Dependency/static-security job completed successfully, including pip-audit --strict, Bandit, compileall and actionlint.
- Windows startup, packaging, packaged EXE startup and Inno Setup succeeded.
- Setup artifact [15999270338](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47675691932/artifacts/15999270338): 55,221,639 bytes; SHA-256 15354d168bb8f58c398e3e938dfb7d58c3c3145996d962b66682e1ba8acb4bbd. Unsigned.

### Android
- Workflow [47675691911](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47675691911): all jobs succeeded; Gradle build/checks and API 35 emulator startup passed.
- Debug artifact [15998782521](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47675691911/artifacts/15998782521): 128,870,883 bytes; SHA-256 d1bbb7bd6147ab6892f19503d59203223dc0cf2234e652d19437d8bfca918a4a.
- Unsigned Release artifact [15997909197](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47675691911/artifacts/15997909197): 127,338,762 bytes; SHA-256 01ef6f605aa4929a74d5a817e742703fc6f54086b9581737ee946aea725def41.

### Scope and evidence limits
- Exact branch/PR head: 8c54ee18f02945ed1dd7786bcb9ad52a17795cc2; both workflow runs report this exact SHA.
- F2.1 includes bounded PyPI artifact/Core Metadata parsing, redirect-safe PyPI/OSV transport, retrieval provenance, OSV alias resolution and cross-source reconciliation with focused tests.
- These are hosted Windows/Android emulator results. No physical-device or independent security review is implied. Setup and Android Release artifacts are unsigned; artifacts expire 2027-01-05.
- Package archives are not downloaded, dependencies are not installed, and generated/package code is not executed. F2.1 publisher v2, independently anchored anti-rollback/equivocation and F3 OS isolation remain open.


## 2026-12-06 — artifact-specific catalog v2 candidate (exact-head CI passed)

Tested source SHA: `53a33916bb98872a33a1b15e429470f7af0a1984` on `codex/cognitive-development` (PR #8, Draft).

### Local exact-checkout validation
- `PYTHONPATH=src python -m pytest -vv -o faulthandler_timeout=10 tests/test_factory*` — **201 passed** in 31.12s, 1 third-party pytest deprecation warning.
- ZIP extraction recovery, file action graph, file-move recovery, general file tools, backup and backup-memory-snapshot selection — **136 passed** in 22.76s, 1 third-party pytest deprecation warning.
- `python -m compileall -q src relay_server`: passed.
- `python launcher.py --self-test`: passed.
- Browser extension `node --check` for `background.js` and `options.js`: passed.
- Bootstrap wheelhouse SHA-256 manifest verification and `git diff --check`: passed.

### Exact-head hosted verification
- Windows/security workflow [47691435639](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47691435639): **success**. Windows suite: **1511 passed, 3 skipped** in 317.20s. Packaged startup self-test passed. `pip-audit --strict`, Bandit (`-lll -iii`), `compileall` and `actionlint` passed. The earlier ShellCheck `SC2035` issue in the bootstrap checksum command was fixed in this commit.
- Android workflow [47691435610](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47691435610): **success**. Gradle build succeeded; API 35 emulator booted and `MainActivity` started. This is not a physical-device test.
- Exact checkout bootstrap [47691430813](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47691430813): **success**. Checkout bundle artifact digest: `sha256:db667fc9a7008cce175c23fdd6f8a183859d8fa4a9b042ebe3dd307dc7e5f9e7`; pinned wheelhouse artifact digest: `sha256:bbaf33722a02e83c0d71428fab11afd31b4265810b5e7934aff44af267b69787`.

### Build artifact SHA-256
- Windows Setup v6.0.0: `sha256:ce51b54ef5971c8b92f34fbdeb60cc08aa8c87158343d5c8d84a620dfd5b8d9c`.
- Android Debug v1.8.10: `sha256:3809e8348c295f5b7a87e1af24b6a4480b027d3958784c4b5459c604c8c46678`.
- Android Unsigned v1.8.10: `sha256:4940ed1e47d450eb14e7477fb2abea2efec58817a84ed600ded6517c6afeec86`.

The full Linux suite is not claimed. Physical Windows/Android device testing, live provider/network/browser/audio validation, production publisher/key custody, signed trust-bundle lifecycle, independent monotonic anti-rollback/equivocation anchor, F3 OS isolation and independent security review remain open. Dependency acquisition, installation and generated-code execution remain disabled.


## 2026-12-06 — anchored catalog acceptance foundation

Source changes are in development branch commits ending at 25a6f26defeeb0ab4f0389a0537cac7112c2f3e4 (PR #8 remains Draft).

### Local focused tests
- PYTHONPATH=src python -m pytest -q tests/test_factory*.py — 206 passed.
- ZIP extraction recovery, file action graph, file-move recovery, general file tools, backup and backup-memory-snapshot — 136 passed.
- python -m compileall -q src relay_server — passed.
- python launcher.py --self-test — passed.
- node --check browser_extension/background.js and node --check browser_extension/options.js — passed.
- git diff --check — passed.
- Full pytest -q tests --import-mode=importlib did not complete within the 300-second execution limit; it stopped during collection/execution progress. This is incomplete, not a test failure or full-suite pass.

### Behavior covered
- Encrypted local sequence/digest ledger, key derivation from unlocked app security, anchor CAS, exact-sequence idempotency, lower-sequence rollback rejection, same-sequence digest equivocation rejection, missing/unavailable anchor, interrupted write recovery and older encrypted profile-snapshot recovery.
- Raw v2 and legacy v1 catalogs are blocked from dependency release; only anchor-receipted v2 can pass the release gate.

### Hosted CI
- Exact-head Windows workflow 47693766696 and Android workflow 47693766707 were in progress when this entry was prepared. Do not treat them as passed until both complete successfully on the exact tested head.
- Prior hosted CI for source 53a33916bb98872a33a1b15e429470f7af0a1984 remains valid only for that earlier source SHA, not this new anchor implementation.

### Remaining limits
No production monotonic anchor adapter (TPM/secure hardware/independent witness), signed trust-bundle lifecycle, production signer custody/rotation/revocation, independent security review, physical device acceptance or F3 OS isolation is claimed. Dependency acquisition, installation and generated-code execution remain disabled.


## 2026-12-06 — anchored v2 release-gate regression correction (local working-tree evidence)

- Baseline source commit: `d68ca0ec605a5e27c1e69e6d3389bac8c22f3e69` on `codex/cognitive-development`; PR #8 remains Draft. The tested working tree adds only the two test-file changes described below. Patch SHA-256: `c726f98fdbea539d270006ac0483f6155810b28a9b71de72320a08db5f7c6bf3`.
- Prior exact-head Windows/security run [47694086256](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47694086256) on `6ca83ee6c0b53a75e60523dcc25e85e4728af52f`: **1,515 passed, 3 skipped, 2 failed**. The only failures were stale expectations in `tests/test_factory_trusted_catalog.py`; dependency/static-security checks passed. Android [47694086272](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47694086272) succeeded on the same SHA.
- Corrected the metadata-only v1 digest assertion and the v1 release-gate assertion; added an anchored-v2 artifact digest mismatch regression.
- Local commands/results:
  - `python -m pytest -q tests/test_factory_trusted_catalog.py tests/test_factory_catalog_v2.py` — **44 passed**.
  - `python -m pytest -q tests/test_zip_extraction_recovery.py tests/test_factory_source_archive.py` — **52 passed**.
  - `python -m pytest -q tests/test_factory*.py tests/test_zip_extraction_recovery.py tests/test_file_action_graph.py tests/test_file_move_recovery.py tests/test_general_file_tools.py tests/test_backup.py tests/test_backup_memory_snapshot.py` — **344 passed**.
  - Python `compileall`, `launcher.py --self-test`, `node --check browser_extension/background.js`, `node --check browser_extension/options.js`, and `git diff --check` — passed.
- Bootstrap run [47694733421](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47694733421) successfully exported the exact baseline checkout and offline test wheelhouse. Bundle artifact [16006493151](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47694733421/artifacts/16006493151), bundle SHA-256 `683fde91cadf1a1d4663639c2b545de4ba0629f7fc2fe43a9e3de096ec5fbb2c`. Wheelhouse artifact [16006243010](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47694733421/artifacts/16006243010); its embedded SHA256SUMS manifest verified.
- The local tests ran on Linux against the exact baseline checkout plus the patch, not on Windows. New exact-head Windows/Android CI must be verified after publication. No physical-device, live-provider, production-signing or independent security acceptance is claimed.

## 2026-12-06 — local signed trust-bundle lifecycle candidate (not yet pushed)

- Base source commit: `8b8a94b8c65ac9573702b7e5d5a80111562cae9b` on `codex/cognitive-development`; local worktree branch: `trust-bundle-work`. The changes in this section are local and uncommitted; no hosted CI result is claimed for them.
- `python -m pytest -q tests/test_factory*.py` — **217 passed**.
- `python -m pytest -q tests/test_factory*.py tests/test_zip_extraction_recovery.py tests/test_file_action_graph.py tests/test_file_move_recovery.py tests/test_general_file_tools.py tests/test_backup.py tests/test_backup_memory_snapshot.py` — **353 passed**.
- Python `compileall`, `launcher.py --self-test`, `node --check browser_extension/background.js`, `node --check browser_extension/options.js` and `git diff --check` — passed.
- New coverage includes root-signed canonical bundle verification, root pin fingerprint/revocation and out-of-band root rotation, signer scope/validity/revocation, signer emergency rotation, namespaced bundle sequence/digest anti-rollback/equivocation, anchor-first crash recovery, stale trust-bundle/catalog receipt rejection and artifact SHA-256 mismatch blocking.
- Prior hosted CI applies only to base `8b8a94b`: Windows/security run [47695577865](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47695577865) passed **1,518 tests, 3 skipped, 0 failed** in 271.88 seconds; Android run [47695577859](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47695577859) passed Gradle tests/lint/build and API 35 emulator startup. These results do **not** transfer to the uncommitted trust-bundle candidate.
- A full Linux `pytest -q tests --import-mode=importlib` attempt on base `8b8a94b` timed out at the 300-second tool limit around 12% progress; it is not recorded as a test failure or pass. The bounded regression selection above completed.
- No physical Windows/Android device test, production signing, live publisher, production root custody or real independent hardware/witness anchor is claimed. Exact-head hosted CI is required after publication.

## 2026-12-06 — exact-head trust-bundle CI and local publisher-preparation candidate

- Published trust-bundle commit: `3a8f46ecc46f62ec3a19d731d114607b5854c2ee` on `codex/cognitive-development`.
- Windows/security exact-head run [47699219185](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699219185): **1,528 passed, 2 skipped, 0 failed**. Windows Setup artifact [16007804724](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699219185/artifacts/16007804724), SHA-256 `0ae5e8ec87aa5aee74e8c8179f0c79a2679f18c76db70ff0deda467ef085c818`.
- Android exact-head run [47699219251](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699219251): Gradle tests/lint/build and API 35 emulator startup passed. Debug APK artifact [16008257052](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699219251/artifacts/16008257052), SHA-256 `dc482d65534f1296ebfb249aad7627d48cb1c8837760fad655d325e1188f7fd1`; unsigned Release APK [16007848009](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699219251/artifacts/16007848009), SHA-256 `7c1d168cc2f0c5827a45f5b70d1c405aa5d17064c102a8e023b0f1b3c8cadb78`.
- Bootstrap run [47699213698](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699213698) produced exact checkout bundle [16008491187](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699213698/artifacts/16008491187) and pinned test wheelhouse [16008506109](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47699213698/artifacts/16008506109). Both archive checksums verified; a clean clone matched `3a8f46e` exactly.
- Follow-on local branch `catalog-publisher-work` adds the catalog release-preparation pipeline. Current local evidence: **220 factory tests passed** and **356 combined factory/ZIP/file/backup regressions passed**; compileall, launcher self-test, Node syntax checks and diff check passed. The publisher candidate is not yet published or hosted-tested.
- No physical Windows/Android device test, production signing, remote catalog publication, production root custody or genuine independent hardware/witness anchor is claimed.

## 2026-12-07 — source-refresh orchestration candidate (local, exact base 64aacf8)

- Restored the exact checkout bundle for `64aacf8e17f423291e06a8e5f193130bb7b0a697`; embedded Git bundle checksum verified as `45f21cd5b285585af03809cdbbc4d2a2dd171e4827112e410e3f48d2b5dd9b78`. Pinned wheelhouse manifest verified in full and dependencies installed offline in a fresh Python 3.13 virtual environment; `pip check` passed.
- Added `acquire_and_prepare_catalog_v2_release`: validates normalized bounded package identities, orchestrates PyPI release/sidecar evidence, OSV querybatch pagination and OSV vulnerability-detail alias resolution, then calls the existing trust-bundle and independent-anchor acceptance pipeline. It remains metadata-only and does not publish remotely, download distributions, install dependencies or execute code.
- New publisher orchestration tests cover duplicate normalized identities rejected before fetch, complete PyPI/OSV-to-anchor flow, and OSV detail/alias retrieval with affected advisory reconciliation.
- Focused catalog/trust/source tests: **123 passed**.
- Combined `tests/test_factory*.py` plus ZIP extraction, file-action graph, file-move recovery, general file tools, backup and backup-memory-snapshot selection: **359 passed**.
- `python -m compileall -q src/yaa_lite`, `python launcher.py --self-test`, `node --check browser_extension/background.js`, `node --check browser_extension/options.js`, and `git diff --check`: passed.
- This is local Linux verification on the exact source base plus the current patch. It is not Windows local execution, Android physical-device acceptance, remote catalog publication, production key custody, production independent-anchor validation or F3 sandbox acceptance. Exact-head hosted CI is required after publishing the new source SHA.

## 2026-12-07 — exact-head source-refresh CI and public export follow-up

- Source-refresh orchestration commit `2b05ff26205b695bf1725547789163aee2588612` passed exact-head Windows/security workflow [47706836983](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47706836983): **1,533 passed, 3 skipped, 0 failed**. Dependency/static-security checks, startup, Windows packaging, packaged EXE startup and installer build passed; Authenticode signing was skipped.
- Windows Setup artifact [16011817293](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47706836983/artifacts/16011817293), SHA-256 `6d5d7671e225d6be68f4b5953ad2f479c4f3ff9f40f287117fa93eba20610d54`.
- Exact-head Android workflow [47706836980](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47706836980) passed Gradle unit tests, lint, Debug/unsigned Release builds and API 35 emulator startup. Debug artifact [16011401811], SHA-256 `df3faab7efaaf3867761b991de2a3f899922d91ca67674cbbc4a4fa5353f8855`; unsigned Release artifact [16012055251], SHA-256 `3802a01b440eacad0d8afbda0c8ba40cf488f348ad6900552e62cb6e694f2aae`.
- On exact checkout `2b05ff2`, restored bootstrap bundle and pinned wheelhouse were verified; fresh offline Python 3.13 install and `pip check` passed. Local baseline+refresh batch: 123 focused tests and 359 combined regressions passed.
- Review follow-up exports `acquire_and_prepare_catalog_v2_release` through `yaa_lite.factory` and `__all__`, adds a public-export regression, and asserts duplicate package rejection occurs before any transport call. Local results on exact `2b05ff2` checkout plus this patch: **124 focused catalog/trust/source tests; 360 combined factory/ZIP/file/backup regressions passed**. Compileall, launcher self-test, Node syntax checks and diff checks passed.
- The export follow-up is not yet published/hosted-tested at the time of this entry. Exact-head CI is required on its new SHA. No physical-device, remote publisher, production key custody, genuine independent-anchor, independent security review or F3 isolation acceptance is claimed.

## 2026-12-07 — exact-head public catalog-refresh API acceptance

- Source-bearing commit `a26b51d3b1773a6f041b3ee8a17bba34021c9b05` passed Windows/security workflow [47707883396](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47707883396): **1,534 passed, 3 skipped, 0 failed**. `pip-audit --strict` found no known vulnerabilities; Bandit found no issues; actionlint and Windows packaging/startup/installer checks passed. Authenticode signing was skipped.
- Android workflow [47707883061](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47707883061) passed Gradle tests/lint/build and API 35 emulator startup. Debug artifact [16011487624](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47707883061/artifacts/16011487624), SHA-256 `05858475138d40f95f4b87dbcfed25ee33f0c598e7093c3fcdc564dd4f03dc38`; unsigned Release artifact [16012056393](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47707883061/artifacts/16012056393), SHA-256 `4132fc2ba124a129a407a03a1f57dddb6ec7c2376d39d53d2ee109794b6bd90f`.
- Windows Setup artifact [16012272114](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47707883396/artifacts/16012272114), SHA-256 `c8fa0fa7f8a4d38eab2a288963643fe1baf997f3bf27b1063212bdd2496cca7b`.
- Exact checkout and pinned wheelhouse were verified; fresh offline Python 3.13 environment and `pip check` passed. Local exact-head tests: **124 focused catalog/trust/source tests; 360 combined factory/ZIP/file/backup regressions passed**. Compileall, launcher self-test, browser-extension Node syntax and diff checks passed.
- Public `yaa_lite.factory` now exports `acquire_and_prepare_catalog_v2_release`; tests prove package-level export and duplicate identities rejected before transport activity.
- No physical-device acceptance, production signing, remote publisher, production key custody, genuine independent monotonic anchor or F3 isolation/security acceptance is claimed.


## 2026-12-07 — exact local regression and F3 source review on a26b51d

- Restored the exact development checkout bundle for commit `a26b51d3b1773a6f041b3ee8a17bba34021c9b05` from successful bootstrap run [47707877657](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47707877657). Bundle SHA-256: `82e9b64c46fb0a7c71763dc21965c851e382aee6cfa9485ec80016651c6d283f`; embedded Git bundle checksum matched the artifact's `yaa-development.bundle.sha256` file.
- Restored the pinned Python wheelhouse from the same run; archive SHA-256: `a44aee2e3d5f01f7610ff429d0ff88dfd318bec2896e048f50545330701f5343`. All 39 wheelhouse entries passed `sha256sum -c SHA256SUMS.txt`. Installed `requirements-dev.txt` offline into a fresh Python 3.13 virtual environment; no network package resolution was used.
- `PYTHONPATH=src python -m pytest -q tests/test_factory*.py`: **224 passed**.
- `PYTHONPATH=src python -m pytest -q tests/test_factory*.py tests/test_zip_extraction_recovery.py tests/test_file_action_graph.py tests/test_file_move_recovery.py tests/test_general_file_tools.py tests/test_backup.py tests/test_backup_memory_snapshot.py`: **360 passed**.
- Python `compileall`, `launcher.py --self-test`, `node --check browser_extension/background.js`, `node --check browser_extension/options.js` and `git diff --check`: passed.
- F3 source review identified a trust-boundary gap: `require_backend_ready()` validates backend-supplied capability/review fields but does not authenticate backend identity or prove actual isolation. This does not expose execution today because the default backend remains unavailable; it must be fixed before any F3 backend registration. See `docs/F3_BACKEND_FEASIBILITY.md`.
- These local tests ran on exact code commit `a26b51d`; the only changes since then in this session are documentation. They do not constitute Windows local execution, physical-device acceptance, an implemented sandbox, or independent security review.


## 2026-12-07 — F3 signed attestation verifier prototype

- Restored exact branch checkout `f4389b397c85ef10ad62846b3f271c0e69173cc4` and pinned Python wheelhouse from successful bootstrap run `47710630355`; archive digests verified and all wheelhouse entries passed SHA-256 manifest verification. Installed the development environment offline using the pinned wheelhouse.
- Added `src/yaa_lite/factory/backend_attestation.py`: bounded strict JSON parser, duplicate-key rejection, canonical Ed25519 signature verification, pinned/revoked key checks, exact code-owned policy matching, implementation/image digest binding, host/isolation/network/resource/build-profile binding, review evidence, validity bounds and explicit review-epoch floor. No private key generation/storage or signing API is provided.
- Added `tests/test_factory_backend_attestation.py` with 10 focused security regressions.
- Local results on the new source plus exact branch baseline: **10 focused attestation tests passed; 234 factory tests passed; 370 combined factory/ZIP/file/backup regressions passed**. Compileall, launcher self-test, browser-extension Node syntax and diff checks passed.
- Scope limitation: the verifier is not wired into the backend contract and is not an execution authorization. The expected digests/policy/trust store must be supplied by a future code-owned measured registry. Epoch persistence is not solved by this module. No VM, worker broker, safe export channel or independent review is implemented.
- Exact-head Windows/security and Android CI are required on the newly published code head. No `main` merge, signing or physical-device acceptance is implied.


## 2026-12-07 — F3 trust, output and host-preflight local regression

Restored the exact development checkout and pinned wheelhouse from bootstrap run [47746544174](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47746544174); archive digests and wheelhouse manifest verified; fresh Python 3.13.5 offline environment and `pip check` passed.

- Added signed review-key scope/validity and envelope key-ID binding, empty code-owned registry/source measurement, external review-epoch CAS protocol, read-only host capability probe, and bounded non-extracting ZIP output validator.
- Added `tests/test_factory_f3_prototypes.py` and expanded `tests/test_factory_backend_attestation.py`.
- Exact local regression on the matching source: **267 factory tests passed; 403 combined factory/ZIP/file/backup tests passed**.
- Compileall, launcher self-test, browser-extension Node syntax, pip check and diff checks passed.
- Full Linux pytest suite exceeded the available command timeout; no full-suite pass is claimed.
- Existing hosted evidence on pre-batch SHA `9fef872`: Windows run [47746547693](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47746547693) passed 1,545 tests / 2 skipped, packaging and installer; Android run [47746547685](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47746547685) passed Gradle tests/lint, Debug/unsigned Release and API 35 emulator startup. These results are not evidence for the new code SHA. Production signing and physical-device acceptance remain open.


## 2026-12-07 — worker-channel verifier local regression

Added `worker_channel.py` and `tests/test_factory_worker_channel.py`. Tests cover per-run HMAC key binding, wrong session secret, challenge/nonce/manifest/image/policy/transport-binding mismatches, wrong guest key, signature tampering, duplicate/extra JSON fields, malformed output metadata, request/challenge mismatch and archive tampering.

Updated local exact-checkout results with the channel prototype: **281 factory tests passed; 417 combined factory/ZIP/file/backup regressions passed**. Compileall, launcher self-test, browser-extension Node syntax, pip check and diff checks passed. These tests are local to the child batch; hosted Windows/Android results for `3bed862` do not cover the channel module.


## 2026-12-07 — F3 source measurement and worker-run anchor (local only)

- Exact checkout baseline: `5b2821953c81436f6bf5cebbd0f5d899fa37937d`; local dirty batch adds Windows CreateFileW no-follow measurement, POSIX root O_NOFOLLOW, receipt/output verifier markers and `worker_run_anchor.py`.
- Focused security prototypes: 58 passed, 1 skipped. Factory suite: 282 passed, 1 skipped. Combined factory/ZIP/file-action/file-move/general-file/backup regression: 418 passed, 1 skipped.
- `pip check`, `compileall`, launcher self-test, browser-extension Node syntax checks and `git diff --check` passed.
- Full repository `pytest -q` exceeded the 300-second local limit at approximately 13%; it was terminated by the tool timeout, so no full-suite pass is claimed. Exact-head hosted CI on the parent SHA 5b282 is green but does not cover this dirty batch; new exact-head CI is mandatory after promotion.
- Windows-specific CreateFileW behavior has not been run on this Linux host; it requires the exact-head Windows CI and later physical Windows acceptance. No production anchor adapter, VM transport or worker exists.


## 2026-12-07 — F3 publication-state protocol local evidence

- Extended `worker_run_anchor.py` with `consumed → publishing → published` monotonic transitions in the same injected CAS anchor, deterministic artifact identity, published SHA-256 binding, idempotent retries and lost-response/concurrent-advance reconciliation.
- Added tests for exact reserve/complete retries, conflicting artifact IDs, wrong output digest, unreserved completion, concurrent completion, malformed phase/metadata and recovery after a lost CAS response.
- Exact local checkout `289add44`: 63 focused security tests passed, 1 skipped; 287 factory tests passed, 1 skipped; 423 combined factory/ZIP/file-action/file-move/general-file/backup regressions passed, 1 skipped. `pip check`, `compileall`, launcher self-test, browser-extension Node syntax and `git diff --check` passed.
- This remains protocol/test evidence. No production CAS service, host artifact publisher, quarantine/export implementation or actual worker exists.

## 2026-12-07 — exact-head hosted evidence for 289add44

- Windows run [47759603796](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47759603796): **1,593 passed, 3 skipped, 0 failed**; dependency/static-security checks, startup self-test, packaged EXE startup and installer succeeded. Authenticode signing skipped.
- Windows Setup artifact [16034126610](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47759603796/artifacts/16034126610), outer SHA-256 `c4945d48f7f6a27e79c5abc651c2874e83fc2ce5ac86c1480c78d6f6845d3044`; downloaded/re-hashed. Inner installer SHA-256 `76bad37ebd4b63174a1c81f53ec1e3047c54a94fadad409dab64fc234d67c651` matched embedded checksum.
- Android run [47759603791](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47759603791): Gradle tests/lint/build and API 35 emulator startup passed; production signing skipped.
- Android Debug artifact [16033559070](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47759603791/artifacts/16033559070), outer SHA-256 `cff32723419d5b8a87d820e543475af59116afe9883035b50c9397eb1107c048`; inner APK SHA-256 `9addd6c51c3c9dc8eef5e8383f13fb4590603cce24101b40480a5844cc38acec`.
- Android unsigned Release artifact [16033856111](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47759603791/artifacts/16033856111), outer SHA-256 `d9c5a6b3c40c485cf28acf6667e3b0c12c390636fe1e34ab3e8f38b20bc1a29f`; inner APK SHA-256 `5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1`.
- All outer artifacts were downloaded and re-hashed locally. This does not establish physical-device acceptance or production signing.


## 2026-12-07 — POSIX quarantine publisher local verification on exact parent checkout 1caacb0

- Exact source base: `1caacb086ab38955539e02778fd77ac3906abba6`. Restored the bootstrap Git bundle and pinned wheelhouse from run [47761081566](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47761081566). Outer archive SHA-256 values: checkout `ad9c0549a0fa16ceaa87b579b415e7be4ab89b50927ad3bda65a152365264589`; wheelhouse `bdb6daeed880b72e1c430e293f46c5169b4e904a3df9e43bec21014cd787b28a`. Embedded Git bundle SHA-256 `fc9229fb57507dfd6a9f723006e412bde0a2868f97e39e855c37234d578c57df`; all pinned wheelhouse manifest entries verified. Fresh Python 3.13 venv dependencies installed offline.
- New uncommitted prototype: `src/yaa_lite/factory/worker_artifact_publisher.py`; tests: `tests/test_factory_worker_artifact_publisher.py`. The writer is POSIX-only, no-follow/no-overwrite, non-extracting, owner-only quarantine; Windows intentionally fails closed.
- Local results with the new patch: **13 publisher tests passed; 32 focused worker-channel/anchor/publisher tests passed; 300 factory tests passed, 1 skipped; 436 combined factory/ZIP/file/backup tests passed, 1 skipped**. `compileall`, `launcher.py --self-test`, browser-extension Node syntax, `pip check` and `git diff --check` passed.
- A first combined command exceeded its tool time limit; the same complete combined selection was rerun separately and completed successfully in 25.05 seconds with 436 passed / 1 skipped. No full-repository pytest result is claimed.
- Parent exact-head CI for `1caacb0`: Windows [47761091797](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47761091797) passed **1,598 tests, 3 skipped, 0 failed**; `pip-audit --strict`, Bandit and actionlint passed; packaged EXE startup and installer passed. Android [47761091799](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47761091799) passed Gradle tests/lint/build and API 35 emulator startup. These CI runs predate the new writer patch.
- Downloaded and re-hashed parent artifacts: Windows outer `441194526c6ebba157d86e4906fd35ab9da2c864aa93ef1c71e3d2d4ed0c737d` (artifact 16034124908), inner installer `a51d572b4bf7c04e107e84140428c7d8a9058c3a31e9eef4961688d752f14942`; Android Debug outer `b129bdc414423211e4ecd89aff5edd4afde25321a291d0f42ccc98866790037b` (artifact 16034431351), APK `c544e667f63f3770963e227e51490ab1b42a0a3e5e0f1eaff675f6212b239bb1`; Android unsigned Release outer `cf6125f9627e0fc2b871f64f7ac5ca849665036eb8932ecccfa3b726862f4788` (artifact 16034063785), APK `5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1`. Outer hashes match GitHub artifact metadata; Windows inner hash matches its embedded manifest.
- No Windows physical test or native Windows writer test is claimed. Fake anchor tests do not establish production CAS durability. No production signing, device acceptance, VM runtime or independent F3 security review is claimed.


## 2026-12-07 — platform-conditional publisher test correction

- The POSIX-only quarantine test module is now skipped on Windows. Added a separate Windows-only regression that directly asserts the publisher refuses operation with the explicit unsupported-platform error until a native handle-based implementation exists.
- Exact published source head for this test correction: follow-up commit to `e6fe031`. Local exact-source results after correction: **32 focused worker tests passed, 1 skipped; 300 factory tests passed, 2 skipped; 436 combined regressions passed, 2 skipped**. Compileall, launcher self-test, Node syntax, pip check and diff checks passed.
- The parent `e6fe031` Android CI passed; parent Windows run was still in progress when this test correction was prepared. Parent CI is not used as evidence for the follow-up head; exact-head CI must pass.


## 2026-12-07 — exact-head publisher test portability and CI evidence

- Parent `e6fe031` Windows CI failed: **12 failed, 1,599 passed, 3 skipped**. Failure cause was confirmed from the job log: the POSIX-specific no-follow/hard-link tests ran on Windows and expected filesystem operations that the prototype explicitly refuses. No application or existing ZIP/file regression failed. Android parent CI passed.
- Fixed in `734e1c2`: skip POSIX-only publisher filesystem tests on non-POSIX systems and add a Windows-only test that explicitly asserts fail-closed behavior. The test suite no longer treats an unsupported Windows prototype as a Windows regression.
- Exact-head Windows/security run [47766934027](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47766934027): **1,599 passed, 16 skipped, 0 failed**; pip-audit no known vulnerabilities; Bandit/actionlint passed; startup, lexical probe, cloud-only payload, EXE, installer and checksum succeeded.
- Exact-head Android run [47766934119](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47766934119): Gradle tests/lint/Debug/unsigned Release and API 35 emulator startup passed.
- Re-downloaded and re-hashed all exact-head artifacts. Windows outer/inner hashes: `0f314d3ffbdd000cf80fd239de0d5534a5413bf43369095a8a88247a9c7c2bc5` / `1852009ae3401697ecd7e3f8421110f43dd0ddf8a54f3db48e197d6038b0a96e`. Android Debug outer/inner: `a48113ec1f4e0d9438d6b1f820ce0acb2ec4f5671f9306ef0506620c1df8381c` / `ef66eb1c8c467ba1dc654de27c8c03353e6575a4fe409a064d330954d9e413ab`. Android unsigned Release outer/inner: `ef482ec2a5ab1061a36bb4ae93c19b279700f94add9e91c39de7f9fa12114029` / `5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1`.
- Local exact-source regression: 32 focused worker tests passed / 1 skipped; 300 factory passed / 2 skipped; 436 combined regressions passed / 2 skipped. Static/startup checks passed.
- No physical-device acceptance, production signing, native Windows publisher, production CAS provider, actual VM runtime or independent security review is implied.


## 2026-12-07 — Groq credential redirect hardening (local patch; CI pending)

- Source change: `_GroqProvider.post` now explicitly sets `allow_redirects=False` and rejects all 3xx responses with `provider_redirect` before parsing a response. The request's bearer credential is never automatically replayed to a redirect target; logs contain only the status code, not Location or credential values.
- Added five parameterized tests for 301/302/303/307/308, asserting one request only, redirects disabled and no credential/target leakage in logs.
- Local exact-base-plus-patch tests: **67 provider/runtime tests passed; 300 factory tests passed / 2 skipped; 436 combined factory/ZIP/file/backup regressions passed / 2 skipped**. Compileall, launcher self-test, browser-extension Node syntax, pip check and diff checks passed.
- A local full-repository `pytest -q tests` attempt exceeded the 300-second tool limit; a verbose rerun also exceeded its 150-second shell limit while progressing through factory catalog tests. No full Linux suite result is claimed. The previous exact-head Windows suite passed on `734e1c2`; the new provider patch needs exact-head Windows/security and Android CI.


## 2026-12-07 — exact-head concurrency, provider-redirect and Windows/Android verification (c0c836d)

- Exact source checkout: `c0c836da3337a3eba22c92b8f4f055788839f506`; checkout bundle and pinned wheelhouse restored from the branch bootstrap artifact and verified by SHA-256. Development dependencies installed offline; `pip check` passed.
- New anchor race tests: **43 focused worker/backend-anchor tests passed, 1 skipped**. They exercise 32 simultaneous exact nonce replays (one consume), conflicting same-nonce receipts (one winner), concurrent publication reservation idempotency, concurrent same backend review acceptance, and same-epoch equivocation (one winner). These use a thread-safe in-memory fake and are not production CAS-provider evidence.
- New Groq credential redirect tests: **5 passed** for 301/302/303/307/308; the provider disables automatic redirects and refuses 3xx without logging the Location or credential.
- Exact local regressions: **305 factory tests passed / 2 skipped; 441 combined factory + ZIP/file-action/file-move/general-file/backup tests passed / 2 skipped**. Compileall, launcher self-test, browser-extension Node syntax, pip check and diff checks passed.
- Exact-head Windows/security [47768892671](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47768892671): **1,609 passed, 16 skipped, 0 failed**. pip-audit reported no known vulnerabilities; Bandit reported no issues; actionlint, source startup, lexical probe, cloud-only payload, packaged EXE startup, installer and SHA sidecar passed. Authenticode signing was skipped.
- Exact-head Android [47768892673](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47768892673): Gradle tests/lint, Debug and unsigned Release builds, and API 35 emulator startup passed. Production signing skipped.
- Downloaded and re-hashed all exact-head artifacts: Windows outer `a14d5103d97b6418819cbe28303d622a1272c31aaf10408173bd240bbedee49c`, Setup EXE `d69ead4aabb7c2bb92116bf60cac2461ab1223b4eaec32a1016a8dda3003927a` (matches embedded sidecar); Android Debug outer `2fe455259eaeb7776ec45ba7fb6acc67aea995026b1d2167baddb49fbc22b14a`, APK `b6523fae0bd890359cf314871b46f3eda53f2b39f0fb34d7c007f388f4768067`; unsigned Release outer `800769ccc2224c624469c4b72c8e8c76ab775b36e788f36a828c4b04892a1038`, APK `5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1`.
- F3 remains NOT ACCEPTED: no independent production CAS adapter, native Windows quarantine writer, VM/AF_VSOCK lifecycle, enforced egress/resource quotas or independent security review. The in-memory concurrency tests are algorithm evidence only.


## 2026-12-07 — native Windows quarantine publisher and workflow retention (local candidate; exact-head CI pending)

- Exact restored source base: `77debbff3dbca59f9c9b518649ea7c3d75c56fb7` on `codex/cognitive-development`. Bootstrap run `47770386136`, checkout artifact `16038465516`: outer ZIP SHA-256 `c15d9814cf6ceab65674106cf6a8485d18eef6d6332f8512d120fbfea40c18b5`; embedded Git bundle SHA-256 `56ff3ae43661511a329f0205418084109b659052dcec480f53ed1e2752a6f6c1` verified. Pinned wheelhouse artifact `16037487534`: outer ZIP SHA-256 `e6b772eb8ca39c7040551440526735ba50ea028e638072f3abedc10670169b23`; all 39 embedded wheel manifest entries verified and installed offline in Python 3.13.5.
- Local implementation adds `worker_artifact_publisher_windows.py`, routes Windows publication through native CreateFileW/ACL/reparse checks and atomic no-replace write-through rename, and adds Windows-only integration tests. POSIX publication remains unchanged.
- Cleanup changes include bootstrap retention scoped to the development branch and in-memory promotion of active runs whose required build/test/security jobs have all passed. This allows the cleanup jobs to replace older green duplicates while preserving the newest diagnostic failure and never deleting active runs.
- Focused worker/anchor/publisher/cleanup selection: **58 passed, 6 skipped**. Broader factory + worker + ZIP/file/backup regression selection: **464 passed, 7 skipped**.
- `python -m compileall -q src relay_server`, `launcher.py --self-test`, `node --check browser_extension/background.js`, `node --check browser_extension/options.js`, `pip check`, pinned wheelhouse `sha256sum -c`, and `git diff --check` all passed.
- Six Windows-native integration cases are intentionally skipped in the Linux container; no local Windows execution is claimed. Full repository pytest was not run on this candidate. Exact-head Windows/security and Android CI must run after publication.


## 2026-12-07 — c4307ef exact-head Windows/Android CI and verified artifacts

- Windows/security [run 47777463829](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47777463829): **1,630 passed, 16 skipped, 0 failed**. Native Windows quarantine publication, retry, conflict, pending-file and ACL/reparse tests passed. Security job: pip-audit no known vulnerabilities; Bandit no issues; actionlint passed.
- Android [run 47777463818](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47777463818): Gradle tests/lint, Debug and unsigned Release builds, API 35 emulator startup passed. Bootstrap [run 47777453729](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47777453729) passed.
- Cleanup: 36 initial runs → 7 after Android cleanup (29 deleted) → 6 after Windows cleanup (one previous green Windows run deleted). Active runs and unrelated workflows/branches were preserved.
- Windows Setup artifact 16042091033: outer ZIP 22b9d89c3cd47a4ddf085a938478b596d2ac487c93c6de55dd95976f0cc930c5; inner Setup EXE 672667f2c0c487acbc50a231c58fbe62c5ed6e45e410301481821231b39fcabe; embedded SHA-256 sidecar **matched**.
- Android unsigned Release artifact 16041770322: outer ZIP 9d4d3831bbd5c9344c1338180f4ddfd9b4af3f19ff90f508487416fab99f7756; inner APK 5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1.
- Android Debug artifact 16041640602: outer ZIP 6ca9b4eb4f198f2500d9f5411255e62e7cb0946caf2a18709c3015e3e30187c7; inner APK 7ed58dc8ddb97f20267e40109815dfd702223fd19829a32aa382522656765874.
- Authenticode signing was skipped and Android Release remains unsigned; production signing is not claimed.
- Follow-up archive-input preflight (reject wrong type/size/SHA-256 before root access/anchor reservation) is a local patch after c4307ef; focused tests **59 passed, 6 skipped**, broad selection **466 passed, 7 skipped**. Exact-head CI for this follow-up is pending.


## 2026-12-07 — 192e2a2 exact-head artifacts and conformance harness local evidence

- Windows/security [run 47780080540](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47780080540): **1,632 passed, 15 skipped, 0 failed**; pip-audit no known vulnerabilities, Bandit no issues, actionlint passed, Windows Setup uploaded.
- Android [run 47780080543](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47780080543) passed Gradle tests/lint/build and API 35 emulator startup. Bootstrap [run 47780072647](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47780072647) passed. Cleanup retained six protected runs.
- Windows Setup artifact 16042342051: outer ZIP d76f077c934467408395feedb5e06036d06d52a181aaadc903580e64d86d32b3; inner EXE bc9772126fb7dda684e9e10988ac84bcb9b7ec33fac3152ca5e6ad88dd64333b; embedded sidecar **matched**.
- Android unsigned Release artifact 16042104222: outer ZIP c213d38ee1e8e0454f47fdb58fc7bb4c60cb9004632e797a63873dfd557a800b; APK 5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1.
- Android Debug artifact 16041753219: outer ZIP 86f7550f8d51fb2da4196d1476ad56325b2d0c6e04ca28ca9df844a495e0ac2f; APK 19c7bd685fdcf4c6ef8939d6dfc7ef3958f7c97d6ac194fd78b036450a4a4185.
- Authenticode signing skipped; Android Release unsigned.
- Local provider-neutral conformance harness: focused **60 passed, 6 skipped**; broad **467 passed, 7 skipped**. SQLite adapter is test-only; hosted CI for the helper commit is pending.
## 2026-12-07 — worker-run anchor 32-client conformance stress (local; CI pending)

- Base: exact checkout `2ee8a81b32dbaf2b0e2ae78755730e56b5788862`, restored from verified bootstrap bundle and pinned wheelhouse; all 39 wheel hashes passed.
- Expanded the reusable provider-neutral conformance helper to 32 separately constructed clients racing conflicting terminal states for one nonce; exactly one winner is required. Added rejection of a CAS key that differs from the embedded state nonce.
- Local focused worker/anchor/publisher/cleanup selection: **106 passed, 7 skipped**. Broad factory/worker/ZIP/file/backup selection: **471 passed, 7 skipped**. The standalone 32-client SQLite test passed 10 consecutive isolated runs.
- Compileall, launcher self-test, browser-extension Node syntax, pip check and `git diff --check` passed.
- This is a local patch after `2ee8a81`; it has not been published or hosted-tested. SQLite remains a test-only adapter and cannot satisfy production anchor acceptance.
## 2026-12-07 — `2ee8a81` exact-head Windows/Android/bootstrap evidence

- Exact checkout restored from bootstrap artifact 16043391503; outer ZIP SHA-256 `5fbb01bfdee5955bb0fa8c8a027f6ba2c82c64a1be6a494dce1287f628ecefb1`. Pinned wheelhouse artifact 16043176246 outer SHA-256 `983dd11ecb5d4f86df5c7e2fd5c956453d127db8b0857d7f1501476145f33935`; all 39 wheel-manifest entries passed and Python 3.13.5 dependencies installed offline.
- Windows/security [run 47781983335](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47781983335): **1,632 passed, 16 skipped, 0 failed**. Dependency/static security job, Windows app-folder, installer and upload passed. Artifact 16043752480 outer ZIP SHA-256 `fb787b80ea028d2767223dc502751c8d55a60c10203d9f1bf5bf39ee4d17f8ec`; inner Setup EXE SHA-256 `50bf3bf497c125e67ac4adb667f5ae86fd3a1a7821446922e4a97e758dd5a089`; embedded sidecar matched.
- Android [run 47781983344](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47781983344): Gradle tests/lint, Debug/unsigned Release builds and API 35 emulator startup passed. Debug artifact 16042798477 outer ZIP SHA-256 `85fe0f75d88859349b9b8bf2c448cd24c6ced2ebda116ac0a509c325f29e0263`; APK SHA-256 `d310908c102bf433a9c0c9a48da7b4b0e8b805d7ccda342d77c71a1f00fd5181`. Unsigned Release artifact 16043147613 outer ZIP SHA-256 `22a48c17b353c40d0cde4ce5b275de6fcb103a0e620666a50726db5bc126ec35`; APK SHA-256 `5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1`.
- Bootstrap [run 47781975540](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47781975540) passed. Authenticode and Android production signing were skipped.
- Workflow cleanup deleted 2 older completed runs in Android and 1 more in Windows; the live Actions list contains exactly six protected runs (latest green Windows/Android/bootstrap plus latest diagnostic cancelled Windows/Android and failed bootstrap).
- The local 32-client conformance patch is after this exact head: focused **106 passed, 7 skipped**; broad **471 passed, 7 skipped**; ten repeated 32-client stress runs passed. Compileall, launcher self-test, Node syntax, pip check and diff checks passed. The follow-up needs new exact-head CI.
## 2026-12-07 — workflow-run retention safety correction (54d1636)

- Source commit: 54d16364d22b1c89f4af989740c8acd0f4a40ea0.
- Exact source restored from bootstrap artifact for 5c57267ec161fc23abc89f9fd2e3752b03f95479; bundle SHA-256 de7d2ddb77dc53d0f2e82a2666fd4a1e57223064c8bed0b39c1088b5f976d563. Python 3.13.5 wheelhouse: 39/39 SHA-256 entries verified; offline dependency installation passed.
- Focused cleanup/worker/anchor/publisher tests: 53 passed, 6 skipped. Broad factory/worker/ZIP/file/backup: 467 passed, 7 skipped.
- compileall, launcher self-test, browser-extension Node syntax, pip check and git diff --check passed.
- Full repository pytest exceeded the 300-second execution limit at approximately 4% progress; this is a timeout, not a reported test failure or a full-suite pass.
- Exact-head CI for 54d1636: Windows run 47786367159 and Android run 47786366977 were pending at checkpoint time. Parent Windows run 47785321253 was cancelled by concurrency; parent Android run 47785321186 passed.
## 2026-12-07 — active-run deletion guard exact-head evidence

- Code commit: 54d16364d22b1c89f4af989740c8acd0f4a40ea0. Exact-head PR checkpoint: d6255d0c6587a304f79c4dfb833b95aa0dce3de0.
- Local exact-source validation: focused cleanup/worker/anchor/publisher tests 53 passed / 6 skipped; broad factory/worker/ZIP/file/backup selection 467 passed / 7 skipped. Compileall, launcher self-test, Node syntax, pip check and diff checks passed.
- Full local pytest timed out at approximately 4% after 300 seconds; this is not a test failure or a full-suite pass.
- Windows/security run 47786541971: 1,634 passed / 15 skipped / 0 failed. pip-audit: no known vulnerabilities; Bandit: no issues; actionlint and packaging passed. Android run 47786541950: Gradle tests/lint/Debug/unsigned Release and API 35 emulator MainActivity startup passed.
- Windows Setup artifact 16045921616: outer ZIP SHA-256 81fa16c0be21f14995b0ca975f836c4dcdfdc3e5e784897312bc0bdad2e925fc; inner Setup EXE SHA-256 3ef7b4a19f57521a2b4d68d36c12994815f3846d4158d1cdb902ed8c4b831c75; sidecar matched.
- Android Debug artifact 16045177497: outer ZIP SHA-256 84a4a8f008da37ca0b2adeda0115c350febf43edb4387c659fa22b2e548469b1; inner APK SHA-256 6a06bfec0804f348368548355daf3cacf2ddbcfc6176a0b28a21e1064b675ade.
- Android unsigned Release artifact 16045232311: outer ZIP SHA-256 068be9f15b6b4321b0ff64f4fc546bc5d1a5e0d9f05e12d9b778d26219489502; inner APK SHA-256 5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1.
- Workflow cleanup deleted four older completed runs in the Android cleanup job and one in the Windows cleanup job; final result: six protected runs. Active runs were preserved. Authenticode and production Android signing were skipped.


## 2026-12-07 — provider-signed worker-run anchor receipt verifier (local; exact-head CI pending)

- Exact base checkout: `920ef86f9236cd5b86b698d73d69f6e8aca760eb`, restored from bootstrap artifact `16045978092`; outer ZIP SHA-256 `9dd62fc693cbab19ec96083e3dc827d182ee8e6f558ba4b8adacf3708a11c4a9`; embedded Git bundle SHA-256 `80135994f61306700b811b9ae2fd95beab48680aea4ccf8db7e0ec9bb136d675`. Pinned Python wheelhouse artifact `16045873251` outer SHA-256 `66ae62231a07408efa8ff439b097d4f32220ce9c5124aca541360466fe92b0d8`; all 39 wheel-manifest hashes passed and dependencies installed offline on Python 3.13.5.
- Added `src/yaa_lite/factory/worker_run_anchor_receipts.py` and 18 tests. It verifies provider-pinned Ed25519 signatures, provider/namespace/key scope, revocation, issue-time key validity, strict JSON, record/transition digests and the exact three-step per-nonce lifecycle chain. It does not establish production CAS, provider independence, durability or rollback resistance.
- Focused worker/anchor/publisher/security selection: **112 passed, 7 skipped**. Broad factory/worker/ZIP/file/backup selection: **472 passed, 7 skipped**. Compileall, launcher self-test, browser-extension Node syntax, pip check and `git diff --check` passed. No full local repository suite is claimed.
- Parent `920ef86` exact-head Windows/security [run 47788862012](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47788862012): **1,632 passed, 17 skipped, 0 failed**. `pip-audit` found no known vulnerabilities; Bandit reported no findings; actionlint, packaged EXE startup and Windows Setup installer passed. Authenticode signing was skipped.
- Parent exact-head Android [run 47788862059](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47788862059): Gradle tests/lint/build passed; API 35 emulator started MainActivity successfully. Android release signing was skipped. Bootstrap [run 47788852425](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47788852425) passed.
- Downloaded artifacts and rechecked outer/inner hashes: Windows Setup artifact `16046940798`, outer `2513d7fd8b71d7ea570efdaeb1fcf10102042f460b6cd3740880e89a25f11163`, inner Setup EXE `1ee18acbe7ae6cd558b0f7a30edf28cb79fc16f3154d749d745b2b78062fe97a`; embedded SHA-256 sidecar matched. Android Debug artifact `16046312340`, outer `e5df5bddca967941a32b7f36520b244ec01046a665fae8909ea121fb240364c7`, APK `a76f2a29173e35c96698e11d803ff7647142ec311feeef50fa7d8c81d81f5938`. Android unsigned Release artifact `16045098085`, outer `83db3c20461c59158df269d75af5355334fb189ea984662e2992d543b2a9862d`, APK `5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1`.
- The new local code/docs patch is based on `920ef86`; it is not part of the above hosted CI and must receive new exact-head Windows/security, Android and bootstrap runs after publication.

## 2026-12-07 — provider receipt and VM lifecycle reducer hardening (local; exact-head CI pending)

- Added a provider-neutral Ed25519 signed worker-run anchor receipt verifier and 18 adversarial tests. The verifier checks strict bounded JSON, pinned key/provider/namespace scope, revocation, key validity at signing time, signatures, state/transition digests and the complete monotonic `consumed → publishing → published` chain. A follow-up hardening keeps the verification marker out of the dataclass constructor so `dataclasses.replace()` cannot transfer verification status onto modified fields.
- Added a pure host VM lifecycle reducer and 30 tests. It enforces the ordered broker lifecycle, exact VM/overlay/ownership identity, image/profile/resource/network policy matching, fresh immutable VM/no writable host mounts/no-uplink/egress-deny/resource limits, exact Hyper-V/VSOCK peer binding, agent/build identity separation, frozen output, verified receipt/archive, quarantine on failure/restart and explicit cleanup confirmation.
- The reducer performs no hypervisor, socket, process, filesystem or network I/O. Its events are not authenticated evidence; a future broker must construct them from trusted host measurements and persist state in an independent monotonic journal. No backend/provider/VM/guest agent is configured and generated-code execution remains disabled.
- Local exact-checkout focused worker/anchor/publisher/security selection and broad factory/ZIP/file/backup regression results are recorded after the final run in `SESSION_HANDOFF.md`. Exact-head Windows/security, Android and bootstrap CI remain required for this new source SHA.

## 2026-12-07 — signed receipt verifier and VM lifecycle reducer exact-head acceptance (838ce711)

- Exact source SHA: `838ce7117c5c3040652c829673dc3139a263dd12`.
- Windows/security [run 47810908222](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47810908222): **1,680 passed, 17 skipped, 0 failed**. pip-audit: no known vulnerabilities; Bandit: no issues; actionlint passed. Windows source tests, packaged EXE startup and Setup installer passed.
- Android [run 47810908195](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47810908195): Gradle tests/lint/build and API 35 emulator MainActivity startup passed. Bootstrap [run 47810897722](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47810897722) passed.
- Windows Setup artifact 16056702100: outer ZIP `0480b91c660f6e164711b9625a96df06e68acd5e260e12341314be75952d09d9`; inner EXE `10aebe573631f2e980b942a04ba3060ee153976f719a5a9a48772a3b9a7a912d`; sidecar matched. Android Debug artifact 16054584360: outer ZIP `b6d7f9150985731a340fe5bc13de8b79880f99d436561eba0c77e6028d93a4cc`; APK `551757a6730875c950688c3a655a56b8f84d2b5a9963a15cf1ed8c43e46453b0`. Android unsigned Release artifact 16055916418: outer ZIP `15c402e50b61fc8c0dfbd59fc8d1b65a7be2dfebf19f65305a18cc1f1509a902`; APK `5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1`.
- Bootstrap checkout artifact 16055127199: outer ZIP `eee237a6f7a7104799b95799614e82df930f9257dda1f1399804f05ee608ec97`; embedded Git bundle `ede95d90d6bad250266c46ba00d54a9db9bd513b3cf9eaad64393912119ce86a`. Pinned wheelhouse artifact 16056105504 outer ZIP `1bb6c6c2778873ffaeab720699256d7014c56e95a4f66522f71dab7ed5b7800f`; all 39 wheel hashes passed.
- Local exact-checkout selections: focused **155 passed / 7 skipped**; broad factory/worker/ZIP/file/backup **502 passed / 7 skipped**. Compileall, pip check, launcher self-test, Node syntax and diff checks passed. Workflow cleanup retained six protected runs.
- Windows Authenticode and production Android signing were skipped. Emulator is not physical-device acceptance.

## 2026-12-07 — signed provider adapter conformance helper (published source; exact-head CI pending)

- Test-only signed client protocol and reusable helper cover exact signed read-after-write, stale CAS, 32-client artifact reservation races, full receipt chain, exact retry bytes, lost-response-after-commit reconciliation and timeout-before-commit.
- SQLite signer is a test double only. Local exact-base: focused **158 passed / 7 skipped**; broad factory/worker/ZIP/file/backup **505 passed / 7 skipped**; 10 isolated concurrency repetitions passed. Exact-head hosted CI is required after publication.

## 2026-12-07 — Exact-head Windows and Android acceptance (commit 4d627b6)

- Windows run: [47880733835](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47880733835) — success.
  - Python 3.11.9 full test suite: **1,686 passed, 17 skipped, 0 failed** (409.32 s).
  - Source startup self-test and packaged EXE `--self-test`: passed.
  - PyInstaller app-folder build and Inno Setup v6.0.0 installer: passed.
  - Installer SHA-256 sidecar created and verified against the EXE.
- Security job in the same run: pip-audit no known vulnerabilities; Bandit configured high-severity/high-confidence gate no issues; actionlint v1.7.12 passed; compileall passed. The Bandit report still contains lower-severity/medium-confidence findings below the blocking threshold.
- Android run: [47880733831](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47880733831) — success.
  - Gradle unit tests, lint, Debug APK and unsigned Release APK: passed.
  - Android 35 emulator startup smoke test: passed.
  - Signed Release artifact intentionally skipped because no signing key/secret is configured.
- Retention cleanup jobs [146850913389](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47880733835) and [146847533637](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47880733831) succeeded; only superseded completed duplicates were deleted. Active runs and the latest required green evidence were preserved.

### Verified artifact hashes
| Artifact | SHA-256 |
|---|---|
| Windows Setup v6.0.0 ZIP | `697863588d5ec7993c9890e4183a6d608a104dea376b6b972fe5918c4dd897a5` |
| Windows Setup EXE (inner file) | `cc3f3e7b3fe299e29da1e67d301d8cfecf488027069f3d4a197cab31984e3877` |
| Android Debug v1.8.10 ZIP | `5f0ae23392f06f3498400761e47408d26e01b1cc2ca3466a1d21161f8ff8ee15` |
| Android Debug APK (inner file) | `814a13435597c0df9df5559b3998ce64d010ecc491497c14c686bb9ddbb9c044` |
| Android Unsigned Release v1.8.10 ZIP | `54d123b6647d91113e7e57b849a9b8e0c739945dbb2573413fed23f9e6e54082` |
| Android Unsigned Release APK (inner file) | `5d2ad0679412589176a20aefedc703f32691b0532cea3ea098469d772d1b00a1` |

The earlier Windows failure on commit `1aee2a7` was one stale assertion about the six-run evidence window. Commit `4d627b6` corrected the test expectation; the retention implementation itself was not weakened or changed by that fix.


## 2026-12-07 — Exact-head local and hosted test evidence — `d94f7d1d6c74edb772e18bcd24746ee6b9b8b576`

| Scope | Result | Evidence boundary |
| --- | --- | --- |
| F3 source/anchor/lifecycle focused tests | 32 passed, 4 skipped | Exact clean checkout `d94f7d1d6c74edb772e18bcd24746ee6b9b8b576`; Python 3.13.5 |
| Factory, dependency catalog, worker, ZIP, file and backup regressions | 508 passed, 10 skipped | Exact clean checkout; Linux environment |
| Workflow cleanup retention tests | 16 passed | Exact clean checkout |
| Python compileall, launcher self-test, browser-extension JS syntax, pip check, diff check | Passed | Local container; no Windows GUI/Hyper-V claims |
| Synthetic bilingual lexical-memory probe | 12/12 | Synthetic lexical cases only; not real model or embedding quality acceptance |
| Full local Linux test suite | Timed out after 300s at ~13%, no final summary | Inconclusive; do not count as pass/fail |
| Hosted Windows full suite | 1,694 passed, 15 skipped, 0 failed | Run 47891912676, source-equivalent commit 370ddc |
| Hosted Android tests/lint/build/emulator | Passed | Run 47891912618; Debug and unsigned Release; signing skipped |

Windows Setup artifact 16090569869: 55,224,167 bytes, SHA-256 digest `3bdd8054d916b11cee8c476957d9a7e982500211c76d58529c7b2ae183599595`. Android Debug artifact 16091714780 digest `42f4e125c1b21c5cb2090de5ff2ba9677f4b86772799fbba27c1ccee253eafa4`; unsigned Release artifact 16091809685 digest `117b4121710e35c2db58be9928e25eaf0afb55fe82b10f4b085615ae807eb7af`. Artifacts are unsigned; no production signing acceptance.


## 2026-12-08 — T0/S0 local exact-checkout regression (hosted CI subsequently passed)

- Source base: `9985881935d822f37ac7247546df20b0c1a23ebd`; published source candidate: `e6bed6a8ddeaecebec95b7631c70cafce202dc95` on `codex/cognitive-development`.
- Focused T0/S0 plus existing provider-routing, workflow-graph, read-workflow, desktop receipt, factory receipt and recovery selection: **265 passed, 1 skipped, 0 failed** (10.45 seconds).
- Deterministic S0 baseline: **13 total / 13 passed / 0 failed**. It accepted 7 valid contracts and rejected 6 invalid contracts; blocked uncertain writes and missing write receipts; allowed uncertain read-only replanning; rejected completion without all terminal step receipts or without complete receipt-digest-bound goal evidence.
- `compileall`: passed for all changed Python modules/tests/tool. `pip check`: no broken requirements. `launcher.py --self-test`: passed. `git diff --check`: passed. Pinned wheelhouse SHA-256 verification: passed before installation.
- Full Linux suite attempt: did not complete within the 300-second local execution limit and showed 12% progress without a final summary. No full-suite result is claimed.
- Hosted Windows/security and Android exact-head workflows for `e6bed6a` were launched and pending at this checkpoint. No Windows-specific, Android physical-device, live provider, paid-service or F3 worker acceptance is claimed.


## 2026-12-08 — T1 source and repository provenance tests

- Added exact-host publisher allowlists, HTTPS URL constraints, bounded same-trust redirects, MIME/size/SHA-256/freshness checks, publisher identity, and provider source binding for docs, pricing/quota, terms, license and privacy. Source observations retain only metadata and a digest; raw response bytes are not stored or executed.
- Added GitHub repository trust checks for exact owner/repository allowlists, pinned commit revision, approved license, owner/revision verification, dependency-lock hash and resource/freshness limits. No source repository was downloaded or installed.
- Current focused regression selection: **307 passed, 1 skipped, 0 failed**. S0 deterministic baseline: **13/13**. Compileall, `pip check`, launcher self-test and diff checks passed.
- T1 source commit: `1480cec8f882c9c386bd1f465f71aafbc4a690e3`. It includes the bounded anonymous GET-only fetcher, repository lockfile digest bound to the pinned revision, and URL-only candidate-discovery boundary. Hosted exact-head runs are pending. Dynamic candidate discovery/search remains unimplemented and T1 is not accepted.


## 2026-12-08 — bounded GET-only source fetcher

- Mocked HTTP tests verify anonymous GET only, no auth/cookies/environment proxies/client certificate, TLS verification enabled, manual exact-host redirect validation, redirect-loop/count bounds, safe MIME, response-size and Content-Length checks, error closure and no raw-body retention. No live external request was made.
- Repository lockfile helper computes SHA-256 from bounded bytes and binds the digest to the pinned revision SHA; tests reject unapproved owners/repos, branch names instead of immutable revisions, unapproved licenses, missing/mismatched dependency lock hashes and oversized/stale observations.
- Final local selection: **304 passed, 1 skipped**; deterministic S0 baseline **13/13**.


## 2026-12-08 — URL-only discovery tests

- Mock search adapter returns only candidate URLs. Tests verify query/limit bounds, overfull result rejection, duplicate suppression, exact publisher-domain filtering before fetch, and that no title/snippet content is passed into the source pipeline. No concrete search backend or live search request is enabled.
- Current local regression: **307 passed, 1 skipped**; S0 baseline **13/13**. T1 exact-head Windows/Android/bootstrap runs: `47999488033`, `47999488006`, `47999483216` pending/in progress.

## 2026-12-08 — SearXNG search adapter and S1 runtime-contract integration

- Exact source head: `8d85d7c9ffebc77b4f78f0f96d1d8da16868ab19` on `codex/cognitive-development`.
- T1 tests cover owner-configured exact-host HTTPS endpoint validation, strict SafeSearch GET parameters, redirect rejection, JSON-only content type, content-length and streamed-byte bounds, malformed JSON, excessive result counts, query/limit bounds, privacy-safe exception messages, response/session cleanup, URL-only extraction and exact publisher/terms-domain filtering before fetch.
- S1 tests cover deterministic goal/task IDs, bounded receipt criteria, read-workflow contract projection before and after execution, mixed-DAG contract projection, concrete read-tool receipt-name mapping, create-folder tool-receipt verification, and refusal to resume an `unverified` run even when no write receipt is pending.
- Focused regression selection on the exact checkout: **425 passed**. The final S0/S1-focused subset also passed. Deterministic S0 contract baseline: **13/13**. `compileall`, `pip check`, `launcher.py --self-test` and `git diff --check` passed.
- Hosted CI for `8d85d7c`: Windows full test suite, packaged EXE self-test, installer build and dependency/static-security audit passed; Android build/smoke passed; exact-checkout bootstrap bundle and pinned wheelhouse checksums passed; retention cleanup passed. Windows artifact ZIP SHA-256 `359705c3a2b594d0ffd85f33229c497b1ab3de47950c2e796d6246d5bca27e3f` matched the artifact digest; embedded EXE SHA-256 `659ca73fef9242dc72044bd1e755a818252229e232f56ae1a405fae4286650b2` matched its sidecar.
- All SearXNG transport tests use mocked HTTP responses. No external search query was sent, no endpoint was configured, and no provider account, paid fallback or third-party code was activated.

## 2026-12-10 — S1 bounded app read iterations
- Exact base `2771e1a4ff3369dc4c9fd17f63aefc0ad35049aa`, verified clean checkout and pinned offline wheelhouse. Python 3.13.5.
- Focused initial selection: 305 passed. Final selection: 493 passed, 1 skipped, 0 failed (27.44 s): test_read_workflow.py, test_smart_agent_v160.py, test_task_contract.py, test_agent_workflow.py, test_workflow_graph.py, test_remote_service.py, test_desktop_ledger_transitions.py, test_capability_registry.py, test_source_validation.py, test_read_only_fetcher.py, test_searxng_search.py, test_model_tool_contract.py, test_read_graph.py, test_workflow_v490.py, test_inventory_continuation_storage.py, test_facebook_planning_recovery.py. Command: PYTHONPATH=src python -m pytest -q tests/<listed files> in isolated offline dev venv.
- S0 baseline 13/13; compileall, launcher --self-test, pip check and git diff --check passed. Full local suite not run.
- Regression covers invalid repeat counts/types, expansion budget, collisions, cycles, non-allowlisted writes, success dependency ordering, failed iteration skip, impossible completed receipt sets, checkpoint failure before/after dispatch, preview and reapproval after interruption using actual SQLite ledger. Tool outcomes simulated.
- Prior exact-head Windows 48024549456, Android 48024549435, bootstrap 48024540096 passed for the base. New commit requires fresh CI; no physical-device, live model or production acceptance claimed.


## 2026-12-14 — S1 goal-bound encrypted receipt payload primitive

- Restored exact clean base 55ac61132a81df7658da351cf21e2d87660cb04c from bootstrap run 49163302392, checkout artifact 16696528676 and wheelhouse 16696503777. Both outer SHA-256 digests matched GitHub metadata, inner bundle and wheel checksums passed, git bundle verify and HEAD/tree c2e401ff6c0fa1395d455a15bc11aa4f813b5917 confirmed. Offline Python 3.13.5 environment installed from verified wheels. Base Android run 49163310233 succeeded; Windows 49163310236 still in progress at last check.
- Added version-2 authenticated receipt payload primitive in existing read_branch_payload.py: encrypted canonical goal, approved goal digest and existing validated receipt chain; separate session/run-bound AEAD context rejects cross-version downgrade. Caller must supply the exact independently approved goal and plan. Tampered identity, criteria, constraints, digest, envelope and ciphertext fail closed; no approval, storage/controller integration, completion or dispatch is enabled. Version 1 remains unchanged for existing inert adapter paths.
- Local exact-base-plus-patch: 168 tests passed, 0 failed/skipped across goal payload, legacy payload, branch goal evidence, branch store, receipt, plan, predicate and task contract. S0 baseline 13/13, pip check, compileall and diff check passed. A broader regression invocation timed out before the final result; it is NOT counted as passing. Source/test Git blobs 12052fe716873ac01c5217c0f67baa927559f8b5 and 225bb4f1f6ffc939ca4ca6b8a32c6e619d09a767 match locally tested bytes. Fresh exact-head CI is required.
- **Next:** finish broader regression in bounded groups and check latest Windows/Android CI; wire v2 goal and digest into encrypted preview claim and transactional SQLite branch run creation/append/read, with explicit goal-bound approval and no legacy fallback. Add atomic criterion finalization and interruption, consent, lock, cancellation, downgrade and stale-approval tests before connecting the existing dispatcher. Keep conditional execution disabled, F3 and all final gates open; PR #8 Draft, main unchanged.


## 2026-12-14 — S1 goal-bound preview and transactional receipt store

- Restored clean exact base 068179ea3070e7000b3e93a14aec0e150372fbd6, bootstrap run 49164102183, artifact 16696739114, archive SHA-256 f838aef5b6a22eb5c746cf8bd2722077e6a1f831ecce967a3ed8aecbcfb2af15, inner checksum, git bundle verify and HEAD/tree e9f1dff8f26c86d6e3f9a2307ce7c24c2fc34d08 verified. Reused existing offline Python environment.
- The existing encrypted pending preview optionally binds the exact GoalContract and goal digest. Claim requires both independently approved plan and goal, exact matching preview identity, and consumes the preview in the same SQLite transaction as creation of a v2 encrypted run. Read, append and retire authenticate that same goal/digest; v1 and v2 do not fall back to one another. Legacy plan-only adapter remains inert for compatibility. No controller, dispatch, final done state or tool registration enabled. Caller still must prove explicit owner approval, current privacy/consent and safe dispatch lifecycle; whole-profile rollback is not solved.
- Local exact-base-plus-patch: 172 branch/store/payload/goal/contract tests and 65 disjoint read workflow/desktop ledger/browser transport tests passed (237 total, zero failures/skips in completed groups). pip check, compileall and diff check passed. Larger remote/workflow regression invocation timed out without final result; not counted. Source/test blobs 3a8297d21961cea741a9fcf17ee75055a746ac5e and 1c8c2d22f6d6b4574fc50b3b35c36ed37f5d017b match local tested bytes. New exact-head CI required.
- Base Android run 49164106832 failed in :app:prepareBundledFemaleVoice with HTTP 429 Too Many Requests (job 151239528888); Windows run 49164106307 was in progress. Do not count Android as green; diagnose pinned voice-model download/cache reliability without disabling integrity or acceptance checks. Avoid redundant old-head runs when fresh CI is due.
- **Next:** finish broader regression in bounded groups, check latest CI and resolve Android voice-download rate limiting if persistent. Implement atomic terminal criterion evidence/finalization using the authenticated goal-bound run, explicit success/failure semantics, tests for interrupted writes, replay, consent, lock, tampering, and completion readback. Then integrate trusted reviewed UI approval and cancellation boundary before any conditional dispatch. Keep PR #8 Draft and main unchanged; all mandatory final acceptance gates remain open.


## 2026-12-14 — S1 authenticated atomic goal finalization

- Restored exact clean base 5cc195b5db3d6a314fa06876d7aa12f45c567113 from bootstrap 49164632493, checkout artifact 16696389603, archive SHA-256 a5157c2636665edcd53788eb27ae2eee11ff632b9c9233881d1f4eb00af5c6a6, inner bundle checksum and git bundle verify passed; HEAD and tree 2d2196b9efc9192d5e44566e7b722c38ac9aebdd confirmed. Reused offline Python 3.13.5 test environment. Base Windows 49164637681 (including dependency/static security job) and Android 49164637548 both succeeded; earlier voice download HTTP 429 did not recur. No platform issue workaround or retry added.
- Added canonical encrypted v3 terminal payload with independently revalidated criterion evidence and explicit done/failed outcome. Atomic compare-and-finalize requires the goal-bound v2 chain, expected tail, complete receipts, matching plan/goal and authenticated owner profile. SQL projection, evidence and outcome checked on readback; no fallback to resumable payloads; memory revocation stops terminal projections and removes encrypted evidence. Concurrent finalization, stale tail, transaction rollback, altered state/projection/ciphertext/goal, incomplete/unknown, lock-generation change and reopening tested. No new dispatcher or approval authority. The future trusted controller must establish no active dispatch, actual approval, and rely on authenticated readback rather than generic SQL metadata; whole-profile rollback and security-manager lock/commit race beyond current API remain outside this primitive.
- Local exact-base-plus-patch, two disjoint pytest groups: 183 branch/goal/receipt/predicate/contract tests and 73 read-workflow/desktop-ledger/browser-transport/security tests, **256 passed, 0 failed, 0 skipped**. pip check, compileall and staged diff check passed. Source/test Git blobs 2ed16d2b437639a906025bcdcd9b61794c5570d3, 91a74da704e830399630688a776cbd00eb55fbab, 700b22724b0198ccb343ba79b39a3d7d336a662e, 47c822d5d326177413334bc2ae2afd606552af1e match locally tested bytes. Full suite not rerun locally; fresh exact-head CI required.
- **Next:** bind actual trusted reviewed UI/transport approval to the goal-bound preview and controller lifecycle, require authenticated terminal readback before reporting success, implement cancellation and missing-payload retirement with no duplicate dispatch or automatic replay. Add bootstrapped integration and privacy/restart tests before enabling conditional dispatch. PR #8 remains Draft, main unchanged; all mandatory final acceptance gates remain open.


## 2026-12-14 — S1 reviewed goal display, exact cancellation and Windows collection fix

- Restored exact clean base af045626173ec26660f17a238645cce8c7f08d38 from bootstrap 49165850460, checkout artifact 16698196104. SHA-256 52653384be7cf8700dc6a64f2d6688f2e001388432a86922a30d478c89c474cf, inner checksum, git bundle verify and HEAD/tree 2409d675e7679808d09e561fbaad1246454a8e83 verified. Reused pinned offline Python 3.13.5 environment.
- Base Android 49165855014 passed, Windows 49165854967 failed during test collection (job 151245101502): test_branch_finalization.py imported a sibling test module under pytest --import-mode=importlib. Dependency/static security job passed. Moved the shared fixture into tests/conftest.py with a unique name and removed cross-test module import; tests remain intact. Do not count the old Windows run as green.
- Desktop review now validates and displays exact goal digest, criteria and constraints along with the plan, escaping control characters that could misrepresent review labels. Goal-bearing previews stay local: remote transport sends only a disabled-review notice, with no approval token or raw goal. Existing legacy plan-only review unchanged. Cancellation from the desktop review uses displayed signature and session identity, checked and deleted transactionally against the encrypted pending action. Stale/replaced, wrong-session, already claimed and non-branch requests are not cancelled; failed deletes roll back. No dispatch, conditional execution or new approval authority enabled.
- Exact-base-plus-patch local tests with the same --import-mode=importlib as Windows CI: 261 focused branch/contract/workflow/review/ledger/security tests and 2 disjoint remote preview tests passed (263 total; 171 other remote tests deselected). pip check, compileall and diff check passed. Full suite, actual Windows execution, physical-device and independent review not claimed. All nine published source/test blobs match locally tested files (fixture EOF whitespace cleanup only after tests). Fresh exact-head CI required.
- **Next:** check fresh Windows/Android CI, complete reviewed approval/controller lifecycle and missing-payload retirement, integrate the bounded read dispatcher only after restart/revocation/cancellation/identity/goal evidence tests. Keep authenticated readback mandatory and conditional execution disabled until integrated acceptance passes. F3, independent review, physical device and remaining F/T/S gates still open. PR #8 Draft, main unchanged; no premature merge.


## 2026-12-14 — S1 trusted reviewed-signature claim adapter

- Restored clean exact base 1e180f56f35e27bb19723da24a8d2093d1618093 from bootstrap run 49166558417, checkout artifact 16698043068. Verified archive SHA-256 e03c34feb4c14ffac69a5de4b3b1f7f76a349219cbab13314480e0f54cf30dd5, inner bundle checksum, git bundle verify and HEAD/tree cfe6bfe5056120eaa2271a3b249a26a9d4b46bb9. Reused existing offline Python 3.13.5 environment. Base Windows 49166563800 and Android 49166563859 were both in progress at the last check.
- Added a non-dispatching trusted-reviewed-signature claim adapter: the only callback inputs are session identity and the exact signature of the owner-reviewed preview. The encrypted plan, goal and digests are reconstructed and verified inside the existing SQLite claim transaction, not supplied by the callback/model. Legacy plan-only review is rejected by this adapter. The existing low-level adapter remains available for inert tests. Explicit owner click verification and no-active-dispatch checks are responsibilities of the future trusted controller; this change does not enable or wire the desktop approval button, expose a tool, or dispatch any action.
- Exact-base-plus-patch local pytest --import-mode=importlib: 55 reviewed claim/store/finalization tests, 189 branch/payload/predicate/goal/workflow/review tests, and 32 desktop ledger/gate/security/browser-transport tests. **276 passed, 0 failed, 0 skipped** across disjoint groups. Tests cover exact binding, replacement, wrong session, single-use concurrency, legacy rejection, transactional rollback, cancellation, reopen, re-unlock, expiry, consent revocation and privacy. pip check, compileall and diff check passed. Source/test blob IDs 22b77f148c28997164c8591bee0be09275a36725 and 2a9b36af0aa6269b44dd13eb2f8aaef5c8dd30f5 match local tested bytes. Full suite, physical devices and independent review not claimed; fresh CI required.
- **Next:** verify fresh CI and implement explicit owner-reviewed retirement for missing authenticated payloads (never certify success), then integrate the trusted local UI/controller lifecycle with no active duplicate dispatch, cancellation and authenticated terminal readback before any conditional execution activation. Keep all mandatory F/T/S acceptance gates open, PR #8 Draft and main unchanged until full canonical acceptance.


## 2026-12-14 — S1 explicit reviewed retirement of missing branch payloads

- Restored exact clean base 92df8cdedbd369008a6879467202ca90c593339b from bootstrap run 49166988580, checkout artifact 16698316345. Verified archive SHA-256 0de87b911bf9c9ce977be2a7c430980de04cdb100bd1fe81d08f08613926ce8a, inner bundle checksum, git bundle verify, HEAD and tree cacb5047b6bbc464ab0669811891492db3b28faf. Reused existing offline Python 3.13.5 environment. Base Android 49166993996 passed; Windows 49166993993 was in progress at last check.
- Added bounded local recovery review and transactional retirement adapter for active conditional-read runs with a genuinely absent encrypted payload. Exact session/run/state, graph/projection, DB epoch and unlock generation bind the displayed snapshot; the signature is a stale-review guard, not authorization or authenticated past execution evidence. Only authenticated owner profile, non-private consenting session and known bounded read-only projection qualify. A restored or corrupt-but-present payload, replacement, changed projection or identity, revoked consent and stale review are refused. Explicit retirement marks the run stopped, clears its graph and marks every projected step unknown, without certifying success, retrying or dispatching. New work requires a new preview. Controller must ensure no active dispatcher and obtain explicit local owner confirmation before invoking the adapter; no UI or execution activation in this batch.
- Exact-base-plus-patch local pytest --import-mode=importlib: 289 passed, 0 failed, 0 skipped across 19 branch, receipt, goal, review, contract, workflow, ledger, transport and security test files (includes 13 new missing-payload tests). The focused 13-test invocation was also green, not double-counted. pip check, compileall and diff check passed. Source/test blob IDs f6568f59dacf80e3b2e11cde356dbbf192c46847 and 8d2d9fc41f841c4ff20d2f35e37ace6d06c28897 match local tested files. Full suite and physical-device/independent review not claimed; fresh exact-head CI required.
- **Next:** verify fresh CI; integrate trusted desktop review/controller lifecycle, including explicit missing-payload retirement, no active duplicate dispatcher, consent/lock boundaries and mandatory authenticated terminal readback. Then implement and test the bounded conditional read execution path, including no replay after interruption. Corrupt-but-present payload recovery remains fail-closed pending explicit design. All required F/T/S and final security/device gates remain open. PR #8 stays Draft, main unchanged until full canonical acceptance.


## 2026-12-14 — S1 bounded reviewed branch execution integration

- Restored exact clean base e82c5438f34e622926da6d047b80f4c59bc349a6 from bootstrap 49167740804, checkout artifact 16698204727. Verified archive SHA-256 7f83f2fd8dc56b1fb72d86053ce59170909fbdf4e036b1401651c6f0a3fa9788, inner bundle checksum, git bundle verify, HEAD and tree 9284198d1e6eb776b250bbb55734082148b249e1. Reused offline Python environment. Base Windows 49167747786 and Android 49167747793 both succeeded.
- Added bounded reviewed runner integrating single-use authenticated claim, normalized read-only plan, conditional receipt decisions, durable compare-and-append before/after dispatch, current profile/consent/session guard, and atomic goal finalization with authenticated readback. A process-wide nonblocking slot serializes this runner and its missing-payload retirement wrapper. No old-run resume or automatic replay. Exceptions/invalid results stop uncertain execution, and cancellation/revocation or mismatched checkpoint prevents further dispatch. Raw tool text is not persisted or returned. The local callback must represent explicit owner review; cancellation cannot interrupt an in-flight read. The guard/check-to-call interval and cross-process/other-dispatcher coordination need review before activation. No model registration, UI wiring or live provider access in this batch; tested injected read callbacks, not real platform dispatch.
- Exact-base-plus-patch local pytest --import-mode=importlib: 267 passed, 0 failed/skipped across branch, predicate, task contract, read workflow and review tests (10 new runner tests; 267 unique tests collected). pip check and compileall passed; diff check passed for tracked files. Source/test blob IDs 16e86fb913f31f94aece71315c66e08f952fe8ec and b9efe9f4f9449772ba679dd3f60304c9935749f7 match tested files. New exact-head CI required; no full-suite or physical-device acceptance claimed.
- **Next:** integrate the trusted local UI/controller with the reviewed runner and missing-payload retirement, ensure real dispatcher and session cancellation share the same exclusion boundary, distinguish actual read rejection from exceptions swallowed by ToolRegistry, supply transient result presentation without leaking goal or output, and exercise actual bootstrapped local tool path. Review the check-to-dispatch and profile-generation race before enabling the UI. Then complete S1 acceptance and resume remaining F/T/S gates. PR #8 Draft; main unchanged until full canonical acceptance.


## 2026-12-14 — S1 strict bootstrapped local controller dispatch

- Restored clean exact base 905c4b7bfdab80e58dfda30d938131454e832eef from bootstrap 49168815159, checkout artifact 16699276892. Verified archive SHA-256 5e42922c42ff5db26a44785baf1873cad1d9b533b9fe6ac70497ce260977d8cb, inner bundle checksum, git bundle verify, HEAD and tree d78d9fce8168a2398efc54508bf2a477c74700d0. Reused existing offline Python environment. Base Windows 49168819198 and Android 49168819195 both succeeded.
- Added trusted local-controller entrypoint using the real bootstrapped ToolRegistry's four exact local read implementations. It refuses nonempty arguments and unexpected implementations, reads cached Facebook status without the v260 live-check wrapper, distinguishes app-status backup exceptions from confirmed results, discards raw result text and retains only authenticated goal evidence. Normal registry dispatch shares the runner's process-wide nonblocking slot; final persisted check plus bounded read share the DB instance lock, with no transaction held across the call. Same-instance consent writes cannot interleave between that check and read. This is not a new model tool or mobile callback. Existing UI remains disabled until explicit reviewed click, cancellation/recovery, privacy and presentation integration are tested. Cross-process and independent background actions are not covered by the process slot; security-manager generation or cancellation can still change during a read, and the post-check stops subsequent dispatch and certification. Goal criteria prove successful reads, not the semantic truth of arbitrary result text.
- Exact-base-plus-patch local tests using pytest --import-mode=importlib: 254 passed in branch/receipt/store/goal/workflow/review/controller groups, plus 33 disjoint desktop-ledger/browser-transport/advice/security tests (287 unique passed, zero failed/skipped). Focused runner/controller tests also passed, not double-counted. Fresh-interpreter integration exercises actual configure_application patch stack and real controller/registry with synthetic local cached status and backup fixtures; no live provider or device execution. pip check, compileall, staged diff check passed. Source/test blob IDs c5b6f2fbc67520981ae1447dbee35707067d2d72, faa1ddebf1ae82840df37997cf3a7f01c2f6001d, 46787ed03b44e141e4cd91f6d28f792cc406675d, bc55bc6c6d8af6fcb3e907e4880f030540550e43 match locally tested bytes. Fresh exact-head CI required.
- **Next:** wire exact displayed desktop goal review to this local-controller entrypoint with explicit click, current session identity and cancellation generation; show a transient outcome without raw data in chat history or model/relay, and connect explicit missing-payload retirement. Test actual bootstrapped desktop UI, no duplicate dispatch, cancellation and interrupted recovery. Preserve disabled status for remote/legacy previews; do not activate until reviewed acceptance tests pass. Then complete S1 and remaining F/T/S acceptance gates. PR #8 remains Draft, main unchanged.


## 2026-12-14 — S1 desktop reviewed-read approval and cancellation

- Restored clean exact base 20e6864203d972c9a4a4f9c1ca4b87c52a822e03 from bootstrap 49171886305, checkout artifact 16700326617. Outer SHA-256 e66bf67a8b203900377469f60ec1d316d47053910866a38df68c0de964af2b06, inner bundle checksum, git bundle verify, HEAD and tree e69eff4776c52051a44cb5cfa5a3f47a699e8a0c verified. Initial clone with branch option failed because the bundle exposes remote-tracking refs; restored via detached exact HEAD instead. Reused offline Python environment. Base Windows 49171890001 and Android 49171889971 both succeeded.
- Wired the shipped text-first desktop review button to the strict local branch controller. Only a valid goal-bound preview displayed for the current session with an exact signature can start the worker; stale, malformed and legacy previews remain non-executable. A separate cancellation event, busy gate and main-thread result queue prevent a second approval, stop subsequent reads after cancellation, and avoid forwarding approval through chat/model/relay. Terminal status is transient and contains no raw tool text. Remote and older review surfaces retain the disabled default. No automatic replay; an in-flight read cannot be forcibly interrupted. No new provider or device access.
- Exact-base-plus-patch local run with Xvfb: PYTHONPATH=src xvfb-run -a /tmp/yaa-env/bin/python -m pytest --import-mode=importlib -q tests/test_*branch*.py tests/test_read_predicate.py tests/test_task_contract.py tests/test_read_workflow.py tests/test_review_voice_v270.py tests/test_workflow_v490.py — 286 passed, 0 failed/skipped in 23.40s. Two new actual bootstrapped Tk tests cover displayed goal, stale replacement, duplicate click, real local dispatch, absence of chat-history writes, legacy disabled and cancellation during a synthetic cached read. A focused 11-test run also passed; not double-counted. pip check, compileall and staged diff check passed. Source/test Git blobs 2cde962a1f6876244af895c133c8a830445e5784, 4c21650391c5b6f85ebb8b941d3baf61d437e170 and 277bf5e33a2ad5cde5e5c743c4807e1976874849 match tested files. Fresh exact-head CI required.
- **Next:** wire explicit reviewed retirement for interrupted/missing payloads and owner-visible local recovery, test close/session switch, revoked consent and post-completion status presentation; review process-level coordination and remaining S1 integration/acceptance. Then resume outstanding F/T/S, independent security and physical-device gates. Local Tk testing on Linux/Xvfb is not physical Windows device acceptance; no project-completion or production-readiness claim. PR #8 remains Draft, main unchanged until full canonical acceptance.


## 2026-12-14 — S1 desktop missing-payload recovery and Windows test isolation fix

- Restored exact clean base 623487ad408292132b0ebc8c5e4936da96efd013 from bootstrap 49173890799, checkout artifact 16701690619. Verified outer SHA-256 4a6feccc4d30435aa78c9bf4b5c9c05261847e02b2b578ab80507a3079a5216b, inner bundle SHA-256 2e6e59ad667544dc246b5b6c5b807d28533d3852818a28fb203407f8058c5a50, git bundle verify, HEAD and tree e6986beca349bb3e6b00320aa13c90144af398bd. Reused offline Python 3.13.5 environment. Base Android 49173895424 and Windows static/security job passed; Windows current tests failed (49173895320, job 151270824281: 13 failed, 2039 passed, 16 skipped). One failure was the legacy fake Chat lacking the new branch-cancel attribute, and 12 were SmartAgent tests affected by process-global application patches installed by the new desktop tests.
- Fixed legacy send compatibility with getattr, keeping the normal initialized cancellation guard. Moved real Tk test cases into an explicitly selected helper file and run each in a fresh pytest subprocess, so bootstrapping cannot modify later unit tests. No test assertions or security checks removed.
- Added a local desktop recovery button and explicit confirmation dialog for the single unresolved conditional run with a genuinely missing encrypted payload. Review and retirement share the local runner slot; an exact snapshot is rechecked after confirmation. Busy, wrong-session, stale, absent/ambiguous candidate or present payload are refused. The stopped record has unknown outcomes; no replay, success certification, model call or chat-history write. Present but interrupted/corrupt payload recovery remains unavailable through this UI and needs its own authenticated design. This is not physical-device acceptance.
- Local exact-base-plus-patch: reproducer including all affected tests 19 passed, expanded recovery/failure group 33 passed, and sorted CI-order regression selection under Xvfb / pytest --import-mode=importlib **304 passed, 0 failed/skipped** (the first two groups overlap and are not added). A separate deliberately non-CI-order selection placed the existing test_workflow_v490 before test_smart_agent_v160; it produced 12 failures and 292 passes because that older test module also installs process-global patches. The CI-order rerun passed; arbitrary test-order isolation of older modules remains open. pip check, compileall and staged diff check passed. All five source/test blobs match the exact local tested bytes. Full suite not rerun locally; fresh exact-head Windows/Android CI required.
- **Next:** verify exact-head CI, then implement explicit authenticated retirement for interrupted present-payload runs (and safe handling of corrupt-but-present payloads without replay), complete close/session-switch/consent tests and S1 acceptance. Continue remaining F/T/S gates, independent F3 security review and physical-device acceptance. PR #8 remains Draft and main unchanged until all canonical acceptance conditions are met.


## 2026-12-14 — S1 authenticated interrupted-read recovery

- Restored clean exact base 70dcb8cc9b8708f5019deddf1749f5e2ed88f9fc using bootstrap run 49176057078 and checkout artifact 16701863151. Verified outer SHA-256 48a6fec0c56232a1f7c9209b69c58077041afe8cbf1bf92c82733359641ef51e, inner bundle checksum, git bundle verify, HEAD and tree 0a119c268b572fa09adcc3519731ad3e29eb75ce. Reused existing local offline Python environment. Base Android 49176062149 succeeded; Windows 49176062098 was still in progress at the last check.
- Added authenticated local review and transactional discard for unresolved conditional reads with a present valid encrypted v2 receipt payload. Reconstructs and validates the goal-bound plan, receipt chain and projection; binds the review to the exact encrypted bytes, plan, run/session and current unlock generation. Requires explicit owner confirmation and shares the existing local dispatch exclusion. Retiring marks every step unknown, removes the payload and graph, and never resumes or certifies success. Stale, corrupt, changed, revoked, busy and ambiguous records fail closed. Missing-payload recovery remains a separate path; no automatic deletion of corrupt present payloads. Updated the desktop confirmation to disclose removal of remaining evidence. A new reviewed preview is required for later reads.
- Local exact-base-plus-patch: 176 passed, zero failures/skips in the completed branch-related regression group under pytest importlib mode and Xvfb. The focused 25-test recovery run also passed (overlap, not double-counted). A broader mixed suite exceeded its 55-second execution limit, so it is not counted as a completed pass. pip check, compileall and staged diff check passed. Six source/test Git blob hashes match the exact local tested bytes. Fresh exact-head CI required; physical device and independent security acceptance not claimed.
- **Next:** verify fresh exact-head CI, then complete S1 lifecycle tests for window close/session switching and explicit corrupt-payload recovery design (fail closed until safe). Review remaining F/T/S acceptance gates and actual devices before integration. PR #8 remains Draft, main unchanged until full canonical acceptance.


## 2026-12-14 — S1 desktop lifecycle and terminal display verification

- Restored clean exact base 9f4f04b78d58a30f8ae7c124a644d526938bd921 from bootstrap 49176803638, checkout artifact 16701509278, outer SHA-256 00d344af3e552862277f69ea77b812c3bf1148a3c8dbbba3228312a66efb4a2e, inner bundle checksum, git bundle verify, HEAD and tree f44db685ac45b7fa6f57de0a383c452c42c30538 verified. Reused existing offline Python environment. Base Windows 49176807975 and Android 49176807980 both succeeded.
- Terminal UI display now reauthenticates the same reviewed goal/plan and finalized receipt evidence against the exact original local review snapshot and approval-time unlock generation. A worker-completed result is not sufficient if consent is revoked, the profile changes, the ciphertext or ledger projection changes, or the session differs before display. Such outcomes are unverified, not success. The local UI queue carries the local review snapshot and typed result only in memory; no raw tool output is exposed or added to chat/model/relay. Existing cancellation remains non-replaying.
- Added eight display-verification cases and two isolated Tk lifecycle cases: closing an active chat prevents the next read, and replacement chat receives no old status or data; consent revocation after finalization but before polling suppresses success. Test with synthetic cached read; no physical Windows or Android device test claimed. Corrupt present-payload recovery remains fail-closed; no automatic discard.
- Exact-base-plus-patch local tests with Xvfb and pytest --import-mode=importlib: 14 focused passes, then **290 passed, 0 failed/skipped** in the broader completed branch/contract/predicate/workflow/review selection (14 overlap, not double-counted). Command: PYTHONPATH=src xvfb-run -a /tmp/yaa-env/bin/python -m pytest --import-mode=importlib -q tests/test_*branch*.py tests/test_read_predicate.py tests/test_task_contract.py tests/test_read_workflow.py tests/test_review_voice_v270.py. pip check, compileall and staged diff check passed. Five source/test blobs matched tested bytes. Fresh exact-head CI required.
- **Next:** verify fresh CI, design explicit bounded corrupt-present-payload recovery that cannot certify or replay execution, complete remaining S1 acceptance and remaining F/T/S gates. Independent security review and actual platform/device acceptance still required. PR #8 remains Draft; do not merge to main until the full canonical acceptance is met.

### S1 — Quarantine on authentication failure

Source base eccc4e7cd5f44517c13421ea817edcad9d19fdb1 plus this patch, Linux with virtual X display and requirements-dev.txt. Initial focused wrapper expected one pass but received two. Split the parametrized desktop cases into separate subprocesses.

- `PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_*branch*.py tests/test_read_predicate.py tests/test_task_contract.py tests/test_read_workflow.py tests/test_review_voice_v270.py` — 298 passed, zero failed/skipped.
- After adding three privacy deletion cases, `PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_interrupted_branch_retirement.py` — 18 passed, zero failed/skipped, 15 overlapping.
- `PYTHONPATH=src python tools/evaluate_task_contract_baseline.py` — 13/13. `python -m pip check`, `python -m compileall -q src tests`, `git diff --cached --check` passed. New hosted checks, independent security review and devices unverified.

### 2026-12-14 — S1 state disagreement
Base a1daafde249b5c38263ffd654bc40b541deb293e plus this patch. Linux, virtual X display, synthetic data.
- `PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_*branch*.py tests/test_read_predicate.py tests/test_task_contract.py tests/test_read_workflow.py tests/test_review_voice_v270.py` passed 308, failed 0, skipped 0 (includes 26 initial focused cases).
- `PYTHONPATH=src python tools/evaluate_task_contract_baseline.py` passed 13/13. `python -m pip check`, `python -m compileall -q src tests` and `git diff --cached --check` passed.
- Prior main GitHub artifact digests reported by the API: Windows 835c091d2a2040a47f34e3dcc96ccf120d4ae862fc42971a238b9684bdecde8e, Android 6d7741eca859ecad4c756d4c2876c0409725591ec6d718efaeb0ba477eb56971. Fresh CI required for this patch.

### S1 history and T2 — 2026-12-14
Base 7c642dda0cd328defa5587bc301734fe64d95596 plus local changes, Linux Xvfb. Initial history tests called a nonexistent lock method. Corrected to exercise a locked SecurityManager.
- `PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_*branch*.py tests/test_read_predicate.py tests/test_task_contract.py tests/test_read_workflow.py tests/test_review_voice_v270.py` — 320 passed, 0 failed/skipped.
- `PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_capability*.py tests/test_source_validation.py tests/test_searxng_search.py tests/test_read_only_fetcher.py` — 121 passed, 0 failed/skipped.
- `PYTHONPATH=src python tools/evaluate_task_contract_baseline.py` 13/13, `python -m compileall -q src tests`, `python -m pip check`, `git diff --cached --check` passed.
- Prior main artifact digests, GitHub API only: Windows 91ff2598a1f3616f5f7f57cccfb97ddb2a9c34e7c23fb2bac5886a6b1437dc0c and Android dabee0cd61db69d567aa8c2bd61fce4647514fc5d20bcd846a2822871d393cf5.

### 2026-12-14 — T2 and artifact checks
On debef0f96b55ff2da777f016d612fe992fa027f8 plus changes, Linux Xvfb:
- `PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_capability*.py tests/test_source_validation.py tests/test_searxng_search.py tests/test_read_only_fetcher.py --tb=short` — 136 passed, 0 failed/skipped.
- `PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_verify_uploaded_artifact.py tests/test_cleanup_workflow_runs.py tests/test_packaging_branding_v143.py tests/test_text_first_v300.py --tb=short` — 36 passed, 0 failed/skipped.
- Prior main API metadata only: Windows artifact 16720449199 SHA256 ed002e2913a5b2bbd2a39ce90ec7ed0c0c2feb89c21f46c2621fe6d8169e3cd8, Android artifact 16720459317 SHA256 23aac81276837eed850c5e97a0a8d13dc189e056fcd539063879ffd28a8bf158. Hosted evidence required for new download steps.

### 2026-12-14 — Scoped quota and discovery
Base cfccf669b7464b8500e4a02e67e7543834d26b70 plus patch on Linux. `PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_capability*.py tests/test_source_validation.py tests/test_read_only_fetcher.py tests/test_searxng_search.py --tb=short` passed 155, failed 0, skipped 0. `python -m compileall -q src tests`, `python -m pip check` and `git diff --cached --check` passed. No live billing or provider calls.

Prior main hosted verification succeeded for Windows installer artifact 16721389681 (archive SHA256 0a77c0a341e2cad2ad83ee2d93fc40bdffc3855e804a4902947a80cd5f05ddf5) and Android debug artifact 16722851631 (archive SHA256 8db63083ecace845270a4f13e6775ddebed0a49fd9ef369222beaa03e04ee018). The signed Android step was skipped.

### 2026-12-14 — Translation adapter
Base d3c1378976812514253f704a3c136a6f641bbae2 plus patch. Reviewed DeepLcom/openapi commit 2b5e50f83888960923bf7c842e75ef2dbf309e96, openapi.json Git blob f1029f7003e08ce82c3322bd3f6d9ad97f594ee2. No live service requests.
- `PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_translation_adapter.py tests/test_capability*.py tests/test_source_validation.py tests/test_read_only_fetcher.py tests/test_searxng_search.py --tb=short` — 192 passed, zero failed/skipped including six synthetic Tk dialog cases.
- `python -m compileall -q src tests`, `python -m pip check` and `git diff --cached --check` passed.
- Prior main downloaded files verified on their build runners. Windows artifact 16724416150 archive SHA256 6b67974df0847d47e457c1e62eb66b71e6a370bb0aacfb0e03eaf614bdf0ca44 and Android artifact 16722764095 archive SHA256 6e4a28854868d503e68ad778a1250d3f8043d7e3aa1548f4a32d4ec5b93a4733.

## 2026-12-14 — T3 draft review and translation setup

On main 5f86c226405915baa06f0f2565c64f937bac3da7, Windows run 49231346314 artifact 16725717322 SHA256 1d77db26eb75be9644ea55c970a717952d72b07721939327bdd0b69987f8a678 and Android run 49231346374 artifact 16725905171 SHA256 f7eefd0fad703e478a973479bd03d10509fe452a45338a3e01790fa55806a16c passed hosted verification. Local T3 development checks under Xvfb with PYTHONPATH=src and pytest --import-mode=importlib -q passed 273 tests in tests/test_{browser_extension_worker,browser_bridge_transport,remote_service,mobile_server,relay}.py and 51 in tests/test_{security_secret_store,translation_adapter}.py. Node syntax, compileall and pip check passed. Synthetic data only.

## 2026-12-14 — T4 translation file delivery

[PR #14](https://github.com/maenish-ai/YourAssistantAgent/pull/14) from codex/cognitive-development 7d75684647b77105a9695137a175a01d481d6ef6 passed runs 49271998771, 49272011465 and 49272011487. Linux pytest --import-mode=importlib -q tests passed 2236 with 11 skipped. Main e21a8aa2d5c02fc3f84e55f43584868b2d507b0e passed 72 smoke tests and both downloaded artifact checks.
- [Windows run 49273824620](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49273824620/artifacts/16743419208) SHA256 f7da177f10f35528e99edf5a269532d5180e7f9d380cd79c6dca9cb2f3413d4c
- [Android debug run 49273824584](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49273824584/artifacts/16744081381) SHA256 3dbc46d6da39c029ba4983b8f80021299ac9644c79fd044a3ea402e4d8d96253

On this baseline with changes to capabilities/translation.py, ui/translation.py and tests/test_translation_adapter.py, PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_translation_adapter.py --tb=short passed 52 with zero skips. Synthetic provider only.

## 2026-12-14 — Windows installer lookup

[PR #15](https://github.com/maenish-ai/YourAssistantAgent/pull/15) codex/cognitive-development 6537d3a75a5bd77cb86aeda266c5e542e1977033 passed 49275775620, 49275775313 and 49275764216. PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests --tb=short passed 2243 with 11 skipped. Main df088deef3bd04d2bae754d2b66e0d29dd3947b3 passed 52 translation tests. [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49277392433/artifacts/16747965207) verified SHA256 97a587cd09ab3fc0100f9ca05c516eeb287ad1641c4d22ba813dcf11bb86081b. [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49277392432) attempts 1 and 2 failed download lookup for 16746782433 and 16746498960 respectively. Both listed via REST. Neither accepted.

## 2026-12-14 — T4 local document conversion

[PR #16](https://github.com/maenish-ai/YourAssistantAgent/pull/16) codex/cognitive-development e83de22c5d29a08cf823ab9faf4df333d3068653 passed runs 49280620131, 49280619855 and 49280611441. Main 7cd4e5e7c1c79778a757e3bbd807d80744d6341b passed 61 translation and artifact tests and both hosted download checks.
- [Windows installer](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49282528738/artifacts/16749434706) SHA256 ef7835116266e2e6111c8f2921687d275ddf9654194cd41c69db9ee59451f986
- [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49282528484/artifacts/16749576246) SHA256 6bb06fbadc84f64206a970fc28ca40cfc763ce0c0b58e6edf21b9ce4d369212e

Local conversion changes on this baseline passed PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_document_delivery.py tests/test_text_first_v300.py tests/test_translation_adapter.py --tb=short (74 passed, zero skipped). Independent python-docx 1.2.0 in an isolated test directory recovered Arabic, English, a tab, blank line, emoji, XML characters and trailing spaces exactly. No Word or device test claimed.

## 2026-12-14 — Bounded installer lookup

[PR #17](https://github.com/maenish-ai/YourAssistantAgent/pull/17) codex/cognitive-development 2e89ccde0f5966341da32a40a99cb1bfc74cb77b passed 49285306481, 49285306596 and 49285295552. PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests --tb=short passed 2258 with 11 skipped. Main 69aff575c2fcb88b7367350484e23bd824231d49 passed 74 targeted tests. [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49287187591/artifacts/16751009557) verified SHA256 48b5556b08e49875b24a055ac95a294c68247e799e961d97df7f9d4f909ae6e8. [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49287187573) first lookup failed for 16752070950. Extracted Bash step found it later with gh api. Simulated visibility on third call, absent ID after twelve calls and empty ID passed. tests/test_verify_uploaded_artifact.py passed all nine tests.

## 2026-12-14 — Generated image delivery

[PR #18](https://github.com/maenish-ai/YourAssistantAgent/pull/18) codex/cognitive-development 1fa6d80843330093d9b16887056ffa846510c6f1 passed 49289260976, 49289261082 and 49289250426. Main 133cd3d1f50a9e4c584efc3881380a3b7ad33f77 passed 24 artifact and document checks plus both downloaded file checks.
- [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49290900529/artifacts/16754200166) SHA256 2a550012cbe5a5cbdaa9450fa6f970b825e58c6a67fc0571ed9f97f1f89c6d1a
- [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49290900496/artifacts/16752022923) SHA256 d266f1f572837eba18422cb3556704d7b7af9155797dd5a124cb7d7a99eb90e3

On this baseline with image delivery changes, PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_image_delivery.py tests/test_document_delivery.py tests/test_translation_adapter.py --tb=short passed 92 tests with zero skips using synthetic images.

## 2026-12-14 — Local image generation controller

[PR #19](https://github.com/maenish-ai/YourAssistantAgent/pull/19) codex/cognitive-development fb3bd6c1826166ae5747bf31c71076c2410fcbf5 passed 49293237087, 49293237109 and 49293224054. Linux full suite passed 2283 with 11 skipped. Main 7e7be0ae3d000c282a12d6536a3467297dcb314e passed 34 image and artifact checks plus both downloaded file checks.
- [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49295751812/artifacts/16757810064) SHA256 96bb58107a2de0925037b0c5e1436479bc82d5f68705aa681516fa97d43dab36
- [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49295751572/artifacts/16754788296) SHA256 89d8ff2a00e190a2c6bb2eae35d8cf44b94d8253df15313a51d6b088b4a1b59a

Local generation changes on this baseline passed PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_image_generation.py tests/test_image_delivery.py tests/test_capability_routing.py --tb=short (90 passed without skips). Synthetic generator only.

## 2026-12-14 — Multilingual passage retrieval

[PR #20](https://github.com/maenish-ai/YourAssistantAgent/pull/20) codex/cognitive-development 3c2345ac19b634b274a589c4e9d6de89c8cf2c24 passed 49298921311, 49298921334 and 49298911303. Linux full suite passed 2302 with 11 skipped. Main 4fbc594d3d47e711cd0e0a8771090a96ce7a20b2 passed 53 image and artifact tests and both hosted download checks.
- [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49301288677/artifacts/16757639784) SHA256 fe3c217301e79bddccea5d05ce22ef86a230a6ae883095d225b258c2d57a3c2e
- [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49301288717/artifacts/16759372378) SHA256 8dd9a7815e8d8451f5e9b3f628fbdba24271eb6382dd7fd7be0564e354a5592d

On this baseline with lexical reranking, PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_xquad_memory.py tests/test_memory_retrieval.py tests/test_lexical_memory_evaluation.py --tb=short passed 33 without skips. [XQuAD commands and nine-direction results](XQUAD_MEMORY.md) cover 4824 rankings before and after.

## 2026-12-14 — Direct Word requests and recovery

[PR #21](https://github.com/maenish-ai/YourAssistantAgent/pull/21) codex/cognitive-development 328270b7ec157b2efda1b921604c104a29679805 passed 49304338900, 49304338933 and 49304327907. Linux full suite passed 2310 with 11 skipped. Main 66123db0c1904f0948a5139df98c5dee0f43b545 passed 33 retrieval tests, reproduced XQuAD report byte-for-byte and passed both hosted download checks.
- [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49307528388/artifacts/16764060370) SHA256 891e0c59373db078ca4c3d2c95d4588afee8125ebd95e8ae2b03d5f0ef37d5a7
- [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49307521098/artifacts/16762237315) SHA256 751e4df3cdb83c104e4a9344be4ead06b002438bb5abaf1457fef70aa8d615d0

On this baseline with desktop Word requests, PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_document_request.py tests/test_document_delivery.py tests/test_github_upload_v430.py --tb=short passed 86 without skips under Linux Tk.

PR #22 initial f0414be failed Windows test step 49310763895. The first Linux full run had 12 failures in test_smart_agent_v160.py, 2318 passes and 11 skips. Desktop bootstrap patches persisted into later unit tests. Moved the seven configured desktop cases to tests/desktop_document_cases.py under an isolated pytest interpreter. PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_document_request.py tests/test_smart_agent_v160.py --tb=short passed all 27 parent tests, including the wrapper checking seven nested passes.

Linux after isolation passed 2324 tests with 11 skips. Windows 49315665490 reported a zero child exit without the expected seven-pass summary. Switched to one process per desktop case, following tests/test_reviewed_branch_desktop.py. Added sanitized CI location annotations in tests/conftest.py. Each successful child must report a pass explicitly.

## 2026-12-14 — S3 profile reminders

[PR #22](https://github.com/maenish-ai/YourAssistantAgent/pull/22) codex/cognitive-development 93d50485c6266b2fe1e9e1fc4f62d8c8f02b1021 passed 49318368446, 49318368686 and 49318344952. Linux full suite passed 2330 with 11 skipped. Main 6b008f0c747d501a1b26cd6285db649d21f91ea3 passed 44 document and artifact tests plus both hosted download checks.
- [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49320957161/artifacts/16771832933) SHA256 701a8098b0e9b49ea9edeed3131525038cd99445d6681cc4b3fe33ab61f01b4b
- [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49320957046/artifacts/16774031038) SHA256 a144330a9c48239b6524daa878ccf41a104c8481daf90ee0cc9004e025cd8002

Local S3 reminder changes on this baseline passed PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_local_reminders.py tests/test_scheduled_rule_encryption.py --tb=short (17 passed, zero skipped). Synthetic clock, real encrypted database reopen and Tk dialog. No physical sleep test.

## 2026-12-14 — S3 local count reports

[PR #23](https://github.com/maenish-ai/YourAssistantAgent/pull/23) codex/cognitive-development 50f86524fed8403e7217fc42e536321a6fe04e01 passed 49324319406, 49324319353 and 49324304387. Linux full suite passed 2343 with 11 skipped. Main eb1a4dd37c7bc444d23d38618306d9c190c0b5cf passed 26 reminder, scheduling and artifact tests plus both hosted download checks.
- [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49327230475/artifacts/16776077232) SHA256 94df23198d129c7277b886280b37a28ad0514f5ec8ce94f291166e712a6ca71a
- [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49327230582/artifacts/16775221803) SHA256 b71dc6860f0537087950249a2324aa981ad8be8364ba06896151134072331251

On this baseline with S3 local count reports, PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_local_reminders.py tests/test_scheduled_rule_encryption.py --tb=short passed 25 without skips. Includes encrypted reopen and Tk display tests.

## 2026-12-14 — S3 selected file monitoring

[PR #24](https://github.com/maenish-ai/YourAssistantAgent/pull/24) codex/cognitive-development fba2eeb2d4baf95350e4093357b8d4798046767c passed 49330004938, 49330005166 and 49329986916. Linux full suite passed 2351 with 11 skipped. Main 3a9721d76ad6d51a799556594858f76920312e23 passed 34 reminder, scheduling and artifact tests and both hosted download checks.
- [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49332891123/artifacts/16782126887) SHA256 36fd65b54e882f57c13e9b1784d9e02e94b13a64904d6e33ad8b2f8e452b8b81
- [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49332891205/artifacts/16778336984) SHA256 5aa1833ca85172b7a68f75fd60d16db8822ba0e34a7ba674c6e179324a62f69e

On this baseline with S3 file monitoring, PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_local_reminders.py tests/test_scheduled_rule_encryption.py --tb=short passed 33 without skips. Temporary files and synthetic clock, encrypted reopen, Tk with simulated chooser and approval.

## 2026-12-14 — Android artifact visibility

[PR #25](https://github.com/maenish-ai/YourAssistantAgent/pull/25) codex/cognitive-development a7241950317c5d18344a918d7d0c3f27ee14c8e1 passed 49349129797, 49349129806 and 49349115226. PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests --tb=short passed 2359 with 11 skipped. Main 7e55841d87c8250b08e5372016c19acb5ddc5840 passed 42 reminder, scheduling and artifact tests. Android run 49351266986 failed first debug ID lookup. The extracted Bash wait subsequently matched 16790941228 in the current run REST listing. Four simulated checks passed for delayed IDs, partial matches, missing signed ID and absent unsigned ID. tests/test_verify_uploaded_artifact.py passed all nine tests. Windows run 49351267169 pending at handoff.

## 2026-12-14 — S3 scheduled local text search

Main 7e55841d87c8250b08e5372016c19acb5ddc5840 after #25 passed Windows 49351267169 (16790024179 SHA256 232a7af13fa7cb6d3aa75745fedccb3c59e7e571f5d9e6f83fc012c71e26805c) and Android rerun 49351266986 (16791851341 SHA256 4593ebac4217f7b2c8f2f685360c63ec17be26aed154e435f01efbca5c7762eb).
[PR #26](https://github.com/maenish-ai/YourAssistantAgent/pull/26) codex/cognitive-development e67d98b8e8d3a12b2b08a5a6f17a68224f3ae0a8 passed 49352098280, 49352098165 and 49352082760. Main c21d333772a52fa315917d69ac47e82dac2ce42a passed 42 reminder, scheduling and artifact tests, Android 35 emulator startup and hosted download checks.
- [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49354519618/artifacts/16791364413) SHA256 bb5c339e6b03280b61ef4514dc611b9f320436774e60238f0c337c8075ad872a
- [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49354519443/artifacts/16789504099) SHA256 7b481b30f3f5a301ae22537ab5f85d929aec3cdd9d2c62d4f8a54e65b299b953

On this baseline with S3 local search, PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_local_reminders.py tests/test_scheduled_rule_encryption.py --tb=short passed 43 without skips. Temporary files, simulated clock and Tk with simulated picker and approval.

## 2026-12-14 — File consent after restore

[PR #27](https://github.com/maenish-ai/YourAssistantAgent/pull/27) codex/cognitive-development 65840f1130d845fcc1da8f8c27078048657271dc passed 49356982813, 49356982892 and 49356966066. Linux full suite passed 2369 with 11 skipped. Main 61ba3af4417090b08055a83e2f6ffaee5ca99cda passed 52 reminder, scheduling and artifact tests, Android 35 emulator startup and hosted download checks.
- [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49359726627/artifacts/16794943721) SHA256 90306982a78c16ab4b2326a35d30ddf9eacc86caa7e1d2c845fa9997549d2157
- [Android debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49359726990/artifacts/16793537478) SHA256 972cc77917039c128565db87218890bac2a1883e0f451eb631bc5826c74b5ff9

On this baseline with file permission isolation, PYTHONPATH=src xvfb-run -a python -m pytest --import-mode=importlib -q tests/test_backup.py tests/test_backup_memory_snapshot.py tests/test_local_reminders.py --tb=short passed 59 without skips. Synthetic legacy and current snapshots restored into separate encrypted databases. No Drive network operation.

## 2026-12-14 — Direct local reminders

83 passed under Linux Xvfb across test_reminder_request.py, test_document_request.py and test_local_reminders.py. Configured desktop isolation forbids upload routing, chat writes and model calls.

PR #28 head 522af6ba99adf51512a2ea2a4cdb52eaffd0064c passed runs 49362785254, 49362785225 and 49362772690. Linux suite 2371 passed, 11 skipped. Main 1f73b5b95724126dd27ca045bfa080563d7ae46e passed 68 targeted tests, hosted download checks and Android API 35 emulator smoke.

- [Windows](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49365049140/artifacts/16798467870) SHA-256 `69c897b863c31214e0c3b57f5eaffc6b4da91715e8a39aed883428000f30793a`
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/49365049330/artifacts/16797521096) SHA-256 `57b4958864818005123e2422d4647520da1f0d67ad362bdd4e5ed101308aa1c5`

## 2026-12-14 — Skipped schedule occurrences

PR #29 head fbbb41493813f995ceff4a6928c728d7d39b763b passed 49368468943, 49368468918 and 49368452571. Linux 2393 passed, 11 skipped. Main 9eb31a3944901c2c4b1fbed5e2c4269759cd7b69 passed 71 targeted tests, hosted download checks and Android 35 emulator startup. Historical artifact URLs can expire or be removed during owner-requested workflow cleanup.

- Windows run 49371295772 artifact 16799562848 SHA-256 `de52bbcb370eb39abc741547f8a079d0f7971fa207a2d57d3d19846431ebec74`
- Android Debug run 49371295669 artifact 16798724591 SHA-256 `6d3d6673224e6c592bd85bbfc225afd6f544e6b836109b63929d44b15a621c0a`

109 tests passed together under Linux Xvfb across test_local_reminders, test_reminder_request, test_reminder_coalesced_ui and test_document_request, including migration from the prior table layout.

## 2026-12-14 — Reminder recovery after live restore

PR #30 head c53e15494648d80f23a30fe63529a8890dbcd762 passed runs 49373960454, 49373960187 and 49373946874. Linux suite 2419 passed and 11 skipped. Main cceb3b66d7c40eda597226423ae7b35fc68d8e3d passed 94 targeted tests, both hosted artifact download checks and Android 35 emulator startup.

- Windows run 49375950110 artifact 16802154371 SHA-256 `73a6fc7e76eaf51f0e7e414902fa3c1628ef72ac95661df1ce9070f2ec85affe`
- Android Debug run 49375949826 artifact 16802271889 SHA-256 `0b09aaab54a01edb298ed0002d65a96868a6373a5c02fe6889b1ef1304507571`

103 Linux Xvfb tests passed across test_restored_reminder_window, test_reminder_backup_lifecycle, test_local_reminders, test_reminder_request, test_backup_memory_snapshot, test_backup and test_backup_db_staging.

## 2026-12-14 — Installed Windows recovery check

PR #31 head e23da670a4fc3dfc562a3fc49c6e049cb003a562 passed runs 49379106081, 49379106006 and 49379091241. Linux 2425 passed, 11 skipped. Main e5f69979522c0c7dcc16b1a51378d40e10a26cc7 passed 33 targeted tests, both hosted download checks and Android 35 emulator startup.

- Windows run 49381287055 artifact 16804973357 SHA-256 `1a4677ff1f013d67cc235f1b1aefbc66b0159c700d7503ebdafcde4229f5ddbf`
- Android Debug run 49381287080 artifact 16803628700 SHA-256 `c9692782da151b3e400b359582cceae4e601acc948e9304c67a8f6b59024d6e8`

21 Linux Xvfb tests passed in test_installed_recovery, test_entrypoints, test_restored_reminder_window, test_reminder_backup_lifecycle and test_verify_uploaded_artifact. PowerShell installation requires hosted Windows evidence.

## 2026-12-14 — Windows profile preservation

PR #32 head 17cf2f9c0f694ca46d4d95ac402eb00e907b29a7 passed runs 49383730693, 49383730184 and 49383717676. Linux 2430 passed and 11 skipped. Main d5ce823790faf237407cc8bec19fd95d7004676e passed 21 targeted tests, both hosted downloads and Android 35 emulator startup. The Windows installer, packaged recovery diagnostic and removal passed on PR and main.

- Windows run 49386576005 artifact 16808595226 SHA-256 `5d1bc1cae30411d20cc31e115730a9f1b86b67c7f7d0b239c7b7b0297febec35`
- Android Debug run 49386576153 artifact 16805853257 SHA-256 `e472d2d6216a1579472164924bed56cb3e8b14b87f63fd8e10823189eb4e4dcf`

47 Linux tests passed across test_windows_profile_probe, test_installed_recovery, test_cleanup_workflow_runs, test_verify_uploaded_artifact and test_packaging_branding_v143.

## 2026-12-14 — Windows 5.2 upgrade coverage

PR #33 head 1dcce26b675abe238f755198b1186b244428c91b passed runs 49398417863, 49398417872 and 49398404851. Linux 2443 passed, 11 skipped. Main 24e5a501e830e2f5a01f0e7f0bffdf89c0c4062b passed 47 targeted tests, both hosted downloads and Android 35 emulator startup. Windows same-version repair and synthetic profile verification after uninstall passed on PR and main.

- Windows run 49401500451 artifact 16813731586 SHA-256 `fddc46f4a0044304e59a023c304f7aaaf7bb53667bc3c25b7f8776a251fd8681`
- Android Debug run 49401500210 artifact 16815315055 SHA-256 `af3dc941fc8d71b7a58d6d93945b9b6b8f638a9b53566fedb22e919a93484710`

36 Linux tests passed across test_windows_upgrade_probe, test_windows_profile_probe and test_cleanup_workflow_runs. A separate Linux process using archived 001415df844579bb4a8e5e4365745ae475480396 sources created the legacy session and plaintext database. Current source verified cache removal, password prompt, migration and reopen.

## 2026-12-14 — Android offline navigation and pairing drafts

PR #34 head 5962377d94f3d23b3baeb21a61738fd466c841fd passed runs 49403821640, 49403821672 and 49403810693. Linux 2450 passed, 11 skipped. Main 980441075f127dd03497aed3c3f9b9c1fb6fac91 passed 45 targeted tests, both hosted downloads and Android 35 emulator startup. Windows same-version repair and upgrade from 5.2 rebuilt with current dependencies passed on PR and main, including source-level encrypted migration.

- Windows run 49406945501 artifact 16817995277 SHA-256 `88b9741166c410a4b6b39c49523d229189b1bba5146aa3a6b1a87d4c93a3f2a6`
- Android Debug run 49406945431 artifact 16816220892 SHA-256 `c0c7a751a7d51f9039e696bf227ceada81f29c68880fd2452b059dd7f3abd8f8`

21 Linux tests passed across test_android_instrumentation and test_verify_uploaded_artifact. Device tests require the Android CI runner.

## 2026-12-14 — Android pinned TLS recovery

PR #35 head 378c3801f9e1af4a8081c59f01e5edaff1db30a6 passed runs 49410348004, 49410347937 and 49410338974. Linux 2462 passed, 11 skipped. Main 2c8de07b5944718217080c1b8576fbcb57084793 passed 57 targeted tests, hosted downloads, Android 35 startup and four interaction scenarios. Windows repair and upgrade passed on PR and main.

- Windows run 49413605452 artifact 16819972058 SHA-256 `d4e5e471a1af80b48766016dec0f4b31b593089a0d97cc6554b543a3a66799a8`
- Android Debug run 49413605544 artifact 16819546126 SHA-256 `ca48a60ef832febc8602e2b89fc4101aa59baa19857398a27092cd6cdfc150b5`

13 Linux tests passed across test_android_loopback_fixture and test_android_instrumentation.

## 2026-12-15 — Android pairing lifecycle

PR #36 head 330423d09317c326e3083297ed0dc8c3036c47f0 passed runs 49416917536, 49416917490 and 49416906329. Linux 2463 passed and 11 skipped. Main 0a39f598f4b12d31950abb615eb1b736084ce9b9 passed 22 targeted tests, both hosted downloads, Windows repair and upgrade, Android 35 startup and five named device cases including pinned TLS recovery.

- Windows run 49420624258 artifact 16822339431 SHA-256 `2926b1783819c63b2f74a2b74716cb76bd832702535136c7d4126aa132ad2f3f`
- Android Debug run 49420624310 artifact 16824631389 SHA-256 `25f3b23b56ad22c54d7bb9ec2c3f4c48b094a0d78426f37faeacf425b33e7fd9`

22 local Linux tests passed across Android instrumentation result validation, loopback TLS and artifact verification.

## 2026-12-15 — Bilingual message round trip

PR #37 head 4f8bdaeb7aaf8e10a3c94061270d125ca164b44b passed runs 49460427877, 49460427936 and 49460420941. Linux 2463 passed, 11 skipped. Main ac5de7f6218e9bab397c01b93cd4ebeec3b7d6ef passed 22 targeted tests, both downloads, Windows upgrade and repair, API 35 startup and six named device cases.

- Windows run 49462796207 artifact 16843478464 SHA-256 `e5c75c76d7b88f1cdb6101f312134b2b64797ebdd6db834d54be255f38e06fa3`
- Android Debug run 49462796137 artifact 16844242084 SHA-256 `30e898b6b691be463b84bce1e74e15bb9cbe01641300ef63e500da435dd6b3e3`

35 Linux tests passed across test_android*.py and test_mobile_server.py including a repeated bilingual POST over pinned TLS.

## 2026-12-15 — Android ZIP transfer

PR #38 head 6d35abe passed runs 49464767578, 49464767538 and 49464759661. Linux recorded 2464 passed and 11 skipped. On main 1328eb4, 44 targeted tests passed. API 35 passed startup and seven interactions including bilingual messaging. Windows passed repair and upgrade from rebuilt 5.2. Download verification passed for both artifacts.
- Windows run 49467053589 artifact 16845009112 SHA256 b033474ac4f9f4d746be9fcfe9c4d03716363531e9cb45707e354b4641127a92
- Android run 49467053587 artifact 16845362490 SHA256 2a37e86b48ac70a6c6e4d283c56d37e99851e896b3983a50d07f6bc8611b6f74

ZIP changes passed 36 local Linux tests across test_android*.py and test_mobile_server.py.

## 2026-12-15 — Android dictation delivery and expiry

PR #39 head ced8b82 passed runs 49469432302, 49469432301 and 49469424273. Linux recorded 2465 passed and 11 skipped. On main 165140a, 45 targeted tests passed. API 35 passed startup and eight interactions including ZIP receipt. Windows passed repair and upgrade from rebuilt 5.2. Download verification passed for both artifacts.
- Windows run 49471867722 artifact 16846799355 SHA256 a21a8a57c9b2921557ba53434773d3e8cae5195d195c10360144cc3df982d8c7
- Android run 49471867648 artifact 16847487590 SHA256 aaeba5e83d226f3878c71f298baa161e6ceb5cf889a728310a72a16d9dd771e6

Dictation changes passed 37 local Linux tests across test_android*.py and test_mobile_server.py.

## 2026-12-15 — Browser bridge recovery

PR #40 head 7d3db4d passed runs 49474378126, 49474378129 and 49474371910. Linux recorded 2466 passed and 11 skipped. On main 533b952, 46 targeted tests passed. API 35 passed startup and nine interactions including synthetic dictation delivery. Windows passed repair and upgrade from rebuilt 5.2. Download verification passed for both artifacts.
- Windows run 49476721191 artifact 16849074526 SHA256 495fedbbfea2b8bcff84edc9d42553bc43e09c5160f6c3666642988547694a1e
- Android run 49476721229 artifact 16849462197 SHA256 8133cd22a664c991ff20d23d76bf67bd9aee0ccc743763cd580202e739ec77b4

Local bridge tests passed 46 cases. The managed Chromium policy disallowed unpacked extensions. The opt-in integration test requires the isolated hosted browser job.

## 2026-12-15 — Browser recovery verification

[PR #41](https://github.com/maenish-ai/YourAssistantAgent/pull/41) head e48db56 passed runs 49479429786, 49479429785 and 49479422348. Linux reported 2474 passed and 12 skipped. Hosted Chromium passed local Arabic interaction, token rotation and restart on the PR and main 7ac625f (jobs 152319000434 and 152328609111). 55 targeted tests passed after merge. Windows installation, upgrade from rebuilt 5.2, Android API 35 startup and nine interactions passed. Both downloaded builds verified.

- Windows run 49482325913 artifact 16852296849 SHA256 e3d2618f67160df7dd1447450165f88a7a7fcb0dbd7c7d85bf5c0b77f6e1be33
- Android run 49482326383 artifact 16852495260 SHA256 8f5e6586adce166c37f86ba6d47c50cfe121bd59f2845de9fba614adf46713d5

## 2026-12-15 — Multilingual embedding evaluation

Job 152408266203 (superseded) executed pinned quantized MiniLM on CPU. The [nine-direction report](XQUAD_MEMORY.md) includes source removal controls. All 29 local XQuAD tests passed with optional packages installed.

PR #42 head eeb82ef passed runs 49506301301, 49506301369 and 49506289064. With optional dependencies Linux reported 2495 passed and 12 skipped. On main b8c033e, 38 targeted tests passed. Jobs 152409421133 and 152422138093 agreed on every [archived metric](xquad-minilm.json). Hosted Chromium, Android startup and nine interactions, Windows recovery, upgrade and both downloaded builds passed.

- Windows run 49510044383 artifact 16863684475 SHA256 b713d6fcd69b01ee6ed41721c00ab212bb26659b4b5b82850cae4b41e6e13dae
- Android run 49510044354 artifact 16863119321 SHA256 1511757b771e0d8e0aa0e42c4e6cb18b476c2a94f52a83277a6d3eb33b21d90f

## 2026-12-15 — Arabic threshold evaluation

88 local evaluation tests passed. Hosted job 152431994012 executed pinned MiniLM on unmodified QRCD v1.2. [Aggregate results](qrcd-minilm.json) retain no source text.

## 2026-12-16 — Bounded recurring chat reminders

PR #44 head ee87f7d passed runs 49737844370, 49737430850 and 49737430569. Linux recorded 2554 passed and 12 skipped. On main 8d8ed8f, 97 targeted tests passed. Chromium, Android API 35 and Windows install, repair, upgrade and both download checks succeeded. QRCD job 153217793253 on AMD EPYC 7763 reproduced 180 held-out true positives. Job 153224912572 on AMD EPYC 9V45 reproduced 185. CPU causation remains unconfirmed.
- Windows run 49739608747 artifact 16972941873 SHA256 32c945f8a15232988662c152f3117267aebf02f3a759cab5593e4737a9b90291
- Android run 49739608777 artifact 16972570057 SHA256 492f180609cca87b1b8d55379a670c4e9bdce97c5a8002b57141ba3ac52b3b49

160 local reminder, recurring request and installed recovery tests passed with the new changes.

## 2026-12-16 — Local calendar reminders

PR #45 head 52b9886 passed runs 49742934278, 49742934336 and 49742927610. Linux recorded 2620 passed and 12 skipped. On main 21cfdeb, 169 targeted tests passed. Chromium, Android API 35, Windows install and recurrence recovery, repair, upgrade and both downloaded builds passed.
- Windows run 49745025934 artifact 16974104522 SHA256 f7e3acfed70e5ccd0201d5987d52abc4df0cd302cba07dc24d0571901bd3a511
- Android run 49745025855 artifact 16974955327 SHA256 bf3145a03a625f8040c230e1995196a51b71d38b2fd6e2d2f3b9ccb7c4dc5950

251 local reminder, calendar, recurrence and installed recovery tests passed with the new changes.

## 2026-12-16 — Desktop text recovery

PR #46 head 17df9f4 passed runs 49748451703, 49748451676 and 49748443807. Linux recorded 2711 passed and 12 skipped. On main be90090, 260 targeted tests passed. Chromium, Android API 35, Windows install and calendar recovery, repair, upgrade and both downloads passed.
- Windows run 49750856513 artifact 16976078463 SHA256 417575dda53f7e5070ace2b55ecbe3ec65f90eabeaf6c06015bfd4e3d1f18e82
- Android run 49750856495 artifact 16976646315 SHA256 f817dfb91725d6e18f67c18ced41e8425997a45d7d312cbfdd66751d3ec2bafe

41 local Android protocol, mobile server and desktop receipt tests passed. The isolated child exits during a synthetic draft write or after verification, skipping shutdown hooks. After reopening, the same operation returns a duplicate, a changed payload conflicts and a fresh operation reaches the test sink once. The test uses real loopback HTTP and encrypted storage with a synthetic destination. It does not type into the host desktop.

## 2026-12-16 — Android desktop receipt verification

PR #47 head 53c48ea passed runs 49753177579, 49753177626 and 49753168867. Linux recorded 2715 passed and 12 skipped. On main 00b03ba, 50 targeted tests passed. Chromium, Android API 35, Windows install and recovery, repair, upgrade and both downloads passed.
- Windows run 49755483225 artifact 16978937541 SHA256 e7d25ece8b1da3834bca4c387aa32abfb000b896c6db37997b0111c5cbef14f7
- Android run 49755483179 artifact 16978147639 SHA256 c10c62621e989162ce9a8d6081ec0f74f247971c55e0f2fdaa9bfbd059f4db93

42 targeted Linux tests passed with the new synthetic desktop endpoint including deduplication, encrypted receipt recovery and mobile server tests.

## 2026-12-17 — Staged Android downloads

PR #48 head 719da31 passed runs 49989952678, 49989952578 and 49989946002. Linux recorded 2716 passed and 12 skipped. On main 1ce7241, 51 targeted tests passed. Chromium, Android API 35, Windows install and recovery, repair, upgrade and both downloads passed.
- Windows run 49992140787 artifact 17088296273 SHA256 cd28e1498305695fdc71ba01e81c128167131e5e5986a4e4f12afdb373fa6906
- Android run 49992140888 artifact 17087022943 SHA256 51f81e9d66016916176ff125a142bdfab8a85f808742131ed76155096d576257

73 focused Linux tests passed including append, same-size rewrite and path replacement during direct download. Windows normally denies replacement while the source is open and skips that case.

## Direct download cancellation

PR #49 merged into main 70062d8f0352970fc88366d0cb90e450ff64be6e. No open PRs at inspection. GitHub reported success for Windows run 49996763095 and Android run 49996763153 (API 35 gate requires 11 named tests including downloadMatchesListedFile). GitHub artifact metadata, not independently downloaded:
- Windows 17090371465 SHA256 554bc184448bbe7e5105b6debd9f21b0621b96e5d8d296e3af5e301a35a1c9af
- Android 17090080770 SHA256 20e891385feb9f74ea2e16d51b0c4acbabb628b755d8085d838c1b0ddc587ce7

Both cancellation cases failed before the change. Linux after the change: 42 passed, 0 failed, 0 skipped with
`PYTHONPATH=src:. python -m pytest -q tests/test_direct_download_consistency.py tests/test_mobile_server.py tests/test_android_download_fixture.py tests/test_android_instrumentation.py`.

## 2026-12-28 — Direct file transfer verification and relay regression cases

Base fc6eb1a4b65f13488e624931bf381936092726e1 on main. Linux ran 2662 tests successfully with 77 skipped. GitHub Android 52373202080 passed. Windows run 52373202009 passed build, reinstall, upgrade, Chromium and multilingual retrieval. Dependency audit failed on Pillow 13.0.0 (GHSA-rr9w-vmjp-9cg9). No fixed version listed on PyPI. Artifact metadata from GitHub, without independent download:
- 18084286004 SHA256 f505a4854748152c301f738d3eb06b9584fe2180b8ad66434a02700830ba83a5
- 18083825298 SHA256 8b9897bb1489fd5ba12cb92848e5c79956086af122e66d4087f3f6b4b87502f3

The local relay fixture uses an HTTP broker on loopback. Before the change, five of six new cases failed. Truncation already stopped transfer. Append, equal-length rewrite and revocation during upload, finish or download required fixes.
After the change 361 passed, 0 failed and 0 skipped with `HOME=$(mktemp -d) PYTHONPATH=src:. python -m pytest -q tests/test_{remote*,android*,mobile*,direct*,relay*}.py`. Python compilation and git diff --check passed.

## 2026-12-28 — Interrupted Android HTTPS downloads

Base 81fbf5ed419f3a349acacaf71f1091755eb7ca80. Chromium and multilingual jobs passed, dependency audit failed, and Windows and Android builds were pending at checkpoint. Linux verified that the synthetic TLS endpoint delivers exactly 65536 bytes before EOF and the next normal request succeeds. The twelfth required Android interaction checks client progress, an unopened destination and retry. Physical document providers remain unverified.

## 2026-12-28 — CI verification scope

On 28150885b673fc52b50a30e90e4d98c347669a4d Android run 52377368626 logged twelve passing interactions. Windows run 52377368710 passed build, reinstall, migration and Chromium. The retrieval job skipped actual measurement. The same distinction applies to earlier file-only changes including fc6eb1a. Pillow CVE-2026-137940 failed the dependency audit and three subsequent checks were skipped.
Local actionlint 1.7.12 and git diff --check passed. 35 passed, zero skipped or failed using python -m pytest -q tests/test_cleanup_workflow_runs.py tests/test_windows_upgrade_probe.py tests/test_packaging_branding_v143.py tests/test_text_first_v300.py.

## 2026-12-28 — XQuAD threshold sensitivity

Main b192da8f7bff8080fc35db7c9fec786c3c17c78f passed Android run 52380141398. In Windows run 52380141365, retrieval job 162018279015 logged nine directions. Build, reinstall, upgrade, Chromium, Bandit, compilation and actionlint passed. Dependency audit failed on Pillow CVE-2026-137940.
Linux with tools/requirements-xquad.txt and PYTHONPATH=src:. ran python -m pytest -q tests/test_xquad*.py tests/test_qrcd*.py (90 passed, zero failed or skipped). python -m tools.evaluate_minilm --download-public verified pinned public inputs and computed 36 direction/cutoff combinations. Results in XQUAD_MEMORY.md.

## 2026-12-29 — Arabic digit matching

Base 9265494bd79fdf2697cb36fa6ed77005578522ed passed Android 52382637184. Windows 52382637208 passed build, reinstall, upgrade and Chromium. Job 162026811214 reported all nine threshold comparisons. The dependency audit failed.
Five digit cases failed before the fix. Linux PYTHONPATH=src:. python -m pytest -q tests/test_memory*.py tests/test_semantic_memory*.py tests/test_xquad*.py tests/test_qrcd*.py passed 154 tests with no failures or skips. actionlint 1.7.12 and git diff --check passed. Running tools/evaluate_xquad_memory.py on the same digest-verified public data before and after yielded identical JSON across all nine directions (536 queries each). Arabic top-1 459, top-5 508 and empty 8. Synthetic identifier tests demonstrate the change separately.

Main d10db25cb68d15541b182ed95e1aa2e86b08b69b passed Android 52458069851. Windows 52458069939 recorded 2727 passed and 26 skipped (job 162280043834). Reinstall, migration and Chromium passed. All nine lexical result rows from job 162280043413 matched local output field by field. The overall Windows workflow failed on Pillow 13.0.0 CVE-2026-137940 in job 162280043851.

## 2026-12-29 — General desktop dispatch recovery

On c5e6a329e89d4d2dc93e6ff8fd9f4323af5f30ca six new cases demonstrated missing direct checkpoints, repeated claims, refusal handling and competing runs. Tests include two simultaneous SQLite connections with a barrier, simulated SystemExit followed by reopening, and approved file cancellation. The stop-test wrapper now propagates the real checkpoint result. No Windows UI was driven locally.

Linux with isolated HOME and PYTHONPATH=src:. passed both commands without failures or skips:
- 374 passed with python -m pytest -q tests/test_desktop*.py tests/test_current_page_evidence.py tests/test_colloquial_shopping_intent.py tests/test_remote_service.py tests/test_zip_extraction_recovery.py tests/test_read_workflow.py tests/test_file_action_graph*.py
- 92 passed with python -m pytest -q tests/test_{branch_receipt_store,inventory_continuation_storage,read_graph,smart_agent_v160,task_contract}.py

## 2026-12-29 — Late conflicts before file and mixed graph dispatch

On 801a929d43796bd1385e2c4b6b0b4e3f0216ab26 all four late-conflict tests failed. After the fix, both graph types refused writes for pending and unknown actions recorded through a second connection. The mixed plan still completed its initial read. Linux ran both preceding test groups plus tests/test_workflow_graph.py in one invocation. 514 passed, zero failed or skipped. GitHub checks for the combined head supersede the pending runs for the base.

## 2026-12-29 — Live action reconciliation

Main 6628bc203010a9290bf6ade5d1a25d72e6d53501 passed Android run 52461045859 with twelve interactions. Windows run 52461045814 recorded 2738 passed and 27 skipped, successful reinstall, upgrade and Chromium. Audit failed on Pillow CVE-2026-137940. Retrieval measurement did not run.
Linux repeated the preceding graph-dispatch test command with five new tests in test_remote_service.py. 519 passed with zero failures or skips. Active execution tracking is per assistant instance. Manual recovery remains available for persisted pending steps after restart.

## 2026-12-29 — File plan recovery evidence

On 32e8ba9f83e574a1dfb855262adfea13dd8843ac a missing folder was marked returned by manual confirmation. Linux repeated the preceding focused command after adding encrypted receipt capture (520 passed, zero failures or skips). After refining the message and extending the replacement test, 10 focused reconciliation cases passed. Confirmation establishes the current output identity for later comparison. It does not establish which process created it. Plans without persisted inputs receive only a manual acknowledgement.

## 2026-12-29 — Main run retention and interrupted moves

Base main 94cefa484af2bd6e81c1dd140db689e41c990a14 passed twelve Android interactions in 52463880087. Windows run 52463880187 recorded 2745 passed and 26 skipped, plus successful reinstall, upgrade and Chromium. The dependency audit flagged Pillow 13.0.0 CVE-2026-137940.
Six interrupted move cases failed before the fix. The Linux recovery group plus test_file_move_recovery.py passed 560 tests. A subsequent source-parent replacement case failed before adding directory identity checks. Final targeted selection across test_cleanup_workflow_runs.py, test_file_action_graph.py and test_remote_service.py (-k "cleanup_workflow_runs or move_reconciliation or completed_move") passed 31 tests. actionlint 1.7.12 and git diff --check passed. The pre-cleanup inventory contained 26 main pushes and three development runs.

## 2026-12-29 — Local source ZIP delivery

Main 3d92e40ec810269ff2c2e9940731c52ac3a8354d passed Android run 52466531385. Windows run 52466531468 recorded 2754 passed and 26 skipped with successful reinstall, migration and Chromium. Audit failed on Pillow CVE-2026-137940. Cleanup jobs 162309715920 and 162315264536 removed 12 Android and 11 Windows runs. The API then listed eight retained runs including all three development records.
Linux ran PYTHONPATH=src:. python -m pytest -q --import-mode=importlib tests/test_factory*.py tests/test_cleanup_workflow_runs.py with isolated HOME. 399 passed, 10 skipped. A real subprocess exited after linking the ZIP and before committing the receipt. Reconciliation preserved the original file. The interactive exporter produced sample_app-source.zip, 1061 bytes, SHA256 0e4f56fe48fd76ac31bce91c5a238ad4ea464e6d1a3abb1291d7b1453bbc9779. unzip -t verified all four entries. No ZIP member was executed.

## 2026-12-29 — Owner chat source preview

Base 1cfb18d40d524cfb62eb128aaca15b2da2382e74. Android 52469688002 succeeded. Windows 52469688073 recorded 2761 passed and 27 skipped, build and upgrade passed, audit failed on Pillow CVE-2026-137940. Cleanup jobs 162319901022 and 162323731861 each removed one obsolete run, eight retained. PyPI still lists GHSA-rr9w-vmjp-9cg9 on 13.0.0.

Linux pytest --import-mode=importlib tests/test_factory*.py tests/test_remote_service.py tests/test_cleanup_workflow_runs.py recorded 604 passed and 10 skipped. After also excluding shares nested under app data and adding verification coverage, tests/test_remote_service.py -k source_zip recorded 12 passed. Service tests cover consent, cancellation, replacement directories, permission changes, invalid names, tampering and missing receipts. No physical device or generated program was run.

## 2026-12-29 — Verified source download

Base d505c56a4a3a985beab3c451761b2665b2614c0e. Android 52472242052 passed 12 emulator tests. Windows 52472241987 recorded 2773 passed and 27 skipped, build, reinstall and upgrade succeeded, audit failed on Pillow CVE-2026-137940. Cleanup 162328452673 and 162333770472 removed one obsolete run each, eight retained.

Linux pytest --import-mode=importlib tests/test_relay.py tests/test_remote*.py tests/test_factory*.py tests/test_cleanup_workflow_runs.py recorded 731 passed and 10 skipped. A local encrypted relay delivered an Arabic request, two approvals with the same token, one receipt and a matching ZIP. Android unit and API 35 fixture tests added for digest mismatch and successful staging await hosted execution. No real phone or external relay tested.

## 2026-12-29 — Recover a reviewed source receipt after reconnect

Base main fd63fe9b9c6edca92d98cb2fffde94e4d3e68f45. Android 52513741428 passed 13 API 35 emulator tests. Windows 52513741382 passed build, reinstall and upgrade with 2775 tests passed and 26 skipped. Dependency audit failed on Pillow 13.0.0 CVE-2026-137940. Cleanup jobs 162468091874 and 162473822188 deleted one obsolete run each with eight retained.

- [Windows Setup](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52513741382/artifacts/18141958382) SHA-256 bd292b8efd089b4cd4a9d93d9b8a6f7924ae4c0a576e14512a218f294a2a3f9b
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52513741428/artifacts/18140079814) SHA-256 d36721fda71af6b207ffa646e1b837274af96c634cc946b876ca79ef7f1b2017

Linux pytest --import-mode=importlib tests/test_remote_service.py tests/test_remote_event_epochs.py tests/test_factory*.py tests/test_cleanup_workflow_runs.py tests/test_relay.py recorded 648 passed and 10 skipped. After adding natural-language recovery and removing input from permission errors, pytest --import-mode=importlib tests/test_remote_service.py -k 'source_zip or source_receipt' recorded 15 passed. Restart coverage reconstructs the assistant with the same database and state directory. No device reboot was performed.

## 2026-12-29 — Source delivery stage history

Base main 52b33b234b6c4aae72462e3998fc5e37362f2fcc. Android 52517060321 passed 13 API 35 emulator tests. Windows 52517060282 recorded 2778 tests passed and 26 skipped, build, reinstall and upgrade succeeded. Dependency audit failed on Pillow 13.0.0 CVE-2026-137940. Cleanup jobs 162479477711 and 162486574006 each deleted one obsolete run with eight retained.

- [Windows Setup](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52517060282/artifacts/18143527455) SHA-256 71cdf2ce4f78de0bb1b58014bbfd86600e30ad262b6097b29ac3f9367fcf8b27
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52517060321/artifacts/18143411669) SHA-256 30160299a40585588c86259ffde95cb7f880b2840bb89d22b04073bbdac7a985

Linux pytest --import-mode=importlib tests/test_factory*.py tests/test_remote_service.py tests/test_cleanup_workflow_runs.py tests/test_relay.py recorded 651 passed and 10 skipped. After refining expired consent and malformed names, pytest --import-mode=importlib tests/test_remote_service.py tests/test_factory_generator.py -k 'source_status or delivery_history or source_zip or source_receipt' recorded 19 passed. Covered missing and incomplete ledgers, stale output, interrupted writes and unchanged approval tokens.

## 2026-12-29 — Android reviewed document readback

Base main 2a9781bfbcc90f3dc17a072189bc36cb7532bcf5. Android 52520605584 passed 13 emulator tests. Windows 52520605592 recorded 2783 passed and 25 skipped, build, reinstall and upgrade passed. Dependency audit failed on Pillow 13.0.0 CVE-2026-137940. Cleanup 162491449246 and 162498535757 removed one obsolete run each with eight retained.

- [Windows Setup](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52520605592/artifacts/18145337655) SHA-256 f582dec6cb0d1a273cd856aab41b06c3b72bcea31ac357d728a805f42b3cbbef
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52520605584/artifacts/18145041276) SHA-256 939fb5e35e5a4f8bf70a59a4cc737493e166c65bb1e126ed6403769cfb88a1ba

Linux pytest --import-mode=importlib tests/test_android*.py tests/test_cleanup_workflow_runs.py passed 40. A temporary Java 21 harness compiled StagedDownload and RelayCrypto with an ApiException stand-in and verified local file readback at 0, 1, 65535, 65536, 65537 and 70000 bytes, rejection of trailing data and same-size substitutions for nonempty files. This does not exercise Android storage. API 35 coverage awaits hosted execution.

## 2026-12-29 — Paired phone readback reports

Base main 7723f66f89e19f366210627ac653e6c44eedd2c0. Android 52523969017 passed 14 API 35 tests including MediaStore readback. Windows 52523968848 passed build, reinstall and upgrade with 2781 tests passed and 27 skipped. Dependency audit failed on Pillow 13.0.0 CVE-2026-137940. Cleanup 162502469692 and 162507657365 deleted one obsolete run each with eight retained.

- [Windows Setup](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52523968848/artifacts/18147075971) SHA-256 c126fe7d2741966c5c568d7576b122555b6f7266a92bdb85c721d36e74fe617e
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52523969017/artifacts/18144998614) SHA-256 bae40c3133e259fe5a803b53c00329cc6d0eec54b98d02e14a43452db06fce3f

Linux pytest --import-mode=importlib tests/test_android*.py tests/test_remote*.py tests/test_factory*.py tests/test_relay.py tests/test_cleanup_workflow_runs.py recorded 760 passed and 10 skipped. After including the Android POST job identifier, pytest --import-mode=importlib tests/test_android_download_fixture.py tests/test_relay.py tests/test_remote_service.py -k 'phone_receipt or reviewed_source_zip or pinned_receipt' passed 3. Local relay, TLS and service tests covered authorization, idempotence, stale challenges, wrong hashes and sizes, session changes and expiry. No physical phone or external relay was exercised.

## 2026-12-29 — Android to desktop source delivery integration

Base main a27e36310413100412e8af43d9735ddca0ba53e8. Android 52527307788 passed 14 emulator tests. Windows 52527307754 passed build, reinstall and upgrade with 2784 passed and 26 skipped. Dependency audit failed on Pillow 13.0.0 CVE-2026-137940. Cleanup 162514671442 and 162520440951 removed one obsolete run each, eight retained.

- [Windows Setup](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52527307754/artifacts/18147538795) SHA-256 3c4bfd02104bf3798687c39b2b0a6cef3103eb8a2cd4225bfbcacef5a01642de
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52527307788/artifacts/18146083768) SHA-256 5a7a2357b0c8bd57e03010d6ac259605a39c17c2023edd5d2420a26467ef27a2

Linux pytest --import-mode=importlib tests/test_android*.py tests/test_cleanup_workflow_runs.py tests/test_remote_service.py -k 'android or cleanup or source_zip or source_status or phone_receipt' recorded 59 passed and 196 deselected. bash -n scripts/run_android_interactions.sh and actionlint .github/workflows/build-android.yml passed. A restricted Python import path exposed missing requests and license-expression dependencies. The TLS fixture round trip passed after adding both. Emulator execution pending.

## 2026-12-29 — Android source approval and save UI

Base main 5a277e0b96a96476cb5497eb2aa9ccb94473880d. Android 52530644782 passed 15 API 35 cases. Windows 52530644767 passed build, upgrade and reinstall with 2784 tests passed and 27 skipped. Audit failed on Pillow CVE-2026-137940. Cleanup 162526088759 and 162531594343 each deleted one obsolete run, eight retained.

- [Windows Setup](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52530644767/artifacts/18149476570) SHA-256 33800435982131efd1a7b95e59f7aa39955fe5821fc25418c5caf95215890c0c
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52530644782/artifacts/18149456232) SHA-256 2b3e21c357b4aee5740bcb1980d5779488883173ec7db31154728743060a0bfd

Linux pytest --import-mode=importlib tests/test_android*.py tests/test_cleanup_workflow_runs.py tests/test_remote_service.py -k 'android or cleanup or source_status or source_zip or phone_receipt' passed 59 with 196 deselected. A Java 21 smoke check of the extracted query matcher accepted Arabic and slash queries and rejected write and multiline commands. Hosted UI verification pending. The picker result is supplied by instrumentation.

## 2026-12-29 — Retire stale approval controls on event replay

Base main 8b175bb8d4b636a4aa6568dc85ab109fce438b02. Android 52533652868 passed 15 emulator tests including source approval, status, save UI and receipt with the document picker result substituted. Windows 52533652867 passed build, upgrade and reinstall with 2785 tests passed and 26 skipped. Audit failed on Pillow CVE-2026-137940. Cleanup 162535893945 and 162541333529 each removed one obsolete run, eight retained.

- [Windows Setup](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52533652867/artifacts/18150866300) SHA-256 03c2e0aff2f7aa54d23bb0da177d84444cafca8b9b694c601d69db96bffcc0c2
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52533652868/artifacts/18148614096) SHA-256 857c1b063048760f1659656edbc05ae05538b6b7c2bb11b7fde77fda0ff27955

Linux pytest --import-mode=importlib tests/test_mobile*.py tests/test_remote*.py tests/test_android*.py tests/test_relay.py tests/test_cleanup_workflow_runs.py recorded 407 passed. With the extended TLS replay case, pytest --import-mode=importlib tests/test_android_source_fixture.py tests/test_mobile_server.py -k 'disposable or approval or preview or opaque' recorded 6 passed and 18 deselected. Tests covered replacement across pages, expiry, cancellation, reuse against a fresh preview and post-approval token removal. Activity recreation awaits hosted emulator verification.

## 2026-12-29 — Narrow packaged image runtime

Base main d8c7c1e682262d354e719ed10487f6996032fe72. Android 52536699684 passed 15 emulator tests including cancellation and recreation. Windows 52536699750 passed build, reinstall and upgrade with 2787 tests passed and 26 skipped. Audit failed on Pillow CVE-2026-137940. Cleanup 162546424640 and 162554927989 removed one obsolete run each, eight retained.

- [Windows Setup](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52536699750/artifacts/18152620956) SHA-256 584dc65f98c6417fef1043910e69996573265193de4a935bf8236eb89ef50e00
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52536699684/artifacts/18152315131) SHA-256 863b9bae8f9b26229e85955c9520049d0169b3bfb7c4f46565414bd2212cdc9c

Linux pytest --import-mode=importlib tests/test_packaged_image_runtime.py tests/test_local_ocr.py tests/test_image*.py tests/test_packaging_branding_v143.py tests/test_cleanup_workflow_runs.py recorded 76 passed and 8 skipped. python launcher.py --self-test passed with Pillow 13.0.0. The PyInstaller spec compiled. Frozen checks await hosted Windows execution.

[GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) concerns arithmetic in ImageMath. Source inspection found no direct application use. The frozen checks test module availability and collected native files. They do not patch developer environments or establish that the entire dependency is safe. Do not waive the strict audit.

## 2026-12-29 — F3 worker lifecycle identity and failure retention

Base main a32deb75cbbaa37a158586c95dfbbe09185ad46d. Android 52540541633 passed 15 emulator tests. Windows 52540541620 recorded 2793 passed and 25 skipped, packaged image runtime self-test, reinstall and upgrade passed. Audit failed on Pillow CVE-2026-137940. Cleanup 162560160053 and 162567614678 each removed one obsolete run, eight retained.

- [Windows Setup](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52540541620/artifacts/18154071561) SHA-256 4e149d886c6a9d17aac9b71db8889eb23127a1191e58dceaac10d89d70cf7826
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52540541633/artifacts/18153760778) SHA-256 4a015595848611f7af92a74c35bf85358ce48ee508d9d344ef798ab82fde141a

Linux pytest --import-mode=importlib tests/test_factory_worker_vm_lifecycle.py passed 39. pytest --import-mode=importlib tests/test_factory*.py tests/test_cleanup_workflow_runs.py recorded 409 passed and 10 skipped. Covered nil IDs, VSOCK wildcard boundaries, policy-specific ownership, nonconsecutive duplicate IDs and interrupted cleanup. Pure reducer tests only. No VM, generated code or guest installation.

## 2026-12-29 — Offline lifecycle journal replay

Base main 4f26bb2e651ba929ac1fa790cbe11b65e022f55f. Android 52544271208 passed 15 emulator tests. Windows 52544271268 recorded 2801 passed and 26 skipped, build, reinstall and upgrade succeeded. Dependency audit failed on Pillow CVE-2026-137940. Cleanup jobs 162573029888 and 162582139998 each removed one older run with eight retained.

- [Windows Setup](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52544271268/artifacts/18156425902) SHA-256 265c97d67b8bcb22f3d843df2c87d5f850434ed3ff9d8e17204444ef48437135
- [Android Debug](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/52544271208/artifacts/18153513650) SHA-256 dd3eeef3cb9caad78d248bf516289068aa1c88cd559fb7f6ae771f3a80da2adb

Linux pytest --import-mode=importlib tests/test_factory_worker_vm*.py passed 45. pytest --import-mode=importlib tests/test_factory*.py tests/test_cleanup_workflow_runs.py recorded 415 passed and 10 skipped. Tests used synthetic checkpoints for all active phases, interrupted cleanup, altered requests and histories, duplicate fields and replay limits. No independent checkpoint provider, real worker or generated program was run.
