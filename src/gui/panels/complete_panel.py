"""Completion panel shown after deletion is finished."""

import wx
from typing import Callable


class CompletePanel(wx.Panel):
    """
    Panel shown when the duplicate finding process is complete.

    Features:
    - Summary of deleted files
    - Space freed
    - Option to start a new scan
    """

    def __init__(
        self,
        parent: wx.Window,
        files_deleted: int,
        space_freed: int,
        errors: list[str],
        on_new_scan: Callable[[], None],
    ):
        """
        Initialize the completion panel.

        Args:
            parent: Parent window
            files_deleted: Number of files successfully deleted
            space_freed: Total bytes freed
            errors: List of error messages for files that couldn't be deleted
            on_new_scan: Callback for New Scan button
        """
        super().__init__(parent)

        self._files_deleted = files_deleted
        self._space_freed = space_freed
        self._errors = errors
        self._on_new_scan = on_new_scan

        self._init_ui()

    def _init_ui(self) -> None:
        """Create UI components."""
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Center content vertically
        main_sizer.AddStretchSpacer(1)

        center_sizer = wx.BoxSizer(wx.VERTICAL)

        # Success icon (checkmark)
        if not self._errors:
            success_text = wx.StaticText(self, label="\u2713")  # Unicode checkmark
            success_font = success_text.GetFont()
            success_font.SetPointSize(48)
            success_text.SetFont(success_font)
            success_text.SetForegroundColour(wx.Colour(0, 150, 0))
            center_sizer.Add(success_text, 0, wx.ALIGN_CENTER | wx.BOTTOM, 10)

        # Title
        title = wx.StaticText(self, label="Scan Complete!")
        title_font = title.GetFont()
        title_font.SetPointSize(20)
        title_font.SetWeight(wx.FONTWEIGHT_BOLD)
        title.SetFont(title_font)
        center_sizer.Add(title, 0, wx.ALIGN_CENTER | wx.BOTTOM, 20)

        # Stats
        stats_text = f"Deleted {self._files_deleted} files"
        if self._files_deleted > 0:
            stats_text += f"\nFreed {self._format_size(self._space_freed)} of space"

        stats = wx.StaticText(self, label=stats_text, style=wx.ALIGN_CENTER)
        stats_font = stats.GetFont()
        stats_font.SetPointSize(14)
        stats.SetFont(stats_font)
        center_sizer.Add(stats, 0, wx.ALIGN_CENTER | wx.BOTTOM, 20)

        # Errors section (if any)
        if self._errors:
            error_box = wx.StaticBox(self, label="Errors")
            error_sizer = wx.StaticBoxSizer(error_box, wx.VERTICAL)

            error_label = wx.StaticText(
                self,
                label=f"{len(self._errors)} files could not be deleted:"
            )
            error_label.SetForegroundColour(wx.Colour(180, 0, 0))
            error_sizer.Add(error_label, 0, wx.ALL, 5)

            error_list = wx.ListBox(self, size=(400, 100))
            for error in self._errors[:20]:  # Show max 20 errors
                error_list.Append(error)
            if len(self._errors) > 20:
                error_list.Append(f"... and {len(self._errors) - 20} more errors")
            error_sizer.Add(error_list, 0, wx.EXPAND | wx.ALL, 5)

            center_sizer.Add(error_sizer, 0, wx.ALIGN_CENTER | wx.BOTTOM, 20)

        main_sizer.Add(center_sizer, 0, wx.ALIGN_CENTER)
        main_sizer.AddStretchSpacer(1)

        # Bottom button bar (consistent with other panels)
        bottom_sizer = wx.BoxSizer(wx.HORIZONTAL)
        bottom_sizer.AddStretchSpacer()

        new_scan_btn = wx.Button(self, label="Start New Scan")
        new_scan_btn.SetDefault()
        new_scan_btn.Bind(wx.EVT_BUTTON, lambda e: self._on_new_scan())
        bottom_sizer.Add(new_scan_btn, 0)

        main_sizer.Add(bottom_sizer, 0, wx.EXPAND | wx.ALL, 15)

        self.SetSizer(main_sizer)

    @staticmethod
    def _format_size(size: int) -> str:
        """Format file size in human-readable form."""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                return f"{size:.1f} {unit}" if unit != 'B' else f"{size} {unit}"
            size /= 1024
        return f"{size:.1f} PB"
