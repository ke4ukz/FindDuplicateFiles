"""Glob pattern matching for user-specified file filters."""

import fnmatch
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Set


@dataclass
class GlobMatcher:
    """
    Match file paths against user-specified glob patterns.

    Supports standard glob syntax:
    - * matches any characters except path separator
    - ? matches exactly one character
    - [seq] matches any character in seq
    - [!seq] matches any character not in seq
    - ** matches any path segments (when enabled)

    Patterns can be:
    - Simple filename patterns: *.txt, file???.ext
    - Path patterns: src/*.py, **/test_*.py
    - Extension lists: .txt, .doc (treated as *.txt, *.doc)
    """

    include_patterns: List[str] = field(default_factory=list)
    exclude_patterns: List[str] = field(default_factory=list)

    # Compiled patterns (created on first use)
    _compiled_include: Optional[List[re.Pattern]] = field(default=None, repr=False)
    _compiled_exclude: Optional[List[re.Pattern]] = field(default=None, repr=False)

    def __post_init__(self):
        """Normalize patterns on creation."""
        self.include_patterns = [
            self._normalize_pattern(p) for p in self.include_patterns
        ]
        self.exclude_patterns = [
            self._normalize_pattern(p) for p in self.exclude_patterns
        ]
        self._compiled_include = None
        self._compiled_exclude = None

    def _normalize_pattern(self, pattern: str) -> str:
        """
        Normalize a pattern string.

        - Strip whitespace
        - Convert bare extensions (.txt) to glob (*.txt)
        - Normalize path separators
        """
        pattern = pattern.strip()

        # Handle bare extensions
        if pattern.startswith('.') and '/' not in pattern and '\\' not in pattern:
            if '*' not in pattern and '?' not in pattern:
                pattern = f'*{pattern}'

        # Normalize path separators to forward slash
        pattern = pattern.replace('\\', '/')

        return pattern

    def _compile_patterns(self) -> None:
        """Compile glob patterns to regex for efficient matching."""
        if self._compiled_include is None:
            self._compiled_include = [
                self._glob_to_regex(p) for p in self.include_patterns
            ]
        if self._compiled_exclude is None:
            self._compiled_exclude = [
                self._glob_to_regex(p) for p in self.exclude_patterns
            ]

    def _glob_to_regex(self, pattern: str) -> re.Pattern:
        """
        Convert a glob pattern to a compiled regex.

        Handles ** for recursive matching.
        """
        # Escape regex special chars except glob chars
        regex_pattern = ""
        i = 0
        while i < len(pattern):
            c = pattern[i]

            if c == '*':
                # Check for **
                if i + 1 < len(pattern) and pattern[i + 1] == '*':
                    # ** matches anything including path separators
                    regex_pattern += '.*'
                    i += 2
                    # Skip trailing slash if present
                    if i < len(pattern) and pattern[i] == '/':
                        regex_pattern += '/?'
                        i += 1
                else:
                    # * matches anything except path separator
                    regex_pattern += '[^/]*'
                    i += 1
            elif c == '?':
                regex_pattern += '[^/]'
                i += 1
            elif c == '[':
                # Find the closing bracket
                j = i + 1
                if j < len(pattern) and pattern[j] == '!':
                    j += 1
                if j < len(pattern) and pattern[j] == ']':
                    j += 1
                while j < len(pattern) and pattern[j] != ']':
                    j += 1
                if j >= len(pattern):
                    # Unclosed bracket, treat literally
                    regex_pattern += re.escape(c)
                else:
                    bracket_content = pattern[i:j + 1]
                    # Convert [!...] to [^...]
                    if bracket_content.startswith('[!'):
                        bracket_content = '[^' + bracket_content[2:]
                    regex_pattern += bracket_content
                    i = j
                i += 1
            else:
                regex_pattern += re.escape(c)
                i += 1

        return re.compile(f'^{regex_pattern}$', re.IGNORECASE)

    def matches(self, path: Path) -> bool:
        """
        Check if a path matches the filter criteria.

        Logic:
        - If include_patterns is empty, all files are potentially included
        - If include_patterns has patterns, file must match at least one
        - If file matches any exclude_pattern, it's excluded
        - Excluded takes precedence over included

        Args:
            path: File path to check (can be relative or absolute)

        Returns:
            True if the file should be included (passes filter)
        """
        self._compile_patterns()

        # Convert to string with forward slashes for matching
        path_str = str(path).replace('\\', '/')
        name = path.name

        # Check exclusions first
        if self._compiled_exclude:
            for pattern in self._compiled_exclude:
                if pattern.match(name) or pattern.match(path_str):
                    return False

        # If no include patterns, everything (not excluded) is included
        if not self._compiled_include:
            return True

        # Check inclusions
        for pattern in self._compiled_include:
            if pattern.match(name) or pattern.match(path_str):
                return True

        return False

    def matches_filename(self, filename: str) -> bool:
        """
        Check if a filename (without path) matches the filter.

        Args:
            filename: Just the filename to check

        Returns:
            True if the filename passes the filter
        """
        self._compile_patterns()

        # Check exclusions first
        if self._compiled_exclude:
            for pattern in self._compiled_exclude:
                if pattern.match(filename):
                    return False

        # If no include patterns, everything is included
        if not self._compiled_include:
            return True

        # Check inclusions
        for pattern in self._compiled_include:
            if pattern.match(filename):
                return True

        return False

    def add_exclude_pattern(self, pattern: str) -> None:
        """Add an exclusion pattern."""
        normalized = self._normalize_pattern(pattern)
        self.exclude_patterns.append(normalized)
        self._compiled_exclude = None  # Invalidate cache

    def add_include_pattern(self, pattern: str) -> None:
        """Add an inclusion pattern."""
        normalized = self._normalize_pattern(pattern)
        self.include_patterns.append(normalized)
        self._compiled_include = None  # Invalidate cache

    def add_exclude_extensions(self, extensions: Set[str]) -> None:
        """Add multiple extensions to exclude."""
        for ext in extensions:
            if not ext.startswith('.'):
                ext = '.' + ext
            self.add_exclude_pattern(ext)

    @classmethod
    def from_pattern_string(
        cls,
        patterns: str,
        is_exclude: bool = True,
        separator: str = ','
    ) -> 'GlobMatcher':
        """
        Create a GlobMatcher from a string of patterns.

        Args:
            patterns: Comma or newline separated patterns
            is_exclude: If True, patterns are exclusions. If False, inclusions.
            separator: Primary separator character

        Returns:
            Configured GlobMatcher
        """
        # Split by separator and newlines
        pattern_list = []
        for part in patterns.split(separator):
            for line in part.split('\n'):
                line = line.strip()
                if line and not line.startswith('#'):  # Allow comments
                    pattern_list.append(line)

        if is_exclude:
            return cls(exclude_patterns=pattern_list)
        else:
            return cls(include_patterns=pattern_list)

    def is_empty(self) -> bool:
        """Check if matcher has no patterns."""
        return not self.include_patterns and not self.exclude_patterns


def matches_any_pattern(filename: str, patterns: List[str]) -> bool:
    """
    Simple function to check if filename matches any pattern.

    Uses fnmatch for basic glob matching.

    Args:
        filename: The filename to check
        patterns: List of glob patterns

    Returns:
        True if filename matches any pattern
    """
    for pattern in patterns:
        if fnmatch.fnmatch(filename, pattern):
            return True
        # Also try case-insensitive
        if fnmatch.fnmatch(filename.lower(), pattern.lower()):
            return True
    return False


def filter_files_by_extension(
    files: List[Path],
    excluded_extensions: Set[str]
) -> List[Path]:
    """
    Filter a list of files, removing those with excluded extensions.

    Args:
        files: List of file paths
        excluded_extensions: Set of extensions to exclude (with or without dot)

    Returns:
        Filtered list of files
    """
    # Normalize extensions
    normalized = {
        ext.lower() if ext.startswith('.') else f'.{ext.lower()}'
        for ext in excluded_extensions
    }

    return [f for f in files if f.suffix.lower() not in normalized]
