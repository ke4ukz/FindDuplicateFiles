"""Pytest configuration and shared fixtures for testing."""

import tarfile
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from src.models.file_info import FileInfo


# ============================================================================
# Basic File Fixtures
# ============================================================================

@pytest.fixture
def sample_text_content():
    """Sample text content for test files."""
    return "This is sample content for testing duplicate detection."


@pytest.fixture
def create_test_file(tmp_path):
    """Factory fixture to create test files with specific content."""
    def _create(name: str, content: str = "default content", subdir: str = None) -> Path:
        if subdir:
            directory = tmp_path / subdir
            directory.mkdir(parents=True, exist_ok=True)
            file_path = directory / name
        else:
            file_path = tmp_path / name
        file_path.write_text(content)
        return file_path
    return _create


@pytest.fixture
def create_binary_file(tmp_path):
    """Factory fixture to create binary test files."""
    def _create(name: str, content: bytes = b"\x00\x01\x02\x03", subdir: str = None) -> Path:
        if subdir:
            directory = tmp_path / subdir
            directory.mkdir(parents=True, exist_ok=True)
            file_path = directory / name
        else:
            file_path = tmp_path / name
        file_path.write_bytes(content)
        return file_path
    return _create


# ============================================================================
# Duplicate File Fixtures
# ============================================================================

@pytest.fixture
def exact_duplicates(tmp_path):
    """Create a set of exact duplicate files in different locations."""
    content = "This is the exact same content in all files"

    dir1 = tmp_path / "folder1"
    dir2 = tmp_path / "folder2"
    dir3 = tmp_path / "folder3"
    dir1.mkdir()
    dir2.mkdir()
    dir3.mkdir()

    files = []
    for i, directory in enumerate([dir1, dir2, dir3], 1):
        file_path = directory / f"duplicate{i}.txt"
        file_path.write_text(content)
        files.append(file_path)

    return {
        "files": files,
        "content": content,
        "root": tmp_path,
    }


@pytest.fixture
def similar_name_files(tmp_path):
    """Create files with similar names (revision suffixes)."""
    base_content = "Original content"

    files = [
        (tmp_path / "document.txt", base_content),
        (tmp_path / "document (1).txt", base_content + " v1"),
        (tmp_path / "document (2).txt", base_content + " v2"),
        (tmp_path / "document copy.txt", base_content + " copy"),
        (tmp_path / "document_v2.txt", base_content + " version 2"),
        (tmp_path / "document_backup.txt", base_content + " backup"),
    ]

    created = []
    for path, content in files:
        path.write_text(content)
        created.append(path)

    return {
        "files": created,
        "base_name": "document",
        "root": tmp_path,
    }


@pytest.fixture
def same_name_different_content(tmp_path):
    """Create files with same name but different content in different dirs."""
    dir1 = tmp_path / "project_a"
    dir2 = tmp_path / "project_b"
    dir3 = tmp_path / "project_c"

    for d in [dir1, dir2, dir3]:
        d.mkdir()

    file1 = dir1 / "config.json"
    file2 = dir2 / "config.json"
    file3 = dir3 / "config.json"

    file1.write_text('{"version": 1, "setting": "a"}')
    file2.write_text('{"version": 2, "setting": "b"}')
    file3.write_text('{"version": 3, "setting": "c"}')

    return {
        "files": [file1, file2, file3],
        "name": "config.json",
        "root": tmp_path,
    }


# ============================================================================
# Archive Fixtures
# ============================================================================

@pytest.fixture
def duplicate_zip_files(tmp_path):
    """Create ZIP files with identical contents."""
    content = {"file1.txt": "Content of file 1", "file2.txt": "Content of file 2"}

    zip1 = tmp_path / "archive1.zip"
    zip2 = tmp_path / "archive2.zip"

    for zip_path in [zip1, zip2]:
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for name, text in content.items():
                zf.writestr(name, text)

    return {
        "files": [zip1, zip2],
        "content": content,
        "root": tmp_path,
    }


@pytest.fixture
def different_zip_files(tmp_path):
    """Create ZIP files with different contents."""
    zip1 = tmp_path / "archive1.zip"
    zip2 = tmp_path / "archive2.zip"

    with zipfile.ZipFile(zip1, 'w') as zf:
        zf.writestr("file.txt", "Content A")

    with zipfile.ZipFile(zip2, 'w') as zf:
        zf.writestr("file.txt", "Content B")

    return {
        "files": [zip1, zip2],
        "root": tmp_path,
    }


@pytest.fixture
def duplicate_tar_files(tmp_path):
    """Create TAR files with identical contents."""
    content_file = tmp_path / "content.txt"
    content_file.write_text("Content for tar archive")

    tar1 = tmp_path / "archive1.tar.gz"
    tar2 = tmp_path / "archive2.tar.gz"

    for tar_path in [tar1, tar2]:
        with tarfile.open(tar_path, "w:gz") as tf:
            tf.add(content_file, arcname="content.txt")

    return {
        "files": [tar1, tar2],
        "root": tmp_path,
    }


