#!/usr/bin/env python3
"""Universal 19-state Chibi Sprite Sheet Builder for Hanni Agent Pet.

Generates:
  1. assets/sprites/<state>_{body,ink}.png + assets/sprites/manifest.json
     (shared by Desktop Pet, Web/OBS Widget, and custom clients)
  2. adapters/antigravity/crab-assets-hanni.js
     (drop-in replacement for agy-claude-studio's src/crab-assets.js)
  3. assets/preview/hanni_preview.png & assets/preview/hanni_demo.gif

Can also build a custom pet from any classmate's own chibi image:
  python tools/build_sprites.py --front my_char.png --eye-preset none --auto-cutout
  python tools/build_sprites.py --sheet front_and_back.jpg --eye-preset none --auto-cutout
"""

from __future__ import annotations

import argparse
import base64
from collections import deque
import io
import json
import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent

# Logical geometry matching agy-claude-studio's 52x36 logical canvas (x2 CSS px)
LOGICAL_BOX = [12, 0, 38, 36]
FRAME_MS = 80
GUTTER = 1
COLS = 8


def cutout_white_bg(img: Image.Image, threshold: int = 224) -> Image.Image:
    """Remove exterior white background via edge flood-fill without punching holes in eye highlights."""
    sub = np.array(img.convert("RGBA"), dtype=np.float32)
    sh, sw, _ = sub.shape
    r, g, b = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
    maxc = np.maximum(np.maximum(r, g), b)
    minc = np.minimum(np.minimum(r, g), b)
    is_bg_seed = (minc > threshold) & ((maxc - minc) < 22)

    bg = np.zeros((sh, sw), dtype=bool)
    q: deque[tuple[int, int]] = deque()
    for x in range(sw):
        if is_bg_seed[0, x]:
            bg[0, x] = True
            q.append((0, x))
        if is_bg_seed[sh - 1, x] and not bg[sh - 1, x]:
            bg[sh - 1, x] = True
            q.append((sh - 1, x))
    for y in range(sh):
        if is_bg_seed[y, 0] and not bg[y, 0]:
            bg[y, 0] = True
            q.append((y, 0))
        if is_bg_seed[y, sw - 1] and not bg[y, sw - 1]:
            bg[y, sw - 1] = True
            q.append((y, sw - 1))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < sh and 0 <= nx < sw and not bg[ny, nx] and is_bg_seed[ny, nx]:
                bg[ny, nx] = True
                q.append((ny, nx))

    alpha = np.where(bg, 0.0, 255.0)
    pad1 = np.pad(bg, 1, constant_values=True)
    ring1 = (~bg) & (
        pad1[:-2, 1:-1] | pad1[2:, 1:-1] | pad1[1:-1, :-2] | pad1[1:-1, 2:]
        | pad1[:-2, :-2] | pad1[:-2, 2:] | pad1[2:, :-2] | pad1[2:, 2:]
    )
    pad2 = np.pad(bg | ring1, 1, constant_values=True)
    ring2 = (~bg) & (~ring1) & (pad2[:-2, 1:-1] | pad2[2:, 1:-1] | pad2[1:-1, :-2] | pad2[1:-1, 2:])

    fr1 = ring1 & (minc > 120) & ((maxc - minc) < 40)
    t1 = np.clip((float(threshold) - minc[fr1]) / max(1.0, float(threshold) - 95.0), 0.0, 1.0)
    alpha[fr1] = t1 * 210.0

    dark_r1 = ring1 & (~fr1)
    alpha[dark_r1] = np.minimum(alpha[dark_r1], 210.0)

    fr2 = ring2 & (minc > 170) & ((maxc - minc) < 35)
    t2 = np.clip((230.0 - minc[fr2]) / 80.0, 0.0, 1.0)
    alpha[fr2] = t2 * 255.0

    out = sub.copy()
    decont_mask = (ring1 | ring2) & (alpha > 0)
    a_norm = np.clip(alpha / 255.0, 0.25, 1.0)
    for c in range(3):
        ch = out[:, :, c]
        val = (ch - 255.0 * (1.0 - a_norm)) / a_norm
        ch[decont_mask] = np.clip(val[decont_mask], 0, 255)
        ch[ring1] = ch[ring1] * 0.75
    out[:, :, 3] = np.clip(alpha, 0, 255)
    res = Image.fromarray(out.astype(np.uint8), "RGBA")
    bbox = res.getbbox()
    return res.crop(bbox) if bbox else res


