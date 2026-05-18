#!/usr/bin/env python3
"""ROM Deduper — scan, review, and clean up duplicate ROM variants."""

from __future__ import annotations
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.progress import Progress, SpinnerColumn, TimeElapsedColumn, TextColumn

from rom_deduper.config import load_config
from rom_deduper.scanner import scan_directory
from rom_deduper.scorer import build_groups
from rom_deduper.models import ActionPlan
from rom_deduper.executor import execute_plan

console = Console()


_CONFIG_HELP = "Path to a custom config.yaml (default: config.yaml next to main.py)."
_PATH_ARG = click.argument(
    "rom_dir",
    metavar="ROM_DIR",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
)


@click.group(
    context_settings=dict(help_option_names=["-h", "--help"]),
    epilog=(
        "ROM_DIR should be the root of your library (one sub-folder per console).\n\n"
        "Files are never permanently deleted — duplicates are moved to a dated "
        "trash folder inside ROM_DIR so they can be recovered at any time."
    ),
)
def cli() -> None:
    """Scan, review, and clean up duplicate ROM variants.

    Identifies regional / language variants of the same game (e.g. USA, Japan,
    Europe) and keeps the highest-priority version according to the region order
    defined in config.yaml.
    """


@cli.command(
    epilog=(
        "Examples:\n\n\b\n"
        '  python main.py review "O:/Retro Gaming/ROMS"\n'
        '  python main.py review "O:/Retro Gaming/ROMS" --filter-dups\n'
        '  python main.py review "O:/Retro Gaming/ROMS" -e\n'
        '  python main.py review "O:/Retro Gaming/ROMS" -c my_config.yaml'
    ),
)
@_PATH_ARG
@click.option("--config", "-c", "config_path", type=click.Path(exists=True, path_type=Path),
              default=None, metavar="FILE", help=_CONFIG_HELP)
@click.option("--filter-dups", "-d", is_flag=True, default=False,
              help="Start with the list filtered to games that have duplicates only.")
@click.option("--remove-empty-dirs", "-e", is_flag=True, default=None,
              help="After applying, delete directories left empty by the cleanup. "
                   "Overrides the remove_empty_dirs setting in config.yaml.")
def review(rom_dir: Path, config_path: Path | None, filter_dups: bool,
           remove_empty_dirs: bool | None) -> None:
    """Scan ROM_DIR and open an interactive TUI to review duplicates.

    Scans ROM_DIR for ROM files, scores every variant of each game by region
    and revision, then opens a full-screen review interface. Nothing is moved
    until you press 'a' inside the TUI to apply the plan.
    """
    from rom_deduper.tui import ReviewScreen

    cfg = load_config(config_path)
    if remove_empty_dirs is not None:
        cfg.remove_empty_dirs = remove_empty_dirs

    _print_review_header(rom_dir, cfg)
    plan = _scan_and_plan(rom_dir, cfg)

    if not plan.groups:
        console.print("[yellow]No ROM files found.[/yellow]")
        sys.exit(0)

    if not plan.files_to_delete:
        console.print("[green]Library is already clean — no duplicates found.[/green]")
        sys.exit(0)

    _print_scan_summary(plan, rom_dir, cfg)

    app = ReviewScreen(plan=plan, root=rom_dir, config=cfg)
    if filter_dups:
        app.show_dups_only = True
    app.run()


@cli.command(
    epilog=(
        "Examples:\n\n\b\n"
        '  python main.py apply "O:/Retro Gaming/ROMS" --dry-run\n'
        '  python main.py apply "O:/Retro Gaming/ROMS"\n'
        '  python main.py apply "O:/Retro Gaming/ROMS" -e'
    ),
)
@_PATH_ARG
@click.option("--config", "-c", "config_path", type=click.Path(exists=True, path_type=Path),
              default=None, metavar="FILE", help=_CONFIG_HELP)
@click.option("--dry-run", is_flag=True, default=False,
              help="Preview which files would be moved without touching anything.")
