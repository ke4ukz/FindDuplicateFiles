"""SQLite-based persistent storage for file metadata and hashes.

This module provides the FileDatabase class for storing and retrieving
file information across sessions, enabling cross-drive duplicate detection
even when drives are not simultaneously connected.
"""

import os
import platform
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from ..models.volume import Volume, VolumeFile


# Database schema version for migrations
DB_VERSION = 1

# SQL schema definitions
SCHEMA_SQL = """
-- Volumes table: tracks unique storage volumes/drives
CREATE TABLE IF NOT EXISTS volumes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id TEXT NOT NULL UNIQUE,
    volume_label TEXT,
    alias TEXT,
    total_size_bytes INTEGER,
    filesystem_type TEXT,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    last_mount_point TEXT
);

-- Files table: persistent file metadata
CREATE TABLE IF NOT EXISTS files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    volume_id TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    filename TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    modified_time TEXT NOT NULL,
    is_archive INTEGER DEFAULT 0,
    partial_hash TEXT,
    full_hash TEXT,
    archive_content_hash TEXT,
    first_scanned_at TEXT NOT NULL,
    last_verified_at TEXT NOT NULL,
    hash_algorithm TEXT,
    UNIQUE(volume_id, relative_path),
    FOREIGN KEY (volume_id) REFERENCES volumes(volume_id) ON DELETE CASCADE
);

-- Indexes for efficient duplicate detection
CREATE INDEX IF NOT EXISTS idx_files_size ON files(size_bytes);
CREATE INDEX IF NOT EXISTS idx_files_partial_hash ON files(partial_hash) WHERE partial_hash IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_files_full_hash ON files(full_hash) WHERE full_hash IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_files_archive_hash ON files(archive_content_hash) WHERE archive_content_hash IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_files_volume ON files(volume_id);
CREATE INDEX IF NOT EXISTS idx_files_filename ON files(filename);

-- Metadata table for schema version tracking
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class FileDatabase:
    """SQLite-based persistent storage for file metadata and hashes.

    Thread-safe with connection-per-thread pattern for GUI applications.

    Attributes:
        db_path: Path to the SQLite database file
    """

    def __init__(self, db_path: Optional[Path] = None):
        """Initialize database connection.

        Args:
            db_path: Path to SQLite database. Uses default config location if None.
        """
        self.db_path = db_path or self._default_db_path()
        self._local = threading.local()
        self._ensure_directory()
        self._ensure_schema()

    @staticmethod
    def _default_db_path() -> Path:
        """Get platform-appropriate database location.

        Returns:
            Path to the database file
        """
        system = platform.system()

        if system == "Darwin":  # macOS
            base = Path.home() / "Library/Application Support/DuplicateFinder"
        elif system == "Windows":
            appdata = os.environ.get("APPDATA", Path.home() / "AppData/Roaming")
            base = Path(appdata) / "DuplicateFinder"
        else:  # Linux and other Unix-like
            xdg_config = os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")
            base = Path(xdg_config) / "duplicate-finder"

        return base / "file_database.db"

    def _ensure_directory(self) -> None:
        """Ensure the database directory exists."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _get_connection(self) -> sqlite3.Connection:
        """Get thread-local database connection.

        Returns:
            SQLite connection for the current thread
        """
        if not hasattr(self._local, "connection") or self._local.connection is None:
            self._local.connection = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                timeout=30.0,
            )
            self._local.connection.row_factory = sqlite3.Row
            # Enable foreign keys
            self._local.connection.execute("PRAGMA foreign_keys = ON")
            # Use WAL mode for better concurrency
            self._local.connection.execute("PRAGMA journal_mode = WAL")
        return self._local.connection

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """Context manager for database transactions.

        Yields:
            Database connection with automatic commit/rollback
        """
        conn = self._get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def _ensure_schema(self) -> None:
        """Create database schema if it doesn't exist."""
        with self._transaction() as conn:
            conn.executescript(SCHEMA_SQL)

            # Check/set schema version
            cursor = conn.execute(
                "SELECT value FROM meta WHERE key = 'schema_version'"
            )
            row = cursor.fetchone()

            if row is None:
                conn.execute(
                    "INSERT INTO meta (key, value) VALUES ('schema_version', ?)",
                    (str(DB_VERSION),),
                )
            else:
                stored_version = int(row["value"])
                if stored_version < DB_VERSION:
                    self._migrate_schema(conn, stored_version, DB_VERSION)

    def _migrate_schema(
        self, conn: sqlite3.Connection, from_version: int, to_version: int
    ) -> None:
        """Migrate database schema between versions.

        Args:
            conn: Database connection
            from_version: Current schema version
            to_version: Target schema version
        """
        # Add migration logic here as schema evolves
        # For now, just update the version
        conn.execute(
            "UPDATE meta SET value = ? WHERE key = 'schema_version'",
            (str(to_version),),
        )

    def close(self) -> None:
        """Close the database connection for the current thread."""
        if hasattr(self._local, "connection") and self._local.connection is not None:
            self._local.connection.close()
            self._local.connection = None

    # === Volume Operations ===

    def upsert_volume(self, volume: Volume) -> None:
        """Insert or update a volume record.

        Args:
            volume: Volume to insert or update
        """
        with self._transaction() as conn:
            conn.execute(
                """
                INSERT INTO volumes (
                    volume_id, volume_label, alias, total_size_bytes,
                    filesystem_type, first_seen_at, last_seen_at, last_mount_point
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(volume_id) DO UPDATE SET
                    volume_label = excluded.volume_label,
                    alias = COALESCE(volumes.alias, excluded.alias),
                    total_size_bytes = excluded.total_size_bytes,
                    filesystem_type = excluded.filesystem_type,
                    last_seen_at = excluded.last_seen_at,
                    last_mount_point = excluded.last_mount_point
                """,
                (
                    volume.volume_id,
                    volume.volume_label,
                    volume.alias,
                    volume.total_size_bytes,
                    volume.filesystem_type,
                    volume.first_seen_at.isoformat(),
                    volume.last_seen_at.isoformat(),
                    str(volume.last_mount_point) if volume.last_mount_point else None,
                ),
            )

    def get_volume(self, volume_id: str) -> Optional[Volume]:
        """Get volume by ID.

        Args:
            volume_id: Volume's unique identifier

        Returns:
            Volume if found, None otherwise
        """
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT * FROM volumes WHERE volume_id = ?",
            (volume_id,),
        )
        row = cursor.fetchone()

        if row is None:
            return None

        return self._row_to_volume(row)

    def get_all_volumes(self) -> list[Volume]:
        """Get all known volumes.

        Returns:
            List of all volumes in the database
        """
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT * FROM volumes ORDER BY last_seen_at DESC"
        )

        return [self._row_to_volume(row) for row in cursor.fetchall()]

    def update_volume_alias(self, volume_id: str, alias: Optional[str]) -> None:
        """Set user-friendly alias for a volume.

        Args:
            volume_id: Volume's unique identifier
            alias: User-friendly name (or None to clear)
        """
        with self._transaction() as conn:
            conn.execute(
                "UPDATE volumes SET alias = ? WHERE volume_id = ?",
                (alias, volume_id),
            )

    def delete_volume(self, volume_id: str) -> None:
        """Delete a volume and all its files.

        Args:
            volume_id: Volume's unique identifier
        """
        with self._transaction() as conn:
            # Files are deleted via CASCADE
            conn.execute(
                "DELETE FROM volumes WHERE volume_id = ?",
                (volume_id,),
            )

    def _row_to_volume(self, row: sqlite3.Row) -> Volume:
        """Convert database row to Volume.

        Args:
            row: Database row

        Returns:
            Volume instance
        """
        return Volume(
            volume_id=row["volume_id"],
            volume_label=row["volume_label"],
            alias=row["alias"],
            total_size_bytes=row["total_size_bytes"],
            filesystem_type=row["filesystem_type"],
            first_seen_at=datetime.fromisoformat(row["first_seen_at"]),
            last_seen_at=datetime.fromisoformat(row["last_seen_at"]),
            last_mount_point=Path(row["last_mount_point"])
            if row["last_mount_point"]
            else None,
        )

    # === File Operations ===

    def upsert_file(self, file: VolumeFile) -> None:
        """Insert or update a file record.

        Args:
            file: VolumeFile to insert or update
        """
        now = datetime.now().isoformat()

        with self._transaction() as conn:
            conn.execute(
                """
                INSERT INTO files (
                    volume_id, relative_path, filename, size_bytes,
                    modified_time, is_archive, partial_hash, full_hash,
                    archive_content_hash, first_scanned_at, last_verified_at,
                    hash_algorithm
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(volume_id, relative_path) DO UPDATE SET
                    filename = excluded.filename,
                    size_bytes = excluded.size_bytes,
                    modified_time = excluded.modified_time,
                    is_archive = excluded.is_archive,
                    partial_hash = COALESCE(excluded.partial_hash, files.partial_hash),
                    full_hash = COALESCE(excluded.full_hash, files.full_hash),
                    archive_content_hash = COALESCE(excluded.archive_content_hash, files.archive_content_hash),
                    last_verified_at = excluded.last_verified_at,
                    hash_algorithm = COALESCE(excluded.hash_algorithm, files.hash_algorithm)
                """,
                (
                    file.volume_id,
                    file.relative_path,
                    file.filename,
                    file.size,
                    file.modified_time.isoformat(),
                    1 if file.is_archive else 0,
                    file.partial_hash,
                    file.full_hash,
                    file.archive_content_hash,
                    now,
                    now,
                    None,  # hash_algorithm - could be added to VolumeFile
                ),
            )

    def upsert_files_batch(self, files: list[VolumeFile]) -> None:
        """Batch insert/update files for efficiency.

        Args:
            files: List of VolumeFiles to insert or update
        """
        if not files:
            return

        now = datetime.now().isoformat()

        with self._transaction() as conn:
            conn.executemany(
                """
                INSERT INTO files (
                    volume_id, relative_path, filename, size_bytes,
                    modified_time, is_archive, partial_hash, full_hash,
                    archive_content_hash, first_scanned_at, last_verified_at,
                    hash_algorithm
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(volume_id, relative_path) DO UPDATE SET
                    filename = excluded.filename,
                    size_bytes = excluded.size_bytes,
                    modified_time = excluded.modified_time,
                    is_archive = excluded.is_archive,
                    partial_hash = COALESCE(excluded.partial_hash, files.partial_hash),
                    full_hash = COALESCE(excluded.full_hash, files.full_hash),
                    archive_content_hash = COALESCE(excluded.archive_content_hash, files.archive_content_hash),
                    last_verified_at = excluded.last_verified_at,
                    hash_algorithm = COALESCE(excluded.hash_algorithm, files.hash_algorithm)
                """,
                [
                    (
                        f.volume_id,
                        f.relative_path,
                        f.filename,
                        f.size,
                        f.modified_time.isoformat(),
                        1 if f.is_archive else 0,
                        f.partial_hash,
                        f.full_hash,
                        f.archive_content_hash,
                        now,
                        now,
                        None,
                    )
                    for f in files
                ],
            )

    def get_file(self, volume_id: str, relative_path: str) -> Optional[VolumeFile]:
        """Get a specific file by volume and path.

        Args:
            volume_id: Volume's unique identifier
            relative_path: Path relative to volume mount point

        Returns:
            VolumeFile if found, None otherwise
        """
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT * FROM files WHERE volume_id = ? AND relative_path = ?",
            (volume_id, relative_path),
        )
        row = cursor.fetchone()

        if row is None:
            return None

        return self._row_to_volume_file(row)

    def get_files_by_volume(
        self,
        volume_id: str,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> list[VolumeFile]:
        """Get all files on a specific volume.

        Args:
            volume_id: Volume's unique identifier
            limit: Maximum number of files to return (None for all)
            offset: Number of files to skip

        Returns:
            List of VolumeFiles on the volume
        """
        conn = self._get_connection()

        query = "SELECT * FROM files WHERE volume_id = ? ORDER BY relative_path"
        params: list = [volume_id]

        if limit is not None:
            query += " LIMIT ? OFFSET ?"
            params.extend([limit, offset])

        cursor = conn.execute(query, params)
        return [self._row_to_volume_file(row) for row in cursor.fetchall()]

    def get_file_count_by_volume(self, volume_id: str) -> int:
        """Get count of files on a volume.

        Args:
            volume_id: Volume's unique identifier

        Returns:
            Number of files on the volume
        """
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT COUNT(*) as count FROM files WHERE volume_id = ?",
            (volume_id,),
        )
        row = cursor.fetchone()
        return row["count"] if row else 0

    def get_files_by_size(self, size_bytes: int) -> list[VolumeFile]:
        """Get all files matching a specific size.

        Args:
            size_bytes: File size in bytes

        Returns:
            List of VolumeFiles with matching size
        """
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT * FROM files WHERE size_bytes = ?",
            (size_bytes,),
        )
        return [self._row_to_volume_file(row) for row in cursor.fetchall()]

    def get_files_by_partial_hash(self, partial_hash: str) -> list[VolumeFile]:
        """Get files with matching partial hash.

        Args:
            partial_hash: Partial hash value

        Returns:
            List of VolumeFiles with matching partial hash
        """
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT * FROM files WHERE partial_hash = ?",
            (partial_hash,),
        )
        return [self._row_to_volume_file(row) for row in cursor.fetchall()]

    def get_files_by_full_hash(self, full_hash: str) -> list[VolumeFile]:
        """Get files with matching full hash.

        Args:
            full_hash: Full hash value

        Returns:
            List of VolumeFiles with matching full hash
        """
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT * FROM files WHERE full_hash = ?",
            (full_hash,),
        )
        return [self._row_to_volume_file(row) for row in cursor.fetchall()]

    def get_files_by_archive_hash(self, archive_hash: str) -> list[VolumeFile]:
        """Get files with matching archive content hash.

        Args:
            archive_hash: Archive content hash value

        Returns:
            List of VolumeFiles with matching archive hash
        """
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT * FROM files WHERE archive_content_hash = ?",
            (archive_hash,),
        )
        return [self._row_to_volume_file(row) for row in cursor.fetchall()]

    def update_file_hashes(
        self,
        volume_id: str,
        relative_path: str,
        partial_hash: Optional[str] = None,
        full_hash: Optional[str] = None,
        archive_hash: Optional[str] = None,
        hash_algorithm: Optional[str] = None,
    ) -> None:
        """Update hash values for a file.

        Args:
            volume_id: Volume's unique identifier
            relative_path: Path relative to volume mount point
            partial_hash: Partial hash value (or None to keep existing)
            full_hash: Full hash value (or None to keep existing)
            archive_hash: Archive content hash (or None to keep existing)
            hash_algorithm: Algorithm used for hashing
        """
        with self._transaction() as conn:
            # Build dynamic update query
            updates = []
            params = []

            if partial_hash is not None:
                updates.append("partial_hash = ?")
                params.append(partial_hash)
            if full_hash is not None:
                updates.append("full_hash = ?")
                params.append(full_hash)
            if archive_hash is not None:
                updates.append("archive_content_hash = ?")
                params.append(archive_hash)
            if hash_algorithm is not None:
                updates.append("hash_algorithm = ?")
                params.append(hash_algorithm)

            if not updates:
                return

            updates.append("last_verified_at = ?")
            params.append(datetime.now().isoformat())

            params.extend([volume_id, relative_path])

            conn.execute(
                f"""
                UPDATE files SET {', '.join(updates)}
                WHERE volume_id = ? AND relative_path = ?
                """,
                params,
            )

    def mark_file_verified(self, volume_id: str, relative_path: str) -> None:
        """Update last_verified_at timestamp.

        Args:
            volume_id: Volume's unique identifier
            relative_path: Path relative to volume mount point
        """
        with self._transaction() as conn:
            conn.execute(
                """
                UPDATE files SET last_verified_at = ?
                WHERE volume_id = ? AND relative_path = ?
                """,
                (datetime.now().isoformat(), volume_id, relative_path),
            )

    def delete_file(self, volume_id: str, relative_path: str) -> None:
        """Remove a file record.

        Args:
            volume_id: Volume's unique identifier
            relative_path: Path relative to volume mount point
        """
        with self._transaction() as conn:
            conn.execute(
                "DELETE FROM files WHERE volume_id = ? AND relative_path = ?",
                (volume_id, relative_path),
            )

    def delete_stale_files(
        self,
        volume_id: str,
        older_than: datetime,
    ) -> int:
        """Remove file records not verified since given date.

        Args:
            volume_id: Volume's unique identifier
            older_than: Delete files verified before this date

        Returns:
            Number of files deleted
        """
        with self._transaction() as conn:
            cursor = conn.execute(
                """
                DELETE FROM files
                WHERE volume_id = ? AND last_verified_at < ?
                """,
                (volume_id, older_than.isoformat()),
            )
            return cursor.rowcount

    def _row_to_volume_file(self, row: sqlite3.Row) -> VolumeFile:
        """Convert database row to VolumeFile.

        Args:
            row: Database row

        Returns:
            VolumeFile instance
        """
        return VolumeFile(
            volume_id=row["volume_id"],
            relative_path=row["relative_path"],
            filename=row["filename"],
            size=row["size_bytes"],
            modified_time=datetime.fromisoformat(row["modified_time"]),
            partial_hash=row["partial_hash"],
            full_hash=row["full_hash"],
            archive_content_hash=row["archive_content_hash"],
            is_archive=bool(row["is_archive"]),
        )

    # === Query Operations for Duplicate Detection ===

    def find_potential_duplicates_by_size(
        self,
        include_volumes: Optional[list[str]] = None,
        exclude_volumes: Optional[list[str]] = None,
        min_size: int = 1,
    ) -> dict[int, list[VolumeFile]]:
        """Find files grouped by size that could be duplicates.

        Args:
            include_volumes: Only include files from these volumes (None = all)
            exclude_volumes: Exclude files from these volumes
            min_size: Minimum file size to consider

        Returns:
            Dict mapping size -> list of files with that size (where count >= 2)
        """
        conn = self._get_connection()

        # Build query based on filters
        query = """
            SELECT * FROM files
            WHERE size_bytes IN (
                SELECT size_bytes FROM files
                WHERE size_bytes >= ?
        """
        params: list = [min_size]

        if include_volumes:
            placeholders = ",".join("?" * len(include_volumes))
            query += f" AND volume_id IN ({placeholders})"
            params.extend(include_volumes)

        if exclude_volumes:
            placeholders = ",".join("?" * len(exclude_volumes))
            query += f" AND volume_id NOT IN ({placeholders})"
            params.extend(exclude_volumes)

        query += """
                GROUP BY size_bytes
                HAVING COUNT(*) >= 2
            )
        """

        # Add volume filters to outer query too
        if include_volumes:
            placeholders = ",".join("?" * len(include_volumes))
            query += f" AND volume_id IN ({placeholders})"
            params.extend(include_volumes)

        if exclude_volumes:
            placeholders = ",".join("?" * len(exclude_volumes))
            query += f" AND volume_id NOT IN ({placeholders})"
            params.extend(exclude_volumes)

        query += " ORDER BY size_bytes DESC"

        cursor = conn.execute(query, params)

        # Group results by size
        result: dict[int, list[VolumeFile]] = {}
        for row in cursor.fetchall():
            file = self._row_to_volume_file(row)
            if file.size not in result:
                result[file.size] = []
            result[file.size].append(file)

        return result

    def find_files_needing_hash(
        self,
        volume_id: Optional[str] = None,
        hash_type: str = "partial",
        limit: int = 1000,
    ) -> list[VolumeFile]:
        """Find files that don't have the specified hash computed.

        Args:
            volume_id: Limit to specific volume (None = all)
            hash_type: Type of hash to check ("partial", "full", "archive")
            limit: Maximum number of files to return

        Returns:
            List of VolumeFiles needing hash computation
        """
        conn = self._get_connection()

        hash_column = {
            "partial": "partial_hash",
            "full": "full_hash",
            "archive": "archive_content_hash",
        }.get(hash_type, "partial_hash")

        query = f"SELECT * FROM files WHERE {hash_column} IS NULL"
        params: list = []

        if volume_id:
            query += " AND volume_id = ?"
            params.append(volume_id)

        if hash_type == "archive":
            query += " AND is_archive = 1"

        query += " LIMIT ?"
        params.append(limit)

        cursor = conn.execute(query, params)
        return [self._row_to_volume_file(row) for row in cursor.fetchall()]

    # === Statistics ===

    def get_statistics(self) -> dict:
        """Get database statistics.

        Returns:
            Dict with volume count, file count, total size, etc.
        """
        conn = self._get_connection()

        stats = {}

        # Volume count
        cursor = conn.execute("SELECT COUNT(*) as count FROM volumes")
        stats["volume_count"] = cursor.fetchone()["count"]

        # File count
        cursor = conn.execute("SELECT COUNT(*) as count FROM files")
        stats["file_count"] = cursor.fetchone()["count"]

        # Total size
        cursor = conn.execute("SELECT SUM(size_bytes) as total FROM files")
        row = cursor.fetchone()
        stats["total_size"] = row["total"] if row["total"] else 0

        # Files with full hash
        cursor = conn.execute(
            "SELECT COUNT(*) as count FROM files WHERE full_hash IS NOT NULL"
        )
        stats["files_with_full_hash"] = cursor.fetchone()["count"]

        # Files with partial hash only
        cursor = conn.execute(
            """
            SELECT COUNT(*) as count FROM files
            WHERE partial_hash IS NOT NULL AND full_hash IS NULL
            """
        )
        stats["files_with_partial_hash_only"] = cursor.fetchone()["count"]

        return stats

    # === Maintenance ===

    def vacuum(self) -> None:
        """Compact the database file."""
        conn = self._get_connection()
        conn.execute("VACUUM")

    def clear_all_data(self) -> None:
        """Clear all data from the database.

        WARNING: This deletes all volumes and files!
        """
        with self._transaction() as conn:
            conn.execute("DELETE FROM files")
            conn.execute("DELETE FROM volumes")
