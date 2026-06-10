---
name: process-session-optimizer
description: Review Codex session traces plus local repo guidance and available agent skills, then propose token-saving command amendments, repo AGENTS.md additions, and better human prompts for future runs.
---

# Process Session Optimizer

## Purpose

Turn a Codex session trace into operational instructions that reduce token use and elapsed time without losing correctness. Include repo-local guidance and available skills so suggestions fit the environment the agent actually ran in.

Do not edit project files as part of this skill. Produce suggested instructions only, unless the user separately asks for file edits.

## Workflow

1. Locate the session JSONL.
2. Read latest activity first with bounded `jq`, `rg`, `tail`, and `sed` queries.
3. Review relevant local context: repo `AGENTS.md` and available agent skills.
4. Quantify token/time/tool usage and identify waste patterns.
5. Suggest specific command amendments, repo `AGENTS.md` additions, and next-time human prompt changes.
6. Add brief evidence for each high-impact recommendation.

## Locate Session

Prefer exact, bounded lookup by session id:

```bash
rg -n "<session-id>" ~/.codex/session_index.jsonl ~/.codex/sessions 2>/dev/null
find ~/.codex/sessions -type f -name '*<session-id>*.jsonl' 2>/dev/null
```

If search output is huge, stop and narrow to the date folder shown in `session_index.jsonl` or the session filename. Do not dump full session metadata or base instructions.

## Review Local Context

Before producing recommendations, inspect the repo context the session ran under.

Repo guidance:

```bash
pwd
find .. -name AGENTS.md -print 2>/dev/null | sed -n '1,40p'
sed -n '1,220p' AGENTS.md 2>/dev/null
```

If no local `AGENTS.md` exists, say so and avoid inventing repo policy. If nested `AGENTS.md` files apply to touched paths, read only those relevant files.

Available skills, names and descriptions only:

```bash
find ~/.codex/skills ~/.agents/skills -maxdepth 3 -name SKILL.md -print 2>/dev/null | sort | sed -n '1,160p'
rg -n "^(name|description):" ~/.codex/skills ~/.agents/skills 2>/dev/null | sed -n '1,220p'
```

Use the active session skill list when present in the prompt or trace. Do not bulk-read skill bodies unless a session waste pattern depends on a specific skill's workflow.

## Reverse Review Queries

Use `jq` summaries instead of reading the raw JSONL. Keep outputs bounded.

Recent tool calls:

```bash
jq -r 'select(.type=="response_item" and .payload.type=="function_call") |
  [.timestamp, .payload.name,
   ((.payload.arguments|fromjson? // {}) | .cmd // .url // .function // tostring | gsub("\\n";" ") | .[0:260])]
  | @tsv' <session.jsonl> | tail -n 180
```

Goal token/time checkpoints:

```bash
jq -r 'select(.type=="event_msg" and .payload.type=="thread_goal_updated") |
  [.timestamp, .payload.goal.tokensUsed, .payload.goal.timeUsedSeconds] | @tsv' <session.jsonl> | tail -n 80
```

Tool-call counts:

```bash
jq -r 'select(.type=="response_item" and .payload.type=="function_call") | .payload.name' <session.jsonl> |
  sort | uniq -c | sort -nr
```

Shell command mix:

```bash
jq -r 'select(.type=="response_item" and .payload.type=="function_call" and .payload.name=="exec_command") |
  ((.payload.arguments|fromjson|.cmd) | split("\\n")[0])' <session.jsonl> |
  awk '{print $1}' | sort | uniq -c | sort -nr | head -40
```

Large command outputs:

```bash
jq -r 'select(.type=="response_item" and .payload.type=="function_call_output") |
  . as $x | (.payload.output // "") as $o |
  ($o | capture("Original token count: (?<n>[0-9]+)")?.n // "0") as $n |
  select(($n|tonumber) > 20000) |
  [$x.timestamp, $n, ($o|gsub("\\n";" ")|.[0:500])] | @tsv' <session.jsonl>
```

User requests, latest-first context:

```bash
jq -r 'select(.type=="response_item" and .payload.type=="message" and .payload.role=="user") |
  [.timestamp, (.payload.content[0].text // "" | gsub("\\n";" ") | .[0:700])] | @tsv' <session.jsonl> | tail -n 30
```

## What To Look For

Prioritize patterns that caused measurable token or wall-time waste:

- Broad filesystem/repo searches that dumped generated files, dependencies, logs, base instructions, or home-directory results.
- Whole-file reads where a bounded range, `rg -n`, or JSON projection would have worked.
- Repeated `git status`, `git diff`, package-file reads, skill-doc reads, or status scripts without new evidence.
- Full test/build/smoke loops after every small edit instead of a staged test ladder.
- Repeated failing smoke/browser retries without inspecting exact selector, request, DOM state, or logs.
- Waiting idly on slow subagents/tools instead of doing independent work, or using subagents before main implementation is working.
- Mixing unrelated goals, heartbeats, automation work, or parent-repo tasks into a focused session.
- Deleting/recreating large handoff files when small patches would preserve context and reduce churn.
- Cross-agent file confusion, such as one agent reading another agent's role-specific notes or archive unnecessarily.
- Long chat summaries that duplicate data already stored in artifacts.

## Recommendation Design

Make recommendations concrete and pasteable. Tie each suggestion to observed session commands or repo guidance when possible.

Required categories:

- Command amendments: name the exact command, CLI, script, browser step, or workflow that wasted tokens/time; show a lower-output replacement such as adding `--max-count`, `--glob`, `head`, `tail`, `sed -n`, `jq` projection, `--stat`, `--name-only`, `--short`, or tighter path filters.
- Repo `AGENTS.md` suggestions: propose concise rules the repo could add or amend. Respect existing local guidance; if no `AGENTS.md` exists, propose a small new section instead of assuming broad policy.
- Human next-prompt suggestions: tell the human how to phrase the next request so the agent scopes context, verification, output size, and stopping conditions earlier.

Good instruction categories:

- Scope boundary: exact directories/files to read by default.
- Startup checklist: minimal files/commands after compaction.
- Unit of work: one review, one request, or one implementation per pass.
- Output bounds: max lines, use `tail`, `sed`, `rg`, JSON summarizers.
- Verification ladder: cheap checks first, expensive checks last.
- Retry cap: what to inspect after repeated failure.
- Polling/waiting cap: max checks before stopping or changing tactic.
- Subagent usage: when to call, how to bound, what to do while waiting.
- Final response checklist: status, files, evidence, next action.

Avoid repo-specific file names unless reviewing that exact repo or agent. Keep output as suggested prompt/instruction text unless the user explicitly asks for file edits.

## Output Format

Lead with highest-impact changes, grouped by where they should be applied:

```text
Command amendments:
1. Replace: <observed command>
   With: <bounded command>
   Why: <token/time saved and correctness preserved>

Repo AGENTS.md suggestions:
1. <pasteable instruction>

Human next-prompt suggestions:
1. <pasteable prompt sentence or checklist>
```

Then add a short evidence section:

- Total observed tokens/time.
- Tool-call counts.
- Biggest repeated commands or output spikes.
- Local `AGENTS.md` facts that shaped the advice.
- Available skills that should have been used or skipped.

Keep final answer under 70 lines unless the user asks for a detailed report.
