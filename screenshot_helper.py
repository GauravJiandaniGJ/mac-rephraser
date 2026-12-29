"""Screenshot capture for macOS, used to give the AI context."""

import base64
import subprocess
import tempfile
from pathlib import Path

from Quartz import CGPreflightScreenCaptureAccess, CGRequestScreenCaptureAccess

from logger import log

# Longest side in pixels: large enough to read chat text, small enough to send quickly
MAX_SCREENSHOT_SIZE = 2048


def _has_screen_permission() -> bool:
    """Check Screen Recording permission. Asks macOS to prompt the user if missing."""
    if CGPreflightScreenCaptureAccess():
        return True
    log.warning("Screen Recording permission not granted")
    return bool(CGRequestScreenCaptureAccess())


def capture_screenshot() -> str | None:
    """
    Capture the main display.
    Returns the image as a base64 JPEG, or None if it could not be captured.
    The image file is deleted before returning.
    """
    # Without permission, macOS can return an image with no app windows in it
    if not _has_screen_permission():
        return None

    try:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_file = Path(temp_dir) / "screenshot.jpg"
            subprocess.run(
                ["screencapture", "-x", "-m", "-t", "jpg", str(image_file)],
                capture_output=True,
                check=True,
                timeout=5,
            )
            subprocess.run(
                ["sips", "-Z", str(MAX_SCREENSHOT_SIZE), str(image_file)],
                capture_output=True,
                check=True,
                timeout=5,
            )
            image = image_file.read_bytes()
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
        log.warning(f"Screenshot failed: {e}")
        return None

    log.debug(f"Captured screenshot ({len(image) // 1024} KB)")
    return base64.b64encode(image).decode("ascii")