def build_hanni_eye_variants(front_img: Image.Image) -> dict[str, Image.Image]:
    """Synthesize blink, happy (^ ^), sleep (u u), and dizzy (> <) eye variants for Hanni."""
    w, h = front_img.size
    sx_ratio = w / 342.0
    sy_ratio = h / 393.0
    a = np.array(front_img, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w]

    top_skin = np.array([255.0, 248.0, 223.0])
    bot_skin = np.array([253.0, 227.0, 200.0])

    y_top = 194.0 * sy_ratio
    y_bot = 263.0 * sy_ratio

    eye_mask = np.zeros((h, w), dtype=bool)
    for cx0, cy0, rx0, ry0 in [(114, 229, 32, 38), (229, 229, 32, 38)]:
        cx, cy = cx0 * sx_ratio, cy0 * sy_ratio
        rx, ry = rx0 * sx_ratio, ry0 * sy_ratio
        ell = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 <= 1.0
        eye_mask |= ell & (yy >= y_top) & (yy <= y_bot)

    ty = np.clip((yy - y_top) / max(1.0, y_bot - y_top), 0.0, 1.0)
    skin_grad = np.zeros_like(a[:, :, :3])
    for c in range(3):
        skin_grad[:, :, c] = top_skin[c] * (1.0 - ty) + bot_skin[c] * ty

    r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    is_warm_skin = (r > 218) & (g > 180) & (b > 150) & ((r - b) > 14)
    replace_mask = eye_mask & (~is_warm_skin)
    m_img = Image.fromarray((replace_mask.astype(np.uint8) * 255), "L").filter(
        ImageFilter.GaussianBlur(2.0 * max(sx_ratio, sy_ratio))
    )
    m_w = np.array(m_img, dtype=np.float32) / 255.0
    for c in range(3):
        a[:, :, c] = a[:, :, c] * (1.0 - m_w) + skin_grad[:, :, c] * m_w

    blank = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGBA")
    lw = max(2, int(round(7 * max(sx_ratio, sy_ratio))))

    def draw_expr(kind: str) -> Image.Image:
        out = blank.copy()
        draw = ImageDraw.Draw(out)
        ink = (38, 26, 26, 255)
        if kind == "blink":
            for cx0 in (114, 229):
                cx, cy = cx0 * sx_ratio, 232 * sy_ratio
                dx = 22 * sx_ratio
                draw.line([(cx - dx, cy), (cx + dx, cy)], fill=ink, width=lw)
        elif kind == "happy":
            for cx0 in (114, 229):
                cx = cx0 * sx_ratio
                draw.arc(
                    [cx - 22 * sx_ratio, 214 * sy_ratio, cx + 22 * sx_ratio, 250 * sy_ratio],
                    start=195,
                    end=345,
                    fill=ink,
                    width=lw,
                )
        elif kind == "sleep":
            for cx0 in (114, 229):
                cx = cx0 * sx_ratio
                draw.arc(
                    [cx - 22 * sx_ratio, 212 * sy_ratio, cx + 22 * sx_ratio, 244 * sy_ratio],
                    start=15,
                    end=165,
                    fill=ink,
                    width=lw,
                )
        elif kind == "dizzy":
            draw.line(
                [(97 * sx_ratio, 216 * sy_ratio), (127 * sx_ratio, 231 * sy_ratio), (97 * sx_ratio, 246 * sy_ratio)],
                fill=ink,
                width=lw,
                joint="curve",
            )
            draw.line(
                [(246 * sx_ratio, 216 * sy_ratio), (216 * sx_ratio, 231 * sy_ratio), (246 * sx_ratio, 246 * sy_ratio)],
                fill=ink,
                width=lw,
                joint="curve",
            )
        return out

    return {
        "normal": front_img,
        "blink": draw_expr("blink"),
        "happy": draw_expr("happy"),
        "sleep": draw_expr("sleep"),
        "dizzy": draw_expr("dizzy"),
    }


def draw_sparkle(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color):
    pts = [
        (cx, cy - r),
        (cx + r * 0.28, cy - r * 0.28),
        (cx + r, cy),
        (cx + r * 0.28, cy + r * 0.28),
        (cx, cy + r),
        (cx - r * 0.28, cy + r * 0.28),
        (cx - r, cy),
        (cx - r * 0.28, cy - r * 0.28),
    ]
    draw.polygon(pts, fill=color)


def draw_heart(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, color):
    draw.ellipse([cx - r, cy - r * 0.65, cx, cy + r * 0.35], fill=color)
    draw.ellipse([cx, cy - r * 0.65, cx + r, cy + r * 0.35], fill=color)
    draw.polygon(
        [(cx - r * 0.94, cy + r * 0.02), (cx + r * 0.94, cy + r * 0.02), (cx, cy + r * 1.05)],
        fill=color,
    )


def draw_note(draw: ImageDraw.ImageDraw, x: float, y: float, r: float, color):
    draw.ellipse([x - r, y - r * 0.4, x + r * 0.2, y + r * 0.5], fill=color)
    draw.line([(x + r * 0.1, y + r * 0.1), (x + r * 0.1, y - r * 1.7)], fill=color, width=max(2, int(r * 0.45)))
    draw.line([(x + r * 0.05, y - r * 1.7), (x + r * 0.9, y - r * 1.2)], fill=color, width=max(2, int(r * 0.5)))


def draw_z(draw: ImageDraw.ImageDraw, x: float, y: float, s: float, color):
    w = max(2, int(s * 0.28))
    draw.line([(x - s, y - s), (x + s, y - s), (x - s, y + s), (x + s, y + s)], fill=color, width=w, joint="curve")


