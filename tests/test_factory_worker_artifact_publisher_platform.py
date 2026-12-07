from __future__ import annotations

import os

import pytest

from yaa_lite.factory.worker_artifact_publisher import WorkerArtifactPublishError, _open_quarantine_root


@pytest.mark.skipif(os.name == "posix", reason="Windows-only fail-closed platform guard")
def test_windows_artifact_publisher_fails_closed_until_native_handle_writer_exists():
    with pytest.raises(WorkerArtifactPublishError, match="unavailable on this platform"):
        _open_quarantine_root(r"C:\\ProgramData\\YourAssistantAgent\\Quarantine")
