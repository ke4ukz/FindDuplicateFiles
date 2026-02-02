"""Controller for orchestrating scan and analysis workflow."""

import threading
import wx
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional, TYPE_CHECKING
from uuid import uuid4

from ...core.comparator import DuplicateComparator
from ...core.file_operations import DeletionMethod, FileDeleter
from ...core.scanner import DirectoryScanner
from ...models.duplicate_group import DuplicateCategory
from ...models.scan_result import ScanResult
from ...models.workflow_state import ScanOptions, WorkflowState

if TYPE_CHECKING:
    from ...core.database import FileDatabase
    from ...utils.volume_id import VolumeIdentifier


class ScanController:
    """
    Orchestrates the scanning, analysis, and deletion workflow.

    Runs I/O-bound operations in background threads and provides
    progress updates via wx.CallAfter for thread-safe GUI updates.
    """

    def __init__(
        self,
        workflow: WorkflowState,
        database: Optional["FileDatabase"] = None,
        volume_identifier: Optional["VolumeIdentifier"] = None,
        on_scan_progress: Optional[Callable[[int, int, str], None]] = None,
        on_analyze_progress: Optional[Callable[[str, int, int, str], None]] = None,
        on_delete_progress: Optional[Callable[[int, int, str], None]] = None,
        on_scan_complete: Optional[Callable[[ScanResult], None]] = None,
        on_analyze_complete: Optional[Callable[[ScanResult], None]] = None,
        on_delete_complete: Optional[Callable[[int, int, list[str]], None]] = None,
        on_error: Optional[Callable[[str], None]] = None,
    ):
        """
        Initialize the scan controller.

        Args:
            workflow: WorkflowState instance
            database: Optional FileDatabase for Library mode persistence
            volume_identifier: Optional VolumeIdentifier for cross-drive detection
            on_scan_progress: Callback for scan progress (files_found, dirs_scanned, current_file)
            on_analyze_progress: Callback for analysis progress (phase, current, total, message)
            on_delete_progress: Callback for deletion progress (current, total, current_file)
            on_scan_complete: Callback when scan phase completes
            on_analyze_complete: Callback when analysis phase completes
            on_delete_complete: Callback when deletion completes (deleted_count, total_size, errors)
            on_error: Callback for error messages
        """
        self._workflow = workflow
        self._database = database
        self._volume_identifier = volume_identifier
        self._on_scan_progress = on_scan_progress
        self._on_analyze_progress = on_analyze_progress
        self._on_delete_progress = on_delete_progress
        self._on_scan_complete = on_scan_complete
        self._on_analyze_complete = on_analyze_complete
        self._on_delete_complete = on_delete_complete
        self._on_error = on_error

        self._scanner: Optional[DirectoryScanner] = None
        self._comparator: Optional[DuplicateComparator] = None
        self._deleter: Optional[FileDeleter] = None
        self._scan_thread: Optional[threading.Thread] = None
        self._cancelled = False

        # Stats
        self._files_found = 0
        self._dirs_scanned = 0

        # Offline files tracking (path -> volume display name)
        self._offline_files: dict[Path, str] = {}

    def start_scan(self, paths: list[Path], options: ScanOptions) -> None:
        """
        Start scanning the specified paths.

        Args:
            paths: List of directories to scan
            options: Scan configuration
        """
        self._cancelled = False
        self._files_found = 0
        self._dirs_scanned = 0
        self._offline_files.clear()

        # Store in workflow
        self._workflow.selected_paths = list(paths)
        self._workflow.scan_options = options

        # Create scanner with database support for Library mode
        if options.is_library_mode and self._database and self._volume_identifier:
            self._scanner = DirectoryScanner(
                paths, options,
                database=self._database,
                volume_identifier=self._volume_identifier,
            )
        else:
            self._scanner = DirectoryScanner(paths, options)

        # Run in background thread
        self._scan_thread = threading.Thread(target=self._run_scan, daemon=True)
        self._scan_thread.start()

    def _run_scan(self) -> None:
        """Background thread: run directory scan."""
        try:
            def progress_callback(count: int, current_path: str) -> None:
                self._files_found = count
                if self._on_scan_progress:
                    # Use CallAfter for thread-safe GUI update
                    wx.CallAfter(
                        self._on_scan_progress,
                        count,
                        self._dirs_scanned,
                        current_path
                    )

            files = self._scanner.scan(progress_callback)

            if self._cancelled:
                return

            # Create scan result
            scan_result = ScanResult(
                scan_id=str(uuid4()),
                scan_time=datetime.now(),
                scanned_paths=self._workflow.selected_paths,
                total_files_scanned=len(files),
                total_size_scanned=sum(f.size for f in files),
                all_files=files,
            )

            # Add scan errors
            for error in self._scanner.errors:
                scan_result.add_error(error)

            self._workflow.scan_result = scan_result
            self._workflow.mark_scan_complete()

            # Update offline files tracking for Library mode
            self._update_offline_files_from_database()

            if self._on_scan_complete:
                wx.CallAfter(self._on_scan_complete, scan_result)

        except Exception as e:
            if self._on_error:
                wx.CallAfter(self._on_error, f"Scan error: {str(e)}")

    def start_analysis(self) -> None:
        """Start the analysis phase."""
        self._cancelled = False

        if not self._workflow.scan_result:
            if self._on_error:
                wx.CallAfter(self._on_error, "No scan data available")
            return

        # Create comparator
        self._comparator = DuplicateComparator(options=self._workflow.scan_options)

        # Run in background thread
        self._scan_thread = threading.Thread(target=self._run_analysis, daemon=True)
        self._scan_thread.start()

    def _run_analysis(self) -> None:
        """Background thread: run duplicate analysis."""
        try:
            def progress_callback(phase: str, current: int, total: int, message: str) -> None:
                if self._on_analyze_progress:
                    wx.CallAfter(self._on_analyze_progress, phase, current, total, message)

            scan_result = self._comparator.run_full_analysis(
                self._workflow.scan_result.all_files,
                self._workflow.scan_result,
                progress_callback=progress_callback,
            )

            if self._cancelled:
                return

            self._workflow.scan_result = scan_result
            self._workflow.mark_hash_complete()

            if self._on_analyze_complete:
                wx.CallAfter(self._on_analyze_complete, scan_result)

        except Exception as e:
            if self._on_error:
                wx.CallAfter(self._on_error, f"Analysis error: {str(e)}")

    def start_deletion(self, files_to_delete: list[Path], use_trash: bool = True) -> None:
        """
        Start deleting the specified files.

        Args:
            files_to_delete: List of file paths to delete
            use_trash: If True, move to trash; if False, delete permanently
        """
        self._cancelled = False
        method = DeletionMethod.TRASH if use_trash else DeletionMethod.PERMANENT
        self._deleter = FileDeleter(method=method)

        # Run in background thread
        self._scan_thread = threading.Thread(
            target=self._run_deletion,
            args=(files_to_delete,),
            daemon=True
        )
        self._scan_thread.start()

    def _run_deletion(self, files_to_delete: list[Path]) -> None:
        """Background thread: run file deletion."""
        try:
            deleted_count = 0
            total_size = 0
            errors: list[str] = []
            total_files = len(files_to_delete)

            for i, path in enumerate(files_to_delete):
                if self._cancelled:
                    break

                if self._on_delete_progress:
                    wx.CallAfter(self._on_delete_progress, i + 1, total_files, str(path))

                try:
                    size = path.stat().st_size if path.exists() else 0
                    result = self._deleter.delete(path)
                    if result.success:
                        deleted_count += 1
                        total_size += result.size_freed
                    else:
                        errors.append(f"{path}: {result.error}")
                except Exception as e:
                    errors.append(f"{path}: {str(e)}")

            if self._on_delete_complete:
                wx.CallAfter(self._on_delete_complete, deleted_count, total_size, errors)

        except Exception as e:
            if self._on_error:
                wx.CallAfter(self._on_error, f"Deletion error: {str(e)}")

    def cancel(self) -> None:
        """Cancel the current operation."""
        self._cancelled = True

        if self._scanner:
            self._scanner.cancel()

        if self._comparator:
            self._comparator.cancel()

    def get_files_to_delete(self) -> list[Path]:
        """
        Get all unique files marked for deletion across all categories.

        Files may appear in multiple categories (e.g., exact duplicates that
        also have similar names). This returns a deduplicated list.

        Returns:
            List of unique file paths to delete
        """
        if not self._workflow.scan_result:
            return []

        # Use a set to deduplicate, then convert to list
        files: set[Path] = set()

        for category in DuplicateCategory:
            groups = self._workflow.scan_result.get_groups_by_category(category)
            for group in groups:
                for file_info in group.get_files_to_delete():
                    files.add(file_info.path)

        return list(files)

    def get_deletion_summary(self) -> tuple[int, int]:
        """
        Get summary of unique files to delete.

        Returns:
            Tuple of (file_count, total_size)
        """
        if not self._workflow.scan_result:
            return 0, 0

        # Track unique files to avoid double-counting
        seen: set[Path] = set()
        size = 0

        for category in DuplicateCategory:
            groups = self._workflow.scan_result.get_groups_by_category(category)
            for group in groups:
                for file_info in group.get_files_to_delete():
                    if file_info.path not in seen:
                        seen.add(file_info.path)
                        size += file_info.size

        return len(seen), size

    def get_files_marked_for_deletion_in_categories(
        self,
        categories: list[DuplicateCategory]
    ) -> set[Path]:
        """
        Get all files marked for deletion in the specified categories.

        Used to filter files from later review phases that were already
        marked in earlier phases.

        Args:
            categories: List of categories to check

        Returns:
            Set of file paths marked for deletion
        """
        if not self._workflow.scan_result:
            return set()

        marked: set[Path] = set()

        for category in categories:
            groups = self._workflow.scan_result.get_groups_by_category(category)
            for group in groups:
                for file_info in group.get_files_to_delete():
                    marked.add(file_info.path)

        return marked

    def get_offline_files(self) -> dict[Path, str]:
        """Get files that are on offline volumes.

        Returns:
            Dict mapping file paths to volume display names
        """
        return dict(self._offline_files)

    def _update_offline_files_from_database(self) -> None:
        """Update offline files tracking from database volumes.

        Called after scan to identify files from offline volumes that
        were included from the database.
        """
        if not self._database or not self._volume_identifier:
            return

        if not self._workflow.scan_options or not self._workflow.scan_options.is_library_mode:
            return

        # Get volumes included in the scan from database
        included_volume_ids = self._workflow.scan_options.include_database_volumes
        if not included_volume_ids:
            return

        # Check each included volume's status
        for volume_id in included_volume_ids:
            volume = self._database.get_volume(volume_id)
            if not volume:
                continue

            # Check if volume is currently mounted
            current_mount = self._volume_identifier.find_volume_mount_point(volume_id)
            if current_mount:
                continue  # Volume is online

            # Volume is offline - get its files from database
            volume_files = self._database.get_files_by_volume(volume_id)
            for vf in volume_files:
                # Reconstruct path using last known mount point
                if volume.last_mount_point:
                    path = Path(volume.last_mount_point) / vf.relative_path
                    self._offline_files[path] = volume.display_name

    @property
    def is_running(self) -> bool:
        """Check if an operation is currently running."""
        return self._scan_thread is not None and self._scan_thread.is_alive()

    @property
    def is_cancelled(self) -> bool:
        """Check if operation was cancelled."""
        return self._cancelled
