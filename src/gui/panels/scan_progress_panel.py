"""Progress panel for scanning and analyzing phases."""

import wx
from typing import Callable, Optional


class ScanProgressPanel(wx.Panel):
    """
    Panel showing progress during scanning or analyzing phase.

    Features:
    - Phase title and description
    - Progress bar (determinate or indeterminate)
    - File count and current file display
    - Cancel button
    """

    def __init__(
        self,
        parent: wx.Window,
        title: str,
        description: str,
        on_cancel: Callable[[], None],
        show_file_count: bool = True,
    ):
        """
        Initialize the progress panel.

        Args:
            parent: Parent window
            title: Phase title (e.g., "Scanning Files")
            description: Phase description
            on_cancel: Callback when user clicks Cancel
            show_file_count: Whether to show file count stats
        """
        super().__init__(parent)

        self._on_cancel = on_cancel
        self._show_file_count = show_file_count
        self._cancelled = False

        self._init_ui(title, description)

    def _init_ui(self, title: str, description: str) -> None:
        """Create UI components."""
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Center content vertically
        main_sizer.AddStretchSpacer(1)

        # Container for centered content
        center_sizer = wx.BoxSizer(wx.VERTICAL)

        # Title
        title_text = wx.StaticText(self, label=title)
        title_font = title_text.GetFont()
        title_font.SetPointSize(18)
        title_font.SetWeight(wx.FONTWEIGHT_BOLD)
        title_text.SetFont(title_font)
        center_sizer.Add(title_text, 0, wx.ALIGN_CENTER | wx.BOTTOM, 10)

        # Description
        desc_text = wx.StaticText(self, label=description)
        desc_text.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        center_sizer.Add(desc_text, 0, wx.ALIGN_CENTER | wx.BOTTOM, 30)

        # Progress bar
        self._progress = wx.Gauge(self, range=100, size=(400, 25))
        center_sizer.Add(self._progress, 0, wx.ALIGN_CENTER | wx.BOTTOM, 15)

        # Status text (shows percentage or indeterminate message)
        self._status_text = wx.StaticText(self, label="Preparing...")
        center_sizer.Add(self._status_text, 0, wx.ALIGN_CENTER | wx.BOTTOM, 10)

        # File stats (optional)
        if self._show_file_count:
            stats_sizer = wx.BoxSizer(wx.HORIZONTAL)

            self._files_found_text = wx.StaticText(self, label="Files found: 0")
            stats_sizer.Add(self._files_found_text, 0, wx.RIGHT, 30)

            self._dirs_scanned_text = wx.StaticText(self, label="Directories: 0")
            stats_sizer.Add(self._dirs_scanned_text, 0)

            center_sizer.Add(stats_sizer, 0, wx.ALIGN_CENTER | wx.BOTTOM, 10)

        # Current file being processed
        self._current_file_text = wx.StaticText(self, label="")
        self._current_file_text.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        self._current_file_text.Wrap(500)
        center_sizer.Add(self._current_file_text, 0, wx.ALIGN_CENTER | wx.BOTTOM, 30)

        # Cancel button
        self._cancel_btn = wx.Button(self, label="Cancel")
        self._cancel_btn.Bind(wx.EVT_BUTTON, self._on_cancel_click)
        center_sizer.Add(self._cancel_btn, 0, wx.ALIGN_CENTER)

        main_sizer.Add(center_sizer, 0, wx.ALIGN_CENTER)
        main_sizer.AddStretchSpacer(1)

        self.SetSizer(main_sizer)

    def _on_cancel_click(self, event: wx.CommandEvent) -> None:
        """Handle Cancel button click."""
        if self._cancelled:
            return

        result = wx.MessageBox(
            "Are you sure you want to cancel?",
            "Cancel Operation",
            wx.YES_NO | wx.ICON_QUESTION,
        )

        if result == wx.YES:
            self._cancelled = True
            self._cancel_btn.Enable(False)
            self._cancel_btn.SetLabel("Cancelling...")
            self._status_text.SetLabel("Cancelling...")
            self._on_cancel()

    def set_indeterminate(self) -> None:
        """Set progress bar to indeterminate (pulsing) mode."""
        self._progress.Pulse()

    def set_progress(self, current: int, total: int, message: str = "") -> None:
        """
        Update progress bar.

        Args:
            current: Current progress value
            total: Total value (100 for percentage)
            message: Optional status message
        """
        if total > 0:
            self._progress.SetRange(total)
            self._progress.SetValue(min(current, total))
            percentage = int((current / total) * 100)
            if message:
                self._status_text.SetLabel(f"{percentage}% - {message}")
            else:
                self._status_text.SetLabel(f"{percentage}%")
        else:
            self._progress.Pulse()
            if message:
                self._status_text.SetLabel(message)

    def set_status(self, message: str) -> None:
        """Set status text."""
        self._status_text.SetLabel(message)

    def set_current_file(self, filepath: str) -> None:
        """Set the current file being processed."""
        # Truncate long paths
        if len(filepath) > 70:
            filepath = "..." + filepath[-67:]
        self._current_file_text.SetLabel(filepath)

    def set_file_stats(self, files_found: int, dirs_scanned: int) -> None:
        """Update file statistics."""
        if self._show_file_count:
            self._files_found_text.SetLabel(f"Files found: {files_found:,}")
            self._dirs_scanned_text.SetLabel(f"Directories: {dirs_scanned:,}")

    def set_hash_stats(self, files_hashed: int, total_files: int) -> None:
        """Update hashing statistics (for analyzing phase)."""
        if self._show_file_count:
            self._files_found_text.SetLabel(f"Files hashed: {files_hashed:,}")
            self._dirs_scanned_text.SetLabel(f"Total: {total_files:,}")

    @property
    def is_cancelled(self) -> bool:
        """Check if operation was cancelled."""
        return self._cancelled
