---
name: claude-code-control
description: Control and collaborate with Claude Code from Codex or another agent using the authenticated Claude CLI. Use when the user wants to call Claude Code, run `claude -p`, continue or resume Claude Code multi-turn sessions, manage Claude session IDs, ask Claude to inspect code, or compare Claude Code CLI vs Agent SDK workflows.
---

# Claude Code Control

Use the authenticated Claude Code CLI as a peer coding agent.

## Locate Claude

Prefer `claude` on `PATH`. If missing, try:

```bash
~/.claude/local/claude
~/.claude/local/node_modules/.bin/claude
```

Validate first:

```bash
claude --version
claude auth status --text
```

## One-Off Turn

Use print mode for single-shot tasks:

```bash
claude -p --output-format json "Summarize this project"
```

When Claude may run for a while or edit files, prefer realtime JSONL streaming:

```bash
claude -p --verbose --output-format stream-json --include-partial-messages "Implement the requested change"
```

This keeps progress visible while the process runs. In another shell, inspect edits as they appear:

```bash
git diff --stat
git diff
```

For safer, predictable automation:

```bash
claude -p --output-format json --tools "" --max-turns 1 "Answer briefly: ..."
```

The JSON result includes:

- `result`: Claude's final text
- `session_id`: persisted conversation ID
- `usage`, `modelUsage`: cost/usage metadata
- `subtype`: success/error status

## Multi-Turn CLI Sessions

`claude -p` can participate in multi-turn conversations by resuming persisted sessions.

Start and capture the session:

```bash
session_id=$(claude -p --output-format json "First task" | jq -r '.session_id')
```

Send follow-up to the same conversation:

```bash
claude -p --output-format json --resume "$session_id" "Follow-up task"
```

Continue the most recent conversation for the current directory:

```bash
claude -p --output-format json --continue "Next prompt"
```

Use `--resume <session_id-or-name>` when multiple Claude conversations may exist. Use `--continue` only when "most recent in this cwd" is definitely intended.

To create a known session ID from the first turn:

```bash
claude -p --output-format json --session-id "550e8400-e29b-41d4-a716-446655440000" "First task"
claude -p --output-format json --resume "550e8400-e29b-41d4-a716-446655440000" "Follow-up"
```

To branch without changing the original session:

```bash
claude -p --output-format json --resume "$session_id" --fork-session "Try a different approach"
```

## Helper Script

This skill includes a small wrapper that locates Claude and returns JSON by default:

```bash
python "${CODEX_HOME:-$HOME/.codex}/skills/claude-code-control/scripts/claude_turn.py" --prompt "First task"
python "${CODEX_HOME:-$HOME/.codex}/skills/claude-code-control/scripts/claude_turn.py" --resume "$session_id" --prompt "Follow-up"
```

Stream compact live output for slow/code-editing turns:

```bash
python "${CODEX_HOME:-$HOME/.codex}/skills/claude-code-control/scripts/claude_turn.py" --stream --include-partial-messages --prompt "Implement the requested change"
```

In stream mode the wrapper runs Claude's `stream-json`, but prints compact readable progress instead of raw JSONL:

```text
[init] session=... model=... cwd=...
[status] requesting
[thinking] ...
[tool] Glob id=...
[tool] Grep id=...
[tool] Read id=...
[input:Glob] pattern=workspace/*.txt
[input:Grep] path=workspace/example.txt pattern=needle
[input:Read] file_path=workspace/example.txt
[tool_result] file=workspace/example.txt lines=4
[text] final answer text streams here
[stop] end_turn
[result] success turns=1 duration_ms=... cost_usd=... session=...
```

The wrapper adds Claude's required `--verbose` flag automatically. It buffers partial tool-input JSON per content block, so parallel tool calls show one readable `[input:<Tool>]` line per tool. Use the process exit code for success/failure, and inspect the worktree while it runs with `git diff`, `git status`, or targeted file reads. Use `--debug-jsonl` only when the raw Claude event stream is needed.

Useful flags:

