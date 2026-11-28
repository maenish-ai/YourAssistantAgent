# Performance report

Not measured. This environment is Linux and is not the target Windows laptop with 4 GB RAM or the Samsung phone. There are no valid idle, chat, speech, multistep, screen-streaming or parallel-task CPU/RAM/latency measurements in this report. The Android debug APK size is approximately 198 MiB; compressed model/binary sizes are not runtime RAM measurements. Measure actual workloads and memory peaks on the target devices before making performance claims.

## Linux local model smoke measurement

Four sequential synthetic requests against llama.cpp b12823 and Qwen3-0.6B Q4_K_M used a 4,096-token context and four CPU threads. Observed wall times were 1.159 seconds for English window inventory, 0.282 for Arabic window inventory, 0.229 for Arabic installed applications, and 0.270 for the Arabic definition question. Both Arabic inspection requests returned without a tool, so those latencies exclude Windows work and do not represent successful completion. The server process reported a peak resident set of 1,231,780 kB after these requests. No Windows or phone performance was measured. [Pinned test model](https://huggingface.co/bartowski/Qwen_Qwen3-0.6B-GGUF/tree/60b85c0e3d8fe0f6474f406922a26d12aca4550d)
