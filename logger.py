"""Logging configuration for Rephrase app."""

import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path

LOG_RETENTION_DAYS = 30


def get_log_directory() -> Path:
    """Get platform-specific log directory."""
    if sys.platform == "darwin":
        # macOS: ~/Library/Logs/Rephrase/
        return Path.home() / "Library" / "Logs" / "Rephrase"
    elif sys.platform == "win32":
        # Windows: %LOCALAPPDATA%/Rephrase/logs/
        local_app_data = Path.home() / "AppData" / "Local"
        return local_app_data / "Rephrase" / "logs"
    else:
        # Linux/other: ~/.config/rephrase/logs/ (XDG standard)
        return Path.home() / ".config" / "rephrase" / "logs"


LOG_DIR = get_log_directory()


def get_log_file(date: datetime) -> Path:
    """Get the log file path for a date."""
    return LOG_DIR / f"rephrase_{date.strftime('%Y-%m-%d')}.log"


def cleanup_old_logs() -> int:
    """Delete log files older than LOG_RETENTION_DAYS. Returns the number deleted."""
    cutoff = datetime.now() - timedelta(days=LOG_RETENTION_DAYS)
    cutoff_name = get_log_file(cutoff).name

    deleted = 0
    for log_file in LOG_DIR.glob("rephrase_[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].log"):
        if log_file.name < cutoff_name:
            try:
                log_file.unlink()
                deleted += 1
            except OSError:
                pass  # Try again at the next cleanup
    return deleted


class DailyFileHandler(logging.FileHandler):
    """File handler that starts a new log file each day and removes old ones."""

    def __init__(self):
        super().__init__(get_log_file(datetime.now()))

    def emit(self, record: logging.LogRecord) -> None:
        """Write a record, switching to a new file first if the date changed."""
        try:
            log_file = str(get_log_file(datetime.now()))
            if log_file != self.baseFilename:
                if self.stream:
                    self.stream.close()
                    self.stream = None  # Reopened with the new name on the next write
                self.baseFilename = log_file
                cleanup_old_logs()
            super().emit(record)
        except Exception:
            self.handleError(record)


def setup_logger() -> logging.Logger:
    """Setup and return the app logger."""
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    
    logger = logging.getLogger("rephrase")
    logger.setLevel(logging.DEBUG)
    
    # Prevent duplicate handlers
    if logger.handlers:
        return logger
    
    # File handler
    file_handler = DailyFileHandler()
    file_handler.setLevel(logging.DEBUG)
    file_formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S"
    )
    file_handler.setFormatter(file_formatter)
    
    # Console handler (for when running in terminal)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)
    console_formatter = logging.Formatter("%(levelname)-7s | %(message)s")
    console_handler.setFormatter(console_formatter)
    
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger


# Global logger instance
log = setup_logger()
