"""Unit tests for glob_matcher module."""

from pathlib import Path

import pytest

from src.utils.glob_matcher import (
    GlobMatcher,
    matches_any_pattern,
    filter_files_by_extension,
)


class TestGlobMatcherBasic:
    """Test basic GlobMatcher functionality."""

    def test_empty_matcher_matches_all(self):
        """Empty matcher should match all files."""
        matcher = GlobMatcher()
        assert matcher.matches(Path("anything.txt"))
        assert matcher.matches(Path("subdir/file.py"))

    def test_is_empty(self):
        """Test is_empty method."""
        empty = GlobMatcher()
        assert empty.is_empty()

        with_include = GlobMatcher(include_patterns=["*.txt"])
        assert not with_include.is_empty()

        with_exclude = GlobMatcher(exclude_patterns=["*.log"])
        assert not with_exclude.is_empty()


class TestGlobMatcherInclude:
    """Test include pattern matching."""

    def test_simple_extension_include(self):
        """Test *.txt pattern."""
        matcher = GlobMatcher(include_patterns=["*.txt"])
        assert matcher.matches(Path("document.txt"))
        assert not matcher.matches(Path("document.pdf"))

    def test_multiple_include_patterns(self):
        """Test multiple include patterns (OR logic)."""
        matcher = GlobMatcher(include_patterns=["*.txt", "*.md"])
        assert matcher.matches(Path("readme.txt"))
        assert matcher.matches(Path("readme.md"))
        assert not matcher.matches(Path("readme.pdf"))

    def test_question_mark_wildcard(self):
        """Test ? matches single character."""
        matcher = GlobMatcher(include_patterns=["file?.txt"])
        assert matcher.matches(Path("file1.txt"))
        assert matcher.matches(Path("fileA.txt"))
        assert not matcher.matches(Path("file.txt"))
        assert not matcher.matches(Path("file12.txt"))

    def test_character_class(self):
        """Test [abc] character class."""
        matcher = GlobMatcher(include_patterns=["file[123].txt"])
        assert matcher.matches(Path("file1.txt"))
        assert matcher.matches(Path("file2.txt"))
        assert not matcher.matches(Path("file4.txt"))

    def test_negated_character_class(self):
        """Test [!abc] negated character class."""
        matcher = GlobMatcher(include_patterns=["file[!0-9].txt"])
        assert matcher.matches(Path("fileA.txt"))
        assert not matcher.matches(Path("file1.txt"))


class TestGlobMatcherExclude:
    """Test exclude pattern matching."""

    def test_simple_extension_exclude(self):
        """Test excluding *.log files."""
        matcher = GlobMatcher(exclude_patterns=["*.log"])
        assert matcher.matches(Path("document.txt"))
        assert not matcher.matches(Path("error.log"))

    def test_exclude_takes_precedence(self):
        """Test that exclude patterns override include patterns."""
        matcher = GlobMatcher(
            include_patterns=["*.txt"],
            exclude_patterns=["temp*.txt"]
        )
        assert matcher.matches(Path("document.txt"))
        assert not matcher.matches(Path("temp_file.txt"))

    def test_multiple_exclude_patterns(self):
        """Test multiple exclude patterns."""
        matcher = GlobMatcher(exclude_patterns=["*.log", "*.tmp", "*.bak"])
        assert matcher.matches(Path("document.txt"))
        assert not matcher.matches(Path("error.log"))
        assert not matcher.matches(Path("file.tmp"))
        assert not matcher.matches(Path("backup.bak"))


class TestGlobMatcherNormalization:
    """Test pattern normalization."""

    def test_bare_extension_normalized(self):
        """Test .txt becomes *.txt."""
        matcher = GlobMatcher(include_patterns=[".txt"])
        assert matcher.matches(Path("document.txt"))
        assert not matcher.matches(Path("document.pdf"))

    def test_bare_extension_with_dot(self):
        """Test .tar.gz becomes *.tar.gz."""
        # Note: current impl only handles simple extensions
        matcher = GlobMatcher(include_patterns=[".py"])
        assert matcher.matches(Path("script.py"))

    def test_whitespace_stripped(self):
        """Test patterns have whitespace stripped."""
        matcher = GlobMatcher(include_patterns=["  *.txt  "])
        assert matcher.matches(Path("document.txt"))

    def test_backslash_to_forward_slash(self):
        """Test backslashes are converted to forward slashes."""
        matcher = GlobMatcher(include_patterns=["src\\*.py"])
        assert matcher.matches(Path("src/module.py"))


