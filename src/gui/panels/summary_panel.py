"""Summary panel for final review before deletion."""

import wx
from pathlib import Path
from typing import Callable

from ...models.duplicate_group import DuplicateCategory, DuplicateGroup


class SummaryPanel(wx.Panel):
    """
    Panel showing summary of all files selected for deletion.

    Features:
    - List of all files to be deleted
    - Total space to be freed
    - Category breakdown
    - Final confirmation before deletion
    """

    def __init__(
        self,
        parent: wx.Window,
        groups_by_category: dict[DuplicateCategory, list[DuplicateGroup]],
        on_confirm_delete: Callable[[], None],
        on_back: Callable[[], None],
        on_cancel: Callable[[], None],
    ):
        """
        Initialize the summary panel.

        Args:
            parent: Parent window
            groups_by_category: Dictionary mapping categories to their groups
            on_confirm_delete: Callback when user confirms deletion
            on_back: Callback for Back button
            on_cancel: Callback for Cancel button
        """
        super().__init__(parent)

        self._groups_by_category = groups_by_category
        self._on_confirm_delete = on_confirm_delete
        self._on_back = on_back
        self._on_cancel = on_cancel

        # Flatten all files to delete
        self._files_to_delete: list[tuple[Path, int, str]] = []  # (path, size, category)
        self._total_size = 0
        self._collect_files_to_delete()

        self._init_ui()

    def _collect_files_to_delete(self) -> None:
        """Collect all files marked for deletion."""
        self._files_to_delete.clear()
        self._total_size = 0

        for category, groups in self._groups_by_category.items():
            category_name = self._category_name(category)
            for group in groups:
                for file_info in group.get_files_to_delete():
                    self._files_to_delete.append((file_info.path, file_info.size, category_name))
                    self._total_size += file_info.size

    def _init_ui(self) -> None:
        """Create UI components."""
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Title
        title = wx.StaticText(self, label="Deletion Summary")
        title_font = title.GetFont()
        title_font.SetPointSize(16)
        title_font.SetWeight(wx.FONTWEIGHT_BOLD)
        title.SetFont(title_font)
        main_sizer.Add(title, 0, wx.ALL, 15)

        # Summary stats box
        stats_box = wx.StaticBox(self, label="Summary")
        stats_sizer = wx.StaticBoxSizer(stats_box, wx.VERTICAL)

        # Total files and size
        total_text = wx.StaticText(
            self,
            label=f"Files to delete: {len(self._files_to_delete)}    "
                  f"Space to free: {self._format_size(self._total_size)}"
        )
        total_font = total_text.GetFont()
        total_font.SetPointSize(12)
        total_font.SetWeight(wx.FONTWEIGHT_BOLD)
        total_text.SetFont(total_font)
        stats_sizer.Add(total_text, 0, wx.ALL, 10)

        # Category breakdown
        breakdown_sizer = wx.FlexGridSizer(cols=2, hgap=20, vgap=5)

        for category, groups in self._groups_by_category.items():
            count = sum(len(g.files_to_delete) for g in groups)
            size = sum(g.selected_savings for g in groups)

            if count > 0:
                cat_label = wx.StaticText(self, label=f"{self._category_name(category)}:")
                breakdown_sizer.Add(cat_label, 0)

                cat_value = wx.StaticText(
                    self,
                    label=f"{count} files ({self._format_size(size)})"
                )
                breakdown_sizer.Add(cat_value, 0)

        stats_sizer.Add(breakdown_sizer, 0, wx.LEFT | wx.BOTTOM, 10)

        main_sizer.Add(stats_sizer, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 15)

        # File list
        list_label = wx.StaticText(self, label="Files to be deleted:")
        main_sizer.Add(list_label, 0, wx.LEFT | wx.TOP, 15)

        self._file_list = wx.ListCtrl(
            self,
            style=wx.LC_REPORT | wx.BORDER_SUNKEN,
        )
        self._file_list.InsertColumn(0, "File Path", width=500)
        self._file_list.InsertColumn(1, "Size", width=80)
        self._file_list.InsertColumn(2, "Category", width=150)

        # Populate file list
        for i, (path, size, category) in enumerate(self._files_to_delete):
            idx = self._file_list.InsertItem(i, str(path))
            self._file_list.SetItem(idx, 1, self._format_size(size))
            self._file_list.SetItem(idx, 2, category)

        main_sizer.Add(self._file_list, 1, wx.EXPAND | wx.ALL, 15)

        # Warning text
        if self._files_to_delete:
            warning = wx.StaticText(
                self,
                label="Files will be moved to the system trash. "
                      "You can recover them from the trash if needed."
            )
            warning.SetForegroundColour(wx.Colour(100, 100, 100))
            main_sizer.Add(warning, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 15)

        # Bottom buttons
        bottom_sizer = wx.BoxSizer(wx.HORIZONTAL)

        back_btn = wx.Button(self, label="< Back")
        back_btn.Bind(wx.EVT_BUTTON, lambda e: self._on_back())
        bottom_sizer.Add(back_btn, 0, wx.RIGHT, 5)

        cancel_btn = wx.Button(self, label="Cancel")
        cancel_btn.Bind(wx.EVT_BUTTON, lambda e: self._on_cancel())
        bottom_sizer.Add(cancel_btn, 0, wx.RIGHT, 20)

        bottom_sizer.AddStretchSpacer()

        if self._files_to_delete:
            delete_btn = wx.Button(self, label=f"Delete {len(self._files_to_delete)} Files")
            delete_btn.SetBackgroundColour(wx.Colour(220, 80, 80))
            delete_btn.SetForegroundColour(wx.Colour(255, 255, 255))
            delete_btn.Bind(wx.EVT_BUTTON, self._on_delete_click)
            bottom_sizer.Add(delete_btn, 0)
        else:
            no_files_text = wx.StaticText(self, label="No files selected for deletion")
            no_files_text.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
            bottom_sizer.Add(no_files_text, 0, wx.ALIGN_CENTER_VERTICAL)

        main_sizer.Add(bottom_sizer, 0, wx.EXPAND | wx.ALL, 15)

        self.SetSizer(main_sizer)

    def _on_delete_click(self, event: wx.CommandEvent) -> None:
        """Handle delete button click."""
        result = wx.MessageBox(
            f"Are you sure you want to delete {len(self._files_to_delete)} files?\n\n"
            f"This will free {self._format_size(self._total_size)} of space.\n\n"
            "Files will be moved to the system trash.",
            "Confirm Deletion",
            wx.YES_NO | wx.ICON_WARNING,
        )

        if result == wx.YES:
            self._on_confirm_delete()

    @staticmethod
    def _category_name(category: DuplicateCategory) -> str:
        """Get human-readable category name."""
        names = {
            DuplicateCategory.EXACT: "Exact Duplicates",
            DuplicateCategory.SIMILAR_NAME: "Similar Names",
            DuplicateCategory.SAME_NAME_DIFF_CONTENT: "Same Name, Different Content",
            DuplicateCategory.ARCHIVE_DUPLICATE: "Archive Duplicates",
        }
        return names.get(category, "Unknown")

    @staticmethod
    def _format_size(size: int) -> str:
        """Format file size in human-readable form."""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                return f"{size:.1f} {unit}" if unit != 'B' else f"{size} {unit}"
            size /= 1024
        return f"{size:.1f} PB"

    @property
    def files_to_delete(self) -> list[Path]:
        """Get list of file paths to delete."""
        return [path for path, _, _ in self._files_to_delete]

    @property
    def total_size(self) -> int:
        """Get total size of files to delete."""
        return self._total_size
