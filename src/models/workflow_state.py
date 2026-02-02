"""Phase-based workflow state machine for the duplicate finding process."""

from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Callable, Optional, TYPE_CHECKING

from .duplicate_group import DuplicateCategory

if TYPE_CHECKING:
    from .scan_result import ScanResult


class ScanMode(Enum):
    """Mode for duplicate scanning.

    QUICK: Single-session scan, no persistence (original behavior)
    LIBRARY: Persistent database mode for cross-drive detection
    """

    QUICK = auto()
    LIBRARY = auto()


class WorkflowPhase(Enum):
    """
    Phases of the duplicate finding workflow.

    Linear progression with ability to go back for refinement.
    """

    FOLDER_SELECTION = auto()       # User selects folders to scan
    SCANNING = auto()               # Directory traversal in progress
    ANALYZING = auto()              # Computing hashes and finding duplicates

    # Review phases (one per category)
    REVIEW_EXACT = auto()           # Review exact duplicates
    REVIEW_SIMILAR_NAMES = auto()   # Review similar name files
    REVIEW_SAME_NAME_DIFF = auto()  # Review same name, different content
    REVIEW_ARCHIVES = auto()        # Review archive duplicates

    SUMMARY = auto()                # Final summary before deletion
    DELETING = auto()               # Deletion in progress
    COMPLETE = auto()               # All done


class PhaseTransition(Enum):
    """Valid transitions between phases."""

    NEXT = auto()
    PREVIOUS = auto()
    SKIP = auto()
    CANCEL = auto()
    RESTART = auto()


# Mapping from review phase to category
REVIEW_PHASE_TO_CATEGORY = {
    WorkflowPhase.REVIEW_EXACT: DuplicateCategory.EXACT,
    WorkflowPhase.REVIEW_SIMILAR_NAMES: DuplicateCategory.SIMILAR_NAME,
    WorkflowPhase.REVIEW_SAME_NAME_DIFF: DuplicateCategory.SAME_NAME_DIFF_CONTENT,
    WorkflowPhase.REVIEW_ARCHIVES: DuplicateCategory.ARCHIVE_DUPLICATE,
}

# Ordered list of review phases
REVIEW_PHASES = [
    WorkflowPhase.REVIEW_EXACT,
    WorkflowPhase.REVIEW_SIMILAR_NAMES,
    WorkflowPhase.REVIEW_SAME_NAME_DIFF,
    WorkflowPhase.REVIEW_ARCHIVES,
]


@dataclass
class ScanOptions:
    """Configuration options for a scan."""

    # Scan mode
    scan_mode: ScanMode = ScanMode.QUICK

    # File discovery options
    include_hidden_files: bool = False
    follow_symlinks: bool = False
    exclude_patterns: list[str] = field(default_factory=list)

    # OS system files (ignored by default)
    ignore_os_files: bool = True

    # Attribute-based filters
    ignore_dotfiles: bool = False
    ignore_system_files: bool = True  # Windows system attribute

    # File type filters
    exclude_binary_executables: bool = False
    exclude_archives_from_scan: bool = False  # Don't scan archive files at all
    custom_exclude_patterns: list[str] = field(default_factory=list)

    # Detection categories to enable
    detect_exact: bool = True
    detect_similar_names: bool = True
    detect_same_name_diff_content: bool = True
    detect_archive_duplicates: bool = True

    # Large file handling
    large_file_threshold_mb: int = 100
    always_full_hash_large: bool = False

    # Archive handling
    compare_archive_contents: bool = True

    # Library mode options (only used when scan_mode == LIBRARY)
    include_database_volumes: list[str] = field(default_factory=list)  # Volume IDs to include
    verify_database_files: bool = True  # Verify files still exist before using cached data

    @property
    def large_file_threshold_bytes(self) -> int:
        """Get threshold in bytes."""
        return self.large_file_threshold_mb * 1024 * 1024

    @property
    def is_library_mode(self) -> bool:
        """Check if using library (persistent) mode."""
        return self.scan_mode == ScanMode.LIBRARY


