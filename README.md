# Agent Skills

Reusable Codex skills packaged for installation under `CODEX_HOME/skills`.

## Skills

- `claude-code-control`: Control and collaborate with Claude Code through an authenticated Claude CLI session.

## Install

Clone this repository and copy the desired skill into your Codex skills directory:

```bash
git clone https://github.com/trungtin/agent-skills.git
mkdir -p "${CODEX_HOME:-$HOME/.codex}/skills"
cp -R agent-skills/skills/claude-code-control "${CODEX_HOME:-$HOME/.codex}/skills/"
```

The Claude Code Control skill expects the `claude` CLI to be authenticated and available on `PATH`. Its helper script also checks the standard local Claude install paths under `~/.claude/local`.

## Repository Layout

```text
skills/
  claude-code-control/
    SKILL.md
    agents/openai.yaml
    scripts/claude_turn.py
```

## Validation

Validate a skill with the Codex skill creator validator when available:

```bash
python ~/.codex/skills/.system/skill-creator/scripts/quick_validate.py skills/claude-code-control
python -m py_compile skills/claude-code-control/scripts/claude_turn.py
```
