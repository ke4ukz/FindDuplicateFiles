"""File hashing with support for partial and full checksums."""

import hashlib
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

try:
    import xxhash
    XXHASH_AVAILABLE = True
except ImportError:
    XXHASH_AVAILABLE = False

from ..models.file_info import FileInfo, LARGE_FILE_THRESHOLD
from ..models.scan_error import ScanError


class HashAlgorithm(Enum):
    """Available hash algorithms."""

    XXHASH64 = "xxh64"      # Fast, non-cryptographic (preferred)
    XXHASH128 = "xxh128"    # Fast with more bits
    MD5 = "md5"             # Legacy compatibility
    SHA256 = "sha256"       # High collision resistance


@dataclass
class HashResult:
    """Result of hashing a file."""

    partial_hash: Optional[str]     # First N bytes hash
    full_hash: Optional[str]        # Complete file hash
    algorithm: HashAlgorithm
    error: Optional[ScanError] = None


# Progress callback: (bytes_processed, total_bytes)
HashProgressCallback = Callable[[int, int], None]

# Batch progress callback: (files_processed, total_files)
BatchProgressCallback = Callable[[int, int], None]


class FileHasher:
    """
    Computes file checksums with support for partial and full hashing.

    Strategy:
    1. All files: Compute partial hash (first 4KB) for quick filtering
    2. Small/medium files (<100MB): Compute full hash automatically
    3. Large files (>=100MB): Partial hash only by default,
       full hash computed on-demand
    """

    DEFAULT_PARTIAL_SIZE = 4096          # 4KB for partial hash
    DEFAULT_CHUNK_SIZE = 65536           # 64KB read chunks
    DEFAULT_LARGE_THRESHOLD = LARGE_FILE_THRESHOLD  # 100MB

    def __init__(
        self,
        algorithm: HashAlgorithm = HashAlgorithm.XXHASH64,
        partial_size: int = DEFAULT_PARTIAL_SIZE,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        large_file_threshold: int = DEFAULT_LARGE_THRESHOLD,
    ):
        """
        Initialize hasher.

        Args:
            algorithm: Hash algorithm to use
            partial_size: Bytes to read for partial hash
            chunk_size: Chunk size for reading files
            large_file_threshold: Files >= this size are "large"
        """
        self.algorithm = algorithm
        self.partial_size = partial_size
        self.chunk_size = chunk_size
        self.large_file_threshold = large_file_threshold

        # Fall back to MD5 if xxhash not available
        if not XXHASH_AVAILABLE and algorithm in {HashAlgorithm.XXHASH64, HashAlgorithm.XXHASH128}:
            self.algorithm = HashAlgorithm.MD5

    def _create_hasher(self):
        """Create a new hasher object for the configured algorithm."""
        if self.algorithm == HashAlgorithm.XXHASH64:
            return xxhash.xxh64()
        elif self.algorithm == HashAlgorithm.XXHASH128:
            return xxhash.xxh128()
        elif self.algorithm == HashAlgorithm.MD5:
            return hashlib.md5()
        elif self.algorithm == HashAlgorithm.SHA256:
            return hashlib.sha256()
        else:
            return hashlib.md5()

    def compute_partial_hash(self, file_path: Path) -> Tuple[Optional[str], Optional[ScanError]]:
        """
        Compute hash of first N bytes only.

        Args:
            file_path: Path to file

        Returns:
            Tuple of (hash_string, error) - one will be None
        """
        try:
            hasher = self._create_hasher()

            with open(file_path, 'rb') as f:
                data = f.read(self.partial_size)
                if data:
                    hasher.update(data)

            return hasher.hexdigest(), None

        except Exception as e:
            error = ScanError.from_exception(file_path, e, "hash")
            return None, error

    def compute_full_hash(
        self,
        file_path: Path,
        progress_callback: Optional[HashProgressCallback] = None
    ) -> Tuple[Optional[str], Optional[ScanError]]:
        """
        Compute complete file hash with optional progress reporting.

        Args:
            file_path: Path to file
            progress_callback: Optional callback (bytes_done, total_bytes)

        Returns:
            Tuple of (hash_string, error) - one will be None
        """
        try:
            file_size = file_path.stat().st_size
            hasher = self._create_hasher()
            bytes_read = 0

            with open(file_path, 'rb') as f:
                while True:
                    chunk = f.read(self.chunk_size)
                    if not chunk:
                        break

                    hasher.update(chunk)
                    bytes_read += len(chunk)

                    if progress_callback:
                        progress_callback(bytes_read, file_size)

            return hasher.hexdigest(), None

        except Exception as e:
            error = ScanError.from_exception(file_path, e, "hash")
            return None, error

    def compute_hashes(
        self,
        file_path: Path,
        compute_full: bool = True,
        progress_callback: Optional[HashProgressCallback] = None
    ) -> HashResult:
        """
        Compute hashes for a file.

        Args:
            file_path: Path to file
            compute_full: Whether to compute full hash
            progress_callback: Optional progress callback for full hash

        Returns:
            HashResult with partial and optionally full hash
        """
        # Always compute partial hash
        partial_hash, error = self.compute_partial_hash(file_path)
        if error:
            return HashResult(
                partial_hash=None,
                full_hash=None,
                algorithm=self.algorithm,
                error=error,
            )

        full_hash = None
        if compute_full:
            full_hash, error = self.compute_full_hash(file_path, progress_callback)
            if error:
                return HashResult(
                    partial_hash=partial_hash,
                    full_hash=None,
                    algorithm=self.algorithm,
                    error=error,
                )

        return HashResult(
            partial_hash=partial_hash,
            full_hash=full_hash,
            algorithm=self.algorithm,
        )

    def is_large_file(self, file_info: FileInfo) -> bool:
        """Check if file exceeds large file threshold."""
        return file_info.size >= self.large_file_threshold