- `--cwd PATH`
- `--session-id UUID`
- `--continue-latest`
- `--max-turns N`
- `--max-budget-usd USD`
- `--model MODEL`
- `--fallback-model MODEL`
- `--effort low|medium|high|xhigh|max`
- `--agent NAME`
- `--agents JSON`
- `--name NAME`
- `--tools "Read,Grep"`
- `--allowed-tools "Read,Grep"`
- `--disallowed-tools "Bash(rm *)"`
- `--permission-mode default|acceptEdits|auto|dontAsk|bypassPermissions|plan`
- `--add-dir PATH`
- `--system-prompt TEXT`
- `--system-prompt-file PATH`
- `--append-system-prompt TEXT`
- `--append-system-prompt-file PATH`
- `--settings PATH_OR_JSON`
- `--setting-sources user,project,local`
- `--mcp-config PATH_OR_JSON`
- `--strict-mcp-config`
- `--plugin-dir PATH`
- `--plugin-url URL`
- `--file file_id:relative_path`
- `--json-schema JSON`
- `--no-session-persistence`
- `--exclude-dynamic-system-prompt-sections`
- `--brief`
- `--debug-file PATH`
- `--stream`
- `--debug-jsonl`
- `--include-partial-messages`
- `--include-hook-events`

## Built-In Tool Coverage

Claude Code built-in tools include:

- Agent/subagent: `Agent`
- User interaction/planning: `AskUserQuestion`, `EnterPlanMode`, `ExitPlanMode`
- Shell/monitoring: `Bash`, `PowerShell`, `Monitor`
- Files/search/code intelligence: `Read`, `Write`, `Edit`, `NotebookEdit`, `Glob`, `Grep`, `LSP`
- Web: `WebSearch`, `WebFetch`
- MCP: `ListMcpResourcesTool`, `ReadMcpResourceTool`, `WaitForMcpServers`, `ToolSearch`
- Tasks/checklists/scheduling: `TaskCreate`, `TaskGet`, `TaskList`, `TaskUpdate`, `TaskOutput`, `TaskStop`, `TodoWrite`, `CronCreate`, `CronDelete`, `CronList`, `ScheduleWakeup`
- Worktrees: `EnterWorktree`, `ExitWorktree`
- Remote/team/cloud gated: `RemoteTrigger`, `PushNotification`, `ShareOnboardingGuide`, `TeamCreate`, `TeamDelete`, `SendMessage`
- Skills: `Skill`

Safe wrapper smoke-tested:

- `Read`, `Glob`, `Grep`, `Bash`
- `WebSearch`, `WebFetch`
- `Write`, `Edit` on disposable files
- `TaskCreate`, `TaskList`, `TaskUpdate`
- `Agent(Explore)`

Not smoke-tested by default because they are interactive, stateful, platform-gated, or potentially disruptive: `AskUserQuestion`, plan-mode exits, worktree switching, cron/scheduling, monitor/background tasks, notifications, remote routines, team tools, MCP resource tools without a configured MCP target, LSP without an active language plugin, PowerShell on macOS unless explicitly enabled, notebook editing unless a disposable notebook is provided, and cloud/share features.

## When To Use Agent SDK Instead

For app-like multi-turn control, prefer the Claude Agent SDK rather than repeated CLI processes.

Use SDK streaming input when you need:

- one long-lived process
- queued user messages
- interruptions
- image attachments
- hooks
- permission/user-input callbacks
- native message objects

Use CLI `-p --resume` when you need:

- simple shell automation
- CI scripts
- one follow-up at a time
- no custom app event loop

SDK session rule of thumb:

- Python: use `ClaudeSDKClient`; each `client.query()` continues the same session.
- TypeScript: use `query(..., options: { continue: true })` for most-recent session, or pass `resume` for a specific session.

## Safety Defaults

- Avoid `--dangerously-skip-permissions` unless the workspace is disposable.
- Prefer scoped `--allowedTools` rules for file/code work.
- Use `--tools ""` for pure Q&A.
- Remember sessions are local to `~/.claude/projects/...`; resuming on another host requires moving transcript files or passing prior results as fresh context.
