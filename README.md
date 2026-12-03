# Your Assistant Agent

Your Assistant Agent is a Windows-first personal assistant with a paired Android companion and an optional normal-browser extension. The Windows application owns desktop execution; Android presents task state, approval, cancellation and recovery.

## Components

- **Windows desktop app:** conversation, model/tool orchestration, local files, browser integration, task history and owner approvals.
- **Android companion:** authenticated pairing, desktop task review, remote input and voice-related workflows.
- **Browser Bridge extension:** connects the user's normal Chrome/Edge/Firefox session to the desktop app through a loopback-only HTTP bridge.
- **Memory and recovery:** consent-gated owner notes, episodic task evidence, bounded read workflows, durable checkpoints and explicit recovery approval.

## Security boundaries

- Model output, browser content, OCR and UI text are untrusted input, not authorization.
- Desktop actions require owner approval; data-changing actions must not be replayed merely because a task was interrupted.
- The Browser Bridge binds to 127.0.0.1 and requires both an extension origin and a random per-install bearer token for every GET/POST request.
- The bridge token is encrypted by the desktop app's SecurityManager. The extension keeps its copy in extension-local storage. Treat it as a secret and rotate it if exposed.
- This does not protect against malware running as the same Windows user, and CI does not replace physical-device or independent security testing.

## Browser extension setup

1. Start and unlock the Windows app.
2. In **Settings → Facebook**, choose **Show / copy extension token**.
3. Open the browser's extensions page, enable Developer mode, and load the unpacked extension from the repository's `browser_extension` folder.
4. Open the extension's **Details → Extension options** page.
5. Paste the token from the desktop app and save. The extension should reconnect to the local bridge.
6. If you rotate the token in the desktop app, paste the new token into extension options. Clearing the extension token disconnects it.

The Android pairing token is separate from the Browser Bridge token. Never paste either token into a public chat, issue, log or repository file.

## Development

### Windows / Python

Use Python 3.11. From the repository root:

```powershell
python -m pip install -r requirements-dev.txt
$env:PYTHONPATH = "$PWD\src"
python launcher.py --self-test
node --check browser_extension/background.js
node --check browser_extension/options.js
python -m pytest -q tests --import-mode=importlib
```

The supported Windows installer is built by the **Build Windows Setup** GitHub Actions workflow. The packaged EXE startup check and installer compilation run on a Windows CI runner.

### Android

Use JDK 17 and the repository Gradle wrapper:

```bash
cd android
bash gradlew :app:testDebugUnitTest :app:lintDebug :app:assembleDebug :app:assembleRelease
```

The development branch publishes Debug and unsigned Release artifacts. Production signing credentials are not stored in the repository.

## Project status and acceptance

The active development roadmap and evidence live in:

- [Cognitive roadmap](docs/COGNITIVE_ROADMAP.md)
- [Acceptance matrix](docs/ACCEPTANCE_MATRIX.md)
- [Test report](docs/TEST_REPORT.md)
- [Security audit](docs/SECURITY_AUDIT.md)
- [Architecture decisions](docs/ARCHITECTURE_DECISIONS.md)
- [Development instructions](AGENTS.md)

CI results prove the checked code and build steps on hosted runners only. They do not prove real Windows/Android pairing, physical browser compatibility, live microphone routing, production signing or independent security assurance. The current Windows Setup and Android Release artifacts are unsigned.

Development work belongs on the dedicated development branch. Do not push to `main`, merge the draft pull request or publish a production release without explicit owner approval.
