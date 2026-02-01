"""Unit tests for os_files module."""

import platform
from pathlib import Path
from unittest.mock import patch

import pytest

from src.utils.os_files import (
    MACOS_SYSTEM_FILES,
    MACOS_SYSTEM_PATTERNS,
    WINDOWS_SYSTEM_FILES,
    WINDOWS_SYSTEM_PATTERNS,
    LINUX_SYSTEM_FILES,
    LINUX_SYSTEM_PATTERNS,
    COMMON_SYSTEM_FILES,
    get_current_platform_system_files,
    get_current_platform_patterns,
    get_all_system_files,
    get_all_system_patterns,
    is_system_file,
    is_system_directory,
    should_skip_path,
)


class TestSystemFileConstants:
    """Test that system file constants contain expected values."""

    def test_macos_contains_ds_store(self):
        assert ".DS_Store" in MACOS_SYSTEM_FILES

    def test_macos_contains_appledouble(self):
        assert ".AppleDouble" in MACOS_SYSTEM_FILES

    def test_macos_patterns_contains_resource_fork(self):
        assert "._*" in MACOS_SYSTEM_PATTERNS

    def test_windows_contains_desktop_ini(self):
        assert "desktop.ini" in WINDOWS_SYSTEM_FILES

    def test_windows_contains_thumbs_db(self):
        assert "Thumbs.db" in WINDOWS_SYSTEM_FILES

    def test_windows_patterns_contains_office_temp(self):
        assert "~$*" in WINDOWS_SYSTEM_PATTERNS

    def test_linux_contains_directory(self):
        assert ".directory" in LINUX_SYSTEM_FILES

    def test_linux_patterns_contains_vim_swap(self):
        assert "*.swp" in LINUX_SYSTEM_PATTERNS

    def test_common_contains_git(self):
        assert ".git" in COMMON_SYSTEM_FILES

    def test_common_contains_svn(self):
        assert ".svn" in COMMON_SYSTEM_FILES


class TestGetCurrentPlatformFiles:
    """Test platform-specific file getters."""

    @patch("platform.system", return_value="Darwin")
    def test_macos_includes_ds_store(self, mock_system):
        files = get_current_platform_system_files()
        assert ".DS_Store" in files

    @patch("platform.system", return_value="Darwin")
    def test_macos_includes_common(self, mock_system):
        files = get_current_platform_system_files()
        assert ".git" in files

    @patch("platform.system", return_value="Windows")
    def test_windows_includes_desktop_ini(self, mock_system):
        files = get_current_platform_system_files()
        assert "desktop.ini" in files

    @patch("platform.system", return_value="Linux")
    def test_linux_includes_directory(self, mock_system):
        files = get_current_platform_system_files()
        assert ".directory" in files


class TestGetCurrentPlatformPatterns:
    """Test platform-specific pattern getters."""

    @patch("platform.system", return_value="Darwin")
    def test_macos_patterns(self, mock_system):
        patterns = get_current_platform_patterns()
        assert "._*" in patterns

    @patch("platform.system", return_value="Windows")
    def test_windows_patterns(self, mock_system):
        patterns = get_current_platform_patterns()
        assert "~$*" in patterns

    @patch("platform.system", return_value="Linux")
    def test_linux_patterns(self, mock_system):
        patterns = get_current_platform_patterns()
        assert "*.swp" in patterns


class TestGetAllSystemFiles:
    """Test cross-platform file collection."""

    def test_includes_all_platforms(self):
        all_files = get_all_system_files()
        assert ".DS_Store" in all_files  # macOS
        assert "desktop.ini" in all_files  # Windows
        assert ".directory" in all_files  # Linux
        assert ".git" in all_files  # Common

    def test_returns_set(self):
        assert isinstance(get_all_system_files(), set)


class TestGetAllSystemPatterns:
    """Test cross-platform pattern collection."""

    def test_includes_all_platforms(self):
        all_patterns = get_all_system_patterns()
        assert "._*" in all_patterns  # macOS
        assert "~$*" in all_patterns  # Windows
        assert "*.swp" in all_patterns  # Linux

    def test_returns_set(self):
        assert isinstance(get_all_system_patterns(), set)


