"""Score and rank ROM variants within a group."""

from __future__ import annotations
from pathlib import Path
from typing import Callable, Optional
from .config import Config
from .models import RomFile, Decision, GameGroup
from .parser import normalise_title


def score_rom(rom: RomFile, config: Config) -> int:
    """
    Higher score = more desirable.

    Scale is intentionally spread so individual factors dominate in order:
      bad-dump penalty > special-flag penalty > region rank > verified bonus
      > revision/version > language rank > untagged penalty
    """
    score = 1000

    p = rom.parsed

    # Hard disqualifiers
    if p.is_bad_dump:
        return 0
    if p.is_bios:
        return 1  # keep BIOS files but never prefer them over real games

    # Special / non-retail flags (Beta, Demo, Proto …)
    if p.special_flags:
        score -= 500

    # Region — best possible region wins up to 300 points
    if p.regions:
        best_rank = min(config.region_rank(r) for r in p.regions)
        score += max(0, 300 - best_rank * 20)
    elif config.penalize_untagged:
        score -= 100

    # Verified good dump
    if p.is_verified:
        score += 50

    # Higher revision = better (Rev 0 implicit = 0, no letter = 0)
    if p.revision is not None:
        score += min(p.revision * 10, 80)
    if p.rev_letter is not None:
        score += min((ord(p.rev_letter) - ord('A') + 1) * 5, 40)

    # Higher version string (simple: compare as float where possible)
    if p.version is not None:
        try:
            score += min(int(float(p.version) * 5), 40)
        except ValueError:
            score += 5

    # Language — best language rank gives up to 30 points
    if p.languages:
        best_lang = min(config.language_rank(l) for l in p.languages)
        score += max(0, 30 - best_lang * 3)

    return max(score, 2)  # never let a non-bad-dump reach 0 or 1


def build_groups(
    roms: list[RomFile],
    config: Config,
    root: Optional[Path] = None,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> list[GameGroup]:
    """Group ROMs by normalised title + console, score and assign decisions.

    root should be the directory passed to scan_directory. When provided, the
    console is the first path component relative to root (e.g. 'SNES'), which
    is correct even when ROMs are nested in alphabetical sub-folders.

    progress_cb(completed, total) is called after each group is scored.
    """
    def _console(rom: RomFile) -> str:
        if root is not None:
            try:
                return rom.path.relative_to(root).parts[0]
            except (ValueError, IndexError):
                pass
        return rom.path.parent.name

    bucket: dict[tuple[str, str, str], list[RomFile]] = {}
    for rom in roms:
        console = _console(rom)
        ext = rom.path.suffix.lower()
        key = (console, normalise_title(rom.parsed.base_title), ext)
        bucket.setdefault(key, []).append(rom)

    groups: list[GameGroup] = []
    total = len(bucket)
    for i, ((console, norm_key, ext), files) in enumerate(sorted(bucket.items())):
        for rom in files:
            rom.score = score_rom(rom, config)

        files.sort(key=lambda r: r.score, reverse=True)

        for j, rom in enumerate(files):
            rom.decision = Decision.KEEP if j == 0 else Decision.DELETE

        groups.append(GameGroup(
            key=norm_key,
            display_title=files[0].parsed.base_title,
            console=console,
            extension=ext,
            files=files,
        ))

        if progress_cb:
            progress_cb(i + 1, total)

    return groups
