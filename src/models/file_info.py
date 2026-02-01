"""File information model for duplicate detection."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional


# Threshold for considering a file "large" (100MB default)
LARGE_FILE_THRESHOLD = 100 * 1024 * 1024


@dataclass
class FileInfo:
    """
    Immutable representation of a discovered file.

    Collected during scan phase, enriched during analysis.
    """
    path: Path
    size: int
    modified_time: datetime

    # Computed lazily during analysis
    partial_hash: Optional[str] = None
    full_hash: Optional[str] = None

    # Archive-specific (populated if is_archive=True)
    is_archive: bool = False
    archive_content_hash: Optional[str] = None

    # Name analysis results (populated by name_parser)
    base_name: Optional[str] = None
    revision_suffix: Optional[str] = None

    @property
    def name(self) -> str:
        """Get the filename without directory path."""
        return self.path.name

    @property
    def extension(self) -> str:
        """Get the file extension (lowercase, including the dot)."""
        return self.path.suffix.lower()

    @property
    def is_large_file(self) -> bool:
        """Check if this file exceeds the large file threshold."""
        return self.size >= LARGE_FILE_THRESHOLD

    @property
    def size_human(self) -> str:
        """Return human-readable file size."""
        size = self.size
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                return f"{size:.1f} {unit}" if unit != 'B' else f"{size} {unit}"
            size /= 1024
        return f"{size:.1f} PB"

    @property
    def effective_hash(self) -> Optional[str]:
        """
        Get the best available hash for comparison.

        Returns full_hash if available, otherwise partial_hash.
        For archives, prefers archive_content_hash.
        """
        if self.is_archive and self.archive_content_hash:
            return self.archive_content_hash
        return self.full_hash or self.partial_hash

    def with_hashes(
        self,
        partial: Optional[str] = None,
        full: Optional[str] = None
    ) -> 'FileInfo':
        """Return a new FileInfo with hash values set."""
        return FileInfo(
            path=self.path,
            size=self.size,
            modified_time=self.modified_time,
            partial_hash=partial if partial is not None else self.partial_hash,
            full_hash=full if full is not None else self.full_hash,
            is_archive=self.is_archive,
            archive_content_hash=self.archive_content_hash,
            base_name=self.base_name,
            revision_suffix=self.revision_suffix,
        )

    def with_archive_hash(self, content_hash: str) -> 'FileInfo':
        """Return a new FileInfo with archive content hash set."""
        return FileInfo(
            path=self.path,
            size=self.size,
            modified_time=self.modified_time,
            partial_hash=self.partial_hash,
            full_hash=self.full_hash,
            is_archive=True,
            archive_content_hash=content_hash,
            base_name=self.base_name,
            revision_suffix=self.revision_suffix,
        )

    def with_name_info(
        self,
        base_name: str,
        revision_suffix: Optional[str] = None
    ) -> 'FileInfo':
        """Return a new FileInfo with name parsing results set."""
        return FileInfo(
            path=self.path,
            size=self.size,
            modified_time=self.modified_time,
            partial_hash=self.partial_hash,
            full_hash=self.full_hash,
            is_archive=self.is_archive,
            archive_content_hash=self.archive_content_hash,
            base_name=base_name,
            revision_suffix=revision_suffix,
        )

    def __hash__(self) -> int:
        """Hash based on path for use in sets/dicts."""
        return hash(self.path)

    def __eq__(self, other: object) -> bool:
        """Equality based on path."""
        if not isinstance(other, FileInfo):
            return NotImplemented
        return self.path == other.path
