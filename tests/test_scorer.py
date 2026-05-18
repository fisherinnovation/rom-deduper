"""Tests for rom_deduper.scorer — score_rom and build_groups."""

from pathlib import Path
import pytest

from rom_deduper.config import Config
from rom_deduper.models import Decision, RomFile
from rom_deduper.scorer import score_rom, build_groups
from .conftest import make_rom, make_parsed


# ── score_rom ──────────────────────────────────────────────────────────────────

class TestScoreRom:
    def test_bad_dump_scores_zero(self, cfg):
        rom = make_rom("Game (USA).sfc", is_bad_dump=True)
        assert score_rom(rom, cfg) == 0

    def test_bios_scores_one(self, cfg):
        rom = make_rom("BIOS.sfc", is_bios=True)
        assert score_rom(rom, cfg) == 1

    def test_special_flag_penalised(self, cfg):
        retail = make_rom("Game (USA).sfc", regions=["USA"])
        beta   = make_rom("Game (USA) (Beta).sfc", regions=["USA"], special_flags=["Beta"])
        assert score_rom(retail, cfg) > score_rom(beta, cfg)

    def test_preferred_region_beats_lower_region(self, cfg):
        # cfg.region_priority = ["USA", "World", "Europe", "Japan"]
        usa    = make_rom("Game (USA).sfc",    regions=["USA"])
        europe = make_rom("Game (Europe).sfc", regions=["Europe"])
        assert score_rom(usa, cfg) > score_rom(europe, cfg)

    def test_verified_bonus_applied(self, cfg):
        plain    = make_rom("Game (USA).sfc",     regions=["USA"])
        verified = make_rom("Game (USA) [!].sfc", regions=["USA"], is_verified=True)
        assert score_rom(verified, cfg) > score_rom(plain, cfg)

    def test_higher_revision_scores_higher(self, cfg):
        rev0 = make_rom("Game (USA).sfc",        regions=["USA"])
        rev1 = make_rom("Game (USA) (Rev 1).sfc", regions=["USA"], revision=1)
        rev2 = make_rom("Game (USA) (Rev 2).sfc", regions=["USA"], revision=2)
        assert score_rom(rev2, cfg) > score_rom(rev1, cfg) > score_rom(rev0, cfg)

    def test_letter_revision_bonus(self, cfg):
        base  = make_rom("Game (USA).sfc",        regions=["USA"])
        rev_a = make_rom("Game (USA) (Rev A).sfc", regions=["USA"], rev_letter="A")
        assert score_rom(rev_a, cfg) > score_rom(base, cfg)

    def test_version_bonus(self, cfg):
        # Scorer does int(float(v) * 5), so versions need to differ by ≥0.2 to produce distinct ints
        v10 = make_rom("Game (USA) (v1.0).sfc", regions=["USA"], version="1.0")
        v20 = make_rom("Game (USA) (v2.0).sfc", regions=["USA"], version="2.0")
        assert score_rom(v20, cfg) > score_rom(v10, cfg)

    def test_untagged_penalised_when_flag_set(self, cfg):
        cfg.penalize_untagged = True
        tagged   = make_rom("Game (USA).sfc",  regions=["USA"])
        untagged = make_rom("Game.sfc")
        assert score_rom(tagged, cfg) > score_rom(untagged, cfg)

    def test_untagged_not_penalised_when_flag_off(self, cfg):
        cfg.penalize_untagged = False
        # With flag off, an untagged ROM should not be penalised relative to itself
        untagged = make_rom("Game.sfc")
        score = score_rom(untagged, cfg)
        assert score >= 2  # never drops below the floor

    def test_score_never_zero_for_non_bad_dump(self, cfg):
        # Even the worst non-bad-dump shouldn't reach 0
        rom = make_rom("Game (Beta).sfc", special_flags=["Beta"])
        assert score_rom(rom, cfg) >= 2

    def test_world_region_between_usa_and_europe(self, cfg):
        usa    = make_rom("Game (USA).sfc",    regions=["USA"])
        world  = make_rom("Game (World).sfc",  regions=["World"])
        europe = make_rom("Game (Europe).sfc", regions=["Europe"])
        assert score_rom(usa, cfg) > score_rom(world, cfg) > score_rom(europe, cfg)

    def test_multi_region_uses_best_rank(self, cfg):
        # A USA+Europe release should score as well as a pure USA release (best rank wins)
        usa        = make_rom("Game (USA).sfc",         regions=["USA"])
        usa_europe = make_rom("Game (USA, Europe).sfc", regions=["USA", "Europe"])
        assert score_rom(usa_europe, cfg) == score_rom(usa, cfg)


# ── build_groups ───────────────────────────────────────────────────────────────