# ============================================================================
# System File Fixtures
# ============================================================================

@pytest.fixture
def directory_with_system_files(tmp_path):
    """Create a directory structure with OS system files."""
    # Regular files
    (tmp_path / "document.txt").write_text("Document content")
    (tmp_path / "image.jpg").write_bytes(b"\xff\xd8\xff\xe0")  # JPEG magic bytes

    # macOS system files
    (tmp_path / ".DS_Store").write_bytes(b"\x00\x00\x00\x01")
    (tmp_path / "._document.txt").write_bytes(b"\x00\x05\x16\x07")

    # Windows system files
    (tmp_path / "desktop.ini").write_text("[.ShellClassInfo]")
    (tmp_path / "Thumbs.db").write_bytes(b"\xd0\xcf\x11\xe0")

    # Hidden files
    (tmp_path / ".hidden").write_text("Hidden file")
    (tmp_path / ".config").mkdir()
    (tmp_path / ".config" / "settings.json").write_text("{}")

    # System directories
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("[core]")

    return tmp_path


# ============================================================================
# FileInfo Fixtures
# ============================================================================

@pytest.fixture
def make_file_info():
    """Factory fixture to create FileInfo objects."""
    def _make(
        path: Path,
        size: int = None,
        modified_time: datetime = None,
        is_archive: bool = False,
    ) -> FileInfo:
        if size is None:
            try:
                size = path.stat().st_size
            except (FileNotFoundError, OSError):
                size = 0

        return FileInfo(
            path=path,
            size=size,
            modified_time=modified_time or datetime.now(),
            is_archive=is_archive,
        )
    return _make


@pytest.fixture
def file_info_list(tmp_path, make_file_info):
    """Create a list of FileInfo objects from test files."""
    files = []
    for i in range(5):
        path = tmp_path / f"file{i}.txt"
        path.write_text(f"Content {i}")
        files.append(make_file_info(path))
    return files


# ============================================================================
# Large File Fixtures
# ============================================================================

@pytest.fixture
def large_file(tmp_path):
    """Create a file larger than 4KB (partial hash size)."""
    path = tmp_path / "large_file.bin"
    # 10KB of data
    path.write_bytes(bytes([i % 256 for i in range(10240)]))
    return path


@pytest.fixture
def very_large_file_path(tmp_path):
    """Return path for a hypothetical very large file (doesn't create it)."""
    # Don't actually create a 100MB+ file in tests
    return tmp_path / "very_large.bin"


# ============================================================================
# Mixed Content Fixtures
# ============================================================================

@pytest.fixture
def mixed_test_directory(tmp_path):
    """Create a comprehensive test directory with various file types."""
    # Text files with duplicates
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "readme.md").write_text("# Project\nDescription here")
    (tmp_path / "docs" / "readme_v2.md").write_text("# Project\nDescription here")
    (tmp_path / "docs" / "readme copy.md").write_text("# Project\nUpdated description")

    # Code files
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('hello')")
    (tmp_path / "src" / "utils.py").write_text("def helper(): pass")

    # Config files in different locations
    (tmp_path / "config.json").write_text('{"env": "dev"}')
    (tmp_path / "backup").mkdir()
    (tmp_path / "backup" / "config.json").write_text('{"env": "prod"}')

    # Archives
    zip_path = tmp_path / "archive.zip"
    with zipfile.ZipFile(zip_path, 'w') as zf:
        zf.writestr("data.txt", "archived data")

    # System files
    (tmp_path / ".DS_Store").write_bytes(b"\x00\x00\x00\x01")
    (tmp_path / ".git").mkdir()

    # Hidden config
    (tmp_path / ".env").write_text("SECRET=value")

    return tmp_path


# ============================================================================
# Time-based Fixtures
# ============================================================================

@pytest.fixture
def files_with_different_times(tmp_path, make_file_info):
    """Create files with different modification times."""
    now = datetime.now()

    files = []
    times = [
        now - timedelta(days=30),   # Oldest
        now - timedelta(days=7),    # Week old
        now - timedelta(hours=1),   # Hour old
        now,                        # Newest
    ]

    for i, mod_time in enumerate(times):
        path = tmp_path / f"file_{i}.txt"
        path.write_text(f"Content {i}")
        files.append(make_file_info(path, modified_time=mod_time))

    return files


# ============================================================================
# Cleanup Fixtures
# ============================================================================

@pytest.fixture(autouse=True)
def cleanup_singleton_parser():
    """Reset the singleton name parser between tests."""
    from src.utils import name_parser
    name_parser._default_parser = None
    yield
    name_parser._default_parser = None
