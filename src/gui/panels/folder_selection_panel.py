"""Folder selection panel for choosing directories to scan."""

import wx
from pathlib import Path
from typing import Callable, Optional

from ...models.workflow_state import ScanOptions


class FolderSelectionPanel(wx.Panel):
    """
    Panel for selecting folders to scan for duplicates.

    Features:
    - Folder list with add/remove buttons
    - Drag-and-drop support for folders
    - Quick filter options
    - Start scan button
    """

    def __init__(
        self,
        parent: wx.Window,
        on_start_scan: Callable[[list[Path], ScanOptions], None],
        initial_paths: Optional[list[Path]] = None,
        initial_options: Optional[ScanOptions] = None,
    ):
        """
        Initialize the folder selection panel.

        Args:
            parent: Parent window
            on_start_scan: Callback when user clicks Start Scan
            initial_paths: Previously selected paths (for back-navigation)
            initial_options: Previously configured options (for back-navigation)
        """
        super().__init__(parent)

        self._on_start_scan = on_start_scan
        self._selected_paths: list[Path] = list(initial_paths) if initial_paths else []
        self._options = initial_options or ScanOptions()

        self._init_ui()
        self._setup_drag_drop()
        self._update_button_states()

    def _init_ui(self) -> None:
        """Create UI components."""
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Title
        title = wx.StaticText(self, label="Select Folders to Scan")
        title_font = title.GetFont()
        title_font.SetPointSize(16)
        title_font.SetWeight(wx.FONTWEIGHT_BOLD)
        title.SetFont(title_font)
        main_sizer.Add(title, 0, wx.ALL, 15)

        # Instructions
        instructions = wx.StaticText(
            self,
            label="Add folders to scan for duplicate files. "
                  "Drag and drop folders here or use the Add button."
        )
        instructions.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        main_sizer.Add(instructions, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 15)

        # Horizontal sizer for folder list and options
        content_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # Left side: Folder list
        left_sizer = wx.BoxSizer(wx.VERTICAL)

        folder_label = wx.StaticText(self, label="Folders to scan:")
        left_sizer.Add(folder_label, 0, wx.BOTTOM, 5)

        # Folder listbox
        self._folder_list = wx.ListBox(
            self,
            style=wx.LB_EXTENDED | wx.LB_HSCROLL,
            size=(400, 250),
        )
        left_sizer.Add(self._folder_list, 1, wx.EXPAND)

        # Folder buttons
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)

        self._add_btn = wx.Button(self, label="Add Folder...")
        self._add_btn.Bind(wx.EVT_BUTTON, self._on_add_folder)
        btn_sizer.Add(self._add_btn, 0, wx.RIGHT, 5)

        self._remove_btn = wx.Button(self, label="Remove")
        self._remove_btn.Bind(wx.EVT_BUTTON, self._on_remove_folder)
        btn_sizer.Add(self._remove_btn, 0, wx.RIGHT, 5)

        self._clear_btn = wx.Button(self, label="Clear All")
        self._clear_btn.Bind(wx.EVT_BUTTON, self._on_clear_all)
        btn_sizer.Add(self._clear_btn, 0)

        left_sizer.Add(btn_sizer, 0, wx.TOP, 10)

        content_sizer.Add(left_sizer, 1, wx.EXPAND | wx.RIGHT, 20)

        # Right side: Options
        right_sizer = wx.BoxSizer(wx.VERTICAL)

        options_label = wx.StaticText(self, label="Scan Options:")
        options_label_font = options_label.GetFont()
        options_label_font.SetWeight(wx.FONTWEIGHT_BOLD)
        options_label.SetFont(options_label_font)
        right_sizer.Add(options_label, 0, wx.BOTTOM, 10)

        # Filter options box
        filter_box = wx.StaticBox(self, label="Filters")
        filter_sizer = wx.StaticBoxSizer(filter_box, wx.VERTICAL)

        self._ignore_os_files = wx.CheckBox(self, label="Ignore OS system files (DS_Store, Thumbs.db, or system attribute)")
        self._ignore_os_files.SetValue(self._options.ignore_os_files)
        self._ignore_os_files.Bind(wx.EVT_CHECKBOX, self._on_option_changed)
        filter_sizer.Add(self._ignore_os_files, 0, wx.ALL, 5)

        self._ignore_dotfiles = wx.CheckBox(self, label="Ignore hidden files (dotfiles or hidden attribute)")
        self._ignore_dotfiles.SetValue(self._options.ignore_dotfiles)
        self._ignore_dotfiles.Bind(wx.EVT_CHECKBOX, self._on_option_changed)
        filter_sizer.Add(self._ignore_dotfiles, 0, wx.ALL, 5)

        self._include_hidden = wx.CheckBox(self, label="Include hidden folders (dotfolders or hidden attribute)")
        self._include_hidden.SetValue(self._options.include_hidden_files)
        self._include_hidden.Bind(wx.EVT_CHECKBOX, self._on_option_changed)
        filter_sizer.Add(self._include_hidden, 0, wx.ALL, 5)

        self._follow_symlinks = wx.CheckBox(self, label="Follow symbolic links")
        self._follow_symlinks.SetValue(self._options.follow_symlinks)
        self._follow_symlinks.Bind(wx.EVT_CHECKBOX, self._on_option_changed)
        filter_sizer.Add(self._follow_symlinks, 0, wx.ALL, 5)

        right_sizer.Add(filter_sizer, 0, wx.EXPAND | wx.BOTTOM, 15)

        # Detection options box
        detect_box = wx.StaticBox(self, label="Detection Types")
        detect_sizer = wx.StaticBoxSizer(detect_box, wx.VERTICAL)

        self._detect_exact = wx.CheckBox(self, label="Exact duplicates (same content)")
        self._detect_exact.SetValue(self._options.detect_exact)
        self._detect_exact.Bind(wx.EVT_CHECKBOX, self._on_option_changed)
        detect_sizer.Add(self._detect_exact, 0, wx.ALL, 5)

        self._detect_similar = wx.CheckBox(self, label="Similar names (file_v2, file copy, etc.)")
        self._detect_similar.SetValue(self._options.detect_similar_names)
        self._detect_similar.Bind(wx.EVT_CHECKBOX, self._on_option_changed)
        detect_sizer.Add(self._detect_similar, 0, wx.ALL, 5)

        self._detect_same_name = wx.CheckBox(self, label="Same name, different content")
        self._detect_same_name.SetValue(self._options.detect_same_name_diff_content)
        self._detect_same_name.Bind(wx.EVT_CHECKBOX, self._on_option_changed)
        detect_sizer.Add(self._detect_same_name, 0, wx.ALL, 5)

        self._detect_archives = wx.CheckBox(self, label="Archive duplicates (same contents)")
        self._detect_archives.SetValue(self._options.detect_archive_duplicates)
        self._detect_archives.Bind(wx.EVT_CHECKBOX, self._on_option_changed)
        detect_sizer.Add(self._detect_archives, 0, wx.ALL, 5)

        right_sizer.Add(detect_sizer, 0, wx.EXPAND)

        content_sizer.Add(right_sizer, 0, wx.EXPAND)

        main_sizer.Add(content_sizer, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 15)

        # Bottom: Start button (positioned to match Next button on other panels)
        bottom_sizer = wx.BoxSizer(wx.HORIZONTAL)
        bottom_sizer.AddStretchSpacer()

        self._start_btn = wx.Button(self, label="Start Scan")
        self._start_btn.SetDefault()
        self._start_btn.Bind(wx.EVT_BUTTON, self._on_start_scan_click)
        bottom_sizer.Add(self._start_btn, 0)

        main_sizer.Add(bottom_sizer, 0, wx.EXPAND | wx.ALL, 15)

        self.SetSizer(main_sizer)

        # Populate folder list if we have initial paths
        self._refresh_folder_list()

        # Bind selection change
        self._folder_list.Bind(wx.EVT_LISTBOX, self._on_selection_changed)

    def _setup_drag_drop(self) -> None:
        """Set up drag-and-drop support for folders."""
        drop_target = FolderDropTarget(self._on_folders_dropped)
        self._folder_list.SetDropTarget(drop_target)

    def _refresh_folder_list(self) -> None:
        """Refresh the folder listbox display."""
        self._folder_list.Clear()
        for path in self._selected_paths:
            self._folder_list.Append(str(path))

    def _update_button_states(self) -> None:
        """Update button enabled states based on selection."""
        has_folders = len(self._selected_paths) > 0
        has_selection = len(self._folder_list.GetSelections()) > 0

        self._remove_btn.Enable(has_selection)
        self._clear_btn.Enable(has_folders)
        self._start_btn.Enable(has_folders)

    def _on_add_folder(self, event: wx.CommandEvent) -> None:
        """Handle Add Folder button click."""
        dialog = wx.DirDialog(
            self,
            "Select folder to scan",
            style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST,
        )

        if dialog.ShowModal() == wx.ID_OK:
            path = Path(dialog.GetPath())
            self._add_path(path)

        dialog.Destroy()

    def _on_remove_folder(self, event: wx.CommandEvent) -> None:
        """Handle Remove button click."""
        selections = list(self._folder_list.GetSelections())
        selections.sort(reverse=True)  # Remove from end to preserve indices

        for idx in selections:
            del self._selected_paths[idx]

        self._refresh_folder_list()
        self._update_button_states()

    def _on_clear_all(self, event: wx.CommandEvent) -> None:
        """Handle Clear All button click."""
        self._selected_paths.clear()
        self._refresh_folder_list()
        self._update_button_states()

    def _on_selection_changed(self, event: wx.CommandEvent) -> None:
        """Handle listbox selection change."""
        self._update_button_states()

    def _on_option_changed(self, event: wx.CommandEvent) -> None:
        """Handle option checkbox change."""
        self._sync_options_from_ui()

    def _sync_options_from_ui(self) -> None:
        """Sync options from UI controls."""
        self._options.ignore_os_files = self._ignore_os_files.GetValue()
        self._options.ignore_dotfiles = self._ignore_dotfiles.GetValue()
        self._options.include_hidden_files = self._include_hidden.GetValue()
        self._options.follow_symlinks = self._follow_symlinks.GetValue()
        self._options.detect_exact = self._detect_exact.GetValue()
        self._options.detect_similar_names = self._detect_similar.GetValue()
        self._options.detect_same_name_diff_content = self._detect_same_name.GetValue()
        self._options.detect_archive_duplicates = self._detect_archives.GetValue()

    def _on_folders_dropped(self, paths: list[Path]) -> None:
        """Handle folders dropped via drag-and-drop."""
        for path in paths:
            self._add_path(path)

    def _add_path(self, path: Path) -> None:
        """Add a path to the list if valid and not duplicate."""
        if not path.is_dir():
            wx.MessageBox(
                f"'{path}' is not a directory.",
                "Invalid Path",
                wx.OK | wx.ICON_WARNING,
            )
            return

        # Check for duplicates
        if path in self._selected_paths:
            return

        # Check for nested paths (warn but still add)
        for existing in self._selected_paths:
            try:
                if path.is_relative_to(existing):
                    # New path is inside an existing path
                    result = wx.MessageBox(
                        f"'{path}' is inside already selected folder '{existing}'.\n\n"
                        "Add it anyway?",
                        "Nested Folder",
                        wx.YES_NO | wx.ICON_QUESTION,
                    )
                    if result != wx.YES:
                        return
                    break
                elif existing.is_relative_to(path):
                    # Existing path is inside new path
                    result = wx.MessageBox(
                        f"'{existing}' is inside the folder you're adding.\n\n"
                        "Remove the nested folder?",
                        "Nested Folder",
                        wx.YES_NO | wx.ICON_QUESTION,
                    )
                    if result == wx.YES:
                        self._selected_paths.remove(existing)
                    break
            except ValueError:
                # is_relative_to raises ValueError if paths have different roots
                pass

        self._selected_paths.append(path)
        self._refresh_folder_list()
        self._update_button_states()

    def _on_start_scan_click(self, event: wx.CommandEvent) -> None:
        """Handle Start Scan button click."""
        if not self._selected_paths:
            wx.MessageBox(
                "Please select at least one folder to scan.",
                "No Folders Selected",
                wx.OK | wx.ICON_WARNING,
            )
            return

        # Ensure options are synced
        self._sync_options_from_ui()

        # Call the callback
        self._on_start_scan(self._selected_paths, self._options)

    @property
    def selected_paths(self) -> list[Path]:
        """Get the currently selected paths."""
        return list(self._selected_paths)

    @property
    def scan_options(self) -> ScanOptions:
        """Get the current scan options."""
        self._sync_options_from_ui()
        return self._options


class FolderDropTarget(wx.FileDropTarget):
    """Drop target for accepting folder drops."""

    def __init__(self, callback: Callable[[list[Path]], None]):
        super().__init__()
        self._callback = callback

    def OnDropFiles(self, x: int, y: int, filenames: list[str]) -> bool:
        """Handle dropped files/folders."""
        paths = []
        for filename in filenames:
            path = Path(filename)
            if path.is_dir():
                paths.append(path)

        if paths:
            # Use CallAfter to avoid issues with drag-drop context
            wx.CallAfter(self._callback, paths)
            return True

        return False
