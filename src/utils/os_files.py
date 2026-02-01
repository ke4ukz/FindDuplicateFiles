"""OS-specific system file patterns for filtering."""

import fnmatch
import platform
from pathlib import Path
from typing import Set


# macOS system files
MACOS_SYSTEM_FILES: Set[str] = {
    '.DS_Store',
    '.AppleDouble',
    '.LSOverride',
    '.Spotlight-V100',
    '.Trashes',
    '.fseventsd',
    '.TemporaryItems',
    '.VolumeIcon.icns',
    '.com.apple.timemachine.donotpresent',
    '.AppleDB',
    '.AppleDesktop',
    'Network Trash Folder',
    'Temporary Items',
    '.apdisk',
}

# macOS system file patterns (glob)
MACOS_SYSTEM_PATTERNS: Set[str] = {
    '._*',  # Resource forks
    '.Spotlight-V100',
    '.fseventsd',
}

# Windows system files
WINDOWS_SYSTEM_FILES: Set[str] = {
    'desktop.ini',
    'Thumbs.db',
    'ehthumbs.db',
    'ehthumbs_vista.db',
    'folder.ini',
    'folder.jpg',  # Sometimes auto-generated
    'AlbumArt*.jpg',
    '$RECYCLE.BIN',
    'RECYCLER',
    'System Volume Information',
    'hiberfil.sys',
    'pagefile.sys',
    'swapfile.sys',
    'ntuser.dat',
    'ntuser.ini',
    'ntuser.pol',
    'UsrClass.dat',
}

# Windows system file patterns (glob)
WINDOWS_SYSTEM_PATTERNS: Set[str] = {
    '~$*',  # Office temporary files
    '*.tmp',
    'AlbumArt*',
    'ntuser.*',
    'UsrClass.*',
}

# Linux system files
LINUX_SYSTEM_FILES: Set[str] = {
    '.directory',  # KDE folder settings
    '.Trash-*',
    'lost+found',
}

# Linux system file patterns
LINUX_SYSTEM_PATTERNS: Set[str] = {
    '.Trash-*',
    '*.swp',   # Vim swap files
    '*.swo',
    '*~',      # Backup files
    '.nfs*',   # NFS temp files
}

# Common cross-platform system/temp files
COMMON_SYSTEM_FILES: Set[str] = {
    '.git',
    '.svn',
    '.hg',
    '.bzr',
    'CVS',
}


def get_current_platform_system_files() -> Set[str]:
    """Get system files for the current platform."""
    system = platform.system()

    files = set(COMMON_SYSTEM_FILES)

    if system == "Darwin":
        files.update(MACOS_SYSTEM_FILES)
    elif system == "Windows":
        files.update(WINDOWS_SYSTEM_FILES)
    else:
        files.update(LINUX_SYSTEM_FILES)

    return files


def get_current_platform_patterns() -> Set[str]:
    """Get system file patterns for the current platform."""
    system = platform.system()

    patterns: Set[str] = set()

    if system == "Darwin":
        patterns.update(MACOS_SYSTEM_PATTERNS)
    elif system == "Windows":
        patterns.update(WINDOWS_SYSTEM_PATTERNS)
    else:
        patterns.update(LINUX_SYSTEM_PATTERNS)

    return patterns


def get_all_system_files() -> Set[str]:
    """Get all system files across all platforms."""
    return (
        COMMON_SYSTEM_FILES |
        MACOS_SYSTEM_FILES |
        WINDOWS_SYSTEM_FILES |
        LINUX_SYSTEM_FILES
    )


def get_all_system_patterns() -> Set[str]:
    """Get all system file patterns across all platforms."""
    return (
        MACOS_SYSTEM_PATTERNS |
        WINDOWS_SYSTEM_PATTERNS |
        LINUX_SYSTEM_PATTERNS
    )


def is_system_file(path: Path, cross_platform: bool = True) -> bool:
    """
    Check if a file is an OS system file.

    Args:
        path: Path to check
        cross_platform: If True, check against all platforms' system files.
                       If False, only check current platform.

    Returns:
        True if the file is a system file.
    """
    name = path.name

    # Get system files to check
    if cross_platform:
        system_files = get_all_system_files()
        patterns = get_all_system_patterns()
    else:
        system_files = get_current_platform_system_files()
        patterns = get_current_platform_patterns()

    # Direct name match
    if name in system_files:
        return True

    # Pattern match
    for pattern in patterns:
        if fnmatch.fnmatch(name, pattern):
            return True

    return False


def is_system_directory(path: Path, cross_platform: bool = True) -> bool:
    """
    Check if a directory is an OS system directory that should be skipped.

    Args:
        path: Directory path to check
        cross_platform: If True, check against all platforms.

    Returns:
        True if the directory should be skipped.
    """
    name = path.name

    # System directories
    system_dirs = {
        # Cross-platform
        '.git', '.svn', '.hg', '.bzr', 'CVS',
        # macOS
        '.Spotlight-V100', '.Trashes', '.fseventsd', '.TemporaryItems',
        # Windows
        '$RECYCLE.BIN', 'RECYCLER', 'System Volume Information',
        # Linux
        'lost+found',
    }

    if name in system_dirs:
        return True

    # Pattern match for things like .Trash-1000
    trash_patterns = ['.Trash-*', '$Recycle.Bin']
    for pattern in trash_patterns:
        if fnmatch.fnmatch(name, pattern):
            return True

    return False


def should_skip_path(
    path: Path,
    ignore_os_files: bool = True,
    ignore_dotfiles: bool = False,
    cross_platform: bool = True
) -> bool:
    """
    Determine if a path should be skipped during scanning.

    Args:
        path: Path to check
        ignore_os_files: Skip OS system files
        ignore_dotfiles: Skip all files/folders starting with '.'
        cross_platform: Check all platforms' system files

    Returns:
        True if the path should be skipped.
    """
    name = path.name

    # Check dotfiles
    if ignore_dotfiles and name.startswith('.') and name != '.':
        return True

    # Check OS files
    if ignore_os_files:
        if path.is_dir():
            if is_system_directory(path, cross_platform):
                return True
        else:
            if is_system_file(path, cross_platform):
                return True

    return False
