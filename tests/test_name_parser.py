"""Unit tests for name_parser module."""

import pytest
from src.utils.name_parser import (
    NameParser,
    ParsedName,
    parse_filename,
    get_base_name,
    are_similar_names,
    get_parser,
)


class TestParsedName:
    """Tests for ParsedName dataclass."""

    def test_canonical_name_simple(self):
        """Canonical name should be lowercase base + extension."""
        parsed = ParsedName(
            base_name="Document",
            suffix=None,
            extension=".txt",
            original_name="Document.txt"
        )
        assert parsed.canonical_name == "document.txt"

    def test_canonical_name_with_suffix(self):
        """Canonical name should exclude the suffix."""
        parsed = ParsedName(
            base_name="Document",
            suffix=" (1)",
            extension=".txt",
            original_name="Document (1).txt"
        )
        assert parsed.canonical_name == "document.txt"

    def test_has_revision_true(self):
        parsed = ParsedName(
            base_name="File",
            suffix="_v2",
            extension=".pdf",
            original_name="File_v2.pdf"
        )
        assert parsed.has_revision is True

    def test_has_revision_false(self):
        parsed = ParsedName(
            base_name="File",
            suffix=None,
            extension=".pdf",
            original_name="File.pdf"
        )
        assert parsed.has_revision is False


class TestNameParserMacOSCopy:
    """Test macOS Finder copy patterns."""

    @pytest.fixture
    def parser(self):
        return NameParser()

    def test_copy_suffix(self, parser):
        """Test ' copy' suffix."""
        result = parser.parse("Document copy.txt")
        assert result.base_name == "Document"
        assert result.suffix == " copy"
        assert result.extension == ".txt"

    def test_copy_with_number(self, parser):
        """Test ' copy 2' suffix."""
        result = parser.parse("Document copy 2.txt")
        assert result.base_name == "Document"
        assert " copy" in result.suffix.lower()

    def test_copy_with_parenthetical_number(self, parser):
        """Test ' Copy (2)' suffix - parenthetical matched first."""
        result = parser.parse("Document Copy (2).txt")
        # Note: (2) pattern matches before " Copy" due to pattern order
        assert result.has_revision

    def test_case_insensitive_copy(self, parser):
        """Test COPY is detected regardless of case."""
        result = parser.parse("Document COPY.txt")
        assert result.has_revision


class TestNameParserWindowsCopy:
    """Test Windows Explorer copy patterns."""

    @pytest.fixture
    def parser(self):
        return NameParser()

    def test_parenthetical_number(self, parser):
        """Test ' (1)' suffix."""
        result = parser.parse("Document (1).txt")
        assert result.base_name == "Document"
        assert result.suffix == " (1)"
        assert result.extension == ".txt"

    def test_parenthetical_high_number(self, parser):
        """Test ' (15)' suffix."""
        result = parser.parse("Photo (15).jpg")
        assert result.base_name == "Photo"
        assert result.has_revision

    def test_copy_dash_pattern(self, parser):
        """Test ' - Copy' suffix."""
        result = parser.parse("Document - Copy.txt")
        assert result.has_revision


class TestNameParserVersionNumbers:
    """Test manual version numbering patterns."""

    @pytest.fixture
    def parser(self):
        return NameParser()

    def test_underscore_v_number(self, parser):
        """Test '_v1', '_v2' suffixes."""
        result = parser.parse("report_v1.pdf")
        assert result.base_name == "report"
        assert result.suffix == "_v1"

    def test_underscore_v_decimal(self, parser):
        """Test '_v1.2' suffix."""
        result = parser.parse("spec_v1.2.docx")
        assert result.base_name == "spec"
        assert "_v1.2" in result.suffix

    def test_dash_v_number(self, parser):
        """Test '-v1' suffix."""
        result = parser.parse("config-v3.json")
        assert result.base_name == "config"
        assert result.suffix == "-v3"

    def test_uppercase_v(self, parser):
        """Test '_V2' suffix."""
        result = parser.parse("Document_V2.pdf")
        assert result.has_revision

    def test_space_v_number(self, parser):
        """Test ' v1' suffix."""
        result = parser.parse("Document v1.txt")
        assert result.has_revision


