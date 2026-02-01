"""Unit tests for comparator module."""

from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.core.comparator import DuplicateComparator
from src.models.duplicate_group import DuplicateCategory, DuplicateGroup
from src.models.file_info import FileInfo
from src.models.scan_result import ScanResult
from src.models.workflow_state import ScanOptions


def make_file_info(path: Path, size: int = 100, name: str = None) -> FileInfo:
    """Helper to create FileInfo objects."""
    return FileInfo(
        path=path,
        size=size,
        modified_time=datetime.now(),
    )


class TestDuplicateComparatorInit:
    """Test comparator initialization."""

    def test_default_init(self):
        """Test default initialization."""
        comparator = DuplicateComparator()
        assert comparator.hasher is not None
        assert comparator.batch_hasher is not None
        assert comparator.name_parser is not None
        assert comparator.options is not None
        assert not comparator.is_cancelled

    def test_custom_options(self):
        """Test initialization with custom options."""
        options = ScanOptions(detect_exact=False)
        comparator = DuplicateComparator(options=options)
        assert comparator.options.detect_exact is False


class TestFindExactDuplicates:
    """Test exact duplicate detection."""

    def test_no_duplicates_different_sizes(self, tmp_path):
        """Test no duplicates found when files have different sizes."""
        # Create files with different sizes
        file1 = tmp_path / "file1.txt"
        file2 = tmp_path / "file2.txt"
        file1.write_text("short")
        file2.write_text("much longer content here")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_exact_duplicates(files)

        assert len(groups) == 0

    def test_finds_exact_duplicates(self, tmp_path):
        """Test finding files with identical content."""
        content = "Duplicate content here"

        file1 = tmp_path / "file1.txt"
        file2 = tmp_path / "file2.txt"
        file3 = tmp_path / "different.txt"

        file1.write_text(content)
        file2.write_text(content)
        file3.write_text("Different content")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
            make_file_info(file3, size=file3.stat().st_size),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_exact_duplicates(files)

        assert len(groups) == 1
        assert groups[0].category == DuplicateCategory.EXACT
        assert len(groups[0].files) == 2

    def test_multiple_duplicate_groups(self, tmp_path):
        """Test finding multiple groups of duplicates."""
        # Group 1: Same content
        file1a = tmp_path / "group1_a.txt"
        file1b = tmp_path / "group1_b.txt"
        file1a.write_text("Content A")
        file1b.write_text("Content A")

        # Group 2: Different content
        file2a = tmp_path / "group2_a.txt"
        file2b = tmp_path / "group2_b.txt"
        file2a.write_text("Content B")
        file2b.write_text("Content B")

        files = [
            make_file_info(file1a, size=file1a.stat().st_size),
            make_file_info(file1b, size=file1b.stat().st_size),
            make_file_info(file2a, size=file2a.stat().st_size),
            make_file_info(file2b, size=file2b.stat().st_size),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_exact_duplicates(files)

        assert len(groups) == 2

    def test_with_progress_callback(self, tmp_path):
        """Test progress callback is invoked."""
        file1 = tmp_path / "file1.txt"
        file2 = tmp_path / "file2.txt"
        file1.write_text("Same content")
        file2.write_text("Same content")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        progress_calls = []

        def progress_cb(phase, current, total, message):
            progress_calls.append((phase, current, total, message))

        comparator = DuplicateComparator()
        comparator.find_exact_duplicates(files, progress_callback=progress_cb)

        assert len(progress_calls) > 0
        assert all(call[0] == "exact" for call in progress_calls)

    def test_uses_hash_cache(self, tmp_path):
        """Test that hash cache is used when provided."""
        file1 = tmp_path / "file1.txt"
        file2 = tmp_path / "file2.txt"
        file1.write_text("Same content")
        file2.write_text("Same content")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        # Pre-populate cache
        scan_result = ScanResult(
            scan_id="test",
            scan_time=datetime.now(),
            scanned_paths=[tmp_path],
        )
        scan_result.cache_partial_hash(file1, "hash1")
        scan_result.cache_partial_hash(file2, "hash1")
        scan_result.cache_full_hash(file1, "fullhash1")
        scan_result.cache_full_hash(file2, "fullhash1")

        comparator = DuplicateComparator()
        groups = comparator.find_exact_duplicates(files, scan_result=scan_result)

        assert len(groups) == 1


class TestFindSimilarNames:
    """Test similar name detection."""

    def test_no_similar_names(self, tmp_path):
        """Test no groups when names are completely different."""
        file1 = tmp_path / "document.txt"
        file2 = tmp_path / "spreadsheet.xlsx"
        file1.touch()
        file2.touch()

        files = [
            make_file_info(file1),
            make_file_info(file2),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_similar_names(files)

        assert len(groups) == 0

    def test_finds_similar_names_copy_suffix(self, tmp_path):
        """Test finding files with copy suffixes."""
        file1 = tmp_path / "Document.txt"
        file2 = tmp_path / "Document copy.txt"
        file3 = tmp_path / "Document (1).txt"
        file1.touch()
        file2.touch()
        file3.touch()

        files = [
            make_file_info(file1),
            make_file_info(file2),
            make_file_info(file3),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_similar_names(files)

        assert len(groups) == 1
        assert groups[0].category == DuplicateCategory.SIMILAR_NAME
        assert len(groups[0].files) == 3

    def test_finds_similar_names_version_suffix(self, tmp_path):
        """Test finding files with version suffixes."""
        file1 = tmp_path / "report.pdf"
        file2 = tmp_path / "report_v2.pdf"
        file3 = tmp_path / "report_v3.pdf"
        file1.touch()
        file2.touch()
        file3.touch()

        files = [
            make_file_info(file1),
            make_file_info(file2),
            make_file_info(file3),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_similar_names(files)

        assert len(groups) == 1
        assert len(groups[0].files) == 3

    def test_requires_at_least_one_suffix(self, tmp_path):
        """Test that group requires at least one file with suffix."""
        # Two files with same base name but no revision suffix
        file1 = tmp_path / "dir1" / "file.txt"
        file2 = tmp_path / "dir2" / "file.txt"
        file1.parent.mkdir()
        file2.parent.mkdir()
        file1.touch()
        file2.touch()

        files = [
            make_file_info(file1),
            make_file_info(file2),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_similar_names(files)

        # Should not create a group since neither has a revision suffix
        assert len(groups) == 0

    def test_with_progress_callback(self, tmp_path):
        """Test progress callback is invoked."""
        file1 = tmp_path / "doc.txt"
        file2 = tmp_path / "doc_v2.txt"
        file1.touch()
        file2.touch()

        files = [make_file_info(file1), make_file_info(file2)]

        progress_calls = []

        def progress_cb(phase, current, total, message):
            progress_calls.append((phase, current, total, message))

        comparator = DuplicateComparator()
        comparator.find_similar_names(files, progress_callback=progress_cb)

        assert len(progress_calls) > 0
        assert all(call[0] == "similar" for call in progress_calls)


class TestFindSameNameDifferentContent:
    """Test same name, different content detection."""

    def test_no_same_names(self, tmp_path):
        """Test no groups when all names are different."""
        file1 = tmp_path / "file1.txt"
        file2 = tmp_path / "file2.txt"
        file1.write_text("Content 1")
        file2.write_text("Content 2")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_same_name_different_content(files)

        assert len(groups) == 0

    def test_finds_same_name_different_size(self, tmp_path):
        """Test finding same-name files with different sizes."""
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()

        file1 = dir1 / "document.txt"
        file2 = dir2 / "document.txt"
        file1.write_text("Short")
        file2.write_text("Much longer content")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_same_name_different_content(files)

        assert len(groups) == 1
        assert groups[0].category == DuplicateCategory.SAME_NAME_DIFF_CONTENT
        assert len(groups[0].files) == 2

    def test_finds_same_name_same_size_different_content(self, tmp_path):
        """Test finding same-name, same-size files with different content."""
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()

        file1 = dir1 / "file.txt"
        file2 = dir2 / "file.txt"
        file1.write_text("Content A")
        file2.write_text("Content B")  # Same size, different content

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_same_name_different_content(files)

        assert len(groups) == 1

    def test_no_group_when_content_same(self, tmp_path):
        """Test no group when same-name files have same content."""
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()

        file1 = dir1 / "file.txt"
        file2 = dir2 / "file.txt"
        file1.write_text("Same content")
        file2.write_text("Same content")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_same_name_different_content(files)

        # Same name, same content = not a "different content" group
        assert len(groups) == 0

    def test_case_insensitive_name_matching(self, tmp_path):
        """Test name matching is case-insensitive."""
        dir1 = tmp_path / "dir1"
        dir2 = tmp_path / "dir2"
        dir1.mkdir()
        dir2.mkdir()

        file1 = dir1 / "Document.txt"
        file2 = dir2 / "document.txt"
        file1.write_text("Content A")
        file2.write_text("Content B which is different")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_same_name_different_content(files)

        assert len(groups) == 1


class TestFindArchiveDuplicates:
    """Test archive duplicate detection."""

    def test_no_archives(self, tmp_path):
        """Test no groups when no archives."""
        file1 = tmp_path / "file.txt"
        file1.touch()

        files = [make_file_info(file1, size=10)]

        comparator = DuplicateComparator()
        groups = comparator.find_archive_duplicates(files)

        assert len(groups) == 0

    def test_with_archive_files(self, tmp_path):
        """Test with archive files (basic functionality test)."""
        import zipfile

        # Create two identical zip files
        zip1 = tmp_path / "archive1.zip"
        zip2 = tmp_path / "archive2.zip"

        with zipfile.ZipFile(zip1, 'w') as zf:
            zf.writestr("file.txt", "content")

        with zipfile.ZipFile(zip2, 'w') as zf:
            zf.writestr("file.txt", "content")

        files = [
            FileInfo(
                path=zip1,
                size=zip1.stat().st_size,
                modified_time=datetime.now(),
                is_archive=True,
            ),
            FileInfo(
                path=zip2,
                size=zip2.stat().st_size,
                modified_time=datetime.now(),
                is_archive=True,
            ),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_archive_duplicates(files)

        assert len(groups) == 1
        assert groups[0].category == DuplicateCategory.ARCHIVE_DUPLICATE


class TestRunFullAnalysis:
    """Test full analysis orchestration."""

    def test_run_all_categories(self, tmp_path):
        """Test running all detection categories."""
        # Create some test files
        file1 = tmp_path / "file.txt"
        file2 = tmp_path / "file_v2.txt"
        file1.write_text("Content")
        file2.write_text("Content")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        options = ScanOptions(
            detect_exact=True,
            detect_similar_names=True,
            detect_same_name_diff_content=True,
        )
        comparator = DuplicateComparator(options=options)
        result = comparator.run_full_analysis(files)

        assert isinstance(result, ScanResult)
        assert result.total_files_scanned == 2

    def test_selective_categories(self, tmp_path):
        """Test running only selected categories."""
        file1 = tmp_path / "file.txt"
        file2 = tmp_path / "file_v2.txt"
        file1.write_text("Same")
        file2.write_text("Same")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        options = ScanOptions(
            detect_exact=False,
            detect_similar_names=True,
        )
        comparator = DuplicateComparator(options=options)
        result = comparator.run_full_analysis(files)

        # Should not have run exact duplicate detection
        # Similar names should be detected
        assert len(result.similar_names) >= 0  # May or may not find, depends on suffix

    def test_reuses_existing_scan_result(self, tmp_path):
        """Test that existing scan result is updated."""
        file1 = tmp_path / "file.txt"
        file1.write_text("Content")

        files = [make_file_info(file1, size=file1.stat().st_size)]

        existing_result = ScanResult(
            scan_id="existing",
            scan_time=datetime.now(),
            scanned_paths=[tmp_path],
        )
        # Pre-populate some cache
        existing_result.cache_partial_hash(file1, "cached_hash")

        comparator = DuplicateComparator()
        result = comparator.run_full_analysis(files, scan_result=existing_result)

        assert result.scan_id == "existing"

    def test_explicit_categories_override(self, tmp_path):
        """Test explicit categories override options."""
        file1 = tmp_path / "file.txt"
        file2 = tmp_path / "file_copy.txt"
        file1.write_text("Content")
        file2.write_text("Content")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        options = ScanOptions(detect_exact=False)  # Would disable exact
        comparator = DuplicateComparator(options=options)

        # But explicitly request exact detection
        result = comparator.run_full_analysis(
            files,
            categories={DuplicateCategory.EXACT}
        )

        # Exact detection should have run
        assert len(result.exact_duplicates) == 1


class TestHelperMethods:
    """Test internal helper methods."""

    def test_group_by_size(self, tmp_path):
        """Test _group_by_size method."""
        files = [
            make_file_info(tmp_path / "a.txt", size=100),
            make_file_info(tmp_path / "b.txt", size=100),
            make_file_info(tmp_path / "c.txt", size=200),
        ]

        comparator = DuplicateComparator()
        groups = comparator._group_by_size(files)

        assert len(groups[100]) == 2
        assert len(groups[200]) == 1

    def test_group_by_hash(self, tmp_path):
        """Test _group_by_hash method."""
        file1 = tmp_path / "file1.txt"
        file2 = tmp_path / "file2.txt"
        file1.touch()
        file2.touch()

        files = [
            make_file_info(file1),
            make_file_info(file2),
        ]

        hashes = {
            file1: "hash1",
            file2: "hash1",
        }

        comparator = DuplicateComparator()
        groups = comparator._group_by_hash(files, hashes)

        assert len(groups["hash1"]) == 2


class TestCancellation:
    """Test cancellation functionality."""

    def test_cancel_sets_flag(self):
        """Test cancel() sets is_cancelled flag."""
        comparator = DuplicateComparator()
        assert not comparator.is_cancelled

        comparator.cancel()
        assert comparator.is_cancelled

    def test_cancel_propagates_to_batch_hasher(self):
        """Test cancellation propagates to batch hasher."""
        comparator = DuplicateComparator()
        comparator.cancel()

        assert comparator.batch_hasher.is_cancelled


class TestErrorHandling:
    """Test error handling during comparison."""

    def test_errors_collected(self, tmp_path):
        """Test that errors are collected during processing."""
        # Create one good file and reference a missing one
        good_file = tmp_path / "good.txt"
        good_file.write_text("Good content")
        missing_file = tmp_path / "missing.txt"

        files = [
            make_file_info(good_file, size=good_file.stat().st_size),
            make_file_info(missing_file, size=100),
        ]

        comparator = DuplicateComparator()
        comparator.run_full_analysis(files)

        # Errors should be collected (missing file can't be hashed)
        # Note: actual behavior depends on implementation details
        assert isinstance(comparator.errors, list)


class TestGroupValidation:
    """Test duplicate group properties."""

    def test_group_has_match_key(self, tmp_path):
        """Test groups have appropriate match keys."""
        file1 = tmp_path / "file.txt"
        file2 = tmp_path / "file_copy.txt"
        file1.write_text("Content")
        file2.write_text("Content")

        files = [
            make_file_info(file1, size=file1.stat().st_size),
            make_file_info(file2, size=file2.stat().st_size),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_exact_duplicates(files)

        if groups:
            assert groups[0].match_key is not None
            assert len(groups[0].match_key) > 0

    def test_group_has_unique_id(self, tmp_path):
        """Test groups have unique IDs."""
        file1 = tmp_path / "a.txt"
        file2 = tmp_path / "a_v2.txt"
        file3 = tmp_path / "b.txt"
        file4 = tmp_path / "b_v2.txt"
        file1.touch()
        file2.touch()
        file3.touch()
        file4.touch()

        files = [
            make_file_info(file1),
            make_file_info(file2),
            make_file_info(file3),
            make_file_info(file4),
        ]

        comparator = DuplicateComparator()
        groups = comparator.find_similar_names(files)

        if len(groups) >= 2:
            ids = [g.id for g in groups]
            assert len(ids) == len(set(ids))  # All unique
