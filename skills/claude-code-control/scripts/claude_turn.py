#!/usr/bin/env python3
"""Run one Claude Code print-mode turn and emit JSON or a live stream."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path


DEFAULT_CANDIDATES = [
    "claude",
    "~/.claude/local/claude",
    "~/.claude/local/node_modules/.bin/claude",
]


def compact_stream_line(raw_line: str, state: dict[str, object]) -> tuple[str, bool] | None:
    try:
        payload = json.loads(raw_line)
    except json.JSONDecodeError:
        return raw_line.rstrip("\n"), True

    event_type = payload.get("type")
    if event_type == "system":
        subtype = payload.get("subtype")
        if subtype == "init":
            return (
                f"[init] session={payload.get('session_id')} "
                f"model={payload.get('model')} cwd={payload.get('cwd')}"
            ), True
        if "status" in payload:
            return f"[status] {payload.get('status')}", True
        return f"[system] {subtype or 'event'}", True

    if event_type == "stream_event":
        event = payload.get("event", {})
        if event.get("type") == "content_block_start":
            blocks = state.setdefault("blocks", {})
            assert isinstance(blocks, dict)
            index = str(event.get("index", 0))
            block = event.get("content_block", {})
            if block.get("type") == "tool_use":
                input_json = ""
                if block.get("input"):
                    input_json = json.dumps(block.get("input"), ensure_ascii=False)
                blocks[index] = {"tool_name": block.get("name") or "tool", "input_json": input_json}
                return f"[tool] {block.get('name')} id={block.get('id')}", True
            if block.get("type") == "text":
                blocks[index] = {"text_open": True}
                return "[text] ", False
            return None

        if event.get("type") == "content_block_delta":
            blocks = state.setdefault("blocks", {})
            assert isinstance(blocks, dict)
            index = str(event.get("index", 0))
            block_state = blocks.setdefault(index, {})
            delta = event.get("delta", {})
            if delta.get("type") == "text_delta":
                if not block_state.get("text_open"):
                    block_state["text_open"] = True
                    return f"[text] {delta.get('text', '')}", False
                return delta.get("text", ""), False
            if delta.get("type") == "thinking_delta":
                if state.get("thinking_seen"):
                    return None
                state["thinking_seen"] = True
                return "[thinking] ...", True
            if delta.get("type") == "input_json_delta":
                block_state["input_json"] = str(block_state.get("input_json", "")) + delta.get("partial_json", "")
                return None
            return None

        if event.get("type") == "content_block_stop":
            blocks = state.setdefault("blocks", {})
            assert isinstance(blocks, dict)
            index = str(event.get("index", 0))
            block_state = blocks.pop(index, {})
            if block_state.get("text_open"):
                return "", True
            raw_input = str(block_state.get("input_json", ""))
            if raw_input:
                tool_name = str(block_state.get("tool_name", "tool"))
                try:
                    args = json.loads(raw_input)
                except json.JSONDecodeError:
                    return f"[input:{tool_name}] {raw_input}", True
                summary_parts = []
                for key in (
                    "file_path",
                    "path",
                    "pattern",
                    "query",
                    "url",
                    "command",
                    "cmd",
                    "old_string",
                    "new_string",
                ):
                    if key in args:
                        value = str(args[key]).replace("\n", "\\n")
                        if len(value) > 120:
                            value = value[:117] + "..."
                        summary_parts.append(f"{key}={value}")
                if not summary_parts:
                    summary_parts.append(json.dumps(args, ensure_ascii=False)[:240])
                return f"[input:{tool_name}] " + " ".join(summary_parts), True

        if event.get("type") == "message_delta":
            stop_reason = event.get("delta", {}).get("stop_reason")
            return (f"[stop] {stop_reason}", True) if stop_reason else None
        return None

    if event_type == "assistant":
        return None

    if event_type == "user":
        result = payload.get("tool_use_result")
        if isinstance(result, dict):
            file_info = result.get("file")
            if isinstance(file_info, dict):
                return (
                    f"[tool_result] file={file_info.get('filePath')} "
                    f"lines={file_info.get('numLines')}",
                    True,
                )
            message = payload.get("message", {})
            content = message.get("content", []) if isinstance(message, dict) else []
            preview = ""
            if isinstance(content, list):
                for item in content:
                    if isinstance(item, dict) and item.get("type") == "tool_result":
                        raw_content = item.get("content", "")
                        if isinstance(raw_content, str):
                            preview = raw_content.strip().replace("\n", "\\n")
                            break
            if preview:
                if len(preview) > 160:
                    preview = preview[:157] + "..."
                return f"[tool_result] {preview}", True
            return f"[tool_result] {result.get('type', 'ok')}", True
        return None

    if event_type == "result":
        status = "error" if payload.get("is_error") else payload.get("subtype", "done")
        parts = [
            f"[result] {status}",
            f"turns={payload.get('num_turns')}",
            f"duration_ms={payload.get('duration_ms')}",
            f"cost_usd={payload.get('total_cost_usd')}",
            f"session={payload.get('session_id')}",
        ]
        return " ".join(part for part in parts if not part.endswith("=None")), True

    return f"[{event_type or 'event'}] {json.dumps(payload, ensure_ascii=False)}", True


def find_claude(explicit: str | None) -> str:
    candidates = [explicit] if explicit else DEFAULT_CANDIDATES
    for candidate in candidates:
        if not candidate:
            continue
        if "/" in candidate:
            path = Path(candidate).expanduser()
            if path.exists() and path.is_file():
                return str(path)
        else:
            found = shutil.which(candidate)
            if found:
                return found
    raise SystemExit("claude binary not found; pass --claude-bin")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--cwd", default=".")
    parser.add_argument("--claude-bin")
    parser.add_argument("--resume")
    parser.add_argument("--session-id")
    parser.add_argument("--continue-latest", action="store_true")
    parser.add_argument("--fork-session", action="store_true")
    parser.add_argument("--max-turns", type=int)
    parser.add_argument("--max-budget-usd")
    parser.add_argument("--model")
    parser.add_argument("--fallback-model")
    parser.add_argument("--effort", choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--agent")
    parser.add_argument("--agents")
    parser.add_argument("--name")
    parser.add_argument("--tools")
    parser.add_argument("--allowed-tools")
    parser.add_argument("--disallowed-tools")
    parser.add_argument("--permission-mode")
    parser.add_argument("--add-dir", action="append")
    parser.add_argument("--system-prompt")
    parser.add_argument("--system-prompt-file")
    parser.add_argument("--append-system-prompt")
    parser.add_argument("--append-system-prompt-file")
    parser.add_argument("--settings")
    parser.add_argument("--setting-sources")
    parser.add_argument("--mcp-config", action="append")
    parser.add_argument("--strict-mcp-config", action="store_true")
    parser.add_argument("--plugin-dir", action="append")
    parser.add_argument("--plugin-url", action="append")
    parser.add_argument("--file", action="append")
    parser.add_argument("--json-schema")
    parser.add_argument("--no-session-persistence", action="store_true")
    parser.add_argument("--exclude-dynamic-system-prompt-sections", action="store_true")
    parser.add_argument("--brief", action="store_true")
    parser.add_argument("--debug-file")
    parser.add_argument("--stream", action="store_true", help="Emit Claude stream output live")
    parser.add_argument("--debug-jsonl", action="store_true", help="Emit raw Claude stream-json JSONL")
    parser.add_argument("--include-partial-messages", action="store_true")
    parser.add_argument("--include-hook-events", action="store_true")
    parser.add_argument("--bare", action="store_true")
    parser.add_argument("--verbose", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    claude = find_claude(args.claude_bin)

    output_format = "stream-json" if args.stream else "json"
    cmd = [claude, "-p", args.prompt, "--output-format", output_format]
    if args.bare:
        cmd.append("--bare")
    if args.verbose or args.stream:
        cmd.append("--verbose")
    if args.continue_latest:
        cmd.append("--continue")
    if args.resume:
        cmd.extend(["--resume", args.resume])
    if args.session_id:
        cmd.extend(["--session-id", args.session_id])
    if args.fork_session:
        cmd.append("--fork-session")
    if args.max_turns is not None:
        cmd.extend(["--max-turns", str(args.max_turns)])
    if args.max_budget_usd:
        cmd.extend(["--max-budget-usd", args.max_budget_usd])
    if args.model:
        cmd.extend(["--model", args.model])
    if args.fallback_model:
        cmd.extend(["--fallback-model", args.fallback_model])
    if args.effort:
        cmd.extend(["--effort", args.effort])
    if args.agent:
        cmd.extend(["--agent", args.agent])
    if args.agents:
        cmd.extend(["--agents", args.agents])
    if args.name:
        cmd.extend(["--name", args.name])
    if args.permission_mode:
        cmd.extend(["--permission-mode", args.permission_mode])
    if args.add_dir:
        for directory in args.add_dir:
            cmd.extend(["--add-dir", directory])
    if args.system_prompt:
        cmd.extend(["--system-prompt", args.system_prompt])
    if args.system_prompt_file:
        cmd.extend(["--system-prompt-file", args.system_prompt_file])
    if args.append_system_prompt:
        cmd.extend(["--append-system-prompt", args.append_system_prompt])
    if args.append_system_prompt_file:
        cmd.extend(["--append-system-prompt-file", args.append_system_prompt_file])
    if args.settings:
        cmd.extend(["--settings", args.settings])
    if args.setting_sources:
        cmd.extend(["--setting-sources", args.setting_sources])
    if args.mcp_config:
        for config in args.mcp_config:
            cmd.extend(["--mcp-config", config])
    if args.strict_mcp_config:
        cmd.append("--strict-mcp-config")
    if args.plugin_dir:
        for plugin_dir in args.plugin_dir:
            cmd.extend(["--plugin-dir", plugin_dir])
    if args.plugin_url:
        for plugin_url in args.plugin_url:
            cmd.extend(["--plugin-url", plugin_url])
    if args.file:
        for file_spec in args.file:
            cmd.extend(["--file", file_spec])
    if args.json_schema:
        cmd.extend(["--json-schema", args.json_schema])
    if args.no_session_persistence:
        cmd.append("--no-session-persistence")
    if args.exclude_dynamic_system_prompt_sections:
        cmd.append("--exclude-dynamic-system-prompt-sections")
    if args.brief:
        cmd.append("--brief")
    if args.debug_file:
        cmd.extend(["--debug-file", args.debug_file])
    if args.include_partial_messages:
        cmd.append("--include-partial-messages")
    if args.include_hook_events:
        cmd.append("--include-hook-events")
    # Claude's --tools/--allowedTools are variadic, so keep them last.
    if args.tools is not None:
        cmd.extend(["--tools", args.tools])
    if args.allowed_tools:
        cmd.extend(["--allowedTools", args.allowed_tools])
    if args.disallowed_tools:
        cmd.extend(["--disallowedTools", args.disallowed_tools])

    if args.stream:
        stderr_lines: list[str] = []
        process = subprocess.Popen(
            cmd,
            cwd=str(Path(args.cwd).expanduser()),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=1,
        )

        def collect_stderr() -> None:
            assert process.stderr is not None
            for line in process.stderr:
                stderr_lines.append(line.rstrip("\n"))

        stderr_thread = threading.Thread(target=collect_stderr, daemon=True)
        stderr_thread.start()

        stream_state = {"thinking_seen": False, "text_open": False}
        assert process.stdout is not None
        for line in process.stdout:
            if args.debug_jsonl:
                print(line, end="", flush=True)
                continue
            compact_event = compact_stream_line(line, stream_state)
            if compact_event:
                compact_line, newline = compact_event
                print(compact_line, end="\n" if newline else "", flush=True)

        returncode = process.wait()
        stderr_thread.join(timeout=1)
        if stderr_lines:
            print(
                json.dumps(
                    {
                        "type": "wrapper",
                        "returncode": returncode,
                        "claude_bin": claude,
                        "stderr": "\n".join(stderr_lines),
                    },
                    ensure_ascii=False,
                ),
                file=sys.stderr,
                flush=True,
            )
        return returncode

    completed = subprocess.run(
        cmd,
        cwd=str(Path(args.cwd).expanduser()),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )

    stdout = completed.stdout.strip()
    try:
        payload = json.loads(stdout) if stdout else {}
    except json.JSONDecodeError:
        payload = {"raw_stdout": stdout}

    payload["_wrapper"] = {
        "returncode": completed.returncode,
        "claude_bin": claude,
        "stderr": completed.stderr.strip(),
    }
    print(json.dumps(payload, ensure_ascii=False))
    return completed.returncode


if __name__ == "__main__":
    sys.exit(main())