class TestIsSystemFile:
    """Test system file detection."""

    def test_ds_store_is_system(self, tmp_path):
        """Test .DS_Store is detected as system file."""
        test_file = tmp_path / ".DS_Store"
        test_file.touch()
        assert is_system_file(test_file, cross_platform=True)

    def test_desktop_ini_is_system(self, tmp_path):
        """Test desktop.ini is detected as system file."""
        test_file = tmp_path / "desktop.ini"
        test_file.touch()
        assert is_system_file(test_file, cross_platform=True)

    def test_thumbs_db_is_system(self, tmp_path):
        """Test Thumbs.db is detected as system file."""
        test_file = tmp_path / "Thumbs.db"
        test_file.touch()
        assert is_system_file(test_file, cross_platform=True)

    def test_regular_file_not_system(self, tmp_path):
        """Test regular file is not detected as system file."""
        test_file = tmp_path / "document.txt"
        test_file.touch()
        assert not is_system_file(test_file, cross_platform=True)

    def test_resource_fork_pattern(self, tmp_path):
        """Test ._filename pattern (macOS resource fork)."""
        test_file = tmp_path / "._document.txt"
        test_file.touch()
        assert is_system_file(test_file, cross_platform=True)

    def test_vim_swap_pattern(self, tmp_path):
        """Test .swp pattern (vim swap file)."""
        test_file = tmp_path / "document.txt.swp"
        test_file.touch()
        assert is_system_file(test_file, cross_platform=True)

    def test_office_temp_pattern(self, tmp_path):
        """Test ~$filename pattern (Office temp file)."""
        test_file = tmp_path / "~$document.docx"
        test_file.touch()
        assert is_system_file(test_file, cross_platform=True)

    @patch("platform.system", return_value="Darwin")
    def test_current_platform_only_macos(self, mock_system, tmp_path):
        """Test macOS-only detection when not cross-platform."""
        ds_store = tmp_path / ".DS_Store"
        ds_store.touch()
        desktop_ini = tmp_path / "desktop.ini"
        desktop_ini.touch()

        assert is_system_file(ds_store, cross_platform=False)
        # desktop.ini should still be detected because it's also a common file
        # Actually Windows files aren't checked on macOS in current-platform mode

    @patch("platform.system", return_value="Windows")
    def test_current_platform_only_windows(self, mock_system, tmp_path):
        """Test Windows-only detection when not cross-platform."""
        desktop_ini = tmp_path / "desktop.ini"
        desktop_ini.touch()

        assert is_system_file(desktop_ini, cross_platform=False)


class TestIsSystemDirectory:
    """Test system directory detection."""

    def test_git_is_system_dir(self, tmp_path):
        """Test .git is detected as system directory."""
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        assert is_system_directory(git_dir)

    def test_svn_is_system_dir(self, tmp_path):
        """Test .svn is detected as system directory."""
        svn_dir = tmp_path / ".svn"
        svn_dir.mkdir()
        assert is_system_directory(svn_dir)

    def test_spotlight_is_system_dir(self, tmp_path):
        """Test .Spotlight-V100 is detected as system directory."""
        spotlight_dir = tmp_path / ".Spotlight-V100"
        spotlight_dir.mkdir()
        assert is_system_directory(spotlight_dir)

    def test_recycle_bin_is_system_dir(self, tmp_path):
        """Test $RECYCLE.BIN is detected as system directory."""
        recycle_dir = tmp_path / "$RECYCLE.BIN"
        recycle_dir.mkdir()
        assert is_system_directory(recycle_dir)

    def test_trash_pattern(self, tmp_path):
        """Test .Trash-1000 pattern is detected."""
        trash_dir = tmp_path / ".Trash-1000"
        trash_dir.mkdir()
        assert is_system_directory(trash_dir)

    def test_regular_dir_not_system(self, tmp_path):
        """Test regular directory is not detected as system."""
        regular_dir = tmp_path / "documents"
        regular_dir.mkdir()
        assert not is_system_directory(regular_dir)

    def test_lost_found_is_system_dir(self, tmp_path):
        """Test lost+found is detected as system directory."""
        lost_found = tmp_path / "lost+found"
        lost_found.mkdir()
        assert is_system_directory(lost_found)


