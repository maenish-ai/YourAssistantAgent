# Windows build and acceptance

The supported build uses 64-bit Windows, Python 3.11, Node.js and Inno Setup 6. The workflow packages a PyInstaller application directory and compiles a per-user installer. Perform these commands in a clean checkout of the candidate revision. Record the commit SHA and tool versions with the results. [Windows workflow](../.github/workflows/build-windows.yml) · [PyInstaller spec](../build_app.spec) · [Installer source](../installer/YourAssistantAgent.iss)

## Build an unsigned candidate locally

Run from the repository root in PowerShell. Install Node.js and Inno Setup 6 through the approved Windows software installation process before running the commands. If Inno Setup was installed elsewhere, adjust the compiler path.

```powershell
git rev-parse HEAD
py -3.11 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
$env:PYTHONPATH = "$PWD\src"
$env:PYTHONUTF8 = "1"
& $python -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency install failed" }
& $python launcher.py --self-test
if ($LASTEXITCODE -ne 0) { throw "Source startup check failed" }
node --check browser_extension/background.js
if ($LASTEXITCODE -ne 0) { throw "Browser extension syntax check failed" }
& $python -m pytest -q tests --import-mode=importlib
if ($LASTEXITCODE -ne 0) { throw "Windows test suite failed" }
& $python -m PyInstaller --noconfirm --clean build_app.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
$exe = Join-Path $PWD "dist\YourAssistantAgent\YourAssistantAgent.exe"
$process = Start-Process -FilePath $exe -ArgumentList "--self-test" -PassThru -Wait
if ($process.ExitCode -ne 0) { throw "Packaged startup check failed" }
$iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
& $iscc installer\YourAssistantAgent.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed" }
$setup = Get-Item ".\output\YourAssistantAgent-Windows-Setup-v6.0.0.exe"
$hash = (Get-FileHash -LiteralPath $setup.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $($setup.Name)" | Set-Content -LiteralPath ($setup.FullName + ".sha256.txt")
Get-AuthenticodeSignature -FilePath $setup.FullName | Select-Object Status
```

Expect Authenticode status `NotSigned` for this local candidate. Test the installer on a Windows test account with synthetic data and compare the SHA-256 before installation. The package includes the browser extension and excludes bundled model runtime payloads. A separately configured local model still requires its own server. [Runtime build inputs](../build_app.spec) · [Local model evaluation](TEST_REPORT.md)

## Upgrade and rollback

1. Keep a verified copy of the previous installer. Exit the Windows assistant before copying its data or running setup. The installer closes instances of `YourAssistantAgent.exe` during an update.
2. Before updating, take a consistent snapshot of the active config and data folders after the assistant and its dedicated browser session exit. The encrypted in-app backup can provide an additional recovery copy. The app uses `platformdirs` for its main config and SQLite data, and `%LOCALAPPDATA%\YourAssistantAgent` for the dedicated browser profile and legacy data. In the source checkout, resolve the active paths with `& $python -c "from yaa_lite.config import config_dir, data_dir; from yaa_lite.facebook_backend.paths import app_data_dir; print(config_dir(), data_dir(), app_data_dir(), sep=chr(10))"` after setting `PYTHONPATH` as above. Keep snapshots private because these folders can contain encrypted credential state, browser session data and chat history.
3. Install the candidate. The default program folder is `%LOCALAPPDATA%\Programs\Your Assistant Agent`. Start the candidate, confirm that existing settings and chats load, and verify whether the existing phone pairing still connects. Record any migration error before exercising task automation.
4. If rollback is required, exit the candidate and its dedicated browser session, retain a separate snapshot for diagnosis, and reinstall the previous installer. Restore the pre-upgrade data snapshot when the previous version cannot open migrated data. Restore only the intended test profile and verify chats, settings and pairing after restarting. Preserve newer data separately for later review. [Data paths](../src/yaa_lite/config.py) · [Browser profile paths](../src/yaa_lite/facebook_backend/paths.py) · [Installer behavior](../installer/YourAssistantAgent.iss) · [Backup service](../src/yaa_lite/backup/service.py)

## Physical Windows and Android acceptance

| Check | Expected observation |
| --- | --- |
| Installer and upgrade | Unsigned installer runs in an approved test environment under a standard Windows account. Native RichEdit test passes, the packaged assistant starts, and the test profile remains accessible after upgrade and rollback. |
| Desktop access | A paired phone discovers a visible Windows window and can focus it. Type Arabic text and an emoji into a disposable editor, then compare the exact text. Move and close a disposable window after review. Confirm lock screen and UAC remain unavailable through the companion. |
| Desktop text after Android restart | In a disposable Windows editor, confirm the field from Android and send a unique synthetic marker such as `اختبار اتصال 47 🌿`. Force-stop the Android companion from system settings while the result is pending, then reopen it with the same pairing and return to the desktop screen. Check that it looks up the original result and the marker occurs at most once in the editor. If the result remains uncertain, inspect the editor before deciding what to do. A fresh write must require field confirmation again. Record the phone's reported state and the marker count separately. |
| Browser and local files | Use a disposable browser session to open a known tab, check the requested tab changed, and close it without affecting a second tab. Extract a known ZIP into a test folder, compare the extracted contents, and confirm an existing file survives a conflicting request. |
| Recovery and stop | Start the ordered inventory plan, interrupt between steps, and use its status from the phone after restarting the Windows service. An approved continuation reads only the unfinished step. While paired, issue stop and verify that no later task step begins. |
| Pairing and network | Pair through the QR code on home Wi-Fi. Switch the phone to mobile data and exercise the configured external route. Restart the Windows companion and verify recovery. Revoke or rotate pairing access and confirm the old phone token is rejected. Keep any relay or direct URL, QR image and credentials private. |
| Voice and screen evidence | On a direct HTTPS pairing, select the intended WASAPI output, open the matching virtual microphone in a test browser page, and verify the ten-second preview is received there. Stop the preview early and verify input ceases. Separately verify a Jordanian Arabic dictation remains editable and compare timestamps for capture, receipt and playback. Repeat the screen and input checks after network recovery. |

The Windows installer and these physical checks remain unverified in the Linux development environment. Record the Windows and Android versions, candidate checksum, network mode, and what was actually observed before updating acceptance status. [Acceptance matrix](ACCEPTANCE_MATRIX.md) · [Test report](TEST_REPORT.md) · [WASAPI setup](ARCHITECTURE_DECISIONS.md#run-the-direct-https-microphone-preview)


## Natural-language read graph — physical acceptance

| Check | Expected result |
| --- | --- |
| Send an Arabic request to inspect open windows, browser tabs and files | The phone receives a proposed plan with the exact read-only steps and dependency order |
| Before approval | No inventory tool runs and no browser window is focused |
| Approve the plan | Windows and application inventory are displayed; browser may briefly come to the foreground for tab-title inspection, as disclosed in the preview |
| Inspect privacy boundary | Tab titles only; no tab URLs. File names and basic sizes only; no file paths or contents |
| Interrupt or revoke desktop permission mid-plan | No later step starts and no unapproved result is published; task status remains inspectable |
| Restart Windows service and resume | Only unfinished read-only steps are eligible for a continuation after a fresh approval; completed steps are not repeated |

These checks are not satisfied by CI alone. Record the actual Windows version, browser, file-area configuration and observed foreground behavior.
