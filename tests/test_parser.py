"""Tests for rom_deduper.parser — filename parsing and title normalisation."""

from pathlib import Path
import pytest

from rom_deduper.parser import parse_filename, normalise_title


def p(filename: str):
    """Parse a bare filename (no directory needed)."""
    return parse_filename(Path(filename))


# ── Base title extraction ──────────────────────────────────────────────────────

class TestBaseTitle:
    def test_no_tags(self):
        assert p("Metroid.sfc").base_title == "Metroid"

    def test_strips_first_paren_group(self):
        assert p("Metroid (USA).sfc").base_title == "Metroid"

    def test_strips_multiple_tags(self):
        assert p("Metroid (USA) (Rev 1) [!].sfc").base_title == "Metroid"

    def test_preserves_colon_in_title(self):
        assert p("Castlevania - Symphony of the Night (USA).bin").base_title == \
               "Castlevania - Symphony of the Night"

    def test_title_with_numbers(self):
        assert p("Mega Man 2 (USA).nes").base_title == "Mega Man 2"

    def test_title_only_extension_stripped(self):
        # Extension is not part of the title
        assert "sfc" not in p("Zelda (USA).sfc").base_title


# ── Region parsing ─────────────────────────────────────────────────────────────

class TestRegions:
    def test_single_region(self):
        assert p("Game (USA).sfc").regions == ["USA"]

    def test_europe(self):
        assert p("Game (Europe).sfc").regions == ["Europe"]

    def test_japan_alias_jpn(self):
        assert p("Game (JPN).sfc").regions == ["Japan"]

    def test_japan_alias_j(self):
        assert p("Game (J).sfc").regions == ["Japan"]

    def test_world(self):
        assert p("Game (World).sfc").regions == ["World"]

    def test_multiple_regions_comma_separated(self):
        regions = p("Game (USA, Europe).sfc").regions
        assert "USA" in regions
        assert "Europe" in regions

    def test_multiple_region_tags(self):
        # Two separate paren groups both containing regions
        regions = p("Game (USA) (Japan).sfc").regions
        assert "USA" in regions
        assert "Japan" in regions

    def test_no_region(self):
        assert p("Game.sfc").regions == []

    def test_unknown_region_alias(self):
        assert p("Game (Unknown).sfc").regions == ["Unknown"]

    def test_australia(self):
        assert p("Game (Australia).sfc").regions == ["Australia"]


# ── Language parsing ───────────────────────────────────────────────────────────

class TestLanguages:
    def test_single_language_code(self):
        assert p("Game (En).sfc").languages == ["English"]

    def test_multiple_language_codes_comma(self):
        langs = p("Game (En,Fr,De).sfc").languages
        assert "English" in langs
        assert "French" in langs
        assert "German" in langs

    def test_language_separate_from_region(self):
        # Region and language in different tags
        result = p("Game (USA) (En,Fr).sfc")
        assert result.regions == ["USA"]
        assert "English" in result.languages
        assert "French" in result.languages

    def test_unknown_language_code_ignored(self):
        # "Xx" is not a known language — should not appear in languages
        assert p("Game (Xx).sfc").languages == []

    def test_no_language(self):
        assert p("Game (USA).sfc").languages == []


# ── Revision and version ───────────────────────────────────────────────────────

class TestRevisionVersion:
    def test_numeric_revision(self):
        assert p("Game (USA) (Rev 1).sfc").revision == 1

    def test_numeric_revision_2(self):
        assert p("Game (USA) (Rev 2).sfc").revision == 2

    def test_letter_revision(self):
        assert p("Game (USA) (Rev A).sfc").rev_letter == "A"

    def test_letter_revision_case_insensitive(self):
        assert p("Game (USA) (Rev b).sfc").rev_letter == "B"

    def test_version_tag(self):
        assert p("Game (USA) (v1.1).sfc").version == "1.1"

    def test_version_integer(self):
        assert p("Game (USA) (v2).sfc").version == "2"

    def test_no_revision(self):
        result = p("Game (USA).sfc")
        assert result.revision is None
        assert result.rev_letter is None
        assert result.version is None

    def test_year_tag_is_ignored(self):
        result = p("Game (USA) (1994).sfc")
        assert result.revision is None
        assert result.extra_tags == [] or "1994" not in result.extra_tags


# ── Special flags ──────────────────────────────────────────────────────────────

class TestSpecialFlags:
    def test_beta(self):
        assert "Beta" in p("Game (USA) (Beta).sfc").special_flags

    def test_beta_with_number(self):
        assert "Beta" in p("Game (USA) (Beta 2).sfc").special_flags

    def test_demo(self):
        assert "Demo" in p("Game (USA) (Demo).sfc").special_flags

    def test_proto(self):
        assert "Proto" in p("Game (USA) (Proto).sfc").special_flags

    def test_sample(self):
        assert "Sample" in p("Game (USA) (Sample).sfc").special_flags

    def test_no_special_flags(self):
        assert p("Game (USA).sfc").special_flags == []


# ── Bracket tags ───────────────────────────────────────────────────────────────

class TestBracketTags:
    def test_verified(self):
        assert p("Game (USA) [!].sfc").is_verified is True

    def test_not_verified_by_default(self):
        assert p("Game (USA).sfc").is_verified is False

    def test_bad_dump(self):
        assert p("Game (USA) [b].sfc").is_bad_dump is True

    def test_bios(self):
        assert p("Game [BIOS].sfc").is_bios is True

    def test_unknown_bracket_tag_goes_to_extra(self):
        result = p("Game (USA) [T-Eng].sfc")
        assert any("T-Eng" in t for t in result.extra_tags)


# ── normalise_title ────────────────────────────────────────────────────────────

class TestNormaliseTitle:
    def test_lowercases(self):
        assert normalise_title("Metroid") == "metroid"

    def test_strips_leading_the(self):
        assert normalise_title("The Legend of Zelda") == "legend of zelda"

    def test_strips_leading_a(self):
        assert normalise_title("A Link to the Past") == "link to the past"

    def test_strips_leading_an(self):
        assert normalise_title("An Adventure") == "adventure"

    def test_does_not_strip_embedded_the(self):
        t = normalise_title("Into the Breach")
        assert t.startswith("into")

    def test_collapses_punctuation(self):
        # Colons, hyphens, quotes become spaces
        a = normalise_title("Castlevania: Symphony of the Night")
        b = normalise_title("Castlevania - Symphony of the Night")
        assert a == b

    def test_collapses_whitespace(self):
        assert normalise_title("Mega  Man  2") == "mega man 2"

    def test_stable_across_calls(self):
        title = "The Legend of Zelda: A Link to the Past"
        assert normalise_title(title) == normalise_title(title)

    def test_same_key_for_regional_title_variants(self):
        # Titles that differ only in punctuation should normalise identically
        a = normalise_title("Castlevania Symphony of the Night")
        b = normalise_title("Castlevania: Symphony of the Night")
        assert a == b