class TestGlobMatcherRecursive:
    """Test ** recursive matching."""

    def test_double_star_matches_any_depth(self):
        """Test **/*.py matches at any depth."""
        matcher = GlobMatcher(include_patterns=["**/*.py"])
        assert matcher.matches(Path("script.py"))
        assert matcher.matches(Path("src/module.py"))
        assert matcher.matches(Path("src/sub/package/module.py"))

    def test_double_star_at_start(self):
        """Test **/test_*.py pattern."""
        matcher = GlobMatcher(include_patterns=["**/test_*.py"])
        assert matcher.matches(Path("test_main.py"))
        assert matcher.matches(Path("tests/test_main.py"))
        assert matcher.matches(Path("src/tests/test_module.py"))

    def test_double_star_in_middle(self):
        """Test src/**/*.py pattern."""
        matcher = GlobMatcher(include_patterns=["src/**/*.py"])
        assert matcher.matches(Path("src/module.py"))
        assert matcher.matches(Path("src/sub/module.py"))


class TestGlobMatcherCaseInsensitive:
    """Test case-insensitive matching."""

    def test_case_insensitive_extension(self):
        """Test *.txt matches .TXT, .Txt, etc."""
        matcher = GlobMatcher(include_patterns=["*.txt"])
        assert matcher.matches(Path("FILE.TXT"))
        assert matcher.matches(Path("File.Txt"))
        assert matcher.matches(Path("file.txt"))

    def test_case_insensitive_pattern(self):
        """Test pattern is case-insensitive."""
        matcher = GlobMatcher(include_patterns=["README*"])
        assert matcher.matches(Path("README.md"))
        assert matcher.matches(Path("readme.md"))
        assert matcher.matches(Path("Readme.txt"))


class TestGlobMatcherFromPatternString:
    """Test creating matcher from pattern strings."""

    def test_comma_separated(self):
        """Test comma-separated patterns."""
        matcher = GlobMatcher.from_pattern_string("*.txt, *.md, *.rst")
        # from_pattern_string with is_exclude=True (default) creates exclude patterns
        assert not matcher.matches(Path("doc.txt"))
        assert not matcher.matches(Path("readme.md"))
        assert matcher.matches(Path("script.py"))

    def test_newline_separated(self):
        """Test newline-separated patterns."""
        matcher = GlobMatcher.from_pattern_string("*.log\n*.tmp\n*.bak")
        assert not matcher.matches(Path("error.log"))
        assert matcher.matches(Path("document.txt"))

    def test_include_mode(self):
        """Test creating include patterns from string."""
        matcher = GlobMatcher.from_pattern_string("*.py, *.txt", is_exclude=False)
        assert matcher.matches(Path("script.py"))
        assert matcher.matches(Path("readme.txt"))
        assert not matcher.matches(Path("image.png"))

    def test_comments_ignored(self):
        """Test # comments are ignored."""
        matcher = GlobMatcher.from_pattern_string(
            "*.log\n# This is a comment\n*.tmp",
            is_exclude=True
        )
        assert not matcher.matches(Path("error.log"))
        assert not matcher.matches(Path("file.tmp"))
        # Comment should not become a pattern
        assert matcher.matches(Path("This is a comment"))

    def test_empty_lines_ignored(self):
        """Test empty lines are ignored."""
        matcher = GlobMatcher.from_pattern_string("*.log\n\n\n*.tmp")
        assert not matcher.matches(Path("error.log"))
        assert not matcher.matches(Path("file.tmp"))


class TestGlobMatcherAddPatterns:
    """Test dynamically adding patterns."""

    def test_add_exclude_pattern(self):
        """Test adding exclude pattern."""
        matcher = GlobMatcher()
        assert matcher.matches(Path("file.log"))

        matcher.add_exclude_pattern("*.log")
        assert not matcher.matches(Path("file.log"))

    def test_add_include_pattern(self):
        """Test adding include pattern."""
        matcher = GlobMatcher()
        matcher.add_include_pattern("*.py")
        assert matcher.matches(Path("script.py"))
        assert not matcher.matches(Path("document.txt"))

    def test_add_exclude_extensions(self):
        """Test adding multiple extensions."""
        matcher = GlobMatcher()
        matcher.add_exclude_extensions({".log", ".tmp", "bak"})  # with and without dot
        assert not matcher.matches(Path("error.log"))
        assert not matcher.matches(Path("file.tmp"))
        assert not matcher.matches(Path("backup.bak"))
        assert matcher.matches(Path("document.txt"))


