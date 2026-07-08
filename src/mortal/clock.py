"""The clock: lifespan parsing, state file, and the is-it-dead question.

There is no daemon in the default (file) mode. The clock is just a deadline
stored in JSON; "dead" is computed on demand as ``now >= deadline``. Hooks fire
on events (prompt, tool call), which is exactly when the deadline needs checking.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, asdict
from pathlib import Path

STATE_DIRNAME = ".mortal"
STATE_FILENAME = "clock.json"
LEDGER_FILENAME = "ledger.jsonl"

_UNITS = {"s": 1, "m": 60, "h": 3600, "d": 86400}
_LIFESPAN_RE = re.compile(r"(\d+)\s*([smhd])", re.IGNORECASE)


class ClockError(Exception):
    """User-facing clock error (bad lifespan, no clock, etc.)."""


# --------------------------------------------------------------------------- #
# lifespan parsing / formatting
# --------------------------------------------------------------------------- #

def parse_lifespan(text: str) -> int:
    """Parse '30m', '2h30m', '90s', '24h', '7d' into seconds."""
    text = text.strip()
    if not text:
        raise ClockError("empty lifespan")
    matches = _LIFESPAN_RE.findall(text)
    # Reject stray characters so '30x' or 'hello' don't silently become 0.
    if not matches or _LIFESPAN_RE.sub("", text).strip():
        raise ClockError(
            f"invalid lifespan {text!r} — use forms like 30m, 2h30m, 90s, 24h, 7d"
        )
    total = sum(int(n) * _UNITS[u.lower()] for n, u in matches)
    if total <= 0:
        raise ClockError(f"lifespan must be positive, got {text!r}")
    return total


def fmt_duration(seconds: float) -> str:
    """Human duration: 3725 -> '1h 2m 5s', trimming leading zero units."""
    seconds = int(round(seconds))
    sign = "-" if seconds < 0 else ""
    seconds = abs(seconds)
    d, seconds = divmod(seconds, 86400)
    h, seconds = divmod(seconds, 3600)
    m, s = divmod(seconds, 60)
    parts = []
    if d:
        parts.append(f"{d}d")
    if h or parts:
        parts.append(f"{h}h")
    if m or parts:
        parts.append(f"{m}m")
    parts.append(f"{s}s")
    return sign + " ".join(parts)


def fmt_clock(epoch: float) -> str:
    """Local wall-clock HH:MM:SS for a Unix timestamp."""
    return time.strftime("%H:%M:%S", time.localtime(epoch))


# --------------------------------------------------------------------------- #
# state path resolution (SPEC §4)
# --------------------------------------------------------------------------- #

def _project_root() -> Path:
    """Where a new clock is born: env override, hook project dir, or cwd."""
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return Path(env)
    return Path.cwd()


def default_state_path() -> Path:
    """Location `mortal start` writes to."""
    override = os.environ.get("MORTAL_CLOCK")
    if override:
        return Path(override)
    return _project_root() / STATE_DIRNAME / STATE_FILENAME


def find_state_path() -> Path | None:
    """Location the hooks/status read from — nearest existing clock."""
    override = os.environ.get("MORTAL_CLOCK")
    if override:
        p = Path(override)
        return p if p.exists() else None

    candidates = []
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        candidates.append(Path(env) / STATE_DIRNAME / STATE_FILENAME)

    here = Path.cwd()
    for parent in [here, *here.parents]:
        candidates.append(parent / STATE_DIRNAME / STATE_FILENAME)

    candidates.append(Path.home() / STATE_DIRNAME / STATE_FILENAME)

    for c in candidates:
        if c.exists():
            return c
    return None


# --------------------------------------------------------------------------- #
# the clock
# --------------------------------------------------------------------------- #

@dataclass
class Clock:
    born: int
    deadline: int
    lifespan: str
    mode: str = "file"
    socket: str | None = None

    # -- derived ----------------------------------------------------------- #
    def remaining(self, now: float | None = None) -> float:
        now = time.time() if now is None else now
        return self.deadline - now

    def is_dead(self, now: float | None = None) -> bool:
        return self.remaining(now) <= 0

    def elapsed(self, now: float | None = None) -> float:
        now = time.time() if now is None else now
        return now - self.born

    # -- persistence ------------------------------------------------------- #
    @classmethod
    def load(cls, path: Path) -> "Clock":
        try:
            data = json.loads(path.read_text())
        except FileNotFoundError:
            raise ClockError(f"no clock at {path}")
        except json.JSONDecodeError as e:
            raise ClockError(f"corrupt clock at {path}: {e}")
        try:
            return cls(
                born=int(data["born"]),
                deadline=int(data["deadline"]),
                lifespan=str(data["lifespan"]),
                mode=str(data.get("mode", "file")),
                socket=data.get("socket"),
            )
        except (KeyError, ValueError, TypeError) as e:
            raise ClockError(f"invalid clock at {path}: {e}")

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2) + "\n")


def new_clock(lifespan: str, now: float | None = None,
              mode: str = "file", socket: str | None = None) -> Clock:
    now = int(time.time() if now is None else now)
    seconds = parse_lifespan(lifespan)
    return Clock(born=now, deadline=now + seconds, lifespan=lifespan,
                 mode=mode, socket=socket)


# --------------------------------------------------------------------------- #
# ledger (append-only accountability log)
# --------------------------------------------------------------------------- #

def ledger_path(state_path: Path) -> Path:
    return state_path.parent / LEDGER_FILENAME


def log_event(state_path: Path, event: str, **fields) -> None:
    """Best-effort append to the ledger; never raise into a hook."""
    try:
        entry = {"t": int(time.time()), "event": event, **fields}
        p = ledger_path(state_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as f:
            f.write(json.dumps(entry) + "\n")
    except OSError:
        pass
