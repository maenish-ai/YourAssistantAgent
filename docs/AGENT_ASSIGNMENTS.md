# Engineering assignments

The root orchestrator owns integration, remote service coordination, acceptance evidence and local Git checkpoints. The following paths are the actual native agent IDs for the 28 November 2026 kickoff.

| Agent ID | Assignment and file ownership | Latest status |
| --- | --- | --- |
| `/root/cognitive` | Model and tool contracts, runtime, streaming adapter and dedicated tests | COMPLETED. 44 provider tests, six evaluation tests, real Qwen3 probe. |
| `/root/memory` | Memory provenance and privacy, storage and dedicated tests | COMPLETED. 87 privacy tests, eight backup and privacy tests. |
| `/root/windows` | Desktop input and recovery, Windows controls and dedicated tests | COMPLETED. 65 Windows simulation tests and acceptance procedures. |
| `/root/android` | Android lifecycle and cross-device event protocol, excluding capture-specific sources | COMPLETED. Epoch, stop and approval catch-up fixes verified; 67 Android tests and both builds. |
| `/root/multimodal` | Voice, vision and capture, voice modules and dedicated tests | COMPLETED. Audio and OCR tests, plus real synthetic Arabic and English OCR. |
| `/root/security` | Defensive browser validation and dedicated security tests | COMPLETED. Browser tests, Linux benchmark and epoch compatibility review delivered. |

Ownership is scoped to this integration batch. Shared contracts are reviewed before integration. [Task graph](PARALLEL_TASK_GRAPH.md)

## متابعة هذه الجولة

أكمل `/root/security` اختبارَي قاعدة البيانات الخاصين بعزل الاستئناف. توقف تشغيل `/root/cognitive` و`/root/memory` و`/root/windows` و`/root/android` و`/root/multimodal` بسبب حد الاستخدام. تولّى المنسّق تدقيق معاملات الأدوات وأبقى العمل المستقل جاريًا.

## الحالة بعد تجديد الاستخدام

- `/root/cognitive` و`/root/memory` و`/root/windows` و`/root/multimodal` و`/root/security` أكملوا العمل أو المراجعة المخصصة لهذه الجولة. أُخذت ملاحظة الأمان عن الإيقاف في تعديلات المنسّق.
- `/root/android` أكمل زر حالة آخر مهمة. نجح 68 اختبارًا وفحص البناء.

## جولة المتابعة من 683c817

- عالج `/root/cognitive` اختيار مسار فتح الموقع باللهجة الأردنية.
- نفّذ `/root/android` اختصار إعدادات Wi-Fi المحلي وتحقق من بناء Android.
- عالج `/root/multimodal` قراءة PNG الشفاف، وعالج `/root/security` قبول نتائج جسر المتصفح.
- حدّد `/root/windows` سيناريو التحقق المادي من إيصال الكتابة بعد إعادة فتح Android، مع توثيق عدم توفر الأجهزة.
- يتولى `/root/memory` تشفير ملاحظات المالك وترحيلها، ويربط المنسّق التشفير بمسار فتح التطبيق ويختبره مع الخطط.

## ثلاثة وكلاء في جولة d2083ca

| الوكيل | نطاق الملفات | العمل |
| --- | --- | --- |
| `/root/ai_three` | توجيه النوايا واختباراته | ترتيب قراءات الجرد المحكية وتوسيع أوامر قراءة الصفحة |
| `/root/windows_three` | تنفيذ إدخال Windows واختباراته | تثبيت هدف كتابة الرابط وفحص الإذن أثناء الاختصار |
| `/root/android_three` | مجلد Android | إعادة تطبيق الإمكانات المصرّح بها عند إعادة تشغيل Windows |
| المنسّق | الخدمة المشتركة ووثائق الدمج | ربط الجرد المحكي بالمنفّذ المعتمد والتحقق من الخطوات والخصوصية |

## متابعة 09671a9

- `/root/ai_three` وسّع فهم صيغ طلب قوائم الجرد باللهجة الأردنية.
- `/root/windows` فصل فحص مسارين للملف نفسه عن تطابق محتوى ملفين مستقلين.
- `/root/android_three` ربط إعادة الاتصال التلقائية بالإقران المحفوظ.
- المنسّق ربط إذن التنفيذ بكل خطوة جرد وعرض نتيجة التحقق على الهاتف.

