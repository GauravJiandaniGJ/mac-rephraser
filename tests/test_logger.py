"""
Tests for logger.py - logging configuration.
"""

import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest


class TestLogger:
    """Tests for logger.py - logging configuration"""

    def test_logger_is_configured(self):
        """Logger should be properly configured"""
        from logger import log

        assert log is not None
        assert log.name == "rephrase"

    def test_log_directory_platform_specific(self):
        """LOG_DIR should point to platform-specific location"""
        from logger import LOG_DIR

        if sys.platform == "darwin":
            expected = Path.home() / "Library" / "Logs" / "Rephrase"
        elif sys.platform == "win32":
            expected = Path.home() / "AppData" / "Local" / "Rephrase" / "logs"
        else:
            expected = Path.home() / ".config" / "rephrase" / "logs"

        assert LOG_DIR == expected

    def test_get_log_directory_function(self):
        """get_log_directory should return a Path"""
        from logger import get_log_directory

        result = get_log_directory()
        assert isinstance(result, Path)
        assert "Rephrase" in str(result) or "rephrase" in str(result)


@pytest.fixture
def temp_log_dir(tmp_path, monkeypatch):
    """Point the logger module at a temporary log directory."""
    monkeypatch.setattr("logger.LOG_DIR", tmp_path)
    return tmp_path


def create_log(log_dir, days_old):
    """Create a log file dated the given number of days ago."""
    date = (datetime.now() - timedelta(days=days_old)).strftime("%Y-%m-%d")
    log_file = log_dir / f"rephrase_{date}.log"
    log_file.write_text("old entry\n")
    return log_file


class TestLogCleanup:
    """Tests for automatic log removal"""

    def test_removes_only_logs_past_retention(self, temp_log_dir):
        """Should keep logs up to LOG_RETENTION_DAYS old and delete older ones"""
        from logger import LOG_RETENTION_DAYS, cleanup_old_logs

        today = create_log(temp_log_dir, 0)
        boundary = create_log(temp_log_dir, LOG_RETENTION_DAYS)
        expired = create_log(temp_log_dir, LOG_RETENTION_DAYS + 1)
        ancient = create_log(temp_log_dir, 400)

        assert cleanup_old_logs() == 2
        assert today.exists() and boundary.exists()
        assert not expired.exists() and not ancient.exists()

    def test_leaves_other_files_alone(self, temp_log_dir):
        """Should only touch files named like our own logs"""
        from logger import cleanup_old_logs

        names = [
            ".DS_Store", "notes.txt", "rephrase.log", "rephrase_backup.log",
            "rephrase_2020-01-01.log.bak", "rephrase_abcd-ef-gh.log", "other_2020-01-01.log",
        ]
        for name in names:
            (temp_log_dir / name).write_text("keep")

        assert cleanup_old_logs() == 0
        assert sorted(f.name for f in temp_log_dir.iterdir()) == sorted(names)

    def test_missing_directory_is_fine(self, temp_log_dir, monkeypatch):
        """Should not fail when the log directory does not exist"""
        from logger import cleanup_old_logs

        monkeypatch.setattr("logger.LOG_DIR", temp_log_dir / "missing")

        assert cleanup_old_logs() == 0

    def test_undeletable_log_does_not_stop_cleanup(self, temp_log_dir, monkeypatch):
        """One file that can't be deleted should not block the others"""
        from logger import cleanup_old_logs

        locked = create_log(temp_log_dir, 50)
        expired = create_log(temp_log_dir, 40)
        real_unlink = Path.unlink

        def mock_unlink(self, *args, **kwargs):
            if self == locked:
                raise PermissionError("locked")
            real_unlink(self, *args, **kwargs)

        monkeypatch.setattr(Path, "unlink", mock_unlink)

        assert cleanup_old_logs() == 1
        assert locked.exists() and not expired.exists()

    def test_new_file_each_day_and_cleanup(self, temp_log_dir, monkeypatch):
        """An app left running should switch files at midnight and remove old logs"""
        import logger

        now = [datetime(2026, 12, 31, 23, 59)]

        class FakeDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return now[0]

        monkeypatch.setattr("logger.datetime", FakeDatetime)
        expires_at_midnight = temp_log_dir / "rephrase_2026-12-01.log"
        expires_at_midnight.write_text("old entry\n")

        handler = logger.DailyFileHandler()
        test_log = logging.Logger("daily-test")
        test_log.addHandler(handler)
        try:
            test_log.info("before midnight")
            assert expires_at_midnight.exists()

            now[0] = datetime(2027, 1, 1, 0, 1)
            test_log.info("after midnight")
            test_log.info("still after midnight")
        finally:
            handler.close()

        assert (temp_log_dir / "rephrase_2026-12-31.log").read_text() == "before midnight\n"
        assert (temp_log_dir / "rephrase_2027-01-01.log").read_text() == (
            "after midnight\nstill after midnight\n"
        )
        assert not expires_at_midnight.exists()

    def test_app_logger_uses_daily_handler(self):
        """The real logger should be the one that rotates"""
        from logger import DailyFileHandler, log

        assert any(isinstance(h, DailyFileHandler) for h in log.handlers)
