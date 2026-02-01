"""Unit tests for hasher module."""

import os
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.core.hasher import (
    FileHasher,
    BatchHasher,
    HashAlgorithm,
    HashResult,
    compute_file_hash,
    XXHASH_AVAILABLE,
)
from src.models.file_info import FileInfo, LARGE_FILE_THRESHOLD


class TestHashAlgorithm:
    """Test hash algorithm enum."""

    def test_xxhash64_value(self):
        assert HashAlgorithm.XXHASH64.value == "xxh64"

    def test_xxhash128_value(self):
        assert HashAlgorithm.XXHASH128.value == "xxh128"

    def test_md5_value(self):
        assert HashAlgorithm.MD5.value == "md5"

    def test_sha256_value(self):
        assert HashAlgorithm.SHA256.value == "sha256"


class TestHashResult:
    """Test HashResult dataclass."""

    def test_basic_creation(self):
        result = HashResult(
            partial_hash="abc123",
            full_hash="def456",
            algorithm=HashAlgorithm.XXHASH64
        )
        assert result.partial_hash == "abc123"
        assert result.full_hash == "def456"
        assert result.error is None

    def test_with_error(self):
        from src.models.scan_error import ScanError, ErrorType

        error = ScanError(
            path=Path("/test"),
            error_type=ErrorType.PERMISSION_DENIED,
            message="Access denied",
            timestamp=datetime.now()
        )
        result = HashResult(
            partial_hash=None,
            full_hash=None,
            algorithm=HashAlgorithm.XXHASH64,
            error=error
        )
        assert result.partial_hash is None
        assert result.error is not None


