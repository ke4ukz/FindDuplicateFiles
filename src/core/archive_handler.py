"""Archive content extraction and comparison for ZIP and TAR files."""

import tarfile
import zipfile
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Set

try:
    import xxhash
    XXHASH_AVAILABLE = True
except ImportError:
    import hashlib
    XXHASH_AVAILABLE = False

from ..models.scan_error import ScanError


@dataclass
class ArchiveEntry:
    """Metadata for a single file within an archive."""

    name: str
    size: int
    compressed_size: int
    crc32: int
    modified_time: Optional[datetime]
    is_directory: bool

    @property
    def normalized_name(self) -> str:
        """Get name with normalized path separators."""
        return self.name.replace('\\', '/')


@dataclass
class ArchiveInfo:
    """Information about an archive file."""

    path: Path
    entries: List[ArchiveEntry]
    total_size: int  # Uncompressed total
    total_compressed_size: int
    file_count: int
    content_fingerprint: Optional[str] = None


class ArchiveExtractor(ABC):
    """Abstract base for archive type handlers."""

    @property
    @abstractmethod
    def supported_extensions(self) -> Set[str]:
        """Extensions this extractor handles."""
        pass

    def can_handle(self, file_path: Path) -> bool:
        """Check if this extractor handles the given file type."""
        return file_path.suffix.lower() in self.supported_extensions

    @abstractmethod
    def list_contents(self, archive_path: Path) -> List[ArchiveEntry]:
        """List archive contents without extraction."""
        pass

    @abstractmethod
    def is_valid_archive(self, archive_path: Path) -> bool:
        """Check if the file is a valid archive of this type."""
        pass


class ZipExtractor(ArchiveExtractor):
    """Handler for ZIP archives using zipfile module."""

    @property
    def supported_extensions(self) -> Set[str]:
        return {'.zip', '.jar', '.war', '.ear', '.apk', '.ipa', '.xpi', '.odt', '.docx', '.xlsx'}

    def is_valid_archive(self, archive_path: Path) -> bool:
        """Check if file is a valid ZIP."""
        return zipfile.is_zipfile(archive_path)

    def list_contents(self, archive_path: Path) -> List[ArchiveEntry]:
        """List ZIP archive contents."""
        entries = []

        with zipfile.ZipFile(archive_path, 'r') as zf:
            for info in zf.infolist():
                # Skip directories
                if info.is_dir():
                    continue

                # Get modification time
                mtime = None
                if info.date_time:
                    try:
                        mtime = datetime(*info.date_time)
                    except (ValueError, TypeError):
                        pass

                entries.append(ArchiveEntry(
                    name=info.filename,
                    size=info.file_size,
                    compressed_size=info.compress_size,
                    crc32=info.CRC,
                    modified_time=mtime,
                    is_directory=False,
                ))

        return entries


class TarExtractor(ArchiveExtractor):
    """Handler for TAR archives using tarfile module."""

    @property
    def supported_extensions(self) -> Set[str]:
        return {'.tar', '.tar.gz', '.tgz', '.tar.bz2', '.tbz2', '.tar.xz', '.txz', '.tar.lz', '.tar.lzma'}

    def can_handle(self, file_path: Path) -> bool:
        """Check for TAR files including compound extensions."""
        name_lower = file_path.name.lower()

        # Check compound extensions
        for ext in self.supported_extensions:
            if name_lower.endswith(ext):
                return True

        return file_path.suffix.lower() in self.supported_extensions

    def is_valid_archive(self, archive_path: Path) -> bool:
        """Check if file is a valid TAR."""
        try:
            with tarfile.open(archive_path, 'r:*') as tf:
                # Just try to read the first member
                tf.next()
                return True
        except (tarfile.TarError, IOError, EOFError):
            return False

    def list_contents(self, archive_path: Path) -> List[ArchiveEntry]:
        """List TAR archive contents."""
        entries = []

        with tarfile.open(archive_path, 'r:*') as tf:
            for member in tf.getmembers():
                # Skip directories
                if member.isdir():
                    continue

                # Get modification time
                mtime = None
                if member.mtime:
                    try:
                        mtime = datetime.fromtimestamp(member.mtime)
                    except (ValueError, OSError):
                        pass

                # TAR doesn't have CRC, use size as pseudo-CRC
                # We'll rely on size for content comparison
                pseudo_crc = member.size & 0xFFFFFFFF

                entries.append(ArchiveEntry(
                    name=member.name,
                    size=member.size,
                    compressed_size=member.size,  # TAR doesn't track this per-file
                    crc32=pseudo_crc,
                    modified_time=mtime,
                    is_directory=False,
                ))

        return entries


