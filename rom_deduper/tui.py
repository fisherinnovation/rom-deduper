"""Interactive TUI for reviewing and applying the deduplication plan."""

from __future__ import annotations
from pathlib import Path

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, ScrollableContainer
from textual.screen import ModalScreen, Screen
from textual.widgets import DataTable, Footer, Header, Label, Button, Static
from textual.reactive import reactive
from textual.worker import Worker, WorkerState

from .config import Config
from .models import ActionPlan, Decision, GameGroup
from .executor import execute_plan, ExecutionResult


# ── Helpers ───────────────────────────────────────────────────────────────────

def _fmt_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _decision_markup(d: Decision) -> str:
    return {"keep": "[green]KEEP[/]", "delete": "[red]DEL [/]", "skip": "[yellow]SKIP[/]"}[d.value]


def _group_status(group: GameGroup) -> str:
    dups = group.delete_count
    mod = " [yellow]*[/]" if group.user_modified else ""
    return (f"[red]{dups}✗[/]{mod}" if dups else f"[dim]·[/]{mod}")


# ── Confirm modal ─────────────────────────────────────────────────────────────

class ConfirmScreen(ModalScreen[bool]):
    def __init__(self, delete_count: int, trash_path: str, remove_empty_dirs: bool) -> None:
        super().__init__()
        self._count = delete_count
        self._trash = trash_path
        self._remove_empty_dirs = remove_empty_dirs

    def compose(self) -> ComposeResult:
        with Vertical(id="confirm-dialog"):
            yield Label(f"[bold]Move {self._count:,} file(s) to trash?[/bold]",
                        id="confirm-title", markup=True)
            yield Label(f"[dim]{self._trash}[/dim]", markup=True)
            yield Label("Files can be restored by moving them back from the trash folder.")
            if self._remove_empty_dirs:
                yield Label("[yellow]Empty directories will also be permanently removed.[/yellow]",
                            markup=True)
            with Horizontal(id="confirm-buttons"):
                yield Button("Apply", variant="error", id="btn-apply")
                yield Button("Cancel", variant="default", id="btn-cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "btn-apply")


# ── Result screen ─────────────────────────────────────────────────────────────

class ResultScreen(Screen):
    CSS = """
    ResultScreen {
        align: center middle;
        background: $background 80%;
    }
    #result-dialog {
        background: $surface;
        border: thick $primary;
        padding: 2 4;
        width: 72;
        height: auto;
        max-height: 80vh;
    }
    #result-title {
        text-style: bold;
        margin-bottom: 1;
    }
    #result-title.success { color: $success; }
    #result-title.error   { color: $error; }
    #result-stats { margin-bottom: 1; }
    #result-stats Static { color: $text; }
    #error-header { color: $error; margin-top: 1; margin-bottom: 0; }
    #error-list {
        max-height: 12;
        border: solid $primary-darken-2;
        padding: 0 1;
        margin-bottom: 1;
    }
    #error-list Static { color: $error; }
    #result-buttons {
        margin-top: 1;
        layout: horizontal;
        align: right middle;
        height: 3;
    }
    """

    BINDINGS = [
        Binding("q", "close", "Close", show=True),
        Binding("enter", "close", "Close", show=False),
        Binding("escape", "close", "Close", show=False),
    ]

    def __init__(self, result: "ExecutionResult", trash_path: str) -> None:
        super().__init__()
        self._result = result
        self._trash_path = trash_path

    def compose(self) -> ComposeResult:
        r = self._result
        has_errors = r.error_count > 0
        title_cls = "error" if has_errors else "success"
        title_text = (
            "Completed with errors" if has_errors
            else "Done" if r.success_count
            else "Nothing was moved"
        )

        with Vertical(id="result-dialog"):
            yield Label(title_text, id="result-title", classes=title_cls, markup=False)

            with Vertical(id="result-stats"):
                yield Static(f"Files moved to trash : {r.success_count:,}")
                yield Static(f"Space freed          : {_fmt_size(r.bytes_saved)}")
                if r.dirs_removed:
                    yield Static(f"Empty dirs removed   : {len(r.dirs_removed):,}")
                yield Static(f"Trash folder         : {self._trash_path}")
                if r.error_count:
                    yield Static(f"Errors               : {r.error_count:,}")

            if has_errors:
                yield Label("Errors:", id="error-header")
                with ScrollableContainer(id="error-list"):
                    for path, msg in r.errors[:100]:
                        yield Static(f"{path.name}: {msg}")
                    if len(r.errors) > 100:
                        yield Static(f"… and {len(r.errors) - 100} more")

            with Horizontal(id="result-buttons"):
                yield Button("Close  (q)", variant="primary", id="btn-close")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "btn-close":
            self.action_close()

    def action_close(self) -> None:
        self.app.exit()


# ── Main app ──────────────────────────────────────────────────────────────────

class ReviewScreen(App):
    CSS = """
    Screen { layout: vertical; }

    #main-area {
        layout: horizontal;
        height: 1fr;
    }
    #group-list {
        width: 50;
        border-right: solid $primary-darken-2;
    }
    #group-list DataTable { height: 1fr; }

    #detail-panel {
        width: 1fr;
        layout: vertical;
        padding: 0 1;
    }
    #detail-title {
        height: auto;
        color: $accent;
        text-style: bold;
        padding: 0 0 1 0;
    }
    #file-table { height: 1fr; }

    #stats-bar {
        height: 3;
        background: $surface;
        border-top: solid $primary-darken-2;
        padding: 0 2;
        layout: horizontal;
        align: left middle;
    }
    #stats-label { width: 1fr; }

    ConfirmScreen { align: center middle; }
    #confirm-dialog {
        background: $surface;
        border: thick $primary;
        padding: 2 4;
        width: 64;
        height: auto;
    }
    #confirm-title  { margin-bottom: 1; }
    #confirm-buttons {
        margin-top: 2;
        layout: horizontal;
        align: right middle;
        height: 3;
    }
    #confirm-buttons Button { margin-left: 2; }
    """

    BINDINGS = [
        Binding("k", "toggle_keep", "Toggle keep"),
        Binding("s", "toggle_skip", "Skip group"),
        Binding("e", "toggle_empty_dirs", "Empty dirs"),
        Binding("f", "filter_dups", "All / dups only"),
        Binding("a", "apply_plan", "Apply plan"),
        Binding("q", "quit", "Quit"),
    ]

    show_dups_only: reactive[bool] = reactive(True)
    remove_empty_dirs: reactive[bool] = reactive(False)
    selected_index: reactive[int] = reactive(0)

    def __init__(self, plan: ActionPlan, root: Path, config: Config) -> None:
        super().__init__()
        self._plan = plan
        self._root = root
        self._config = config
        self._all_groups = plan.groups
        self._visible_groups: list[GameGroup] = [g for g in self._all_groups if g.has_duplicates]
        self.remove_empty_dirs = config.remove_empty_dirs

    # ── Layout ────────────────────────────────────────────────────────────────

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        with Horizontal(id="main-area"):
            with Vertical(id="group-list"):
                yield DataTable(id="group-table", cursor_type="row", zebra_stripes=True)
            with Vertical(id="detail-panel"):
                yield Label("← select a game", id="detail-title", markup=True)
                yield DataTable(id="file-table", cursor_type="row")
        with Horizontal(id="stats-bar"):
            yield Label("", id="stats-label", markup=True)
            yield Button("Apply (a)", variant="error", id="apply-btn")
        yield Footer()

    def on_mount(self) -> None:
        gt = self.query_one("#group-table", DataTable)
        gt.add_column("", key="status", width=5)
        gt.add_column("Console", key="console", width=14)
        gt.add_column("Ext", key="ext", width=6)
        gt.add_column("Title", key="title")
        self._populate_group_table()

        ft = self.query_one("#file-table", DataTable)
        ft.add_columns("", "Path", "Regions", "Rev", "Flags", "Score", "Size")

        self._refresh_stats()

    # ── Group table ───────────────────────────────────────────────────────────

    def _populate_group_table(self) -> None:
        gt = self.query_one("#group-table", DataTable)
        gt.clear()
        for i, group in enumerate(self._visible_groups):
            gt.add_row(
                _group_status(group),
                group.console[:14],
                group.extension,
                group.display_title[:30],
                key=str(i),
            )
        if self._visible_groups:
            gt.move_cursor(row=0)

    def _refresh_group_row(self, group: GameGroup) -> None:
        try:
            idx = self._visible_groups.index(group)
        except ValueError:
            return
        gt = self.query_one("#group-table", DataTable)
        gt.update_cell(str(idx), "status", _group_status(group), update_width=False)
        gt.update_cell(str(idx), "ext", group.extension, update_width=False)
        gt.update_cell(str(idx), "title", group.display_title[:30], update_width=False)

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id != "group-table" or event.row_key is None:
            return
        idx = int(event.row_key.value)
        if 0 <= idx < len(self._visible_groups):
            self.selected_index = idx
            self._populate_detail(self._visible_groups[idx])

    # ── Detail table ──────────────────────────────────────────────────────────

    def _populate_detail(self, group: GameGroup) -> None:
        self.query_one("#detail-title", Label).update(
            f"[bold cyan]{group.console}[/bold cyan]  "
            f"[dim]{group.extension}[/dim]  "
            f"[bold]{group.display_title}[/bold]"
        )
        ft = self.query_one("#file-table", DataTable)
        ft.clear()
        for rom in group.files:
            p = rom.parsed
            regions = ", ".join(p.regions) or "?"
            if p.revision is not None:
                rev = f"Rev {p.revision}"
            elif p.rev_letter:
                rev = f"Rev {p.rev_letter}"
            elif p.version:
                rev = f"v{p.version}"
            else:
                rev = ""
            flags = " ".join(p.special_flags)
            if p.is_verified:
                flags = ("[!] " + flags).strip()
            if p.is_bad_dump:
                flags = "[bad] " + flags
            try:
                rel = rom.path.relative_to(self._root)
                path_str = "/".join(rel.parts)
            except ValueError:
                path_str = rom.filename
            ft.add_row(
                _decision_markup(rom.decision),
                path_str,
                regions,
                rev,
                flags or "-",
                str(rom.score),
                _fmt_size(rom.size_bytes),
            )

    # ── Key actions ───────────────────────────────────────────────────────────

    def action_toggle_keep(self) -> None:
        if not self._visible_groups:
            return
        group = self._visible_groups[self.selected_index]
        keep_idx = next((i for i, f in enumerate(group.files) if f.decision == Decision.KEEP), 0)
        next_keep = (keep_idx + 1) % len(group.files)
        for i, f in enumerate(group.files):
            f.decision = Decision.KEEP if i == next_keep else Decision.DELETE
        group.user_modified = True
        self._populate_detail(group)
        self._refresh_group_row(group)
        self._refresh_stats()

    def action_toggle_skip(self) -> None:
        if not self._visible_groups:
            return
        group = self._visible_groups[self.selected_index]
        all_skipped = all(f.decision == Decision.SKIP for f in group.files)
        if all_skipped:
            for i, f in enumerate(group.files):
                f.decision = Decision.KEEP if i == 0 else Decision.DELETE
        else:
            for f in group.files:
                f.decision = Decision.SKIP
        group.user_modified = True
        self._populate_detail(group)
        self._refresh_group_row(group)
        self._refresh_stats()

    def action_toggle_empty_dirs(self) -> None:
        self.remove_empty_dirs = not self.remove_empty_dirs
        self._refresh_stats()

    def action_filter_dups(self) -> None:
        self.show_dups_only = not self.show_dups_only
        self._visible_groups = [
            g for g in self._all_groups
            if not self.show_dups_only or g.has_duplicates
        ]
        self._populate_group_table()
        self.selected_index = 0
        self._refresh_stats()

    def action_apply_plan(self) -> None:
        to_del = self._plan.files_to_delete
        if not to_del:
            self.notify("Nothing to delete.", severity="information")
            return
        self.push_screen(
            ConfirmScreen(len(to_del), str(self._root / self._config.trash_folder),
                          self.remove_empty_dirs),
            self._on_confirm,
        )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "apply-btn":
            self.action_apply_plan()

    def _on_confirm(self, confirmed: bool) -> None:
        if not confirmed:
            return
        btn = self.query_one("#apply-btn", Button)
        btn.disabled = True
        btn.label = "Working…"

        remove_empty_dirs = self.remove_empty_dirs
        total = len(self._plan.files_to_delete)

        def _progress(done: int, total: int) -> None:
            # Throttle UI updates — posting every file would flood the event loop
            if done % 50 == 0 or done == total:
                self.call_from_thread(
                    self.query_one("#stats-label", Label).update,
                    f"Moving files… [bold]{done:,}[/bold] / [bold]{total:,}[/bold]",
                )

        def _run() -> ExecutionResult:
            return execute_plan(
                self._plan, self._root, self._config,
                remove_empty_dirs=remove_empty_dirs,
                progress_cb=_progress,
            )

        self.run_worker(_run, thread=True, name="execute_plan")

    def on_worker_state_changed(self, event: Worker.StateChanged) -> None:
        if event.worker.name != "execute_plan":
            return

        if event.state not in (WorkerState.SUCCESS, WorkerState.ERROR):
            return

        btn = self.query_one("#apply-btn", Button)
        btn.disabled = False
        btn.label = "Apply (a)"

        trash_path = str(self._root / self._config.trash_folder)

        if event.state == WorkerState.SUCCESS:
            result: ExecutionResult = event.worker.result
        else:
            result = ExecutionResult(errors=[(self._root, str(event.worker.error))])

        self.push_screen(ResultScreen(result, trash_path))

    # ── Stats bar ─────────────────────────────────────────────────────────────

    def _refresh_stats(self) -> None:
        to_del = self._plan.files_to_delete
        label = self.query_one("#stats-label", Label)
        filter_note = "  [yellow][dups only][/]" if self.show_dups_only else "  [dim][all][/]"
        empty_note = "  [green][+empty dirs][/]" if self.remove_empty_dirs else ""
        label.update(
            f"[bold]{self._plan.total_files:,}[/] files · "
            f"[bold]{len(self._plan.groups):,}[/] games · "
            f"[red]{len(to_del):,}[/] to delete "
            f"([dim]{_fmt_size(sum(f.size_bytes for f in to_del))}[/])"
            f"{filter_note}{empty_note}",
        )
