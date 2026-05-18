"""Parse No-Intro and Redump ROM filenames into structured data."""

from __future__ import annotations
import re
from pathlib import Path
from .models import ParsedName

# Maps every known alias → canonical region name
_REGION_ALIASES: dict[str, str] = {
    "USA": "USA", "US": "USA", "U": "USA",
    "Europe": "Europe", "EUR": "Europe", "EU": "Europe", "E": "Europe",
    "Japan": "Japan", "JPN": "Japan", "JP": "Japan", "J": "Japan",
    "World": "World", "WLD": "World",
    "Germany": "Germany", "GER": "Germany", "DE": "Germany",
    "France": "France", "FRA": "France", "FR": "France",
    "Spain": "Spain", "ESP": "Spain", "SP": "Spain",
    "Italy": "Italy", "ITA": "Italy", "IT": "Italy",
    "Netherlands": "Netherlands", "HOL": "Netherlands", "NL": "Netherlands",
    "Australia": "Australia", "AUS": "Australia", "AU": "Australia",
    "Brazil": "Brazil", "BRA": "Brazil",
    "Korea": "Korea", "KOR": "Korea", "KR": "Korea",
    "China": "China", "CHN": "China", "CN": "China",
    "Sweden": "Sweden", "SWE": "Sweden", "SE": "Sweden",
    "Norway": "Norway", "NOR": "Norway", "NO": "Norway",
    "Denmark": "Denmark", "DEN": "Denmark", "DK": "Denmark",
    "Finland": "Finland", "FIN": "Finland", "FI": "Finland",
    "Portugal": "Portugal", "POR": "Portugal", "PT": "Portugal",
    "Russia": "Russia", "RUS": "Russia", "RU": "Russia",
    "Poland": "Poland", "POL": "Poland", "PL": "Poland",
    "Canada": "Canada", "CAN": "Canada", "CA": "Canada",
    "Mexico": "Mexico", "MEX": "Mexico", "MX": "Mexico",
    "Taiwan": "Taiwan", "TAI": "Taiwan", "TW": "Taiwan",
    "Unknown": "Unknown", "UNK": "Unknown",
}

# Maps language code → canonical name
_LANG_CODES: dict[str, str] = {
    "En": "English", "Ja": "Japanese", "Fr": "French",
    "De": "German", "Es": "Spanish", "It": "Italian",
    "Pt": "Portuguese", "Nl": "Dutch", "Sv": "Swedish",
    "No": "Norwegian", "Da": "Danish", "Fi": "Finnish",
    "Ru": "Russian", "Pl": "Polish", "Ko": "Korean",
    "Zh": "Chinese", "Tr": "Turkish", "Cs": "Czech",
    "Hu": "Hungarian", "Ro": "Romanian", "Sk": "Slovak",
    "El": "Greek", "Hr": "Croatian", "Uk": "Ukrainian",
}

# Tags that indicate non-retail / undesirable releases
_SPECIAL_FLAGS: frozenset[str] = frozenset({
    "Beta", "Alpha", "Proto", "Prototype",
    "Demo", "Sample", "Kiosk", "Preview",
    "Program", "Build", "Test",
})

_REV_TAG = re.compile(r'^Rev\s*(\d+)$', re.IGNORECASE)
_REV_LETTER_TAG = re.compile(r'^Rev\s*([A-Za-z])$', re.IGNORECASE)
_VER_TAG = re.compile(r'^v(\d[\d.]*)$', re.IGNORECASE)
_YEAR_TAG = re.compile(r'^\d{4}$')


def _split_tags(stem: str) -> tuple[str, list[str], list[str]]:
    """Return (title, paren_contents, bracket_contents)."""
    paren = re.findall(r'\(([^)]*)\)', stem)
    bracket = re.findall(r'\[([^\]]*)\]', stem)
    title = re.split(r'\s*[\(\[]', stem, maxsplit=1)[0].strip()
    return title, paren, bracket


def _resolve_regions(parts: list[str]) -> list[str]:
    result = []
    for p in parts:
        canonical = _REGION_ALIASES.get(p.strip())
        if canonical:
            result.append(canonical)
    return result


def _resolve_languages(parts: list[str]) -> list[str]:
    result = []
    for p in parts:
        canonical = _LANG_CODES.get(p.strip())
        if canonical:
            result.append(canonical)
    return result


def parse_filename(path: Path) -> ParsedName:
    stem = path.stem
    title, paren_tags, bracket_tags = _split_tags(stem)

    parsed = ParsedName(base_title=title)

    for tag in paren_tags:
        # Tags can be comma-separated lists: "USA, Europe" or "En,Fr,De"
        parts = [p.strip() for p in tag.split(',')]

        # Region list?
        regions = _resolve_regions(parts)
        if regions:
            parsed.regions.extend(regions)
            continue

        # Language list?
        langs = _resolve_languages(parts)
        if langs:
            parsed.languages.extend(langs)
            continue

        # Numeric revision?
        m = _REV_TAG.match(tag)
        if m:
            parsed.revision = int(m.group(1))
            continue

        # Letter revision?
        m = _REV_LETTER_TAG.match(tag)
        if m:
            parsed.rev_letter = m.group(1).upper()
            continue

        # Version?
        m = _VER_TAG.match(tag)
        if m:
            parsed.version = m.group(1)
            continue

        # Year — ignore for now
        if _YEAR_TAG.match(tag):
            continue

        # Special flags (may carry extra text, e.g. "Beta 2")
        matched_flag = None
        for flag in _SPECIAL_FLAGS:
            if flag.lower() in tag.lower():
                matched_flag = flag
                break
        if matched_flag:
            parsed.special_flags.append(matched_flag)
            continue

        parsed.extra_tags.append(tag)

    for tag in bracket_tags:
        upper = tag.strip().upper()
        if upper == '!':
            parsed.is_verified = True
        elif upper in ('B', 'BAD DUMP') or upper.startswith('B '):
            parsed.is_bad_dump = True
        elif upper == 'BIOS':
            parsed.is_bios = True
        else:
            parsed.extra_tags.append(f'[{tag}]')

    return parsed


def normalise_title(title: str) -> str:
    """Produce a stable grouping key from a base title."""
    t = title.lower()
    # Drop leading articles
    for article in ("the ", "a ", "an "):
        if t.startswith(article):
            t = t[len(article):]
            break
    # Collapse whitespace and strip punctuation that varies between dumps
    t = re.sub(r"[:\-'\"!.,]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t
