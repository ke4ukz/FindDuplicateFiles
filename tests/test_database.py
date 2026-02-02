"""Tests for FileDatabase SQLite manager."""

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from src.core.database import FileDatabase
from src.models.volume import Volume, VolumeFile


@pytest.fixture
def db(tmp_path):
    """Create a temporary database for testing."""
    db_path = tmp_path / "test_db.sqlite"
    database = FileDatabase(db_path)
    yield database
    database.close()


@pytest.fixture
def sample_volume():
    """Create a sample volume for testing."""
    return Volume(
        volume_id="vol-test-1234",
        volume_label="Test Drive",
        alias="My Test Drive",
        total_size_bytes=500000000000,
        filesystem_type="APFS",
        first_seen_at=datetime(2024, 1, 1, 12, 0, 0),
        last_seen_at=datetime(2024, 1, 15, 12, 0, 0),
        last_mount_point=Path("/Volumes/TestDrive"),
    )


@pytest.fixture
def sample_volume_file():
    """Create a sample volume file for testing."""
    return VolumeFile(
        volume_id="vol-test-1234",
        relative_path="Documents/test.txt",
        filename="test.txt",
        size=1024,
        modified_time=datetime(2024, 1, 10, 10, 30, 0),
        partial_hash="abc123",
        full_hash=None,
        is_archive=False,
    )


class TestFileDatabaseInit:
    """Tests for database initialization."""

    def test_creates_database_file(self, tmp_path):
        """Test that database file is created."""
        db_path = tmp_path / "new_db.sqlite"
        assert not db_path.exists()

        db = FileDatabase(db_path)
        db.close()

        assert db_path.exists()

    def test_creates_parent_directories(self, tmp_path):
        """Test that parent directories are created."""
        db_path = tmp_path / "nested" / "dir" / "db.sqlite"
        assert not db_path.parent.exists()

        db = FileDatabase(db_path)
        db.close()

        assert db_path.exists()

    def test_uses_default_path_when_none(self):
        """Test that default path is used when None provided."""
        db = FileDatabase(None)
        # Should not raise, just use default
        assert db.db_path is not None
        db.close()


class TestVolumeOperations:
    """Tests for volume CRUD operations."""

    def test_upsert_and_get_volume(self, db, sample_volume):
        """Test inserting and retrieving a volume."""
        db.upsert_volume(sample_volume)

        retrieved = db.get_volume(sample_volume.volume_id)

        assert retrieved is not None
        assert retrieved.volume_id == sample_volume.volume_id
        assert retrieved.volume_label == sample_volume.volume_label
        assert retrieved.alias == sample_volume.alias
        assert retrieved.total_size_bytes == sample_volume.total_size_bytes
        assert retrieved.filesystem_type == sample_volume.filesystem_type

    def test_get_nonexistent_volume(self, db):
        """Test getting a volume that doesn't exist."""
        result = db.get_volume("nonexistent-id")
        assert result is None

    def test_upsert_updates_existing_volume(self, db, sample_volume):
        """Test that upsert updates existing volume."""
        db.upsert_volume(sample_volume)

        # Update with new values
        updated = Volume(
            volume_id=sample_volume.volume_id,
            volume_label="Updated Label",
            total_size_bytes=600000000000,
            filesystem_type="exFAT",
            first_seen_at=sample_volume.first_seen_at,
            last_seen_at=datetime.now(),
            last_mount_point=Path("/Volumes/Updated"),
        )
        db.upsert_volume(updated)

        retrieved = db.get_volume(sample_volume.volume_id)

        assert retrieved.volume_label == "Updated Label"
        assert retrieved.total_size_bytes == 600000000000
        # Alias should be preserved from original
        assert retrieved.alias == sample_volume.alias

    def test_get_all_volumes(self, db):
        """Test retrieving all volumes."""
        volumes = [
            Volume(
                volume_id=f"vol-{i}",
                volume_label=f"Drive {i}",
                first_seen_at=datetime.now(),
                last_seen_at=datetime.now(),
            )
            for i in range(3)
        ]

        for v in volumes:
            db.upsert_volume(v)

        retrieved = db.get_all_volumes()

        assert len(retrieved) == 3
        ids = {v.volume_id for v in retrieved}
        assert ids == {"vol-0", "vol-1", "vol-2"}

    def test_update_volume_alias(self, db, sample_volume):
        """Test updating volume alias."""
        db.upsert_volume(sample_volume)

        db.update_volume_alias(sample_volume.volume_id, "New Alias Name")

        retrieved = db.get_volume(sample_volume.volume_id)
        assert retrieved.alias == "New Alias Name"

    def test_clear_volume_alias(self, db, sample_volume):
        """Test clearing volume alias."""
        db.upsert_volume(sample_volume)

        db.update_volume_alias(sample_volume.volume_id, None)

        retrieved = db.get_volume(sample_volume.volume_id)
        assert retrieved.alias is None

    def test_delete_volume(self, db, sample_volume):
        """Test deleting a volume."""
        db.upsert_volume(sample_volume)

        db.delete_volume(sample_volume.volume_id)

        assert db.get_volume(sample_volume.volume_id) is None