@click.option("--remove-empty-dirs", "-e", is_flag=True, default=None,
              help="After applying, delete directories left empty by the cleanup. "
                   "Overrides the remove_empty_dirs setting in config.yaml.")
def apply(rom_dir: Path, config_path: Path | None, dry_run: bool,
          remove_empty_dirs: bool | None) -> None:
    """Scan ROM_DIR and apply the deduplication plan immediately (no TUI).

    Scores every variant of each game and moves lower-priority duplicates to a
    dated trash folder inside ROM_DIR. Use --dry-run to see the plan first.
    """
    cfg = load_config(config_path)
    if remove_empty_dirs is not None:
        cfg.remove_empty_dirs = remove_empty_dirs

    plan = _scan_and_plan(rom_dir, cfg)
    to_del = plan.files_to_delete

    if not to_del:
        console.print("[green]Nothing to delete — library is already clean.[/green]")
        return

    console.print(f"\n[bold]Files to delete:[/bold] {len(to_del)}")
    for f in to_del[:20]:
        console.print(f"  [red]✗[/red] {f.path}")
    if len(to_del) > 20:
        console.print(f"  … and {len(to_del) - 20} more")
    if cfg.remove_empty_dirs:
        console.print("[dim]Empty directories will also be removed.[/dim]")

    if dry_run:
        console.print("\n[yellow]Dry run — no files moved.[/yellow]")
        return

    if not click.confirm(f"\nMove {len(to_del)} file(s) to trash?"):
        console.print("Aborted.")
        return

    result = execute_plan(plan, rom_dir, cfg, remove_empty_dirs=cfg.remove_empty_dirs)
    console.print(f"\n[green]✓ {result.success_count} file(s) moved to trash.[/green]")
    if result.dirs_removed:
        console.print(f"[green]✓ {len(result.dirs_removed)} empty director(ies) removed.[/green]")
    if result.errors:
        console.print(f"[red]{result.error_count} error(s):[/red]")
        for p, msg in result.errors:
            console.print(f"  {p}: {msg}")


@cli.command(
    epilog="Example:\n\n\b\n  python main.py stats \"O:/Retro Gaming/ROMS\"",
)
@_PATH_ARG
@click.option("--config", "-c", "config_path", type=click.Path(exists=True, path_type=Path),
              default=None, metavar="FILE", help=_CONFIG_HELP)
def stats(rom_dir: Path, config_path: Path | None) -> None:
    """Print a duplicate summary for ROM_DIR without opening the TUI.

    No files are moved. Use this to get a quick picture of how many duplicates
    exist and how much space could be recovered before committing to a cleanup.
    """
    cfg = load_config(config_path)
    plan = _scan_and_plan(rom_dir, cfg)

    total = plan.total_files
    games = len(plan.groups)
    dup_groups = len(plan.groups_with_duplicates)
    to_del = plan.files_to_delete
    size_savings = sum(f.size_bytes for f in to_del)

    console.print(f"\n[bold]Library:[/bold] {rom_dir}")
    console.print(f"  Total files  : {total}")
    console.print(f"  Unique games : {games}")
    console.print(f"  Dup groups   : {dup_groups}")
    console.print(f"  Files to del : {len(to_del)}")
    console.print(f"  Space savings: {_fmt_size(size_savings)}\n")


# ── Helpers ───────────────────────────────────────────────────────────────────

def _print_review_header(rom_dir: Path, cfg) -> None:
    """Print a summary of what the review run will do, before scanning starts."""
    top_regions = " › ".join(cfg.region_priority[:5])
    if len(cfg.region_priority) > 5:
        top_regions += f" › … ({len(cfg.region_priority)} total)"

    trash_path = rom_dir / cfg.trash_folder

    grid = Table.grid(padding=(0, 2))
    grid.add_column(style="dim")
    grid.add_column()
    grid.add_row("Library", str(rom_dir))
    grid.add_row("Region priority", top_regions)
    grid.add_row("Removed files go to", str(trash_path))
    grid.add_row(
        "Empty directories",
        "[green]will be removed[/green]" if cfg.remove_empty_dirs
        else "[dim]will be kept[/dim]",
    )

    console.print()
    console.print(Panel(
        grid,
        title="[bold]ROM Deduper — Review[/bold]",
        subtitle="[dim]scanning library…[/dim]",
        border_style="blue",
        padding=(1, 2),
    ))
    console.print()


