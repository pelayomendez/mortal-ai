# mortal — Build Plan

Ordered, incremental. Each phase leaves the repo in a working, testable state.
Target for this build: **v0.1 MVP** (see SPEC §8).

## Repository layout
```
mortal-ai/
├── SPEC.md                 # the specification
├── PLAN.md                 # this file
├── README.md               # quickstart + the user flow
├── LICENSE                 # MIT
├── pyproject.toml          # pipx-installable; console_scripts: mortal
├── .gitignore              # ignores .mortal/
├── src/
│   └── mortal/
│       ├── __init__.py     # __version__
│       ├── cli.py          # arg dispatch + all commands
│       ├── clock.py        # state read/write, lifespan parse, remaining/dead
│       └── hooks.py        # settings.json wiring (init/uninstall)
├── examples/
│   └── demo.md             # a scripted walkthrough of the flow
└── tests/
    └── test_clock.py       # lifespan parsing, remaining, dead transitions
```
> Logic is small enough that `clock.py` is the heart; `cli.py` is a thin dispatcher.

## Phase 0 — Confirm hook contract  ✅ (in progress)
- Verify exact PreToolUse deny mechanism, UserPromptSubmit context injection,
  `$CLAUDE_PROJECT_DIR`, and settings.json schema. Pin field names before writing
  `hooks.py`.

## Phase 1 — Core clock (`clock.py`)
- `parse_lifespan("2h30m") -> seconds`.
- `Clock` model: load/save `clock.json`, resolve state path (SPEC §4).
- `remaining()`, `is_dead()`, `fmt_remaining()`.
- Ledger append helper.
- **Test:** `tests/test_clock.py` — parsing, remaining math, dead boundary.

## Phase 2 — CLI (`cli.py`)
- `start`, `status [--line]`, `check`, `banner`, `stop`, `--version`.
- Exit codes per SPEC §5 (`check` returns 2 when dead — the gate).
- No hooks yet; drive everything manually to prove the clock works.
- **Test:** `mortal start 5s; sleep 6; mortal check` → exit 2.

## Phase 3 — Hook wiring (`hooks.py` + `mortal init`)
- Idempotent merge into `.claude/settings.json`:
  PreToolUse→`mortal check`, UserPromptSubmit→`mortal banner`, statusLine.
- `mortal uninstall` cleanly removes only our entries.
- Never clobber existing user hooks (merge, dedupe by command).

## Phase 4 — Packaging & docs
- `pyproject.toml` (entry point `mortal = mortal.cli:main`), MIT `LICENSE`.
- `README.md`: install → init → start → work → death, with the terminal transcript.
  Credit whisperd + link.
- `.gitignore` (`.mortal/`, `__pycache__`, dist).

## Phase 5 — End-to-end verification
- `pipx install .` (or `pip install -e .`).
- Run the SPEC §6 flow in a throwaway project: init, start 10s, confirm banner text,
  confirm `check` flips to exit 2 at the boundary, confirm status shows ☠.
- Confirm `init` produced valid settings.json that Claude Code accepts.

## Phase 6 — Git + GitHub
- `git init`, initial commit.
- Create GitHub repo (`gh repo create`) — **only on explicit confirmation** (this
  publishes). Push `main`.

## Deferred to v0.2 (not this build)
- `--whisperd` socket mode + bundled daemon.
- Anchors, commitment ledger, `mortal report`.
