"""
Tests for screenshot_helper.py - screenshot capture.
"""

import base64
import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def mock_capture(monkeypatch):
    """Mock screen permission and the capture commands. Writes a fake image file."""
    state = {"commands": [], "files": [], "fail": None, "write": True}

    def mock_run(command, **kwargs):
        state["commands"].append(command)
        assert kwargs["timeout"] > 0, "Commands must have a timeout"
        assert kwargs["check"] is True, "Failed commands must raise"
        if state["fail"] and command[0] == state["fail"][0]:
            raise state["fail"][1]
        if command[0] == "screencapture":
            state["files"].append(Path(command[-1]))
            if state["write"]:
                Path(command[-1]).write_bytes(b"fake image")

    monkeypatch.setattr("subprocess.run", mock_run)
    monkeypatch.setattr("screenshot_helper.CGPreflightScreenCaptureAccess", lambda: True)
    monkeypatch.setattr("screenshot_helper.CGRequestScreenCaptureAccess", lambda: False)
    return state


class TestScreenshot:
    """Tests for screenshot_helper.py - screenshot capture"""

    def test_returns_base64_image(self, mock_capture):
        """Should return the captured image as base64"""
        from screenshot_helper import capture_screenshot

        assert base64.b64decode(capture_screenshot()) == b"fake image"

    def test_captures_silently_then_shrinks(self, mock_capture):
        """Should capture the main display without sound, then resize the same file"""
        from screenshot_helper import MAX_SCREENSHOT_SIZE, capture_screenshot

        capture_screenshot()
        capture, resize = mock_capture["commands"]

        assert capture[:3] == ["screencapture", "-x", "-m"]
        assert resize[:3] == ["sips", "-Z", str(MAX_SCREENSHOT_SIZE)]
        assert capture[-1] == resize[-1]

    def test_file_is_deleted_after_capture(self, mock_capture):
        """The screenshot must not stay on disk"""
        from screenshot_helper import capture_screenshot

        capture_screenshot()

        assert not mock_capture["files"][0].exists()
        assert not mock_capture["files"][0].parent.exists()

    def test_no_permission_asks_and_returns_none(self, mock_capture, monkeypatch):
        """Should ask macOS for permission and not capture anything"""
        from screenshot_helper import capture_screenshot

        asked = []
        monkeypatch.setattr("screenshot_helper.CGPreflightScreenCaptureAccess", lambda: False)
        monkeypatch.setattr(
            "screenshot_helper.CGRequestScreenCaptureAccess", lambda: asked.append(True)
        )

        assert capture_screenshot() is None
        assert asked == [True]
        assert mock_capture["commands"] == []

    @pytest.mark.parametrize("command", ["screencapture", "sips"])
    @pytest.mark.parametrize("error", [
        subprocess.TimeoutExpired("cmd", 5),
        subprocess.CalledProcessError(1, "cmd"),
        FileNotFoundError("cmd"),
    ])
    def test_returns_none_and_cleans_up_on_failure(self, mock_capture, command, error):
        """Any command failure should return None and leave no file behind"""
        from screenshot_helper import capture_screenshot

        mock_capture["fail"] = (command, error)

        assert capture_screenshot() is None
        assert all(not f.exists() for f in mock_capture["files"])

    def test_returns_none_when_no_file_written(self, mock_capture):
        """Should handle a capture that reports success but writes nothing"""
        from screenshot_helper import capture_screenshot

        mock_capture["write"] = False

        assert capture_screenshot() is None

    def test_image_is_never_logged(self, mock_capture, caplog):
        """Logs must not contain the screenshot"""
        from screenshot_helper import capture_screenshot

        with caplog.at_level("DEBUG", logger="rephrase"):
            image = capture_screenshot()

        assert image not in caplog.text