class TestFileOperations:
    """Tests for file CRUD operations."""

    def test_upsert_and_get_file(self, db, sample_volume, sample_volume_file):
        """Test inserting and retrieving a file."""
        db.upsert_volume(sample_volume)
        db.upsert_file(sample_volume_file)

        retrieved = db.get_file(
            sample_volume_file.volume_id,
            sample_volume_file.relative_path
        )

        assert retrieved is not None
        assert retrieved.volume_id == sample_volume_file.volume_id
        assert retrieved.relative_path == sample_volume_file.relative_path
        assert retrieved.filename == sample_volume_file.filename
        assert retrieved.size == sample_volume_file.size
        assert retrieved.partial_hash == sample_volume_file.partial_hash

    def test_get_nonexistent_file(self, db, sample_volume):
        """Test getting a file that doesn't exist."""
        db.upsert_volume(sample_volume)
        result = db.get_file(sample_volume.volume_id, "nonexistent/path.txt")
        assert result is None

    def test_upsert_files_batch(self, db, sample_volume):
        """Test batch inserting files."""
        db.upsert_volume(sample_volume)

        files = [
            VolumeFile(
                volume_id=sample_volume.volume_id,
                relative_path=f"file{i}.txt",
                filename=f"file{i}.txt",
                size=100 * i,
                modified_time=datetime.now(),
            )
            for i in range(100)
        ]

        db.upsert_files_batch(files)

        # Verify all files were inserted
        count = db.get_file_count_by_volume(sample_volume.volume_id)
        assert count == 100

    def test_get_files_by_volume(self, db, sample_volume):
        """Test getting all files for a volume."""
        db.upsert_volume(sample_volume)

        files = [
            VolumeFile(
                volume_id=sample_volume.volume_id,
                relative_path=f"dir{i}/file.txt",
                filename="file.txt",
                size=100,
                modified_time=datetime.now(),
            )
            for i in range(5)
        ]
        db.upsert_files_batch(files)

        retrieved = db.get_files_by_volume(sample_volume.volume_id)

        assert len(retrieved) == 5

    def test_get_files_by_volume_with_limit(self, db, sample_volume):
        """Test pagination with limit and offset."""
        db.upsert_volume(sample_volume)

        files = [
            VolumeFile(
                volume_id=sample_volume.volume_id,
                relative_path=f"file{i:03d}.txt",
                filename=f"file{i:03d}.txt",
                size=100,
                modified_time=datetime.now(),
            )
            for i in range(10)
        ]
        db.upsert_files_batch(files)

        # Get first 3
        first = db.get_files_by_volume(sample_volume.volume_id, limit=3)
        assert len(first) == 3

        # Get next 3
        second = db.get_files_by_volume(sample_volume.volume_id, limit=3, offset=3)
        assert len(second) == 3

        # No overlap
        first_paths = {f.relative_path for f in first}
        second_paths = {f.relative_path for f in second}
        assert first_paths.isdisjoint(second_paths)

    def test_get_files_by_size(self, db, sample_volume):
        """Test finding files by size."""
        db.upsert_volume(sample_volume)

        files = [
            VolumeFile(
                volume_id=sample_volume.volume_id,
                relative_path=f"file{i}.txt",
                filename=f"file{i}.txt",
                size=1000 if i < 3 else 2000,  # 3 files at 1000, 2 at 2000
                modified_time=datetime.now(),
            )
            for i in range(5)
        ]
        db.upsert_files_batch(files)

        matching = db.get_files_by_size(1000)
        assert len(matching) == 3

    def test_update_file_hashes(self, db, sample_volume, sample_volume_file):
        """Test updating file hash values."""
        db.upsert_volume(sample_volume)
        db.upsert_file(sample_volume_file)

        db.update_file_hashes(
            sample_volume_file.volume_id,
            sample_volume_file.relative_path,
            full_hash="full-hash-value-123",
        )

        retrieved = db.get_file(
            sample_volume_file.volume_id,
            sample_volume_file.relative_path
        )

        assert retrieved.partial_hash == sample_volume_file.partial_hash  # Preserved
        assert retrieved.full_hash == "full-hash-value-123"

    def test_delete_file(self, db, sample_volume, sample_volume_file):
        """Test deleting a file."""
        db.upsert_volume(sample_volume)
        db.upsert_file(sample_volume_file)

        db.delete_file(
            sample_volume_file.volume_id,
            sample_volume_file.relative_path
        )

        assert db.get_file(
            sample_volume_file.volume_id,
            sample_volume_file.relative_path
        ) is None

    def test_delete_stale_files(self, db, sample_volume):
        """Test deleting files not verified recently."""
        db.upsert_volume(sample_volume)

        # Insert a file
        vf = VolumeFile(
            volume_id=sample_volume.volume_id,
            relative_path="old_file.txt",
            filename="old_file.txt",
            size=100,
            modified_time=datetime.now(),
        )
        db.upsert_file(vf)

        # Delete files older than yesterday (should delete nothing since just inserted)
        deleted = db.delete_stale_files(
            sample_volume.volume_id,
            older_than=datetime.now() - timedelta(days=1)
        )
        assert deleted == 0

        # Delete files verified before tomorrow (should delete the file)
        deleted = db.delete_stale_files(
            sample_volume.volume_id,
            older_than=datetime.now() + timedelta(days=1)
        )
        assert deleted == 1


