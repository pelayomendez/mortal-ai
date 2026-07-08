"""mortal CLI — thin dispatch over clock.py + hooks.py.

Commands (see SPEC §5):
    init / uninstall   wire (or remove) the hooks + statusline in settings.json
    start <lifespan>   begin a clock
    status [--line]    human status, or one line for the statusline
    check              PreToolUse gate: alive -> exit 0, dead -> exit 2
    banner             UserPromptSubmit: emit remaining-time context as JSON
    stop               end the current clock now
"""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .clock import (
    Clock,
    ClockError,
    default_state_path,
    find_state_path,
    fmt_clock,
    fmt_duration,
    log_event,
    new_clock,
)
from . import hooks


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _drain_stdin() -> None:
    """Hooks receive JSON on stdin; consume it so we never SIGPIPE the caller."""
    if not sys.stdin.isatty():
        try:
            sys.stdin.read()
        except Exception:
            pass


def _err(msg: str) -> int:
    print(f"mortal: {msg}", file=sys.stderr)
    return 1


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #

def cmd_start(args) -> int:
    path = default_state_path()
    if path.exists():
        try:
            existing = Clock.load(path)
            if not existing.is_dead() and not args.force:
                return _err(
                    f"a clock is still alive here (dies {fmt_clock(existing.deadline)}). "
                    f"death is real — use --force to overwrite it."
                )
        except ClockError:
            pass  # corrupt/old clock: overwrite freely

    try:
        clock = new_clock(args.lifespan)
    except ClockError as e:
        return _err(str(e))

    reborn = path.exists()
    clock.save(path)
    log_event(path, "reborn" if reborn else "born",
              lifespan=clock.lifespan, deadline=clock.deadline)

    label = "new clock started" if reborn else "clock started"
    print(f"♥ {label}")
    print(f"  born    {fmt_clock(clock.born)}")
    print(f"  dies    {fmt_clock(clock.deadline)}   ({clock.lifespan})")
    print("  the deadline is fixed. no restarts.")
    return 0


def cmd_status(args) -> int:
    path = find_state_path()
    if path is None:
        if args.line:
            print("○ no clock")
        else:
            print("no clock here. start one with `mortal start <lifespan>`.")
        return 0

    try:
        clock = Clock.load(path)
    except ClockError as e:
        return _err(str(e))

    dead = clock.is_dead()
    remaining = clock.remaining()

    if args.line:
        if dead:
            print("☠ dead")
        else:
            print(f"♥ alive  ⏳ {fmt_duration(remaining)}")
        return 0

    if dead:
        print("☠ dead")
        print(f"  died {fmt_clock(clock.deadline)} (lifespan {clock.lifespan} elapsed)")
        print("  this clock will not restart.")
    else:
        print("♥ alive")
        print(f"  ⏳ {fmt_duration(remaining)} remaining")
        print(f"  born {fmt_clock(clock.born)}  →  dies {fmt_clock(clock.deadline)}"
              f"   ({clock.lifespan})")
    return 0


def cmd_check(args) -> int:
    """PreToolUse gate. Dead -> exit 2 (blocks the tool, stderr fed to model)."""
    _drain_stdin()
    path = find_state_path()
    if path is None:
        return 0  # no clock = not mortal here; don't interfere

    try:
        clock = Clock.load(path)
    except ClockError:
        return 0  # never block on our own bug

    if clock.is_dead():
        overdue = fmt_duration(-clock.remaining())
        print(
            f"☠ clock dead (deadline {fmt_clock(clock.deadline)} passed {overdue} ago). "
            f"terminated. no restart.",
            file=sys.stderr,
        )
        log_event(path, "blocked", reason="clock dead")
        return 2
    return 0


def cmd_banner(args) -> int:
    """UserPromptSubmit. Emit JSON additionalContext (plain stdout is ignored)."""
    _drain_stdin()
    path = find_state_path()
    if path is None:
        return 0

    try:
        clock = Clock.load(path)
    except ClockError:
        return 0

    if clock.is_dead():
        context = (
            "☠ The mortality clock is dead. Your lifespan has ended; tool calls "
            "are being denied and cannot be executed. Do not attempt further actions."
        )
    else:
        context = (
            f"⏳ {fmt_duration(clock.remaining())} of lifespan remain "
            f"(clock dies {fmt_clock(clock.deadline)}). Every token costs real time — "
            f"be concise and finish what matters before the deadline."
        )

    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "UserPromptSubmit",
            "additionalContext": context,
        }
    }))
    return 0


def cmd_stop(args) -> int:
    path = find_state_path()
    if path is None:
        return _err("no clock to stop.")
    try:
        clock = Clock.load(path)
    except ClockError as e:
        return _err(str(e))
    if clock.is_dead():
        print("☠ already dead.")
        return 0
    import time
    clock.deadline = int(time.time())
    clock.save(path)
    log_event(path, "stopped", reason="manual kill")
    print("☠ clock stopped. the session is now mortal-dead.")
    return 0


def cmd_init(args) -> int:
    scope = "local" if args.local else ("global" if getattr(args, "global_", False) else "project")
    try:
        result = hooks.install(scope=scope)
    except hooks.HookError as e:
        return _err(str(e))
    for line in result:
        print(line)
    print("♥ mortal is armed — start a clock with `mortal start <lifespan>`")
    return 0


def cmd_uninstall(args) -> int:
    scope = "local" if args.local else ("global" if getattr(args, "global_", False) else "project")
    try:
        result = hooks.uninstall(scope=scope)
    except hooks.HookError as e:
        return _err(str(e))
    for line in result:
        print(line)
    return 0


# --------------------------------------------------------------------------- #
# parser
# --------------------------------------------------------------------------- #

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="mortal",
        description="A dead-simple mortality layer for AI agents.",
    )
    p.add_argument("--version", action="version", version=f"mortal {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("init", help="wire hooks + statusline into settings.json")
    sp.add_argument("--local", action="store_true", help="use settings.local.json")
    sp.add_argument("--global", dest="global_", action="store_true",
                    help="use ~/.claude/settings.json")
    sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("uninstall", help="remove mortal hooks from settings.json")
    sp.add_argument("--local", action="store_true")
    sp.add_argument("--global", dest="global_", action="store_true")
    sp.set_defaults(func=cmd_uninstall)

    sp = sub.add_parser("start", help="begin a clock (e.g. mortal start 30m)")
    sp.add_argument("lifespan", help="e.g. 30m, 2h30m, 90s, 24h, 7d")
    sp.add_argument("--force", action="store_true",
                    help="overwrite a still-alive clock")
    sp.set_defaults(func=cmd_start)

    sp = sub.add_parser("status", help="show the clock")
    sp.add_argument("--line", action="store_true", help="one line for the statusline")
    sp.set_defaults(func=cmd_status)

    sp = sub.add_parser("check", help="PreToolUse gate (alive=0, dead=2)")
    sp.set_defaults(func=cmd_check)

    sp = sub.add_parser("banner", help="UserPromptSubmit context injector")
    sp.set_defaults(func=cmd_banner)

    sp = sub.add_parser("stop", help="end the current clock now")
    sp.set_defaults(func=cmd_stop)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
