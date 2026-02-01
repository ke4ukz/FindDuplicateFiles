"""Scan result model for aggregating duplicate detection results."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from .duplicate_group import DuplicateCategory, DuplicateGroup
from .file_info import FileInfo
from .scan_error import ScanError


@dataclass
class ScanResult:
    """
    Aggregated results from a complete duplicate scan.

    Organized by category for phase-based review.
    Includes hash cache for data reuse during back-navigation.
    """

    scan_id: str
    scan_time: datetime
    scanned_paths: list[Path]

    # Statistics
    total_files_scanned: int = 0
    total_size_scanned: int = 0
    scan_duration_seconds: float = 0.0

    # All discovered files (for reference)
    all_files: list[FileInfo] = field(default_factory=list)

    # Results by category
    exact_duplicates: list[DuplicateGroup] = field(default_factory=list)
    similar_names: list[DuplicateGroup] = field(default_factory=list)
    same_name_diff_content: list[DuplicateGroup] = field(default_factory=list)
    archive_duplicates: list[DuplicateGroup] = field(default_factory=list)

    # Errors encountered
    errors: list[ScanError] = field(default_factory=list)

    # Hash cache for data reuse (path -> hash results)
    _partial_hash_cache: dict[Path, str] = field(default_factory=dict)
    _full_hash_cache: dict[Path, str] = field(default_factory=dict)
    _archive_hash_cache: dict[Path, str] = field(default_factory=dict)

    @property
    def all_groups(self) -> list[DuplicateGroup]:
        """All duplicate groups across all categories."""
        return (
            self.exact_duplicates +
            self.similar_names +
            self.same_name_diff_content +
            self.archive_duplicates
        )

    @property
    def total_duplicate_groups(self) -> int:
        """Total number of duplicate groups found."""
        return len(self.all_groups)

    @property
    def total_duplicate_files(self) -> int:
        """Total number of files involved in duplicates."""
        return sum(len(g.files) for g in self.all_groups)

    @property
    def total_potential_savings(self) -> int:
        """Total space that could be freed by deduplication."""
        return sum(g.potential_savings for g in self.all_groups)

    @property
    def total_selected_savings(self) -> int:
        """Total space that will be freed based on current selections."""
        return sum(g.selected_savings for g in self.all_groups)

    @property
    def total_files_to_delete(self) -> int:
        """Total number of files marked for deletion."""
        return sum(len(g.files_to_delete) for g in self.all_groups)

    @property
    def error_count(self) -> int:
        """Number of errors encountered."""
        return len(self.errors)

    def get_groups_by_category(
        self,
        category: DuplicateCategory
    ) -> list[DuplicateGroup]:
        """Get groups for a specific category."""
        mapping = {
            DuplicateCategory.EXACT: self.exact_duplicates,
            DuplicateCategory.SIMILAR_NAME: self.similar_names,
            DuplicateCategory.SAME_NAME_DIFF_CONTENT: self.same_name_diff_content,
            DuplicateCategory.ARCHIVE_DUPLICATE: self.archive_duplicates,
        }
        return mapping.get(category, [])

    def add_group(self, group: DuplicateGroup) -> None:
        """Add a duplicate group to the appropriate category."""
        mapping = {
            DuplicateCategory.EXACT: self.exact_duplicates,
            DuplicateCategory.SIMILAR_NAME: self.similar_names,
            DuplicateCategory.SAME_NAME_DIFF_CONTENT: self.same_name_diff_content,
            DuplicateCategory.ARCHIVE_DUPLICATE: self.archive_duplicates,
        }
        target = mapping.get(group.category)
        if target is not None:
            target.append(group)

    def add_error(self, error: ScanError) -> None:
        """Add a scan error."""
        self.errors.append(error)

    # Hash cache methods for data reuse

    def cache_partial_hash(self, path: Path, hash_value: str) -> None:
        """Cache a partial hash result."""
        self._partial_hash_cache[path] = hash_value

    def cache_full_hash(self, path: Path, hash_value: str) -> None:
        """Cache a full hash result."""
        self._full_hash_cache[path] = hash_value

    def cache_archive_hash(self, path: Path, hash_value: str) -> None:
        """Cache an archive content hash result."""
        self._archive_hash_cache[path] = hash_value

    def get_cached_partial_hash(self, path: Path) -> Optional[str]:
        """Get cached partial hash, or None if not cached."""
        return self._partial_hash_cache.get(path)

    def get_cached_full_hash(self, path: Path) -> Optional[str]:
        """Get cached full hash, or None if not cached."""
        return self._full_hash_cache.get(path)

    def get_cached_archive_hash(self, path: Path) -> Optional[str]:
        """Get cached archive content hash, or None if not cached."""
        return self._archive_hash_cache.get(path)

    def clear_detection_results(self) -> None:
        """Clear duplicate groups but keep hash cache."""
        self.exact_duplicates.clear()
        self.similar_names.clear()
        self.same_name_diff_content.clear()
        self.archive_duplicates.clear()

    def clear_hash_cache(self) -> None:
        """Clear all cached hashes."""
        self._partial_hash_cache.clear()
        self._full_hash_cache.clear()
        self._archive_hash_cache.clear()

    def get_all_files_to_delete(self) -> list[FileInfo]:
        """Get all files marked for deletion across all groups."""
        files = []
        for group in self.all_groups:
            files.extend(group.get_files_to_delete())
        return files

    def get_retryable_errors(self) -> list[ScanError]:
        """Get errors that can be retried."""
        return [e for e in self.errors if e.can_retry]

    @property
    def summary_stats(self) -> dict:
        """Get summary statistics as a dictionary."""
        return {
            "total_files_scanned": self.total_files_scanned,
            "total_size_scanned": self.total_size_scanned,
            "scan_duration_seconds": self.scan_duration_seconds,
            "total_duplicate_groups": self.total_duplicate_groups,
            "total_duplicate_files": self.total_duplicate_files,
            "total_potential_savings": self.total_potential_savings,
            "total_selected_savings": self.total_selected_savings,
            "total_files_to_delete": self.total_files_to_delete,
            "error_count": self.error_count,
            "exact_duplicate_groups": len(self.exact_duplicates),
            "similar_name_groups": len(self.similar_names),
            "same_name_diff_groups": len(self.same_name_diff_content),
            "archive_duplicate_groups": len(self.archive_duplicates),
        }
