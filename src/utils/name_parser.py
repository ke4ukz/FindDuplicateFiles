"""File name parser for detecting revision suffixes and similar names."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Pattern, Tuple


@dataclass
class ParsedName:
    """Result of parsing a filename for revision information."""

    base_name: str              # Name without extension and revision suffix
    suffix: Optional[str]       # The revision suffix if found (e.g., " (1)", "_v2")
    extension: str              # File extension (including the dot)
    original_name: str          # Original filename for reference

    @property
    def canonical_name(self) -> str:
        """Get canonical name for grouping (base_name + extension, lowercase)."""
        return f"{self.base_name}{self.extension}".lower()

    @property
    def has_revision(self) -> bool:
        """Check if a revision suffix was detected."""
        return self.suffix is not None


class NameParser:
    """
    Parse file names to identify revision suffixes.

    Recognized patterns:
    - macOS Finder: " copy", " copy 2", " Copy (2)"
    - Windows Explorer: " (1)", " (2)", ...
    - Manual versioning: "_v1", "_v2", "_V2", "-v1"
    - Alternative numbering: "-1", "-2", "_1", "_2"
    - Common descriptors: "_backup", "_old", "_new", "_final", "_draft"
    - Date stamps: "_YYYY-MM-DD", "_YYYYMMDD"
    """

    # Suffix patterns ordered by specificity (most specific first)
    # Each tuple: (pattern, group_name_for_suffix)
    SUFFIX_PATTERNS: List[Tuple[str, str]] = [
        # macOS Finder copy patterns
        (r'(?P<suffix>\s+[Cc]opy(?:\s+\d+)?)', 'suffix'),
        (r'(?P<suffix>\s+[Cc]opy\s*\(\d+\))', 'suffix'),

        # Windows Explorer copy patterns
        (r'(?P<suffix>\s+\(\d+\))', 'suffix'),
        (r'(?P<suffix>\s+-\s+[Cc]opy)', 'suffix'),

        # Version patterns (explicit)
        (r'(?P<suffix>[_-][vV]\d+(?:\.\d+)*)', 'suffix'),
        (r'(?P<suffix>\s+[vV]\d+(?:\.\d+)*)', 'suffix'),

        # Revision patterns
        (r'(?P<suffix>[_-][rR]ev?\d+)', 'suffix'),
        (r'(?P<suffix>[_-][rR]evision\s*\d+)', 'suffix'),

        # Simple numbering at end
        (r'(?P<suffix>[_-]\d+)(?=\.[^.]+$|$)', 'suffix'),  # file_1.txt, file-2.txt
        (r'(?P<suffix>\s+\d+)(?=\.[^.]+$|$)', 'suffix'),   # file 1.txt

        # Common descriptors
        (r'(?P<suffix>[_-](?:backup|bak|old|new|final|draft|temp|tmp|orig|original))', 'suffix'),
        (r'(?P<suffix>\s+(?:backup|bak|old|new|final|draft|temp|tmp|orig|original))', 'suffix'),

        # Date patterns (ISO format)
        (r'(?P<suffix>[_-]\d{4}-\d{2}-\d{2}(?:[_-]\d{2}[_-]\d{2}(?:[_-]\d{2})?)?)', 'suffix'),
        # Date patterns (compact)
        (r'(?P<suffix>[_-]\d{8}(?:\d{4,6})?)', 'suffix'),

        # Parenthetical version/copy at end
        (r'(?P<suffix>\s*\([^)]*(?:copy|version|v\d|rev)[^)]*\))', 'suffix'),
    ]

    def __init__(self):
        """Initialize parser with compiled patterns."""
        self._compiled_patterns: List[Tuple[Pattern, str]] = [
            (re.compile(pattern, re.IGNORECASE), group)
            for pattern, group in self.SUFFIX_PATTERNS
        ]

    def parse(self, filename: str) -> ParsedName:
        """
        Parse a filename into its components.

        Args:
            filename: The filename to parse (without directory path)

        Returns:
            ParsedName with base_name, suffix, and extension
        """
        # Split extension
        name, ext = self._split_extension(filename)

        # Try each pattern to find a suffix
        for pattern, group in self._compiled_patterns:
            # Search from the end of the name
            match = pattern.search(name)
            if match:
                suffix = match.group(group)
                # Remove suffix from name
                start, end = match.span()
                base = name[:start] + name[end:]
                base = base.strip()

                # If base is empty, the "suffix" was actually the whole name
                if not base:
                    continue

                return ParsedName(
                    base_name=base,
                    suffix=suffix,
                    extension=ext,
                    original_name=filename
                )

        # No suffix found
        return ParsedName(
            base_name=name,
            suffix=None,
            extension=ext,
            original_name=filename
        )

    def _split_extension(self, filename: str) -> Tuple[str, str]:
        """
        Split filename into name and extension.

        Handles compound extensions like .tar.gz
        """
        # Common compound extensions
        compound_extensions = {
            '.tar.gz', '.tar.bz2', '.tar.xz', '.tar.lz', '.tar.lzma',
            '.tar.zst', '.tar.Z',
        }

        lower_name = filename.lower()
        for compound in compound_extensions:
            if lower_name.endswith(compound):
                ext_len = len(compound)
                return filename[:-ext_len], filename[-ext_len:]

        # Standard single extension
        path = Path(filename)
        ext = path.suffix
        name = path.stem

        return name, ext

    def get_base_name(self, filename: str) -> str:
        """
        Get the canonical base name for grouping similar files.

        Returns lowercase base_name + extension.
        """
        parsed = self.parse(filename)
        return parsed.canonical_name

    def are_similar_names(self, name1: str, name2: str) -> bool:
        """
        Check if two filenames are similar (same base name).

        Args:
            name1: First filename
            name2: Second filename

        Returns:
            True if the files have the same canonical base name
        """
        return self.get_base_name(name1) == self.get_base_name(name2)

    def group_by_base_name(self, filenames: List[str]) -> dict[str, List[str]]:
        """
        Group filenames by their canonical base name.

        Args:
            filenames: List of filenames to group

        Returns:
            Dict mapping canonical base name to list of original filenames
        """
        groups: dict[str, List[str]] = {}
        for filename in filenames:
            base = self.get_base_name(filename)
            if base not in groups:
                groups[base] = []
            groups[base].append(filename)
        return groups


# Module-level singleton for convenience
_default_parser: Optional[NameParser] = None


def get_parser() -> NameParser:
    """Get the default NameParser instance."""
    global _default_parser
    if _default_parser is None:
        _default_parser = NameParser()
    return _default_parser


def parse_filename(filename: str) -> ParsedName:
    """Parse a filename using the default parser."""
    return get_parser().parse(filename)


def get_base_name(filename: str) -> str:
    """Get the canonical base name using the default parser."""
    return get_parser().get_base_name(filename)


def are_similar_names(name1: str, name2: str) -> bool:
    """Check if two filenames are similar using the default parser."""
    return get_parser().are_similar_names(name1, name2)
