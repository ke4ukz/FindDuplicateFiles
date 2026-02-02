"""Data models for files, groups, and workflow state."""

from .duplicate_group import DuplicateCategory, DuplicateGroup, SelectionStrategy
from .file_info import FileInfo
from .scan_error import ErrorType, ScanError
from .scan_result import ScanResult
from .volume import Volume, VolumeFile, VolumeFileGroup, VolumeStatus
from .workflow_state import (
    PhaseTransition,
    ScanMode,
    ScanOptions,
    WorkflowPhase,
    WorkflowState,
)

__all__ = [
    # File info
    "FileInfo",
    # Duplicate groups
    "DuplicateCategory",
    "DuplicateGroup",
    "SelectionStrategy",
    # Scan results
    "ScanResult",
    "ScanError",
    "ErrorType",
    # Volume tracking
    "Volume",
    "VolumeFile",
    "VolumeFileGroup",
    "VolumeStatus",
    # Workflow
    "WorkflowPhase",
    "WorkflowState",
    "PhaseTransition",
    "ScanOptions",
    "ScanMode",
]
