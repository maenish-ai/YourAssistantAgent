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


## Natural-language read graph — phone acceptance

| Check | Expected result |
| --- | --- |
| Send an Arabic request for windows, tabs and files | The companion displays the proposed steps and their dependency order |
| Before owner approval | The companion shows a preview only; no Windows inventory action has run |
| Approve, then stop or cancel | The companion shows the task state; stop prevents subsequent steps |
| Reconnect after interruption | The original task remains addressable and any continuation requires a fresh approval |
| Review returned information | The phone shows tab titles and file names/basic metadata only, not URLs, paths or file contents |

Perform these checks on a physical phone paired to a physical Windows host. CI builds and simulated protocol tests do not establish real device acceptance.

## 2026-12-15 — Android pairing lifecycle

In الإعدادات, choose قطع الاتصال to stop automatic reconnection and retain the saved pairing. To remove it locally, open إعدادات الربط, choose نسيان الكمبيوتر and confirm. Cancellation keeps the saved computer and current draft. Confirmation clears the phone’s saved address, encrypted token, pairing fields and visible transcript. It does not revoke the computer’s token or stop tasks already delivered. Rotate the token on the computer when revocation is required.

## 2026-12-15 — Bilingual message round trip

On a paired test phone, send a bilingual message. Check that the outgoing receipt appears once and that the reply appears once after polling and reopening the screen. The receipt means the computer queued the request. Check the conversation before retrying an uncertain delivery. Choosing طلب مهمة على الكمبيوتر with a draft should offer to retain it or replace it with the command.

## 2026-12-15 — Android ZIP transfer

Require CompanionZipTest.zipUploadMatchesDesktopDigest on API 35. Compare a generated bilingual archive with the desktop receipt over pinned TLS. This exercises ApiClient directly. Check the system picker separately on physical devices.

## 2026-12-15 — Android dictation delivery and expiry

Require CompanionDictationTest.dictationMatchesDesktopDigest on API 35. The test APK includes half a second of generated mono AAC silence at 16 kHz. The pinned desktop endpoint accepts only those bytes and returns a digest with the original request identifier. Check microphone capture and transcription separately.

## 2026-12-16 — Desktop text recovery

Enter a draft on the desktop control screen. While waiting for verification, replace the draft with identical text. The original receipt must resolve without clearing the new draft. Verify an untouched draft clears on verification. An uncertain write requires inspecting the destination before explicitly submitting another operation.

## 2026-12-16 — Android desktop receipt verification

API 35 case ten closes the first client after POST and before querying completion. A new client and pending store must recover the original ID, reject another reservation, observe verified and exactly one receipt event, then clear the ID. This exercises a client reconnect. Phone process termination and real field input remain separate trials.

## 2026-12-17 — Staged Android downloads

API 35 case eleven lists and downloads a bilingual file through the pinned client and staging helper. On a physical device also check insufficient cache space, connection change during selection, cancellation and provider close failure. Allow free space for both a private temporary copy and the saved file, up to 256 MiB each. A picker can create an empty placeholder. A failed final provider write may require removing a partial document.