class BatchHasher:
    """
    Parallel hash computation using ThreadPoolExecutor.

    I/O-bound operation benefits from threading despite GIL.
    Uses adaptive worker count based on system resources.
    """

    def __init__(
        self,
        hasher: Optional[FileHasher] = None,
        max_workers: Optional[int] = None,
    ):
        """
        Initialize batch hasher.

        Args:
            hasher: FileHasher instance (creates default if None)
            max_workers: Max worker threads (default: min(32, cpu_count + 4))
        """
        self.hasher = hasher or FileHasher()

        if max_workers is None:
            max_workers = min(32, (os.cpu_count() or 4) + 4)
        self.max_workers = max_workers

        self._cancelled = False
        self.errors: List[ScanError] = []

    def hash_files_partial(
        self,
        files: List[FileInfo],
        progress_callback: Optional[BatchProgressCallback] = None,
    ) -> Dict[Path, str]:
        """
        Compute partial hashes for multiple files in parallel.

        Args:
            files: List of FileInfo objects
            progress_callback: Optional callback (files_done, total)

        Returns:
            Dict mapping path to partial hash
        """
        self._cancelled = False
        self.errors.clear()
        results: Dict[Path, str] = {}

        total = len(files)
        completed = 0

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            # Submit all tasks
            future_to_file = {
                executor.submit(self.hasher.compute_partial_hash, f.path): f
                for f in files
            }

            # Collect results as they complete
            for future in as_completed(future_to_file):
                if self._cancelled:
                    executor.shutdown(wait=False, cancel_futures=True)
                    break

                file_info = future_to_file[future]
                try:
                    hash_value, error = future.result()
                    if error:
                        self.errors.append(error)
                    elif hash_value:
                        results[file_info.path] = hash_value
                except Exception as e:
                    self.errors.append(
                        ScanError.from_exception(file_info.path, e, "hash")
                    )

                completed += 1
                if progress_callback:
                    progress_callback(completed, total)

        return results

    def hash_files_full(
        self,
        files: List[FileInfo],
        progress_callback: Optional[BatchProgressCallback] = None,
        skip_large: bool = True,
    ) -> Dict[Path, str]:
        """
        Compute full hashes for multiple files in parallel.

        Args:
            files: List of FileInfo objects
            progress_callback: Optional callback (files_done, total)
            skip_large: If True, skip files over large threshold

        Returns:
            Dict mapping path to full hash
        """
        self._cancelled = False
        self.errors.clear()
        results: Dict[Path, str] = {}

        # Filter out large files if requested
        if skip_large:
            files_to_hash = [
                f for f in files
                if not self.hasher.is_large_file(f)
            ]
        else:
            files_to_hash = files

        total = len(files_to_hash)
        completed = 0

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_file = {
                executor.submit(self.hasher.compute_full_hash, f.path): f
                for f in files_to_hash
            }

            for future in as_completed(future_to_file):
                if self._cancelled:
                    executor.shutdown(wait=False, cancel_futures=True)
                    break

                file_info = future_to_file[future]
                try:
                    hash_value, error = future.result()
                    if error:
                        self.errors.append(error)
                    elif hash_value:
                        results[file_info.path] = hash_value
                except Exception as e:
                    self.errors.append(
                        ScanError.from_exception(file_info.path, e, "hash")
                    )

                completed += 1
                if progress_callback:
                    progress_callback(completed, total)

        return results

    def hash_files(
        self,
        files: List[FileInfo],
        progress_callback: Optional[BatchProgressCallback] = None,
        full_hash_small: bool = True,
    ) -> Dict[Path, HashResult]:
        """
        Hash multiple files with intelligent strategy.

        - Always computes partial hash
        - Computes full hash for small/medium files if full_hash_small=True
        - Skips full hash for large files

        Args:
            files: List of FileInfo objects
            progress_callback: Callback (files_done, total)
            full_hash_small: Compute full hash for non-large files

        Returns:
            Dict mapping path to HashResult
        """
        self._cancelled = False
        self.errors.clear()
        results: Dict[Path, HashResult] = {}

        total = len(files)
        completed = 0

        def process_file(file_info: FileInfo) -> Tuple[Path, HashResult]:
            compute_full = full_hash_small and not self.hasher.is_large_file(file_info)
            result = self.hasher.compute_hashes(file_info.path, compute_full=compute_full)
            return file_info.path, result

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            future_to_file = {
                executor.submit(process_file, f): f
                for f in files
            }

            for future in as_completed(future_to_file):
                if self._cancelled:
                    executor.shutdown(wait=False, cancel_futures=True)
                    break

                file_info = future_to_file[future]
                try:
                    path, result = future.result()
                    results[path] = result
                    if result.error:
                        self.errors.append(result.error)
                except Exception as e:
                    self.errors.append(
                        ScanError.from_exception(file_info.path, e, "hash")
                    )

                completed += 1
                if progress_callback:
                    progress_callback(completed, total)

        return results

    def cancel(self) -> None:
        """Request cancellation."""
        self._cancelled = True

    @property
    def is_cancelled(self) -> bool:
        """Check if cancelled."""
        return self._cancelled


def compute_file_hash(
    path: Path,
    algorithm: HashAlgorithm = HashAlgorithm.XXHASH64,
    full: bool = True,
) -> Optional[str]:
    """
    Convenience function to hash a single file.

    Args:
        path: File path
        algorithm: Hash algorithm
        full: If True, compute full hash; if False, partial only

    Returns:
        Hash string or None on error
    """
    hasher = FileHasher(algorithm=algorithm)

    if full:
        result, _ = hasher.compute_full_hash(path)
    else:
        result, _ = hasher.compute_partial_hash(path)

    return result
