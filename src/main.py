"""Main entry point for Duplicate File Finder application."""

import argparse
import sys
from pathlib import Path
from typing import Optional


def run_gui() -> int:
    """Launch the wxPython GUI application."""
    try:
        from .gui.app import DuplicateFinderApp
        app = DuplicateFinderApp()
        app.MainLoop()
        return 0
    except ImportError as e:
        print(f"Error: Could not import GUI components: {e}")
        print("Make sure wxPython is installed: pip install wxPython")
        return 1


def run_cli(paths: list[Path], verbose: bool = False) -> int:
    """
    Run a quick command-line scan for testing.

    This is a simplified CLI for development/testing purposes.
    The main application uses the GUI.
    """
    from datetime import datetime
    from uuid import uuid4

    from .core.comparator import DuplicateComparator
    from .core.scanner import DirectoryScanner
    from .models.scan_result import ScanResult
    from .models.workflow_state import ScanOptions

    print(f"Scanning {len(paths)} path(s)...")

    # Create scanner and scan
    options = ScanOptions()
    scanner = DirectoryScanner(paths, options)

    def scan_progress(count: int, path: str) -> None:
        if verbose or count % 100 == 0:
            print(f"\rScanned {count} files...", end="", flush=True)

    files = scanner.scan(progress_callback=scan_progress)
    print(f"\rFound {len(files)} files")

    if scanner.errors:
        print(f"Encountered {len(scanner.errors)} errors during scan")

    # Run comparator
    print("\nAnalyzing for duplicates...")
    comparator = DuplicateComparator(options=options)

    def compare_progress(phase: str, current: int, total: int, msg: str) -> None:
        if verbose:
            print(f"  [{phase}] {msg}")

    result = ScanResult(
        scan_id=str(uuid4()),
        scan_time=datetime.now(),
        scanned_paths=paths,
        total_files_scanned=len(files),
        total_size_scanned=sum(f.size for f in files),
        all_files=files,
    )

    result = comparator.run_full_analysis(files, result, progress_callback=compare_progress)

    # Print results
    print("\n" + "=" * 50)
    print("SCAN RESULTS")
    print("=" * 50)

    stats = result.summary_stats
    print(f"Total files scanned: {stats['total_files_scanned']}")
    print(f"Total size scanned: {_format_size(stats['total_size_scanned'])}")
    print(f"Duplicate groups found: {stats['total_duplicate_groups']}")
    print(f"Potential space savings: {_format_size(stats['total_potential_savings'])}")

    if result.exact_duplicates:
        print(f"\nExact duplicates: {len(result.exact_duplicates)} groups")
        for i, group in enumerate(result.exact_duplicates[:5]):  # Show first 5
            print(f"  Group {i+1}: {len(group.files)} files, {_format_size(group.potential_savings)} savings")
            for f in group.files[:3]:
                print(f"    - {f.path}")
            if len(group.files) > 3:
                print(f"    ... and {len(group.files) - 3} more")

    if result.similar_names:
        print(f"\nSimilar names: {len(result.similar_names)} groups")

    if result.same_name_diff_content:
        print(f"\nSame name, different content: {len(result.same_name_diff_content)} groups")

    if result.archive_duplicates:
        print(f"\nArchive duplicates: {len(result.archive_duplicates)} groups")

    if result.errors:
        print(f"\nErrors encountered: {len(result.errors)}")

    return 0


def _format_size(size: int) -> str:
    """Format bytes as human-readable size."""
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size < 1024:
            return f"{size:.1f} {unit}" if unit != 'B' else f"{size} {unit}"
        size /= 1024
    return f"{size:.1f} PB"


def main(args: Optional[list[str]] = None) -> int:
    """
    Main entry point.

    Args:
        args: Command line arguments (uses sys.argv if None)

    Returns:
        Exit code (0 = success)
    """
    parser = argparse.ArgumentParser(
        prog="dupfinder",
        description="Find and manage duplicate files",
    )

    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Paths to scan (launches GUI if not provided)",
    )

    parser.add_argument(
        "--cli",
        action="store_true",
        help="Run in CLI mode (no GUI)",
    )

    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Verbose output",
    )

    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 1.0.0",
    )

    parsed = parser.parse_args(args)

    # If paths provided with --cli, run CLI mode
    if parsed.paths and parsed.cli:
        return run_cli(parsed.paths, parsed.verbose)

    # Otherwise launch GUI
    return run_gui()


if __name__ == "__main__":
    sys.exit(main())
