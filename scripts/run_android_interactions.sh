#!/usr/bin/env bash
# Exercise only the single disposable emulator created by the Android CI job.
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" == true && "${RUNNER_ENVIRONMENT:-}" == github-hosted ]]
[[ "$(adb get-serialno)" =~ ^emulator-[0-9]+$ ]]
[[ "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" == 1 || "$(adb shell getprop ro.boot.qemu | tr -d '\r')" == 1 ]]
ready="$(mktemp -d)"
pids=()
mappings=()
cleanup() {
    for device_port in "${mappings[@]}"; do adb reverse --remove "tcp:$device_port" || true; done
    for pid in "${pids[@]}"; do
        kill "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    done
    rm -f "$ready/18443" "$ready/18444" "$ready/18445" "$ready/18446" "$ready/18447" "$ready/18448" "$ready/18449"
    rmdir "$ready"
}
trap cleanup EXIT

start_fixture() {
    local script=$1 device_port=$2 port='' pin='' pid
    PYTHONPATH=src python "$script" >"$ready/$device_port" &
    pid=$!
    pids+=("$pid")
    for attempt in {1..100}; do
        kill -0 "$pid"
        if [[ -s "$ready/$device_port" ]] && read -r port pin < "$ready/$device_port"; then break; fi
        sleep 0.1
    done
    [[ "$port" =~ ^[0-9]{1,5}$ && "$pin" =~ ^[a-f0-9]{64}$ ]]
    adb reverse --no-rebind "tcp:$device_port" "tcp:$port"
    mappings+=("$device_port")
    printf -v "$3" '%s' "$pin"
}

start_fixture scripts/android_loopback_fixture.py 18443 fingerprint
start_fixture scripts/android_message_fixture.py 18444 message_fingerprint
start_fixture scripts/android_zip_fixture.py 18445 zip_fingerprint
start_fixture scripts/android_dictation_fixture.py 18446 dictation_fingerprint
start_fixture scripts/android_desktop_fixture.py 18447 desktop_fingerprint
start_fixture scripts/android_download_fixture.py 18448 download_fingerprint
start_fixture scripts/android_source_fixture.py 18449 source_fingerprint
timeout 180s adb shell am instrument -w -r -e yaaFingerprint "$fingerprint" \
    -e yaaSourceFingerprint "$source_fingerprint" -e yaaDownloadFingerprint "$download_fingerprint" -e yaaDesktopFingerprint "$desktop_fingerprint" -e yaaDictationFingerprint "$dictation_fingerprint" -e yaaZipFingerprint "$zip_fingerprint" -e yaaMessageFingerprint "$message_fingerprint" \
    ai.maenish.yourassistant.test/androidx.test.runner.AndroidJUnitRunner \
    | python scripts/verify_android_instrumentation.py
