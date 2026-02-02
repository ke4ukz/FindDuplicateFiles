"""Dialog for handling offline drives during deletion."""

import wx
from enum import Enum, auto
from pathlib import Path
from typing import Optional

from ...models.volume import Volume


class OfflineDriveAction(Enum):
    """User's response to offline volume prompt."""

    RETRY = auto()  # User connected drive, retry detection
    SPECIFY_LOCATION = auto()  # User will manually specify mount point
    SKIP = auto()  # Skip files on this volume
    CANCEL = auto()  # Cancel entire operation


class OfflineDriveDialog(wx.Dialog):
    """
    Dialog shown when attempting to access files on an offline drive.

    Provides options to:
    - Retry (after connecting the drive)
    - Manually specify mount point
    - Skip files on this drive
    - Cancel the operation
    """

    def __init__(
        self,
        parent: wx.Window,
        volume: Volume,
        files_affected: int,
    ):
        """
        Initialize the dialog.

        Args:
            parent: Parent window
            volume: The offline volume
            files_affected: Number of files on this volume that need attention
        """
        super().__init__(
            parent,
            title="Drive Not Connected",
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )

        self._volume = volume
        self._files_affected = files_affected
        self._action = OfflineDriveAction.CANCEL
        self._specified_path: Optional[Path] = None

        self._init_ui()
        self.Fit()
        self.SetMinSize(self.GetSize())
        self.CenterOnParent()

    def _init_ui(self) -> None:
        """Create UI components."""
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Warning icon and message
        msg_sizer = wx.BoxSizer(wx.HORIZONTAL)

        # Warning icon
        icon = wx.ArtProvider.GetBitmap(wx.ART_WARNING, wx.ART_MESSAGE_BOX, (48, 48))
        icon_ctrl = wx.StaticBitmap(self, bitmap=icon)
        msg_sizer.Add(icon_ctrl, 0, wx.ALL, 10)

        # Message text
        text_sizer = wx.BoxSizer(wx.VERTICAL)

        title_text = wx.StaticText(
            self,
            label=f'The drive "{self._volume.display_name}" is not connected.'
        )
        title_font = title_text.GetFont()
        title_font.SetWeight(wx.FONTWEIGHT_BOLD)
        title_text.SetFont(title_font)
        text_sizer.Add(title_text, 0, wx.BOTTOM, 10)

        files_text = wx.StaticText(
            self,
            label=f"{self._files_affected} file(s) on this drive are marked for deletion."
        )
        text_sizer.Add(files_text, 0, wx.BOTTOM, 10)

        if self._volume.last_mount_point:
            last_seen = wx.StaticText(
                self,
                label=f"Last seen at: {self._volume.last_mount_point}"
            )
            last_seen.SetForegroundColour(
                wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
            )
            text_sizer.Add(last_seen, 0, wx.BOTTOM, 10)

        instruction_text = wx.StaticText(
            self,
            label="Please connect the drive and click 'Retry', or choose another option."
        )
        text_sizer.Add(instruction_text, 0)

        msg_sizer.Add(text_sizer, 1, wx.ALL | wx.EXPAND, 10)
        main_sizer.Add(msg_sizer, 0, wx.EXPAND)

        # Separator
        main_sizer.Add(wx.StaticLine(self), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)

        # Buttons
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)

        retry_btn = wx.Button(self, label="Retry")
        retry_btn.Bind(wx.EVT_BUTTON, self._on_retry)
        retry_btn.SetToolTip("Check if the drive has been connected")
        btn_sizer.Add(retry_btn, 0, wx.ALL, 5)

        specify_btn = wx.Button(self, label="Specify Location...")
        specify_btn.Bind(wx.EVT_BUTTON, self._on_specify_location)
        specify_btn.SetToolTip("Manually specify where the drive is mounted")
        btn_sizer.Add(specify_btn, 0, wx.ALL, 5)

        skip_btn = wx.Button(self, label="Skip These Files")
        skip_btn.Bind(wx.EVT_BUTTON, self._on_skip)
        skip_btn.SetToolTip("Skip files on this drive and continue with others")
        btn_sizer.Add(skip_btn, 0, wx.ALL, 5)

        cancel_btn = wx.Button(self, wx.ID_CANCEL, label="Cancel")
        cancel_btn.Bind(wx.EVT_BUTTON, self._on_cancel)
        cancel_btn.SetToolTip("Cancel the entire deletion operation")
        btn_sizer.Add(cancel_btn, 0, wx.ALL, 5)

        main_sizer.Add(btn_sizer, 0, wx.ALIGN_CENTER | wx.ALL, 10)

        self.SetSizer(main_sizer)

    def _on_retry(self, event: wx.CommandEvent) -> None:
        """Handle Retry button click."""
        self._action = OfflineDriveAction.RETRY
        self.EndModal(wx.ID_OK)

    def _on_specify_location(self, event: wx.CommandEvent) -> None:
        """Handle Specify Location button click."""
        dialog = wx.DirDialog(
            self,
            f"Select mount point for '{self._volume.display_name}'",
            style=wx.DD_DEFAULT_STYLE | wx.DD_DIR_MUST_EXIST,
        )

        if dialog.ShowModal() == wx.ID_OK:
            self._specified_path = Path(dialog.GetPath())
            self._action = OfflineDriveAction.SPECIFY_LOCATION
            dialog.Destroy()
            self.EndModal(wx.ID_OK)
        else:
            dialog.Destroy()

    def _on_skip(self, event: wx.CommandEvent) -> None:
        """Handle Skip button click."""
        self._action = OfflineDriveAction.SKIP
        self.EndModal(wx.ID_OK)

    def _on_cancel(self, event: wx.CommandEvent) -> None:
        """Handle Cancel button click."""
        self._action = OfflineDriveAction.CANCEL
        self.EndModal(wx.ID_CANCEL)

    @property
    def action(self) -> OfflineDriveAction:
        """Get the user's chosen action."""
        return self._action

    @property
    def specified_path(self) -> Optional[Path]:
        """Get the manually specified mount point, if any."""
        return self._specified_path


