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
- `/root/android` يتحقق من زر حالة آخر مهمة وتوافقه مع نسخ الكمبيوتر السابقة.