class TestDuplicateDetection:
    """Tests for duplicate detection queries."""

    def test_find_potential_duplicates_by_size(self, db, sample_volume):
        """Test finding potential duplicates by file size."""
        db.upsert_volume(sample_volume)

        # Create files: 2 at 1000 bytes, 2 at 2000 bytes, 1 at 3000 bytes
        files = [
            VolumeFile(
                volume_id=sample_volume.volume_id,
                relative_path=f"file{i}.txt",
                filename=f"file{i}.txt",
                size=1000 if i < 2 else (2000 if i < 4 else 3000),
                modified_time=datetime.now(),
            )
            for i in range(5)
        ]
        db.upsert_files_batch(files)

        duplicates = db.find_potential_duplicates_by_size()

        # Should find groups at 1000 and 2000 (2+ files), not 3000 (only 1)
        assert 1000 in duplicates
        assert 2000 in duplicates
        assert 3000 not in duplicates
        assert len(duplicates[1000]) == 2
        assert len(duplicates[2000]) == 2

    def test_find_potential_duplicates_with_volume_filter(self, db):
        """Test filtering duplicates by volume."""
        vol1 = Volume(
            volume_id="vol-1",
            first_seen_at=datetime.now(),
            last_seen_at=datetime.now(),
        )
        vol2 = Volume(
            volume_id="vol-2",
            first_seen_at=datetime.now(),
            last_seen_at=datetime.now(),
        )
        db.upsert_volume(vol1)
        db.upsert_volume(vol2)

        # Same size files on different volumes
        files = [
            VolumeFile(
                volume_id="vol-1",
                relative_path="file1.txt",
                filename="file1.txt",
                size=1000,
                modified_time=datetime.now(),
            ),
            VolumeFile(
                volume_id="vol-2",
                relative_path="file2.txt",
                filename="file2.txt",
                size=1000,
                modified_time=datetime.now(),
            ),
        ]
        db.upsert_files_batch(files)

        # Filter to only vol-1
        duplicates = db.find_potential_duplicates_by_size(include_volumes=["vol-1"])

        # Should find no duplicates (only one file on vol-1)
        assert len(duplicates) == 0

    def test_find_files_needing_hash(self, db, sample_volume):
        """Test finding files without hashes."""
        db.upsert_volume(sample_volume)

        files = [
            VolumeFile(
                volume_id=sample_volume.volume_id,
                relative_path=f"file{i}.txt",
                filename=f"file{i}.txt",
                size=100,
                modified_time=datetime.now(),
                partial_hash="hash" if i < 3 else None,  # 3 with hash, 2 without
            )
            for i in range(5)
        ]
        db.upsert_files_batch(files)

        needing_hash = db.find_files_needing_hash(hash_type="partial")

        assert len(needing_hash) == 2