class MultipleOfflineDrivesDialog(wx.Dialog):
    """
    Dialog for handling multiple offline drives at once.

    Shown when several drives are offline during deletion.
    """

    def __init__(
        self,
        parent: wx.Window,
        volumes: list[tuple[Volume, int]],  # (volume, file_count)
    ):
        """
        Initialize the dialog.

        Args:
            parent: Parent window
            volumes: List of (volume, file_count) tuples for offline volumes
        """
        super().__init__(
            parent,
            title="Drives Not Connected",
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
        )

        self._volumes = volumes
        self._action = OfflineDriveAction.CANCEL
        self._skipped_volumes: set[str] = set()

        self._init_ui()
        self.Fit()
        self.SetMinSize((500, 300))
        self.CenterOnParent()

    def _init_ui(self) -> None:
        """Create UI components."""
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # Message
        msg = wx.StaticText(
            self,
            label="The following drives are not connected:"
        )
        msg_font = msg.GetFont()
        msg_font.SetWeight(wx.FONTWEIGHT_BOLD)
        msg.SetFont(msg_font)
        main_sizer.Add(msg, 0, wx.ALL, 15)

        # Volume list with checkboxes
        self._volume_list = wx.CheckListBox(self, size=(450, 150))

        total_files = 0
        for i, (volume, count) in enumerate(self._volumes):
            display = f"{volume.display_name} ({count} file(s))"
            self._volume_list.Append(display)
            self._volume_list.Check(i, True)  # Default to included
            total_files += count

        main_sizer.Add(self._volume_list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 15)

        # Summary
        summary = wx.StaticText(
            self,
            label=f"Total: {total_files} file(s) on {len(self._volumes)} drive(s)"
        )
        main_sizer.Add(summary, 0, wx.ALL, 15)

        # Instructions
        instructions = wx.StaticText(
            self,
            label="Uncheck drives to skip their files. "
                  "Connect drives and click 'Retry' to continue."
        )
        instructions.SetForegroundColour(
            wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)
        )
        main_sizer.Add(instructions, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 15)

        # Buttons
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)

        retry_btn = wx.Button(self, label="Retry Checked Drives")
        retry_btn.Bind(wx.EVT_BUTTON, self._on_retry)
        btn_sizer.Add(retry_btn, 0, wx.RIGHT, 5)

        skip_all_btn = wx.Button(self, label="Skip All")
        skip_all_btn.Bind(wx.EVT_BUTTON, self._on_skip_all)
        btn_sizer.Add(skip_all_btn, 0, wx.RIGHT, 5)

        cancel_btn = wx.Button(self, wx.ID_CANCEL, label="Cancel")
        cancel_btn.Bind(wx.EVT_BUTTON, self._on_cancel)
        btn_sizer.Add(cancel_btn, 0)

        main_sizer.Add(btn_sizer, 0, wx.ALIGN_CENTER | wx.ALL, 15)

        self.SetSizer(main_sizer)

    def _on_retry(self, event: wx.CommandEvent) -> None:
        """Handle Retry button click."""
        # Record which volumes are skipped (unchecked)
        for i, (volume, _) in enumerate(self._volumes):
            if not self._volume_list.IsChecked(i):
                self._skipped_volumes.add(volume.volume_id)

        self._action = OfflineDriveAction.RETRY
        self.EndModal(wx.ID_OK)

    def _on_skip_all(self, event: wx.CommandEvent) -> None:
        """Handle Skip All button click."""
        for volume, _ in self._volumes:
            self._skipped_volumes.add(volume.volume_id)

        self._action = OfflineDriveAction.SKIP
        self.EndModal(wx.ID_OK)

    def _on_cancel(self, event: wx.CommandEvent) -> None:
        """Handle Cancel button click."""
        self._action = OfflineDriveAction.CANCEL
        self.EndModal(wx.ID_CANCEL)

    @property
    def action(self) -> OfflineDriveAction:
        """Get the user's chosen action."""
        return self._action

    @property
    def skipped_volumes(self) -> set[str]:
        """Get volume IDs that should be skipped."""
        return self._skipped_volumes
