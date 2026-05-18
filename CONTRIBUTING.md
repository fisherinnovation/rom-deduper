# Contributing

Thanks for your interest in improving ROM Deduper. Contributions of all kinds are welcome — bug reports, feature suggestions, code, and documentation.

---

## Getting Started

**1. Clone the repo and create a virtual environment**

```bash
git clone <repo-url>
cd rom-deduper
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate
```

**2. Install dependencies**

```bash
pip install -r requirements.txt
```

**3. Run the tool against a test library to confirm everything works**

```bash
python main.py stats path/to/your/roms
```

---

## How the Code is Organised

```
parser.py    Filename parsing — if No-Intro/Redump tag handling needs fixing, start here
scanner.py   Filesystem walk — touches os.scandir for Windows performance
scorer.py    Grouping and scoring — region/revision priority logic lives here
models.py    Data classes — change the shape of data here, then update dependents
executor.py  File operations — move to trash, prune empty dirs
tui.py       Textual TUI — three screens: ReviewScreen, ConfirmScreen, ResultScreen
main.py      Click CLI entry point
```

---

## Areas Where Contributions Are Especially Welcome

- **Parser edge cases** — unusual No-Intro/Redump tags, multi-disc naming, alternate revision formats
- **New region/language aliases** — `parser.py` has `_REGION_ALIASES` and `_LANG_CODES` dictionaries
- **Scoring improvements** — the formula in `scorer.py:score_rom` is intentionally simple; reasoned changes with examples are welcome
- **Config validation** — `config.py` could surface clearer errors for malformed `config.yaml` files
- **Test coverage** — there are currently no automated tests; unit tests for the parser and scorer would be a great first contribution

---

## Submitting Changes

1. Fork the repository and create a branch from `main`
2. Make your changes — keep commits focused and atomic
3. Test manually against a real (or mock) ROM library
4. Open a pull request with a clear description of what changed and why

There is no formal style enforcer configured, but the codebase follows standard Python conventions (PEP 8, type annotations, no unnecessary comments).

---

## Reporting Bugs

Open an issue and include:

- The command you ran (redact any personal paths if needed)
- The output or error message
- Your OS and Python version
- A sample filename that triggered the problem, if applicable

---

## License

By contributing you agree that your changes will be released under the [MIT License](LICENSE).