class TestFileHasherPartialHash:
    """Test partial hash computation."""

    def test_partial_hash_small_file(self, tmp_path):
        """Test partial hash of file smaller than partial size."""
        test_file = tmp_path / "small.txt"
        test_file.write_text("Hello, World!")

        hasher = FileHasher()
        hash_val, error = hasher.compute_partial_hash(test_file)

        assert hash_val is not None
        assert error is None
        assert len(hash_val) > 0

    def test_partial_hash_large_file(self, tmp_path):
        """Test partial hash only reads first N bytes."""
        test_file = tmp_path / "large.txt"
        # Write more than 4KB
        content = "x" * 10000
        test_file.write_text(content)

        hasher = FileHasher(partial_size=4096)
        hash1, _ = hasher.compute_partial_hash(test_file)

        # Modify content after first 4KB
        modified = "x" * 4096 + "y" * 5904
        test_file.write_text(modified)
        hash2, _ = hasher.compute_partial_hash(test_file)

        # Hashes should be the same (only first 4KB matters)
        assert hash1 == hash2

    def test_partial_hash_empty_file(self, tmp_path):
        """Test partial hash of empty file."""
        test_file = tmp_path / "empty.txt"
        test_file.touch()

        hasher = FileHasher()
        hash_val, error = hasher.compute_partial_hash(test_file)

        assert hash_val is not None
        assert error is None

    def test_partial_hash_missing_file(self, tmp_path):
        """Test partial hash of non-existent file."""
        test_file = tmp_path / "missing.txt"

        hasher = FileHasher()
        hash_val, error = hasher.compute_partial_hash(test_file)

        assert hash_val is None
        assert error is not None

    def test_partial_hash_deterministic(self, tmp_path):
        """Test partial hash is deterministic."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content for hashing")

        hasher = FileHasher()
        hash1, _ = hasher.compute_partial_hash(test_file)
        hash2, _ = hasher.compute_partial_hash(test_file)

        assert hash1 == hash2


class TestFileHasherFullHash:
    """Test full hash computation."""

    def test_full_hash_small_file(self, tmp_path):
        """Test full hash of small file."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Hello, World!")

        hasher = FileHasher()
        hash_val, error = hasher.compute_full_hash(test_file)

        assert hash_val is not None
        assert error is None

    def test_full_hash_deterministic(self, tmp_path):
        """Test full hash is deterministic."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Deterministic content")

        hasher = FileHasher()
        hash1, _ = hasher.compute_full_hash(test_file)
        hash2, _ = hasher.compute_full_hash(test_file)

        assert hash1 == hash2

    def test_full_hash_different_content(self, tmp_path):
        """Test different content produces different hashes."""
        file1 = tmp_path / "file1.txt"
        file2 = tmp_path / "file2.txt"
        file1.write_text("Content A")
        file2.write_text("Content B")

        hasher = FileHasher()
        hash1, _ = hasher.compute_full_hash(file1)
        hash2, _ = hasher.compute_full_hash(file2)

        assert hash1 != hash2

    def test_full_hash_with_progress_callback(self, tmp_path):
        """Test progress callback is called."""
        test_file = tmp_path / "test.txt"
        test_file.write_bytes(b"x" * 1000)

        progress_calls = []

        def progress_cb(bytes_done, total_bytes):
            progress_calls.append((bytes_done, total_bytes))

        hasher = FileHasher(chunk_size=100)
        hasher.compute_full_hash(test_file, progress_callback=progress_cb)

        assert len(progress_calls) > 0
        # Last call should have processed all bytes
        assert progress_calls[-1][0] == 1000

    def test_full_hash_missing_file(self, tmp_path):
        """Test full hash of non-existent file returns error."""
        test_file = tmp_path / "missing.txt"

        hasher = FileHasher()
        hash_val, error = hasher.compute_full_hash(test_file)

        assert hash_val is None
        assert error is not None


class TestFileHasherAlgorithms:
    """Test different hash algorithms."""

    @pytest.mark.skipif(not XXHASH_AVAILABLE, reason="xxhash not installed")
    def test_xxhash64(self, tmp_path):
        """Test xxhash64 algorithm."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content")

        hasher = FileHasher(algorithm=HashAlgorithm.XXHASH64)
        hash_val, _ = hasher.compute_full_hash(test_file)

        assert hash_val is not None
        # xxhash64 produces 16 hex chars
        assert len(hash_val) == 16

    @pytest.mark.skipif(not XXHASH_AVAILABLE, reason="xxhash not installed")
    def test_xxhash128(self, tmp_path):
        """Test xxhash128 algorithm."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content")

        hasher = FileHasher(algorithm=HashAlgorithm.XXHASH128)
        hash_val, _ = hasher.compute_full_hash(test_file)

        assert hash_val is not None
        # xxhash128 produces 32 hex chars
        assert len(hash_val) == 32

    def test_md5(self, tmp_path):
        """Test MD5 algorithm."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content")

        hasher = FileHasher(algorithm=HashAlgorithm.MD5)
        hash_val, _ = hasher.compute_full_hash(test_file)

        assert hash_val is not None
        assert len(hash_val) == 32  # MD5 is 128 bits = 32 hex chars

    def test_sha256(self, tmp_path):
        """Test SHA256 algorithm."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content")

        hasher = FileHasher(algorithm=HashAlgorithm.SHA256)
        hash_val, _ = hasher.compute_full_hash(test_file)

        assert hash_val is not None
        assert len(hash_val) == 64  # SHA256 is 256 bits = 64 hex chars

    def test_different_algorithms_different_hashes(self, tmp_path):
        """Test different algorithms produce different hashes."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content")

        md5_hasher = FileHasher(algorithm=HashAlgorithm.MD5)
        sha256_hasher = FileHasher(algorithm=HashAlgorithm.SHA256)

        md5_hash, _ = md5_hasher.compute_full_hash(test_file)
        sha256_hash, _ = sha256_hasher.compute_full_hash(test_file)

        assert md5_hash != sha256_hash


class TestFileHasherComputeHashes:
    """Test combined hash computation."""

    def test_compute_hashes_both(self, tmp_path):
        """Test computing both partial and full hash."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content for hashing")

        hasher = FileHasher()
        result = hasher.compute_hashes(test_file, compute_full=True)

        assert result.partial_hash is not None
        assert result.full_hash is not None
        assert result.error is None

    def test_compute_hashes_partial_only(self, tmp_path):
        """Test computing only partial hash."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content")

        hasher = FileHasher()
        result = hasher.compute_hashes(test_file, compute_full=False)

        assert result.partial_hash is not None
        assert result.full_hash is None
        assert result.error is None

    def test_compute_hashes_error_propagation(self, tmp_path):
        """Test error is returned when file doesn't exist."""
        test_file = tmp_path / "missing.txt"

        hasher = FileHasher()
        result = hasher.compute_hashes(test_file)

        assert result.partial_hash is None
        assert result.error is not None


