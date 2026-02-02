"""Main application window with phase-based panel management."""

import wx
from pathlib import Path
from typing import Optional

from ..config.settings import UserSettings
from ..core.database import FileDatabase
from ..models.duplicate_group import DuplicateCategory
from ..models.scan_result import ScanResult
from ..models.volume import VolumeStatus
from ..models.workflow_state import (
    WorkflowPhase,
    WorkflowState,
    PhaseTransition,
    ScanMode,
    ScanOptions,
    REVIEW_PHASE_TO_CATEGORY,
    REVIEW_PHASES,
)
from ..utils.volume_id import VolumeIdentifier
from .controllers.scan_controller import ScanController
from .dialogs import SettingsDialog, OfflineDriveDialog, OfflineDriveAction
from .panels import (
    CompletePanel,
    FolderSelectionPanel,
    ReviewPanel,
    ScanProgressPanel,
    SummaryPanel,
)


class MainFrame(wx.Frame):
    """
    Main application window.

    Uses a panel-swapping approach for phase-based workflow.
    Contains menu bar, toolbar (optional), and status bar.
    """

    def __init__(self, parent, title: str):
        """Initialize the main frame."""
        # Load settings for window size/position
        self.settings = UserSettings.load()

        # Create frame with saved size
        super().__init__(
            parent,
            title=title,
            size=(self.settings.window_width, self.settings.window_height),
        )

        # Restore position if saved
        if self.settings.window_x is not None and self.settings.window_y is not None:
            self.SetPosition((self.settings.window_x, self.settings.window_y))
        else:
            self.Center()

        # Restore maximized state
        if self.settings.window_maximized:
            self.Maximize()

        # Set minimum size
        self.SetMinSize((800, 600))

        # Initialize workflow state
        self.workflow = WorkflowState()
        self.workflow.set_callbacks(on_phase_change=self._on_phase_change)

        # Initialize database and volume identifier for Library mode
        self.database = FileDatabase()
        self.volume_identifier = VolumeIdentifier()

        # Create scan controller
        self.controller = ScanController(
            self.workflow,
            database=self.database,
            volume_identifier=self.volume_identifier,
            on_scan_progress=self._on_scan_progress,
            on_analyze_progress=self._on_analyze_progress,
            on_delete_progress=self._on_delete_progress,
            on_scan_complete=self._on_scan_complete,
            on_analyze_complete=self._on_analyze_complete,
            on_delete_complete=self._on_delete_complete,
            on_error=self._on_error,
        )

        # Create UI components
        self._init_menu_bar()
        self._init_status_bar()

        # Main panel container
        self.panel_container = wx.Panel(self)
        self.main_sizer = wx.BoxSizer(wx.VERTICAL)
        self.panel_container.SetSizer(self.main_sizer)

        # Current content panel
        self.current_panel: Optional[wx.Panel] = None

        # Deletion tracking
        self._last_deleted_count = 0
        self._last_space_freed = 0
        self._last_deletion_errors: list[str] = []

        # Show initial panel
        self._show_panel_for_phase(WorkflowPhase.FOLDER_SELECTION)

        # Bind events
        self.Bind(wx.EVT_CLOSE, self._on_close)
        self.Bind(wx.EVT_SIZE, self._on_resize)
        self.Bind(wx.EVT_MOVE, self._on_move)

    def _init_menu_bar(self) -> None:
        """Create the menu bar."""
        menubar = wx.MenuBar()

        # File menu
        file_menu = wx.Menu()
        file_menu.Append(wx.ID_NEW, "&New Scan\tCtrl+N", "Start a new scan")
        file_menu.AppendSeparator()
        file_menu.Append(wx.ID_PREFERENCES, "&Settings...\tCtrl+,", "Open settings")
        file_menu.AppendSeparator()
        file_menu.Append(wx.ID_EXIT, "E&xit\tCtrl+Q", "Exit application")
        menubar.Append(file_menu, "&File")

        # Edit menu
        edit_menu = wx.Menu()
        edit_menu.Append(wx.ID_SELECTALL, "Select &All\tCtrl+A")
        edit_menu.Append(wx.ID_ANY, "Select &None\tCtrl+Shift+A")
        menubar.Append(edit_menu, "&Edit")

        # View menu
        view_menu = wx.Menu()
        view_menu.AppendCheckItem(wx.ID_ANY, "Show &Hidden Files")
        view_menu.AppendCheckItem(wx.ID_ANY, "Show &System Files")
        menubar.Append(view_menu, "&View")

        # Help menu
        help_menu = wx.Menu()
        help_menu.Append(wx.ID_ABOUT, "&About", "About Duplicate File Finder")
        menubar.Append(help_menu, "&Help")

        self.SetMenuBar(menubar)

        # Bind menu events
        self.Bind(wx.EVT_MENU, self._on_new_scan, id=wx.ID_NEW)
        self.Bind(wx.EVT_MENU, self._on_settings, id=wx.ID_PREFERENCES)
        self.Bind(wx.EVT_MENU, self._on_exit, id=wx.ID_EXIT)
        self.Bind(wx.EVT_MENU, self._on_about, id=wx.ID_ABOUT)

    def _init_status_bar(self) -> None:
        """Create the status bar."""
        self.statusbar = self.CreateStatusBar(2)
        self.statusbar.SetStatusWidths([-1, 200])
        self._update_status_bar()

    def _update_status_bar(self, status_text: str = "Ready") -> None:
        """Update status bar text."""
        phase_name = self.workflow.phase_display_name
        self.statusbar.SetStatusText(f"Phase: {phase_name}", 0)
        self.statusbar.SetStatusText(status_text, 1)

    def _show_panel_for_phase(self, phase: WorkflowPhase) -> None:
        """Create and show the appropriate panel for a workflow phase."""
        # Destroy current panel if exists
        if self.current_panel:
            self.main_sizer.Detach(self.current_panel)
            self.current_panel.Destroy()
            self.current_panel = None

        # Create panel based on phase
        self.current_panel = self._create_panel_for_phase(phase)

        # Add to sizer
        self.main_sizer.Add(self.current_panel, 1, wx.EXPAND | wx.ALL, 5)
        self.main_sizer.Layout()
        self.panel_container.Layout()

        # Update status
        self._update_status_bar()

    def _create_panel_for_phase(self, phase: WorkflowPhase) -> wx.Panel:
        """Create the appropriate panel for a workflow phase."""
        if phase == WorkflowPhase.FOLDER_SELECTION:
            return FolderSelectionPanel(
                self.panel_container,
                on_start_scan=self._on_start_scan,
                initial_paths=self.workflow.selected_paths or None,
                initial_options=self.workflow.scan_options,
                database=self.database,
            )

        elif phase == WorkflowPhase.SCANNING:
            return ScanProgressPanel(
                self.panel_container,
                title="Scanning Files",
                description="Discovering files in selected folders...",
                on_cancel=self._on_cancel_operation,
                show_file_count=True,
            )

        elif phase == WorkflowPhase.ANALYZING:
            return ScanProgressPanel(
                self.panel_container,
                title="Analyzing Duplicates",
                description="Computing file hashes and detecting duplicates...",
                on_cancel=self._on_cancel_operation,
                show_file_count=True,
            )

        elif phase in REVIEW_PHASE_TO_CATEGORY:
            category = REVIEW_PHASE_TO_CATEGORY[phase]
            groups = []
            if self.workflow.scan_result:
                groups = self.workflow.scan_result.get_groups_by_category(category)

            # Get files already marked for deletion in earlier phases
            earlier_categories = self._get_earlier_categories(phase)
            already_marked = self.controller.get_files_marked_for_deletion_in_categories(
                earlier_categories
            )

            # Get offline files info for Library mode
            offline_files = self.controller.get_offline_files()

            return ReviewPanel(
                self.panel_container,
                category=category,
                groups=groups,
                on_next=self._on_review_next,
                on_back=self._on_review_back,
                on_skip=self._on_review_skip,
                already_marked_for_deletion=already_marked,
                offline_files=offline_files,
            )

        elif phase == WorkflowPhase.SUMMARY:
            groups_by_category = {}
            if self.workflow.scan_result:
                for cat in DuplicateCategory:
                    groups = self.workflow.scan_result.get_groups_by_category(cat)
                    if groups:
                        groups_by_category[cat] = groups

            return SummaryPanel(
                self.panel_container,
                groups_by_category=groups_by_category,
                on_confirm_delete=self._on_confirm_delete,
                on_back=self._on_summary_back,
                on_cancel=self._on_summary_cancel,
            )

        elif phase == WorkflowPhase.DELETING:
            return ScanProgressPanel(
                self.panel_container,
                title="Deleting Files",
                description="Moving selected files to trash...",
                on_cancel=self._on_cancel_operation,
                show_file_count=True,
            )

        elif phase == WorkflowPhase.COMPLETE:
            return CompletePanel(
                self.panel_container,
                files_deleted=self._last_deleted_count,
                space_freed=self._last_space_freed,
                errors=self._last_deletion_errors,
                on_new_scan=self._on_new_scan_from_complete,
            )

        else:
            # Fallback placeholder
            return self._create_placeholder_panel(phase)

    def _create_placeholder_panel(self, phase: WorkflowPhase) -> wx.Panel:
        """Create a placeholder panel for unimplemented phases."""
        panel = wx.Panel(self.panel_container)
        sizer = wx.BoxSizer(wx.VERTICAL)

        title = wx.StaticText(panel, label=self.workflow.phase_display_name)
        title_font = title.GetFont()
        title_font.SetPointSize(18)
        title_font.SetWeight(wx.FONTWEIGHT_BOLD)
        title.SetFont(title_font)
        sizer.Add(title, 0, wx.ALL | wx.ALIGN_CENTER, 20)

        desc = wx.StaticText(panel, label="This phase is not yet implemented.")
        sizer.Add(desc, 0, wx.ALL | wx.ALIGN_CENTER, 10)

        panel.SetSizer(sizer)
        return panel

    def _get_earlier_categories(self, phase: WorkflowPhase) -> list[DuplicateCategory]:
        """Get categories that come before the given review phase.

        Used to determine which files were already marked for deletion in
        earlier phases, so they can be shown as "pending" in later phases.
        """
        earlier_categories = []
        for review_phase in REVIEW_PHASES:
            if review_phase == phase:
                break
            category = REVIEW_PHASE_TO_CATEGORY.get(review_phase)
            if category:
                earlier_categories.append(category)
        return earlier_categories

    # === Event Handlers ===

    def _on_phase_change(self, old_phase: WorkflowPhase, new_phase: WorkflowPhase) -> None:
        """Handle workflow phase change."""
        self._show_panel_for_phase(new_phase)

    def _on_start_scan(self, paths: list[Path], options: ScanOptions) -> None:
        """Handle start scan from folder selection panel."""
        # Save paths to recent
        for path in paths:
            self.settings.add_to_recent_paths(str(path))
        self.settings.save()

        # Transition to scanning phase
        self.workflow.transition(PhaseTransition.NEXT)

        # Start the scan
        self.controller.start_scan(paths, options)

    def _on_cancel_operation(self) -> None:
        """Handle cancel during scan/analyze/delete."""
        self.controller.cancel()
        self.workflow.transition(PhaseTransition.CANCEL)

    def _on_scan_progress(self, files_found: int, dirs_scanned: int, current_file: str) -> None:
        """Handle scan progress update."""
        if isinstance(self.current_panel, ScanProgressPanel):
            self.current_panel.set_file_stats(files_found, dirs_scanned)
            self.current_panel.set_current_file(current_file)
            self.current_panel.set_indeterminate()

        self._update_status_bar(f"Files: {files_found:,}")

    def _on_scan_complete(self, scan_result: ScanResult) -> None:
        """Handle scan completion."""
        # Transition to analyzing phase
        self.workflow.transition(PhaseTransition.NEXT)

        # Start analysis
        self.controller.start_analysis()

    def _on_analyze_progress(self, phase: str, current: int, total: int, message: str) -> None:
        """Handle analysis progress update."""
        if isinstance(self.current_panel, ScanProgressPanel):
            if total > 0:
                self.current_panel.set_progress(current, total, message)
            else:
                self.current_panel.set_status(message)
                self.current_panel.set_indeterminate()

        self._update_status_bar(message)

    def _on_analyze_complete(self, scan_result: ScanResult) -> None:
        """Handle analysis completion."""
        # Transition to first review phase (or summary if no duplicates)
        self.workflow.transition(PhaseTransition.NEXT)

    def _on_delete_progress(self, current: int, total: int, current_file: str) -> None:
        """Handle deletion progress update."""
        if isinstance(self.current_panel, ScanProgressPanel):
            self.current_panel.set_progress(current, total, f"Deleting {current}/{total}")
            self.current_panel.set_current_file(current_file)

        self._update_status_bar(f"Deleting: {current}/{total}")

    def _on_delete_complete(self, deleted_count: int, total_size: int, errors: list[str]) -> None:
        """Handle deletion completion."""
        # Store results for complete panel
        self._last_deleted_count = deleted_count
        self._last_space_freed = total_size
        self._last_deletion_errors = errors

        # Transition to complete
        self.workflow.transition(PhaseTransition.NEXT)

    def _on_error(self, message: str) -> None:
        """Handle error from controller."""
        wx.MessageBox(message, "Error", wx.OK | wx.ICON_ERROR)
        self._update_status_bar("Error")

    def _on_review_next(self) -> None:
        """Handle Next from review panel."""
        self.workflow.transition(PhaseTransition.NEXT)

    def _on_review_back(self) -> None:
        """Handle Back from review panel."""
        self.workflow.transition(PhaseTransition.PREVIOUS)

    def _on_review_skip(self) -> None:
        """Handle Skip from review panel."""
        self.workflow.transition(PhaseTransition.SKIP)

    def _on_summary_back(self) -> None:
        """Handle Back from summary panel."""
        self.workflow.transition(PhaseTransition.PREVIOUS)

    def _on_summary_cancel(self) -> None:
        """Handle Cancel from summary panel."""
        self.workflow.transition(PhaseTransition.CANCEL)

    def _on_confirm_delete(self, use_trash: bool = True) -> None:
        """Handle confirmed deletion from summary panel.

        Args:
            use_trash: If True, move files to trash; if False, permanently delete
        """
        # Get files to delete
        files_to_delete = self.controller.get_files_to_delete()

        if not files_to_delete:
            # No files to delete, skip to complete
            self._last_deleted_count = 0
            self._last_space_freed = 0
            self._last_deletion_errors = []
            self.workflow.transition(PhaseTransition.NEXT)
            return

        # In Library mode, check for offline drives
        if self.workflow.scan_options and self.workflow.scan_options.is_library_mode:
            files_to_delete = self._handle_offline_files_for_deletion(files_to_delete)
            if files_to_delete is None:
                # User cancelled
                return
            if not files_to_delete:
                # All files were offline and skipped
                self._last_deleted_count = 0
                self._last_space_freed = 0
                self._last_deletion_errors = []
                self.workflow.transition(PhaseTransition.NEXT)
                return

        # Transition to deleting phase
        self.workflow.transition(PhaseTransition.NEXT)

        # Start deletion with user's chosen method
        self.controller.start_deletion(files_to_delete, use_trash=use_trash)

    def _handle_offline_files_for_deletion(
        self, files_to_delete: list[Path]
    ) -> Optional[list[Path]]:
        """Handle offline drives during deletion.

        Shows dialog for each offline volume with files to delete.

        Args:
            files_to_delete: Original list of files to delete

        Returns:
            Updated list with offline files handled, or None if cancelled
        """
        from ..models.volume import Volume

        # Group files by volume
        offline_volumes: dict[str, tuple[Volume, list[Path]]] = {}

        for path in files_to_delete:
            vol_info = self.volume_identifier.get_volume_for_path(path)
            if vol_info:
                # Check if volume is still accessible
                if not vol_info.mount_point.exists():
                    # Get volume from database
                    db_volume = self.database.get_volume(vol_info.volume_id)
                    if db_volume:
                        if vol_info.volume_id not in offline_volumes:
                            offline_volumes[vol_info.volume_id] = (db_volume, [])
                        offline_volumes[vol_info.volume_id][1].append(path)

        if not offline_volumes:
            return files_to_delete

        # Handle each offline volume
        remaining_files = list(files_to_delete)

        for volume_id, (volume, vol_files) in offline_volumes.items():
            dialog = OfflineDriveDialog(self, volume, len(vol_files))
            result = dialog.ShowModal()
            action = dialog.action
            new_mount = dialog.specified_path
            dialog.Destroy()

            if action == OfflineDriveAction.CANCEL:
                return None

            elif action == OfflineDriveAction.RETRY:
                # Check if volume is now accessible
                found_mount = self.volume_identifier.find_volume_mount_point(volume_id)
                if not found_mount:
                    wx.MessageBox(
                        f"Volume '{volume.display_name}' is still not connected.",
                        "Volume Not Found",
                        wx.OK | wx.ICON_WARNING
                    )
                    # Remove these files from deletion list
                    for f in vol_files:
                        if f in remaining_files:
                            remaining_files.remove(f)
                # Otherwise, paths should work now

            elif action == OfflineDriveAction.SPECIFY_LOCATION:
                if new_mount:
                    # Update paths to new mount point
                    for old_path in vol_files:
                        # Get relative path
                        vol_db_info = self.database.get_volume(volume_id)
                        if vol_db_info and vol_db_info.last_mount_point:
                            try:
                                rel_path = old_path.relative_to(vol_db_info.last_mount_point)
                                new_path = new_mount / rel_path
                                if new_path.exists():
                                    # Replace old path with new path
                                    if old_path in remaining_files:
                                        idx = remaining_files.index(old_path)
                                        remaining_files[idx] = new_path
                            except ValueError:
                                pass
                else:
                    # No mount specified, skip these files
                    for f in vol_files:
                        if f in remaining_files:
                            remaining_files.remove(f)

            elif action == OfflineDriveAction.SKIP:
                # Remove these files from deletion list
                for f in vol_files:
                    if f in remaining_files:
                        remaining_files.remove(f)

        return remaining_files

    def _on_new_scan_from_complete(self) -> None:
        """Handle new scan from complete panel."""
        self.workflow.transition(PhaseTransition.RESTART)

    def _on_new_scan(self, event: wx.CommandEvent) -> None:
        """Handle File > New Scan."""
        if self.workflow.current_phase != WorkflowPhase.FOLDER_SELECTION:
            if self.controller.is_running:
                wx.MessageBox(
                    "Please wait for the current operation to complete.",
                    "Operation in Progress",
                    wx.OK | wx.ICON_INFORMATION
                )
                return

            if wx.MessageBox(
                "Start a new scan? Current progress will be lost.",
                "New Scan",
                wx.YES_NO | wx.ICON_QUESTION
            ) == wx.YES:
                self.workflow.transition(PhaseTransition.RESTART)

    def _on_settings(self, event: wx.CommandEvent) -> None:
        """Handle File > Settings."""
        dialog = SettingsDialog(self, self.settings)
        if dialog.ShowModal() == wx.ID_OK:
            self.settings = dialog.get_settings()
            try:
                self.settings.save()
            except Exception:
                pass
        dialog.Destroy()

    def _on_exit(self, event: wx.CommandEvent) -> None:
        """Handle File > Exit."""
        self.Close()

    def _on_about(self, event: wx.CommandEvent) -> None:
        """Handle Help > About."""
        info = wx.adv.AboutDialogInfo()
        info.SetName("Duplicate File Finder")
        info.SetVersion("1.0.0")
        info.SetDescription("Find and manage duplicate files across your system.")
        info.SetCopyright("(C) 2024")
        wx.adv.AboutBox(info)

    def _on_close(self, event: wx.CloseEvent) -> None:
        """Handle window close."""
        # Cancel any running operation
        if self.controller.is_running:
            self.controller.cancel()

        # Save window state
        if not self.IsMaximized():
            size = self.GetSize()
            pos = self.GetPosition()
            self.settings.window_width = size.width
            self.settings.window_height = size.height
            self.settings.window_x = pos.x
            self.settings.window_y = pos.y
        self.settings.window_maximized = self.IsMaximized()

        try:
            self.settings.save()
        except Exception:
            pass  # Don't fail on settings save error

        event.Skip()

    def _on_resize(self, event: wx.SizeEvent) -> None:
        """Handle window resize."""
        event.Skip()

    def _on_move(self, event: wx.MoveEvent) -> None:
        """Handle window move."""
        event.Skip()