## متابعة 862a23c

- `/root/ai_three` نفّذ تتبع فشل قراءة أدوات النموذج.
- `/root/windows` فحص هوية مسار مصدر النسخ وحماية الوجهة عند النشر.
- `/root/android_three` عالج إلغاء معاينة الصوت أثناء انتظار معرّف الوسيط.
- المنسّق ربط نتيجة فحص المسارات بجلسة المحادثة وإشارات الإيقاف والإذن.

## متابعة cc15644

- `/root/ai_three` قلّل بقايا النص من ترحيل ملاحظات المالك في SQLite.
- `/root/windows` تحقّق من هوية الوجهة المنشورة في عمليات الملفات.
- `/root/android_three` ربط انتهاء نطق الرد بمعرّف الرد الحالي.
- المنسّق أضاف إعادة فحص عدد اختصارات البرامج من سجل المهمة.

## متابعة de7dd42

- `/root/ai_three` حصّن انتقالات سجل الخطوات من الإشارات المتأخرة.
- `/root/windows` حجب أسماء أجهزة Windows المحجوزة في مسارات الملفات.
- `/root/android_three` حسّن إلغاء تسجيل الميكروفون عند غياب العينات.
- المنسّق تحقّق من الإيقاف بعد تسجيل خطوة نقل وقبل إرسالها للتنفيذ.

## استئناف 9505491

- `/root/ai_three` تابع تمييز الإجراء المرسل عن دليل نتيجته.
- `/root/windows_receipt` راجع ثبات إيصالات Windows واختبر واجهة الربط. استُخدم بدل وكيل Windows غير المتاح.
- `/root/android_three` عاد للعمل بعد حد الاستخدام ونفّذ التمييز بين تعذّر الاستعلام ورد حالة غير مؤكدة.
- المنسّق حصّن إيصال الكتابة الدائم واختبر تكامل النظامين محليًا.

## متابعة f921284

- `/root/ai_three` تحقق من بنية دليل قراءة الصفحة وسجّل نتيجة القراءة.
- `/root/windows_receipt` تحقق من هوية الملف بعد نقله إلى مجلد الاسترداد.
- `/root/android_three` راجع أذونات الاستماع عند وصول إجراءات مؤجلة.
- المنسّق فصل سجل نتيجة نقل الملف عن إشعار المحادثة الذي قد يصبح قديمًا.


## MASTER DEVELOPMENT PROMPT V3.0 — current workstream map (2026-12-03)

| Workstream | Ownership | Immediate focus | Execution status |
| --- | --- | --- | --- |
| Agent 1 — Intelligence and Cognitive Architecture | Provider contracts, reasoning, context, semantic/episodic memory, planning, tool selection and continuity | Audit provider abstraction and obtain a real trusted local embedding/model evaluation path | Assigned as a workstream; no independent agent process is claimed in this session |
| Agent 2 — Autonomous Software Factory | Requirements-to-plan, project scaffolding, code generation, test/debug loop, build/package and documentation | Audit existing workflow/task graph and identify sandboxed build/packaging gaps | Assigned as a workstream; no independent agent process is claimed in this session |
| Agent 3 — Platforms, Cloud and Infrastructure | Windows, Android, relay/cloud, secure transfer, deployment, monitoring and CI | Track exact-head Windows/Android CI, physical-device/relay acceptance gaps and the single final post-merge verification | Assigned as a workstream; no independent agent process is claimed in this session |
| Central supervisor — ChatGPT | Shared contracts, dependency ordering, review, integration, regressions, evidence and publication | Maintain one checkpoint and prevent overlapping implementation | Active supervisory role; no claim of three parallel native workers |

Publication policy (latest owner instruction): keep all code, tests, fixes and documentation on `codex/cognitive-development`; push coherent verified checkpoints to that branch only. Do not merge individual milestones or create intermediate PRs to `main`. Keep PR #8 Draft as the candidate for one final reviewed integration PR. Merge to `main` once only after the entire project meets F0–F6 and every required platform, physical-device, independent security, exact-head CI, review and branch-protection gate. Never push directly to `main` or force-push. The 20-minute cadence is for development-branch checkpoints, never partial main merges.