def draw_laptop(body_img: Image.Image, ink_img: Image.Image, inner_w: int, inner_h: int, glow_phase: float = 0.0, bounce: float = 0.0):
    bd = ImageDraw.Draw(body_img)
    ik = ImageDraw.Draw(ink_img)
    k = inner_h / 144.0
    lx, ly = int(inner_w * 0.5), int(inner_h - 18 * k + bounce * k)
    bw, bh_t, bh_b = int(24 * k), int(13 * k), int(10 * k)
    bd.rounded_rectangle(
        [lx - bw, ly - bh_t, lx + bw, ly + bh_b],
        radius=max(2, int(4 * k)),
        fill=(215, 222, 232, 255),
        outline=(65, 72, 85, 255),
        width=max(1, int(2 * k)),
    )
    glow = int(205 + 45 * math.sin(glow_phase))
    bd.rounded_rectangle(
        [lx - int(20 * k), ly - int(10 * k), lx + int(20 * k), ly + int(7 * k)],
        radius=max(1, int(2 * k)),
        fill=(90, 175, glow, 255),
    )
    ik.line([(lx - int(13 * k), ly - int(5 * k)), (lx + int(8 * k), ly - int(5 * k))], fill=(255, 255, 255, 255), width=max(1, int(2 * k)))
    ik.line([(lx - int(13 * k), ly + int(1 * k)), (lx + int(13 * k), ly + int(1 * k))], fill=(255, 255, 255, 255), width=max(1, int(2 * k)))


def quantize_png_bytes(img: Image.Image) -> bytes:
    q = img.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    buf = io.BytesIO()
    q.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def composite_ink(body: Image.Image, ink: Image.Image | None, ink_rgb=(90, 96, 110)) -> Image.Image:
    out = body.copy()
    if ink is not None:
        alpha = ink.split()[3]
        colored = Image.new("RGBA", ink.size, (*ink_rgb, 255))
        colored.putalpha(alpha)
        out.alpha_composite(colored)
    return out


