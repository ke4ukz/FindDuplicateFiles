# TODO

## GUI Implementation

### Panels
- [ ] `folder_selection_panel.py` - Folder list with add/remove, drag-drop support, filter options UI
- [ ] `scan_progress_panel.py` - Progress bar, file count, current file display, cancel button
- [ ] `review_panel.py` - Split view with group list and detail pane, keep/delete checkboxes
- [ ] `summary_panel.py` - Final review of all selections, total space to free

### Dialogs
- [ ] `settings_dialog.py` - All filter and preference options
- [ ] `file_preview_dialog.py` - Preview file contents before deletion
- [ ] `skipped_files_dialog.py` - Show errors with retry option

### Controllers
- [ ] `scan_controller.py` - Orchestrate scan workflow, handle threading, progress updates

### Widgets
- [ ] `file_list_ctrl.py` - Custom list control for file display
- [ ] `group_tree_ctrl.py` - Tree view for duplicate groups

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

## Future Features

- [ ] Duplicate preview with diff view
- [ ] Hardlink/symlink creation instead of deletion
- [ ] Export report (CSV, JSON, HTML)
- [ ] Command-line interface with full functionality
- [ ] Localization/i18n support