class TestFileHasherLargeFiles:
    """Test large file handling."""

    def test_is_large_file_false(self, tmp_path):
        """Test small file is not marked as large."""
        test_file = tmp_path / "small.txt"
        test_file.write_text("Small content")

        file_info = FileInfo(
            path=test_file,
            size=test_file.stat().st_size,
            modified_time=datetime.now()
        )

        hasher = FileHasher()
        assert not hasher.is_large_file(file_info)

    def test_is_large_file_true(self):
        """Test file at threshold is marked as large."""
        file_info = FileInfo(
            path=Path("/fake/large.bin"),
            size=LARGE_FILE_THRESHOLD,
            modified_time=datetime.now()
        )

        hasher = FileHasher()
        assert hasher.is_large_file(file_info)

    def test_custom_large_threshold(self, tmp_path):
        """Test custom large file threshold."""
        file_info = FileInfo(
            path=Path("/fake/file.bin"),
            size=1000,
            modified_time=datetime.now()
        )

        hasher = FileHasher(large_file_threshold=500)
        assert hasher.is_large_file(file_info)


class TestBatchHasher:
    """Test batch hashing functionality."""

    def test_hash_files_partial(self, tmp_path):
        """Test batch partial hashing."""
        # Create test files
        files = []
        for i in range(5):
            f = tmp_path / f"file{i}.txt"
            f.write_text(f"Content {i}")
            files.append(FileInfo(
                path=f,
                size=f.stat().st_size,
                modified_time=datetime.now()
            ))

        batch = BatchHasher()
        results = batch.hash_files_partial(files)

        assert len(results) == 5
        for file_info in files:
            assert file_info.path in results

    def test_hash_files_full(self, tmp_path):
        """Test batch full hashing."""
        files = []
        for i in range(3):
            f = tmp_path / f"file{i}.txt"
            f.write_text(f"Content {i}")
            files.append(FileInfo(
                path=f,
                size=f.stat().st_size,
                modified_time=datetime.now()
            ))

        batch = BatchHasher()
        results = batch.hash_files_full(files, skip_large=False)

        assert len(results) == 3

    def test_hash_files_with_progress(self, tmp_path):
        """Test batch hashing with progress callback."""
        files = []
        for i in range(3):
            f = tmp_path / f"file{i}.txt"
            f.write_text(f"Content {i}")
            files.append(FileInfo(
                path=f,
                size=f.stat().st_size,
                modified_time=datetime.now()
            ))

        progress_calls = []

        def progress_cb(done, total):
            progress_calls.append((done, total))

        batch = BatchHasher()
        batch.hash_files_partial(files, progress_callback=progress_cb)

        assert len(progress_calls) == 3
        assert progress_calls[-1] == (3, 3)

    def test_hash_files_skip_large(self, tmp_path):
        """Test that large files are skipped when skip_large=True."""
        small_file = tmp_path / "small.txt"
        small_file.write_text("Small")

        files = [
            FileInfo(
                path=small_file,
                size=5,
                modified_time=datetime.now()
            ),
            FileInfo(
                path=Path("/fake/large.bin"),
                size=LARGE_FILE_THRESHOLD + 1,
                modified_time=datetime.now()
            )
        ]

        batch = BatchHasher()
        # skip_large should filter out the large file
        results = batch.hash_files_full(files, skip_large=True)

        # Only small file should be in results
        assert len(results) == 1
        assert small_file in results

    def test_batch_errors_collected(self, tmp_path):
        """Test that errors are collected during batch processing."""
        good_file = tmp_path / "good.txt"
        good_file.write_text("Good content")
        missing_file = tmp_path / "missing.txt"

        files = [
            FileInfo(path=good_file, size=12, modified_time=datetime.now()),
            FileInfo(path=missing_file, size=0, modified_time=datetime.now()),
        ]

        batch = BatchHasher()
        results = batch.hash_files_partial(files)

        # Good file should succeed
        assert good_file in results
        # Missing file should cause an error
        assert len(batch.errors) == 1

    def test_batch_cancellation(self, tmp_path):
        """Test batch hashing can be cancelled."""
        batch = BatchHasher()
        assert not batch.is_cancelled

        batch.cancel()
        assert batch.is_cancelled