## الدفعة المحلية الأولى من d99809d

| الوكيل | ملكية الملفات | التسليم |
| --- | --- | --- |
| `/root/ai_three` | مشغّل Python واختبارات اختيار المزوّد | فصل النقل إلى Groq والنقل المحلي، 50 اختبارًا موجّهًا |
| `/root/windows` | وحدة حزم المصنع واختباراتها | ZIP حتمي وبصمة SHA-256، 25 اختبارًا |
| `/root/android_three` | Android | حل ترتيب تحديث الإملاء والموافقات في صفحة الأحداث |
| المنسّق | الدمج والسجلات | مراجعة التغييرات والاختبارات والنشر كدفعة واحدة |


## Current workstream checkpoint — exact head `bf71809` — 2026-12-03

| Workstream | Current verified progress | Next bounded task | Execution truth |
| --- | --- | --- | --- |
| Agent 1 — Intelligence and Cognitive Architecture | Encrypted provider settings/runtime; Groq, local, OpenAI-compatible and Anthropic adapters; mocked tool-loop and credential-refresh tests | Trusted real multilingual embedding evaluation; provider-native Gemini continuation persistence | Work integrated by the supervisor; no independent agent process is claimed |
| Agent 2 — Autonomous Software Factory | Inert source ZIP and heuristic credential preflight remain the current factory boundary | Reviewed project manifests, generation, dependency policy and OS-isolated build backend | Workstream assigned; no independent agent process is claimed |
| Agent 3 — Platforms, Cloud and Infrastructure | Exact-head Windows/Android CI, unsigned packages and API 35 emulator startup passed | Physical-device, external relay/network, browser/audio, signing and independent security acceptance | Workstream assigned; no independent agent process is claimed |
| Central supervisor — ChatGPT | Reviewed provider boundaries, credential refresh, localized setting IDs, test evidence and release gates | Keep the next batch isolated and update acceptance evidence | Active supervisory role; no claim of three parallel native workers |

PR #5 remains Draft and unmerged. Development stays on `codex/cognitive-development`; main remains unchanged. The next coherent implementation batch should focus on real multilingual embedding evaluation or the factory's sandbox design, not claim V3.0 production readiness.


## Supervisor checkpoint — Factory workstream — 2026-12-03

| Workstream | Current scope | Next bounded task | Execution truth |
| --- | --- | --- | --- |
| Intelligence and Cognitive Architecture | Provider registry, encrypted named secrets, Anthropic mocked adapter; live provider and real multilingual embedding evidence remain open | Continue provider-specific acceptance and real-model evaluation when authorized services/data are available | Supervised lane; no independent agent process claimed in this session |
| Autonomous Software Factory | Inert source archive only; sandbox architecture proposal recorded in `FACTORY_SANDBOX_DESIGN.md` | F0 strict manifest, fixed profile registry, backend protocol and fail-closed tests after exact local checkout is restored | Supervised lane; no independent agent process claimed in this session |
| Platforms, Cloud and Infrastructure | Hosted Windows/Android CI and emulator smoke test pass; physical devices, external relay/network/audio and signing remain open | Continue physical acceptance when owner hardware and authorized credentials are available | Supervised lane; no independent agent process claimed in this session |
| Central supervisor | Reconcile PR description, preserve exact-head evidence, review architecture and acceptance gates | Keep the next batch isolated; no code edits without an exact local checkout | Active supervisory role |


## Supervisor continuation — latest hosted CI — 2026-12-03 — `3f4f02d`

