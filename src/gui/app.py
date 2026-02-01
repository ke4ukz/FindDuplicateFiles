"""wxPython application initialization."""

import wx

from .main_frame import MainFrame


class DuplicateFinderApp(wx.App):
    """
    Main wxPython application class.

    Handles:
    - Application initialization
    - Global exception handling
    - Application lifecycle
    """

    def OnInit(self) -> bool:
        """Initialize the application."""
        # Set app name for config paths
        self.SetAppName("Duplicate File Finder")
        self.SetAppDisplayName("Duplicate File Finder")

        # Create and show main frame
        self.frame = MainFrame(None, title="Duplicate File Finder")
        self.SetTopWindow(self.frame)
        self.frame.Show()

        return True

    def OnExit(self) -> int:
        """Clean up on exit."""
        return 0


def main() -> None:
    """Launch the application."""
    app = DuplicateFinderApp()
    app.MainLoop()


if __name__ == "__main__":
    main()
