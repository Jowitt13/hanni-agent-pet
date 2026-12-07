#!/usr/bin/env python3
"""Print ready-to-paste adapter config snippets with your real local absolute path filled in."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
TARGETS = {
    "mcp": REPO_ROOT / "adapters/mcp/mcp_config.example.json",
    "claude-code": REPO_ROOT / "adapters/claude-code/settings.hooks.example.json",
    "codex": REPO_ROOT / "adapters/codex/config.toml.example",
    "cursor": REPO_ROOT / "adapters/cursor/hooks.example.json",
    "gemini-cli": REPO_ROOT / "adapters/gemini-cli/settings.hooks.example.json",
    "antigravity-hooks": REPO_ROOT / "adapters/antigravity/hooks.example.json",
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print adapter config with resolved local paths.")
    parser.add_argument("target", choices=tuple(TARGETS.keys()), help="Target agent or protocol")
    parser.add_argument("--python", default=sys.executable.replace("\\", "/"), help="Python executable path (optional)")
    args = parser.parse_args(argv)

    text = TARGETS[args.target].read_text(encoding="utf-8")
    resolved_root = REPO_ROOT.resolve().as_posix()
    text = text.replace("/ABSOLUTE/PATH/TO/hanni-agent-pet", resolved_root)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