class TestBatchHasherHashFiles:
    """Test the combined hash_files method."""

    def test_hash_files_combined(self, tmp_path):
        """Test computing both partial and full hashes."""
        files = []
        for i in range(2):
            f = tmp_path / f"file{i}.txt"
            f.write_text(f"Content {i}")
            files.append(FileInfo(
                path=f,
                size=f.stat().st_size,
                modified_time=datetime.now()
            ))

        batch = BatchHasher()
        results = batch.hash_files(files, full_hash_small=True)

        assert len(results) == 2
        for path, result in results.items():
            assert result.partial_hash is not None
            assert result.full_hash is not None


class TestComputeFileHash:
    """Test the convenience function."""

    def test_compute_file_hash_full(self, tmp_path):
        """Test computing full hash via convenience function."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content")

        hash_val = compute_file_hash(test_file, full=True)
        assert hash_val is not None

    def test_compute_file_hash_partial(self, tmp_path):
        """Test computing partial hash via convenience function."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content")

        hash_val = compute_file_hash(test_file, full=False)
        assert hash_val is not None

    def test_compute_file_hash_missing_file(self, tmp_path):
        """Test convenience function returns None for missing file."""
        test_file = tmp_path / "missing.txt"

        hash_val = compute_file_hash(test_file)
        assert hash_val is None

    def test_compute_file_hash_with_algorithm(self, tmp_path):
        """Test specifying algorithm."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content")

        hash_val = compute_file_hash(test_file, algorithm=HashAlgorithm.SHA256)
        assert hash_val is not None
        assert len(hash_val) == 64  # SHA256


class TestHasherFallback:
    """Test algorithm fallback behavior."""

    def test_xxhash_fallback_to_md5(self, tmp_path):
        """Test that xxhash algorithms fall back to MD5 when unavailable."""
        test_file = tmp_path / "test.txt"
        test_file.write_text("Test content")

        # Temporarily mock XXHASH_AVAILABLE
        with patch("src.core.hasher.XXHASH_AVAILABLE", False):
            hasher = FileHasher(algorithm=HashAlgorithm.XXHASH64)
            # Should have fallen back to MD5
            assert hasher.algorithm == HashAlgorithm.MD5


class TestHasherEdgeCases:
    """Test edge cases."""

    def test_binary_file(self, tmp_path):
        """Test hashing binary file."""
        test_file = tmp_path / "binary.bin"
        test_file.write_bytes(bytes(range(256)))

        hasher = FileHasher()
        hash_val, error = hasher.compute_full_hash(test_file)

        assert hash_val is not None
        assert error is None

    def test_large_binary_file(self, tmp_path):
        """Test hashing larger binary file."""
        test_file = tmp_path / "large.bin"
        # 100KB of random-ish data
        test_file.write_bytes(bytes([i % 256 for i in range(100000)]))

        hasher = FileHasher()
        hash_val, error = hasher.compute_full_hash(test_file)

        assert hash_val is not None
        assert error is None

    def test_unicode_filename(self, tmp_path):
        """Test hashing file with unicode filename."""
        test_file = tmp_path / "файл_文件.txt"
        test_file.write_text("Unicode content")

        hasher = FileHasher()
        hash_val, error = hasher.compute_full_hash(test_file)

        assert hash_val is not None
        assert error is None

    def test_filename_with_spaces(self, tmp_path):
        """Test hashing file with spaces in name."""
        test_file = tmp_path / "file with spaces.txt"
        test_file.write_text("Content")

        hasher = FileHasher()
        hash_val, error = hasher.compute_full_hash(test_file)

        assert hash_val is not None
        assert error is None
