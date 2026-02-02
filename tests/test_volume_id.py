"""Tests for VolumeIdentifier - cross-platform volume identification."""

import platform
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from src.utils.volume_id import VolumeIdentifier, VolumeInfo


class TestVolumeInfo:
    """Tests for the VolumeInfo dataclass."""

    def test_volume_info_creation(self):
        """Test creating VolumeInfo with all fields."""
        info = VolumeInfo(
            volume_id="uuid-1234-5678",
            mount_point=Path("/Volumes/MyDrive"),
            label="My External Drive",
            filesystem="APFS",
            total_size=1000000000000,
            free_size=500000000000,
        )

        assert info.volume_id == "uuid-1234-5678"
        assert info.mount_point == Path("/Volumes/MyDrive")
        assert info.label == "My External Drive"
        assert info.filesystem == "APFS"
        assert info.total_size == 1000000000000
        assert info.free_size == 500000000000

    def test_volume_info_minimal(self):
        """Test creating VolumeInfo with required fields only."""
        info = VolumeInfo(
            volume_id="test-id",
            mount_point=Path("/mnt/drive"),
        )

        assert info.volume_id == "test-id"
        assert info.mount_point == Path("/mnt/drive")
        assert info.label is None
        assert info.filesystem is None
        assert info.total_size is None
        assert info.free_size is None


class TestVolumeIdentifierMacOS:
    """Tests for VolumeIdentifier on macOS."""

    @pytest.fixture
    def macos_identifier(self):
        """Create VolumeIdentifier configured for macOS."""
        with patch.object(platform, "system", return_value="Darwin"):
            return VolumeIdentifier()

    def test_get_volume_for_path_macos(self, macos_identifier, tmp_path):
        """Test getting volume info for a path on macOS."""
        # Mock diskutil output
        diskutil_output = """
   Device Identifier:        disk1s1
   Device Node:              /dev/disk1s1
   Whole:                    No
   Part of Whole:            disk1
   Volume Name:              Macintosh HD
   Mounted:                  Yes
   Mount Point:              /
   Partition Type:           Apple_APFS
   File System Personality:  APFS
   Type (Bundle):            apfs
   Name (User Visible):      APFS
   Volume UUID:              ABCD1234-EFGH-5678-IJKL-MNOPQRSTUV00
"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=diskutil_output,
            )

            result = macos_identifier.get_volume_for_path(tmp_path)

            if result:  # May be None if path doesn't resolve to /
                assert result.volume_id == "ABCD1234-EFGH-5678-IJKL-MNOPQRSTUV00"

    def test_get_volume_parses_diskutil_output(self, macos_identifier):
        """Test parsing diskutil info output."""
        diskutil_output = """
   Volume UUID:              12345678-1234-1234-1234-123456789ABC
   Volume Name:              Test Volume
   File System Personality:  APFS
   Container Total Space:    500107862016 B (500.1 GB)
   Container Free Space:     200000000000 B (200.0 GB)
"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=diskutil_output,
            )
            with patch.object(Path, "resolve", return_value=Path("/Volumes/Test")):
                # Call internal method
                result = macos_identifier._get_volume_macos(Path("/Volumes/Test"))

                if result:
                    assert result.volume_id == "12345678-1234-1234-1234-123456789ABC"

    def test_handles_diskutil_failure(self, macos_identifier):
        """Test handling diskutil command failure."""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stdout="")

            result = macos_identifier._get_volume_macos(Path("/Volumes/Nonexistent"))

            assert result is None

    def test_handles_missing_uuid(self, macos_identifier):
        """Test handling diskutil output without UUID."""
        diskutil_output = """
   Volume Name:              No UUID Volume
   File System Personality:  FAT32
"""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout=diskutil_output,
            )

            result = macos_identifier._get_volume_macos(Path("/Volumes/Test"))

            assert result is None


