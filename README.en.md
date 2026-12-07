<div align="center">

# Hanni Agent Pet

**A 19-state animated Chibi Hanni companion for your desktop and your favorite AI coding agents.**

Works as a standalone transparent floating desktop pet (**Windows / macOS / Linux**), a live **Web / OBS transparent widget**, and connects cleanly to **Google Antigravity**, **Claude Code**, **OpenAI Codex**, **Cursor**, **Gemini CLI**, **OpenCode**, and any **MCP** client.

[简体中文 README](README.md)

<br />

<img src="assets/preview/hanni_demo.gif" alt="Hanni Agent Pet Animated Demo" width="820" />

<br />

<sub>Original Chibi Hanni artwork by <a href="https://x.com/_bunnymate_"><code>@_bunnymate_</code></a> on X (Twitter)</sub>

</div>

---

## Quick Start — Desktop Pet

```bash
git clone https://github.com/Jowitt13/hanni-agent-pet.git
cd hanni-agent-pet
pip install Pillow
python desktop/hanni_pet.py
```

- **Windows**: double-click `desktop/launch_windows.bat` (auto-installs Pillow on first run and starts silently).
- **macOS / Linux**: run `./desktop/launch_unix.sh`.
- **Interact**: click left/right to poke, rapid-click 4× to tickle, drag to move, **right-click** to resize (`0.75x–2.0x`), change ink theme, pin any of the 19 states, toggle wandering/auto-sleep, or open the Web/OBS widget.

---

## Connect Any AI Agent

When `desktop/hanni_pet.py` runs, it listens locally on **`http://127.0.0.1:47621`** (loopback only) and also watches **`~/.hanni-agent-pet/state.json`**.

Print ready-to-paste configs with your exact local path pre-filled:
```bash
python tools/print_config.py claude-code
python tools/print_config.py mcp
python tools/print_config.py codex
python tools/print_config.py cursor
python tools/print_config.py gemini-cli
python tools/print_config.py antigravity-hooks
```

### Supported Integrations
- **Google Antigravity (`agy-claude-studio`)**:
  - Windows: `powershell -ExecutionPolicy Bypass -File .\adapters\antigravity\apply.ps1 -Scale 1.6`
  - macOS/Linux: `bash ./adapters/antigravity/apply.sh --scale 1.6`
  - Restore Clawd anytime with `restore.ps1` / `restore.sh`.
- **Claude Code**: merge `adapters/claude-code/settings.hooks.example.json` into `~/.claude/settings.json`.
- **OpenAI Codex CLI**: add `adapters/codex/config.toml.example` (`notify`) to `~/.codex/config.toml`.
- **Cursor**: copy `adapters/cursor/hooks.example.json` to `~/.cursor/hooks.json`.
- **Gemini CLI**: merge `adapters/gemini-cli/settings.hooks.example.json` into `~/.gemini/settings.json`.
- **OpenCode**: copy `adapters/opencode/hanni-pet.js` into `~/.config/opencode/plugins/`.
- **Universal MCP Server** (`adapters/mcp/hanni-pet-mcp.mjs`, Node.js 18+, zero npm deps): exposes `pet_set_state`, `pet_get_status`, `pet_reset`.
- **Web / OBS Transparent Overlay**: `http://127.0.0.1:47621/widget?transparent=1&controls=0&scale=1.5&theme=dark`

---

## Swap In Your Own Chibi Character

```bash
pip install Pillow numpy
python tools/build_sprites.py --front my_char.png --eye-preset none --auto-cutout
# Or side-by-side front + back sheet:
python tools/build_sprites.py --sheet my_sheet.jpg --eye-preset none --auto-cutout
```

---

## License & Credits

- **Chibi Hanni Artwork Credit**: The bundled Chibi Hanni character artwork under `assets/` was created by [`@_bunnymate_`](https://x.com/_bunnymate_) on X (Twitter). All artwork rights belong to the original creator. Included strictly for personal, fan-made, non-commercial use; if the creator would like it removed, please reach out and it will be taken down promptly.
- **Source Code License**: All code, scripts, and adapters in this repository are licensed under the [MIT License](LICENSE).