def _print_scan_summary(plan: ActionPlan, rom_dir: Path, cfg) -> None:
    """Print plan stats and TUI key bindings after scanning, before opening the TUI."""
    to_del = plan.files_to_delete
    dup_groups = plan.groups_with_duplicates
    savings = sum(f.size_bytes for f in to_del)

    stats = Table.grid(padding=(0, 2))
    stats.add_column(style="dim")
    stats.add_column()
    stats.add_row("Total files",  f"[bold]{plan.total_files:,}[/bold]")
    stats.add_row("Unique games", f"[bold]{len(plan.groups):,}[/bold]")
    stats.add_row(
        "Duplicates found",
        f"[red]{len(to_del):,}[/red] files across [red]{len(dup_groups):,}[/red] games"
        + (f"  ([dim]~{_fmt_size(savings)} recoverable[/dim])" if savings else ""),
    )
    stats.add_row(
        "Action on apply",
        f"Move duplicates to [italic]{rom_dir / cfg.trash_folder}[/italic]",
    )

    keys = Table.grid(padding=(0, 2))
    keys.add_column(style="bold cyan", no_wrap=True)
    keys.add_column(style="dim")
    keys.add_row("k", "cycle which variant to keep")
    keys.add_row("s", "skip group — leave all files untouched")
    keys.add_row("e", "toggle empty-directory removal")
    keys.add_row("f", "filter to games with duplicates only")
    keys.add_row("a", "apply the plan (moves files to trash)")
    keys.add_row("q", "quit without making any changes")

    body = Table.grid(padding=(0, 0))
    body.add_column()
    body.add_row(stats)
    body.add_row(Text(""))
    body.add_row(Text("TUI controls", style="dim"))
    body.add_row(keys)

    console.print(Panel(
        body,
        title="[bold]Scan complete[/bold]",
        subtitle="[dim]opening review TUI…[/dim]",
        border_style="green",
        padding=(1, 2),
    ))
    console.print()


def _scan_and_plan(rom_dir: Path, cfg) -> ActionPlan:
    from rich.progress import BarColumn, MofNCompleteColumn

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TimeElapsedColumn(),
        TextColumn("[dim]{task.fields[current]}[/dim]", markup=True),
        transient=True,
        console=console,
    ) as progress:
        # ── Phase 1: scan ────────────────────────────────────────────────────
        scan_task = progress.add_task("Scanning…", total=None, current="")

        def _scan_cb(count: int, current: str) -> None:
            p = Path(current)
            tail = "/".join(p.parts[-2:]) if len(p.parts) >= 2 else p.name
            progress.update(scan_task, description=f"Scanning… {count:,} files", current=tail[-70:])

        roms = scan_directory(rom_dir, cfg, progress_cb=_scan_cb)
        progress.update(scan_task, description=f"Scanned {len(roms):,} files", current="")

        # ── Phase 2: group + score ───────────────────────────────────────────
        group_task = progress.add_task("Grouping…", total=None, current="")
        _group_total_known = False

        def _group_cb(done: int, total: int) -> None:
            nonlocal _group_total_known
            if not _group_total_known:
                progress.update(group_task, total=total)
                _group_total_known = True
            progress.update(group_task, completed=done,
                            description=f"Grouping… {done:,}/{total:,} games")

        groups = build_groups(roms, cfg, root=rom_dir, progress_cb=_group_cb)

    console.print(
        f"[dim]Found {len(roms):,} files · {len(groups):,} games "
        f"· {sum(1 for g in groups if g.has_duplicates):,} with duplicates[/dim]"
    )
    return ActionPlan(groups=groups)


def _fmt_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


if __name__ == "__main__":
    cli()