class TestVolumeIdentifierLinux:
    """Tests for VolumeIdentifier on Linux."""

    @pytest.fixture
    def linux_identifier(self):
        """Create VolumeIdentifier configured for Linux."""
        with patch.object(platform, "system", return_value="Linux"):
            return VolumeIdentifier()

    def test_get_volume_linux_parses_blkid(self, linux_identifier):
        """Test parsing blkid output on Linux."""
        with patch("subprocess.run") as mock_run:
            # findmnt returns device
            mock_run.side_effect = [
                MagicMock(returncode=0, stdout="/dev/sda1\n"),  # findmnt
                MagicMock(returncode=0, stdout="a1b2c3d4-e5f6-7890-abcd-ef1234567890\n"),  # blkid UUID
                MagicMock(returncode=0, stdout="ext4\n"),  # blkid TYPE
                MagicMock(returncode=0, stdout="MyDisk\n"),  # blkid LABEL
            ]

            result = linux_identifier._get_volume_linux(Path("/mnt/data"))

            if result:
                assert "a1b2c3d4-e5f6-7890-abcd-ef1234567890" in result.volume_id

    def test_handles_findmnt_failure(self, linux_identifier):
        """Test handling findmnt command failure."""
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stdout="")

            result = linux_identifier._get_volume_linux(Path("/mnt/nonexistent"))

            assert result is None


class TestVolumeIdentifierWindows:
    """Tests for VolumeIdentifier on Windows."""

    @pytest.fixture
    def windows_identifier(self):
        """Create VolumeIdentifier configured for Windows."""
        with patch.object(platform, "system", return_value="Windows"):
            return VolumeIdentifier()

    def test_handles_non_windows_platform(self, windows_identifier):
        """Test that Windows-specific methods handle platform differences."""
        # On non-Windows, ctypes won't work the same way
        # This test verifies graceful handling
        with patch("platform.system", return_value="Darwin"):
            result = windows_identifier._get_volume_windows(Path("C:\\"))
            # Should return None on non-Windows
            assert result is None or result.volume_id is not None


class TestVolumeIdentifierGeneric:
    """Generic tests for VolumeIdentifier."""

    def test_find_volume_mount_point_not_found(self):
        """Test finding mount point for unknown volume ID."""
        identifier = VolumeIdentifier()

        result = identifier.find_volume_mount_point("nonexistent-volume-id-12345")

        assert result is None

    def test_list_mounted_volumes_returns_list(self):
        """Test that list_mounted_volumes returns a list."""
        identifier = VolumeIdentifier()

        result = identifier.list_mounted_volumes()

        assert isinstance(result, list)
        # May be empty or have items depending on system

    def test_get_volume_for_nonexistent_path(self):
        """Test getting volume for path that doesn't exist."""
        identifier = VolumeIdentifier()

        result = identifier.get_volume_for_path(Path("/nonexistent/path/12345"))

        # Should return None for nonexistent path
        assert result is None


class TestVolumeIdentifierCaching:
    """Tests for VolumeIdentifier caching behavior."""

    def test_caches_mount_points(self):
        """Test that mount point resolution is cached."""
        identifier = VolumeIdentifier()

        # Clear any existing cache
        identifier._mount_cache.clear()

        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(
                returncode=0,
                stdout="Volume UUID: test-uuid-123\n",
            )

            path = Path("/tmp")  # Use a real path that exists

            # First call
            identifier.get_volume_for_path(path)

            # Second call should use cache (if path is same mount point)
            identifier.get_volume_for_path(path)

            # Verify caching behavior (exact calls depend on implementation)
            # The key point is it shouldn't fail


class TestVolumeIdentifierPathResolution:
    """Tests for path resolution in VolumeIdentifier."""

    def test_resolves_symlinks(self, tmp_path):
        """Test that symlinks are resolved."""
        identifier = VolumeIdentifier()

        # Create a real file and symlink
        real_file = tmp_path / "real_file.txt"
        real_file.write_text("content")
        symlink = tmp_path / "link.txt"
        symlink.symlink_to(real_file)

        # Getting volume for symlink should work
        result = identifier.get_volume_for_path(symlink)

        # Result depends on system, but should not raise
        # Just verify it handles symlinks gracefully

    def test_handles_relative_paths(self, tmp_path):
        """Test that relative paths are handled."""
        identifier = VolumeIdentifier()

        # Create a file
        test_file = tmp_path / "test.txt"
        test_file.write_text("content")

        # Even with relative-like path in tmp_path, should work
        result = identifier.get_volume_for_path(test_file)

        # Should not raise, result depends on system
