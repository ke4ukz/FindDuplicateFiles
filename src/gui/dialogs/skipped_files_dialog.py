"""Dialog for viewing and retrying skipped/errored files."""

import wx
from typing import Callable, Optional

from ...models.scan_error import ScanError


class SkippedFilesDialog(wx.Dialog):
    """
    Dialog showing files that were skipped during scanning due to errors.

    Features:
    - List of all errors with details
    - Filter by error type
    - Retry selected files
    - Export error list
    """

    def __init__(
        self,
        parent: wx.Window,
        errors: list[ScanError],
        on_retry: Optional[Callable[[list[ScanError]], None]] = None,
    ):
        """
        Initialize the skipped files dialog.

        Args:
            parent: Parent window
            errors: List of scan errors
            on_retry: Callback when user wants to retry selected files
        """
        super().__init__(
            parent,
            title="Skipped Files",
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
            size=(700, 450),
        )

        self._errors = errors
        self._on_retry = on_retry
        self._filtered_errors = list(errors)

        self._init_ui()
        self._populate_list()
        self.Centre()

    def _init_ui(self) -> None:
        """Create UI components."""
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Header with summary
        header_sizer = wx.BoxSizer(wx.HORIZONTAL)

        summary = wx.StaticText(
            self,
            label=f"{len(self._errors)} files were skipped due to errors"
        )
        summary_font = summary.GetFont()
        summary_font.SetWeight(wx.FONTWEIGHT_BOLD)
        summary.SetFont(summary_font)
        header_sizer.Add(summary, 0, wx.ALIGN_CENTER_VERTICAL)

        header_sizer.AddStretchSpacer()

        # Filter by type
        filter_label = wx.StaticText(self, label="Filter:")
        header_sizer.Add(filter_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)

        self._filter_choice = wx.Choice(self, choices=["All Errors"])
        self._filter_choice.Bind(wx.EVT_CHOICE, self._on_filter_changed)

        # Add unique error types
        error_types = sorted(set(e.error_type.value for e in self._errors))
        for et in error_types:
            self._filter_choice.Append(et)
        self._filter_choice.SetSelection(0)

        header_sizer.Add(self._filter_choice, 0)

        main_sizer.Add(header_sizer, 0, wx.EXPAND | wx.ALL, 10)

        # Error list
        self._error_list = wx.ListCtrl(
            self,
            style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.BORDER_SUNKEN,
        )
        self._error_list.InsertColumn(0, "File Path", width=350)
        self._error_list.InsertColumn(1, "Error Type", width=120)
        self._error_list.InsertColumn(2, "Details", width=200)
        self._error_list.Bind(wx.EVT_LIST_ITEM_SELECTED, self._on_selection_changed)
        self._error_list.Bind(wx.EVT_LIST_ITEM_ACTIVATED, self._on_item_activated)

        main_sizer.Add(self._error_list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)

        # Detail panel
        detail_box = wx.StaticBox(self, label="Error Details")
        detail_sizer = wx.StaticBoxSizer(detail_box, wx.VERTICAL)

        self._detail_text = wx.TextCtrl(
            self,
            style=wx.TE_MULTILINE | wx.TE_READONLY,
            size=(-1, 60),
        )
        detail_sizer.Add(self._detail_text, 1, wx.EXPAND | wx.ALL, 5)

        main_sizer.Add(detail_sizer, 0, wx.EXPAND | wx.ALL, 10)

        # Buttons
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)

        if self._on_retry:
            retry_btn = wx.Button(self, label="Retry Selected")
            retry_btn.Bind(wx.EVT_BUTTON, self._on_retry_click)
            retry_btn.Enable(False)
            self._retry_btn = retry_btn
            btn_sizer.Add(retry_btn, 0, wx.RIGHT, 10)

            retry_all_btn = wx.Button(self, label="Retry All")
            retry_all_btn.Bind(wx.EVT_BUTTON, self._on_retry_all_click)
            btn_sizer.Add(retry_all_btn, 0, wx.RIGHT, 10)

        export_btn = wx.Button(self, label="Export List...")
        export_btn.Bind(wx.EVT_BUTTON, self._on_export)
        btn_sizer.Add(export_btn, 0)

        btn_sizer.AddStretchSpacer()

        close_btn = wx.Button(self, wx.ID_CLOSE, "Close")
        close_btn.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
        btn_sizer.Add(close_btn, 0)

        main_sizer.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 10)

        self.SetSizer(main_sizer)

    def _populate_list(self) -> None:
        """Populate the error list."""
        self._error_list.DeleteAllItems()

        for i, error in enumerate(self._filtered_errors):
            idx = self._error_list.InsertItem(i, str(error.path))
            self._error_list.SetItem(idx, 1, error.error_type.value)
            # Truncate message for list view
            message = error.message
            if len(message) > 50:
                message = message[:47] + "..."
            self._error_list.SetItem(idx, 2, message)

    def _on_filter_changed(self, event: wx.CommandEvent) -> None:
        """Handle filter selection change."""
        selection = self._filter_choice.GetSelection()

        if selection == 0:  # All Errors
            self._filtered_errors = list(self._errors)
        else:
            filter_type = self._filter_choice.GetString(selection)
            self._filtered_errors = [
                e for e in self._errors if e.error_type.value == filter_type
            ]

        self._populate_list()
        self._detail_text.SetValue("")
        if self._on_retry:
            self._retry_btn.Enable(False)

    def _on_selection_changed(self, event: wx.ListEvent) -> None:
        """Handle list selection change."""
        idx = event.GetIndex()
        if 0 <= idx < len(self._filtered_errors):
            error = self._filtered_errors[idx]
            detail = (
                f"File: {error.path}\n"
                f"Error Type: {error.error_type.value}\n"
                f"Phase: {error.phase}\n"
                f"Time: {error.timestamp.strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"Message: {error.message}"
            )
            self._detail_text.SetValue(detail)

            if self._on_retry:
                self._retry_btn.Enable(error.can_retry)

    def _on_item_activated(self, event: wx.ListEvent) -> None:
        """Handle double-click on item - show file in folder."""
        idx = event.GetIndex()
        if 0 <= idx < len(self._filtered_errors):
            error = self._filtered_errors[idx]
            self._show_in_folder(error.path)

    def _show_in_folder(self, path) -> None:
        """Show file location in system file manager."""
        import subprocess
        import platform

        try:
            system = platform.system()
            if system == "Darwin":
                if path.exists():
                    subprocess.run(["open", "-R", str(path)])
                else:
                    subprocess.run(["open", str(path.parent)])
            elif system == "Windows":
                if path.exists():
                    subprocess.run(["explorer", "/select,", str(path)])
                else:
                    subprocess.run(["explorer", str(path.parent)])
            else:
                subprocess.run(["xdg-open", str(path.parent)])
        except Exception as e:
            wx.MessageBox(f"Could not open folder: {e}", "Error", wx.OK | wx.ICON_ERROR)

    def _on_retry_click(self, event: wx.CommandEvent) -> None:
        """Handle Retry Selected button click."""
        if not self._on_retry:
            return

        idx = self._error_list.GetFirstSelected()
        if 0 <= idx < len(self._filtered_errors):
            error = self._filtered_errors[idx]
            if error.can_retry:
                self._on_retry([error])

    def _on_retry_all_click(self, event: wx.CommandEvent) -> None:
        """Handle Retry All button click."""
        if not self._on_retry:
            return

        retryable = [e for e in self._filtered_errors if e.can_retry]
        if retryable:
            result = wx.MessageBox(
                f"Retry {len(retryable)} files?",
                "Retry All",
                wx.YES_NO | wx.ICON_QUESTION,
            )
            if result == wx.YES:
                self._on_retry(retryable)
        else:
            wx.MessageBox(
                "No retryable errors in current filter.",
                "No Retryable Errors",
                wx.OK | wx.ICON_INFORMATION,
            )

    def _on_export(self, event: wx.CommandEvent) -> None:
        """Handle Export List button click."""
        dialog = wx.FileDialog(
            self,
            "Export Error List",
            wildcard="Text files (*.txt)|*.txt|CSV files (*.csv)|*.csv",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        )

        if dialog.ShowModal() == wx.ID_OK:
            path = dialog.GetPath()
            filter_idx = dialog.GetFilterIndex()

            try:
                with open(path, 'w', encoding='utf-8') as f:
                    if filter_idx == 1:  # CSV
                        f.write("Path,Error Type,Phase,Timestamp,Message\n")
                        for error in self._filtered_errors:
                            # Escape quotes in message
                            message = error.message.replace('"', '""')
                            f.write(
                                f'"{error.path}","{error.error_type.value}",'
                                f'"{error.phase}","{error.timestamp}","{message}"\n'
                            )
                    else:  # Text
                        f.write(f"Skipped Files Report\n")
                        f.write(f"{'=' * 60}\n\n")
                        for error in self._filtered_errors:
                            f.write(f"Path: {error.path}\n")
                            f.write(f"Error: {error.error_type.value}\n")
                            f.write(f"Phase: {error.phase}\n")
                            f.write(f"Time: {error.timestamp}\n")
                            f.write(f"Message: {error.message}\n")
                            f.write(f"{'-' * 40}\n")

                wx.MessageBox(
                    f"Exported {len(self._filtered_errors)} errors to {path}",
                    "Export Complete",
                    wx.OK | wx.ICON_INFORMATION,
                )
            except Exception as e:
                wx.MessageBox(
                    f"Could not export: {e}",
                    "Export Error",
                    wx.OK | wx.ICON_ERROR,
                )

        dialog.Destroy()