@dataclass
class WorkflowState:
    """
    Manages the phase-based workflow for duplicate finding.

    Implements a state machine pattern with:
    - Clear phase definitions
    - Validation of transitions
    - Event callbacks for GUI updates
    - Data preservation for back-navigation
    """

    current_phase: WorkflowPhase = WorkflowPhase.FOLDER_SELECTION

    # Configuration (set in FOLDER_SELECTION)
    selected_paths: list[Path] = field(default_factory=list)
    scan_options: Optional[ScanOptions] = None

    # Results (populated during SCANNING/ANALYZING)
    scan_result: Optional['ScanResult'] = None

    # Track which review phases have been completed
    reviewed_categories: set[DuplicateCategory] = field(default_factory=set)

    # Callbacks (set by GUI)
    _on_phase_change: Optional[Callable[[WorkflowPhase, WorkflowPhase], None]] = None
    _on_progress: Optional[Callable[[str, int, int, str], None]] = None

    # Data preservation flags for back-navigation
    _scan_data_valid: bool = False
    _hash_data_valid: bool = False

    def set_callbacks(
        self,
        on_phase_change: Optional[Callable[[WorkflowPhase, WorkflowPhase], None]] = None,
        on_progress: Optional[Callable[[str, int, int, str], None]] = None
    ) -> None:
        """Set event callbacks."""
        self._on_phase_change = on_phase_change
        self._on_progress = on_progress

    def can_transition(self, transition: PhaseTransition) -> bool:
        """Check if a transition is valid from current phase."""
        return self._get_next_phase(transition) is not None

    def transition(self, transition: PhaseTransition) -> bool:
        """
        Attempt to transition to next phase.

        Returns True if transition succeeded.
        """
        next_phase = self._get_next_phase(transition)
        if next_phase is None:
            return False

        old_phase = self.current_phase
        self.current_phase = next_phase

        # Update validation flags based on transition
        self._update_data_validity(old_phase, next_phase, transition)

        if self._on_phase_change:
            self._on_phase_change(old_phase, next_phase)

        return True

    def _get_next_phase(self, transition: PhaseTransition) -> Optional[WorkflowPhase]:
        """Get the next phase for a given transition, or None if invalid."""
        phase = self.current_phase

        if transition == PhaseTransition.RESTART:
            return WorkflowPhase.FOLDER_SELECTION

        if transition == PhaseTransition.CANCEL:
            if phase in {
                WorkflowPhase.SCANNING,
                WorkflowPhase.ANALYZING,
                WorkflowPhase.SUMMARY,
            }:
                return WorkflowPhase.FOLDER_SELECTION
            return None

        if transition == PhaseTransition.NEXT:
            return self._get_next_forward_phase()

        if transition == PhaseTransition.PREVIOUS:
            return self._get_previous_phase()

        if transition == PhaseTransition.SKIP:
            # Skip only valid for review phases
            if phase in REVIEW_PHASES:
                return self._get_next_review_phase_or_summary()
            return None

        return None

    def _get_next_forward_phase(self) -> Optional[WorkflowPhase]:
        """Get the next phase when moving forward."""
        phase = self.current_phase

        if phase == WorkflowPhase.FOLDER_SELECTION:
            return WorkflowPhase.SCANNING
        if phase == WorkflowPhase.SCANNING:
            return WorkflowPhase.ANALYZING
        if phase == WorkflowPhase.ANALYZING:
            return self._get_first_applicable_review_phase() or WorkflowPhase.SUMMARY
        if phase in REVIEW_PHASES:
            # Mark current category as reviewed
            category = REVIEW_PHASE_TO_CATEGORY.get(phase)
            if category:
                self.reviewed_categories.add(category)
            return self._get_next_review_phase_or_summary()
        if phase == WorkflowPhase.SUMMARY:
            return WorkflowPhase.DELETING
        if phase == WorkflowPhase.DELETING:
            return WorkflowPhase.COMPLETE
        if phase == WorkflowPhase.COMPLETE:
            return None  # Can only restart from complete

        return None

    def _get_previous_phase(self) -> Optional[WorkflowPhase]:
        """Get the previous phase when moving backward."""
        phase = self.current_phase

        if phase == WorkflowPhase.FOLDER_SELECTION:
            return None  # Can't go back from start
        if phase == WorkflowPhase.SCANNING:
            return WorkflowPhase.FOLDER_SELECTION
        if phase == WorkflowPhase.ANALYZING:
            return WorkflowPhase.FOLDER_SELECTION  # Skip back to config
        if phase == WorkflowPhase.REVIEW_EXACT:
            return WorkflowPhase.FOLDER_SELECTION  # Allow going back to reconfigure
        if phase in REVIEW_PHASES:
            return self._get_previous_review_phase() or WorkflowPhase.FOLDER_SELECTION
        if phase == WorkflowPhase.SUMMARY:
            return self._get_last_applicable_review_phase() or WorkflowPhase.FOLDER_SELECTION
        if phase == WorkflowPhase.DELETING:
            return None  # Can't go back during deletion
        if phase == WorkflowPhase.COMPLETE:
            return None  # Can only restart

        return None

    def _get_first_applicable_review_phase(self) -> Optional[WorkflowPhase]:
        """Get the first review phase that has results."""
        for phase in REVIEW_PHASES:
            if self._phase_has_results(phase):
                return phase
        return None

    def _get_last_applicable_review_phase(self) -> Optional[WorkflowPhase]:
        """Get the last review phase that has results."""
        for phase in reversed(REVIEW_PHASES):
            if self._phase_has_results(phase):
                return phase
        return None

    def _get_next_review_phase_or_summary(self) -> WorkflowPhase:
        """Get next review phase with results, or summary if none."""
        current_idx = REVIEW_PHASES.index(self.current_phase) if self.current_phase in REVIEW_PHASES else -1

        for phase in REVIEW_PHASES[current_idx + 1:]:
            if self._phase_has_results(phase):
                return phase

        return WorkflowPhase.SUMMARY

    def _get_previous_review_phase(self) -> Optional[WorkflowPhase]:
        """Get previous review phase with results."""
        current_idx = REVIEW_PHASES.index(self.current_phase) if self.current_phase in REVIEW_PHASES else len(REVIEW_PHASES)

        for phase in reversed(REVIEW_PHASES[:current_idx]):
            if self._phase_has_results(phase):
                return phase

        return None

    def _phase_has_results(self, phase: WorkflowPhase) -> bool:
        """Check if a review phase has any duplicate groups."""
        if self.scan_result is None:
            return False

        category = REVIEW_PHASE_TO_CATEGORY.get(phase)
        if category is None:
            return False

        groups = self.scan_result.get_groups_by_category(category)
        return len(groups) > 0

    def _update_data_validity(
        self,
        old_phase: WorkflowPhase,
        new_phase: WorkflowPhase,
        transition: PhaseTransition
    ) -> None:
        """Update data validity flags based on navigation."""
        # Going back to folder selection invalidates scan data if config changes
        if new_phase == WorkflowPhase.FOLDER_SELECTION:
            # Data remains valid until user changes config
            pass

        # Restart invalidates everything
        if transition == PhaseTransition.RESTART:
            self._scan_data_valid = False
            self._hash_data_valid = False
            self.reviewed_categories.clear()

    def invalidate_scan_data(self) -> None:
        """Mark scan data as invalid (called when user changes folders/options)."""
        self._scan_data_valid = False
        self._hash_data_valid = False

    def mark_scan_complete(self) -> None:
        """Mark scan data as valid."""
        self._scan_data_valid = True

    def mark_hash_complete(self) -> None:
        """Mark hash data as valid."""
        self._hash_data_valid = True

    @property
    def can_reuse_scan_data(self) -> bool:
        """Check if existing scan data can be reused."""
        return self._scan_data_valid and self.scan_result is not None

    @property
    def can_reuse_hash_data(self) -> bool:
        """Check if existing hash data can be reused."""
        return self._hash_data_valid and self.can_reuse_scan_data

    def get_applicable_review_categories(self) -> list[DuplicateCategory]:
        """Get categories that have duplicates to review."""
        if self.scan_result is None:
            return []

        categories = []
        for phase in REVIEW_PHASES:
            if self._phase_has_results(phase):
                category = REVIEW_PHASE_TO_CATEGORY.get(phase)
                if category:
                    categories.append(category)

        return categories

    @property
    def phase_display_name(self) -> str:
        """Human-readable current phase name."""
        names = {
            WorkflowPhase.FOLDER_SELECTION: "Select Folders",
            WorkflowPhase.SCANNING: "Scanning Files",
            WorkflowPhase.ANALYZING: "Analyzing Duplicates",
            WorkflowPhase.REVIEW_EXACT: "Review Exact Duplicates",
            WorkflowPhase.REVIEW_SIMILAR_NAMES: "Review Similar Names",
            WorkflowPhase.REVIEW_SAME_NAME_DIFF: "Review Same Name, Different Content",
            WorkflowPhase.REVIEW_ARCHIVES: "Review Archive Duplicates",
            WorkflowPhase.SUMMARY: "Summary",
            WorkflowPhase.DELETING: "Deleting Files",
            WorkflowPhase.COMPLETE: "Complete",
        }
        return names.get(self.current_phase, "Unknown")

    @property
    def is_review_phase(self) -> bool:
        """Check if currently in a review phase."""
        return self.current_phase in REVIEW_PHASES

    @property
    def current_review_category(self) -> Optional[DuplicateCategory]:
        """Get the category for the current review phase."""
        return REVIEW_PHASE_TO_CATEGORY.get(self.current_phase)
