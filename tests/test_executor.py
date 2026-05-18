"""Tests for rom_deduper.executor — file moves, dry-run, and empty-dir pruning."""

from pathlib import Path
import pytest

from rom_deduper.config import Config
from rom_deduper.executor import execute_plan, _prune_empty_dirs
from rom_deduper.models import ActionPlan, Decision, GameGroup, RomFile
from .conftest import make_parsed


# ── Helpers ────────────────────────────────────────────────────────────────────

def _write_file(path: Path, content: bytes = b"x") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _make_plan(files: list[tuple[Path, Decision]]) -> ActionPlan:
    rom_files = []
    for path, decision in files:
        rom = RomFile(
            path=path,
            parsed=make_parsed(base_title=path.stem),
            size_bytes=path.stat().st_size if path.exists() else 0,
            decision=decision,
        )
        rom_files.append(rom)
    group = GameGroup(key="test", display_title="Test", console="SNES", files=rom_files)
    return ActionPlan(groups=[group])


# ── dry_run ────────────────────────────────────────────────────────────────────

class TestDryRun:
    def test_no_files_moved_on_dry_run(self, tmp_path, cfg):
        src = _write_file(tmp_path / "SNES" / "Game (Japan).sfc")
        plan = _make_plan([(src, Decision.DELETE)])

        result = execute_plan(plan, tmp_path, cfg, dry_run=True)

        assert src.exists()  # file untouched
        assert result.success_count == 1  # still reported as "would move"
        assert result.error_count == 0

    def test_dry_run_does_not_create_trash_folder(self, tmp_path, cfg):
        src = _write_file(tmp_path / "SNES" / "Game (Japan).sfc")
        plan = _make_plan([(src, Decision.DELETE)])

        execute_plan(plan, tmp_path, cfg, dry_run=True)

        assert not (tmp_path / cfg.trash_folder).exists()


# ── normal execution ───────────────────────────────────────────────────────────

class TestExecutePlan:
    def test_file_moved_to_trash(self, tmp_path, cfg):
        src = _write_file(tmp_path / "SNES" / "Game (Japan).sfc", b"rom data")
        plan = _make_plan([(src, Decision.DELETE)])

        result = execute_plan(plan, tmp_path, cfg)

        assert not src.exists()
        assert result.success_count == 1
        assert result.error_count == 0

    def test_trash_mirrors_original_structure(self, tmp_path, cfg):
        src = _write_file(tmp_path / "SNES" / "Game (Japan).sfc", b"rom data")
        plan = _make_plan([(src, Decision.DELETE)])

        result = execute_plan(plan, tmp_path, cfg)

        moved_src, moved_dst = result.moved[0]
        assert moved_src == src
        # Destination should be inside the trash folder and mirror the path
        assert cfg.trash_folder in moved_dst.parts
        assert moved_dst.name == src.name
        assert moved_dst.exists()

    def test_bytes_saved_populated(self, tmp_path, cfg):
        content = b"x" * 512
        src = _write_file(tmp_path / "SNES" / "Game (Japan).sfc", content)
        plan = _make_plan([(src, Decision.DELETE)])
        # Set size_bytes manually to match
        plan.groups[0].files[0].size_bytes = len(content)

        result = execute_plan(plan, tmp_path, cfg)

        assert result.bytes_saved == len(content)

    def test_keep_files_not_moved(self, tmp_path, cfg):
        kept   = _write_file(tmp_path / "SNES" / "Game (USA).sfc")
        delete = _write_file(tmp_path / "SNES" / "Game (Japan).sfc")

        kept_rom = RomFile(
            path=kept, parsed=make_parsed(base_title="Game", regions=["USA"]),
            decision=Decision.KEEP,
        )
        del_rom = RomFile(
            path=delete, parsed=make_parsed(base_title="Game", regions=["Japan"]),
            decision=Decision.DELETE,
        )
        group = GameGroup(key="game", display_title="Game", console="SNES",
                         files=[kept_rom, del_rom])
        plan = ActionPlan(groups=[group])

        result = execute_plan(plan, tmp_path, cfg)

        assert kept.exists()
        assert not delete.exists()
        assert result.success_count == 1

    def test_skipped_files_not_moved(self, tmp_path, cfg):
        src = _write_file(tmp_path / "SNES" / "Game (Japan).sfc")
        rom = RomFile(path=src, parsed=make_parsed(base_title="Game"), decision=Decision.SKIP)
        group = GameGroup(key="game", display_title="Game", console="SNES", files=[rom])
        plan = ActionPlan(groups=[group])

        result = execute_plan(plan, tmp_path, cfg)

        assert src.exists()
        assert result.success_count == 0

    def test_multiple_files_moved(self, tmp_path, cfg):
        files = [
            _write_file(tmp_path / "SNES" / f"Game ({r}).sfc")
            for r in ["Japan", "Europe", "Germany"]
        ]
        plan = _make_plan([(f, Decision.DELETE) for f in files])

        result = execute_plan(plan, tmp_path, cfg)

        assert result.success_count == 3
        assert all(not f.exists() for f in files)

    def test_error_recorded_for_missing_file(self, tmp_path, cfg):
        missing = tmp_path / "SNES" / "Nonexistent (Japan).sfc"
        rom = RomFile(
            path=missing, parsed=make_parsed(base_title="Nonexistent"),
            decision=Decision.DELETE,
        )
        group = GameGroup(key="none", display_title="Nonexistent", console="SNES", files=[rom])
        plan = ActionPlan(groups=[group])

        result = execute_plan(plan, tmp_path, cfg)

        assert result.error_count == 1
        assert result.success_count == 0

    def test_empty_plan_returns_immediately(self, tmp_path, cfg):
        plan = ActionPlan(groups=[])
        result = execute_plan(plan, tmp_path, cfg)
        assert result.success_count == 0
        assert result.error_count == 0

    def test_progress_callback_called(self, tmp_path, cfg):
        files = [
            _write_file(tmp_path / "SNES" / f"Game ({r}).sfc")
            for r in ["Japan", "Europe"]
        ]
        plan = _make_plan([(f, Decision.DELETE) for f in files])

        calls = []
        execute_plan(plan, tmp_path, cfg, progress_cb=lambda d, t: calls.append((d, t)))

        assert len(calls) == 2
        assert calls[-1] == (2, 2)


