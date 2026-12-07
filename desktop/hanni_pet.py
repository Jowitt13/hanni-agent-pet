#!/usr/bin/env python3
"""Hanni Agent Pet — Cross-Platform Floating Desktop Pet & Universal Agent Bridge.

Features:
  - Transparent, always-on-top frameless desktop pet (Windows / macOS / Linux)
  - 19 smooth multi-frame chibi animations loaded from assets/sprites/manifest.json
  - Interactive: poke left/right, 4x rapid click to tickle, drag anywhere, auto-sleep, wander
  - Built-in loopback HTTP server (default http://127.0.0.1:47621) for any AI agent hook / MCP
  - State file watcher (~/.hanni-agent-pet/state.json) for offline/sandboxed hooks
  - Built-in Web / OBS Browser Source widget served at http://127.0.0.1:47621/widget

Runtime requirement: Python 3.10+ and Pillow (`pip install Pillow`).
"""

from __future__ import annotations

import argparse
import ctypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import random
import sys
import threading
import time
from typing import Any
from urllib.parse import parse_qs, urlparse
import webbrowser

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SPRITES_DIR = REPO_ROOT / "assets" / "sprites"
WEB_DIR = REPO_ROOT / "web"
DATA_DIR = Path.home() / ".hanni-agent-pet"
CONFIG_PATH = DATA_DIR / "config.json"
STATE_FILE_PATH = DATA_DIR / "state.json"

DEFAULT_PORT = 47621
CHROMA_HEX = "#01fe02"
CHROMA_RGB = (1, 254, 2)

IDLE_EXTRAS = ("idle-look", "idle-wave", "idle-laptop")
INK_THEMES: dict[str, tuple[int, int, int]] = {
    "light-bg": (78, 72, 68),     # Dark ink for light wallpapers
    "dark-bg": (222, 228, 240),   # Light ink for dark wallpapers
    "warm": (182, 114, 82),       # Claude warm terracotta accent
}

STATE_ALIASES: dict[str, str] = {
    "running": "typing",
    "working": "typing",
    "coding": "typing",
    "editing": "typing",
    "writing": "typing",
    "bash": "building",
    "shell": "building",
    "command": "building",
    "testing": "building",
    "reasoning": "thinking",
    "searching": "thinking",
    "reading": "thinking",
    "done": "happy",
    "success": "happy",
    "complete": "happy",
    "completed": "happy",
    "celebrate": "happy",
    "fail": "error",
    "failed": "error",
    "failure": "error",
    "alert": "notification",
    "attention": "notification",
    "waiting": "notification",
    "compact": "compacting",
    "compress": "compacting",
    "sleep": "sleeping",
    "nap": "sleeping",
    "wake": "waking",
    "wave": "idle-wave",
    "look": "idle-look",
    "spin": "idle-look",
    "laptop": "idle-laptop",
    "poke": "poke-left",
    "dance": "music",
}

DEFAULT_HOLD_SECONDS: dict[str, float] = {
    "happy": 4.8,
    "error": 5.2,
    "notification": 5.0,
    "waking": 1.4,
    "idle-wave": 2.0,
    "idle-look": 2.6,
    "idle-laptop": 3.0,
    "poke-left": 0.9,
    "poke-right": 0.9,
    "tickle": 1.6,
}

# Automatically time out stuck continuous agent states if an agent crashes mid-turn
DEFAULT_TTL_SECONDS: dict[str, float] = {
    "thinking": 180.0,
    "typing": 180.0,
    "building": 300.0,
    "compacting": 120.0,
    "music": 600.0,
    "conducting": 600.0,
}

DEFAULT_CONFIG: dict[str, Any] = {
    "scale": 1.0,
    "inkTheme": "dark-bg",
    "topmost": True,
    "wander": False,
    "autoSleep": True,
    "sleepAfterSec": 60,
    "showBubble": True,
    "x": None,
    "y": None,
}


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    try:
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                for k in DEFAULT_CONFIG:
                    if k in raw:
                        cfg[k] = raw[k]
    except Exception:
        pass
    try:
        cfg["scale"] = max(0.5, min(3.0, float(cfg["scale"])))
    except Exception:
        cfg["scale"] = 1.0
    if cfg["inkTheme"] not in INK_THEMES:
        cfg["inkTheme"] = "dark-bg"
    return cfg


def save_config(cfg: dict[str, Any], path: Path = CONFIG_PATH) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
    except Exception:
        pass


