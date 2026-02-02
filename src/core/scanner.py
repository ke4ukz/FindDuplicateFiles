"""Directory scanner for file discovery with filtering and error handling."""

import os
import stat
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterator, List, Optional, Set, TYPE_CHECKING

from ..config.settings import UserSettings
from ..models.file_info import FileInfo
from ..models.scan_error import ErrorType, ScanError
from ..models.volume import Volume, VolumeFile
from ..models.workflow_state import ScanMode, ScanOptions
from ..utils.glob_matcher import GlobMatcher
from ..utils.os_files import should_skip_path

if TYPE_CHECKING:
    from .database import FileDatabase
    from ..utils.volume_id import VolumeIdentifier


# Progress callback type: (current_count, current_path)
ProgressCallback = Callable[[int, str], None]


class DirectoryScanner:
    """
    Traverses directories and discovers files for duplicate analysis.

    Features:
    - Recursive directory traversal
    - Respects exclusion patterns and OS file filters
    - Handles permission errors gracefully
    - Emits progress events for GUI updates
    - Collects file metadata (path, size, mtime)
    """

    def __init__(
        self,
        paths: List[Path],
        options: Optional[ScanOptions] = None,
        settings: Optional[UserSettings] = None,
        database: Optional["FileDatabase"] = None,
        volume_identifier: Optional["VolumeIdentifier"] = None,
    ):
        """
        Initialize scanner.

        Args:
            paths: List of directories to scan
            options: Scan configuration options
            settings: User settings for defaults
            database: Optional database for Library mode persistence
            volume_identifier: Optional volume identifier for Library mode
        """
        self.paths = [Path(p) for p in paths]
        self.options = options or ScanOptions()
        self.settings = settings or UserSettings()
        self.database = database
        self.volume_identifier = volume_identifier

        # Build glob matcher from options
        exclude_patterns = list(self.options.exclude_patterns)
        exclude_patterns.extend(self.options.custom_exclude_patterns)
        exclude_patterns.extend(self.settings.default_exclude_patterns)

        self.glob_matcher = GlobMatcher(exclude_patterns=exclude_patterns)

        # Add extension exclusions
        if self.options.exclude_binary_executables:
            self.glob_matcher.add_exclude_extensions(
                self.settings.get_binary_executable_extensions()
            )
        if self.options.exclude_archives_from_scan:
            self.glob_matcher.add_exclude_extensions(
                self.settings.get_archive_extensions()
            )

        # Collected errors
        self.errors: List[ScanError] = []

        # Cancellation flag
        self._cancelled = False

        # Volume tracking for Library mode
        self._volume_cache: dict[Path, tuple[str, Path]] = {}  # mount_point -> (volume_id, mount_point)
        self._scanned_volumes: dict[str, Volume] = {}  # volume_id -> Volume

    def scan(
        self,
        progress_callback: Optional[ProgressCallback] = None
    ) -> List[FileInfo]:
        """
        Perform directory scan, returning discovered files.

        Args:
            progress_callback: Optional callback for progress updates

        Returns:
            List of FileInfo objects for discovered files
        """
        self._cancelled = False
        self.errors.clear()
        self._volume_cache.clear()
        self._scanned_volumes.clear()

        files: List[FileInfo] = []
        volume_files_batch: List[VolumeFile] = []
        count = 0

        # In Library mode, identify volumes for each path
        if self.options.is_library_mode and self.volume_identifier:
            for path in self.paths:
                vol_info = self.volume_identifier.get_volume_for_path(path)
                if vol_info:
                    self._volume_cache[vol_info.mount_point] = (vol_info.volume_id, vol_info.mount_point)
                    # Create/update Volume in database
                    if self.database:
                        volume = Volume(
                            volume_id=vol_info.volume_id,
                            volume_label=vol_info.label,
                            total_size_bytes=vol_info.total_size,
                            filesystem_type=vol_info.filesystem,
                            last_mount_point=vol_info.mount_point,
                        )
                        self.database.upsert_volume(volume)
                        self._scanned_volumes[vol_info.volume_id] = volume

        for path in self.paths:
            if self._cancelled:
                break

            if not path.exists():
                self.errors.append(ScanError(
                    path=path,
                    error_type=ErrorType.FILE_NOT_FOUND,
                    message=f"Path does not exist: {path}",
                    timestamp=datetime.now(),
                    phase="scan",
                ))
                continue

            if not path.is_dir():
                # Single file provided
                file_info = self._process_file(path)
                if file_info:
                    files.append(file_info)
                    count += 1
                    if progress_callback:
                        progress_callback(count, str(path))
                    # Add to batch for Library mode
                    if self.options.is_library_mode:
                        vf = self._create_volume_file(file_info)
                        if vf:
                            volume_files_batch.append(vf)
                continue

            # Scan directory
            for file_info in self._scan_directory(path):
                if self._cancelled:
                    break

                files.append(file_info)
                count += 1

                if progress_callback:
                    progress_callback(count, str(file_info.path))

                # Add to batch for Library mode
                if self.options.is_library_mode:
                    vf = self._create_volume_file(file_info)
                    if vf:
                        volume_files_batch.append(vf)

                    # Batch insert every 1000 files
                    if len(volume_files_batch) >= 1000:
                        self._save_volume_files_batch(volume_files_batch)
                        volume_files_batch.clear()

        # Save remaining batch
        if volume_files_batch and self.options.is_library_mode:
            self._save_volume_files_batch(volume_files_batch)

        return files

    def _get_volume_for_path(self, path: Path) -> Optional[tuple[str, Path]]:
        """Get volume ID and mount point for a path.

        Args:
            path: File path

        Returns:
            Tuple of (volume_id, mount_point) or None
        """
        if not self.volume_identifier:
            return None

        # Check cache first
        for mount_point, vol_info in self._volume_cache.items():
            try:
                path.relative_to(mount_point)
                return vol_info
            except ValueError:
                continue

        # Get volume info
        vol_info = self.volume_identifier.get_volume_for_path(path)
        if vol_info:
            self._volume_cache[vol_info.mount_point] = (vol_info.volume_id, vol_info.mount_point)
            return (vol_info.volume_id, vol_info.mount_point)

        return None

    def _create_volume_file(self, file_info: FileInfo) -> Optional[VolumeFile]:
        """Create a VolumeFile from FileInfo for database storage.

        Args:
            file_info: The FileInfo to convert

        Returns:
            VolumeFile or None if volume can't be determined
        """
        vol_data = self._get_volume_for_path(file_info.path)
        if not vol_data:
            return None

        volume_id, mount_point = vol_data
        try:
            relative_path = str(file_info.path.relative_to(mount_point))
        except ValueError:
            relative_path = str(file_info.path)

        return VolumeFile(
            volume_id=volume_id,
            relative_path=relative_path,
            filename=file_info.name,
            size=file_info.size,
            modified_time=file_info.modified_time,
            partial_hash=file_info.partial_hash,
            full_hash=file_info.full_hash,
            archive_content_hash=file_info.archive_content_hash,
            is_archive=file_info.is_archive,
        )

    def _save_volume_files_batch(self, volume_files: List[VolumeFile]) -> None:
        """Save a batch of volume files to the database.

        Args:
            volume_files: List of VolumeFiles to save
        """
        if self.database and volume_files:
            try:
                self.database.upsert_files_batch(volume_files)
            except Exception as e:
                # Log error but don't fail the scan
                self.errors.append(ScanError(
                    path=Path("."),
                    error_type=ErrorType.IO_ERROR,
                    message=f"Database error: {str(e)}",
                    timestamp=datetime.now(),
                    phase="scan",
                ))

    @property
    def scanned_volumes(self) -> dict[str, Volume]:
        """Get volumes that were scanned.

        Returns:
            Dict mapping volume_id to Volume
        """
        return self._scanned_volumes

    def _scan_directory(self, root: Path) -> Iterator[FileInfo]:
        """
        Recursively scan a directory.

        Yields FileInfo for each discovered file.
        """
        try:
            entries = list(root.iterdir())
        except PermissionError as e:
            self.errors.append(ScanError.from_exception(root, e, "scan"))
            return
        except OSError as e:
            self.errors.append(ScanError.from_exception(root, e, "scan"))
            return

        for entry in entries:
            if self._cancelled:
                return

            try:
                # Check if we should skip this path
                if self._should_skip(entry):
                    continue

                if entry.is_dir():
                    # Check for symlink loop
                    if entry.is_symlink() and not self.options.follow_symlinks:
                        continue

                    # Recurse into directory
                    yield from self._scan_directory(entry)

                elif entry.is_file():
                    file_info = self._process_file(entry)
                    if file_info:
                        yield file_info

            except PermissionError as e:
                self.errors.append(ScanError.from_exception(entry, e, "scan"))
            except OSError as e:
                self.errors.append(ScanError.from_exception(entry, e, "scan"))

    def _should_skip(self, path: Path) -> bool:
        """Determine if a path should be skipped."""
        name = path.name

        # Check OS files filter
        if should_skip_path(
            path,
            ignore_os_files=self.options.ignore_os_files,
            ignore_dotfiles=self.options.ignore_dotfiles,
        ):
            return True

        # Check hidden files (dotfiles on Unix, hidden attribute on Windows)
        if not self.options.include_hidden_files:
            if name.startswith('.'):
                return True
            # Windows hidden attribute
            if os.name == 'nt':
                try:
                    attrs = path.stat().st_file_attributes
                    if attrs & stat.FILE_ATTRIBUTE_HIDDEN:
                        return True
                except (OSError, AttributeError):
                    pass

        # Check system files (Windows)
        if self.options.ignore_system_files and os.name == 'nt':
            try:
                attrs = path.stat().st_file_attributes
                if attrs & stat.FILE_ATTRIBUTE_SYSTEM:
                    return True
            except (OSError, AttributeError):
                pass

        # Check glob patterns (for files)
        if path.is_file() and not self.glob_matcher.is_empty():
            if not self.glob_matcher.matches(path):
                return True

        # Check directory exclusion patterns
        if path.is_dir():
            for pattern in self.settings.default_exclude_patterns:
                if name == pattern or name.lower() == pattern.lower():
                    return True

        return False

    def _process_file(self, path: Path) -> Optional[FileInfo]:
        """
        Process a single file and create FileInfo.

        Returns None if file should be skipped or can't be read.
        """
        try:
            stat_result = path.stat()

            # Skip empty files (they're all "duplicates" of each other)
            if stat_result.st_size == 0:
                return None

            # Get modification time
            mtime = datetime.fromtimestamp(stat_result.st_mtime)

            # Check if it's an archive
            archive_extensions = self.settings.get_archive_extensions()
            is_archive = path.suffix.lower() in archive_extensions

            return FileInfo(
                path=path,
                size=stat_result.st_size,
                modified_time=mtime,
                is_archive=is_archive,
            )

        except PermissionError as e:
            self.errors.append(ScanError.from_exception(path, e, "scan"))
            return None
        except OSError as e:
            self.errors.append(ScanError.from_exception(path, e, "scan"))
            return None

    def cancel(self) -> None:
        """Request cancellation of the scan."""
        self._cancelled = True

    @property
    def is_cancelled(self) -> bool:
        """Check if scan was cancelled."""
        return self._cancelled


def scan_directories(
    paths: List[Path],
    options: Optional[ScanOptions] = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> tuple[List[FileInfo], List[ScanError]]:
    """
    Convenience function to scan directories.

    Args:
        paths: Directories to scan
        options: Scan options
        progress_callback: Progress callback

    Returns:
        Tuple of (files, errors)
    """
    scanner = DirectoryScanner(paths, options)
    files = scanner.scan(progress_callback)
    return files, scanner.errors
