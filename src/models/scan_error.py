"""Error tracking model for files that couldn't be scanned or processed."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Optional


class ErrorType(Enum):
    """Types of errors that can occur during scanning/hashing."""

    PERMISSION_DENIED = auto()      # No read access to file
    FILE_LOCKED = auto()            # File open by another process
    IO_ERROR = auto()               # Disk read failure, corrupted file
    SYMLINK_ERROR = auto()          # Broken symbolic link
    FILE_NOT_FOUND = auto()         # File disappeared during scan
    ENCODING_ERROR = auto()         # Character encoding issue (for archives)
    ARCHIVE_ERROR = auto()          # Error reading archive contents
    UNKNOWN = auto()                # Unclassified error


@dataclass
class ScanError:
    """
    Record of an error encountered during scanning or hashing.

    Tracks enough information for user review and optional retry.
    """

    path: Path
    error_type: ErrorType
    message: str
    timestamp: datetime

    # Phase where error occurred
    phase: str = "scan"  # "scan", "hash", "archive", etc.

    # Original exception details (for debugging)
    exception_type: Optional[str] = None
    exception_details: Optional[str] = None

    # Retry tracking
    retry_count: int = 0
    can_retry: bool = True

    @classmethod
    def from_exception(
        cls,
        path: Path,
        exception: Exception,
        phase: str = "scan"
    ) -> 'ScanError':
        """Create a ScanError from an exception."""
        error_type = cls._classify_exception(exception)
        can_retry = error_type in {
            ErrorType.FILE_LOCKED,
            ErrorType.IO_ERROR,
        }

        return cls(
            path=path,
            error_type=error_type,
            message=str(exception),
            timestamp=datetime.now(),
            phase=phase,
            exception_type=type(exception).__name__,
            exception_details=repr(exception),
            can_retry=can_retry,
        )

    @staticmethod
    def _classify_exception(exception: Exception) -> ErrorType:
        """Classify an exception into an ErrorType."""
        exc_type = type(exception).__name__
        message = str(exception).lower()

        # Permission errors
        if isinstance(exception, PermissionError):
            return ErrorType.PERMISSION_DENIED
        if 'permission denied' in message or 'access is denied' in message:
            return ErrorType.PERMISSION_DENIED

        # File not found
        if isinstance(exception, FileNotFoundError):
            return ErrorType.FILE_NOT_FOUND
        if 'no such file' in message or 'cannot find' in message:
            return ErrorType.FILE_NOT_FOUND

        # File locked (Windows primarily)
        if 'being used by another process' in message:
            return ErrorType.FILE_LOCKED
        if 'sharing violation' in message:
            return ErrorType.FILE_LOCKED

        # Symlink errors
        if 'symbolic link' in message or 'too many levels of symbolic links' in message:
            return ErrorType.SYMLINK_ERROR

        # I/O errors
        if isinstance(exception, (IOError, OSError)):
            return ErrorType.IO_ERROR

        # Archive errors
        if 'zip' in exc_type.lower() or 'tar' in exc_type.lower():
            return ErrorType.ARCHIVE_ERROR
        if 'archive' in message or 'compressed' in message:
            return ErrorType.ARCHIVE_ERROR

        # Encoding errors
        if isinstance(exception, UnicodeError):
            return ErrorType.ENCODING_ERROR
        if 'codec' in message or 'encode' in message or 'decode' in message:
            return ErrorType.ENCODING_ERROR

        return ErrorType.UNKNOWN

    @property
    def error_type_display(self) -> str:
        """Human-readable error type."""
        names = {
            ErrorType.PERMISSION_DENIED: "Permission Denied",
            ErrorType.FILE_LOCKED: "File Locked",
            ErrorType.IO_ERROR: "I/O Error",
            ErrorType.SYMLINK_ERROR: "Symbolic Link Error",
            ErrorType.FILE_NOT_FOUND: "File Not Found",
            ErrorType.ENCODING_ERROR: "Encoding Error",
            ErrorType.ARCHIVE_ERROR: "Archive Error",
            ErrorType.UNKNOWN: "Unknown Error",
        }
        return names.get(self.error_type, "Unknown")

    @property
    def short_message(self) -> str:
        """Truncated message for display in lists."""
        if len(self.message) <= 60:
            return self.message
        return self.message[:57] + "..."

    def increment_retry(self) -> None:
        """Record a retry attempt."""
        self.retry_count += 1
        # Disable retry after 3 attempts
        if self.retry_count >= 3:
            self.can_retry = False