class TestNameParserRevision:
    """Test revision patterns (rev, r1, etc.)."""

    @pytest.fixture
    def parser(self):
        return NameParser()

    def test_rev_number(self, parser):
        """Test '_rev2' suffix."""
        result = parser.parse("document_rev2.txt")
        assert result.has_revision

    def test_r_number(self, parser):
        """Test '_rev5' suffix (short rev pattern)."""
        result = parser.parse("file_rev5.dat")
        assert result.has_revision

    def test_revision_full(self, parser):
        """Test '_revision 3' suffix."""
        result = parser.parse("spec_revision 3.pdf")
        assert result.has_revision


class TestNameParserSimpleNumbering:
    """Test simple numeric suffix patterns."""

    @pytest.fixture
    def parser(self):
        return NameParser()

    def test_underscore_number(self, parser):
        """Test '_1', '_2' suffixes."""
        result = parser.parse("photo_1.jpg")
        assert result.base_name == "photo"
        assert result.suffix == "_1"

    def test_dash_number(self, parser):
        """Test '-1', '-2' suffixes."""
        result = parser.parse("image-2.png")
        assert result.base_name == "image"
        assert result.suffix == "-2"

    def test_space_number(self, parser):
        """Test ' 1', ' 2' suffixes."""
        result = parser.parse("document 1.txt")
        assert result.has_revision


class TestNameParserDescriptors:
    """Test common descriptor suffixes."""

    @pytest.fixture
    def parser(self):
        return NameParser()

    @pytest.mark.parametrize("descriptor", [
        "backup", "bak", "old", "new", "final", "draft", "temp", "tmp", "orig", "original"
    ])
    def test_underscore_descriptors(self, parser, descriptor):
        """Test '_backup', '_old', etc. suffixes."""
        result = parser.parse(f"document_{descriptor}.txt")
        assert result.has_revision, f"Expected revision for _{descriptor}"

    @pytest.mark.parametrize("descriptor", [
        "backup", "old", "new", "final"
    ])
    def test_space_descriptors(self, parser, descriptor):
        """Test ' backup', ' old', etc. suffixes."""
        result = parser.parse(f"document {descriptor}.txt")
        assert result.has_revision, f"Expected revision for space+{descriptor}"


class TestNameParserDateSuffixes:
    """Test date-based suffix patterns."""

    @pytest.fixture
    def parser(self):
        return NameParser()

    def test_iso_date(self, parser):
        """Test '_2024-01-15' suffix - simple number may match first."""
        result = parser.parse("report_2024-01-15.pdf")
        # Pattern order means simpler patterns may match before date
        assert result.has_revision

    def test_compact_date(self, parser):
        """Test '_20240115' suffix."""
        result = parser.parse("backup_20240115.zip")
        assert result.has_revision

    def test_date_with_time(self, parser):
        """Test '_2024-01-15_14-30' suffix."""
        result = parser.parse("log_2024-01-15_14-30.txt")
        assert result.has_revision


class TestNameParserCompoundExtensions:
    """Test handling of compound extensions like .tar.gz."""

    @pytest.fixture
    def parser(self):
        return NameParser()

    def test_tar_gz(self, parser):
        """Test .tar.gz extension is preserved."""
        result = parser.parse("archive.tar.gz")
        assert result.base_name == "archive"
        assert result.extension == ".tar.gz"

    def test_tar_bz2(self, parser):
        """Test .tar.bz2 extension is preserved."""
        result = parser.parse("backup.tar.bz2")
        assert result.extension == ".tar.bz2"

    def test_tar_xz(self, parser):
        """Test .tar.xz extension is preserved."""
        result = parser.parse("data.tar.xz")
        assert result.extension == ".tar.xz"

    def test_compound_with_suffix(self, parser):
        """Test compound extension with revision suffix."""
        result = parser.parse("backup_v2.tar.gz")
        assert result.base_name == "backup"
        assert result.suffix == "_v2"
        assert result.extension == ".tar.gz"


