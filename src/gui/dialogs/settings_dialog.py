"""Settings dialog for user preferences."""

import wx
from typing import Optional

from ...config.settings import UserSettings


class SettingsDialog(wx.Dialog):
    """
    Dialog for configuring application settings.

    Organized into tabs:
    - Scanning: Filter options, exclusion patterns
    - Detection: Which duplicate types to detect
    - Performance: Threading, hash settings
    - Deletion: Trash vs permanent, confirmations
    """

    def __init__(self, parent: wx.Window, settings: UserSettings):
        """
        Initialize the settings dialog.

        Args:
            parent: Parent window
            settings: Current user settings
        """
        super().__init__(
            parent,
            title="Settings",
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
            size=(550, 500),
        )

        self._settings = settings
        self._init_ui()
        self._load_settings()
        self.Centre()

    def _init_ui(self) -> None:
        """Create UI components."""
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Notebook for tabs
        self._notebook = wx.Notebook(self)

        # Create tabs
        self._create_scanning_tab()
        self._create_detection_tab()
        self._create_performance_tab()
        self._create_deletion_tab()

        main_sizer.Add(self._notebook, 1, wx.EXPAND | wx.ALL, 10)

        # Buttons
        btn_sizer = wx.StdDialogButtonSizer()

        ok_btn = wx.Button(self, wx.ID_OK, "Save")
        ok_btn.SetDefault()
        btn_sizer.AddButton(ok_btn)

        cancel_btn = wx.Button(self, wx.ID_CANCEL, "Cancel")
        btn_sizer.AddButton(cancel_btn)

        defaults_btn = wx.Button(self, wx.ID_DEFAULT, "Restore Defaults")
        defaults_btn.Bind(wx.EVT_BUTTON, self._on_restore_defaults)
        btn_sizer.Add(defaults_btn, 0, wx.LEFT, 10)

        btn_sizer.Realize()
        main_sizer.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 10)

        self.SetSizer(main_sizer)

        # Bind OK
        ok_btn.Bind(wx.EVT_BUTTON, self._on_ok)

    def _create_scanning_tab(self) -> None:
        """Create the Scanning options tab."""
        panel = wx.Panel(self._notebook)
        sizer = wx.BoxSizer(wx.VERTICAL)

        # File Discovery section
        discovery_box = wx.StaticBox(panel, label="File Discovery")
        discovery_sizer = wx.StaticBoxSizer(discovery_box, wx.VERTICAL)

        self._include_hidden = wx.CheckBox(panel, label="Include hidden files and folders")
        discovery_sizer.Add(self._include_hidden, 0, wx.ALL, 5)

        self._follow_symlinks = wx.CheckBox(panel, label="Follow symbolic links")
        discovery_sizer.Add(self._follow_symlinks, 0, wx.ALL, 5)

        sizer.Add(discovery_sizer, 0, wx.EXPAND | wx.ALL, 10)

        # OS Files section
        os_box = wx.StaticBox(panel, label="System Files")
        os_sizer = wx.StaticBoxSizer(os_box, wx.VERTICAL)

        self._ignore_os_files = wx.CheckBox(
            panel, label="Ignore OS system files (DS_Store, Thumbs.db, desktop.ini)"
        )
        os_sizer.Add(self._ignore_os_files, 0, wx.ALL, 5)

        self._ignore_dotfiles = wx.CheckBox(panel, label="Ignore all dotfiles (Unix hidden files)")
        os_sizer.Add(self._ignore_dotfiles, 0, wx.ALL, 5)

        self._ignore_system_files = wx.CheckBox(
            panel, label="Ignore Windows system attribute files"
        )
        os_sizer.Add(self._ignore_system_files, 0, wx.ALL, 5)

        sizer.Add(os_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # File Type Filters section
        filter_box = wx.StaticBox(panel, label="File Type Filters")
        filter_sizer = wx.StaticBoxSizer(filter_box, wx.VERTICAL)

        self._exclude_executables = wx.CheckBox(
            panel, label="Exclude binary executables (.exe, .dll, .so, etc.)"
        )
        filter_sizer.Add(self._exclude_executables, 0, wx.ALL, 5)

        self._exclude_archives = wx.CheckBox(
            panel, label="Exclude archive files (.zip, .tar, .7z, etc.)"
        )
        filter_sizer.Add(self._exclude_archives, 0, wx.ALL, 5)

        sizer.Add(filter_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Default Exclusions section
        excl_box = wx.StaticBox(panel, label="Default Directory Exclusions")
        excl_sizer = wx.StaticBoxSizer(excl_box, wx.VERTICAL)

        excl_label = wx.StaticText(
            panel, label="Directories to always skip (one per line):"
        )
        excl_sizer.Add(excl_label, 0, wx.ALL, 5)

        self._exclude_patterns = wx.TextCtrl(
            panel, style=wx.TE_MULTILINE, size=(-1, 80)
        )
        excl_sizer.Add(self._exclude_patterns, 1, wx.EXPAND | wx.ALL, 5)

        sizer.Add(excl_sizer, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        panel.SetSizer(sizer)
        self._notebook.AddPage(panel, "Scanning")

    def _create_detection_tab(self) -> None:
        """Create the Detection options tab."""
        panel = wx.Panel(self._notebook)
        sizer = wx.BoxSizer(wx.VERTICAL)

        # Detection Types section
        detect_box = wx.StaticBox(panel, label="Duplicate Detection Types")
        detect_sizer = wx.StaticBoxSizer(detect_box, wx.VERTICAL)

        self._detect_exact = wx.CheckBox(
            panel, label="Exact duplicates (identical file content)"
        )
        detect_sizer.Add(self._detect_exact, 0, wx.ALL, 5)

        exact_desc = wx.StaticText(
            panel,
            label="    Files with the same hash (same content byte-for-byte)"
        )
        exact_desc.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        detect_sizer.Add(exact_desc, 0, wx.LEFT | wx.BOTTOM, 5)

        self._detect_similar = wx.CheckBox(
            panel, label="Similar names (revision suffixes)"
        )
        detect_sizer.Add(self._detect_similar, 0, wx.ALL, 5)

        similar_desc = wx.StaticText(
            panel,
            label="    Files like document.txt, document (1).txt, document_v2.txt"
        )
        similar_desc.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        detect_sizer.Add(similar_desc, 0, wx.LEFT | wx.BOTTOM, 5)

        self._detect_same_name = wx.CheckBox(
            panel, label="Same name, different content"
        )
        detect_sizer.Add(self._detect_same_name, 0, wx.ALL, 5)

        same_desc = wx.StaticText(
            panel,
            label="    Files with matching names in different folders but different content"
        )
        same_desc.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        detect_sizer.Add(same_desc, 0, wx.LEFT | wx.BOTTOM, 5)

        self._detect_archives = wx.CheckBox(
            panel, label="Archive duplicates (same contents)"
        )
        detect_sizer.Add(self._detect_archives, 0, wx.ALL, 5)

        archive_desc = wx.StaticText(
            panel,
            label="    Archives containing identical files regardless of compression"
        )
        archive_desc.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        detect_sizer.Add(archive_desc, 0, wx.LEFT | wx.BOTTOM, 5)

        sizer.Add(detect_sizer, 0, wx.EXPAND | wx.ALL, 10)

        panel.SetSizer(sizer)
        self._notebook.AddPage(panel, "Detection")

    def _create_performance_tab(self) -> None:
        """Create the Performance options tab."""
        panel = wx.Panel(self._notebook)
        sizer = wx.BoxSizer(wx.VERTICAL)

        # Hash Algorithm section
        hash_box = wx.StaticBox(panel, label="Hash Algorithm")
        hash_sizer = wx.StaticBoxSizer(hash_box, wx.VERTICAL)

        algo_sizer = wx.BoxSizer(wx.HORIZONTAL)
        algo_label = wx.StaticText(panel, label="Algorithm:")
        algo_sizer.Add(algo_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)

        self._hash_algorithm = wx.Choice(
            panel, choices=["xxh64 (fast)", "xxh128", "MD5", "SHA-256"]
        )
        algo_sizer.Add(self._hash_algorithm, 0)

        hash_sizer.Add(algo_sizer, 0, wx.ALL, 5)

        hash_desc = wx.StaticText(
            panel,
            label="xxh64 is recommended for speed. MD5/SHA-256 are slower but more standard."
        )
        hash_desc.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        hash_sizer.Add(hash_desc, 0, wx.LEFT | wx.BOTTOM, 5)

        sizer.Add(hash_sizer, 0, wx.EXPAND | wx.ALL, 10)

        # Large File Handling section
        large_box = wx.StaticBox(panel, label="Large File Handling")
        large_sizer = wx.StaticBoxSizer(large_box, wx.VERTICAL)

        threshold_sizer = wx.BoxSizer(wx.HORIZONTAL)
        threshold_label = wx.StaticText(panel, label="Large file threshold:")
        threshold_sizer.Add(threshold_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)

        self._large_threshold = wx.SpinCtrl(panel, min=10, max=10000, initial=100)
        threshold_sizer.Add(self._large_threshold, 0)

        threshold_unit = wx.StaticText(panel, label=" MB")
        threshold_sizer.Add(threshold_unit, 0, wx.ALIGN_CENTER_VERTICAL)

        large_sizer.Add(threshold_sizer, 0, wx.ALL, 5)

        large_desc = wx.StaticText(
            panel,
            label="Files larger than this use partial hashing by default for speed."
        )
        large_desc.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        large_sizer.Add(large_desc, 0, wx.LEFT | wx.BOTTOM, 5)

        sizer.Add(large_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Threading section
        thread_box = wx.StaticBox(panel, label="Threading")
        thread_sizer = wx.StaticBoxSizer(thread_box, wx.VERTICAL)

        workers_sizer = wx.BoxSizer(wx.HORIZONTAL)
        workers_label = wx.StaticText(panel, label="Worker threads:")
        workers_sizer.Add(workers_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)

        self._worker_threads = wx.SpinCtrl(panel, min=0, max=64, initial=0)
        workers_sizer.Add(self._worker_threads, 0)

        thread_sizer.Add(workers_sizer, 0, wx.ALL, 5)

        thread_desc = wx.StaticText(
            panel,
            label="0 = automatic (CPU count + 4, max 32). Higher values may improve I/O throughput."
        )
        thread_desc.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        thread_sizer.Add(thread_desc, 0, wx.LEFT | wx.BOTTOM, 5)

        sizer.Add(thread_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        panel.SetSizer(sizer)
        self._notebook.AddPage(panel, "Performance")

    def _create_deletion_tab(self) -> None:
        """Create the Deletion options tab."""
        panel = wx.Panel(self._notebook)
        sizer = wx.BoxSizer(wx.VERTICAL)

        # Deletion Method section
        method_box = wx.StaticBox(panel, label="Deletion Method")
        method_sizer = wx.StaticBoxSizer(method_box, wx.VERTICAL)

        self._use_trash = wx.RadioButton(
            panel, label="Move to system trash (recoverable)", style=wx.RB_GROUP
        )
        method_sizer.Add(self._use_trash, 0, wx.ALL, 5)

        trash_desc = wx.StaticText(
            panel,
            label="    Files can be recovered from Trash/Recycle Bin"
        )
        trash_desc.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        method_sizer.Add(trash_desc, 0, wx.LEFT | wx.BOTTOM, 5)

        self._use_permanent = wx.RadioButton(
            panel, label="Delete permanently (cannot be recovered)"
        )
        method_sizer.Add(self._use_permanent, 0, wx.ALL, 5)

        perm_desc = wx.StaticText(
            panel,
            label="    Warning: Permanently deleted files cannot be recovered!"
        )
        perm_desc.SetForegroundColour(wx.Colour(180, 0, 0))
        method_sizer.Add(perm_desc, 0, wx.LEFT | wx.BOTTOM, 5)

        sizer.Add(method_sizer, 0, wx.EXPAND | wx.ALL, 10)

        # Confirmation section
        confirm_box = wx.StaticBox(panel, label="Confirmation")
        confirm_sizer = wx.StaticBoxSizer(confirm_box, wx.VERTICAL)

        self._confirm_delete = wx.CheckBox(
            panel, label="Always confirm before deleting files"
        )
        confirm_sizer.Add(self._confirm_delete, 0, wx.ALL, 5)

        sizer.Add(confirm_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        panel.SetSizer(sizer)
        self._notebook.AddPage(panel, "Deletion")

    def _load_settings(self) -> None:
        """Load settings into UI controls."""
        # Scanning tab
        self._include_hidden.SetValue(self._settings.include_hidden_files)
        self._follow_symlinks.SetValue(self._settings.follow_symlinks)
        self._ignore_os_files.SetValue(self._settings.ignore_os_files)
        self._ignore_dotfiles.SetValue(self._settings.ignore_dotfiles)
        self._ignore_system_files.SetValue(self._settings.ignore_system_files)
        self._exclude_executables.SetValue(self._settings.exclude_binary_executables)
        self._exclude_archives.SetValue(self._settings.exclude_archives_from_scan)
        self._exclude_patterns.SetValue("\n".join(self._settings.default_exclude_patterns))

        # Detection tab
        self._detect_exact.SetValue(self._settings.detect_exact_duplicates)
        self._detect_similar.SetValue(self._settings.detect_similar_names)
        self._detect_same_name.SetValue(self._settings.detect_same_name_diff_content)
        self._detect_archives.SetValue(self._settings.detect_archive_duplicates)

        # Performance tab
        algo_map = {"xxh64": 0, "xxh128": 1, "md5": 2, "sha256": 3}
        self._hash_algorithm.SetSelection(algo_map.get(self._settings.hash_algorithm, 0))
        self._large_threshold.SetValue(self._settings.large_file_threshold_mb)
        self._worker_threads.SetValue(self._settings.max_worker_threads)

        # Deletion tab
        if self._settings.deletion_method == "trash":
            self._use_trash.SetValue(True)
        else:
            self._use_permanent.SetValue(True)
        self._confirm_delete.SetValue(self._settings.confirm_before_delete)

    def _save_settings(self) -> None:
        """Save UI control values to settings."""
        # Scanning tab
        self._settings.include_hidden_files = self._include_hidden.GetValue()
        self._settings.follow_symlinks = self._follow_symlinks.GetValue()
        self._settings.ignore_os_files = self._ignore_os_files.GetValue()
        self._settings.ignore_dotfiles = self._ignore_dotfiles.GetValue()
        self._settings.ignore_system_files = self._ignore_system_files.GetValue()
        self._settings.exclude_binary_executables = self._exclude_executables.GetValue()
        self._settings.exclude_archives_from_scan = self._exclude_archives.GetValue()

        # Parse exclusion patterns
        patterns_text = self._exclude_patterns.GetValue()
        patterns = [p.strip() for p in patterns_text.split("\n") if p.strip()]
        self._settings.default_exclude_patterns = patterns

        # Detection tab
        self._settings.detect_exact_duplicates = self._detect_exact.GetValue()
        self._settings.detect_similar_names = self._detect_similar.GetValue()
        self._settings.detect_same_name_diff_content = self._detect_same_name.GetValue()
        self._settings.detect_archive_duplicates = self._detect_archives.GetValue()

        # Performance tab
        algo_map = {0: "xxh64", 1: "xxh128", 2: "md5", 3: "sha256"}
        self._settings.hash_algorithm = algo_map.get(
            self._hash_algorithm.GetSelection(), "xxh64"
        )
        self._settings.large_file_threshold_mb = self._large_threshold.GetValue()
        self._settings.max_worker_threads = self._worker_threads.GetValue()

        # Deletion tab
        self._settings.deletion_method = "trash" if self._use_trash.GetValue() else "permanent"
        self._settings.confirm_before_delete = self._confirm_delete.GetValue()

    def _on_ok(self, event: wx.CommandEvent) -> None:
        """Handle OK button click."""
        self._save_settings()
        self.EndModal(wx.ID_OK)

    def _on_restore_defaults(self, event: wx.CommandEvent) -> None:
        """Handle Restore Defaults button click."""
        result = wx.MessageBox(
            "Reset all settings to their default values?",
            "Restore Defaults",
            wx.YES_NO | wx.ICON_QUESTION,
        )

        if result == wx.YES:
            self._settings = UserSettings()
            self._load_settings()

    def get_settings(self) -> UserSettings:
        """Get the current settings (after dialog closes)."""
        return self._settings