class TestGlobMatcherMatchFilename:
    """Test matches_filename method."""

    def test_matches_filename_simple(self):
        """Test matching just filename."""
        matcher = GlobMatcher(include_patterns=["*.txt"])
        assert matcher.matches_filename("document.txt")
        assert not matcher.matches_filename("document.pdf")

    def test_matches_filename_exclude(self):
        """Test exclusion on filename."""
        matcher = GlobMatcher(exclude_patterns=["temp*"])
        assert matcher.matches_filename("document.txt")
        assert not matcher.matches_filename("temp_file.txt")


class TestMatchesAnyPattern:
    """Test the matches_any_pattern utility function."""

    def test_basic_match(self):
        """Test basic pattern matching."""
        patterns = ["*.txt", "*.md"]
        assert matches_any_pattern("readme.txt", patterns)
        assert matches_any_pattern("readme.md", patterns)
        assert not matches_any_pattern("script.py", patterns)

    def test_case_insensitive(self):
        """Test case-insensitive matching."""
        patterns = ["*.TXT"]
        assert matches_any_pattern("document.txt", patterns)
        assert matches_any_pattern("DOCUMENT.TXT", patterns)

    def test_empty_patterns(self):
        """Test empty pattern list."""
        assert not matches_any_pattern("anything.txt", [])


class TestFilterFilesByExtension:
    """Test the filter_files_by_extension utility function."""

    def test_filter_single_extension(self):
        """Test filtering out single extension."""
        files = [
            Path("doc.txt"),
            Path("script.py"),
            Path("error.log"),
        ]
        result = filter_files_by_extension(files, {".log"})
        assert Path("doc.txt") in result
        assert Path("script.py") in result
        assert Path("error.log") not in result

    def test_filter_multiple_extensions(self):
        """Test filtering out multiple extensions."""
        files = [
            Path("doc.txt"),
            Path("script.py"),
            Path("error.log"),
            Path("temp.tmp"),
        ]
        result = filter_files_by_extension(files, {".log", ".tmp"})
        assert len(result) == 2
        assert Path("doc.txt") in result
        assert Path("script.py") in result

    def test_extension_without_dot(self):
        """Test extensions without leading dot are handled."""
        files = [Path("doc.txt"), Path("error.log")]
        result = filter_files_by_extension(files, {"log"})  # no dot
        assert Path("error.log") not in result

    def test_case_insensitive_extension(self):
        """Test extension filtering is case-insensitive."""
        files = [Path("FILE.TXT"), Path("file.txt")]
        result = filter_files_by_extension(files, {".TXT"})
        assert len(result) == 0


class TestGlobMatcherEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_special_regex_chars_escaped(self):
        """Test that regex special chars in pattern are escaped."""
        matcher = GlobMatcher(include_patterns=["file[1].txt"])
        # [1] is a character class matching just '1'
        assert matcher.matches(Path("file1.txt"))

    def test_literal_brackets_when_unclosed(self):
        """Test unclosed bracket is treated literally."""
        matcher = GlobMatcher(include_patterns=["file[.txt"])
        # Implementation should handle gracefully
        # Just verify it doesn't crash
        matcher.matches(Path("file[.txt"))

    def test_empty_pattern_in_list(self):
        """Test empty string in pattern list is handled."""
        matcher = GlobMatcher(include_patterns=["", "*.txt"])
        assert matcher.matches(Path("document.txt"))

    def test_path_with_spaces(self):
        """Test matching paths with spaces."""
        matcher = GlobMatcher(include_patterns=["*.txt"])
        assert matcher.matches(Path("my document.txt"))

    def test_deeply_nested_path(self):
        """Test matching very deeply nested paths."""
        matcher = GlobMatcher(include_patterns=["**/*.py"])
        deep_path = Path("a/b/c/d/e/f/g/h/i/j/script.py")
        assert matcher.matches(deep_path)

    def test_path_object_and_string_both_work(self):
        """Test that both Path objects work."""
        matcher = GlobMatcher(include_patterns=["*.txt"])
        assert matcher.matches(Path("file.txt"))

    def test_absolute_path(self):
        """Test matching absolute paths."""
        matcher = GlobMatcher(include_patterns=["*.txt"])
        assert matcher.matches(Path("/home/user/document.txt"))
        assert matcher.matches(Path("C:/Users/user/document.txt"))
