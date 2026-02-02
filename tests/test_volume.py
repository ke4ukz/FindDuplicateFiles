"""Tests for Volume and VolumeFile models."""

from datetime import datetime
from pathlib import Path

import pytest

from src.models.volume import Volume, VolumeFile, VolumeStatus


class TestVolume:
    """Tests for the Volume dataclass."""

    def test_volume_creation(self):
        """Test creating a Volume with required fields."""
        volume = Volume(
            volume_id="test-uuid-1234",
            first_seen_at=datetime(2024, 1, 1, 12, 0, 0),
            last_seen_at=datetime(2024, 1, 15, 12, 0, 0),
        )

        assert volume.volume_id == "test-uuid-1234"
        assert volume.first_seen_at == datetime(2024, 1, 1, 12, 0, 0)
        assert volume.last_seen_at == datetime(2024, 1, 15, 12, 0, 0)
        assert volume.volume_label is None
        assert volume.alias is None

    def test_volume_with_all_fields(self):
        """Test creating a Volume with all fields."""
        volume = Volume(
            volume_id="test-uuid-5678",
            volume_label="My Drive",
            alias="Work Backup",
            total_size_bytes=1000000000000,
            filesystem_type="APFS",
            first_seen_at=datetime(2024, 1, 1),
            last_seen_at=datetime(2024, 1, 15),
            last_mount_point=Path("/Volumes/My Drive"),
        )

        assert volume.volume_id == "test-uuid-5678"
        assert volume.volume_label == "My Drive"
        assert volume.alias == "Work Backup"
        assert volume.total_size_bytes == 1000000000000
        assert volume.filesystem_type == "APFS"
        assert volume.last_mount_point == Path("/Volumes/My Drive")

    def test_display_name_with_alias(self):
        """Test display_name returns alias when available."""
        volume = Volume(
            volume_id="test-uuid",
            volume_label="System Label",
            alias="My Custom Name",
            first_seen_at=datetime.now(),
            last_seen_at=datetime.now(),
        )

        assert volume.display_name == "My Custom Name"

    def test_display_name_with_label_no_alias(self):
        """Test display_name returns label when no alias."""
        volume = Volume(
            volume_id="test-uuid",
            volume_label="System Label",
            first_seen_at=datetime.now(),
            last_seen_at=datetime.now(),
        )

        assert volume.display_name == "System Label"

    def test_display_name_with_neither(self):
        """Test display_name returns truncated volume_id when no alias or label."""
        volume = Volume(
            volume_id="very-long-volume-uuid-1234567890",
            first_seen_at=datetime.now(),
            last_seen_at=datetime.now(),
        )

        # Should be truncated volume ID
        assert "very-lon" in volume.display_name

    def test_volume_runtime_state(self):
        """Test runtime state fields aren't stored but can be set."""
        volume = Volume(
            volume_id="test-uuid",
            first_seen_at=datetime.now(),
            last_seen_at=datetime.now(),
        )

        # Runtime state defaults
        assert volume.current_status == VolumeStatus.OFFLINE
        assert volume.current_mount_point is None

        # Can update runtime state
        volume.current_status = VolumeStatus.ONLINE
        volume.current_mount_point = Path("/Volumes/Test")

        assert volume.current_status == VolumeStatus.ONLINE
        assert volume.current_mount_point == Path("/Volumes/Test")


class TestVolumeFile:
    """Tests for the VolumeFile dataclass."""

    def test_volume_file_creation(self):
        """Test creating a VolumeFile with required fields."""
        vf = VolumeFile(
            volume_id="test-uuid",
            relative_path="Documents/file.txt",
            filename="file.txt",
            size=1024,
            modified_time=datetime(2024, 1, 15, 10, 30, 0),
        )

        assert vf.volume_id == "test-uuid"
        assert vf.relative_path == "Documents/file.txt"
        assert vf.filename == "file.txt"
        assert vf.size == 1024
        assert vf.modified_time == datetime(2024, 1, 15, 10, 30, 0)
        assert vf.partial_hash is None
        assert vf.full_hash is None
        assert vf.is_archive is False

    def test_volume_file_with_hashes(self):
        """Test creating a VolumeFile with hash values."""
        vf = VolumeFile(
            volume_id="test-uuid",
            relative_path="file.bin",
            filename="file.bin",
            size=4096,
            modified_time=datetime.now(),
            partial_hash="abc123",
            full_hash="def456789",
            archive_content_hash="ghi000",
            is_archive=True,
        )

        assert vf.partial_hash == "abc123"
        assert vf.full_hash == "def456789"
        assert vf.archive_content_hash == "ghi000"
        assert vf.is_archive is True

    def test_get_absolute_path(self):
        """Test resolving absolute path from mount point."""
        vf = VolumeFile(
            volume_id="test-uuid",
            relative_path="Documents/Projects/file.txt",
            filename="file.txt",
            size=100,
            modified_time=datetime.now(),
        )

        mount_point = Path("/Volumes/MyDrive")
        absolute = vf.get_absolute_path(mount_point)

        assert absolute == Path("/Volumes/MyDrive/Documents/Projects/file.txt")

    def test_get_absolute_path_root_file(self):
        """Test resolving absolute path for file at volume root."""
        vf = VolumeFile(
            volume_id="test-uuid",
            relative_path="readme.txt",
            filename="readme.txt",
            size=50,
            modified_time=datetime.now(),
        )

        mount_point = Path("/mnt/usb")
        absolute = vf.get_absolute_path(mount_point)

        assert absolute == Path("/mnt/usb/readme.txt")


class TestVolumeStatus:
    """Tests for the VolumeStatus enum."""

    def test_all_statuses_exist(self):
        """Test that all expected statuses are defined."""
        assert VolumeStatus.ONLINE
        assert VolumeStatus.OFFLINE
        assert VolumeStatus.RELOCATED
        assert VolumeStatus.INACCESSIBLE

    def test_statuses_are_distinct(self):
        """Test that statuses have distinct values."""
        statuses = [
            VolumeStatus.ONLINE,
            VolumeStatus.OFFLINE,
            VolumeStatus.RELOCATED,
            VolumeStatus.INACCESSIBLE,
        ]
        assert len(set(statuses)) == len(statuses)
