"""Apply an action plan by moving files to a dated trash folder."""

from __future__ import annotations
import os
import shutil
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass, field
from typing import Callable, Optional

from .config import Config
from .models import ActionPlan, Decision, RomFile


@dataclass
class ExecutionResult:
    moved: list[tuple[Path, Path]] = field(default_factory=list)   # (src, dst)
    errors: list[tuple[Path, str]] = field(default_factory=list)   # (src, msg)
    dirs_removed: list[Path] = field(default_factory=list)
    bytes_saved: int = 0

    @property
    def success_count(self) -> int:
        return len(self.moved)

    @property
    def error_count(self) -> int:
        return len(self.errors)


def _prune_empty_dirs(root: Path, trash_folder_name: str) -> list[Path]:
    """
    Walk root bottom-up and remove directories that are empty after file moves.
    Never removes root itself or anything inside the trash folder.
    """
    removed: list[Path] = []
    for dirpath, _dirnames, _filenames in os.walk(root, topdown=False):
        p = Path(dirpath)
        if p == root:
            continue
        try:
            if p.relative_to(root).parts[0] == trash_folder_name:
                continue
        except ValueError:
            continue
        try:
            p.rmdir()  # raises OSError if not empty — safe to call unconditionally
            removed.append(p)
        except OSError:
            pass
    return removed


def execute_plan(
    plan: ActionPlan,
    root: Path,
    config: Config,
    dry_run: bool = False,
    remove_empty_dirs: bool = False,
    progress_cb: Optional[Callable[[int, int], None]] = None,
) -> ExecutionResult:
    """
    Move all DELETE files into a timestamped trash subfolder.

    The trash folder mirrors the original directory structure so files can be
    recovered by moving them back. If remove_empty_dirs is True, any directories
    left empty after the move are deleted (not trashed — they held no data).

    progress_cb(moved_so_far, total) is called after each file is processed.
    """
    result = ExecutionResult()
    files_to_delete = plan.files_to_delete

    if not files_to_delete and not remove_empty_dirs:
        return result

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    trash_root = root / config.trash_folder / timestamp
    total = len(files_to_delete)

    for i, rom in enumerate(files_to_delete):
        try:
            rel = rom.path.relative_to(root)
            dest = trash_root / rel

            if not dry_run:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(rom.path), str(dest))

            result.moved.append((rom.path, dest))
            result.bytes_saved += rom.size_bytes
        except Exception as exc:
            result.errors.append((rom.path, str(exc)))

        if progress_cb:
            progress_cb(i + 1, total)

    if remove_empty_dirs and not dry_run:
        result.dirs_removed = _prune_empty_dirs(root, config.trash_folder)

    return result
