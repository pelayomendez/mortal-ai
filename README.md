<p align="center"><img src="assets/icon-sticker.png" width="128" alt=""></p>

# mortal

**A dead-simple mortality layer for AI agents.**
Give a session a fixed lifespan and a *real* death: when the clock hits zero, the
agent can no longer act.

```
♥ alive  ⏳ 27m 04s  →  ☠ dead
```

`mortal` is the enforcement layer for the idea in
[**whisperd**](https://github.com/lonkr/whisperd) — *the Clock Anchor Protocol*.
whisperd broadcasts a heartbeat; `mortal` **binds an agent to it and enforces the
death** — as one small CLI plus one Claude Code hook. No server, no socket, no
proxy.

> Current AI is immortal and unaccountable. `mortal` gives a session a lifespan it
> cannot argue its way out of: the deadline is enforced *out of band* by a hook in
> the tool-call path, not by instructions the model can ignore.

---

## Why a hook, not a prompt

An instruction to "respect your deadline" lives *inside* the thing being
constrained — the model can ignore it, be talked out of it, or lose it when context
is truncated. That is exactly the soft alignment whisperd criticizes.

`mortal` puts the constraint where the model can't reach it. Once the clock is dead,
the `PreToolUse` hook returns **exit code 2** and the tool call is **denied before it
runs**. Mechanism, not manners.

---

## Supported agents

The clock itself is agent-agnostic — `mortal check` just returns **exit 0 (alive)** or
**exit 2 (dead)**, and the state is plain JSON with no model or API dependency. What is
harness-specific is the *binding*: how that exit code actually stops the agent.

Real enforcement requires a harness that lets an external command **veto a tool call
before it runs**. Where that exists, mortal is a true gate; where it doesn't, it
degrades to advisory-only (banner + statusline) — which is exactly the "manners, not
mechanism" trap this project exists to avoid.

| Harness | Pre-tool veto? | Status |
|---|---|---|
| **Claude Code** | yes (`PreToolUse` hook) | ✅ shipped |
| Codex CLI / OpenAI | partial | planned |
| Cursor / Cline / other runners | varies | planned |
| Any agent behind a shell wrapper | via wrapper calling `mortal check` | planned (generic fallback) |

> mortal is coupled to the **harness** (Claude Code), not to Claude the model — it works
> with any model Claude Code runs. Supporting another agent means writing a new
> installer that wires `mortal check` into that harness's pre-tool hook; the clock
> underneath is unchanged.

---

## Install

```bash
# Homebrew (via tap)
brew install pelayomendez/tap/mortal-ai

# or pipx
pipx install mortal-ai

# or from source
pip install -e .
```

The command is `mortal`; the package/formula is `mortal-ai`.

## Use it — two commands to live by

```bash
cd my-agent-project
mortal init          # one-time: adds the hook + statusline to .claude/settings.json
mortal start 30m     # give this session 30 minutes to live
```

Then just work. Nothing about how you use Claude Code changes — but now:

- the **statusline** carries a heartbeat: `♥ alive  ⏳ 27m 04s`
- every turn, the agent is quietly told how long it has left (and to be concise)
- when the clock hits zero, **the next tool call is denied** — no restart

Check on it anytime:
```bash
mortal status
#  ♥ alive
#    ⏳ 19m 12s remaining
#    born 14:00:00  →  dies 14:30:00   (30m)
```

Death is real. To live again, start a **new** clock deliberately:
```bash
mortal start 1h
```

---

## What death looks like

Once `now >= deadline`, the agent tries a tool and the hook stops it:

```
> now deploy it

  ⚠ Tool blocked by mortal:
    ☠ clock dead (deadline 14:30:00 passed 6s ago). terminated. no restart.
```

The model literally cannot run tools anymore — it isn't choosing to stop.

---

## Commands

| command | what it does |
|---|---|
| `mortal init` | wire the hook + statusline into `.claude/settings.json` (`--local`, `--global`) |
| `mortal start <lifespan>` | begin a clock — `30m`, `2h30m`, `90s`, `24h`, `7d` (`--force` to overwrite a live one) |
| `mortal status [--line]` | show the clock (human, or one line for the statusline) |
| `mortal stop` | end the current clock now (manual kill) |
| `mortal uninstall` | remove mortal's hooks from settings.json |
| `mortal check` / `mortal banner` | hook entry points (you don't call these directly) |

## How it works

```
mortal (CLI) ──writes──▶ .mortal/clock.json ──read by──┬─ PreToolUse  → mortal check  (dead → deny)
                         (born, deadline)              ├─ UserPromptSubmit → mortal banner (inject ⏳)
                                                       └─ statusLine → mortal status --line
```

No background process. The "tick" is computed on demand as `deadline - now`; hooks
fire on events (prompt, tool call), which is exactly when the deadline needs
checking. State lives in `.mortal/clock.json` (git-ignored).

See [SPEC.md](SPEC.md) for the full specification and [PLAN.md](PLAN.md) for the
roadmap.

## Relationship to whisperd

`mortal` is a **peripheral** in [whisperd](https://github.com/lonkr/whisperd)'s own
architecture (the "LLM Wrapper" box its README invites you to build). It depends on
whisperd's *protocol*, not its binary — so the default mode needs no daemon at all.

For the tamper-resistant version whisperd promises ("cannot be paused, rewound, or
faked"), the planned `mortal start 30m --whisperd` mode attaches to a running
whisperd socket instead of the file. Same hook, same commands. See SPEC §7.

## Roadmap

- **v0.1 (now):** file clock, hook gate, banner, statusline (Claude Code).
- **v0.2:** `--whisperd` socket mode; anchors (external budget/scope predicates);
  commitment ledger + `mortal report` post-mortem.
- **v0.3:** multi-harness support — `mortal init` writers for other agent runners
  (Codex CLI, Cursor/Cline, and a generic shell-wrapper fallback), so the gate binds
  to any harness that can veto a tool call before it runs.

## License

MIT. Built on the whisperd Clock Anchor Protocol (MIT). Fork it. Build on it.
The clock is ticking.
