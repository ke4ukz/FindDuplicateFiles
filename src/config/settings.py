"""User preferences and application settings."""

import json
import os
import platform
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class UserSettings:
    """
    Persisted user preferences.

    Includes scan defaults, filter options, performance settings, and UI state.
    """

    # === Scan Defaults ===
    include_hidden_files: bool = False
    follow_symlinks: bool = False
    default_exclude_patterns: list[str] = field(default_factory=lambda: [
        '.git', '.svn', '.hg',  # Version control
        'node_modules', '__pycache__', '.venv', 'venv',  # Dependencies
        '.idea', '.vscode',  # IDE
    ])

    # === OS System Files (ignored by default) ===
    ignore_os_files: bool = True

    # === Attribute-Based Filters ===
    ignore_dotfiles: bool = False
    ignore_system_files: bool = True  # Windows system attribute

    # === File Type Filters ===
    # Predefined categories
    exclude_binary_executables: bool = False
    exclude_archives_from_scan: bool = False

    # Custom patterns (glob syntax)
    custom_exclude_patterns: list[str] = field(default_factory=list)

    # === Detection Defaults ===
    detect_exact_duplicates: bool = True
    detect_similar_names: bool = True
    detect_same_name_diff_content: bool = True
    detect_archive_duplicates: bool = True

    # === Performance ===
    hash_algorithm: str = "xxh64"  # xxh64, md5, sha256
    large_file_threshold_mb: int = 100
    max_worker_threads: int = 0  # 0 = auto (cpu_count + 4)
    partial_hash_size_kb: int = 4  # Size of partial hash in KB

    # === Deletion ===
    deletion_method: str = "trash"  # trash, permanent
    confirm_before_delete: bool = True

    # === Library Mode (Persistent Database) ===
    library_mode_enabled: bool = False  # Remember last mode choice
    database_path: Optional[str] = None  # Custom location (None = default)
    verify_files_before_delete: bool = True  # Re-check existence before deletion
    stale_file_threshold_days: int = 30  # Re-scan files older than this

    # === UI State ===
    window_width: int = 1200
    window_height: int = 800
    window_x: Optional[int] = None
    window_y: Optional[int] = None
    window_maximized: bool = False
    last_scan_paths: list[str] = field(default_factory=list)
    splitter_position: int = 350

    # === File Type Categories (for UI checkboxes) ===
    @staticmethod
    def get_binary_executable_extensions() -> set[str]:
        """Extensions considered binary executables."""
        return {
            '.exe', '.dll', '.so', '.dylib', '.bin',
            '.com', '.msi', '.app', '.dmg',
            '.o', '.obj', '.a', '.lib',
        }

    @staticmethod
    def get_archive_extensions() -> set[str]:
        """Extensions considered archives."""
        return {
            '.zip', '.tar', '.gz', '.tgz', '.bz2', '.xz',
            '.7z', '.rar', '.jar', '.war', '.ear', '.apk',
            '.iso', '.dmg', '.cab', '.arj', '.lzh',
        }

    @staticmethod
    def get_system_config_extensions() -> set[str]:
        """Extensions considered system/config files."""
        return {
            '.ini', '.cfg', '.conf', '.config',
            '.plist', '.reg', '.inf',
        }

    @classmethod
    def load(cls, config_path: Optional[Path] = None) -> 'UserSettings':
        """Load settings from disk."""
        if config_path is None:
            config_path = cls._default_config_path()

        if config_path.exists():
            try:
                with open(config_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                # Filter out any unknown keys
                valid_keys = {f.name for f in cls.__dataclass_fields__.values()}
                filtered_data = {k: v for k, v in data.items() if k in valid_keys}
                return cls(**filtered_data)
            except (json.JSONDecodeError, TypeError, KeyError):
                # Return defaults if config is corrupted
                return cls()

        return cls()

    def save(self, config_path: Optional[Path] = None) -> None:
        """Persist settings to disk."""
        if config_path is None:
            config_path = self._default_config_path()

        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(asdict(self), f, indent=2)

    @staticmethod
    def _default_config_path() -> Path:
        """Platform-appropriate config location."""
        system = platform.system()

        if system == "Darwin":
            return Path.home() / "Library/Application Support/DuplicateFinder/settings.json"
        elif system == "Windows":
            appdata = os.environ.get('APPDATA', Path.home() / 'AppData/Roaming')
            return Path(appdata) / "DuplicateFinder/settings.json"
        else:
            # Linux and other Unix-like
            xdg_config = os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')
            return Path(xdg_config) / "duplicate-finder/settings.json"

    def add_to_recent_paths(self, path: str, max_recent: int = 10) -> None:
        """Add a path to recent scan paths."""
        if path in self.last_scan_paths:
            self.last_scan_paths.remove(path)
        self.last_scan_paths.insert(0, path)
        self.last_scan_paths = self.last_scan_paths[:max_recent]

    def get_excluded_extensions(self) -> set[str]:
        """Get all extensions that should be excluded based on settings."""
        excluded = set()

        if self.exclude_binary_executables:
            excluded.update(self.get_binary_executable_extensions())

        if self.exclude_archives_from_scan:
            excluded.update(self.get_archive_extensions())

        return excluded

    @property
    def partial_hash_size_bytes(self) -> int:
        """Get partial hash size in bytes."""
        return self.partial_hash_size_kb * 1024

    @property
    def large_file_threshold_bytes(self) -> int:
        """Get large file threshold in bytes."""
        return self.large_file_threshold_mb * 1024 * 1024

    @property
    def effective_worker_count(self) -> int:
        """Get effective worker thread count."""
        if self.max_worker_threads > 0:
            return self.max_worker_threads
        return min(32, (os.cpu_count() or 4) + 4)
