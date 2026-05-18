"""Shared fixtures and helpers for the test suite."""

from pathlib import Path
import pytest

from rom_deduper.config import Config
from rom_deduper.models import ParsedName, RomFile


@pytest.fixture
def cfg() -> Config:
    """Minimal config with a small, predictable region list."""
    c = Config()
    c.region_priority = ["USA", "World", "Europe", "Japan"]
    c.language_priority = ["English", "Japanese"]
    c.penalize_untagged = True
    return c


def make_parsed(
    base_title: str = "Game",
    regions: list[str] | None = None,
    languages: list[str] | None = None,
    revision: int | None = None,
    rev_letter: str | None = None,
    version: str | None = None,
    is_verified: bool = False,
    is_bad_dump: bool = False,
    is_bios: bool = False,
    special_flags: list[str] | None = None,
) -> ParsedName:
    return ParsedName(
        base_title=base_title,
        regions=regions or [],
        languages=languages or [],
        revision=revision,
        rev_letter=rev_letter,
        version=version,
        is_verified=is_verified,
        is_bad_dump=is_bad_dump,
        is_bios=is_bios,
        special_flags=special_flags or [],
    )


def make_rom(
    filename: str,
    console: str = "SNES",
    root: Path | None = None,
    size_bytes: int = 1024,
    **parsed_kwargs,
) -> RomFile:
    """Build a RomFile with a fake path. Optionally place it under *root*."""
    base = root or Path("/fake")
    path = base / console / filename
    parsed = make_parsed(**parsed_kwargs)
    # Override base_title from filename if not explicitly set
    if "base_title" not in parsed_kwargs:
        parsed.base_title = Path(filename).stem.split("(")[0].strip()
    return RomFile(path=path, parsed=parsed, size_bytes=size_bytes)
