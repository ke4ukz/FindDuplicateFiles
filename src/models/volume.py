"""Volume and volume-aware file models for cross-drive duplicate detection.

This module provides models for tracking storage volumes and files
with their volume associations, enabling persistent duplicate detection
across drives that may not be connected simultaneously.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from pathlib import Path
from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from .file_info import FileInfo


class VolumeStatus(Enum):
    """Status of a volume in the current session."""

    ONLINE = auto()  # Volume is mounted and accessible
    OFFLINE = auto()  # Volume is not currently mounted
    RELOCATED = auto()  # Volume mounted at different location than last seen
    INACCESSIBLE = auto()  # Mounted but cannot read (permissions, etc.)


@dataclass
class Volume:
    """Represents a storage volume/drive with unique identification.

    Attributes:
        volume_id: Platform-specific unique identifier (UUID, serial, GUID)
        volume_label: OS-reported volume label/name
        alias: User-friendly name assigned by user
        total_size_bytes: Total capacity of the volume
        filesystem_type: Filesystem type (NTFS, APFS, ext4, etc.)
        first_seen_at: When this volume was first scanned
        last_seen_at: When this volume was last seen mounted
        last_mount_point: Last known mount location
    """

    volume_id: str
    first_seen_at: datetime = field(default_factory=datetime.now)
    last_seen_at: datetime = field(default_factory=datetime.now)
    volume_label: Optional[str] = None
    alias: Optional[str] = None
    total_size_bytes: Optional[int] = None
    filesystem_type: Optional[str] = None
    last_mount_point: Optional[Path] = None

    # Runtime state (not persisted)
    _current_status: VolumeStatus = field(
        default=VolumeStatus.OFFLINE, repr=False, compare=False
    )
    _current_mount_point: Optional[Path] = field(
        default=None, repr=False, compare=False
    )

    def __post_init__(self) -> None:
        """Ensure Path types are correct."""
        if isinstance(self.last_mount_point, str):
            self.last_mount_point = Path(self.last_mount_point)
        if isinstance(self._current_mount_point, str):
            self._current_mount_point = Path(self._current_mount_point)

    @property
    def display_name(self) -> str:
        """Get user-friendly display name.

        Returns alias if set, otherwise volume label, otherwise truncated ID.
        """
        if self.alias:
            return self.alias
        if self.volume_label:
            return self.volume_label
        return f"Volume {self.volume_id[:8]}..."

    @property
    def status(self) -> VolumeStatus:
        """Get current volume status."""
        return self._current_status

    @status.setter
    def status(self, value: VolumeStatus) -> None:
        """Set current volume status."""
        self._current_status = value

    @property
    def current_mount_point(self) -> Optional[Path]:
        """Get current mount point if online."""
        return self._current_mount_point

    @current_mount_point.setter
    def current_mount_point(self, value: Optional[Path]) -> None:
        """Set current mount point."""
        self._current_mount_point = value
        if value is not None:
            self._current_status = VolumeStatus.ONLINE
            self.last_seen_at = datetime.now()
            self.last_mount_point = value

    @property
    def is_online(self) -> bool:
        """Check if volume is currently mounted and accessible."""
        return self._current_status == VolumeStatus.ONLINE

    @property
    def size_human(self) -> str:
        """Get human-readable size string."""
        if self.total_size_bytes is None:
            return "Unknown"
        return self._format_size(self.total_size_bytes)

    @staticmethod
    def _format_size(size: int) -> str:
        """Format file size in human-readable form."""
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size < 1024:
                return f"{size:.1f} {unit}" if unit != "B" else f"{size} {unit}"
            size /= 1024
        return f"{size:.1f} PB"

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization.

        Note: Runtime state fields are not included.
        """
        return {
            "volume_id": self.volume_id,
            "volume_label": self.volume_label,
            "alias": self.alias,
            "total_size_bytes": self.total_size_bytes,
            "filesystem_type": self.filesystem_type,
            "first_seen_at": self.first_seen_at.isoformat(),
            "last_seen_at": self.last_seen_at.isoformat(),
            "last_mount_point": str(self.last_mount_point)
            if self.last_mount_point
            else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Volume":
        """Create Volume from dictionary.

        Args:
            data: Dictionary with volume data

        Returns:
            Volume instance
        """
        return cls(
            volume_id=data["volume_id"],
            volume_label=data.get("volume_label"),
            alias=data.get("alias"),
            total_size_bytes=data.get("total_size_bytes"),
            filesystem_type=data.get("filesystem_type"),
            first_seen_at=datetime.fromisoformat(data["first_seen_at"])
            if data.get("first_seen_at")
            else datetime.now(),
            last_seen_at=datetime.fromisoformat(data["last_seen_at"])
            if data.get("last_seen_at")
            else datetime.now(),
            last_mount_point=Path(data["last_mount_point"])
            if data.get("last_mount_point")
            else None,
        )


@dataclass
class VolumeFile:
    """A file reference that includes volume information.

    This class associates a file with its volume, storing the path
    relative to the volume's mount point. This allows files to be
    tracked across different mount locations.

    Attributes:
        volume_id: The volume's unique identifier
        relative_path: Path relative to volume mount point
        filename: Just the filename (for quick display)
        size: File size in bytes
        modified_time: File modification timestamp
        partial_hash: Hash of first 4KB (optional)
        full_hash: Complete file hash (optional)
        archive_content_hash: Archive contents hash (optional)
        is_archive: Whether file is an archive
    """

    volume_id: str
    relative_path: str
    filename: str
    size: int
    modified_time: datetime
    partial_hash: Optional[str] = None
    full_hash: Optional[str] = None
    archive_content_hash: Optional[str] = None
    is_archive: bool = False

    # Runtime state
    _volume: Optional[Volume] = field(default=None, repr=False, compare=False)

    @classmethod
    def from_file_info(
        cls,
        file_info: "FileInfo",
        volume_id: str,
        relative_path: str,
    ) -> "VolumeFile":
        """Create VolumeFile from a FileInfo instance.

        Args:
            file_info: The FileInfo to convert
            volume_id: The volume's unique identifier
            relative_path: Path relative to volume mount point

        Returns:
            VolumeFile instance
        """
        return cls(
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

    def get_absolute_path(self, mount_point: Path) -> Path:
        """Resolve to absolute path given current mount point.

        Args:
            mount_point: Current mount point of the volume

        Returns:
            Absolute path to the file
        """
        return mount_point / self.relative_path

    def get_current_path(self) -> Optional[Path]:
        """Get current absolute path if volume is online.

        Returns:
            Absolute path if volume is mounted, None otherwise
        """
        if self._volume and self._volume.is_online and self._volume.current_mount_point:
            return self.get_absolute_path(self._volume.current_mount_point)
        return None

    @property
    def volume(self) -> Optional[Volume]:
        """Get associated volume."""
        return self._volume

    @volume.setter
    def volume(self, value: Optional[Volume]) -> None:
        """Set associated volume."""
        self._volume = value

    @property
    def is_online(self) -> bool:
        """Check if file's volume is online."""
        return self._volume is not None and self._volume.is_online

    @property
    def volume_display_name(self) -> str:
        """Get volume's display name."""
        if self._volume:
            return self._volume.display_name
        return f"Volume {self.volume_id[:8]}..."

    @property
    def size_human(self) -> str:
        """Get human-readable size string."""
        return self._format_size(self.size)

    @staticmethod
    def _format_size(size: int) -> str:
        """Format file size in human-readable form."""
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size < 1024:
                return f"{size:.1f} {unit}" if unit != "B" else f"{size} {unit}"
            size /= 1024
        return f"{size:.1f} PB"

    @property
    def effective_hash(self) -> Optional[str]:
        """Get the best available hash for comparison.

        Returns archive_content_hash for archives, full_hash if available,
        otherwise partial_hash.
        """
        if self.is_archive and self.archive_content_hash:
            return self.archive_content_hash
        return self.full_hash or self.partial_hash

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "volume_id": self.volume_id,
            "relative_path": self.relative_path,
            "filename": self.filename,
            "size": self.size,
            "modified_time": self.modified_time.isoformat(),
            "partial_hash": self.partial_hash,
            "full_hash": self.full_hash,
            "archive_content_hash": self.archive_content_hash,
            "is_archive": self.is_archive,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VolumeFile":
        """Create VolumeFile from dictionary.

        Args:
            data: Dictionary with file data

        Returns:
            VolumeFile instance
        """
        return cls(
            volume_id=data["volume_id"],
            relative_path=data["relative_path"],
            filename=data["filename"],
            size=data["size"],
            modified_time=datetime.fromisoformat(data["modified_time"]),
            partial_hash=data.get("partial_hash"),
            full_hash=data.get("full_hash"),
            archive_content_hash=data.get("archive_content_hash"),
            is_archive=data.get("is_archive", False),
        )


@dataclass
class VolumeFileGroup:
    """A group of files from the same volume.

    Useful for batch operations on files from the same drive.

    Attributes:
        volume: The volume these files belong to
        files: List of files on this volume
    """

    volume: Volume
    files: list[VolumeFile] = field(default_factory=list)

    @property
    def file_count(self) -> int:
        """Get number of files in group."""
        return len(self.files)

    @property
    def total_size(self) -> int:
        """Get total size of all files."""
        return sum(f.size for f in self.files)

    @property
    def is_online(self) -> bool:
        """Check if volume is online."""
        return self.volume.is_online
