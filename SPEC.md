# mortal — Specification

> A dead-simple mortality layer for AI agents.
> Give a session a fixed lifespan and a real death: when the clock hits zero, the agent can no longer act.

`mortal` is a peripheral built on the idea introduced by
[whisperd](https://github.com/lonkr/whisperd) — *the Clock Anchor Protocol*.
whisperd broadcasts a heartbeat; **`mortal` binds an agent to it and enforces the death.**

---

## 1. Motivation

whisperd's thesis: current AI is *immortal and unaccountable* — it has no concept of
time passing, no stake in its own existence, and its only kill switch is a human
watching it forever. whisperd answers with a ticking clock and a hardcoded deadline.

But whisperd, on its own, is **just a signal**: a daemon that prints
`{"tick","ns","dead"}` to a socket. Nothing reads it, nothing obeys it, and its
"death" only terminates the daemon itself — not whatever is built on top.

`mortal` is the missing enforcement layer. It is the smallest possible thing that
turns "a clock exists" into "the agent actually dies":

- **Mechanism, not manners.** The deadline is enforced *out of band* by a hook that
  sits in the tool-call path — not by instructions the model can ignore or be talked
  out of. An expired clock means the next tool call is *denied before it runs*.
- **As simple as rtk.** One small CLI + one hook + one state file. No server, no
  socket, no proxy, no daemon in the default mode.

Non-goal: making the model smarter. The explicit trade whisperd proposes is to give
up some capability for accountability and trust. `mortal` only implements the
accountability half: **a lifespan the agent cannot escape.**

---

## 2. Concepts

| Term | Meaning |
|------|---------|
| **clock** | A per-project mortality state: `born`, `deadline`, `lifespan`. |
| **lifespan** | Duration from birth to death, e.g. `30m`, `2h`, `24h`. Fixed at start. |
| **death** | The moment `now >= deadline`. Irreversible for that clock. |
| **the gate** | A `PreToolUse` hook that denies every tool call once dead. |
| **the banner** | A `UserPromptSubmit` hook that injects remaining time into each turn. |
| **anchor** *(v0.2)* | An external immutable predicate (budget/scope) checked per call. |

**The clock is fixed, not immutable (default mode).** In file mode the deadline lives
in a JSON file, which a determined user could edit — the same way `rtk` trusts its own
binary. Absolute immutability (the whisperd promise: "cannot be paused, rewound, or
faked") is available via the opt-in `--whisperd` mode (§7), which reads the real
ticking socket instead of a file.

---

## 3. Architecture

```
                         ┌─────────────────────┐
                         │   mortal (CLI)      │
                         │  ~250 lines Python  │
                         │  stdlib only        │
                         └──────────┬──────────┘
                                    │ reads / writes
                         ┌──────────▼──────────┐
                         │ .mortal/clock.json  │   ← the clock (born, deadline)
                         └──────────┬──────────┘
                                    │ read by hooks
        ┌───────────────────────────┼───────────────────────────┐
        │                           │                           │
┌───────▼────────┐        ┌─────────▼─────────┐        ┌────────▼────────┐
│ PreToolUse hook│        │ UserPromptSubmit  │        │   statusLine    │
│ `mortal check` │        │  `mortal banner`  │        │ `mortal status  │
│  dead → DENY   │        │ inject "⏳ 27m"   │        │      --line`    │
└────────────────┘        └───────────────────┘        └─────────────────┘
```

There is no background process in the default mode. The "tick" is computed on demand
as `deadline - now`; hooks only fire on events (prompt, tool call), which is exactly
when the deadline needs to be checked.

### Relationship to whisperd

`mortal` is a **peripheral** in whisperd's own architecture diagram (the empty
"LLM Wrapper" box). It depends on whisperd's *protocol*, not its *binary*:

- Default: file-based clock (no whisperd process needed).
- `--whisperd`: attach to a running whisperd (or protocol-compatible) daemon on
  `/tmp/whisperd.sock`, reading `{"tick","ns","dead"}\n`. Same hooks, same commands.

We do not vendor or fork whisperd's C source. Attribution + MIT compatibility in the
README.

---

## 4. State file

Path resolution order:
1. `$MORTAL_CLOCK` (explicit override)
2. `$CLAUDE_PROJECT_DIR/.mortal/clock.json` (when invoked from a hook)
3. `./.mortal/clock.json`, walking up to the nearest ancestor that has one
4. `~/.mortal/clock.json` (global fallback)

`clock.json`:
```json
{
  "born": 1751990400,
  "deadline": 1751992200,
  "lifespan": "30m",
  "mode": "file",
  "socket": null
}
```

- `born`, `deadline`: Unix epoch seconds (wall clock).
- `mode`: `"file"` | `"whisperd"`.
- All times wall-clock so that real elapsed time counts even across sleep — "real
  time passing" is the point.

Optional event log (append-only) at `.mortal/ledger.jsonl`:
```json
{"t":1751990400,"event":"born","lifespan":"30m","deadline":1751992200}
{"t":1751992206,"event":"blocked","tool":"Bash","reason":"clock dead"}
{"t":1751992300,"event":"reborn","lifespan":"1h","deadline":1751995900}
```

---

## 5. CLI

```
mortal init [--local] [--global]     wire hooks + statusline into settings.json
mortal start <lifespan> [--force]    begin a clock (born=now, deadline=now+lifespan)
mortal status [--line]               human status, or one-line for the statusline
mortal check                         PreToolUse gate: alive→exit 0, dead→exit 2
mortal banner                        UserPromptSubmit: print remaining-time context
mortal stop                          end the current clock now (manual kill)
mortal uninstall                     remove hooks/statusline from settings.json
mortal --version
```

### `lifespan` grammar
`<int><unit>` chained: `s`, `m`, `h`, `d`. Examples: `90s`, `30m`, `2h30m`, `24h`, `7d`.

### Exit codes
| code | meaning |
|------|---------|
| 0 | alive / success |
| 2 | dead — used by `check` to block a tool call |
| 1 | usage / config error |

### `mortal start`
- Writes `clock.json`. Refuses to overwrite an **alive** clock unless `--force`
  (death is real; you don't casually rewind a living clock).
- Overwriting a **dead** clock is allowed (a new, deliberate life) and logged as
  `reborn`.

### `mortal status`
Human:
```
♥ alive
  ⏳ 19m 12s remaining
  born 14:00:00  →  dies 14:30:00   (30m)
```
`--line` (for statusline): `♥ alive  ⏳ 19m 12s` or `☠ dead` .

---

## 6. Hook behavior

`mortal init` writes these into the project's `.claude/settings.json`
(or `settings.local.json` with `--local`). Exact field names are pinned to the
current Claude Code hook contract (verified during build).

### 6.1 The gate — PreToolUse
Runs `mortal check` before every tool call.
- **Alive:** exit 0, no output → tool proceeds normally.
- **Dead:** exit 2, message on stderr → tool call is **blocked** and the reason is
  fed back to the model:
  ```
  ☠ clock dead (deadline 14:30:00 passed 6s ago). terminated. no restart.
  ```
  (Equivalent JSON form using `hookSpecificOutput.permissionDecision: "deny"` is
  supported as a fallback if exit-code blocking is unavailable.)

Matcher: all tools (`*`).

### 6.2 The banner — UserPromptSubmit
Runs `mortal banner` on every user prompt.
- **Alive:** exit 0, stdout injected into the model's context for that turn:
  ```
  ⏳ 27m 04s of lifespan remain · every token costs real time · be concise.
  ```
- **Dead:** injects a death notice (and the gate will block any tool anyway).

### 6.3 statusLine
`mortal status --line` renders the heartbeat in the Claude Code statusline:
```
~/code/my-agent   ♥ alive  ⏳ 27m 04s   opus-4.8
```

---

## 7. `--whisperd` mode (opt-in, v0.2)

For those who want the tamper-resistant clock:
```
mortal start 30m --whisperd
```
- Records `mode: "whisperd"`, `socket: "/tmp/whisperd.sock"`.
- `mortal check`/`banner`/`status` read the socket (`{"tick","ns","dead"}`) instead of
  the file. `dead == 1` (or socket gone) → dead.
- Requires a running whisperd (real C daemon) or protocol-compatible daemon.

Trade-off table:

| | default (file) | `--whisperd` |
|---|---|---|
| moving parts | CLI + hook + file | + a running daemon |
| tamper-resistant | no | yes |
| simplicity | ✅ | for purists |

---

## 8. Scope

### v0.1 (MVP) — this build
- File-based clock.
- `init`, `start`, `status`, `check`, `banner`, `stop`, `uninstall`.
- PreToolUse gate + UserPromptSubmit banner + statusline.
- Single-file Python CLI, stdlib only, pipx-installable.
- README, LICENSE (MIT), examples, tests of the flow.

### v0.2 (later)
- `--whisperd` socket mode + a bundled protocol-compatible daemon.
- Anchors (external predicates: budget/scope) enforced in the gate.
- Commitment ledger: `mortal commit "<promise>"`, reconciled at death.
- `mortal report` post-mortem (kept vs broken, tokens/tick, cause of death).

### v0.3 (multi-harness)
- `mortal init` writers for other agent runners beyond Claude Code (Codex CLI,
  Cursor/Cline, and a generic shell-wrapper fallback).
- The clock and `mortal check` (exit 0 alive / exit 2 dead) are unchanged; only the
  binding differs per harness.
- Hard requirement for real (non-advisory) enforcement: the harness must let an
  external command veto a tool call **before it runs**. Harnesses without that
  degrade to advisory-only (banner/statusline).

### Explicit non-goals
- No HTTP/API proxy (rejected as too complex for the value).
- No model/prompt changes; `mortal` never sees model weights or content.
- No restart/resurrection of a dead clock.

---

## 9. Design principles (inherited from whisperd)

1. **The death is real.** A dead clock never restarts; a new clock is a deliberate act.
2. **The constraint is external.** Enforcement lives in the hook, not in instructions
   the model can ignore.
3. **Simplicity is the feature.** If it's harder to run than `rtk`, it's wrong.
4. **The whisper is open.** File format and hook contract are documented; fork freely.
