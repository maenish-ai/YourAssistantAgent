# Android development candidate

Build with JDK 17, Android API 35 and build-tools 34.0.0. Use the repository Gradle wrapper and install the bundled voice converter dependency declared in the workflow. Leave production signing variables unset for this candidate.

```sh
cd android
bash gradlew :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleRelease
```

Use the test-signed APK at `android/app/build/outputs/apk/debug/app-debug.apk` on a spare Android test device. A normal update requires the same signing identity as the installed build. An unsigned release APK is a build artifact. Keep the original APK, prior companion version and a pre-upgrade snapshot of the Windows test profile. If signing prevents an in-place test, use a separate test device or profile. Treat removing the production installation as a separate decision because Android can remove its app data. [Build workflow](../.github/workflows/build-android.yml) · [Windows migration and rollback](WINDOWS_ACCEPTANCE.md)

## Physical checks

| Area | Evidence to capture |
| --- | --- |
| Pairing | Camera grant and denial, direct TLS QR, relay QR, and revocation of a test pairing. Use separate test credentials. |
| Network continuity | Pair over Wi-Fi, switch to cellular, then restart Windows. Capture event cursor reset, approved task receipt and any duplicate messages. |
| Text and screen | Enter Arabic and English into the intended Windows editor, change the foreground window mid-task, inspect the receipt, exercise mouse and keyboard, and test visible emergency stop. |
| Voice | Check microphone grant and denial, editable dictation, background cancellation and ignoring late transcripts. Measure direct preview audio arriving at the chosen Windows capture device and then in the browser. |
| Recovery | Interrupt a read-only inventory sequence after the first read and verify that the linked continuation runs only the remaining read after fresh approval. |
| Performance | Record startup, cold and warm connection time, message and voice latency, and battery usage with device model, OS version and network type. |

The project reports simulated tests and physical observations separately. [Acceptance matrix](ACCEPTANCE_MATRIX.md) · [Test report](TEST_REPORT.md)

## Local settings shortcuts

On a physical phone, open Settings in the companion and tap Wi-Fi, Bluetooth and battery settings separately. Confirm that each opens only the named system screen without pairing, changing a system setting automatically, or requesting additional permission. Return to the companion and verify that its connection state is unchanged. These are not remote Android automation capabilities.