def generate_all(
    front_img: Image.Image,
    back_img: Image.Image,
    *,
    eye_preset: str = "hanni",
    scale: int = 4,
    fill_ratio: float = 0.778,
    sprites_dir: Path,
    antigravity_js: Path | None,
    preview_dir: Path | None,
) -> dict:
    inner_w = LOGICAL_BOX[2] * scale
    inner_h = LOGICAL_BOX[3] * scale
    cell_w = (LOGICAL_BOX[2] + GUTTER * 2) * scale
    cell_h = (LOGICAL_BOX[3] + GUTTER * 2) * scale
    gutter_px = GUTTER * scale
    k = inner_h / 144.0

    # Fit character cleanly into inner box height & width with headroom for jumps
    base_scale = min((inner_h * fill_ratio) / front_img.height, (inner_w * 0.72) / front_img.width)

    if eye_preset == "hanni":
        expr_map = build_hanni_eye_variants(front_img)
    else:
        expr_map = {name: front_img for name in ("normal", "blink", "happy", "sleep", "dizzy")}

    def render_pose(
        *,
        view: str = "front",
        expr: str = "normal",
        dx: float = 0.0,
        dy: float = 0.0,
        sx: float = 1.0,
        sy: float = 1.0,
        tilt: float = 0.0,
        turn_x: float = 1.0,
    ) -> Image.Image:
        src = back_img if view == "back" else expr_map[expr]
        os_scale = 2
        cw, ch = inner_w * os_scale, inner_h * os_scale
        work = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))

        s = base_scale * os_scale
        fw = max(6, int(round(src.width * s * sx * max(0.45, abs(turn_x)))))
        fh = max(6, int(round(src.height * s * sy)))
        resized = src.resize((fw, fh), Image.Resampling.LANCZOS)

        anchor_x = cw * 0.5 + dx * os_scale * scale
        anchor_y = ch - 2 * os_scale - dy * os_scale * scale

        px = int(round(anchor_x - fw / 2))
        py = int(round(anchor_y - fh))
        work.alpha_composite(resized, (px, py))

        if abs(tilt) > 0.15:
            work = work.rotate(
                tilt,
                resample=Image.Resampling.BICUBIC,
                expand=False,
                center=(anchor_x, anchor_y),
            )
        return work.resize((inner_w, inner_h), Image.Resampling.LANCZOS)

    all_frames: dict[str, list[tuple[Image.Image, Image.Image | None]]] = {}
    still_map: dict[str, int] = {}

    # 1. idle (24 frames)
    all_frames["idle"] = [
        (
            render_pose(
                expr="blink" if f in (17, 18, 19) else "normal",
                sx=1.0 - 0.015 * math.sin(2 * math.pi * f / 24),
                sy=1.0 + 0.025 * math.sin(2 * math.pi * f / 24),
            ),
            None,
        )
        for f in range(24)
    ]
    still_map["idle"] = 0

    # 2. idle-look (26 frames: tilt + turn around to back view & back)
    look_frames = []
    for f in range(26):
        if f < 6:
            t = f / 5
            look_frames.append((render_pose(tilt=6 * math.sin(t * math.pi * 0.5), turn_x=1.0 - 0.45 * (t ** 2)), None))
        elif f < 17:
            p = 2 * math.pi * (f - 6) / 11
            if f < 8:
                turn = 0.55 + 0.45 * ((f - 6) / 2)
            elif f > 14:
                turn = 1.0 - 0.45 * ((f - 14) / 2)
            else:
                turn = 1.0
            look_frames.append((render_pose(view="back", tilt=5 * math.sin(p), turn_x=turn, dy=0.45 * abs(math.sin(p))), None))
        else:
            t = (f - 17) / 8
            turn = 0.55 + 0.45 * min(1.0, t * 2.5)
            ex = "blink" if f in (21, 22) else "normal"
            look_frames.append((render_pose(expr=ex, tilt=-5 * math.sin(t * math.pi), turn_x=turn), None))
    all_frames["idle-look"] = look_frames
    still_map["idle-look"] = 0

    # 3. idle-wave (16 frames)
    wave_frames = []
    for f in range(16):
        p = 2 * math.pi * f / 16
        jump = max(0.0, math.sin(p * 2)) * 2.6
        b = render_pose(expr="happy", dy=jump, tilt=7 * math.sin(p * 2), sx=1.0 - 0.04 * (jump / 2.6), sy=1.0 + 0.04 * (jump / 2.6))
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        sp_r = (5 + 3.5 * abs(math.sin(p * 2))) * k
        draw_sparkle(ImageDraw.Draw(b), 20 * k, (26 - jump * 2.2) * k, sp_r, (255, 215, 95, 255))
        draw_sparkle(ImageDraw.Draw(ik), inner_w - 18 * k, (22 - jump * 2.2) * k, sp_r * 0.85, (255, 255, 255, 255))
        wave_frames.append((b, ik))
    all_frames["idle-wave"] = wave_frames
    still_map["idle-wave"] = 0

    # 4. idle-laptop (28 frames)
    lap_frames = []
    for f in range(28):
        p = 2 * math.pi * f / 14
        bob = 0.55 * abs(math.sin(p))
        b = render_pose(expr="blink" if f in (20, 21) else "normal", dy=bob, tilt=2.5 * math.sin(p * 0.5))
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        draw_laptop(b, ik, inner_w, inner_h, glow_phase=p, bounce=-bob)
        lap_frames.append((b, ik))
    all_frames["idle-laptop"] = lap_frames
    still_map["idle-laptop"] = 0

    # 5. thinking (24 frames)
    think_frames = []
    for f in range(24):
        p = 2 * math.pi * f / 24
        dy = 1.4 + 0.8 * math.sin(p)
        b = render_pose(expr="blink" if f in (12, 13) else "normal", dy=dy, tilt=6 * math.sin(p * 0.5))
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        di = ImageDraw.Draw(ik)
        dots = (f // 6) % 4
        for idx in range(dots):
            lift = 3 if idx == dots - 1 else 0
            di.ellipse([(12 + idx * 12) * k, (18 - lift) * k, (19 + idx * 12) * k, (25 - lift) * k], fill=(255, 255, 255, 255))
        think_frames.append((b, ik))
    all_frames["thinking"] = think_frames
    still_map["thinking"] = 0

    # 6. typing (12 frames)
    type_frames = []
    for f in range(12):
        p = 2 * math.pi * f / 6
        bob = 0.85 * abs(math.sin(p))
        b = render_pose(dy=bob, tilt=3.5 * math.sin(p), sx=1.03 if f % 3 == 0 else 1.0, sy=0.97 if f % 3 == 0 else 1.0)
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        draw_laptop(b, ik, inner_w, inner_h, glow_phase=p * 2, bounce=-bob)
        if f % 2 == 0:
            draw_sparkle(ImageDraw.Draw(ik), (22 + (f % 4) * 4) * k, (30 - (f % 3) * 5) * k, 5 * k, (255, 255, 255, 255))
        type_frames.append((b, ik))
    all_frames["typing"] = type_frames
    still_map["typing"] = 0

    # 7. music (16 frames)
    music_frames = []
    for f in range(16):
        p = 2 * math.pi * f / 16
        b = render_pose(expr="happy", dx=1.6 * math.sin(p), dy=1.2 * abs(math.sin(p * 2)), tilt=7 * math.sin(p))
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        di = ImageDraw.Draw(ik)
        draw_note(di, 18 * k, (32 - (f % 8) * 2) * k, 6.5 * k, (255, 255, 255, 255))
        draw_note(di, inner_w - 20 * k, (28 - ((f + 4) % 8) * 2) * k, 5.5 * k, (255, 255, 255, 255))
        music_frames.append((b, ik))
    all_frames["music"] = music_frames
    still_map["music"] = 0

    # 8. conducting (20 frames)
    cond_frames = []
    for f in range(20):
        p = 2 * math.pi * f / 20
        b = render_pose(expr="happy" if f % 10 < 6 else "normal", dy=1.6 * abs(math.sin(p * 2)), tilt=8 * math.sin(p))
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        di = ImageDraw.Draw(ik)
        draw_note(di, 18 * k, (30 - 7 * math.sin(p)) * k, 6.5 * k, (255, 255, 255, 255))
        draw_sparkle(di, inner_w - 18 * k, (24 - 6 * math.cos(p)) * k, 6.5 * k, (255, 255, 255, 255))
        cond_frames.append((b, ik))
    all_frames["conducting"] = cond_frames
    still_map["conducting"] = 0

    # 9. building (12 frames)
    bld_frames = []
    for f in range(12):
        p = 2 * math.pi * f / 12
        jump = abs(math.sin(p * 2)) * 2.0
        b = render_pose(dy=jump, tilt=4.5 * math.sin(p * 2), sx=1.05 - 0.08 * (jump / 2.0), sy=0.95 + 0.08 * (jump / 2.0))
        d = ImageDraw.Draw(b)
        draw_sparkle(d, 20 * k, (28 - (f % 4) * 4) * k, 6.5 * k, (255, 200, 80, 255))
        draw_sparkle(d, inner_w - 20 * k, (32 - ((f + 2) % 4) * 4) * k, 5.5 * k, (140, 225, 255, 255))
        bld_frames.append((b, Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))))
    all_frames["building"] = bld_frames
    still_map["building"] = 0

    # 10. error (16 frames)
    err_frames = []
    for f in range(16):
        shiver = (1.6 if f % 2 == 0 else -1.6) * (1.0 if f < 10 else 0.5)
        jump = 2.0 if f in (1, 2) else 0.5 * abs(math.sin(f))
        b = render_pose(expr="dizzy", dx=shiver, dy=jump, tilt=-shiver * 2.0)
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        d = ImageDraw.Draw(b)
        di = ImageDraw.Draw(ik)
        d.polygon([(24 * k, 22 * k), (18 * k, 34 * k), (30 * k, 34 * k)], fill=(110, 195, 255, 255))
        d.ellipse([18 * k, 29 * k, 30 * k, 39 * k], fill=(110, 195, 255, 255))
        di.rounded_rectangle([inner_w - 22 * k, 12 * k, inner_w - 15 * k, 30 * k], radius=max(1, int(3 * k)), fill=(255, 255, 255, 255))
        di.ellipse([inner_w - 22 * k, 34 * k, inner_w - 15 * k, 41 * k], fill=(255, 255, 255, 255))
        err_frames.append((b, ik))
    all_frames["error"] = err_frames
    still_map["error"] = 2

    # 11. happy (24 frames)
    happy_frames = []
    for f in range(24):
        p = 2 * math.pi * f / 12
        jump = max(0.0, math.sin(p)) * 3.8
        sx = 1.07 if jump < 0.3 else 0.94
        sy = 0.93 if jump < 0.3 else 1.06
        b = render_pose(expr="happy", dy=jump, sx=sx, sy=sy, tilt=5 * math.sin(p * 0.5))
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        draw_heart(ImageDraw.Draw(b), 20 * k, (26 - jump * 2.0) * k, 7.0 * k, (255, 115, 145, 255))
        draw_sparkle(ImageDraw.Draw(ik), inner_w - 19 * k, (20 - jump * 1.8) * k, 7.0 * k, (255, 255, 255, 255))
        happy_frames.append((b, ik))
    all_frames["happy"] = happy_frames
    still_map["happy"] = 4

    # 12. notification (16 frames)
    notif_frames = []
    for f in range(16):
        p = 2 * math.pi * f / 16
        jump = max(0.0, math.sin(p * 2)) * 2.8
        b = render_pose(expr="happy" if jump > 1.2 else "normal", dy=jump, tilt=4.5 * math.sin(p))
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        di = ImageDraw.Draw(ik)
        ny = (12 - jump * 1.8) * k
        di.rounded_rectangle([18 * k, ny, 25 * k, ny + 18 * k], radius=max(1, int(3 * k)), fill=(255, 255, 255, 255))
        di.ellipse([18 * k, ny + 22 * k, 25 * k, ny + 29 * k], fill=(255, 255, 255, 255))
        notif_frames.append((b, ik))
    all_frames["notification"] = notif_frames
    still_map["notification"] = 0

    # 13. compacting (20 frames)
    comp_frames = []
    for f in range(20):
        p = 2 * math.pi * f / 20
        sq = 0.5 * (1 - math.cos(p * 2))
        b = render_pose(expr="dizzy" if sq > 0.6 else "normal", sx=1.0 + 0.14 * sq, sy=1.0 - 0.14 * sq)
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        if sq > 0.5:
            di = ImageDraw.Draw(ik)
            draw_sparkle(di, 20 * k, 38 * k, 6.0 * k, (255, 255, 255, 255))
            draw_sparkle(di, inner_w - 20 * k, 38 * k, 6.0 * k, (255, 255, 255, 255))
        comp_frames.append((b, ik))
    all_frames["compacting"] = comp_frames
    still_map["compacting"] = 3

    # 14. sleeping (24 frames)
    sleep_frames = []
    for f in range(24):
        p = 2 * math.pi * f / 24
        b = render_pose(expr="sleep", sx=1.03 - 0.02 * math.sin(p), sy=0.96 + 0.03 * math.sin(p), tilt=-3 + 1.2 * math.sin(p))
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        di = ImageDraw.Draw(ik)
        p1 = (f % 24) / 24.0
        p2 = ((f + 12) % 24) / 24.0
        draw_z(di, (20 + p1 * 8) * k, (42 - p1 * 28) * k, (5.0 + p1 * 2.5) * k, (255, 255, 255, 255))
        draw_z(di, (28 + p2 * 8) * k, (42 - p2 * 28) * k, (4.5 + p2 * 2.5) * k, (255, 255, 255, 255))
        sleep_frames.append((b, ik))
    all_frames["sleeping"] = sleep_frames
    still_map["sleeping"] = 0

    # 15. waking (14 frames)
    wake_frames = []
    for f in range(14):
        if f < 5:
            t = f / 4
            ex, sx, sy, dy = "sleep", 1.03 - 0.08 * t, 0.95 + 0.14 * t, 0.5 * t
        elif f < 10:
            t = (f - 5) / 4
            ex, sx, sy, dy = "blink", 0.95 + 0.05 * t, 1.09 - 0.09 * t, 0.5
        else:
            ex, sx, sy, dy = "normal", 1.0, 1.0, 0.0
        b = render_pose(expr=ex, sx=sx, sy=sy, dy=dy)
        ik = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
        if f >= 10:
            draw_sparkle(ImageDraw.Draw(ik), inner_w - 20 * k, 24 * k, 6.5 * k, (255, 255, 255, 255))
        wake_frames.append((b, ik))
    all_frames["waking"] = wake_frames
    still_map["waking"] = 0

    # 16. poke-left (10 frames)
    poke_l = []
    for f in range(10):
        amp = math.sin(math.pi * f / 9)
        b = render_pose(expr="dizzy" if f in (2, 3, 4) else "blink", dx=1.6 * amp, sx=1.0 + 0.07 * amp, sy=1.0 - 0.07 * amp, tilt=-10 * amp)
        if f in (2, 3, 4, 5):
            draw_heart(ImageDraw.Draw(b), inner_w - 20 * k, 26 * k, 6.0 * k, (255, 130, 160, 255))
        poke_l.append((b, Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))))
    all_frames["poke-left"] = poke_l
    still_map["poke-left"] = 0

    # 17. poke-right (10 frames)
    poke_r = []
    for f in range(10):
        amp = math.sin(math.pi * f / 9)
        b = render_pose(expr="dizzy" if f in (2, 3, 4) else "blink", dx=-1.6 * amp, sx=1.0 + 0.07 * amp, sy=1.0 - 0.07 * amp, tilt=10 * amp)
        if f in (2, 3, 4, 5):
            draw_heart(ImageDraw.Draw(b), 20 * k, 26 * k, 6.0 * k, (255, 130, 160, 255))
        poke_r.append((b, Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))))
    all_frames["poke-right"] = poke_r
    still_map["poke-right"] = 0

    # 18. tickle (16 frames)
    tickle_frames = []
    for f in range(16):
        p = 2 * math.pi * f / 4
        b = render_pose(expr="happy", dx=1.4 * math.sin(p), dy=1.6 * abs(math.sin(p * 0.5)), tilt=9 * math.sin(p), sx=1.05, sy=0.95)
        d = ImageDraw.Draw(b)
        draw_heart(d, 19 * k, (28 - (f % 4) * 4) * k, 6.5 * k, (255, 115, 150, 255))
        draw_heart(d, inner_w - 19 * k, (24 - ((f + 2) % 4) * 4) * k, 6.5 * k, (255, 115, 150, 255))
        tickle_frames.append((b, Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))))
    all_frames["tickle"] = tickle_frames
    still_map["tickle"] = 0

    # 19. drag (12 frames)
    drag_frames = []
    for f in range(12):
        p = 2 * math.pi * f / 12
        drag_frames.append(
            (render_pose(expr="dizzy", dx=1.4 * math.sin(p), dy=3.4 + 0.5 * math.cos(p * 2), tilt=10 * math.sin(p), sx=0.95, sy=1.05), None)
        )
    all_frames["drag"] = drag_frames
    still_map["drag"] = 0

    sprites_dir.mkdir(parents=True, exist_ok=True)
    sheets_meta: dict[str, dict] = {}
    sheets_urls: dict[str, dict] = {}
    manifest_states: dict[str, dict] = {}

    for name, frames_list in all_frames.items():
        n = len(frames_list)
        rows = math.ceil(n / COLS)
        sb = Image.new("RGBA", (COLS * cell_w, rows * cell_h), (0, 0, 0, 0))
        si = Image.new("RGBA", (COLS * cell_w, rows * cell_h), (0, 0, 0, 0))
        for i, (b_img, i_img) in enumerate(frames_list):
            col, row = i % COLS, i // COLS
            ox = col * cell_w + gutter_px
            oy = row * cell_h + gutter_px
            sb.alpha_composite(b_img, (ox, oy))
            if i_img is not None:
                si.alpha_composite(i_img, (ox, oy))

        body_bytes = quantize_png_bytes(sb)
        ink_bytes = quantize_png_bytes(si)
        body_file = f"{name}_body.png"
        ink_file = f"{name}_ink.png"
        (sprites_dir / body_file).write_bytes(body_bytes)
        (sprites_dir / ink_file).write_bytes(ink_bytes)

        sheets_meta[name] = {"frames": n, "box": LOGICAL_BOX, "still": still_map[name]}
        sheets_urls[name] = {
            "body": "data:image/png;base64," + base64.b64encode(body_bytes).decode("ascii"),
            "ink": "data:image/png;base64," + base64.b64encode(ink_bytes).decode("ascii"),
        }
        manifest_states[name] = {
            "frames": n,
            "still": still_map[name],
            "rows": rows,
            "body": body_file,
            "ink": ink_file,
        }

    manifest = {
        "name": "hanni-chibi",
        "version": "1.0.0",
        "frameMs": FRAME_MS,
        "columns": COLS,
        "logicalBox": LOGICAL_BOX,
        "logicalGutter": GUTTER,
        "scale": scale,
        "innerWidth": inner_w,
        "innerHeight": inner_h,
        "cellWidth": cell_w,
        "cellHeight": cell_h,
        "gutterPx": gutter_px,
        "states": manifest_states,
    }
    (sprites_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    if antigravity_js is not None:
        antigravity_js.parent.mkdir(parents=True, exist_ok=True)
        js_text = "\n".join([
            "(function (root, factory) {",
            '  if (typeof module === "object" && module.exports) module.exports = factory();',
            "  else root.__agCsCrabAssets = factory();",
            '})(typeof globalThis !== "undefined" ? globalThis : window, function () {',
            "// Custom Chibi Hanni 19-state sprite sheets (generated by hanni-agent-pet/tools/build_sprites.py).",
            f"const CRAB_FRAME_MS = {FRAME_MS};",
            f"const CRAB_GUTTER = {GUTTER};",
            "const CRAB_SHEETS = " + json.dumps(sheets_meta, indent=2) + ";",
            "const CRAB_SHEET_URLS = " + json.dumps(sheets_urls, indent=2) + ";",
            "return { CRAB_FRAME_MS, CRAB_GUTTER, CRAB_SHEETS, CRAB_SHEET_URLS };",
            "});",
            "",
        ])
        antigravity_js.write_text(js_text, encoding="utf-8")

    if preview_dir is not None:
        preview_dir.mkdir(parents=True, exist_ok=True)
        build_previews(all_frames, inner_w, inner_h, preview_dir)

    return manifest


def _load_font(size: int):
    for cand in ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(cand, size)
        except Exception:
            pass
    return ImageFont.load_default()


def build_previews(all_frames: dict, inner_w: int, inner_h: int, preview_dir: Path):
    font = _load_font(15)
    title_font = _load_font(20)

    # 1. Clean contact sheet (10 signature states on warm light + dark split cards)
    picks = [
        ("idle", 0), ("blink", 18), ("back view", 11), ("thinking", 18), ("typing", 2),
        ("happy", 3), ("music", 4), ("sleeping", 6), ("poke", 3), ("error", 2),
    ]
    source_keys = {
        "blink": "idle",
        "back view": "idle-look",
        "poke": "poke-left",
    }
    cols_p, rows_p = 5, 2
    card_w, card_h = inner_w + 24, inner_h + 44
    pad = 16
    sheet_w = cols_p * card_w + (cols_p + 1) * pad
    sheet_h = rows_p * card_h + (rows_p + 1) * pad + 56
    canvas = Image.new("RGBA", (sheet_w, sheet_h), (245, 242, 235, 255))
    draw = ImageDraw.Draw(canvas)
    draw.text((pad + 4, 16), "Hanni Agent Pet  ·  19-State Chibi Sprite Pack Preview", fill=(45, 38, 34, 255), font=title_font)

    for idx, (label, frame_idx) in enumerate(picks):
        r_i, c_i = divmod(idx, cols_p)
        x0 = pad + c_i * (card_w + pad)
        y0 = 56 + pad + r_i * (card_h + pad)
        is_dark = (idx % 2 == 1)
        bg_col = (34, 36, 42, 255) if is_dark else (255, 253, 249, 255)
        border_col = (60, 64, 74, 255) if is_dark else (225, 218, 206, 255)
        ink_rgb = (210, 218, 232) if is_dark else (105, 96, 88)
        text_col = (224, 224, 228, 255) if is_dark else (72, 62, 56, 255)
        draw.rounded_rectangle([x0, y0, x0 + card_w, y0 + card_h], radius=14, fill=bg_col, outline=border_col, width=2)
        key = source_keys.get(label, label)
        b_img, i_img = all_frames[key][frame_idx]
        comp = composite_ink(b_img, i_img, ink_rgb=ink_rgb)
        canvas.alpha_composite(comp, (x0 + 12, y0 + 8))
        tb = draw.textbbox((0, 0), label, font=font)
        tw = tb[2] - tb[0]
        draw.text((x0 + (card_w - tw) / 2, y0 + card_h - 28), label, fill=text_col, font=font)

    canvas.convert("RGB").save(preview_dir / "hanni_preview.png", optimize=True)

    # 2. Animated GIF showcasing 6 iconic states side-by-side in one wide banner!
    demo_states = [
        ("idle", "idle"),
        ("idle-look", "look"),
        ("typing", "typing"),
        ("thinking", "thinking"),
        ("happy", "happy"),
        ("sleeping", "sleep"),
    ]
    tile_w, tile_h = 136, 152
    gif_w = len(demo_states) * tile_w + (len(demo_states) + 1) * 10
    gif_h = tile_h + 24
    gif_frames = []
    label_font = _load_font(13)
    for t in range(48):
        bg = Image.new("RGBA", (gif_w, gif_h), (28, 30, 36, 255))
        d = ImageDraw.Draw(bg)
        for i, (skey, slabel) in enumerate(demo_states):
            flist = all_frames[skey]
            b_img, i_img = flist[t % len(flist)]
            comp = composite_ink(b_img, i_img, ink_rgb=(218, 224, 236))
            comp_s = comp.resize((120, 114), Image.Resampling.LANCZOS)
            tx = 10 + i * (tile_w + 10)
            ty = 12
            d.rounded_rectangle([tx, ty, tx + tile_w, ty + tile_h], radius=12, fill=(40, 43, 52, 255), outline=(64, 68, 82, 255), width=1)
            bg.alpha_composite(comp_s, (tx + 8, ty + 8))
            tb = d.textbbox((0, 0), slabel, font=label_font)
            d.text((tx + (tile_w - (tb[2] - tb[0])) / 2, ty + tile_h - 23), slabel, fill=(215, 220, 232, 255), font=label_font)
        gif_frames.append(bg.convert("P", palette=Image.Palette.ADAPTIVE, colors=200))

    gif_frames[0].save(
        preview_dir / "hanni_demo.gif",
        save_all=True,
        append_images=gif_frames[1:],
        duration=FRAME_MS,
        loop=0,
        optimize=True,
    )


def main():
    parser = argparse.ArgumentParser(description="Build 19-state chibi sprite sheets for Hanni Agent Pet.")
    parser.add_argument("--front", type=Path, default=REPO_ROOT / "assets/source/hanni_front.png", help="Front view image path")
    parser.add_argument("--back", type=Path, default=REPO_ROOT / "assets/source/hanni_back.png", help="Optional back view image path (defaults to mirrored front if absent)")
    parser.add_argument("--sheet", type=Path, default=None, help="Optional side-by-side front+back image (left=front, right=back)")
    parser.add_argument("--auto-cutout", action="store_true", help="Remove exterior white background automatically")
    parser.add_argument("--eye-preset", choices=("hanni", "none"), default="hanni", help="Use 'none' for custom non-Hanni chibi characters")
    parser.add_argument("--scale", type=int, default=4, help="PNG pixels per logical unit (default: 4 -> 152x144 inner px)")
    parser.add_argument("--sprites-dir", type=Path, default=REPO_ROOT / "assets/sprites")
    parser.add_argument("--antigravity-js", type=Path, default=REPO_ROOT / "adapters/antigravity/crab-assets-hanni.js")
    parser.add_argument("--preview-dir", type=Path, default=REPO_ROOT / "assets/preview")
    parser.add_argument("--skip-preview", action="store_true")
    args = parser.parse_args()

    if args.sheet is not None:
        raw = Image.open(args.sheet).convert("RGBA")
        w, h = raw.size
        front = raw.crop((0, 0, w // 2, h))
        back = raw.crop((w // 2, 0, w, h))
        if args.auto_cutout:
            front = cutout_white_bg(front)
            back = cutout_white_bg(back)
    else:
        front = Image.open(args.front).convert("RGBA")
        if args.auto_cutout:
            front = cutout_white_bg(front)
        if args.back and args.back.exists():
            back = Image.open(args.back).convert("RGBA")
            if args.auto_cutout:
                back = cutout_white_bg(back)
        else:
            back = front.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    manifest = generate_all(
        front,
        back,
        eye_preset=args.eye_preset,
        scale=args.scale,
        sprites_dir=args.sprites_dir,
        antigravity_js=args.antigravity_js,
        preview_dir=None if args.skip_preview else args.preview_dir,
    )
    total_png = sum(p.stat().st_size for p in args.sprites_dir.glob("*.png"))
    js_size = args.antigravity_js.stat().st_size if args.antigravity_js.exists() else 0
    print(f"Built {len(manifest['states'])} states -> {args.sprites_dir} ({total_png / 1024:.1f} KB PNGs)")
    print(f"Built Antigravity bundle -> {args.antigravity_js} ({js_size / 1024:.1f} KB)")
    if not args.skip_preview:
        print(f"Built previews -> {args.preview_dir}")


if __name__ == "__main__":
    main()
