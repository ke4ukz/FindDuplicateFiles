"""Main application window with phase-based panel management."""

import wx
from pathlib import Path
from typing import Optional, Type

from ..config.settings import UserSettings
from ..models.workflow_state import WorkflowPhase, WorkflowState, PhaseTransition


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

        # Create UI components
        self._init_menu_bar()
        self._init_status_bar()

        # Main panel container
        self.panel_container = wx.Panel(self)
        self.main_sizer = wx.BoxSizer(wx.VERTICAL)
        self.panel_container.SetSizer(self.main_sizer)

        # Current content panel
        self.current_panel: Optional[wx.Panel] = None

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

    def _update_status_bar(self) -> None:
        """Update status bar text."""
        phase_name = self.workflow.phase_display_name
        self.statusbar.SetStatusText(f"Phase: {phase_name}", 0)
        self.statusbar.SetStatusText("Ready", 1)

    def _show_panel_for_phase(self, phase: WorkflowPhase) -> None:
        """Create and show the appropriate panel for a workflow phase."""
        # Destroy current panel if exists
        if self.current_panel:
            self.main_sizer.Detach(self.current_panel)
            self.current_panel.Destroy()
            self.current_panel = None

        # Create panel based on phase
        # For now, create a placeholder panel
        # These will be replaced with actual panel implementations
        self.current_panel = self._create_placeholder_panel(phase)

        # Add to sizer
        self.main_sizer.Add(self.current_panel, 1, wx.EXPAND | wx.ALL, 5)
        self.main_sizer.Layout()
        self.panel_container.Layout()

        # Update status
        self._update_status_bar()

    def _create_placeholder_panel(self, phase: WorkflowPhase) -> wx.Panel:
        """Create a placeholder panel for development."""
        panel = wx.Panel(self.panel_container)
        sizer = wx.BoxSizer(wx.VERTICAL)

        # Phase title
        title = wx.StaticText(panel, label=self.workflow.phase_display_name)
        title_font = title.GetFont()
        title_font.SetPointSize(18)
        title_font.SetWeight(wx.FONTWEIGHT_BOLD)
        title.SetFont(title_font)
        sizer.Add(title, 0, wx.ALL | wx.ALIGN_CENTER, 20)

        # Description based on phase
        descriptions = {
            WorkflowPhase.FOLDER_SELECTION: "Select folders to scan for duplicates.\n\nDrag and drop folders here or click 'Add Folder' to begin.",
            WorkflowPhase.SCANNING: "Scanning directories for files...",
            WorkflowPhase.ANALYZING: "Analyzing files for duplicates...",
            WorkflowPhase.REVIEW_EXACT: "Review exact duplicate files.\n\nThese files have identical content.",
            WorkflowPhase.REVIEW_SIMILAR_NAMES: "Review files with similar names.\n\nThese may be different versions of the same file.",
            WorkflowPhase.REVIEW_SAME_NAME_DIFF: "Review files with same name but different content.",
            WorkflowPhase.REVIEW_ARCHIVES: "Review archives with identical contents.",
            WorkflowPhase.SUMMARY: "Review your selections before deletion.",
            WorkflowPhase.DELETING: "Deleting selected files...",
            WorkflowPhase.COMPLETE: "Scan complete!",
        }

        desc = wx.StaticText(panel, label=descriptions.get(phase, ""))
        desc.Wrap(400)
        sizer.Add(desc, 0, wx.ALL | wx.ALIGN_CENTER, 10)

        # Navigation buttons
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)

        if self.workflow.can_transition(PhaseTransition.PREVIOUS):
            back_btn = wx.Button(panel, label="< Back")
            back_btn.Bind(wx.EVT_BUTTON, self._on_back)
            btn_sizer.Add(back_btn, 0, wx.ALL, 5)

        if self.workflow.can_transition(PhaseTransition.SKIP):
            skip_btn = wx.Button(panel, label="Skip")
            skip_btn.Bind(wx.EVT_BUTTON, self._on_skip)
            btn_sizer.Add(skip_btn, 0, wx.ALL, 5)

        if self.workflow.can_transition(PhaseTransition.NEXT):
            next_label = "Start Scan" if phase == WorkflowPhase.FOLDER_SELECTION else "Next >"
            if phase == WorkflowPhase.SUMMARY:
                next_label = "Delete Selected"
            elif phase == WorkflowPhase.COMPLETE:
                next_label = None

            if next_label:
                next_btn = wx.Button(panel, label=next_label)
                next_btn.Bind(wx.EVT_BUTTON, self._on_next)
                btn_sizer.Add(next_btn, 0, wx.ALL, 5)

        if phase == WorkflowPhase.COMPLETE:
            restart_btn = wx.Button(panel, label="New Scan")
            restart_btn.Bind(wx.EVT_BUTTON, self._on_restart)
            btn_sizer.Add(restart_btn, 0, wx.ALL, 5)

        sizer.Add(btn_sizer, 0, wx.ALL | wx.ALIGN_CENTER, 20)

        panel.SetSizer(sizer)
        return panel

    def _on_phase_change(self, old_phase: WorkflowPhase, new_phase: WorkflowPhase) -> None:
        """Handle workflow phase change."""
        self._show_panel_for_phase(new_phase)

    def _on_back(self, event: wx.CommandEvent) -> None:
        """Handle back button click."""
        self.workflow.transition(PhaseTransition.PREVIOUS)

    def _on_next(self, event: wx.CommandEvent) -> None:
        """Handle next button click."""
        self.workflow.transition(PhaseTransition.NEXT)

    def _on_skip(self, event: wx.CommandEvent) -> None:
        """Handle skip button click."""
        self.workflow.transition(PhaseTransition.SKIP)

    def _on_restart(self, event: wx.CommandEvent) -> None:
        """Handle restart button click."""
        self.workflow.transition(PhaseTransition.RESTART)

    def _on_new_scan(self, event: wx.CommandEvent) -> None:
        """Handle File > New Scan."""
        if self.workflow.current_phase != WorkflowPhase.FOLDER_SELECTION:
            # Confirm if scan in progress
            if wx.MessageBox(
                "Start a new scan? Current progress will be lost.",
                "New Scan",
                wx.YES_NO | wx.ICON_QUESTION
            ) == wx.YES:
                self.workflow.transition(PhaseTransition.RESTART)

    def _on_settings(self, event: wx.CommandEvent) -> None:
        """Handle File > Settings."""
        # TODO: Implement settings dialog
        wx.MessageBox("Settings dialog not yet implemented.", "Settings")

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