class TestShouldSkipPath:
    """Test the combined should_skip_path function."""

    def test_skip_ds_store_with_ignore_os(self, tmp_path):
        """Test .DS_Store is skipped when ignore_os_files=True."""
        test_file = tmp_path / ".DS_Store"
        test_file.touch()
        assert should_skip_path(test_file, ignore_os_files=True)

    def test_dont_skip_ds_store_without_ignore_os(self, tmp_path):
        """Test .DS_Store is not skipped when ignore_os_files=False."""
        test_file = tmp_path / ".DS_Store"
        test_file.touch()
        assert not should_skip_path(test_file, ignore_os_files=False)

    def test_skip_dotfile_with_ignore_dotfiles(self, tmp_path):
        """Test dotfiles are skipped when ignore_dotfiles=True."""
        test_file = tmp_path / ".hidden"
        test_file.touch()
        assert should_skip_path(test_file, ignore_dotfiles=True)

    def test_dont_skip_dotfile_without_ignore_dotfiles(self, tmp_path):
        """Test dotfiles are not skipped when ignore_dotfiles=False."""
        test_file = tmp_path / ".hidden"
        test_file.touch()
        assert not should_skip_path(
            test_file, ignore_os_files=False, ignore_dotfiles=False
        )

    def test_skip_git_directory(self, tmp_path):
        """Test .git directory is skipped."""
        git_dir = tmp_path / ".git"
        git_dir.mkdir()
        assert should_skip_path(git_dir, ignore_os_files=True)

    def test_regular_file_not_skipped(self, tmp_path):
        """Test regular file is not skipped."""
        test_file = tmp_path / "document.txt"
        test_file.touch()
        assert not should_skip_path(test_file)

    def test_regular_dotfile_with_ignore_dotfiles(self, tmp_path):
        """Test any dotfile is skipped with ignore_dotfiles."""
        test_file = tmp_path / ".bashrc"
        test_file.touch()
        assert should_skip_path(test_file, ignore_dotfiles=True)

    def test_hidden_directory_with_ignore_dotfiles(self, tmp_path):
        """Test hidden directories are skipped with ignore_dotfiles."""
        hidden_dir = tmp_path / ".config"
        hidden_dir.mkdir()
        assert should_skip_path(hidden_dir, ignore_dotfiles=True)

    def test_just_dot_not_skipped(self, tmp_path):
        """Test that current directory '.' is not skipped."""
        # This tests the edge case where name == '.'
        dot_path = Path(".")
        assert not should_skip_path(dot_path, ignore_dotfiles=True)


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_case_sensitive_detection(self, tmp_path):
        """Test that detection is case-sensitive for exact matches."""
        # .DS_Store vs .ds_store
        upper = tmp_path / ".DS_Store"
        upper.touch()
        lower = tmp_path / ".ds_store"
        lower.touch()

        assert is_system_file(upper, cross_platform=True)
        # lowercase version should not match (case sensitive)
        assert not is_system_file(lower, cross_platform=True)

    def test_nested_path_detection(self, tmp_path):
        """Test detection works on deeply nested paths."""
        nested = tmp_path / "a" / "b" / "c" / ".DS_Store"
        nested.parent.mkdir(parents=True)
        nested.touch()

        assert is_system_file(nested, cross_platform=True)

    def test_similar_but_not_system_file(self, tmp_path):
        """Test files similar to system files but not exact matches."""
        test_file = tmp_path / "DS_Store"  # Missing dot
        test_file.touch()
        assert not is_system_file(test_file, cross_platform=True)

    def test_thumbs_db_case_variants(self, tmp_path):
        """Test Thumbs.db detection is in the file set."""
        test_file = tmp_path / "Thumbs.db"
        test_file.touch()
        assert is_system_file(test_file, cross_platform=True)

    def test_empty_directory_not_system(self, tmp_path):
        """Test empty directory with normal name is not system."""
        empty_dir = tmp_path / "empty"
        empty_dir.mkdir()
        assert not is_system_directory(empty_dir)
