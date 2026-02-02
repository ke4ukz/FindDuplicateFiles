# Duplicate File Finder

![Tests](https://github.com/ke4ukz/FindDuplicateFiles/actions/workflows/tests.yml/badge.svg)

A cross-platform application for finding and managing duplicate files. Features a native GUI built with wxPython and intelligent duplicate detection using multi-stage filtering for performance.

## Features

- **Smart Duplicate Detection**
  - Exact duplicates (identical content via checksum)
  - Similar names (files with revision suffixes like `_v2`, `(1)`, `copy`)
  - Same name, different content (potential version conflicts)
  - Archive duplicates (ZIP/TAR files with identical contents but different checksums)

- **Performance Optimized**
  - Multi-stage filtering: size → partial hash (4KB) → full hash
  - Large files (>100MB) get light checking with optional full verification
  - Parallel hashing using thread pools
  - Uses xxhash for fast non-cryptographic hashing (~10GB/s)

- **Filtering Options**
  - Automatically ignores OS system files (.DS_Store, Thumbs.db, desktop.ini)
  - Filter by file attributes (hidden, system)
  - Custom glob patterns for inclusion/exclusion
  - Predefined filters for binary executables, archives, etc.

- **Safe Deletion**
  - Moves files to system trash by default (recoverable)
  - Optional permanent deletion
  - Batch operations with progress reporting

- **Library Scan Mode** (Persistent Cross-Drive Detection)
  - Store file metadata in SQLite database across sessions
  - Find duplicates across drives that aren't connected simultaneously
  - Volumes identified by UUID/GUID (works across mount point changes)
  - User-friendly aliases for volumes (e.g., "Work Backup", "Photos Drive")
  - Visual indicators for files on offline drives
  - Prompts to connect drives during deletion with retry/skip options

- **Cross-Platform**
  - Windows, macOS, and Linux
  - Native look and feel using OS widgets

## Installation

### Prerequisites

- Python 3.10 or higher

### Setup

```bash
# Clone the repository
git clone <repository-url>
cd FindDuplicateFiles

# Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install the package and dependencies
pip install -e .

# For development (includes pytest, mypy, ruff):
pip install -e ".[dev]"
```

## Usage

### GUI Application

```bash
# Launch the GUI
dupfinder

# Or run as a module
python -m src.main
```

### Command Line (for testing)

```bash
# Quick CLI scan (development/testing)
python -m src.main --cli /path/to/scan

# Verbose output
python -m src.main --cli -v /path/to/scan
```

## Project Structure

```
FindDuplicateFiles/
├── src/
│   ├── main.py                 # Entry point
│   ├── core/                   # Scanning and comparison engine
│   │   ├── scanner.py          # Directory traversal
│   │   ├── hasher.py           # File hashing (partial/full)
│   │   ├── comparator.py       # Duplicate detection algorithms
│   │   ├── archive_handler.py  # ZIP/TAR content comparison
│   │   ├── file_operations.py  # Safe file deletion
│   │   └── database.py         # SQLite storage for Library mode
│   ├── models/                 # Data structures
│   │   ├── file_info.py        # File metadata
│   │   ├── duplicate_group.py  # Duplicate grouping
│   │   ├── scan_result.py      # Aggregated results
│   │   ├── scan_error.py       # Error tracking
│   │   ├── workflow_state.py   # Phase state machine
│   │   └── volume.py           # Volume and VolumeFile models
│   ├── gui/                    # wxPython interface
│   │   ├── app.py              # Application class
│   │   ├── main_frame.py       # Main window
│   │   ├── panels/             # Phase-specific panels
│   │   ├── dialogs/            # Settings, preview, offline drive dialogs
│   │   └── controllers/        # MVP presenters
│   ├── utils/                  # Utilities
│   │   ├── os_files.py         # OS system file patterns
│   │   ├── name_parser.py      # Revision suffix detection
│   │   ├── glob_matcher.py     # Glob pattern matching
│   │   └── volume_id.py        # Cross-platform volume identification
│   └── config/
│       └── settings.py         # User preferences
├── tests/                      # Test suite
├── pyproject.toml              # Project metadata and dependencies
└── README.md
```

## How It Works

### Detection Pipeline

1. **Scan**: Traverse directories, collect file metadata, apply filters
2. **Size Grouping**: Files with unique sizes can't be duplicates (eliminated early)
3. **Partial Hash**: Compute hash of first 4KB for quick filtering
4. **Full Hash**: Only computed for files that match on size AND partial hash
5. **Categorize**: Group duplicates by type (exact, similar name, etc.)

### Workflow Phases

1. **Folder Selection** - Choose directories to scan, configure options
2. **Scanning** - Directory traversal with progress
3. **Analyzing** - Hash computation and duplicate detection
4. **Review** - Review each category of duplicates, select files to keep/delete
5. **Summary** - Final review before deletion
6. **Deletion** - Move selected files to trash

## Testing

Run the test suite:

```bash
# Run all tests
python -m pytest tests/ -v

# Run with coverage
python -m pytest tests/ --cov=src --cov-report=term-missing

# Run specific test module
python -m pytest tests/test_hasher.py -v
```

**Test coverage:** 226 tests covering core modules (hasher, comparator, name_parser, os_files, glob_matcher).

## Development Status

This project is under active development. Current status:

- [x] Core scanning engine
- [x] Hash computation (partial/full)
- [x] Duplicate detection algorithms
- [x] Archive content comparison
- [x] File deletion operations
- [x] Workflow state machine
- [x] Unit tests for core modules
- [x] GUI panels (folder selection, progress, review, summary, complete)
- [x] Scan controller with background threading
- [x] Settings dialog
- [x] File preview dialog
- [x] Skipped files dialog
- [x] Library Scan mode (persistent cross-drive detection)
- [x] Volume identification (macOS, Windows, Linux)
- [x] Offline drive handling with user prompts
- [ ] Integration tests

## Dependencies

- **wxPython** - Cross-platform native GUI
- **xxhash** - Fast hashing algorithm
- **send2trash** - Cross-platform trash/recycle bin support

## License

MIT License