class TestHashQueries:
    """Tests for hash-based queries."""

    def test_get_files_by_partial_hash(self, db, sample_volume):
        """Test finding files by partial hash."""
        db.upsert_volume(sample_volume)

        files = [
            VolumeFile(
                volume_id=sample_volume.volume_id,
                relative_path=f"file{i}.txt",
                filename=f"file{i}.txt",
                size=100,
                modified_time=datetime.now(),
                partial_hash="matching-hash" if i < 2 else "different-hash",
            )
            for i in range(4)
        ]
        db.upsert_files_batch(files)

        matching = db.get_files_by_partial_hash("matching-hash")

        assert len(matching) == 2

    def test_get_files_by_full_hash(self, db, sample_volume):
        """Test finding files by full hash."""
        db.upsert_volume(sample_volume)

        files = [
            VolumeFile(
                volume_id=sample_volume.volume_id,
                relative_path=f"file{i}.txt",
                filename=f"file{i}.txt",
                size=100,
                modified_time=datetime.now(),
                full_hash="exact-match" if i == 0 else None,
            )
            for i in range(3)
        ]
        db.upsert_files_batch(files)

        matching = db.get_files_by_full_hash("exact-match")

        assert len(matching) == 1
        assert matching[0].relative_path == "file0.txt"

    def test_get_files_by_archive_hash(self, db, sample_volume):
        """Test finding archives by content hash."""
        db.upsert_volume(sample_volume)

        files = [
            VolumeFile(
                volume_id=sample_volume.volume_id,
                relative_path=f"archive{i}.zip",
                filename=f"archive{i}.zip",
                size=5000,
                modified_time=datetime.now(),
                is_archive=True,
                archive_content_hash="same-content" if i < 2 else "other",
            )
            for i in range(3)
        ]
        db.upsert_files_batch(files)

        matching = db.get_files_by_archive_hash("same-content")

        assert len(matching) == 2


class TestStatistics:
    """Tests for database statistics."""

    def test_get_statistics(self, db, sample_volume):
        """Test getting database statistics."""
        db.upsert_volume(sample_volume)

        files = [
            VolumeFile(
                volume_id=sample_volume.volume_id,
                relative_path=f"file{i}.txt",
                filename=f"file{i}.txt",
                size=1000,
                modified_time=datetime.now(),
                partial_hash="hash" if i < 3 else None,
                full_hash="full" if i < 1 else None,
            )
            for i in range(5)
        ]
        db.upsert_files_batch(files)

        stats = db.get_statistics()

        assert stats["volume_count"] == 1
        assert stats["file_count"] == 5
        assert stats["total_size"] == 5000
        assert stats["files_with_full_hash"] == 1
        assert stats["files_with_partial_hash_only"] == 2  # Has partial but not full


class TestMaintenance:
    """Tests for database maintenance operations."""

    def test_vacuum(self, db, sample_volume):
        """Test vacuum operation."""
        db.upsert_volume(sample_volume)
        # Should not raise
        db.vacuum()

    def test_clear_all_data(self, db, sample_volume, sample_volume_file):
        """Test clearing all data."""
        db.upsert_volume(sample_volume)
        db.upsert_file(sample_volume_file)

        db.clear_all_data()

        assert len(db.get_all_volumes()) == 0
        stats = db.get_statistics()
        assert stats["file_count"] == 0


class TestCascadeDelete:
    """Tests for cascade delete behavior."""

    def test_volume_delete_cascades_to_files(self, db, sample_volume, sample_volume_file):
        """Test that deleting a volume also deletes its files."""
        db.upsert_volume(sample_volume)
        db.upsert_file(sample_volume_file)

        # Verify file exists
        assert db.get_file(
            sample_volume_file.volume_id,
            sample_volume_file.relative_path
        ) is not None

        # Delete volume
        db.delete_volume(sample_volume.volume_id)

        # File should be gone too
        assert db.get_file(
            sample_volume_file.volume_id,
            sample_volume_file.relative_path
        ) is None
