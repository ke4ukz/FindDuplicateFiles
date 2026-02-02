"""Cross-platform volume identification utilities.

This module provides functionality to identify storage volumes/drives
by their unique identifiers (UUID, serial number, GUID) across different
operating systems.
"""

import os
import platform
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class VolumeInfo:
    """Platform-agnostic volume information."""

    volume_id: str  # Unique identifier (UUID, serial, GUID)
    mount_point: Path
    label: Optional[str] = None
    filesystem: Optional[str] = None
    total_size: Optional[int] = None
    free_size: Optional[int] = None

    def __post_init__(self) -> None:
        """Ensure mount_point is a Path object."""
        if isinstance(self.mount_point, str):
            self.mount_point = Path(self.mount_point)


class VolumeIdentifier:
    """Cross-platform volume identification.

    Retrieves unique volume identifiers on macOS, Windows, and Linux.
    Falls back to mount point path if unique ID cannot be determined.
    """

    def __init__(self) -> None:
        self._platform = platform.system()
        self._volume_cache: dict[Path, VolumeInfo] = {}

    def get_volume_for_path(self, path: Path) -> Optional[VolumeInfo]:
        """Get volume information for a given path.

        Args:
            path: Any path on the volume

        Returns:
            VolumeInfo with volume details, or None if detection fails
        """
        path = path.resolve()
        mount_point = self._find_mount_point(path)

        # Check cache first
        if mount_point in self._volume_cache:
            return self._volume_cache[mount_point]

        # Get volume info based on platform
        if self._platform == "Darwin":
            info = self._get_volume_macos(mount_point)
        elif self._platform == "Windows":
            info = self._get_volume_windows(mount_point)
        else:
            info = self._get_volume_linux(mount_point)

        if info:
            self._volume_cache[mount_point] = info

        return info

    def _find_mount_point(self, path: Path) -> Path:
        """Find the mount point containing a path.

        Args:
            path: Path to find mount point for

        Returns:
            The mount point path
        """
        path = path.resolve()

        if self._platform == "Windows":
            # On Windows, the mount point is typically the drive root (C:\)
            # or a mounted folder
            if path.drive:
                return Path(path.drive + "\\")
            return path

        # On Unix-like systems, walk up until we find a mount point
        while path != path.parent:
            if path.is_mount():
                return path
            path = path.parent

        return path  # Root

    def _get_volume_macos(self, mount_point: Path) -> Optional[VolumeInfo]:
        """Get volume info on macOS using diskutil.

        Uses diskutil to retrieve the Volume UUID, which is a stable
        identifier for the volume even if mounted at different locations.

        Args:
            mount_point: The volume's mount point

        Returns:
            VolumeInfo or None if detection fails
        """
        try:
            result = subprocess.run(
                ["diskutil", "info", str(mount_point)],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode != 0:
                return self._fallback_volume_info(mount_point)

            output = result.stdout
            volume_id = None
            label = None
            filesystem = None
            total_size = None
            free_size = None

            for line in output.splitlines():
                line = line.strip()

                # Try Volume UUID first (most reliable)
                if line.startswith("Volume UUID:"):
                    volume_id = line.split(":", 1)[1].strip()
                # Fall back to Disk / Partition UUID
                elif line.startswith("Disk / Partition UUID:") and not volume_id:
                    volume_id = line.split(":", 1)[1].strip()
                elif line.startswith("Volume Name:"):
                    label = line.split(":", 1)[1].strip()
                    if label == "Not applicable":
                        label = None
                elif line.startswith("File System Personality:"):
                    filesystem = line.split(":", 1)[1].strip()
                elif line.startswith("Container Total Space:") or line.startswith(
                    "Total Size:"
                ):
                    # Parse size like "499.9 GB (499898105856 Bytes)"
                    size_str = line.split(":", 1)[1].strip()
                    if "(" in size_str and "Bytes)" in size_str:
                        bytes_str = size_str.split("(")[1].split()[0]
                        try:
                            total_size = int(bytes_str)
                        except ValueError:
                            pass
                elif line.startswith("Container Free Space:") or line.startswith(
                    "Volume Free Space:"
                ):
                    size_str = line.split(":", 1)[1].strip()
                    if "(" in size_str and "Bytes)" in size_str:
                        bytes_str = size_str.split("(")[1].split()[0]
                        try:
                            free_size = int(bytes_str)
                        except ValueError:
                            pass

            if not volume_id:
                return self._fallback_volume_info(mount_point)

            return VolumeInfo(
                volume_id=volume_id,
                mount_point=mount_point,
                label=label,
                filesystem=filesystem,
                total_size=total_size,
                free_size=free_size,
            )

        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            return self._fallback_volume_info(mount_point)

    def _get_volume_windows(self, mount_point: Path) -> Optional[VolumeInfo]:
        """Get volume info on Windows using ctypes or wmic.

        Uses Windows API to get volume serial number and GUID.

        Args:
            mount_point: The drive root (e.g., C:\\)

        Returns:
            VolumeInfo or None if detection fails
        """
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.windll.kernel32

            # Get volume information (label and serial number)
            volume_name = ctypes.create_unicode_buffer(256)
            serial_number = wintypes.DWORD()
            max_component = wintypes.DWORD()
            file_system_flags = wintypes.DWORD()
            file_system = ctypes.create_unicode_buffer(256)

            root_path = str(mount_point)
            if not root_path.endswith("\\"):
                root_path += "\\"

            result = kernel32.GetVolumeInformationW(
                root_path,
                volume_name,
                256,
                ctypes.byref(serial_number),
                ctypes.byref(max_component),
                ctypes.byref(file_system_flags),
                file_system,
                256,
            )

            if not result:
                return self._fallback_volume_info(mount_point)

            # Try to get Volume GUID (more unique than serial)
            guid_buffer = ctypes.create_unicode_buffer(50)
            guid_result = kernel32.GetVolumeNameForVolumeMountPointW(
                root_path, guid_buffer, 50
            )

            if guid_result and guid_buffer.value:
                # Extract GUID from path like \\?\Volume{GUID}\
                volume_id = guid_buffer.value
                # Clean up the GUID format
                if volume_id.startswith("\\\\?\\Volume{"):
                    volume_id = volume_id[11:-2]  # Extract just the GUID
            else:
                # Fall back to serial number
                volume_id = f"SERIAL-{serial_number.value:08X}"

            # Get disk space
            free_bytes = ctypes.c_ulonglong()
            total_bytes = ctypes.c_ulonglong()
            kernel32.GetDiskFreeSpaceExW(
                root_path, None, ctypes.byref(total_bytes), ctypes.byref(free_bytes)
            )

            return VolumeInfo(
                volume_id=volume_id,
                mount_point=mount_point,
                label=volume_name.value if volume_name.value else None,
                filesystem=file_system.value if file_system.value else None,
                total_size=total_bytes.value if total_bytes.value else None,
                free_size=free_bytes.value if free_bytes.value else None,
            )

        except (ImportError, AttributeError, OSError):
            # ctypes not available or API call failed
            return self._get_volume_windows_wmic(mount_point)

    def _get_volume_windows_wmic(self, mount_point: Path) -> Optional[VolumeInfo]:
        """Fallback Windows volume detection using wmic.

        Args:
            mount_point: The drive root

        Returns:
            VolumeInfo or None if detection fails
        """
        try:
            drive_letter = str(mount_point).rstrip("\\")

            result = subprocess.run(
                [
                    "wmic",
                    "volume",
                    "where",
                    f"DriveLetter='{drive_letter}'",
                    "get",
                    "DeviceID,Label,FileSystem,Capacity,FreeSpace",
                    "/format:csv",
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode != 0:
                return self._fallback_volume_info(mount_point)

            # Parse CSV output
            lines = [l for l in result.stdout.strip().splitlines() if l.strip()]
            if len(lines) < 2:
                return self._fallback_volume_info(mount_point)

            # Header is first non-empty line, data is second
            headers = lines[0].split(",")
            values = lines[1].split(",")

            if len(headers) != len(values):
                return self._fallback_volume_info(mount_point)

            data = dict(zip(headers, values))

            volume_id = data.get("DeviceID", "")
            if volume_id.startswith("\\\\?\\Volume{"):
                volume_id = volume_id[11:-2]

            return VolumeInfo(
                volume_id=volume_id or self._generate_fallback_id(mount_point),
                mount_point=mount_point,
                label=data.get("Label") or None,
                filesystem=data.get("FileSystem") or None,
                total_size=int(data["Capacity"]) if data.get("Capacity") else None,
                free_size=int(data["FreeSpace"]) if data.get("FreeSpace") else None,
            )

        except (subprocess.TimeoutExpired, FileNotFoundError, OSError, ValueError):
            return self._fallback_volume_info(mount_point)

    def _get_volume_linux(self, mount_point: Path) -> Optional[VolumeInfo]:
        """Get volume info on Linux using findmnt and blkid.

        Args:
            mount_point: The volume's mount point

        Returns:
            VolumeInfo or None if detection fails
        """
        try:
            # First, get the device for this mount point
            result = subprocess.run(
                ["findmnt", "-n", "-o", "SOURCE", str(mount_point)],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode != 0 or not result.stdout.strip():
                return self._fallback_volume_info(mount_point)

            device = result.stdout.strip()

            # Handle device mapper and other special cases
            if device.startswith("/dev/mapper/") or "[" in device:
                # For LVM or btrfs subvolumes, use lsblk
                return self._get_volume_linux_lsblk(mount_point, device)

            # Get UUID using blkid
            result = subprocess.run(
                ["blkid", device, "-s", "UUID", "-o", "value"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            volume_id = result.stdout.strip() if result.returncode == 0 else None

            # Get filesystem type
            result = subprocess.run(
                ["blkid", device, "-s", "TYPE", "-o", "value"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            filesystem = result.stdout.strip() if result.returncode == 0 else None

            # Get label
            result = subprocess.run(
                ["blkid", device, "-s", "LABEL", "-o", "value"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            label = result.stdout.strip() if result.returncode == 0 else None

            # Get disk space using statvfs
            total_size = None
            free_size = None
            try:
                statvfs = os.statvfs(mount_point)
                total_size = statvfs.f_blocks * statvfs.f_frsize
                free_size = statvfs.f_bavail * statvfs.f_frsize
            except OSError:
                pass

            if not volume_id:
                return self._fallback_volume_info(mount_point)

            return VolumeInfo(
                volume_id=volume_id,
                mount_point=mount_point,
                label=label if label else None,
                filesystem=filesystem,
                total_size=total_size,
                free_size=free_size,
            )

        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            return self._fallback_volume_info(mount_point)

    def _get_volume_linux_lsblk(
        self, mount_point: Path, device: str
    ) -> Optional[VolumeInfo]:
        """Get volume info using lsblk for complex device setups.

        Args:
            mount_point: The volume's mount point
            device: The device path

        Returns:
            VolumeInfo or None if detection fails
        """
        try:
            # Use lsblk with JSON output for reliable parsing
            result = subprocess.run(
                ["lsblk", "-J", "-o", "UUID,LABEL,FSTYPE,SIZE", device],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode != 0:
                return self._fallback_volume_info(mount_point)

            import json

            data = json.loads(result.stdout)
            if "blockdevices" not in data or not data["blockdevices"]:
                return self._fallback_volume_info(mount_point)

            dev_info = data["blockdevices"][0]
            volume_id = dev_info.get("uuid")

            if not volume_id:
                return self._fallback_volume_info(mount_point)

            # Get disk space
            total_size = None
            free_size = None
            try:
                statvfs = os.statvfs(mount_point)
                total_size = statvfs.f_blocks * statvfs.f_frsize
                free_size = statvfs.f_bavail * statvfs.f_frsize
            except OSError:
                pass

            return VolumeInfo(
                volume_id=volume_id,
                mount_point=mount_point,
                label=dev_info.get("label"),
                filesystem=dev_info.get("fstype"),
                total_size=total_size,
                free_size=free_size,
            )

        except (
            subprocess.TimeoutExpired,
            FileNotFoundError,
            OSError,
            json.JSONDecodeError,
        ):
            return self._fallback_volume_info(mount_point)

    def _fallback_volume_info(self, mount_point: Path) -> VolumeInfo:
        """Create fallback volume info when detection fails.

        Uses a hash of the mount point path as the volume ID.
        This is not ideal for persistence but allows the system to function.

        Args:
            mount_point: The volume's mount point

        Returns:
            VolumeInfo with fallback ID
        """
        return VolumeInfo(
            volume_id=self._generate_fallback_id(mount_point),
            mount_point=mount_point,
            label=mount_point.name if mount_point.name else None,
            filesystem=None,
            total_size=None,
            free_size=None,
        )

    def _generate_fallback_id(self, mount_point: Path) -> str:
        """Generate a fallback volume ID from mount point.

        Args:
            mount_point: The volume's mount point

        Returns:
            A fallback ID string
        """
        import hashlib

        path_hash = hashlib.md5(str(mount_point).encode()).hexdigest()[:16]
        return f"FALLBACK-{path_hash}"

    def list_mounted_volumes(self) -> list[VolumeInfo]:
        """List all currently mounted volumes.

        Returns:
            List of VolumeInfo for all mounted volumes
        """
        if self._platform == "Darwin":
            return self._list_volumes_macos()
        elif self._platform == "Windows":
            return self._list_volumes_windows()
        else:
            return self._list_volumes_linux()

    def _list_volumes_macos(self) -> list[VolumeInfo]:
        """List mounted volumes on macOS."""
        volumes = []
        volumes_dir = Path("/Volumes")

        if volumes_dir.exists():
            for entry in volumes_dir.iterdir():
                if entry.is_mount() or entry.is_dir():
                    info = self.get_volume_for_path(entry)
                    if info:
                        volumes.append(info)

        # Also check root
        root_info = self.get_volume_for_path(Path("/"))
        if root_info and root_info not in volumes:
            volumes.append(root_info)

        return volumes

    def _list_volumes_windows(self) -> list[VolumeInfo]:
        """List mounted volumes on Windows."""
        volumes = []

        # Check drive letters A-Z
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            drive = Path(f"{letter}:\\")
            if drive.exists():
                info = self.get_volume_for_path(drive)
                if info:
                    volumes.append(info)

        return volumes

    def _list_volumes_linux(self) -> list[VolumeInfo]:
        """List mounted volumes on Linux."""
        volumes = []

        try:
            # Use findmnt to list all mount points
            result = subprocess.run(
                ["findmnt", "-n", "-o", "TARGET", "-t", "ext4,ext3,xfs,btrfs,ntfs,vfat"],
                capture_output=True,
                text=True,
                timeout=10,
            )

            if result.returncode == 0:
                for line in result.stdout.strip().splitlines():
                    mount_point = Path(line.strip())
                    if mount_point.exists():
                        info = self.get_volume_for_path(mount_point)
                        if info:
                            volumes.append(info)

        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            # Fallback: check common mount points
            for mount_dir in ["/", "/home", "/mnt", "/media"]:
                mount_path = Path(mount_dir)
                if mount_path.exists() and mount_path.is_mount():
                    info = self.get_volume_for_path(mount_path)
                    if info:
                        volumes.append(info)

        return volumes

    def find_volume_mount_point(self, volume_id: str) -> Optional[Path]:
        """Find current mount point for a known volume ID.

        Scans all mounted volumes to find one matching the given ID.

        Args:
            volume_id: The volume's unique identifier

        Returns:
            Mount point path if found, None otherwise
        """
        for volume in self.list_mounted_volumes():
            if volume.volume_id == volume_id:
                return volume.mount_point
        return None

    def get_relative_path(self, absolute_path: Path, volume_info: VolumeInfo) -> str:
        """Get path relative to volume mount point.

        Args:
            absolute_path: The full file path
            volume_info: Volume information

        Returns:
            Path string relative to mount point
        """
        absolute_path = absolute_path.resolve()
        try:
            return str(absolute_path.relative_to(volume_info.mount_point))
        except ValueError:
            # Path is not under this mount point
            return str(absolute_path)

    def resolve_path(self, volume_id: str, relative_path: str) -> Optional[Path]:
        """Resolve a relative path to absolute using current mount point.

        Args:
            volume_id: The volume's unique identifier
            relative_path: Path relative to volume root

        Returns:
            Absolute path if volume is mounted, None otherwise
        """
        mount_point = self.find_volume_mount_point(volume_id)
        if mount_point:
            return mount_point / relative_path
        return None

    def clear_cache(self) -> None:
        """Clear the volume info cache."""
        self._volume_cache.clear()
