from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import yaml


@dataclass
class Config:
    region_priority: list[str] = field(default_factory=lambda: [
        "USA", "World", "Europe", "Australia",
        "Germany", "France", "Spain", "Italy",
        "Japan", "Unknown",
    ])
    language_priority: list[str] = field(default_factory=lambda: [
        "English", "French", "German", "Spanish",
        "Italian", "Portuguese", "Japanese",
    ])
    rom_extensions: set[str] = field(default_factory=lambda: {
        ".nes", ".unf", ".sfc", ".smc", ".swc", ".fig",
        ".n64", ".z64", ".v64", ".gb", ".gbc", ".gba",
        ".nds", ".3ds", ".cia", ".gcm", ".gcz", ".iso",
        ".wbfs", ".xci", ".nsp", ".bin", ".cue", ".img",
        ".mdf", ".cso", ".pbp", ".md", ".gen", ".smd",
        ".sms", ".gg", ".gdi", ".cdi", ".chd", ".zip",
        ".7z", ".a26", ".a52", ".a78", ".lnx", ".pce",
        ".ws", ".wsc", ".neo", ".rom",
    })
    companion_extensions: set[str] = field(default_factory=lambda: {
        ".cue", ".toc", ".gdi", ".ccd", ".sub", ".sbi",
    })
    trash_folder: str = ".rom_deduper_trash"
    penalize_untagged: bool = True
    min_group_size: int = 1
    remove_empty_dirs: bool = False

    def region_rank(self, region: str) -> int:
        """Lower = higher priority. Unknown regions get lowest priority."""
        try:
            return self.region_priority.index(region)
        except ValueError:
            return len(self.region_priority)

    def language_rank(self, language: str) -> int:
        try:
            return self.language_priority.index(language)
        except ValueError:
            return len(self.language_priority)


def load_config(path: Optional[Path] = None) -> Config:
    cfg = Config()
    if path is None:
        # Look for config.yaml next to this package
        candidates = [
            Path.cwd() / "config.yaml",
            Path(__file__).parent.parent / "config.yaml",
        ]
        for c in candidates:
            if c.exists():
                path = c
                break

    if path and path.exists():
        with open(path) as f:
            data = yaml.safe_load(f) or {}
        if "region_priority" in data:
            cfg.region_priority = data["region_priority"]
        if "language_priority" in data:
            cfg.language_priority = data["language_priority"]
        if "rom_extensions" in data:
            cfg.rom_extensions = {e.lower() for e in data["rom_extensions"]}
        if "companion_extensions" in data:
            cfg.companion_extensions = {e.lower() for e in data["companion_extensions"]}
        if "trash_folder" in data:
            cfg.trash_folder = data["trash_folder"]
        if "penalize_untagged" in data:
            cfg.penalize_untagged = bool(data["penalize_untagged"])
        if "min_group_size" in data:
            cfg.min_group_size = int(data["min_group_size"])
        if "remove_empty_dirs" in data:
            cfg.remove_empty_dirs = bool(data["remove_empty_dirs"])

    return cfg