class TestBuildGroups:
    def test_single_file_group(self, cfg):
        roms = [make_rom("Metroid (USA).sfc", base_title="Metroid", regions=["USA"])]
        groups = build_groups(roms, cfg)
        assert len(groups) == 1
        assert groups[0].files[0].decision == Decision.KEEP

    def test_regional_variants_grouped_together(self, cfg):
        roms = [
            make_rom("Metroid (USA).sfc",    base_title="Metroid", regions=["USA"]),
            make_rom("Metroid (Europe).sfc", base_title="Metroid", regions=["Europe"]),
            make_rom("Metroid (Japan).sfc",  base_title="Metroid", regions=["Japan"]),
        ]
        groups = build_groups(roms, cfg)
        assert len(groups) == 1
        assert len(groups[0].files) == 3

    def test_best_region_kept(self, cfg):
        roms = [
            make_rom("Metroid (Japan).sfc",  base_title="Metroid", regions=["Japan"]),
            make_rom("Metroid (USA).sfc",    base_title="Metroid", regions=["USA"]),
            make_rom("Metroid (Europe).sfc", base_title="Metroid", regions=["Europe"]),
        ]
        groups = build_groups(roms, cfg)
        kept = next(f for f in groups[0].files if f.decision == Decision.KEEP)
        assert "USA" in kept.parsed.regions

    def test_different_titles_make_separate_groups(self, cfg):
        roms = [
            make_rom("Metroid (USA).sfc", base_title="Metroid",    regions=["USA"]),
            make_rom("Zelda (USA).sfc",   base_title="Zelda",      regions=["USA"]),
        ]
        groups = build_groups(roms, cfg)
        assert len(groups) == 2

    def test_different_extensions_make_separate_groups(self, cfg):
        # Same title, same console — different extension must not be compared
        root = Path("/fake")
        cdi = RomFile(
            path=root / "Dreamcast" / "Sonic Adventure (USA).cdi",
            parsed=make_parsed(base_title="Sonic Adventure", regions=["USA"]),
            size_bytes=700_000_000,
        )
        bin_ = RomFile(
            path=root / "Dreamcast" / "Sonic Adventure (USA).bin",
            parsed=make_parsed(base_title="Sonic Adventure", regions=["USA"]),
            size_bytes=2048,
        )
        groups = build_groups([cdi, bin_], cfg, root=root)
        assert len(groups) == 2
        # Both are single-file groups → neither is deleted
        for g in groups:
            assert all(f.decision == Decision.KEEP for f in g.files)

    def test_extension_stored_on_group(self, cfg):
        root = Path("/fake")
        rom = RomFile(
            path=root / "GBA" / "Metroid Fusion (USA).gba",
            parsed=make_parsed(base_title="Metroid Fusion", regions=["USA"]),
        )
        groups = build_groups([rom], cfg, root=root)
        assert groups[0].extension == ".gba"

    def test_bad_dump_deleted_over_clean_copy(self, cfg):
        roms = [
            make_rom("Game (USA) [b].sfc", base_title="Game", regions=["USA"], is_bad_dump=True),
            make_rom("Game (USA) [!].sfc", base_title="Game", regions=["USA"], is_verified=True),
        ]
        groups = build_groups(roms, cfg)
        kept = next(f for f in groups[0].files if f.decision == Decision.KEEP)
        assert kept.parsed.is_verified

    def test_console_from_root(self, cfg):
        root = Path("/roms")
        rom = RomFile(
            path=root / "Game Boy Advance" / "Metroid Fusion (USA).gba",
            parsed=make_parsed(base_title="Metroid Fusion", regions=["USA"]),
        )
        groups = build_groups([rom], cfg, root=root)
        assert groups[0].console == "Game Boy Advance"

    def test_console_from_nested_subfolder(self, cfg):
        # Alphabetical sub-folders like SNES/M/game.sfc — console should still be SNES
        root = Path("/roms")
        rom = RomFile(
            path=root / "SNES" / "M" / "Metroid (USA).sfc",
            parsed=make_parsed(base_title="Metroid", regions=["USA"]),
        )
        groups = build_groups([rom], cfg, root=root)
        assert groups[0].console == "SNES"

    def test_exactly_one_kept_per_group(self, cfg):
        roms = [
            make_rom("Game (USA).sfc",    base_title="Game", regions=["USA"]),
            make_rom("Game (Europe).sfc", base_title="Game", regions=["Europe"]),
            make_rom("Game (Japan).sfc",  base_title="Game", regions=["Japan"]),
        ]
        groups = build_groups(roms, cfg)
        assert sum(1 for f in groups[0].files if f.decision == Decision.KEEP) == 1

    def test_progress_callback_called(self, cfg):
        roms = [
            make_rom("Game A (USA).sfc", base_title="Game A", regions=["USA"]),
            make_rom("Game B (USA).sfc", base_title="Game B", regions=["USA"]),
        ]
        calls = []
        build_groups(roms, cfg, progress_cb=lambda done, total: calls.append((done, total)))
        assert len(calls) == 2
        assert calls[-1] == (2, 2)
