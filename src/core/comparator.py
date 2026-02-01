"""Duplicate detection algorithms using multi-stage filtering."""

from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional, Set
from uuid import uuid4

from ..models.duplicate_group import DuplicateCategory, DuplicateGroup
from ..models.file_info import FileInfo
from ..models.scan_error import ScanError
from ..models.scan_result import ScanResult
from ..models.workflow_state import ScanOptions
from ..utils.name_parser import NameParser, get_parser

from .archive_handler import ArchiveHandler, get_archive_handler
from .hasher import BatchHasher, FileHasher, HashResult


# Progress callback: (phase_name, current, total, message)
ProgressCallback = Callable[[str, int, int, str], None]


class DuplicateComparator:
    """
    Multi-strategy duplicate detection engine.

    Comparison pipeline:
    1. Group by file size (quick filter - different sizes can't be duplicates)
    2. Within size groups, compute partial hashes
    3. Group by partial hash
    4. For potential duplicates, compute/compare full hashes
    5. Apply category-specific detection rules
    """

    def __init__(
        self,
        hasher: Optional[FileHasher] = None,
        batch_hasher: Optional[BatchHasher] = None,
        name_parser: Optional[NameParser] = None,
        archive_handler: Optional[ArchiveHandler] = None,
        options: Optional[ScanOptions] = None,
    ):
        """
        Initialize comparator.

        Args:
            hasher: FileHasher instance
            batch_hasher: BatchHasher for parallel operations
            name_parser: NameParser for similar name detection
            archive_handler: ArchiveHandler for archive comparison
            options: Scan options
        """
        self.hasher = hasher or FileHasher()
        self.batch_hasher = batch_hasher or BatchHasher(self.hasher)
        self.name_parser = name_parser or get_parser()
        self.archive_handler = archive_handler or get_archive_handler()
        self.options = options or ScanOptions()

        self.errors: List[ScanError] = []
        self._cancelled = False

    def find_exact_duplicates(
        self,
        files: List[FileInfo],
        scan_result: Optional[ScanResult] = None,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> List[DuplicateGroup]:
        """
        Find files with identical content (same hash).

        Uses multi-stage filtering:
        1. Group by size
        2. Filter by partial hash
        3. Confirm with full hash

        Args:
            files: List of FileInfo objects
            scan_result: Optional ScanResult for hash caching
            progress_callback: Progress callback

        Returns:
            List of DuplicateGroup for exact duplicates
        """
        self._cancelled = False
        groups: List[DuplicateGroup] = []

        if progress_callback:
            progress_callback("exact", 0, 4, "Grouping by size...")

        # Stage 1: Group by size
        size_groups = self._group_by_size(files)

        # Filter to only groups with 2+ files
        potential_groups = {
            size: group for size, group in size_groups.items()
            if len(group) >= 2
        }

        if not potential_groups:
            return groups

        # Flatten files that need hashing
        files_to_hash = []
        for file_list in potential_groups.values():
            files_to_hash.extend(file_list)

        if progress_callback:
            progress_callback("exact", 1, 4, f"Computing partial hashes for {len(files_to_hash)} files...")

        # Stage 2: Compute partial hashes
        partial_hashes = self._get_partial_hashes(files_to_hash, scan_result)

        if self._cancelled:
            return groups

        # Group by partial hash
        partial_groups = self._group_by_hash(files_to_hash, partial_hashes)

        # Filter to groups with 2+ files
        potential_partial = {
            h: group for h, group in partial_groups.items()
            if len(group) >= 2
        }

        if not potential_partial:
            return groups

        # Files that need full hashing
        files_for_full = []
        for file_list in potential_partial.values():
            files_for_full.extend(file_list)

        if progress_callback:
            progress_callback("exact", 2, 4, f"Computing full hashes for {len(files_for_full)} files...")

        # Stage 3: Compute full hashes
        full_hashes = self._get_full_hashes(files_for_full, scan_result)

        if self._cancelled:
            return groups

        if progress_callback:
            progress_callback("exact", 3, 4, "Finding duplicates...")

        # Group by full hash
        full_groups = self._group_by_hash(files_for_full, full_hashes)

        # Create DuplicateGroup for each group with 2+ files
        for hash_value, file_list in full_groups.items():
            if len(file_list) >= 2:
                group = DuplicateGroup(
                    category=DuplicateCategory.EXACT,
                    files=file_list,
                    match_key=hash_value,
                    id=str(uuid4()),
                )
                groups.append(group)

        if progress_callback:
            progress_callback("exact", 4, 4, f"Found {len(groups)} duplicate groups")

        return groups

    def find_similar_names(
        self,
        files: List[FileInfo],
        progress_callback: Optional[ProgressCallback] = None,
    ) -> List[DuplicateGroup]:
        """
        Find files with same base name + revision suffixes.

        Args:
            files: List of FileInfo objects
            progress_callback: Progress callback

        Returns:
            List of DuplicateGroup for similar names
        """
        self._cancelled = False
        groups: List[DuplicateGroup] = []

        if progress_callback:
            progress_callback("similar", 0, 2, "Analyzing file names...")

        # Group files by canonical base name
        name_groups: Dict[str, List[FileInfo]] = defaultdict(list)

        for file_info in files:
            if self._cancelled:
                break

            # Parse filename and get canonical base
            parsed = self.name_parser.parse(file_info.name)
            canonical = parsed.canonical_name

            # Update file with parsed info
            file_info = file_info.with_name_info(
                base_name=parsed.base_name,
                revision_suffix=parsed.suffix
            )

            name_groups[canonical].append(file_info)

        if progress_callback:
            progress_callback("similar", 1, 2, "Creating groups...")

        # Create groups for names with 2+ files
        for canonical_name, file_list in name_groups.items():
            if len(file_list) >= 2:
                # Check if at least one file has a revision suffix
                has_suffix = any(f.revision_suffix for f in file_list)
                if has_suffix:
                    group = DuplicateGroup(
                        category=DuplicateCategory.SIMILAR_NAME,
                        files=file_list,
                        match_key=canonical_name,
                        id=str(uuid4()),
                    )
                    groups.append(group)

        if progress_callback:
            progress_callback("similar", 2, 2, f"Found {len(groups)} similar name groups")

        return groups

    def find_same_name_different_content(
        self,
        files: List[FileInfo],
        scan_result: Optional[ScanResult] = None,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> List[DuplicateGroup]:
        """
        Find files with matching names but different content.

        Args:
            files: List of FileInfo objects
            scan_result: Optional ScanResult for hash caching
            progress_callback: Progress callback

        Returns:
            List of DuplicateGroup for same name, different content
        """
        self._cancelled = False
        groups: List[DuplicateGroup] = []

        if progress_callback:
            progress_callback("same_name", 0, 2, "Grouping by filename...")

        # Group by exact filename (case-insensitive)
        name_groups: Dict[str, List[FileInfo]] = defaultdict(list)

        for file_info in files:
            name_lower = file_info.name.lower()
            name_groups[name_lower].append(file_info)

        if progress_callback:
            progress_callback("same_name", 1, 2, "Checking for differences...")

        # Find groups where files have same name but different content
        for filename, file_list in name_groups.items():
            if len(file_list) < 2:
                continue

            # Check if files actually differ
            # First check by size
            sizes = {f.size for f in file_list}
            if len(sizes) > 1:
                # Different sizes means different content
                group = DuplicateGroup(
                    category=DuplicateCategory.SAME_NAME_DIFF_CONTENT,
                    files=file_list,
                    match_key=filename,
                    id=str(uuid4()),
                )
                groups.append(group)
                continue

            # Same size - need to check hash
            partial_hashes = self._get_partial_hashes(file_list, scan_result)
            unique_hashes = set(partial_hashes.values())

            if len(unique_hashes) > 1:
                # Different partial hashes means different content
                group = DuplicateGroup(
                    category=DuplicateCategory.SAME_NAME_DIFF_CONTENT,
                    files=file_list,
                    match_key=filename,
                    id=str(uuid4()),
                )
                groups.append(group)

        if progress_callback:
            progress_callback("same_name", 2, 2, f"Found {len(groups)} groups with same name, different content")

        return groups

    def find_archive_duplicates(
        self,
        files: List[FileInfo],
        scan_result: Optional[ScanResult] = None,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> List[DuplicateGroup]:
        """
        Find archives with identical contents.

        Args:
            files: List of FileInfo objects
            scan_result: Optional ScanResult for hash caching
            progress_callback: Progress callback

        Returns:
            List of DuplicateGroup for archive duplicates
        """
        self._cancelled = False
        groups: List[DuplicateGroup] = []

        # Filter to only archive files
        archives = [f for f in files if f.is_archive]

        if not archives:
            return groups

        if progress_callback:
            progress_callback("archive", 0, 2, f"Analyzing {len(archives)} archives...")

        # Compute content fingerprints
        fingerprints: Dict[Path, str] = {}

        for i, file_info in enumerate(archives):
            if self._cancelled:
                break

            # Check cache first
            cached = None
            if scan_result:
                cached = scan_result.get_cached_archive_hash(file_info.path)

            if cached:
                fingerprints[file_info.path] = cached
            else:
                fp = self.archive_handler.get_content_fingerprint(file_info.path)
                if fp:
                    fingerprints[file_info.path] = fp
                    if scan_result:
                        scan_result.cache_archive_hash(file_info.path, fp)

        if progress_callback:
            progress_callback("archive", 1, 2, "Finding duplicates...")

        # Group by fingerprint
        fp_groups: Dict[str, List[FileInfo]] = defaultdict(list)
        for file_info in archives:
            fp = fingerprints.get(file_info.path)
            if fp:
                # Update file with archive hash
                file_info = file_info.with_archive_hash(fp)
                fp_groups[fp].append(file_info)

        # Create groups for fingerprints with 2+ files
        for fingerprint, file_list in fp_groups.items():
            if len(file_list) >= 2:
                group = DuplicateGroup(
                    category=DuplicateCategory.ARCHIVE_DUPLICATE,
                    files=file_list,
                    match_key=fingerprint,
                    id=str(uuid4()),
                )
                groups.append(group)

        if progress_callback:
            progress_callback("archive", 2, 2, f"Found {len(groups)} archive duplicate groups")

        return groups

    def run_full_analysis(
        self,
        files: List[FileInfo],
        scan_result: Optional[ScanResult] = None,
        categories: Optional[Set[DuplicateCategory]] = None,
        progress_callback: Optional[ProgressCallback] = None,
    ) -> ScanResult:
        """
        Run all requested detection categories.

        Args:
            files: List of FileInfo objects
            scan_result: Optional existing ScanResult to update
            categories: Categories to run (None = all enabled in options)
            progress_callback: Progress callback

        Returns:
            ScanResult with all duplicate groups
        """
        self._cancelled = False
        self.errors.clear()

        # Create or use existing result
        if scan_result is None:
            scan_result = ScanResult(
                scan_id=str(uuid4()),
                scan_time=datetime.now(),
                scanned_paths=[],
                total_files_scanned=len(files),
                total_size_scanned=sum(f.size for f in files),
                all_files=files,
            )
        else:
            # Clear existing detection results but keep hash cache
            scan_result.clear_detection_results()

        # Determine which categories to run
        if categories is None:
            categories = set()
            if self.options.detect_exact:
                categories.add(DuplicateCategory.EXACT)
            if self.options.detect_similar_names:
                categories.add(DuplicateCategory.SIMILAR_NAME)
            if self.options.detect_same_name_diff_content:
                categories.add(DuplicateCategory.SAME_NAME_DIFF_CONTENT)
            if self.options.detect_archive_duplicates and self.options.compare_archive_contents:
                categories.add(DuplicateCategory.ARCHIVE_DUPLICATE)

        # Run each category
        if DuplicateCategory.EXACT in categories and not self._cancelled:
            groups = self.find_exact_duplicates(files, scan_result, progress_callback)
            for group in groups:
                scan_result.add_group(group)

        if DuplicateCategory.SIMILAR_NAME in categories and not self._cancelled:
            groups = self.find_similar_names(files, progress_callback)
            for group in groups:
                scan_result.add_group(group)

        if DuplicateCategory.SAME_NAME_DIFF_CONTENT in categories and not self._cancelled:
            groups = self.find_same_name_different_content(files, scan_result, progress_callback)
            for group in groups:
                scan_result.add_group(group)

        if DuplicateCategory.ARCHIVE_DUPLICATE in categories and not self._cancelled:
            groups = self.find_archive_duplicates(files, scan_result, progress_callback)
            for group in groups:
                scan_result.add_group(group)

        # Add errors
        for error in self.errors:
            scan_result.add_error(error)

        return scan_result

    def _group_by_size(self, files: List[FileInfo]) -> Dict[int, List[FileInfo]]:
        """Group files by size."""
        groups: Dict[int, List[FileInfo]] = defaultdict(list)
        for file_info in files:
            groups[file_info.size].append(file_info)
        return groups

    def _group_by_hash(
        self,
        files: List[FileInfo],
        hashes: Dict[Path, str]
    ) -> Dict[str, List[FileInfo]]:
        """Group files by hash value."""
        groups: Dict[str, List[FileInfo]] = defaultdict(list)
        for file_info in files:
            hash_value = hashes.get(file_info.path)
            if hash_value:
                groups[hash_value].append(file_info)
        return groups

    def _get_partial_hashes(
        self,
        files: List[FileInfo],
        scan_result: Optional[ScanResult] = None,
    ) -> Dict[Path, str]:
        """Get partial hashes, using cache if available."""
        # Check cache first
        to_hash = []
        result: Dict[Path, str] = {}

        for file_info in files:
            if scan_result:
                cached = scan_result.get_cached_partial_hash(file_info.path)
                if cached:
                    result[file_info.path] = cached
                    continue
            to_hash.append(file_info)

        # Hash remaining files
        if to_hash:
            new_hashes = self.batch_hasher.hash_files_partial(to_hash)
            result.update(new_hashes)

            # Cache results
            if scan_result:
                for path, hash_value in new_hashes.items():
                    scan_result.cache_partial_hash(path, hash_value)

            self.errors.extend(self.batch_hasher.errors)

        return result

    def _get_full_hashes(
        self,
        files: List[FileInfo],
        scan_result: Optional[ScanResult] = None,
    ) -> Dict[Path, str]:
        """Get full hashes, using cache if available."""
        to_hash = []
        result: Dict[Path, str] = {}

        for file_info in files:
            if scan_result:
                cached = scan_result.get_cached_full_hash(file_info.path)
                if cached:
                    result[file_info.path] = cached
                    continue
            to_hash.append(file_info)

        # Hash remaining files
        if to_hash:
            new_hashes = self.batch_hasher.hash_files_full(to_hash, skip_large=False)
            result.update(new_hashes)

            # Cache results
            if scan_result:
                for path, hash_value in new_hashes.items():
                    scan_result.cache_full_hash(path, hash_value)

            self.errors.extend(self.batch_hasher.errors)

        return result

    def cancel(self) -> None:
        """Request cancellation."""
        self._cancelled = True
        self.batch_hasher.cancel()

    @property
    def is_cancelled(self) -> bool:
        """Check if cancelled."""
        return self._cancelled
