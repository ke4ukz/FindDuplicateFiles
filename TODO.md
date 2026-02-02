# TODO

## GUI Implementation

### Panels (Completed)
- [x] `folder_selection_panel.py` - Folder list with add/remove, drag-drop support, filter options UI
- [x] `scan_progress_panel.py` - Progress bar, file count, current file display, cancel button
- [x] `review_panel.py` - Split view with group list and detail pane, keep/delete checkboxes
- [x] `summary_panel.py` - Final review of all selections, total space to free
- [x] `complete_panel.py` - Completion screen with deletion summary

### Controllers (Completed)
- [x] `scan_controller.py` - Orchestrate scan workflow, handle threading, progress updates

### Dialogs (Completed)
- [x] `settings_dialog.py` - All filter and preference options
- [x] `file_preview_dialog.py` - Preview file contents before deletion
- [x] `skipped_files_dialog.py` - Show errors with retry option
- [x] `offline_drive_dialog.py` - Prompt to connect offline drives with retry/skip/cancel

### Widgets (Optional)
- [ ] `file_list_ctrl.py` - Custom list control for file display (using built-in wx.ListCtrl for now)
- [ ] `group_tree_ctrl.py` - Tree view for duplicate groups (using wx.ListCtrl for now)

## Library Scan Mode (Completed)

### Core Components
- [x] `volume_id.py` - Cross-platform volume identification (macOS/Windows/Linux)
- [x] `volume.py` - Volume and VolumeFile models
- [x] `database.py` - SQLite database for persistent file metadata

### GUI Integration
- [x] Quick Scan / Library Scan mode toggle in folder selection
- [x] Volume list with online/offline status indicators
- [x] Volume alias editing
- [x] Offline file indicators in review panel ([OFFLINE] prefix, gray text)
- [x] Offline drive dialog during deletion (retry/specify location/skip/cancel)

### Unit Tests
- [x] `test_volume.py` - Volume and VolumeFile model tests
- [x] `test_database.py` - FileDatabase SQLite manager tests
- [x] `test_volume_id.py` - VolumeIdentifier tests with mocking

## Core Enhancements

- [ ] Windows hidden/system file attribute detection (currently stubbed)
- [ ] Resumable/pausable hashing for large files
- [ ] Save/load scan results to file
- [ ] Incremental rescanning (detect changed files)

## Testing

### Completed (226 tests)
- [x] Unit tests for `hasher.py` (43 tests)
- [x] Unit tests for `comparator.py` (30 tests)
- [x] Unit tests for `name_parser.py` (59 tests)
- [x] Unit tests for `os_files.py` (51 tests)
- [x] Unit tests for `glob_matcher.py` (43 tests)
- [x] Test fixtures in `conftest.py` (duplicate files, archives, system files)

### Remaining
- [ ] Integration tests for full scan workflow
- [ ] Tests for `scanner.py`
- [ ] Tests for `archive_handler.py`
- [ ] Tests for `file_operations.py`
- [ ] GUI tests (if feasible)

## Documentation

- [ ] Add docstrings to all public methods
- [ ] Usage examples in README
- [ ] Screenshots of GUI

## Packaging

- [ ] App icon
- [ ] macOS .app bundle (py2app or briefcase)
- [ ] Windows installer (pyinstaller or briefcase)
- [ ] Linux package (.deb, .rpm, or AppImage)

## CI/CD

### Completed
- [x] GitHub Actions workflow for unit tests (9 jobs: 3 OS × 3 Python versions)

### Remaining
- [ ] Release workflow (trigger on version tags)
- [ ] Build macOS binary in CI
- [ ] Build Windows executable in CI
- [ ] Build Linux AppImage in CI
- [ ] Upload binaries as release assets
- [ ] Code signing (macOS notarization, Windows signing)

## Future Features

- [ ] Duplicate preview with diff view
- [ ] Hardlink/symlink creation instead of deletion
- [ ] Export report (CSV, JSON, HTML)
- [ ] Command-line interface with full functionality
- [ ] Localization/i18n support
