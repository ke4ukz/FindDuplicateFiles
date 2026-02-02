"""Review panel for examining and selecting duplicate files."""

import wx
from pathlib import Path
from typing import Callable, Optional

from ...models.duplicate_group import DuplicateCategory, DuplicateGroup, SelectionStrategy
from ...models.file_info import FileInfo


class ReviewPanel(wx.Panel):
    """
    Panel for reviewing duplicate groups and selecting files to keep/delete.

    Features:
    - List of duplicate groups on the left
    - Detail view of selected group on the right
    - Keep/delete checkboxes for each file
    - Bulk selection strategies
    - Navigation buttons (Back, Skip, Next)
    """

    def __init__(
        self,
        parent: wx.Window,
        category: DuplicateCategory,
        groups: list[DuplicateGroup],
        on_next: Callable[[], None],
        on_back: Callable[[], None],
        on_skip: Callable[[], None],
        already_marked_for_deletion: Optional[set[Path]] = None,
        offline_files: Optional[dict[Path, str]] = None,
    ):
        """
        Initialize the review panel.

        Args:
            parent: Parent window
            category: The duplicate category being reviewed
            groups: List of duplicate groups to review
            on_next: Callback for Next button
            on_back: Callback for Back button
            on_skip: Callback for Skip button
            already_marked_for_deletion: Files marked for deletion in earlier phases
            offline_files: Dict mapping offline file paths to volume display names
        """
        super().__init__(parent)

        self._category = category
        self._groups = groups
        self._on_next = on_next
        self._on_back = on_back
        self._on_skip = on_skip
        self._already_marked = already_marked_for_deletion or set()
        self._offline_files = offline_files or {}
        self._current_group: Optional[DuplicateGroup] = None

        self._init_ui()
        self._populate_group_list()

        # Select first group if available
        if self._groups:
            self._group_list.Select(0)
            self._on_group_selected(None)

    def _init_ui(self) -> None:
        """Create UI components."""
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Title bar
        title_sizer = wx.BoxSizer(wx.HORIZONTAL)

        title = wx.StaticText(self, label=self._get_title())
        title_font = title.GetFont()
        title_font.SetPointSize(16)
        title_font.SetWeight(wx.FONTWEIGHT_BOLD)
        title.SetFont(title_font)
        title_sizer.Add(title, 0, wx.ALIGN_CENTER_VERTICAL)

        title_sizer.AddStretchSpacer()

        # Stats
        total_groups = len(self._groups)
        total_files = sum(g.file_count for g in self._groups)
        stats_text = f"{total_groups} groups, {total_files} files"
        stats = wx.StaticText(self, label=stats_text)
        stats.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        title_sizer.Add(stats, 0, wx.ALIGN_CENTER_VERTICAL)

        main_sizer.Add(title_sizer, 0, wx.EXPAND | wx.ALL, 15)

        # Split panel
        splitter = wx.SplitterWindow(self, style=wx.SP_LIVE_UPDATE)

        # Left panel: Group list
        left_panel = wx.Panel(splitter)
        left_sizer = wx.BoxSizer(wx.VERTICAL)

        group_label = wx.StaticText(left_panel, label="Duplicate Groups:")
        left_sizer.Add(group_label, 0, wx.BOTTOM, 5)

        self._group_list = wx.ListCtrl(
            left_panel,
            style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.BORDER_SUNKEN,
        )
        self._group_list.InsertColumn(0, "Group", width=200)
        self._group_list.InsertColumn(1, "Files", width=50)
        self._group_list.InsertColumn(2, "Size", width=80)
        self._group_list.Bind(wx.EVT_LIST_ITEM_SELECTED, self._on_group_selected)
        left_sizer.Add(self._group_list, 1, wx.EXPAND)

        # Strategy buttons
        strategy_sizer = wx.BoxSizer(wx.HORIZONTAL)
        strategy_label = wx.StaticText(left_panel, label="Apply to all:")
        strategy_sizer.Add(strategy_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)

        self._strategy_choice = wx.Choice(
            left_panel,
            choices=[
                "Keep oldest",
                "Keep newest",
                "Keep shortest path",
                "Keep longest path",
                "Keep first (alphabetically)",
            ],
        )
        self._strategy_choice.SetSelection(0)
        strategy_sizer.Add(self._strategy_choice, 1, wx.RIGHT, 5)

        apply_all_btn = wx.Button(left_panel, label="Apply")
        apply_all_btn.Bind(wx.EVT_BUTTON, self._on_apply_strategy_all)
        strategy_sizer.Add(apply_all_btn, 0)

        left_sizer.Add(strategy_sizer, 0, wx.EXPAND | wx.TOP, 10)

        left_panel.SetSizer(left_sizer)

        # Right panel: File details
        right_panel = wx.Panel(splitter)
        right_sizer = wx.BoxSizer(wx.VERTICAL)

        detail_label = wx.StaticText(right_panel, label="Files in Group:")
        right_sizer.Add(detail_label, 0, wx.BOTTOM, 5)

        # File list with checkboxes
        self._file_list = wx.ListCtrl(
            right_panel,
            style=wx.LC_REPORT | wx.BORDER_SUNKEN,
        )
        self._file_list.InsertColumn(0, "Action", width=70)
        self._file_list.InsertColumn(1, "File Path", width=350)
        self._file_list.InsertColumn(2, "Size", width=80)
        self._file_list.InsertColumn(3, "Modified", width=140)
        self._file_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self._on_file_double_click)
        right_sizer.Add(self._file_list, 1, wx.EXPAND)

        # File action buttons
        file_btn_sizer = wx.BoxSizer(wx.HORIZONTAL)

        keep_btn = wx.Button(right_panel, label="Keep Selected")
        keep_btn.Bind(wx.EVT_BUTTON, self._on_keep_selected)
        file_btn_sizer.Add(keep_btn, 0, wx.RIGHT, 5)

        delete_btn = wx.Button(right_panel, label="Delete Selected")
        delete_btn.Bind(wx.EVT_BUTTON, self._on_delete_selected)
        file_btn_sizer.Add(delete_btn, 0, wx.RIGHT, 5)

        clear_btn = wx.Button(right_panel, label="Clear Selection")
        clear_btn.Bind(wx.EVT_BUTTON, self._on_clear_selection)
        file_btn_sizer.Add(clear_btn, 0, wx.RIGHT, 20)

        # Quick strategy for current group
        strategy_group_label = wx.StaticText(right_panel, label="Quick:")
        file_btn_sizer.Add(strategy_group_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)

        keep_oldest_btn = wx.Button(right_panel, label="Keep Oldest")
        keep_oldest_btn.Bind(wx.EVT_BUTTON, lambda e: self._apply_strategy_to_current(SelectionStrategy.KEEP_OLDEST))
        file_btn_sizer.Add(keep_oldest_btn, 0, wx.RIGHT, 5)

        keep_newest_btn = wx.Button(right_panel, label="Keep Newest")
        keep_newest_btn.Bind(wx.EVT_BUTTON, lambda e: self._apply_strategy_to_current(SelectionStrategy.KEEP_NEWEST))
        file_btn_sizer.Add(keep_newest_btn, 0)

        right_sizer.Add(file_btn_sizer, 0, wx.TOP, 10)

        right_panel.SetSizer(right_sizer)

        # Configure splitter
        splitter.SplitVertically(left_panel, right_panel, 350)
        splitter.SetMinimumPaneSize(200)

        main_sizer.Add(splitter, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 15)

        # Bottom: Summary and navigation
        bottom_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # Summary stats
        self._summary_text = wx.StaticText(self, label="")
        bottom_sizer.Add(self._summary_text, 0, wx.ALIGN_CENTER_VERTICAL)

        bottom_sizer.AddStretchSpacer()

        # Navigation buttons
        back_btn = wx.Button(self, label="< Back")
        back_btn.Bind(wx.EVT_BUTTON, lambda e: self._on_back())
        bottom_sizer.Add(back_btn, 0, wx.RIGHT, 5)

        skip_btn = wx.Button(self, label="Skip Category")
        skip_btn.Bind(wx.EVT_BUTTON, lambda e: self._on_skip())
        bottom_sizer.Add(skip_btn, 0, wx.RIGHT, 5)

        next_btn = wx.Button(self, label="Next >")
        next_btn.SetDefault()
        next_btn.Bind(wx.EVT_BUTTON, lambda e: self._on_next())
        bottom_sizer.Add(next_btn, 0)

        main_sizer.Add(bottom_sizer, 0, wx.EXPAND | wx.ALL, 15)

        self.SetSizer(main_sizer)

    def _get_title(self) -> str:
        """Get title based on category."""
        titles = {
            DuplicateCategory.EXACT: "Review Exact Duplicates",
            DuplicateCategory.SIMILAR_NAME: "Review Similar Names",
            DuplicateCategory.SAME_NAME_DIFF_CONTENT: "Review Same Name, Different Content",
            DuplicateCategory.ARCHIVE_DUPLICATE: "Review Archive Duplicates",
        }
        return titles.get(self._category, "Review Duplicates")

    def _populate_group_list(self) -> None:
        """Populate the group list."""
        self._group_list.DeleteAllItems()

        for i, group in enumerate(self._groups):
            # Use match_key as group name, truncated if needed
            name = group.match_key
            if len(name) > 30:
                name = "..." + name[-27:]

            idx = self._group_list.InsertItem(i, name)
            self._group_list.SetItem(idx, 1, str(group.file_count))
            self._group_list.SetItem(idx, 2, self._format_size(group.total_size))

    def _on_group_selected(self, event: Optional[wx.ListEvent]) -> None:
        """Handle group selection."""
        selection = self._group_list.GetFirstSelected()
        if selection < 0 or selection >= len(self._groups):
            self._current_group = None
            self._file_list.DeleteAllItems()
            return

        self._current_group = self._groups[selection]
        self._populate_file_list()
        self._update_summary()

    def _populate_file_list(self) -> None:
        """Populate the file list for the current group."""
        self._file_list.DeleteAllItems()

        if not self._current_group:
            return

        for i, file_info in enumerate(self._current_group.files):
            # Check if file is from an offline volume
            is_offline = file_info.path in self._offline_files
            volume_name = self._offline_files.get(file_info.path, "")

            # Check if already marked for deletion in an earlier phase
            if file_info.path in self._already_marked:
                action = "[PENDING]"
                idx = self._file_list.InsertItem(i, action)
                self._file_list.SetItem(idx, 1, str(file_info.path))
                self._file_list.SetItem(idx, 2, file_info.size_human)
                self._file_list.SetItem(idx, 3, file_info.modified_time.strftime("%Y-%m-%d %H:%M"))
                # Gray text for already handled files
                self._file_list.SetItemTextColour(idx, wx.Colour(128, 128, 128))
                continue

            # Handle offline files
            if is_offline:
                action = "[OFFLINE]"
                idx = self._file_list.InsertItem(i, action)
                self._file_list.SetItem(idx, 1, str(file_info.path))
                self._file_list.SetItem(idx, 2, file_info.size_human)
                self._file_list.SetItem(idx, 3, file_info.modified_time.strftime("%Y-%m-%d %H:%M"))
                # Gray italic text for offline files
                self._file_list.SetItemTextColour(idx, wx.Colour(128, 128, 128))
                # Note: wx.ListCtrl doesn't support per-item tooltips easily,
                # but we track the volume name for potential use
                continue

            # Determine action status for files not already marked
            if file_info.path in self._current_group.files_to_keep:
                action = "[KEEP]"
            elif file_info.path in self._current_group.files_to_delete:
                action = "[DELETE]"
            else:
                action = "[ - ]"

            idx = self._file_list.InsertItem(i, action)
            self._file_list.SetItem(idx, 1, str(file_info.path))
            self._file_list.SetItem(idx, 2, file_info.size_human)
            self._file_list.SetItem(idx, 3, file_info.modified_time.strftime("%Y-%m-%d %H:%M"))

            # Use text color instead of background for better selection visibility
            if action == "[KEEP]":
                self._file_list.SetItemTextColour(idx, wx.Colour(0, 128, 0))  # Dark green
            elif action == "[DELETE]":
                self._file_list.SetItemTextColour(idx, wx.Colour(192, 0, 0))  # Dark red

    def _update_summary(self) -> None:
        """Update the summary text."""
        total_to_delete = sum(len(g.files_to_delete) for g in self._groups)
        total_savings = sum(g.selected_savings for g in self._groups)

        self._summary_text.SetLabel(
            f"Files to delete: {total_to_delete} | "
            f"Space to free: {self._format_size(total_savings)}"
        )

    def _on_file_double_click(self, event: wx.ListEvent) -> None:
        """Handle double-click on file - toggle keep/delete."""
        if not self._current_group:
            return

        idx = event.GetIndex()
        if idx < 0 or idx >= len(self._current_group.files):
            return

        file_info = self._current_group.files[idx]

        # Skip files already marked in earlier phases
        if file_info.path in self._already_marked:
            return

        # Skip offline files (can't interact until volume is connected)
        if file_info.path in self._offline_files:
            volume_name = self._offline_files[file_info.path]
            wx.MessageBox(
                f"This file is on an offline drive: {volume_name}\n\n"
                "Connect the drive to modify this file's status.",
                "Offline File",
                wx.OK | wx.ICON_INFORMATION,
            )
            return

        # Cycle: unset -> keep -> delete -> unset
        if file_info.path in self._current_group.files_to_keep:
            self._current_group.mark_for_deletion(file_info.path)
        elif file_info.path in self._current_group.files_to_delete:
            self._current_group.clear_selection(file_info.path)
        else:
            self._current_group.mark_to_keep(file_info.path)

        self._populate_file_list()
        self._update_summary()

    def _on_keep_selected(self, event: wx.CommandEvent) -> None:
        """Mark selected files to keep."""
        if not self._current_group:
            return

        idx = self._file_list.GetFirstSelected()
        while idx >= 0:
            if idx < len(self._current_group.files):
                file_info = self._current_group.files[idx]
                # Skip files already marked in earlier phases or offline
                if (file_info.path not in self._already_marked and
                        file_info.path not in self._offline_files):
                    self._current_group.mark_to_keep(file_info.path)
            idx = self._file_list.GetNextSelected(idx)

        self._populate_file_list()
        self._update_summary()

    def _on_delete_selected(self, event: wx.CommandEvent) -> None:
        """Mark selected files for deletion."""
        if not self._current_group:
            return

        idx = self._file_list.GetFirstSelected()
        while idx >= 0:
            if idx < len(self._current_group.files):
                file_info = self._current_group.files[idx]
                # Skip files already marked in earlier phases or offline
                if (file_info.path not in self._already_marked and
                        file_info.path not in self._offline_files):
                    self._current_group.mark_for_deletion(file_info.path)
            idx = self._file_list.GetNextSelected(idx)

        self._populate_file_list()
        self._update_summary()

    def _on_clear_selection(self, event: wx.CommandEvent) -> None:
        """Clear selections for current group."""
        if not self._current_group:
            return

        self._current_group.clear_all_selections()
        self._populate_file_list()
        self._update_summary()

    def _apply_strategy_to_current(self, strategy: SelectionStrategy) -> None:
        """Apply a selection strategy to the current group."""
        if not self._current_group:
            return

        self._current_group.apply_strategy(strategy)
        self._cleanup_already_marked(self._current_group)
        self._populate_file_list()
        self._update_summary()

    def _on_apply_strategy_all(self, event: wx.CommandEvent) -> None:
        """Apply selected strategy to all groups."""
        strategies = [
            SelectionStrategy.KEEP_OLDEST,
            SelectionStrategy.KEEP_NEWEST,
            SelectionStrategy.KEEP_SHORTEST_PATH,
            SelectionStrategy.KEEP_LONGEST_PATH,
            SelectionStrategy.KEEP_FIRST_ALPHABETICALLY,
        ]

        selection = self._strategy_choice.GetSelection()
        if selection < 0 or selection >= len(strategies):
            return

        strategy = strategies[selection]

        for group in self._groups:
            group.apply_strategy(strategy)
            self._cleanup_already_marked(group)

        self._populate_file_list()
        self._update_summary()

    def _cleanup_already_marked(self, group: DuplicateGroup) -> None:
        """Remove already-marked files from group's keep/delete selections.

        Files marked for deletion in earlier phases should not be selectable
        in this phase - they're effectively already deleted.
        """
        if not self._already_marked:
            return

        # Remove from both sets - these files are already handled
        for path in list(group.files_to_keep):
            if path in self._already_marked:
                group.files_to_keep.discard(path)

        for path in list(group.files_to_delete):
            if path in self._already_marked:
                group.files_to_delete.discard(path)

    @staticmethod
    def _format_size(size: int) -> str:
        """Format file size in human-readable form."""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                return f"{size:.1f} {unit}" if unit != 'B' else f"{size} {unit}"
            size /= 1024
        return f"{size:.1f} PB"

    @property
    def groups(self) -> list[DuplicateGroup]:
        """Get the groups with current selections."""
        return self._groups