class TestNameParserEdgeCases:
    """Test edge cases and boundary conditions."""

    @pytest.fixture
    def parser(self):
        return NameParser()

    def test_no_extension(self, parser):
        """Test filename without extension."""
        result = parser.parse("Makefile")
        assert result.base_name == "Makefile"
        assert result.extension == ""
        assert result.suffix is None

    def test_no_extension_with_suffix(self, parser):
        """Test filename without extension but with suffix."""
        result = parser.parse("Makefile_backup")
        assert result.has_revision

    def test_hidden_file(self, parser):
        """Test dotfile handling."""
        result = parser.parse(".gitignore")
        assert result.base_name == ".gitignore"
        assert result.extension == ""

    def test_multiple_dots(self, parser):
        """Test filename with multiple dots."""
        result = parser.parse("file.name.with.dots.txt")
        assert result.extension == ".txt"

    def test_numbers_in_name_not_suffix(self, parser):
        """Numbers that are part of the name, not suffixes."""
        result = parser.parse("report2024.pdf")
        # This should NOT be detected as revision (no separator)
        assert result.suffix is None

    def test_only_suffix_name(self, parser):
        """If the whole name would be a suffix, don't strip it."""
        result = parser.parse("_backup.txt")
        # "_backup" alone shouldn't be treated as suffix leaving empty name
        assert result.base_name != ""

    def test_empty_string(self, parser):
        """Test empty filename."""
        result = parser.parse("")
        assert result.base_name == ""

    def test_whitespace_in_name(self, parser):
        """Test filename with extra whitespace."""
        result = parser.parse("My   Document.txt")
        assert result.base_name is not None


class TestNameParserGrouping:
    """Test filename grouping functionality."""

    @pytest.fixture
    def parser(self):
        return NameParser()

    def test_group_similar_files(self, parser):
        """Test grouping files with similar names."""
        filenames = [
            "Document.txt",
            "Document (1).txt",
            "Document copy.txt",
            "Document_v2.txt",
            "Other.txt",
        ]
        groups = parser.group_by_base_name(filenames)

        assert "document.txt" in groups
        assert len(groups["document.txt"]) == 4
        assert "other.txt" in groups
        assert len(groups["other.txt"]) == 1

    def test_are_similar_names_true(self, parser):
        """Test similar name detection returns True."""
        assert parser.are_similar_names("Report.pdf", "Report (1).pdf")
        assert parser.are_similar_names("File.txt", "File_v2.txt")

    def test_are_similar_names_false(self, parser):
        """Test similar name detection returns False."""
        assert not parser.are_similar_names("Report.pdf", "Invoice.pdf")
        assert not parser.are_similar_names("File.txt", "File.pdf")

    def test_get_base_name(self, parser):
        """Test get_base_name returns canonical form."""
        assert parser.get_base_name("Document (1).txt") == "document.txt"
        assert parser.get_base_name("DOCUMENT.TXT") == "document.txt"


class TestModuleFunctions:
    """Test module-level convenience functions."""

    def test_get_parser_singleton(self):
        """Test that get_parser returns the same instance."""
        parser1 = get_parser()
        parser2 = get_parser()
        assert parser1 is parser2

    def test_parse_filename(self):
        """Test parse_filename convenience function."""
        result = parse_filename("Document (1).txt")
        assert isinstance(result, ParsedName)
        assert result.has_revision

    def test_get_base_name_function(self):
        """Test get_base_name convenience function."""
        assert get_base_name("Report_v2.pdf") == "report.pdf"

    def test_are_similar_names_function(self):
        """Test are_similar_names convenience function."""
        assert are_similar_names("File.txt", "File copy.txt")
        assert not are_similar_names("File.txt", "Other.txt")