# ── _prune_empty_dirs ──────────────────────────────────────────────────────────

class TestPruneEmptyDirs:
    def test_removes_empty_directory(self, tmp_path, cfg):
        empty = tmp_path / "SNES" / "M"
        empty.mkdir(parents=True)

        removed = _prune_empty_dirs(tmp_path, cfg.trash_folder)

        assert not empty.exists()
        assert empty in removed

    def test_keeps_non_empty_directory(self, tmp_path, cfg):
        d = tmp_path / "SNES"
        _write_file(d / "Game.sfc")

        removed = _prune_empty_dirs(tmp_path, cfg.trash_folder)

        assert d.exists()
        assert d not in removed

    def test_never_removes_root(self, tmp_path, cfg):
        removed = _prune_empty_dirs(tmp_path, cfg.trash_folder)
        assert tmp_path not in removed

    def test_does_not_remove_trash_folder(self, tmp_path, cfg):
        trash = tmp_path / cfg.trash_folder / "20260101_120000"
        trash.mkdir(parents=True)

        _prune_empty_dirs(tmp_path, cfg.trash_folder)

        assert (tmp_path / cfg.trash_folder).exists()

    def test_removes_nested_empty_dirs(self, tmp_path, cfg):
        # SNES/A/B — both A and B should be removed when both empty
        deep = tmp_path / "SNES" / "A" / "B"
        deep.mkdir(parents=True)

        removed = _prune_empty_dirs(tmp_path, cfg.trash_folder)

        assert not deep.exists()
        assert not (tmp_path / "SNES" / "A").exists()


# ── remove_empty_dirs integration ─────────────────────────────────────────────

class TestRemoveEmptyDirsFlag:
    def test_execute_plan_prunes_when_flag_set(self, tmp_path, cfg):
        subdir = tmp_path / "SNES" / "M"
        src = _write_file(subdir / "Metroid (Japan).sfc")
        plan = _make_plan([(src, Decision.DELETE)])

        result = execute_plan(plan, tmp_path, cfg, remove_empty_dirs=True)

        assert not subdir.exists()
        assert subdir in result.dirs_removed

    def test_execute_plan_keeps_dirs_when_flag_off(self, tmp_path, cfg):
        subdir = tmp_path / "SNES" / "M"
        src = _write_file(subdir / "Metroid (Japan).sfc")
        plan = _make_plan([(src, Decision.DELETE)])

        result = execute_plan(plan, tmp_path, cfg, remove_empty_dirs=False)

        assert subdir.exists()
        assert result.dirs_removed == []
