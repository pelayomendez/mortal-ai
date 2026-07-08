"""Wire (and remove) the mortal hooks + statusline in Claude Code settings.json.

Idempotent and non-destructive: we merge into whatever hooks the user already
has and identify our own entries by the command they run, so uninstall removes
only ours. Field names follow the current Claude Code hook contract.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

HOOK_TIMEOUT = 10  # seconds; the check is a cheap file read


class HookError(Exception):
    """User-facing settings-wiring error."""


def _mortal_cmd() -> str:
    """Absolute invocation of this CLI, robust to the hook's PATH."""
    found = shutil.which("mortal")
    if found:
        return found
    # Fallback: run the module with the interpreter mortal is installed under.
    return f'"{sys.executable}" -m mortal'


def _settings_path(scope: str) -> Path:
    if scope == "global":
        return Path.home() / ".claude" / "settings.json"
    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())
    name = "settings.local.json" if scope == "local" else "settings.json"
    return root / ".claude" / name


def _load(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        raise HookError(f"{path} is not valid JSON: {e}")


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def _is_ours(command: str, verb: str) -> bool:
    return "mortal" in command and command.rstrip().endswith(verb)


def _strip_ours(groups: list, verb: str) -> list:
    """Drop hook groups that only run our command; trim mixed groups."""
    cleaned = []
    for group in groups:
        handlers = [h for h in group.get("hooks", [])
                    if not (h.get("type") == "command"
                            and _is_ours(h.get("command", ""), verb))]
        if handlers:
            cleaned.append({**group, "hooks": handlers})
    return cleaned


# --------------------------------------------------------------------------- #
# public API
# --------------------------------------------------------------------------- #

def install(scope: str = "project") -> list[str]:
    path = _settings_path(scope)
    data = _load(path)
    cmd = _mortal_cmd()
    out = []

    hooks = data.setdefault("hooks", {})

    # PreToolUse gate — matches all tools (matcher "")
    pre = _strip_ours(hooks.get("PreToolUse", []), "check")
    pre.append({
        "matcher": "",
        "hooks": [{"type": "command", "command": f"{cmd} check",
                   "timeout": HOOK_TIMEOUT}],
    })
    hooks["PreToolUse"] = pre
    out.append("✔ added PreToolUse gate (mortal check)")

    # UserPromptSubmit banner — no matcher for this event
    ups = _strip_ours(hooks.get("UserPromptSubmit", []), "banner")
    ups.append({
        "hooks": [{"type": "command", "command": f"{cmd} banner",
                   "timeout": HOOK_TIMEOUT}],
    })
    hooks["UserPromptSubmit"] = ups
    out.append("✔ added UserPromptSubmit banner (mortal banner)")

    # statusLine — a single object; don't clobber a user's existing one
    status_cmd = f"{cmd} status --line"
    existing = data.get("statusLine")
    if not existing:
        data["statusLine"] = {"type": "command", "command": status_cmd}
        out.append("✔ added statusline heartbeat")
    elif isinstance(existing, dict) and _is_ours(existing.get("command", ""), "--line"):
        out.append("• statusline already set")
    else:
        out.append(f"• kept your existing statusline — to show the heartbeat, add: "
                   f"{status_cmd}")

    _save(path, data)
    out.append(f"→ wrote {path}")
    return out


def uninstall(scope: str = "project") -> list[str]:
    path = _settings_path(scope)
    if not path.exists():
        return [f"nothing to remove ({path} does not exist)"]
    data = _load(path)
    out = []

    hooks = data.get("hooks", {})
    if "PreToolUse" in hooks:
        hooks["PreToolUse"] = _strip_ours(hooks["PreToolUse"], "check")
        if not hooks["PreToolUse"]:
            del hooks["PreToolUse"]
    if "UserPromptSubmit" in hooks:
        hooks["UserPromptSubmit"] = _strip_ours(hooks["UserPromptSubmit"], "banner")
        if not hooks["UserPromptSubmit"]:
            del hooks["UserPromptSubmit"]
    if hooks == {}:
        data.pop("hooks", None)

    sl = data.get("statusLine")
    if isinstance(sl, dict) and _is_ours(sl.get("command", ""), "--line"):
        del data["statusLine"]

    _save(path, data)
    out.append(f"✔ removed mortal hooks from {path}")
    return out
