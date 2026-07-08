# Demo — the whole flow in a throwaway project

A copy-paste walkthrough you can run in ~20 seconds using a short lifespan.

```bash
# 1. a scratch project
mkdir /tmp/mortal-demo && cd /tmp/mortal-demo

# 2. arm the hooks (writes .claude/settings.json)
mortal init

# 3. a 10-second life
mortal start 10s
mortal status
#  ♥ alive
#    ⏳ 10s remaining
#    born ...  →  dies ...

# 4. while alive, the gate lets tools through
mortal check ; echo "exit: $?"      # exit: 0

# 5. what the agent is told each turn
echo '{}' | mortal banner
#  {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit",
#   "additionalContext": "⏳ 9s of lifespan remain ... be concise ..."}}

# 6. wait for death
sleep 11

# 7. now the gate blocks — this is what denies every tool call
mortal check ; echo "exit: $?"      # ☠ clock dead ...   exit: 2
mortal status
#  ☠ dead

# 8. death is real; a new life is deliberate
mortal start 1h
```

Inside Claude Code, step 7 is what the agent hits: once dead, `mortal check`
returns exit 2 and the tool call is denied before it runs.
