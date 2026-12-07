#!/usr/bin/env python3
"""Automated verification tests for Hanni Agent Pet."""

from __future__ import annotations

import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "desktop"))
sys.path.insert(0, str(REPO_ROOT / "adapters" / "common"))

import hanni_pet  # noqa: E402
import notify_pet  # noqa: E402


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class TestHanniAgentPet(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sprites_dir = REPO_ROOT / "assets" / "sprites"
        cls.manifest = json.loads((cls.sprites_dir / "manifest.json").read_text(encoding="utf-8"))

    def test_manifest_and_png_dimensions(self) -> None:
        states = self.manifest["states"]
        self.assertEqual(len(states), 19)
        cols = self.manifest["columns"]
        cw = self.manifest["cellWidth"]
        ch = self.manifest["cellHeight"]
        for name, meta in states.items():
            for kind in ("body", "ink"):
                p = self.sprites_dir / meta[kind]
                self.assertTrue(p.is_file(), f"Missing {p}")
                with Image.open(p) as im:
                    self.assertEqual(im.size, (cols * cw, meta["rows"] * ch), f"Size mismatch for {name} {kind}")

    def test_example_json_configs_valid(self) -> None:
        files = list((REPO_ROOT / "adapters").rglob("*.json"))
        self.assertGreaterEqual(len(files), 5)
        for p in files:
            data = json.loads(p.read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict, f"Invalid JSON object in {p}")

    def test_antigravity_js_bundle(self) -> None:
        code = (
            "const a = require('./adapters/antigravity/crab-assets-hanni.js');"
            "const ks = Object.keys(a.CRAB_SHEETS);"
            "if (ks.length !== 19) throw new Error('expected 19 states');"
            "for (const k of ks) {"
            "  const u = a.CRAB_SHEET_URLS[k];"
            "  if (!u.body.startsWith('data:image/png;base64,')) throw new Error('bad body ' + k);"
            "  if (!u.ink.startsWith('data:image/png;base64,')) throw new Error('bad ink ' + k);"
            "}"
            "console.log('OK', ks.length);"
        )
        proc = subprocess.run(["node", "-e", code], cwd=REPO_ROOT, capture_output=True, text=True, check=True)
        self.assertIn("OK 19", proc.stdout)

    def test_chroma_matte_and_cli_check(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "desktop" / "hanni_pet.py"), "--check", "--scale", "0.5"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("OK: 19 states", proc.stdout)
        frames, w, h = hanni_pet.load_sprite_frames(
            self.sprites_dir, self.manifest, scale=0.5, ink_rgb=hanni_pet.INK_THEMES["dark-bg"], chroma_matte=True
        )
        self.assertEqual(frames["idle"][0].mode, "RGB")
        self.assertEqual(frames["idle"][0].getpixel((0, 0)), hanni_pet.CHROMA_RGB)
        self.assertEqual((w, h), frames["idle"][0].size)

    def test_hook_payload_mapping(self) -> None:
        self.assertEqual(notify_pet.map_hook_payload({"hook_event_name": "PreToolUse", "tool_name": "Bash"})[0], "building")
        self.assertEqual(notify_pet.map_hook_payload({"hook_event_name": "PreToolUse", "tool_name": "Edit"})[0], "typing")
        self.assertEqual(notify_pet.map_hook_payload({"hook_event_name": "PreToolUse", "tool_name": "Read"})[0], "thinking")
        self.assertEqual(notify_pet.map_hook_payload({"hook_event_name": "PostToolUseFailure", "tool_name": "Bash"})[0], "error")
        self.assertEqual(notify_pet.map_hook_payload({"hook_event_name": "Stop"})[0], "happy")
        self.assertEqual(notify_pet.map_hook_payload({"type": "agent-turn-complete"})[0], "happy")
        self.assertEqual(notify_pet.map_hook_payload({"hook_event_name": "PreCompact"})[0], "compacting")

    def test_http_bridge_notifiers_and_mcp(self) -> None:
        port = free_port()
        mgr = hanni_pet.PetStateManager(self.manifest)
        srv = hanni_pet.start_bridge_server(mgr, self.sprites_dir, REPO_ROOT / "web", port=port)
        base = f"http://127.0.0.1:{port}"
        try:
            # 1. Health & widget serving
            with urllib.request.urlopen(f"{base}/health", timeout=2) as r:
                self.assertTrue(json.loads(r.read().decode())["ok"])
            with urllib.request.urlopen(f"{base}/widget", timeout=2) as r:
                html = r.read().decode("utf-8")
                self.assertIn("HanniPetWidget", html)
            with urllib.request.urlopen(f"{base}/assets/sprites/manifest.json", timeout=2) as r:
                self.assertEqual(len(json.loads(r.read().decode())["states"]), 19)

            # 2. Path traversal blocked
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"{base}/assets/sprites/../../LICENSE", timeout=2)
            self.assertEqual(ctx.exception.code, 404)
            ctx.exception.close()

            # 3. Python notifier (--auto stdin)
            subprocess.run(
                [sys.executable, str(REPO_ROOT / "adapters/common/notify_pet.py"), "--auto", "--source", "claude-code", "--url", base, "--no-file"],
                input='{"hook_event_name":"PreToolUse","tool_name":"Edit"}',
                text=True,
                check=True,
            )
            self.assertEqual(mgr.snapshot()["state"], "typing")
            self.assertEqual(mgr.snapshot()["source"], "claude-code")

            # 4. Node notifier
            env = {"HANNI_PET_PORT": str(port), "PATH": subprocess.os.environ.get("PATH", ""), "SYSTEMROOT": subprocess.os.environ.get("SYSTEMROOT", ""), "USERPROFILE": subprocess.os.environ.get("USERPROFILE", "")}
            subprocess.run(
                ["node", str(REPO_ROOT / "adapters/common/notify_pet.mjs"), "done", "--source", "node-test", "--strict"],
                env=env,
                check=True,
            )
            self.assertEqual(mgr.snapshot()["state"], "happy")

            # 5. MCP Server stdio JSON-RPC roundtrip
            reqs = "\n".join([
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
                json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "pet_set_state", "arguments": {"state": "music", "message": "vibing", "source": "mcp-test"}}}),
                json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "pet_get_status", "arguments": {}}}),
                json.dumps({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "pet_reset", "arguments": {}}}),
            ]) + "\n"
            mcp_proc = subprocess.run(
                ["node", str(REPO_ROOT / "adapters/mcp/hanni-pet-mcp.mjs")],
                input=reqs,
                text=True,
                capture_output=True,
                env=env,
                check=True,
            )
            lines = [json.loads(ln) for ln in mcp_proc.stdout.strip().splitlines()]
            self.assertEqual(len(lines), 5)
            self.assertEqual(len(lines[1]["result"]["tools"]), 3)
            self.assertIn("music", lines[2]["result"]["content"][0]["text"])
            status_obj = json.loads(lines[3]["result"]["content"][0]["text"])
            self.assertTrue(status_obj["online"])
            self.assertEqual(status_obj["state"], "music")
            self.assertEqual(mgr.snapshot()["state"], "idle")

            # 6. Offline notifier still exits 0 (never blocks agents)
            dead_port = free_port()
            off = subprocess.run(
                [sys.executable, str(REPO_ROOT / "adapters/common/notify_pet.py"), "thinking", "--url", f"http://127.0.0.1:{dead_port}", "--no-file"],
                capture_output=True,
            )
            self.assertEqual(off.returncode, 0)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_print_config_helper(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "tools/print_config.py"), "mcp"],
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertNotIn("/ABSOLUTE/PATH/TO/hanni-agent-pet", proc.stdout)
        parsed = json.loads(proc.stdout)
        self.assertIn("hanni-pet", parsed["mcpServers"])

    def test_custom_character_build_smoke(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            dummy = Image.new("RGBA", (64, 64), (255, 255, 255, 255))
            for y in range(16, 56):
                for x in range(16, 48):
                    dummy.putpixel((x, y), (90, 130, 200, 255))
            src = td_p / "char.png"
            dummy.save(src)
            out_sp = td_p / "sprites"
            out_js = td_p / "crab.js"
            subprocess.run(
                [
                    sys.executable,
                    str(REPO_ROOT / "tools/build_sprites.py"),
                    "--front", str(src),
                    "--auto-cutout",
                    "--eye-preset", "none",
                    "--scale", "1",
                    "--sprites-dir", str(out_sp),
                    "--antigravity-js", str(out_js),
                    "--skip-preview",
                ],
                check=True,
                capture_output=True,
            )
            self.assertTrue((out_sp / "manifest.json").is_file())
            self.assertTrue(out_js.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
