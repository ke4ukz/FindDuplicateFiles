"""File preview dialog for viewing file contents before deletion."""

import mimetypes
import wx
from pathlib import Path
from typing import Optional


class FilePreviewDialog(wx.Dialog):
    """
    Dialog for previewing file contents.

    Supports:
    - Text files (displayed in text control)
    - Images (displayed as bitmap)
    - Binary files (hex dump preview)
    """

    MAX_TEXT_SIZE = 1024 * 1024  # 1 MB max for text preview
    MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10 MB max for image preview
    HEX_PREVIEW_SIZE = 4096  # 4 KB for hex preview

    def __init__(self, parent: wx.Window, file_path: Path):
        """
        Initialize the file preview dialog.

        Args:
            parent: Parent window
            file_path: Path to the file to preview
        """
        super().__init__(
            parent,
            title=f"Preview: {file_path.name}",
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
            size=(700, 500),
        )

        self._file_path = file_path
        self._init_ui()
        self._load_preview()
        self.Centre()

    def _init_ui(self) -> None:
        """Create UI components."""
        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # File info header
        info_sizer = wx.BoxSizer(wx.HORIZONTAL)

        path_label = wx.StaticText(self, label="Path:")
        info_sizer.Add(path_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 5)

        self._path_text = wx.TextCtrl(
            self,
            value=str(self._file_path),
            style=wx.TE_READONLY,
        )
        info_sizer.Add(self._path_text, 1, wx.EXPAND)

        main_sizer.Add(info_sizer, 0, wx.EXPAND | wx.ALL, 10)

        # File stats
        stats_sizer = wx.BoxSizer(wx.HORIZONTAL)

        try:
            stat = self._file_path.stat()
            size_text = self._format_size(stat.st_size)
            self._file_size = stat.st_size
        except OSError:
            size_text = "Unknown"
            self._file_size = 0

        size_label = wx.StaticText(self, label=f"Size: {size_text}")
        stats_sizer.Add(size_label, 0, wx.RIGHT, 20)

        mime_type, _ = mimetypes.guess_type(str(self._file_path))
        type_label = wx.StaticText(self, label=f"Type: {mime_type or 'Unknown'}")
        stats_sizer.Add(type_label, 0)

        main_sizer.Add(stats_sizer, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        # Preview area (will be populated by _load_preview)
        self._preview_panel = wx.Panel(self)
        self._preview_sizer = wx.BoxSizer(wx.VERTICAL)
        self._preview_panel.SetSizer(self._preview_sizer)
        main_sizer.Add(self._preview_panel, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 10)

        # Buttons
        btn_sizer = wx.BoxSizer(wx.HORIZONTAL)

        open_btn = wx.Button(self, label="Open in Default App")
        open_btn.Bind(wx.EVT_BUTTON, self._on_open_external)
        btn_sizer.Add(open_btn, 0, wx.RIGHT, 10)

        open_folder_btn = wx.Button(self, label="Show in Folder")
        open_folder_btn.Bind(wx.EVT_BUTTON, self._on_show_in_folder)
        btn_sizer.Add(open_folder_btn, 0)

        btn_sizer.AddStretchSpacer()

        close_btn = wx.Button(self, wx.ID_CLOSE, "Close")
        close_btn.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
        btn_sizer.Add(close_btn, 0)

        main_sizer.Add(btn_sizer, 0, wx.EXPAND | wx.ALL, 10)

        self.SetSizer(main_sizer)

    def _load_preview(self) -> None:
        """Load and display file preview based on file type."""
        if not self._file_path.exists():
            self._show_error("File not found")
            return

        mime_type, _ = mimetypes.guess_type(str(self._file_path))

        if mime_type and mime_type.startswith("image/"):
            self._load_image_preview()
        elif mime_type and mime_type.startswith("text/"):
            self._load_text_preview()
        elif self._is_text_file():
            self._load_text_preview()
        else:
            self._load_hex_preview()

    def _is_text_file(self) -> bool:
        """Try to determine if file is text by reading first bytes."""
        text_extensions = {
            '.txt', '.md', '.py', '.js', '.ts', '.json', '.xml', '.html',
            '.css', '.yaml', '.yml', '.toml', '.ini', '.cfg', '.conf',
            '.sh', '.bash', '.zsh', '.fish', '.c', '.h', '.cpp', '.hpp',
            '.java', '.rs', '.go', '.rb', '.pl', '.php', '.sql', '.log',
        }

        if self._file_path.suffix.lower() in text_extensions:
            return True

        try:
            with open(self._file_path, 'rb') as f:
                chunk = f.read(1024)
                # Check for null bytes (binary indicator)
                if b'\x00' in chunk:
                    return False
                # Try to decode as UTF-8
                try:
                    chunk.decode('utf-8')
                    return True
                except UnicodeDecodeError:
                    return False
        except OSError:
            return False

    def _load_text_preview(self) -> None:
        """Load text file preview."""
        if self._file_size > self.MAX_TEXT_SIZE:
            truncated = True
            read_size = self.MAX_TEXT_SIZE
        else:
            truncated = False
            read_size = self._file_size

        try:
            with open(self._file_path, 'r', encoding='utf-8', errors='replace') as f:
                content = f.read(read_size)
        except OSError as e:
            self._show_error(f"Could not read file: {e}")
            return

        # Create text control
        text_ctrl = wx.TextCtrl(
            self._preview_panel,
            value=content,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.HSCROLL,
        )
        text_ctrl.SetFont(wx.Font(
            10, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL
        ))

        self._preview_sizer.Add(text_ctrl, 1, wx.EXPAND)

        if truncated:
            truncate_label = wx.StaticText(
                self._preview_panel,
                label=f"(Preview truncated - file is {self._format_size(self._file_size)})"
            )
            truncate_label.SetForegroundColour(wx.Colour(150, 100, 0))
            self._preview_sizer.Add(truncate_label, 0, wx.TOP, 5)

        self._preview_panel.Layout()

    def _load_image_preview(self) -> None:
        """Load image file preview."""
        if self._file_size > self.MAX_IMAGE_SIZE:
            self._show_error(f"Image too large to preview ({self._format_size(self._file_size)})")
            return

        try:
            image = wx.Image(str(self._file_path), wx.BITMAP_TYPE_ANY)
            if not image.IsOk():
                self._show_error("Could not load image")
                return

            # Scale image to fit preview area
            max_width, max_height = 650, 350
            img_width, img_height = image.GetWidth(), image.GetHeight()

            if img_width > max_width or img_height > max_height:
                scale = min(max_width / img_width, max_height / img_height)
                new_width = int(img_width * scale)
                new_height = int(img_height * scale)
                image = image.Scale(new_width, new_height, wx.IMAGE_QUALITY_HIGH)

            bitmap = wx.Bitmap(image)
            static_bitmap = wx.StaticBitmap(self._preview_panel, bitmap=bitmap)

            self._preview_sizer.Add(static_bitmap, 0, wx.ALIGN_CENTER)

            # Image dimensions
            dim_label = wx.StaticText(
                self._preview_panel,
                label=f"Dimensions: {img_width} x {img_height} pixels"
            )
            self._preview_sizer.Add(dim_label, 0, wx.TOP | wx.ALIGN_CENTER, 5)

        except Exception as e:
            self._show_error(f"Could not load image: {e}")

        self._preview_panel.Layout()

    def _load_hex_preview(self) -> None:
        """Load binary file as hex dump preview."""
        try:
            with open(self._file_path, 'rb') as f:
                data = f.read(self.HEX_PREVIEW_SIZE)
        except OSError as e:
            self._show_error(f"Could not read file: {e}")
            return

        # Format as hex dump
        lines = []
        for i in range(0, len(data), 16):
            chunk = data[i:i + 16]
            hex_part = ' '.join(f'{b:02x}' for b in chunk)
            ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
            lines.append(f'{i:08x}  {hex_part:<48}  {ascii_part}')

        content = '\n'.join(lines)

        if self._file_size > self.HEX_PREVIEW_SIZE:
            content += f"\n\n... (showing first {self.HEX_PREVIEW_SIZE} bytes of {self._format_size(self._file_size)})"

        # Create text control
        text_ctrl = wx.TextCtrl(
            self._preview_panel,
            value=content,
            style=wx.TE_MULTILINE | wx.TE_READONLY | wx.HSCROLL,
        )
        text_ctrl.SetFont(wx.Font(
            9, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL
        ))

        self._preview_sizer.Add(text_ctrl, 1, wx.EXPAND)

        binary_label = wx.StaticText(
            self._preview_panel,
            label="Binary file - showing hex dump"
        )
        binary_label.SetForegroundColour(wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT))
        self._preview_sizer.Add(binary_label, 0, wx.TOP, 5)

        self._preview_panel.Layout()

    def _show_error(self, message: str) -> None:
        """Show error message in preview area."""
        error_label = wx.StaticText(self._preview_panel, label=message)
        error_label.SetForegroundColour(wx.Colour(180, 0, 0))
        self._preview_sizer.Add(error_label, 0, wx.ALL, 20)
        self._preview_panel.Layout()

    def _on_open_external(self, event: wx.CommandEvent) -> None:
        """Open file in default application."""
        import subprocess
        import platform

        try:
            system = platform.system()
            if system == "Darwin":
                subprocess.run(["open", str(self._file_path)])
            elif system == "Windows":
                subprocess.run(["start", "", str(self._file_path)], shell=True)
            else:
                subprocess.run(["xdg-open", str(self._file_path)])
        except Exception as e:
            wx.MessageBox(f"Could not open file: {e}", "Error", wx.OK | wx.ICON_ERROR)

    def _on_show_in_folder(self, event: wx.CommandEvent) -> None:
        """Show file in system file manager."""
        import subprocess
        import platform

        try:
            system = platform.system()
            if system == "Darwin":
                subprocess.run(["open", "-R", str(self._file_path)])
            elif system == "Windows":
                subprocess.run(["explorer", "/select,", str(self._file_path)])
            else:
                # Open parent folder on Linux
                subprocess.run(["xdg-open", str(self._file_path.parent)])
        except Exception as e:
            wx.MessageBox(f"Could not open folder: {e}", "Error", wx.OK | wx.ICON_ERROR)

    @staticmethod
    def _format_size(size: int) -> str:
        """Format file size in human-readable form."""
        for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
            if size < 1024:
                return f"{size:.1f} {unit}" if unit != 'B' else f"{size} {unit}"
            size /= 1024
        return f"{size:.1f} PB"
