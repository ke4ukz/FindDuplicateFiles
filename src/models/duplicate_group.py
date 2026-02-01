"""Duplicate group model for tracking related files and user selections."""

from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Optional
from uuid import uuid4

from .file_info import FileInfo


class DuplicateCategory(Enum):
    """Categories of duplicate/similar file detection."""

    EXACT = auto()                      # Identical checksum, different paths
    SIMILAR_NAME = auto()               # Same base name with revision suffixes
    SAME_NAME_DIFF_CONTENT = auto()     # Same name, different size/date/hash
    ARCHIVE_DUPLICATE = auto()          # Same archive contents, different archive hash


class SelectionStrategy(Enum):
    """Pre-defined strategies for auto-selecting files to keep/delete."""

    KEEP_OLDEST = auto()
    KEEP_NEWEST = auto()
    KEEP_SHORTEST_PATH = auto()
    KEEP_LONGEST_PATH = auto()
    KEEP_FIRST_ALPHABETICALLY = auto()
    MANUAL = auto()


@dataclass
class DuplicateGroup:
    """
    A group of files identified as duplicates by some criteria.

    Tracks user selections for review/deletion workflow.
    """

    category: DuplicateCategory
    files: list[FileInfo]
    match_key: str  # The defining characteristic (e.g., hash value, base name)

    # Unique identifier for this group
    id: str = field(default_factory=lambda: str(uuid4()))

    # User selections
    files_to_keep: set[Path] = field(default_factory=set)
    files_to_delete: set[Path] = field(default_factory=set)

    # Review state
    reviewed: bool = False

    # User notes (optional)
    notes: Optional[str] = None

    @property
    def file_count(self) -> int:
        """Number of files in this group."""
        return len(self.files)

    @property
    def total_size(self) -> int:
        """Total size of all files in group."""
        return sum(f.size for f in self.files)

    @property
    def potential_savings(self) -> int:
        """Space that would be freed by keeping only one copy."""
        if not self.files:
            return 0
        return self.total_size - min(f.size for f in self.files)

    @property
    def selected_savings(self) -> int:
        """Space that will be freed based on current deletion selection."""
        return sum(
            f.size for f in self.files
            if f.path in self.files_to_delete
        )

    @property
    def all_selected(self) -> bool:
        """Check if all files have been assigned to keep or delete."""
        all_paths = {f.path for f in self.files}
        assigned = self.files_to_keep | self.files_to_delete
        return all_paths == assigned

    @property
    def has_selection(self) -> bool:
        """Check if any selection has been made."""
        return bool(self.files_to_keep or self.files_to_delete)

    def get_unassigned_files(self) -> list[FileInfo]:
        """Get files that haven't been marked as keep or delete."""
        assigned = self.files_to_keep | self.files_to_delete
        return [f for f in self.files if f.path not in assigned]

    def mark_for_deletion(self, file_path: Path) -> None:
        """Mark a file for deletion."""
        self.files_to_delete.add(file_path)
        self.files_to_keep.discard(file_path)

    def mark_to_keep(self, file_path: Path) -> None:
        """Mark a file to keep."""
        self.files_to_keep.add(file_path)
        self.files_to_delete.discard(file_path)

    def clear_selection(self, file_path: Path) -> None:
        """Remove a file from both keep and delete sets."""
        self.files_to_keep.discard(file_path)
        self.files_to_delete.discard(file_path)

    def clear_all_selections(self) -> None:
        """Clear all keep/delete selections."""
        self.files_to_keep.clear()
        self.files_to_delete.clear()

    def apply_strategy(self, strategy: SelectionStrategy) -> None:
        """Auto-select files based on strategy."""
        if strategy == SelectionStrategy.MANUAL:
            return

        if not self.files:
            return

        self.clear_all_selections()

        # Determine which file to keep based on strategy
        if strategy == SelectionStrategy.KEEP_OLDEST:
            keeper = min(self.files, key=lambda f: f.modified_time)
        elif strategy == SelectionStrategy.KEEP_NEWEST:
            keeper = max(self.files, key=lambda f: f.modified_time)
        elif strategy == SelectionStrategy.KEEP_SHORTEST_PATH:
            keeper = min(self.files, key=lambda f: len(str(f.path)))
        elif strategy == SelectionStrategy.KEEP_LONGEST_PATH:
            keeper = max(self.files, key=lambda f: len(str(f.path)))
        elif strategy == SelectionStrategy.KEEP_FIRST_ALPHABETICALLY:
            keeper = min(self.files, key=lambda f: str(f.path).lower())
        else:
            return

        # Mark the keeper and delete the rest
        self.mark_to_keep(keeper.path)
        for f in self.files:
            if f.path != keeper.path:
                self.mark_for_deletion(f.path)

    def get_files_to_delete(self) -> list[FileInfo]:
        """Get FileInfo objects for files marked for deletion."""
        return [f for f in self.files if f.path in self.files_to_delete]

    def get_files_to_keep(self) -> list[FileInfo]:
        """Get FileInfo objects for files marked to keep."""
        return [f for f in self.files if f.path in self.files_to_keep]

    @property
    def category_display_name(self) -> str:
        """Human-readable category name."""
        names = {
            DuplicateCategory.EXACT: "Exact Duplicates",
            DuplicateCategory.SIMILAR_NAME: "Similar Names",
            DuplicateCategory.SAME_NAME_DIFF_CONTENT: "Same Name, Different Content",
            DuplicateCategory.ARCHIVE_DUPLICATE: "Archive Duplicates",
        }
        return names.get(self.category, "Unknown")
