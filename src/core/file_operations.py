"""Safe file deletion operations with cross-platform trash support."""

import os
import platform
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Callable, List, Optional, Tuple

try:
    import send2trash
    SEND2TRASH_AVAILABLE = True
except ImportError:
    SEND2TRASH_AVAILABLE = False

from ..models.file_info import FileInfo
from ..models.scan_error import ErrorType, ScanError


class DeletionMethod(Enum):
    """Methods for file deletion."""

    TRASH = "trash"              # Move to OS trash (recoverable)
    PERMANENT = "permanent"      # Permanent deletion (unrecoverable)


@dataclass
class DeletionResult:
    """Result of a single file deletion."""

    path: Path
    success: bool
    size_freed: int
    error: Optional[str] = None
    method_used: DeletionMethod = DeletionMethod.TRASH


@dataclass
class BatchDeletionResult:
    """Result of batch file deletion."""

    succeeded: List[DeletionResult] = field(default_factory=list)
    failed: List[DeletionResult] = field(default_factory=list)

    @property
    def total_attempted(self) -> int:
        """Total files attempted."""
        return len(self.succeeded) + len(self.failed)

    @property
    def success_count(self) -> int:
        """Number of successful deletions."""
        return len(self.succeeded)

    @property
    def failure_count(self) -> int:
        """Number of failed deletions."""
        return len(self.failed)

    @property
    def total_freed_bytes(self) -> int:
        """Total bytes freed by successful deletions."""
        return sum(r.size_freed for r in self.succeeded)

    @property
    def total_freed_human(self) -> str:
        """Human-readable total freed space."""
        size = self.total_freed_bytes
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                return f"{size:.1f} {unit}" if unit != 'B' else f"{size} {unit}"
            size /= 1024
        return f"{size:.1f} PB"


# Progress callback: (current, total, current_path)
DeletionProgressCallback = Callable[[int, int, str], None]


class FileDeleter:
    """
    Safe file deletion with multiple strategies.

    Default: Move to system trash for recoverability.
    Falls back to permanent deletion if trash unavailable.
    """

    def __init__(
        self,
        method: DeletionMethod = DeletionMethod.TRASH,
        fallback_to_permanent: bool = True,
    ):
        """
        Initialize deleter.

        Args:
            method: Preferred deletion method
            fallback_to_permanent: Fall back to permanent if trash fails
        """
        self.method = method
        self.fallback_to_permanent = fallback_to_permanent
        self._platform = platform.system()
        self._cancelled = False

    def delete(self, file_path: Path, file_size: Optional[int] = None) -> DeletionResult:
        """
        Delete a single file.

        Args:
            file_path: Path to delete
            file_size: Known file size (avoids stat call if provided)

        Returns:
            DeletionResult with success/failure info
        """
        if not file_path.exists():
            return DeletionResult(
                path=file_path,
                success=False,
                size_freed=0,
                error="File does not exist",
            )

        # Get file size if not provided
        if file_size is None:
            try:
                file_size = file_path.stat().st_size
            except OSError:
                file_size = 0

        # Try preferred method
        if self.method == DeletionMethod.TRASH:
            success, error = self._move_to_trash(file_path)
            if success:
                return DeletionResult(
                    path=file_path,
                    success=True,
                    size_freed=file_size,
                    method_used=DeletionMethod.TRASH,
                )

            # Try fallback if configured
            if self.fallback_to_permanent:
                success, error = self._permanent_delete(file_path)
                if success:
                    return DeletionResult(
                        path=file_path,
                        success=True,
                        size_freed=file_size,
                        method_used=DeletionMethod.PERMANENT,
                    )

            return DeletionResult(
                path=file_path,
                success=False,
                size_freed=0,
                error=error,
            )

        else:  # PERMANENT
            success, error = self._permanent_delete(file_path)
            return DeletionResult(
                path=file_path,
                success=success,
                size_freed=file_size if success else 0,
                error=error,
                method_used=DeletionMethod.PERMANENT,
            )

    def _move_to_trash(self, file_path: Path) -> Tuple[bool, Optional[str]]:
        """
        Move file to system trash.

        Returns (success, error_message)
        """
        if SEND2TRASH_AVAILABLE:
            try:
                send2trash.send2trash(str(file_path))
                return True, None
            except Exception as e:
                return False, f"Trash failed: {e}"

        # Fallback for systems without send2trash
        return False, "send2trash not available"

    def _permanent_delete(self, file_path: Path) -> Tuple[bool, Optional[str]]:
        """
        Permanently delete a file.

        Returns (success, error_message)
        """
        try:
            if file_path.is_file():
                file_path.unlink()
            elif file_path.is_dir():
                shutil.rmtree(file_path)
            return True, None
        except PermissionError as e:
            return False, f"Permission denied: {e}"
        except OSError as e:
            return False, f"Delete failed: {e}"

    def delete_batch(
        self,
        files: List[FileInfo],
        progress_callback: Optional[DeletionProgressCallback] = None,
    ) -> BatchDeletionResult:
        """
        Delete multiple files with progress reporting.

        Args:
            files: List of FileInfo objects to delete
            progress_callback: Optional callback (current, total, path)

        Returns:
            BatchDeletionResult with success/failure lists
        """
        self._cancelled = False
        result = BatchDeletionResult()

        total = len(files)
        for i, file_info in enumerate(files):
            if self._cancelled:
                break

            if progress_callback:
                progress_callback(i, total, str(file_info.path))

            deletion = self.delete(file_info.path, file_info.size)

            if deletion.success:
                result.succeeded.append(deletion)
            else:
                result.failed.append(deletion)

        # Final progress callback
        if progress_callback:
            progress_callback(total, total, "Complete")

        return result

    def delete_paths(
        self,
        paths: List[Path],
        progress_callback: Optional[DeletionProgressCallback] = None,
    ) -> BatchDeletionResult:
        """
        Delete multiple paths.

        Args:
            paths: List of paths to delete
            progress_callback: Optional callback

        Returns:
            BatchDeletionResult
        """
        self._cancelled = False
        result = BatchDeletionResult()

        total = len(paths)
        for i, path in enumerate(paths):
            if self._cancelled:
                break

            if progress_callback:
                progress_callback(i, total, str(path))

            deletion = self.delete(path)

            if deletion.success:
                result.succeeded.append(deletion)
            else:
                result.failed.append(deletion)

        if progress_callback:
            progress_callback(total, total, "Complete")

        return result

    def cancel(self) -> None:
        """Request cancellation of batch operation."""
        self._cancelled = True

    @property
    def is_cancelled(self) -> bool:
        """Check if cancelled."""
        return self._cancelled

    @staticmethod
    def is_trash_available() -> bool:
        """Check if trash/recycle bin is available."""
        return SEND2TRASH_AVAILABLE


def move_to_trash(path: Path) -> Tuple[bool, Optional[str]]:
    """
    Convenience function to move a file to trash.

    Returns (success, error_message)
    """
    deleter = FileDeleter(method=DeletionMethod.TRASH, fallback_to_permanent=False)
    result = deleter.delete(path)
    return result.success, result.error


def delete_permanently(path: Path) -> Tuple[bool, Optional[str]]:
    """
    Convenience function to permanently delete a file.

    Returns (success, error_message)
    """
    deleter = FileDeleter(method=DeletionMethod.PERMANENT)
    result = deleter.delete(path)
    return result.success, result.error
