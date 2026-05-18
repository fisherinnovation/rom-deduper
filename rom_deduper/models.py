from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional


class Decision(str, Enum):
    KEEP = "keep"
    DELETE = "delete"
    SKIP = "skip"  # user manually flagged — do not touch


@dataclass
class ParsedName:
    """Structured data extracted from a No-Intro / Redump filename."""
    base_title: str
    regions: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    revision: Optional[int] = None       # Rev 1, Rev 2 …
    rev_letter: Optional[str] = None     # Rev A, Rev B …
    version: Optional[str] = None        # v1.0, v1.1 …
    is_verified: bool = False            # [!]
    is_bad_dump: bool = False            # [b]
    is_bios: bool = False                # [BIOS]
    special_flags: list[str] = field(default_factory=list)  # Beta, Demo, Proto …
    extra_tags: list[str] = field(default_factory=list)     # unrecognised tags


@dataclass
class RomFile:
    path: Path
    parsed: ParsedName
    score: int = 0
    decision: Decision = Decision.DELETE
    size_bytes: int = 0  # populated at scan time; never calls stat() later

    @property
    def filename(self) -> str:
        return self.path.name

    @property
    def console(self) -> str:
        return self.path.parent.name


@dataclass
class GameGroup:
    """All ROM variants that share the same normalised base title and file extension."""
    key: str                    # normalised title used for grouping
    display_title: str          # human-readable title (from first file found)
    console: str
    extension: str = ""         # e.g. ".cdi" — only same-ext files are ever grouped
    files: list[RomFile] = field(default_factory=list)
    user_modified: bool = False  # True if user overrode the auto decision

    @property
    def keep_file(self) -> Optional[RomFile]:
        for f in self.files:
            if f.decision == Decision.KEEP:
                return f
        return None

    @property
    def delete_count(self) -> int:
        return sum(1 for f in self.files if f.decision == Decision.DELETE)

    @property
    def has_duplicates(self) -> bool:
        return len(self.files) > 1


@dataclass
class ActionPlan:
    groups: list[GameGroup] = field(default_factory=list)

    @property
    def total_files(self) -> int:
        return sum(len(g.files) for g in self.groups)

    @property
    def files_to_delete(self) -> list[RomFile]:
        return [f for g in self.groups for f in g.files if f.decision == Decision.DELETE]

    @property
    def files_to_keep(self) -> list[RomFile]:
        return [f for g in self.groups for f in g.files if f.decision == Decision.KEEP]

    @property
    def groups_with_duplicates(self) -> list[GameGroup]:
        return [g for g in self.groups if g.has_duplicates]
