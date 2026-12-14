#!/usr/bin/env bash
# Exercise only the single disposable emulator created by the Android CI job.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
[[ "$(adb get-serialno)" =~ ^emulator-[0-9]+$ ]]
[[ "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" == 1 || "$(adb shell getprop ro.boot.qemu | tr -d '\r')" == 1 ]]
ready="$(mktemp)"
PYTHONPATH=src python scripts/android_loopback_fixture.py >"$ready" &
fixture=$!
mapped=false
cleanup() {
    if [[ "$mapped" == true ]]; then adb reverse --remove tcp:18443 || true; fi
    kill "$fixture" 2>/dev/null || true
    wait "$fixture" 2>/dev/null || true
    rm -f "$ready"
}
trap cleanup EXIT
for attempt in {1..100}; do
    kill -0 "$fixture"
    if read -r port fingerprint < "$ready"; then break; fi
    sleep 0.1
done
[[ "${port:-}" =~ ^[0-9]{1,5}$ && "${fingerprint:-}" =~ ^[a-f0-9]{64}$ ]]
adb reverse --no-rebind tcp:18443 "tcp:$port"
mapped=true
timeout 180s adb shell am instrument -w -r -e yaaFingerprint "$fingerprint" \
    ai.maenish.yourassistant.test/androidx.test.runner.AndroidJUnitRunner \
    | python scripts/verify_android_instrumentation.py
