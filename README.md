# ROM Deduper

![ROM Deduper review TUI](static/image.png)

A fast, safe CLI tool for finding and removing duplicate ROM variants from large retro gaming libraries.

ROM sets in No-Intro and Redump format often contain multiple regional releases of the same game — USA, Japan, Europe, and more. ROM Deduper identifies these groups, scores each variant by your preferred region order and revision, and lets you review the plan before anything is touched. Files are never permanently deleted; duplicates are moved to a dated trash folder so they can be recovered at any time.

---

## Features

- Parses No-Intro and Redump naming conventions (regions, revisions, languages, flags)
- Scores variants by configurable region and language priority
- Penalises bad dumps, betas, demos, and prototypes automatically
- Groups files by extension — `.cdi` and `.bin` files are never compared against each other
- Interactive full-screen TUI for reviewing and overriding decisions before applying
- Non-destructive: all "deleted" files move to `.rom_deduper_trash/<timestamp>/` inside your library
- Optional empty-directory cleanup after moving files
- `apply` command for headless/scripted runs
- `stats` command for a quick library summary without touching anything

---

## Requirements

- Python 3.10+
- Windows, macOS, or Linux

```
pip install textual pyyaml click rich
```

Or install from the requirements file:

```
pip install -r requirements.txt
```

---

## Quick Start

```
# Review duplicates in an interactive TUI
python main.py review "O:\Retro Gaming\ROMS"

# See what would be moved without touching anything
python main.py apply "O:\Retro Gaming\ROMS" --dry-run

# Apply immediately with no TUI
python main.py apply "O:\Retro Gaming\ROMS"

# Print a summary and exit
python main.py stats "O:\Retro Gaming\ROMS"
```

---

## Commands

### `review`

Scans the library, then opens an interactive TUI to review and adjust decisions before applying.

```
python main.py review ROM_DIR [OPTIONS]

Options:
  -d, --filter-dups          Start with the list filtered to games that have
                             duplicates only (default: show all games)
  -e, --remove-empty-dirs    After applying, delete directories left empty by
                             the cleanup
  -c, --config FILE          Path to a custom config.yaml
  -h, --help                 Show this message and exit
```

**TUI key bindings:**

| Key | Action |
|-----|--------|
| `k` | Cycle which variant to keep for the selected game |
| `s` | Skip the selected group — leave all its files untouched |
| `e` | Toggle empty-directory removal |
| `f` | Toggle filter between all games / duplicates only |
| `a` | Apply the plan (moves files to trash) |
| `q` | Quit without making any changes |

### `apply`

Scores and moves duplicates immediately without opening the TUI. Prompts for confirmation unless `--dry-run` is given.

```
python main.py apply ROM_DIR [OPTIONS]

Options:
  --dry-run                  Preview which files would be moved; touch nothing
  -e, --remove-empty-dirs    After applying, delete directories left empty
  -c, --config FILE          Path to a custom config.yaml
  -h, --help                 Show this message and exit
```

### `stats`

Prints a duplicate summary and exits. No files are moved.

```
python main.py stats ROM_DIR [OPTIONS]

Options:
  -c, --config FILE          Path to a custom config.yaml
  -h, --help                 Show this message and exit
```

---

## Library Layout

ROM Deduper expects your library to be organised with one sub-folder per console:

```
ROMS/
  Game Boy Advance/
    Metroid Fusion (USA).gba
    Metroid Fusion (Europe).gba
  SNES/
    Super Metroid (USA).sfc
    Super Metroid (Japan, USA).sfc
  Dreamcast/
    Shenmue (USA).cdi
    Shenmue (Japan).cdi
```

The first folder level under `ROM_DIR` is used as the console name. Games nested in alphabetical sub-folders (e.g. `SNES/M/Metroid...`) are handled correctly — the console is always the top-level directory, not the immediate parent.

---

## Scoring

Each ROM variant is given a numeric score. The highest-scoring file in a group is kept; the rest are marked for deletion. The scoring formula, in descending priority:

1. **Bad dump** → score 0 (always deleted)
2. **BIOS file** → score 1 (kept but never preferred over a real game)
3. **Special flags** (Beta, Demo, Proto, etc.) → −500
4. **Region rank** → up to +300 (first match in `region_priority` wins)
5. **Verified good dump** `[!]` → +50
6. **Revision / version** → up to +80 / +40
7. **Language rank** → up to +30 (tiebreaker)
8. **No region tag** → −100 (if `penalize_untagged: true`)

Files with identical scores retain the order they appear after sorting, so results are stable across runs.

---

## Configuration

Copy or edit `config.yaml` next to `main.py`. Pass a different file with `-c`.

```yaml
# Region priority — first match wins
region_priority:
  - USA
  - World
  - Europe
  - Japan
  # ... add or reorder to taste

# Language tiebreaker
language_priority:
  - English
  - French
  # ...

# File extensions recognised as ROMs (case-insensitive)
rom_extensions:
  - .sfc
  - .gba
  - .cdi
  # ...

# Companion files that travel alongside a main image — skipped entirely
companion_extensions:
  - .cue
  - .gdi
  - .ccd
  # ...

# Name of the trash folder created inside ROM_DIR
trash_folder: .rom_deduper_trash

# Penalise ROMs with no region tag
penalize_untagged: true

# Remove empty directories after moving files to trash
remove_empty_dirs: false
```

---

## Safety Model

- **Nothing is ever permanently deleted.** Files are moved to `ROM_DIR/.rom_deduper_trash/<YYYYMMDD_HHMMSS>/` which mirrors the original directory structure.
- To recover a file, move it back from the trash folder to its original location.
- The trash folder is excluded from all subsequent scans — previously trashed files will never be re-evaluated.
- Empty-directory removal (when enabled) only deletes directories, not files, and never touches the trash folder.

---

## Project Structure

```
rom_deduper/
  parser.py     — Parses No-Intro/Redump filenames into structured data
  scanner.py    — Walks the library with os.scandir (fast on Windows)
  scorer.py     — Groups ROMs by title+extension, scores and assigns decisions
  models.py     — Data classes: ParsedName, RomFile, GameGroup, ActionPlan
  executor.py   — Moves files to trash, prunes empty dirs
  config.py     — Loads and validates config.yaml
  tui.py        — Textual TUI: ReviewScreen, ConfirmScreen, ResultScreen
main.py         — Click CLI entry point (review / apply / stats)
config.yaml     — Default configuration
```

---

## License

MIT — see [LICENSE](LICENSE).
