# Performance report

Measurements below come from Linux development runs. GUI startup, Windows idle resources, speech, screen streaming, Android battery, and network recovery require separate measurements on the target hardware. The Android debug APK is approximately 198 MiB. Runtime memory is measured independently from artifact size.

## Linux local model smoke measurement

Four sequential synthetic requests against llama.cpp b12823 and Qwen3-0.6B Q4_K_M used a 4,096-token context and four CPU threads. Observed wall times were 1.159 seconds for English window inventory, 0.282 for Arabic window inventory, 0.229 for Arabic installed applications, and 0.270 for the Arabic definition question. Both Arabic inspection requests returned without a tool, so those latencies exclude Windows work and do not represent successful completion. The server process reported a peak resident set of 1,231,780 kB after these requests. No Windows or phone performance was measured. [Pinned test model](https://huggingface.co/bartowski/Qwen_Qwen3-0.6B-GGUF/tree/60b85c0e3d8fe0f6474f406922a26d12aca4550d)

## Launcher self-test and SQLite workload

Run from the repository checkout with the project dependencies available.

```sh
PYTHONPATH="$PWD/src" python tools/profile_local_runtime.py
```

One run in the shared Linux development environment used x86-64, Python 3.12.14 and SQLite 3.53.1. The probe creates a temporary profile and database with 25 sessions and 40 synthetic messages each. It checks the returned history, search match, and reopened session.

| Operation | Samples | Median wall time | p95 wall time |
| --- | ---: | ---: | ---: |
| Launcher self-test subprocess | 5 | 289.868 ms | 427.585 ms |
| Insert one message through ChatDB | 1,000 | 0.808 ms | 1.524 ms |
| Read the 30 latest messages for one session | 30 | 0.184 ms | 0.464 ms |
| Find one session by a marker in its messages | 30 | 0.360 ms | 0.801 ms |

SQLite initialization took 7.984 ms and reopening took 2.888 ms. Percentiles use nearest rank. The five-sample startup tail is the slowest run. The launcher times cover process startup, imports and packaged-startup self-test checks, with no GUI window or network request. SQLite times include connection and transaction handling. The result characterizes this bounded workload on this filesystem. It gives no estimate for concurrent writes, large archives, or target-device latency.

## قياس جولة d2083ca

في Linux مع Python 3.12 وSQLite 3.53، كان وسيط تشغيل فحص المشغّل 464 مللي ثانية من خمس محاولات. بلغ وسيط قراءة آخر 30 رسالة 0.178 مللي ثانية، ووسيط البحث في 1000 رسالة 0.348 مللي ثانية. هذه عينات اصطناعية محلية، وقياس زمن الصوت والربط يحتاج الأجهزة المستهدفة.

## متابعة خصوصية SQLite

بعد تفعيل `secure_delete`، بلغ وسيط الإدراج 0.864 مللي ثانية والـp95 بلغ 1.703 مللي ثانية على 1000 رسالة اصطناعية في Linux. بلغ وسيط قراءة 30 رسالة 0.204 مللي ثانية. هذه القياسات تصف التشغيل المحلي دون مقارنة مضبوطة قبل وبعد.


## Encrypted SQLite snapshot workload — 2026-12-02

A synthetic Linux/Python 3.13.5 run created a protected profile database and inserted 500 messages, each containing approximately 500 bytes, with one encrypted snapshot publication per transaction. Initialization measured 8.41 ms; the 500 commits took 0.877 s total (1.75 ms mean per commit); the final encrypted database file was 450,594 bytes. This is a single bounded sample, not a percentile study or a guarantee for large databases, concurrent workloads, Windows filesystem behavior or physical devices.
