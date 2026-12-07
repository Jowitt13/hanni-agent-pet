#!/usr/bin/env python3
"""Zero-dependency hook & CLI notifier for Hanni Agent Pet.

Usage:
  # Direct CLI call:
  python notify_pet.py thinking --source my-agent --message "Reading repo"
  python notify_pet.py happy --source claude-code --duration 4.5
  python notify_pet.py reset

  # Automatic hook stdin parser (Claude Code / Cursor / Gemini CLI / Antigravity):
  echo '{"hook_event_name":"PreToolUse","tool_name":"Bash"}' | python notify_pet.py --auto --source claude-code

  # Codex CLI notify hook (passes JSON payload as last CLI argument):
  python notify_pet.py --auto --source codex '{"type":"agent-turn-complete"}'

Always exits 0 by default so an offline desktop pet never interrupts an AI agent.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time
import urllib.request

DEFAULT_PORT = int(os.environ.get("HANNI_PET_PORT", "47621"))
DEFAULT_URL = os.environ.get("HANNI_PET_URL", f"http://127.0.0.1:{DEFAULT_PORT}")
STATE_FILE = Path.home() / ".hanni-agent-pet" / "state.json"

BUILD_TOOLS = {
    "bash", "shell", "terminal", "run_command", "execute", "exec_command",
    "beforeShellExecution".lower(), "run_shell_command", "powershell",
}
EDIT_TOOLS = {
    "write", "edit", "multiedit", "edit_file", "write_file", "write_to_file",
    "replace_file_content", "apply_patch", "notebookedit", "create_file",
}


def map_hook_payload(payload: dict, fallback_state: str = "thinking") -> tuple[str, str]:
    """Infer Hanni animation state and short label from common AI agent hook JSON payloads."""
    event = str(
        payload.get("hook_event_name")
        or payload.get("event")
        or payload.get("type")
        or ""
    ).strip().lower()
    tool = str(
        payload.get("tool_name")
        or payload.get("tool")
        or payload.get("name")
        or ""
    ).strip()
    tool_l = tool.lower()

    if event in ("stop", "subagentstop", "afteragent", "agent-turn-complete", "session.idle", "turn_complete"):
        if payload.get("error") or payload.get("stop_reason") == "error":
            return "error", "error"
        return "happy", "done!"
    if event in ("posttoolusefailure", "tool_error", "error", "session.error"):
        return "error", f"err: {tool}" if tool else "error"
    if event in ("precompact", "precompress", "compact"):
        return "compacting", "compacting..."
    if event in ("notification", "permissionrequest", "attention", "ask_user"):
        return "notification", "needs you!"
    if event in ("userpromptsubmit", "beforesubmitprompt", "beforeagent", "preinvocation", "session.start"):
        return "thinking", "thinking..."
    if event in ("beforeshellexecution", "aftershellexecution"):
        return "building", "running shell"
    if event in ("afterfileedit", "beforefileedit"):
        return "typing", "editing..."
    if event in ("pretooluse", "beforetool", "tool.execute.before"):
        if tool_l in BUILD_TOOLS or "shell" in tool_l or "command" in tool_l or "bash" in tool_l:
            return "building", tool or "running"
        if tool_l in EDIT_TOOLS or "edit" in tool_l or "write" in tool_l:
            return "typing", tool or "editing"
        return "thinking", tool or "thinking"
    if event in ("posttooluse", "aftertool"):
        if payload.get("is_error") or payload.get("error"):
            return "error", tool or "error"
        return "thinking", ""
    if event in ("sessionend", "exit"):
        return "idle", ""

    # Generic direct JSON fields
    if isinstance(payload.get("state"), str) and payload["state"].strip():
        return payload["state"].strip(), str(payload.get("message") or "")
    return fallback_state, ""


def write_state_file(payload: dict) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        out = dict(payload, updatedAt=time.time())
        tmp.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(STATE_FILE)
    except Exception:
        pass


def send_http(base_url: str, endpoint: str, payload: dict, timeout: float = 0.45) -> bool:
    try:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}{endpoint}",
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send a state update to Hanni Agent Pet.")
    parser.add_argument("state", nargs="?", default="", help="Animation state (or 'reset', or JSON when --auto)")
    parser.add_argument("extra_json", nargs="?", default="", help="Optional JSON payload passed by Codex notify")
    parser.add_argument("--auto", action="store_true", help="Parse hook JSON from argv or stdin")
    parser.add_argument("--source", default="", help="Agent name (e.g. claude-code, codex, cursor, gemini-cli)")
    parser.add_argument("--message", default="", help="Optional short status bubble message")
    parser.add_argument("--duration", type=float, default=None, help="Hold duration in seconds")
    parser.add_argument("--url", default=DEFAULT_URL, help=f"Bridge URL (default: {DEFAULT_URL})")
    parser.add_argument("--no-file", action="store_true", help="Skip writing fallback ~/.hanni-agent-pet/state.json")
    parser.add_argument("--strict", action="store_true", help="Return non-zero if bridge HTTP request fails")
    args = parser.parse_args(argv)

    state = args.state.strip()
    message = args.message.strip()

    if args.auto:
        raw_json = ""
        if args.extra_json.strip().startswith("{"):
            raw_json = args.extra_json.strip()
        elif state.startswith("{"):
            raw_json = state
            state = ""
        elif not sys.stdin.isatty():
            try:
                raw_json = sys.stdin.read().strip()
            except Exception:
                raw_json = ""
        if raw_json:
            try:
                parsed = json.loads(raw_json)
                if isinstance(parsed, dict):
                    mapped_state, mapped_msg = map_hook_payload(parsed, fallback_state=state or "thinking")
                    state = mapped_state
                    if not message:
                        message = mapped_msg
            except Exception:
                pass

    if not state:
        return 0

    if state.lower() == "reset":
        ok = send_http(args.url, "/reset", {})
        if not args.no_file:
            write_state_file({"state": "idle", "source": args.source, "message": ""})
        return 0 if (ok or not args.strict) else 1

    payload: dict = {"state": state, "source": args.source, "message": message}
    if args.duration is not None:
        payload["durationSec"] = args.duration

    ok = send_http(args.url, "/state", payload)
    if not ok and not args.no_file:
        write_state_file(payload)
    return 0 if (ok or not args.strict) else 1


if __name__ == "__main__":
    raise SystemExit(main())