def normalize_state(raw_state: str, valid_states: set[str]) -> str | None:
    if not isinstance(raw_state, str):
        return None
    key = raw_state.strip().lower().replace("_", "-").replace(" ", "-")
    key = STATE_ALIASES.get(key, key)
    return key if key in valid_states else None


class PetStateManager:
    """Thread-safe 19-state mascot controller shared by Desktop GUI, HTTP bridge, and Web widget."""

    def __init__(self, manifest: dict[str, Any], *, auto_sleep: bool = True, sleep_after_sec: float = 60.0):
        self.manifest = manifest
        self.valid_states = set(manifest["states"].keys())
        self.auto_sleep = auto_sleep
        self.sleep_after_sec = max(10.0, float(sleep_after_sec))
        self._lock = threading.Lock()

        now = time.monotonic()
        self.agent_state: str = "idle"
        self.agent_source: str = ""
        self.agent_message: str = ""
        self.agent_until: float = float("inf")
        self.manual_pin: str | None = None
        self.reaction: dict[str, Any] | None = None
        self.extra: str | None = None
        self.extra_until: float = 0.0
        self.asleep: bool = False
        self.waking_until: float = 0.0
        self.quiet_since: float = now
        self.next_extra_at: float = now + random.uniform(16.0, 32.0)
        self.active_key: str = "idle"
        self.active_since: float = now
        self.updated_wall: float = time.time()
        self.version: int = 1
        self.demo_mode: bool = False
        self._demo_states = [
            "idle", "idle-look", "thinking", "typing", "building",
            "happy", "music", "compacting", "notification", "sleeping",
            "waking", "poke-left", "poke-right", "tickle", "error",
        ]
        self._demo_idx = 0
        self._demo_next_at = now

    def _state_duration(self, key: str) -> float:
        frames = int(self.manifest["states"][key]["frames"])
        frame_ms = int(self.manifest["frameMs"])
        return max(0.4, (frames * frame_ms) / 1000.0)

    def set_agent_state(
        self,
        raw_state: str,
        *,
        source: str = "",
        message: str = "",
        duration_sec: float | None = None,
    ) -> tuple[bool, dict[str, Any]]:
        key = normalize_state(raw_state, self.valid_states)
        if key is None:
            return False, {"error": f"Unknown state: {raw_state!r}", "validStates": sorted(self.valid_states)}

        now = time.monotonic()
        with self._lock:
            self.demo_mode = False
            self.manual_pin = None
            was_asleep = self.asleep
            self.agent_source = str(source or "")[:40]
            self.agent_message = str(message or "")[:120]

            if key == "idle":
                self.agent_state = "idle"
                self.agent_until = float("inf")
                if was_asleep:
                    self.asleep = False
                    self.waking_until = now + self._state_duration("waking")
                self.quiet_since = now
            else:
                self.asleep = False
                self.waking_until = 0.0
                self.extra = None
                self.quiet_since = now
                self.agent_state = key
                if duration_sec is not None and duration_sec > 0:
                    self.agent_until = now + min(3600.0, float(duration_sec))
                elif key in DEFAULT_HOLD_SECONDS:
                    self.agent_until = now + DEFAULT_HOLD_SECONDS[key]
                elif key in DEFAULT_TTL_SECONDS:
                    self.agent_until = now + DEFAULT_TTL_SECONDS[key]
                else:
                    self.agent_until = float("inf")

            self.updated_wall = time.time()
            self.version += 1
            snap = self._compute_locked(now)
        return True, snap

    def set_manual_pin(self, key: str | None) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            self.demo_mode = False
            self.manual_pin = key if (key in self.valid_states) else None
            self.asleep = (key == "sleeping")
            self.quiet_since = now
            self.agent_message = ""
            self.agent_source = "manual" if self.manual_pin else ""
            self.version += 1
            self.updated_wall = time.time()
            return self._compute_locked(now)

    def set_demo_mode(self, enabled: bool) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            self.demo_mode = bool(enabled)
            self.manual_pin = None
            self.agent_state = "idle"
            self.agent_source = "demo" if self.demo_mode else ""
            self.agent_message = ""
            self._demo_idx = 0
            self._demo_next_at = now
            self.version += 1
            return self._compute_locked(now)

    def trigger_reaction(self, key: str, *, loop: bool = False) -> None:
        if key not in self.valid_states:
            return
        now = time.monotonic()
        with self._lock:
            self.asleep = False
            self.waking_until = 0.0
            self.extra = None
            self.quiet_since = now
            self.next_extra_at = now + random.uniform(18.0, 36.0)
            self.reaction = {
                "key": key,
                "loop": loop,
                "until": float("inf") if loop else now + self._state_duration(key),
            }
            self.active_key = key
            self.active_since = now
            self.version += 1
            self.updated_wall = time.time()

    def clear_drag(self) -> None:
        now = time.monotonic()
        with self._lock:
            if self.reaction and self.reaction.get("key") == "drag":
                self.reaction = None
                self.quiet_since = now
                self.version += 1
                self.updated_wall = time.time()

    def reset(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            self.demo_mode = False
            self.manual_pin = None
            self.reaction = None
            self.extra = None
            self.asleep = False
            self.waking_until = 0.0
            self.agent_state = "idle"
            self.agent_source = ""
            self.agent_message = ""
            self.agent_until = float("inf")
            self.quiet_since = now
            self.next_extra_at = now + random.uniform(16.0, 32.0)
            self.version += 1
            self.updated_wall = time.time()
            return self._compute_locked(now)

    def _compute_locked(self, now: float) -> dict[str, Any]:
        if self.reaction is not None and now >= self.reaction["until"]:
            self.reaction = None

        if self.agent_state != "idle" and now >= self.agent_until:
            self.agent_state = "idle"
            self.agent_until = float("inf")
            self.agent_message = ""
            self.quiet_since = now
            self.next_extra_at = now + random.uniform(16.0, 32.0)
            self.version += 1

        chosen = "idle"
        if self.reaction is not None:
            chosen = self.reaction["key"]
        elif self.demo_mode:
            if now >= self._demo_next_at:
                chosen = self._demo_states[self._demo_idx % len(self._demo_states)]
                self._demo_idx += 1
                self._demo_next_at = now + max(1.8, self._state_duration(chosen))
                self.agent_message = f"demo: {chosen}"
            else:
                chosen = self._demo_states[(self._demo_idx - 1) % len(self._demo_states)]
        elif self.manual_pin is not None:
            chosen = self.manual_pin
        elif self.agent_state != "idle":
            chosen = self.agent_state
        elif self.waking_until > now:
            chosen = "waking"
        else:
            if self.auto_sleep and not self.asleep and (now - self.quiet_since) >= self.sleep_after_sec:
                self.asleep = True
                self.extra = None
            if self.asleep:
                chosen = "sleeping"
            else:
                if self.extra is not None and now >= self.extra_until:
                    self.extra = None
                    self.next_extra_at = now + random.uniform(18.0, 38.0)
                if self.extra is None and now >= self.next_extra_at:
                    cand = random.choice([s for s in IDLE_EXTRAS if s in self.valid_states] or ["idle"])
                    self.extra = cand
                    self.extra_until = now + self._state_duration(cand)
                chosen = self.extra or "idle"

        if chosen != self.active_key:
            self.active_key = chosen
            self.active_since = now

        st_meta = self.manifest["states"][chosen]
        frame_ms = int(self.manifest["frameMs"])
        elapsed_ms = max(0.0, (now - self.active_since) * 1000.0)
        frame_idx = int(elapsed_ms // frame_ms) % int(st_meta["frames"])

        return {
            "state": chosen,
            "frame": frame_idx,
            "frames": int(st_meta["frames"]),
            "source": self.agent_source,
            "message": self.agent_message,
            "pinned": self.manual_pin,
            "demo": self.demo_mode,
            "asleep": self.asleep,
            "version": self.version,
            "updatedAt": self.updated_wall,
            "validStates": sorted(self.valid_states),
        }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._compute_locked(time.monotonic())


def load_sprite_frames(
    sprites_dir: Path,
    manifest: dict[str, Any],
    *,
    scale: float,
    ink_rgb: tuple[int, int, int],
    chroma_matte: bool,
) -> tuple[dict[str, list[Image.Image]], int, int]:
    """Slice all 19 sprite sheets and composite theme-aware ink layer."""
    cols = int(manifest["columns"])
    cw = int(manifest["cellWidth"])
    ch = int(manifest["cellHeight"])
    iw = int(manifest["innerWidth"])
    ih = int(manifest["innerHeight"])
    gutter = int(manifest["gutterPx"])

    out_w = max(24, int(round(iw * scale)))
    out_h = max(24, int(round(ih * scale)))
    result: dict[str, list[Image.Image]] = {}

    for state, meta in manifest["states"].items():
        body_sheet = Image.open(sprites_dir / meta["body"]).convert("RGBA")
        ink_sheet = Image.open(sprites_dir / meta["ink"]).convert("RGBA")
        n = int(meta["frames"])
        frames: list[Image.Image] = []
        for i in range(n):
            col, row = i % cols, i // cols
            ox = col * cw + gutter
            oy = row * ch + gutter
            b_crop = body_sheet.crop((ox, oy, ox + iw, oy + ih))
            i_crop = ink_sheet.crop((ox, oy, ox + iw, oy + ih))

            alpha_i = i_crop.getchannel("A")
            if alpha_i.getbbox():
                colored_ink = Image.new("RGBA", (iw, ih), (*ink_rgb, 255))
                colored_ink.putalpha(alpha_i)
                b_crop.alpha_composite(colored_ink)

            if (out_w, out_h) != (iw, ih):
                b_crop = b_crop.resize((out_w, out_h), Image.Resampling.LANCZOS)

            if chroma_matte:
                # Flatten semi-transparent edge onto a subtle dark outline matte, then key transparent bg
                # This avoids ugly green/magenta fringes in Windows tkinter -transparentcolor mode.
                b_crop = _apply_chroma_matte(b_crop, ink_rgb)
            frames.append(b_crop)
        result[state] = frames
    return result, out_w, out_h


def _apply_chroma_matte(img: Image.Image, ink_rgb: tuple[int, int, int]) -> Image.Image:
    rgba = img.convert("RGBA")
    px = rgba.get_flattened_data() if hasattr(rgba, "get_flattened_data") else rgba.getdata()
    cr, cg, cb = CHROMA_RGB
    out = []
    # Keep dark outline around hair/coat smooth without neon bleed
    mr, mg, mb = (36, 30, 28) if sum(ink_rgb) < 400 else (42, 40, 44)
    for r, g, b, a in px:
        if a < 110:
            out.append((cr, cg, cb))
        elif a >= 248:
            # Ensure opaque pixel never accidentally hits chroma key
            if r == cr and g == cg and b == cb:
                out.append((r, g - 1, b))
            else:
                out.append((r, g, b))
        else:
            t = a / 255.0
            rr = int(r * t + mr * (1.0 - t))
            gg = int(g * t + mg * (1.0 - t))
            bb = int(b * t + mb * (1.0 - t))
            out.append((rr, gg, bb))
    flat = Image.new("RGB", rgba.size, CHROMA_RGB)
    flat.putdata(out)
    return flat


def start_bridge_server(
    manager: PetStateManager,
    sprites_dir: Path,
    web_dir: Path,
    *,
    host: str = "127.0.0.1",
    port: int = DEFAULT_PORT,
) -> ThreadingHTTPServer:
    """Start loopback-only HTTP bridge + live web/OBS widget server."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            return  # Keep silent in desktop mode

        def _send_json(self, code: int, payload: dict[str, Any], cors_read: bool = False) -> None:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            if cors_read:
                self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(raw)

        def _serve_file(self, path: Path) -> None:
            if not path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            data = path.read_bytes()
            ctype, _ = mimetypes.guess_type(str(path))
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            if path.suffix in (".png", ".gif"):
                self.send_header("Cache-Control", "public, max-age=3600")
            else:
                self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def _safe_child(self, base: Path, rel: str) -> Path | None:
            try:
                base_res = base.resolve()
                cand = (base_res / rel.lstrip("/")).resolve()
                if cand == base_res or base_res in cand.parents:
                    return cand
            except Exception:
                pass
            return None

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            p = parsed.path
            if p == "/health":
                self._send_json(HTTPStatus.OK, {"ok": True, "name": "hanni-agent-pet", "version": "1.0.0", "port": port}, cors_read=True)
                return
            if p == "/status":
                self._send_json(HTTPStatus.OK, manager.snapshot(), cors_read=True)
                return
            if p == "/state":
                qs = parse_qs(parsed.query)
                if "state" in qs:
                    dur = None
                    if "durationSec" in qs:
                        try:
                            dur = float(qs["durationSec"][0])
                        except ValueError:
                            dur = None
                    ok, res = manager.set_agent_state(
                        qs["state"][0],
                        source=qs.get("source", [""])[0],
                        message=qs.get("message", [""])[0],
                        duration_sec=dur,
                    )
                    self._send_json(HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST, res)
                    return
                self._send_json(HTTPStatus.OK, manager.snapshot(), cors_read=True)
                return
            if p in ("/", "/widget", "/widget/"):
                self._serve_file(web_dir / "index.html")
                return
            if p.startswith("/assets/sprites/"):
                target = self._safe_child(sprites_dir, p[len("/assets/sprites/"):])
                if target is not None:
                    self._serve_file(target)
                    return
            if p.startswith("/web/"):
                target = self._safe_child(web_dir, p[len("/web/"):])
                if target is not None:
                    self._serve_file(target)
                    return
            target = self._safe_child(web_dir, p.lstrip("/"))
            if target is not None and target.is_file():
                self._serve_file(target)
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            p = parsed.path
            length = int(self.headers.get("Content-Length") or 0)
            if length > 65536:
                self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Payload too large"})
                return
            body = self.rfile.read(length) if length > 0 else b"{}"
            try:
                data = json.loads(body.decode("utf-8")) if body.strip() else {}
                if not isinstance(data, dict):
                    data = {}
            except Exception:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON"})
                return

            if p == "/reset":
                self._send_json(HTTPStatus.OK, manager.reset())
                return
            if p == "/reaction":
                key = normalize_state(str(data.get("state", "poke-left")), manager.valid_states)
                if not key:
                    self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Unknown reaction state"})
                    return
                manager.trigger_reaction(key, loop=bool(data.get("loop", False)))
                self._send_json(HTTPStatus.OK, manager.snapshot())
                return
            if p == "/state":
                raw_state = str(data.get("state") or data.get("animation") or "")
                dur = data.get("durationSec", data.get("duration"))
                try:
                    dur_f = float(dur) if dur is not None else None
                except (TypeError, ValueError):
                    dur_f = None
                ok, res = manager.set_agent_state(
                    raw_state,
                    source=str(data.get("source") or data.get("agent") or ""),
                    message=str(data.get("message") or data.get("label") or ""),
                    duration_sec=dur_f,
                )
                self._send_json(HTTPStatus.OK if ok else HTTPStatus.BAD_REQUEST, res)
                return
            self.send_error(HTTPStatus.NOT_FOUND)

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, name="hanni-bridge", daemon=True)
    thread.start()
    return server


def start_state_file_watcher(manager: PetStateManager, state_file: Path, stop_event: threading.Event) -> threading.Thread:
    """Poll ~/.hanni-agent-pet/state.json for offline/sandboxed agent hooks."""
    def _loop():
        last_mtime = 0.0
        try:
            if state_file.exists():
                last_mtime = state_file.stat().st_mtime
        except Exception:
            pass
        while not stop_event.is_set():
            try:
                if state_file.exists():
                    mt = state_file.stat().st_mtime
                    if mt > last_mtime:
                        last_mtime = mt
                        data = json.loads(state_file.read_text(encoding="utf-8"))
                        if isinstance(data, dict) and data.get("state"):
                            dur = data.get("durationSec")
                            manager.set_agent_state(
                                str(data["state"]),
                                source=str(data.get("source") or "file"),
                                message=str(data.get("message") or ""),
                                duration_sec=float(dur) if dur is not None else None,
                            )
            except Exception:
                pass
            stop_event.wait(0.35)

    t = threading.Thread(target=_loop, name="hanni-file-watch", daemon=True)
    t.start()
    return t


def _enable_windows_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def run_gui(args: argparse.Namespace, sprites_dir: Path, manifest: dict[str, Any], manager: PetStateManager, port_active: int | None) -> None:
    _enable_windows_dpi_awareness()
    import tkinter as tk
    from PIL import ImageTk

    cfg = load_config()
    if args.scale is not None:
        cfg["scale"] = max(0.5, min(3.0, args.scale))
    if args.theme is not None:
        cfg["inkTheme"] = args.theme
    manager.auto_sleep = bool(cfg.get("autoSleep", True))
    manager.sleep_after_sec = float(cfg.get("sleepAfterSec", 60))

    root = tk.Tk()
    root.title("Hanni Agent Pet")

    is_win = sys.platform == "win32"
    is_mac = sys.platform == "darwin"
    use_frameless = not args.window
    use_chroma = is_win and use_frameless

    if use_frameless:
        root.overrideredirect(True)
    root.wm_attributes("-topmost", bool(cfg["topmost"]))

    if use_chroma:
        bg_color = CHROMA_HEX
        root.configure(bg=bg_color)
        root.wm_attributes("-transparentcolor", bg_color)
    elif is_mac and use_frameless:
        bg_color = "systemTransparent"
        root.configure(bg=bg_color)
        try:
            root.wm_attributes("-transparent", True)
        except Exception:
            pass
    else:
        bg_color = "#1f2229" if cfg["inkTheme"] == "dark-bg" else "#f6f3ec"
        root.configure(bg=bg_color)

    photo_cache: dict[str, list[Any]] = {}
    sprite_w = 152
    sprite_h = 144
    bubble_h = 28

    canvas = tk.Canvas(root, bg=bg_color, highlightthickness=0, bd=0, cursor="hand2")
    canvas.pack(fill="both", expand=True)
    img_item = canvas.create_image(0, bubble_h, anchor="nw")
    bubble_rect = None
    bubble_text = None

    def rebuild_sprites() -> None:
        nonlocal photo_cache, sprite_w, sprite_h
        ink_rgb = INK_THEMES.get(cfg["inkTheme"], INK_THEMES["dark-bg"])
        pil_map, sprite_w, sprite_h = load_sprite_frames(
            sprites_dir,
            manifest,
            scale=float(cfg["scale"]),
            ink_rgb=ink_rgb,
            chroma_matte=use_chroma,
        )
        photo_cache = {k: [ImageTk.PhotoImage(im) for im in v] for k, v in pil_map.items()}
        win_w = max(sprite_w, 160)
        win_h = sprite_h + bubble_h
        canvas.configure(width=win_w, height=win_h)
        canvas.coords(img_item, (win_w - sprite_w) // 2, bubble_h)
        cur_x = root.winfo_x()
        cur_y = root.winfo_y()
        if cfg["x"] is None or cfg["y"] is None:
            sw = root.winfo_screenwidth()
            sh = root.winfo_screenheight()
            cur_x = sw - win_w - 40
            cur_y = sh - win_h - 72
            cfg["x"], cfg["y"] = cur_x, cur_y
        root.geometry(f"{win_w}x{win_h}+{cur_x}+{cur_y}")

    # Apply initial position if saved
    if cfg["x"] is not None and cfg["y"] is not None:
        try:
            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
            ix = max(-40, min(sw - 60, int(cfg["x"])))
            iy = max(0, min(sh - 60, int(cfg["y"])))
            root.geometry(f"+{ix}+{iy}")
        except Exception:
            cfg["x"], cfg["y"] = None, None

    rebuild_sprites()
    if args.demo:
        manager.set_demo_mode(True)

    # Interaction state (poke / 4-click tickle / drag)
    press_state = {"down": False, "dragging": False, "sx": 0, "sy": 0, "wx": 0, "wy": 0, "lx": 0}
    click_times: list[float] = []
    wander_dir = {"vx": 1.4}

    def on_press(ev: Any) -> None:
        press_state.update(
            down=True,
            dragging=False,
            sx=ev.x_root,
            sy=ev.y_root,
            wx=root.winfo_x(),
            wy=root.winfo_y(),
            lx=ev.x,
        )

    def on_motion(ev: Any) -> None:
        if not press_state["down"]:
            return
        dx = ev.x_root - press_state["sx"]
        dy = ev.y_root - press_state["sy"]
        if not press_state["dragging"] and (dx * dx + dy * dy) >= 25:
            press_state["dragging"] = True
            click_times.clear()
            manager.trigger_reaction("drag", loop=True)
        if press_state["dragging"]:
            nx = press_state["wx"] + dx
            ny = press_state["wy"] + dy
            root.geometry(f"+{nx}+{ny}")

    def on_release(ev: Any) -> None:
        if not press_state["down"]:
            return
        was_drag = press_state["dragging"]
        press_state["down"] = False
        press_state["dragging"] = False
        if was_drag:
            manager.clear_drag()
            cfg["x"] = root.winfo_x()
            cfg["y"] = root.winfo_y()
            save_config(cfg)
            return

        now = time.monotonic()
        click_times[:] = [t for t in click_times if (now - t) <= 0.5]
        click_times.append(now)
        if len(click_times) >= 4:
            click_times.clear()
            manager.trigger_reaction("tickle", loop=False)
            return
        win_w = max(sprite_w, 160)
        key = "poke-left" if ev.x < (win_w / 2) else "poke-right"
        manager.trigger_reaction(key, loop=False)

    # Context menu
    def open_menu(ev: Any) -> None:
        menu = tk.Menu(root, tearoff=0)
        snap = manager.snapshot()
        hdr = f"Hanni · {snap['state']}" + (f" ({snap['source']})" if snap["source"] else "")
        menu.add_command(label=hdr, state="disabled")
        menu.add_separator()

        # Quick actions
        state_menu = tk.Menu(menu, tearoff=0)
        state_menu.add_command(label="自动模式 (Auto / Reset)", command=manager.reset)
        state_menu.add_command(
            label=("✓ 停止演示循环" if snap["demo"] else "循环演示全部动作 (Demo)"),
            command=lambda: manager.set_demo_mode(not snap["demo"]),
        )
        state_menu.add_separator()
        for sk in sorted(manifest["states"].keys()):
            mark = "✓ " if snap["pinned"] == sk else "  "
            state_menu.add_command(label=f"{mark}{sk}", command=lambda k=sk: manager.set_manual_pin(k))
        menu.add_cascade(label="切换动作 (Animations)", menu=state_menu)

        # Size menu
        size_menu = tk.Menu(menu, tearoff=0)
        for lbl, val in [("0.75x (小)", 0.75), ("1.0x (标准)", 1.0), ("1.25x (适中)", 1.25), ("1.5x (大)", 1.5), ("2.0x (超大)", 2.0)]:
            mark = "✓ " if abs(float(cfg["scale"]) - val) < 0.03 else "  "
            size_menu.add_command(label=f"{mark}{lbl}", command=lambda v=val: set_scale(v))
        menu.add_cascade(label="大小 (Scale)", menu=size_menu)

        # Ink theme menu
        theme_menu = tk.Menu(menu, tearoff=0)
        for lbl, key in [("浅色图标 (适配深色壁纸)", "dark-bg"), ("深色图标 (适配浅色壁纸)", "light-bg"), ("暖棕图标 (Claude 风格)", "warm")]:
            mark = "✓ " if cfg["inkTheme"] == key else "  "
            theme_menu.add_command(label=f"{mark}{lbl}", command=lambda k=key: set_theme(k))
        menu.add_cascade(label="气泡图标配色 (Ink)", menu=theme_menu)

        menu.add_separator()
        menu.add_command(label=("✓ " if cfg["topmost"] else "  ") + "窗口置顶 (Always on Top)", command=toggle_topmost)
        menu.add_command(label=("✓ " if cfg["wander"] else "  ") + "桌面散步 (Wander)", command=toggle_wander)
        menu.add_command(label=("✓ " if cfg["autoSleep"] else "  ") + "闲置自动休眠 (Auto Sleep)", command=toggle_sleep)
        menu.add_command(label=("✓ " if cfg["showBubble"] else "  ") + "显示状态气泡 (Status Bubble)", command=toggle_bubble)

        if port_active is not None:
            menu.add_separator()
            menu.add_command(
                label=f"打开网页 / OBS 预览 (:{port_active})",
                command=lambda: webbrowser.open(f"http://127.0.0.1:{port_active}/widget"),
            )
        menu.add_separator()
        menu.add_command(label="退出 (Quit)", command=root.destroy)
        try:
            menu.tk_popup(ev.x_root, ev.y_root)
        finally:
            menu.grab_release()

    def set_scale(val: float) -> None:
        cfg["scale"] = val
        save_config(cfg)
        rebuild_sprites()

    def set_theme(key: str) -> None:
        cfg["inkTheme"] = key
        save_config(cfg)
        if not use_chroma and not (is_mac and use_frameless):
            bg_c = "#1f2229" if key == "dark-bg" else "#f6f3ec"
            root.configure(bg=bg_c)
            canvas.configure(bg=bg_c)
        rebuild_sprites()

    def toggle_topmost() -> None:
        cfg["topmost"] = not cfg["topmost"]
        root.wm_attributes("-topmost", bool(cfg["topmost"]))
        save_config(cfg)

    def toggle_wander() -> None:
        cfg["wander"] = not cfg["wander"]
        save_config(cfg)

    def toggle_sleep() -> None:
        cfg["autoSleep"] = not cfg["autoSleep"]
        manager.auto_sleep = bool(cfg["autoSleep"])
        if not manager.auto_sleep and manager.asleep:
            manager.reset()
        save_config(cfg)

    def toggle_bubble() -> None:
        cfg["showBubble"] = not cfg["showBubble"]
        save_config(cfg)

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_motion)
    canvas.bind("<ButtonRelease-1>", on_release)
    canvas.bind("<Button-3>", open_menu)
    if is_mac:
        canvas.bind("<Button-2>", open_menu)
        canvas.bind("<Control-Button-1>", open_menu)

    last_bubble_label = ""
    frame_ms = int(manifest["frameMs"])

    def update_bubble(text: str) -> None:
        nonlocal bubble_rect, bubble_text, last_bubble_label
        if text == last_bubble_label:
            return
        last_bubble_label = text
        if bubble_rect is not None:
            canvas.delete(bubble_rect)
            bubble_rect = None
        if bubble_text is not None:
            canvas.delete(bubble_text)
            bubble_text = None
        if not text:
            return
        win_w = max(sprite_w, 160)
        pill_bg = "#272a34" if cfg["inkTheme"] == "dark-bg" else "#fffdf8"
        pill_fg = "#eef1f7" if cfg["inkTheme"] == "dark-bg" else "#2f2622"
        pill_bd = "#4c5264" if cfg["inkTheme"] == "dark-bg" else "#d9cfc0"
        short = text if len(text) <= 22 else text[:20] + "…"
        bubble_text = canvas.create_text(win_w // 2, 13, text=short, fill=pill_fg, font=("Segoe UI", 8))
        bb = canvas.bbox(bubble_text)
        if bb:
            bubble_rect = canvas.create_rectangle(bb[0] - 8, bb[1] - 3, bb[2] + 8, bb[3] + 3, fill=pill_bg, outline=pill_bd, width=1)
            canvas.tag_lower(bubble_rect, bubble_text)

    def tick() -> None:
        snap = manager.snapshot()
        key = snap["state"]
        idx = snap["frame"]
        frames = photo_cache.get(key) or photo_cache["idle"]
        canvas.itemconfigure(img_item, image=frames[idx % len(frames)])

        # Optional status pill when agent reports activity
        label = ""
        if cfg["showBubble"] and (snap["message"] or (snap["source"] and snap["source"] not in ("manual", "") and key != "idle")):
            label = snap["message"] or f"{snap['source']} · {key}"
        update_bubble(label)

        # Gentle horizontal desktop stroll when enabled & idle
        if cfg["wander"] and not press_state["dragging"] and key == "idle":
            sw = root.winfo_screenwidth()
            win_w = max(sprite_w, 160)
            cx = root.winfo_x() + wander_dir["vx"]
            if cx <= 16:
                cx = 16
                wander_dir["vx"] = abs(wander_dir["vx"])
            elif cx >= sw - win_w - 16:
                cx = sw - win_w - 16
                wander_dir["vx"] = -abs(wander_dir["vx"])
            root.geometry(f"+{int(round(cx))}+{root.winfo_y()}")

        root.after(frame_ms, tick)

    root.after(10, tick)
    root.mainloop()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Hanni Agent Pet — floating desktop pet + universal AI agent bridge.")
    p.add_argument("--sprites", type=Path, default=DEFAULT_SPRITES_DIR, help="Path to sprites directory containing manifest.json")
    p.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Loopback HTTP bridge port (default: {DEFAULT_PORT})")
    p.add_argument("--no-server", action="store_true", help="Disable local HTTP agent bridge server")
    p.add_argument("--headless-server", action="store_true", help="Run HTTP bridge + Web/OBS widget only (no desktop GUI window)")
    p.add_argument("--scale", type=float, default=None, help="Initial pet scale factor (e.g. 0.75, 1.0, 1.5, 2.0)")
    p.add_argument("--theme", choices=tuple(INK_THEMES.keys()), default=None, help="Ink icon color preset")
    p.add_argument("--window", action="store_true", help="Run inside a normal window instead of transparent frameless overlay")
    p.add_argument("--demo", action="store_true", help="Cycle through all animation states automatically")
    p.add_argument("--check", action="store_true", help="Verify manifest & sprite files, then exit 0")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    manifest_path = args.sprites / "manifest.json"
    if not manifest_path.is_file():
        print(f"ERROR: manifest.json not found at {manifest_path}", file=sys.stderr)
        return 1
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    if args.check:
        frames, w, h = load_sprite_frames(args.sprites, manifest, scale=args.scale or 1.0, ink_rgb=INK_THEMES["dark-bg"], chroma_matte=False)
        total = sum(len(v) for v in frames.values())
        print(f"OK: {len(frames)} states, {total} total frames ({w}x{h}px)")
        return 0

    manager = PetStateManager(manifest)
    stop_event = threading.Event()
    start_state_file_watcher(manager, STATE_FILE_PATH, stop_event)

    server = None
    port_active: int | None = None
    if not args.no_server:
        try:
            server = start_bridge_server(manager, args.sprites, WEB_DIR, port=args.port)
            port_active = args.port
            print(f"[hanni-pet] Agent Bridge listening on http://127.0.0.1:{args.port}")
            print(f"[hanni-pet] Web / OBS widget:       http://127.0.0.1:{args.port}/widget")
        except OSError as exc:
            print(f"[hanni-pet] Warning: could not bind port {args.port} ({exc}); continuing with file watcher only.", file=sys.stderr)

    try:
        if args.headless_server:
            if server is None:
                return 1
            if args.demo:
                manager.set_demo_mode(True)
            print("[hanni-pet] Running in headless bridge mode. Press Ctrl+C to stop.")
            while True:
                time.sleep(1.0)
        else:
            run_gui(args, args.sprites, manifest, manager, port_active)
    except KeyboardInterrupt:
        pass
    finally:
        stop_event.set()
        if server is not None:
            server.shutdown()
            server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