class ArchiveHandler:
    """
    Facade for archive operations with automatic format detection.

    Supports:
    - ZIP (and derivatives: JAR, APK, DOCX, etc.)
    - TAR (uncompressed and with gzip/bz2/xz compression)
    """

    def __init__(self):
        """Initialize with all supported extractors."""
        self._extractors: List[ArchiveExtractor] = [
            ZipExtractor(),
            TarExtractor(),
        ]

        # Build extension set for quick lookup
        self._supported_extensions: Set[str] = set()
        for extractor in self._extractors:
            self._supported_extensions.update(extractor.supported_extensions)

    def is_archive(self, file_path: Path) -> bool:
        """Check if file is a supported archive type."""
        return any(ext.can_handle(file_path) for ext in self._extractors)

    def get_extractor(self, file_path: Path) -> Optional[ArchiveExtractor]:
        """Get the appropriate extractor for a file."""
        for extractor in self._extractors:
            if extractor.can_handle(file_path):
                return extractor
        return None

    def get_archive_info(self, archive_path: Path) -> Optional[ArchiveInfo]:
        """
        Get full archive information including content fingerprint.

        Returns None if archive cannot be read.
        """
        extractor = self.get_extractor(archive_path)
        if not extractor:
            return None

        try:
            entries = extractor.list_contents(archive_path)

            # Calculate totals
            total_size = sum(e.size for e in entries)
            total_compressed = sum(e.compressed_size for e in entries)

            # Calculate content fingerprint
            fingerprint = self._compute_content_fingerprint(entries)

            return ArchiveInfo(
                path=archive_path,
                entries=entries,
                total_size=total_size,
                total_compressed_size=total_compressed,
                file_count=len(entries),
                content_fingerprint=fingerprint,
            )

        except Exception:
            return None

    def get_content_fingerprint(self, archive_path: Path) -> Optional[str]:
        """
        Get content-based fingerprint for archive comparison.

        This fingerprint identifies archives with identical contents
        regardless of compression level or archive metadata.

        Returns None on error.
        """
        extractor = self.get_extractor(archive_path)
        if not extractor:
            return None

        try:
            entries = extractor.list_contents(archive_path)
            return self._compute_content_fingerprint(entries)
        except Exception:
            return None

    def _compute_content_fingerprint(self, entries: List[ArchiveEntry]) -> str:
        """
        Compute fingerprint from archive entries.

        Algorithm:
        1. Collect (normalized_name, size, CRC) for each file
        2. Sort by name for consistency
        3. Hash the serialized sorted list
        """
        # Collect entry data
        entry_data = []
        for entry in entries:
            if not entry.is_directory:
                name = entry.normalized_name
                entry_data.append((name, entry.size, entry.crc32))

        # Sort by name for consistent ordering
        entry_data.sort(key=lambda x: x[0])

        # Serialize and hash
        content = '|'.join(f"{n}:{s}:{c}" for n, s, c in entry_data)

        if XXHASH_AVAILABLE:
            return xxhash.xxh64(content.encode()).hexdigest()
        else:
            return hashlib.md5(content.encode()).hexdigest()

    def compare_archives(
        self,
        archive1: Path,
        archive2: Path
    ) -> Optional[bool]:
        """
        Compare two archives by content.

        Returns:
            True if contents are identical
            False if contents differ
            None if either archive cannot be read
        """
        fp1 = self.get_content_fingerprint(archive1)
        fp2 = self.get_content_fingerprint(archive2)

        if fp1 is None or fp2 is None:
            return None

        return fp1 == fp2

    @property
    def supported_extensions(self) -> Set[str]:
        """Get all supported archive extensions."""
        return self._supported_extensions.copy()


# Module-level singleton
_handler: Optional[ArchiveHandler] = None


def get_archive_handler() -> ArchiveHandler:
    """Get the singleton ArchiveHandler instance."""
    global _handler
    if _handler is None:
        _handler = ArchiveHandler()
    return _handler


def is_archive(path: Path) -> bool:
    """Check if a file is a supported archive."""
    return get_archive_handler().is_archive(path)


def get_archive_fingerprint(path: Path) -> Optional[str]:
    """Get content fingerprint for an archive."""
    return get_archive_handler().get_content_fingerprint(path)
