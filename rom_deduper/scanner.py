"""Walk a directory tree and return RomFile objects."""

from __future__ import annotations
import os
from pathlib import Path
from typing import Callable, Optional

from .config import Config
from .models import RomFile
from .parser import parse_filename


def scan_directory(
    root: Path,
    config: Config,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> list[RomFile]:
    """
    Recursively scan *root* for ROM files using os.scandir.

    os.scandir is preferred over os.walk / pathlib.rglob because DirEntry
    objects cache the stat result returned by the OS directory listing.  On
    Windows this means file sizes are obtained for free from FindNextFile
    rather than requiring a separate stat() syscall per file.

    progress_cb(count, current_path) is called for each ROM file found.
    """
    roms: list[RomFile] = []
    count = 0
    dirs_to_visit: list[str] = [str(root)]

    while dirs_to_visit:
        current = dirs_to_visit.pop()
        try:
            entries = os.scandir(current)
        except PermissionError:
            continue

        with entries:
            for entry in entries:
                if entry.is_dir(follow_symlinks=False):
                    if entry.name != config.trash_folder:
                        dirs_to_visit.append(entry.path)
                    continue

                if not entry.is_file(follow_symlinks=False):
                    continue

                ext = os.path.splitext(entry.name)[1].lower()
                if ext in config.companion_extensions:
                    continue
                if ext not in config.rom_extensions:
                    continue

                try:
                    size = entry.stat(follow_symlinks=False).st_size
                except OSError:
                    size = 0

                full_path = Path(entry.path)
                parsed = parse_filename(full_path)
                roms.append(RomFile(path=full_path, parsed=parsed, size_bytes=size))
                count += 1
                if progress_cb:
                    progress_cb(count, entry.path)

    return roms