- Exact PR-head Windows and Android workflows are green: [Windows 47181377812](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47181377812), [Android 47181377766](https://github.com/maenish-ai/YourAssistantAgent/actions/runs/47181377766).
- Current executable code remains at the previously tested provider/factory source baseline `bf71809`; commits through `3f4f02d` add documentation only.
- The local workspace remains unavailable at the exact development head. No executable edits or local tests are claimed. Factory F0 cannot be safely implemented until exact-source recovery.
- PR #5 remains Draft; `main` is unchanged. Continue publication through reviewed PRs only after coherent batch review and exact-SHA checks.


## Exact PR-head verification — 2026-12-03 — `9225e3b`

- Windows 1,289 passed / 4 skipped, all Windows build/package and dependency/static-security jobs passed; Android tests, lint, Debug/unsigned Release and API 35 emulator startup passed.
- Artifacts and exact GitHub digests are recorded in `TEST_EVIDENCE.md`.
- This is hosted CI only. Physical devices, live providers, real embedding quality, independent security review and production signing remain open.
- The current Library ZIP is stale and no matching local checkout is available. No executable edits or local test claims are made.


## Exact-source recovery and API blocker fix — 2026-12-04

| Workstream | Current verified progress | Next bounded task | Execution truth |
| --- | --- | --- | --- |
| Intelligence and Cognitive Architecture | Anthropic adapter now omits removed sampling fields; direct request-body regression covers temperature/top_p/top_k | Verify corrected exact-head CI; perform live Anthropic acceptance only with authorized credentials | Implemented by central supervisor in the exact recovered checkout; no independent agent process claimed |
| Autonomous Software Factory | Inert source archive remains the only implemented factory primitive; sandbox design is a proposal | Resume F0 strict manifest/backend contract only after provider fix is published and verified | No generator or sandbox execution implementation is claimed |
| Platforms, Cloud and Infrastructure | Exact source tree recovered; base-head Windows and Android hosted checks were green | Verify corrected commit on Windows/security and Android CI | Local Python checks only; no physical-device acceptance claimed |
| Central supervisor | Supplied ZIP tree exactly matches commit `115f4f1`; Anthropic compatibility fix and regression tests added locally | Publish one coherent reviewed commit, inspect exact-head CI, then resume Factory F0 | Sequential workstream coordination; no independent workers claimed |

`main` remains unchanged. PR #5 remains Draft pending corrected exact-head CI and review. V3.0 is not 100% accepted.

## 2026-12-04 — Factory F0–F2 local batch (sequential supervision)

| Workstream | Local result | Next gate | Boundary |
| --- | --- | --- | --- |
| Intelligence and Cognitive Architecture | Existing merged provider/Anthropic compatibility baseline retained | Live provider and real Arabic embedding evaluation | No live credentials or model-quality acceptance claimed |
| Autonomous Software Factory | F0 contract, F1 inert Windows source-ZIP generator and F2 lock/cache/SBOM foundation implemented locally | Publish coherent PR, exact-head CI, then F2.1 trusted catalog and F3 isolation | No dependency install or generated-code execution |
| Platforms, Cloud and Infrastructure | Existing hosted Windows/Android baseline retained | Re-run Windows/security and Android CI on this candidate SHA | No physical-device acceptance claimed |
| Central supervisor | 124 focused tests passed; startup/compile/extension syntax passed | Publish development-branch candidate and inspect exact-head CI | Sequential work only; no independent agent process claimed |


## 2026-12-04 — current supervised assignments

| Workstream | Current state | Next bounded gate | Acceptance boundary |
| --- | --- | --- | --- |
| Intelligence and Cognitive Architecture | Existing provider and Anthropic compatibility baseline retained; exact baseline CI green | Real provider interoperability and measured Arabic/multilingual embedding relevance | No live credentials or real-model quality acceptance claimed |
| Autonomous Software Factory | F0–F2 on development baseline; F2.1 Ed25519 catalog verifier staged for review | Exact-head CI, then authoritative catalog publisher/trust-root lifecycle; F3 OS isolation after independent review | No dependency acquisition, installation, build worker or generated-code execution |
| Platforms, Cloud and Infrastructure | Windows/security and Android CI passed on baseline `eb51cd3` | Re-run both workflows on the integrated F2.1 exact head; physical device/network/audio checks remain | Baseline CI is not physical-device acceptance or production signing |
| Central supervisor | Sequential coordination and evidence review | Integrate only after exact-head CI; maintain checkpoint, roadmap, acceptance and test evidence | No independent agents are claimed as running |

The temporary staging branch is `codex/f2.1-trusted-catalog-staging`. The intended integration target remains `codex/cognitive-development`; `main` stays unchanged.


F2.1 acceptance now includes a caller-supplied non-empty SPDX LicensePolicy allowlist. No implicit license approval is permitted; the gate blocks missing or disallowed policy. Current policy-hardened staging candidate is awaiting fresh exact-head CI; the earlier green candidate is not reusable evidence.


## F2.1 integration checkpoint — 2026-12-04

The signed-catalog verifier and caller-supplied SPDX LicensePolicy are now merged into `codex/cognitive-development` at `01468df`; exact-head Windows/security and Android CI passed. The next factory workstream is the authoritative publisher and durable trust-root lifecycle. F3 remains a hard prerequisite before execution. No production publisher, signing key, or independent agent run is claimed.


Strict SPDX parser follow-up: verify the pinned `license-expression==30.4.4` / `boolean.py==5.0` integration against SPDX List 3.26, exception-aware allowlisting, unknown-ID rejection, pip-audit and exact-head Windows/Android CI. Do not reuse the earlier `01468df` CI result for this new code/dependency head.

## 2026-12-07 — current supervised workstream state

| Workstream | Current verified state | Next gate | Boundary |
| --- | --- | --- | --- |
| Intelligence and Cognitive Architecture | Existing provider/memory foundation retained; no new live-provider quality claim in this batch | Real provider and Arabic/multilingual quality evaluation | No live credentials or measured quality acceptance claimed |
| Autonomous Software Factory | F0–F2.1 inert foundations, artifact-aware catalog v2, trust bundle, publisher preparation; bounded PyPI/OSV refresh orchestration added locally | Publish source-refresh batch, exact-head CI, then operational publisher/key/anchor design and F3 | No package downloads, installation or generated-code execution |
| Platforms, Cloud and Infrastructure | Existing Windows/Android hosted CI remains green on code head `64aacf8` | Re-run exact-head CI for the new source SHA; physical device/network/audio checks remain | Hosted emulator/CI is not physical-device acceptance |
| Central supervisor | Sequential review; no independent agent process claimed | Maintain exact SHA, evidence, PR and handoff; continue next unblocked gate | No fabricated parallel-agent or Codex local-execution claims |

## 2026-12-07 — exact-head CI and API export review update

| Workstream | Verified state | Next gate | Boundary |
| --- | --- | --- | --- |
| Autonomous Software Factory | `2b05ff2` source-refresh orchestration passed exact-head Windows (1,533 passed, 3 skipped) and Android CI; public package export correction is locally tested (124 focused / 360 combined) | Publish export correction and rerun exact-head platform CI; continue production publisher/key/anchor design and F3 | No remote catalog upload, package install or generated-code execution |
| Platforms, Cloud and Infrastructure | Windows installer and Android Debug/unsigned Release artifacts built; API 35 emulator launched MainActivity | Physical Windows/Android/network/audio acceptance remains | CI artifacts are unsigned; emulator is not physical-device acceptance |
| Central supervisor | Sequential repository review; no independent agent or Codex execution claimed | Keep evidence and PR handoff current; continue next unblocked gate | No claims beyond recorded tests/CI |

## 2026-12-07 — exact-head CI acceptance update

| Workstream | Verified state | Next gate | Boundary |
| --- | --- | --- | --- |
| Autonomous Software Factory | \`a26b51d\` public refresh API export; exact-head Windows 1,534 passed / 3 skipped and Android CI passed | Remote publisher/refresh, root/signer custody, genuine independent anchor and F3 security review | No package installation or generated-code execution |
| Platforms, Cloud and Infrastructure | Windows installer and Android Debug/unsigned Release built; Android API 35 emulator launched MainActivity | Physical Windows/Android and live provider/network/browser/audio acceptance | CI artifacts unsigned; emulator is not physical-device acceptance |
| Central supervisor | Exact-head local checkout and wheelhouse verified; 124 focused / 360 combined tests passed | Maintain current handoff and continue remaining acceptance gates | No independent agent/Codex execution claimed |

## 2026-12-07 — current F3 continuation after anchor conformance

| Workstream | Current verified state | Next bounded gate | Acceptance boundary |
| --- | --- | --- | --- |
| Intelligence and Cognitive Architecture | Existing provider/runtime/memory foundations retained; no new live-provider quality claim in this batch | Continue the highest-value unblocked cognitive task after the F3 protocol checkpoint | No live credentials or real-model relevance acceptance claimed |
| Autonomous Software Factory | F0–F2.1 inert/trusted-catalog foundations retained; F3 includes authenticated worker channel, publication journal, POSIX/Windows host quarantine and a provider-neutral anchor conformance harness | Complete exact-head CI for the 32-client conformance stress follow-up, then define the Hyper-V/VSOCK lifecycle broker contract | No production CAS provider, worker registration, dependency install or generated-code execution |
| Platforms, Cloud and Infrastructure | Exact-head Android CI passed; Windows/security CI for the anchor harness passed on parent `2ee8a81`; 32-client follow-up remains local | Verify exact-head Windows/security for the follow-up, physical Windows/Android, Hyper-V availability, browser/network/voice and signing acceptance | Hosted CI/emulator is not physical-device or production-release acceptance |
| Central supervisor | Sequential ChatGPT/repository-tool supervision; no independent agent process claimed | Maintain one Draft PR #8, exact-SHA evidence and resumable handoff | No fabricated Codex credit use, parallel agents or production readiness |

The SQLite adapter is test-only. The current read/CAS interface still lacks a signed provider receipt, independent monotonic witness and rollback-monitor proof. No provider is selected or deployed, and no paid infrastructure is authorized.

## 2026-12-07 — F3 signed receipt and lifecycle reducer exact-head update

| Workstream | Current verified state | Next bounded gate | Acceptance boundary |
| --- | --- | --- | --- |
| Intelligence and Cognitive Architecture | Existing provider/runtime/memory foundations retained; no new live-provider quality claim | Continue next unblocked cognitive milestone after F3 protocol work | No live credentials or real-model relevance acceptance claimed |
| Autonomous Software Factory | Signed Ed25519 worker-run receipt verifier and pure VM lifecycle reducer published at 838ce711; Windows/security 1,680 passed / 17 skipped and Android CI passed | Verify exact-head CI for the signed-provider adapter conformance harness; then host broker adapter in a supported Windows/Hyper-V environment | No production CAS provider, independent witness, VM, backend registration or generated-code execution |
| Platforms, Cloud and Infrastructure | Windows Setup and Android Debug/unsigned Release artifacts built and hashes verified; API 35 emulator MainActivity started | Physical Windows/Android, Hyper-V, live provider/network/browser/audio and production signing acceptance | CI/emulator is not physical-device or production-release acceptance |
| Central supervisor | Exact source checkout and pinned wheelhouse verified; local 502-test broad regression and exact-head hosted CI recorded | Maintain one Draft PR #8, exact-SHA evidence, six-run retention and resumable handoff | No independent agents or Codex execution claimed |

The signed SQLite adapter is test-only. Production provider selection, credentials, independent witness/monitor and paid infrastructure remain unapproved. Keep the built-in backend registry empty and execution disabled.


## 2026-12-07 — Supervisor checkpoint after exact-head CI

| Workstream | Verified state | Next gate |
| --- | --- | --- |
| Intelligence/cognitive | Existing provider, memory and lexical retrieval foundations retained; synthetic lexical probe 12/12 only | Real multilingual model/embedding evaluation with authorized provider/model and reproducible dataset |
| Autonomous factory | F0–F2.1 foundations retained; F3 measurement, worker receipt, anchor protocol and lifecycle reducer remain prototypes | Real Windows Hyper-V/VSOCK broker, independently operated monotonic anchor/witness and rollback recovery, independent security review |
| Windows/Android | Windows full CI 1,694 passed/15 skipped and setup artifact; Android tests/lint/debug/unsigned release/API 35 emulator passed | Physical Windows/Android acceptance, live relay/network/browser/audio and authorized signing |
| Supervisor | Exact branch checkout and pinned wheelhouse restored; local F3 32/4, factory+ZIP+file+backup 508/10, cleanup 16 passed | Keep PR #8 Draft; continue only tasks that do not require unavailable host/provider/reviewer |

No independent agent process, paid provider, production anchor, Hyper-V VM or physical-device acceptance is claimed.

## 2026-12-10 — Sequential S1 batch
Intelligence: fixed-count read iteration and receipt fail-closure implemented/tested. Platform: exact base hosted CI verified; new CI required. Factory: F3 execution remains disabled. Central supervisor coordinated sequentially; no independent agents or Codex execution claimed.
