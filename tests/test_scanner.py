"""Tests for rom_deduper.scanner — directory walking and file filtering."""

from pathlib import Path
import pytest

from rom_deduper.config import Config
from rom_deduper.scanner import scan_directory


# ── Helpers ────────────────────────────────────────────────────────────────────

def _write(path: Path, content: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


@pytest.fixture
def cfg():
    c = Config()
    c.rom_extensions = {".sfc", ".gba", ".cdi"}
    c.companion_extensions = {".cue"}
    c.trash_folder = ".rom_deduper_trash"
    return c


# ── Basic discovery ────────────────────────────────────────────────────────────

class TestScanDirectory:
    def test_finds_rom_by_extension(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "Metroid (USA).sfc")
        roms = scan_directory(tmp_path, cfg)
        assert len(roms) == 1
        assert roms[0].path.name == "Metroid (USA).sfc"

    def test_finds_multiple_roms(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "Metroid (USA).sfc")
        _write(tmp_path / "SNES" / "Zelda (USA).sfc")
        roms = scan_directory(tmp_path, cfg)
        assert len(roms) == 2

    def test_finds_roms_across_consoles(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "Metroid (USA).sfc")
        _write(tmp_path / "GBA"  / "Metroid Fusion (USA).gba")
        roms = scan_directory(tmp_path, cfg)
        assert len(roms) == 2

    def test_finds_roms_in_nested_subdirs(self, tmp_path, cfg):
        # Alphabetical subfolders: SNES/M/Metroid.sfc
        _write(tmp_path / "SNES" / "M" / "Metroid (USA).sfc")
        roms = scan_directory(tmp_path, cfg)
        assert len(roms) == 1

    def test_extension_matching_is_case_insensitive(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "Metroid (USA).SFC")
        roms = scan_directory(tmp_path, cfg)
        assert len(roms) == 1

    def test_unknown_extension_excluded(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "readme.txt")
        roms = scan_directory(tmp_path, cfg)
        assert len(roms) == 0

    def test_empty_directory_returns_empty_list(self, tmp_path, cfg):
        roms = scan_directory(tmp_path, cfg)
        assert roms == []


# ── Companion and trash exclusions ─────────────────────────────────────────────

class TestExclusions:
    def test_companion_extensions_excluded(self, tmp_path, cfg):
        # .cue is a companion — should be skipped even though .cdi is a ROM
        _write(tmp_path / "Dreamcast" / "Game (USA).cdi")
        _write(tmp_path / "Dreamcast" / "Game (USA).cue")
        roms = scan_directory(tmp_path, cfg)
        names = [r.path.name for r in roms]
        assert "Game (USA).cdi" in names
        assert "Game (USA).cue" not in names

    def test_trash_folder_excluded(self, tmp_path, cfg):
        # Trashed files should never be re-scanned
        trash = tmp_path / cfg.trash_folder / "20260101_120000" / "SNES"
        _write(trash / "Metroid (Japan).sfc")
        # Also write a normal ROM so the scan isn't trivially empty
        _write(tmp_path / "SNES" / "Metroid (USA).sfc")

        roms = scan_directory(tmp_path, cfg)

        paths = [r.path for r in roms]
        assert all(cfg.trash_folder not in p.parts for p in paths)
        assert len(roms) == 1

    def test_trash_folder_only_returns_empty(self, tmp_path, cfg):
        trash = tmp_path / cfg.trash_folder / "20260101_120000" / "SNES"
        _write(trash / "Metroid (Japan).sfc")

        roms = scan_directory(tmp_path, cfg)
        assert roms == []


# ── RomFile fields ─────────────────────────────────────────────────────────────

class TestRomFileFields:
    def test_size_bytes_populated(self, tmp_path, cfg):
        content = b"x" * 1024
        _write(tmp_path / "SNES" / "Metroid (USA).sfc", content)
        roms = scan_directory(tmp_path, cfg)
        assert roms[0].size_bytes == 1024

    def test_path_is_absolute(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "Metroid (USA).sfc")
        roms = scan_directory(tmp_path, cfg)
        assert roms[0].path.is_absolute()

    def test_parsed_base_title_extracted(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "Metroid (USA) (Rev 1).sfc")
        roms = scan_directory(tmp_path, cfg)
        assert roms[0].parsed.base_title == "Metroid"

    def test_parsed_region_extracted(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "Metroid (USA).sfc")
        roms = scan_directory(tmp_path, cfg)
        assert "USA" in roms[0].parsed.regions


# ── Progress callback ──────────────────────────────────────────────────────────

class TestProgressCallback:
    def test_callback_called_for_each_file(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "Metroid (USA).sfc")
        _write(tmp_path / "SNES" / "Zelda (USA).sfc")

        calls = []
        scan_directory(tmp_path, cfg, progress_cb=lambda count, path: calls.append(count))

        assert len(calls) == 2
        assert calls[-1] == 2

    def test_callback_receives_file_path(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "Metroid (USA).sfc")

        paths = []
        scan_directory(tmp_path, cfg, progress_cb=lambda count, path: paths.append(path))

        assert len(paths) == 1
        assert "Metroid" in paths[0]

    def test_no_callback_does_not_raise(self, tmp_path, cfg):
        _write(tmp_path / "SNES" / "Metroid (USA).sfc")
        roms = scan_directory(tmp_path, cfg, progress_cb=None)
        assert len(roms) == 1
