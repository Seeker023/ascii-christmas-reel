"""Cinema-grade Realism Micro-ASCII Instagram Reel v3 (1080x1920, 30 FPS).

Pipeline:
  - Drives studio-lit hero photography (hero_envelope.jpg, hero_rose.jpg) through
    an ultra-dense true-color micro-ASCII mosaic (270 x 320 grid, 4x6 px cells =
    86,400 glyphs per frame).
  - Keeps the lush layered micro-ASCII Christmas tree with fairy-light bloom.
  - Adds aged parchment card craft (vignette, fiber grain, drop shadow, filigree,
    serif typography, and warm light-sweep shimmer).
  - Bridges the letter into the living rose with a 6,500-particle spiral vortex.

Usage:
    python christmas_reel_v3.py --preview   # Save 6 keyframe PNGs to preview_v3/
    python christmas_reel_v3.py             # Render full silent H.264 MP4
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Canvas & Crisp Readable ASCII Grid (1080 x 1920 exact)
# ---------------------------------------------------------------------------
WIDTH = 1080
HEIGHT = 1920
CELL_W = 8
CELL_H = 12
COLS = WIDTH // CELL_W     # 135
ROWS = HEIGHT // CELL_H    # 160
FPS = 30
DURATION_SEC = 17.5
TOTAL_FRAMES = int(round(FPS * DURATION_SEC))

BG_RGB = np.array([3, 3, 10], dtype=np.float32)  # Deep velvet midnight

# Scene timings (seconds)
T_TREE_END = 3.0
T_PAN_END = 5.2
T_OPEN_END = 6.9
T_LETTER_END = 11.0
T_DISSOLVE_END = 13.8

# Exact letter copy
LETTER_LINE_1 = "Merry Christmas"
LETTER_LINE_2 = "Heroine of My Nightmares"

# Bottom VS Code-style live editor panel
EDITOR_ENABLED = True
EDITOR_TOP_Y = 1350        # Animation occupies y=0..1350, editor sits cleanly at y=1350..1920
EDITOR_HEIGHT = HEIGHT - EDITOR_TOP_Y  # 570 px
EDITOR_TAB_H = 44
EDITOR_STATUS_H = 30
EDITOR_LINE_H = 26

EDITOR_CODE_LINES: tuple[str, ...] = (
    "import cv2, numpy as np",
    "from PIL import Image, ImageDraw",
    "",
    "# 1. Snowy ASCII Christmas tree",
    "COLS, ROWS = 135, 160  # crisp 8x12 glyphs",
    "tree = build_evergreen(tiers=7, lights=True)",
    "snow = spawn_snowflakes(count=150)",
    "render_star(crown=(20, 67), pulse=True)",
    "",
    "# 2. Pan down to studio linen envelope",
    "env_rgb, env_lum = load_ascii('hero_envelope.jpg')",
    "pan = ease_in_out_cubic((t - 3.0) / 2.2)",
    "canvas.blit_ascii(env_rgb, env_lum, top=88)",
    "",
    "# 3. Smooth flap unfold & card slide",
    "flap_open = smoothstep((t - 5.2) / 1.2)",
    "draw_lifted_flap(env, angle=flap_open)",
    "card_y = lerp(start_y, target_y, ease_out(t))",
    "",
    "# 4. Antique parchment letter reveal",
    "TITLE = 'Merry Christmas'",
    "SUB   = 'Heroine of My Nightmares'",
    "card = render_parchment(vignette=0.19, filigree=True)",
    "typewriter(card, TITLE, SUB, progress=p)",
    "composite_with_shadow(frame, card, pocket_y)",
    "",
    "# 5. Fade to dark & grow the ASCII rose",
    "fade_letter_and_envelope(t, duration=0.8)",
    "grow_stem(rose, from_bottom=True, ease=cubic)",
    "bloom_petals_radially(rose, center=(60, 67))",
    "",
    "# 6. Living velvet crimson ASCII rose",
    "rose_rgb, rose_lum = load_ascii('hero_rose.jpg')",
    "shimmer = np.sin(xx*0.064 + yy*0.036 - local*1.65)",
    "canvas.blit_ascii(rose_rgb * shimmer, rose_lum)",
    "frame = draw_bokeh(frame, mode='rose', alpha=0.55)",
    "frame = apply_bloom(frame, threshold=148, k=0.22)",
    "pipe_to_ffmpeg(frame, fps=30, codec='libx264')",
)

# Luminance ramp for photorealistic micro-ASCII conversion
ASCII_RAMP = " .,:;-=+*#%@"
EXTRA_CHARS = "/\\|^~_'\"`!()[]{}<>?0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
GLYPH_CHARS = sorted(set(ASCII_RAMP + EXTRA_CHARS))
CHAR_TO_ID = {ch: i for i, ch in enumerate(GLYPH_CHARS)}
RAMP_IDS = np.array([CHAR_TO_ID[ch] for ch in ASCII_RAMP], dtype=np.int32)
SPACE_ID = CHAR_TO_ID[" "]

OUT_DIR = Path(__file__).resolve().parent
ASSETS_DIR = OUT_DIR / "assets"
ENVELOPE_IMG_PATH = ASSETS_DIR / "hero_envelope.jpg"
ROSE_IMG_PATH = ASSETS_DIR / "hero_rose.jpg"
DEFAULT_OUT_MP4 = OUT_DIR / "merry_christmas_reel_v3.mp4"


# ---------------------------------------------------------------------------
# Easing Helpers
# ---------------------------------------------------------------------------
def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if x < lo else (hi if x > hi else x)


def smoothstep(t: float) -> float:
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out_cubic(t: float) -> float:
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_cubic(t: float) -> float:
    t = clamp(t)
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - ((-2.0 * t + 2.0) ** 3) / 2.0


# ---------------------------------------------------------------------------
# Fonts & Vectorized Atlas
# ---------------------------------------------------------------------------
def find_font(candidates: tuple[str, ...], size: int) -> ImageFont.FreeTypeFont:
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def build_glyph_atlas(font: ImageFont.FreeTypeFont) -> np.ndarray:
    """Float32 alpha masks of shape (num_glyphs, CELL_H, CELL_W) in [0, 1]."""
    atlas = np.zeros((len(GLYPH_CHARS), CELL_H, CELL_W), dtype=np.float32)
    for idx, ch in enumerate(GLYPH_CHARS):
        if ch == " ":
            continue
        img = Image.new("L", (CELL_W, CELL_H), 0)
        draw = ImageDraw.Draw(img)
        bbox = draw.textbbox((0, 0), ch, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        x = (CELL_W - tw) // 2 - bbox[0]
        y = (CELL_H - th) // 2 - bbox[1]
        draw.text((x, y), ch, fill=255, font=font)
        atlas[idx] = np.asarray(img, dtype=np.float32) / 255.0
    return atlas


class MicroCanvas:
    """Ultra-dense 270x320 character + RGB canvas rendered cleanly to 1080x1920."""

    def __init__(self) -> None:
        self.chars = np.full((ROWS, COLS), SPACE_ID, dtype=np.int32)
        self.fg = np.zeros((ROWS, COLS, 3), dtype=np.float32)
        self.bg = np.broadcast_to(BG_RGB, (ROWS, COLS, 3)).copy()

    def clear(self) -> None:
        self.chars.fill(SPACE_ID)
        self.fg.fill(0.0)
        self.bg[:] = BG_RGB

    def put(self, r: int, c: int, ch: str, fg: tuple[float, float, float]) -> None:
        if 0 <= r < ROWS and 0 <= c < COLS:
            self.chars[r, c] = CHAR_TO_ID.get(ch, SPACE_ID)
            self.fg[r, c, 0] = fg[0]
            self.fg[r, c, 1] = fg[1]
            self.fg[r, c, 2] = fg[2]

    def blit_image_ascii(
        self,
        rgb_grid: np.ndarray,
        lum_grid: np.ndarray,
        top_r: int,
        left_c: int,
        alpha_mask: np.ndarray | None = None,
        brightness: float = 1.0,
        bg_tint: float = 0.24,
        phrase_grid: np.ndarray | None = None,
    ) -> None:
        """Blit a pre-sampled true-color image directly onto the micro-ASCII canvas."""
        gh, gw = lum_grid.shape
        r0 = max(0, top_r)
        c0 = max(0, left_c)
        r1 = min(ROWS, top_r + gh)
        c1 = min(COLS, left_c + gw)
        if r1 <= r0 or c1 <= c0:
            return

        sr0, sc0 = r0 - top_r, c0 - left_c
        sr1, sc1 = sr0 + (r1 - r0), sc0 + (c1 - c0)

        sub_rgb = rgb_grid[sr0:sr1, sc0:sc1] * brightness
        sub_lum = np.clip(lum_grid[sr0:sr1, sc0:sc1] * brightness, 0.0, 1.0)
        r_idx = np.rint(sub_lum * (len(RAMP_IDS) - 1)).astype(np.int32)
        c_ids = RAMP_IDS[r_idx]

        active = sub_lum > 0.055
        if alpha_mask is not None:
            active &= alpha_mask[sr0:sr1, sc0:sc1]

        dst_c = self.chars[r0:r1, c0:c1]
        dst_fg = self.fg[r0:r1, c0:c1]
        dst_bg = self.bg[r0:r1, c0:c1]

        if phrase_grid is not None:
            dst_c[active] = phrase_grid[r0:r1, c0:c1][active]
        else:
            dst_c[active] = c_ids[active]
        # Crisp high-contrast symbols sitting over near-pure dark navy/black
        dst_fg[active] = np.clip(sub_rgb[active] * 1.75, 0.0, 255.0)
        dst_bg[active] = np.clip(sub_rgb[active] * bg_tint, 0.0, 255.0)

    def render(self, atlas: np.ndarray) -> np.ndarray:
        masks = atlas[self.chars]  # (ROWS, COLS, CELL_H, CELL_W)
        masks_t = masks.transpose(0, 2, 1, 3)[..., None]
        frame = self.bg[:, None, :, None, :] * (1.0 - masks_t) + self.fg[:, None, :, None, :] * masks_t
        return np.clip(frame.reshape(HEIGHT, WIDTH, 3), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Hero Photo Loaders
# ---------------------------------------------------------------------------
def load_cropped_envelope(target_w_cols: int = 196) -> tuple[np.ndarray, np.ndarray, int, int]:
    """Load studio-lit hero_envelope.jpg cropped tightly to the envelope body."""
    bgr = cv2.imread(str(ENVELOPE_IMG_PATH))
    if bgr is None:
        raise FileNotFoundError(f"Missing hero envelope image: {ENVELOPE_IMG_PATH}")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    ys, xs = np.where(gray > 14)
    x1, x2 = int(xs.min()), int(xs.max())
    y1, y2 = int(ys.min()), int(ys.max())
    crop = rgb[y1:y2 + 1, x1:x2 + 1]
    ch, cw = crop.shape[:2]
    # Account for CELL_W/CELL_H ratio (4/6) so proportions stay exact!
    target_h_rows = int(round((ch / cw) * target_w_cols * (CELL_W / CELL_H)))
    small = cv2.resize(crop, (target_w_cols, target_h_rows), interpolation=cv2.INTER_AREA).astype(np.float32)
    lum = (0.299 * small[..., 0] + 0.587 * small[..., 1] + 0.114 * small[..., 2]) / 255.0
    # Mild contrast boost so linen weave & glossy heart seal gleam richly
    lum = np.clip((lum - 0.04) / 0.90, 0.0, 1.0)
    return small, lum, target_h_rows, target_w_cols


def load_hero_rose() -> tuple[np.ndarray, np.ndarray]:
    """Load studio-lit hero_rose.jpg sized to fit the 270x320 micro-ASCII canvas."""
    bgr = cv2.imread(str(ROSE_IMG_PATH))
    if bgr is None:
        raise FileNotFoundError(f"Missing hero rose image: {ROSE_IMG_PATH}")
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    # Resize preserving aspect cleanly onto 1080x1920 -> downsample to (ROWS, COLS)
    small = cv2.resize(rgb, (COLS, ROWS), interpolation=cv2.INTER_AREA).astype(np.float32)
    lum = (0.299 * small[..., 0] + 0.587 * small[..., 1] + 0.114 * small[..., 2]) / 255.0
    # Clean pure black noise floor so background stays velvety #03030A
    small[lum < 0.04] = 0.0
    lum = np.clip(np.where(lum < 0.04, 0.0, (lum - 0.03) / 0.88), 0.0, 1.0)
    return small, lum


# ---------------------------------------------------------------------------
# Optical Bloom, Volumetric Light Rays & Bokeh
# ---------------------------------------------------------------------------
def apply_bloom(frame: np.ndarray, threshold: int = 122, strength: float = 0.48) -> np.ndarray:
    arr = frame.astype(np.float32)
    lum = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
    mask = np.clip((lum - threshold) / (255.0 - threshold), 0.0, 1.0)[..., None]
    bright = arr * mask
    s1 = cv2.resize(bright, (WIDTH // 4, HEIGHT // 4), interpolation=cv2.INTER_AREA)
    b1 = cv2.GaussianBlur(s1, (0, 0), sigmaX=4.5)
    b2 = cv2.GaussianBlur(s1, (0, 0), sigmaX=13.0)
    glow = cv2.resize(b1 * 0.62 + b2 * 0.58, (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR)
    return np.clip(arr + glow * strength, 0, 255).astype(np.uint8)


def add_volumetric_gold_rays(frame: np.ndarray, origin_x: int, origin_y: int, strength: float, t: float) -> np.ndarray:
    """Warm soft upward light cone spilling out of the open envelope."""
    if strength <= 0.02:
        return frame
    sw, sh = WIDTH // 4, HEIGHT // 4
    ox, oy = origin_x / 4.0, origin_y / 4.0
    yy, xx = np.ogrid[:sh, :sw]
    dx = xx - ox
    dy = oy - yy  # positive upward
    valid = dy > -6.0
    angle = np.arctan2(dx, np.maximum(dy, 1.0))
    dist = np.sqrt(dx * dx + np.maximum(dy, 0.0) ** 2)
    cone = np.exp(-(angle ** 2) * 3.2) * np.exp(-dist / 110.0)
    # Soft drifting volumetric shafts
    rays = 0.68 + 0.32 * np.sin(angle * 11.0 + t * 1.4) * np.cos(angle * 6.0 - t * 0.9)
    field = np.where(valid, cone * rays, 0.0) * strength
    field_full = cv2.resize(field.astype(np.float32), (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR)[..., None]
    gold = np.array([255.0, 206.0, 122.0], dtype=np.float32)
    return np.clip(frame.astype(np.float32) + field_full * gold * 0.56, 0, 255).astype(np.uint8)


def draw_bokeh(frame: np.ndarray, bokeh: dict[str, np.ndarray], t: float, mode: str, intensity: float) -> np.ndarray:
    if intensity <= 0.02:
        return frame
    overlay = np.zeros((HEIGHT // 2, WIDTH // 2, 3), dtype=np.float32)
    for i in range(len(bokeh["x"])):
        y = ((bokeh["y"][i] + t * bokeh["vy"][i]) % HEIGHT) * 0.5
        x = ((bokeh["x"][i] + math.sin(t * bokeh["freq"][i] + bokeh["phase"][i]) * bokeh["amp"][i]) % WIDTH) * 0.5
        rad = int(bokeh["rad"][i])
        a = float(bokeh["alpha"][i]) * intensity
        if mode == "rose":
            ct = float(bokeh["tint"][i])
            col = ((180.0 + 75.0 * ct) * a, (16.0 + 52.0 * ct) * a, (44.0 + 58.0 * ct) * a)
        else:
            col = (202.0 * a, 214.0 * a, 244.0 * a)
        cv2.circle(overlay, (int(x), int(y)), rad, col, -1, lineType=cv2.LINE_AA)
    overlay = cv2.GaussianBlur(overlay, (0, 0), sigmaX=7.5)
    glow = cv2.resize(overlay, (WIDTH, HEIGHT), interpolation=cv2.INTER_LINEAR)
    return np.clip(frame.astype(np.float32) + glow, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# Procedural Tree, Snow, Stars & Sparkles (scaled cleanly to 270 x 320)
# ---------------------------------------------------------------------------
def build_stars(rng: np.random.Generator, count: int = 120) -> dict[str, np.ndarray]:
    return {
        "r": rng.integers(2, ROWS - 6, count),
        "c": rng.integers(2, COLS - 2, count),
        "phase": rng.uniform(0, 2 * math.pi, count).astype(np.float32),
        "freq": rng.uniform(0.9, 2.8, count).astype(np.float32),
        "ch": np.array(rng.choice([".", "+", "*", "'"], count, p=[0.64, 0.18, 0.10, 0.08])),
    }


def build_snow(rng: np.random.Generator, count: int = 150) -> dict[str, np.ndarray]:
    return {
        "x": rng.uniform(0, COLS, count).astype(np.float32),
        "y": rng.uniform(0, ROWS, count).astype(np.float32),
        "vy": rng.uniform(4.5, 13.0, count).astype(np.float32),
        "amp": rng.uniform(0.8, 2.6, count).astype(np.float32),
        "freq": rng.uniform(0.4, 1.2, count).astype(np.float32),
        "phase": rng.uniform(0, 2 * math.pi, count).astype(np.float32),
        "ch": np.array(rng.choice([".", "*", "+", "'", ","], count, p=[0.42, 0.24, 0.14, 0.12, 0.08])),
        "bright": rng.uniform(0.30, 0.98, count).astype(np.float32),
    }


def build_bokeh(rng: np.random.Generator, count: int = 26) -> dict[str, np.ndarray]:
    return {
        "x": rng.uniform(0, WIDTH, count).astype(np.float32),
        "y": rng.uniform(0, HEIGHT, count).astype(np.float32),
        "vy": rng.uniform(22.0, 62.0, count).astype(np.float32),
        "amp": rng.uniform(16.0, 50.0, count).astype(np.float32),
        "freq": rng.uniform(0.35, 0.95, count).astype(np.float32),
        "phase": rng.uniform(0, 2 * math.pi, count).astype(np.float32),
        "rad": rng.integers(5, 17, count),
        "alpha": rng.uniform(0.18, 0.44, count).astype(np.float32),
        "tint": rng.uniform(0.0, 1.0, count).astype(np.float32),
    }


def build_tree(rng: np.random.Generator) -> tuple[list[dict], list[dict]]:
    """Rich 7-tier crisp ASCII evergreen pine tree for 135x160 grid."""
    cx = COLS // 2
    cells: list[dict] = []
    lights: list[dict] = []
    occupied: set[tuple[int, int]] = set()

    tiers = [
        (23, 39, 3, 16),
        (34, 54, 8, 25),
        (48, 70, 13, 34),
        (62, 87, 18, 42),
        (78, 105, 23, 49),
        (95, 123, 28, 55),
        (113, 136, 33, 60),
    ]
    palette = [
        (255, 60, 92),    # ruby
        (255, 214, 102),  # warm gold
        (134, 232, 255),  # ice cyan
        (255, 244, 216),  # warm ivory
        (255, 134, 166),  # rose
    ]
    for tier_idx, (r_top, r_bot, w_top, w_bot) in enumerate(tiers):
        span = max(1, r_bot - r_top)
        for r in range(r_top, r_bot + 1):
            t = (r - r_top) / span
            half_w = w_top + (w_bot - w_top) * (t ** 0.90)
            for c in range(int(cx - half_w - 3), int(cx + half_w + 4)):
                dx = c - cx
                adx = abs(dx)
                scallop = 1.8 * math.sin(adx * 0.55 + tier_idx * 1.1) + 0.8 * math.cos(adx * 1.1)
                if adx > half_w + (scallop * 0.55 if t > 0.68 else 0.0):
                    continue
                if (r, c) in occupied:
                    continue
                if adx > half_w - 2.2 and rng.random() < 0.22:
                    continue
                occupied.add((r, c))

                nx = dx / max(half_w, 1.0)
                shade = clamp(0.32 + 0.52 * (1.0 - abs(nx)) * 0.7 + 0.35 * t + float(rng.uniform(-0.14, 0.14)))
                is_tip = adx >= half_w - 2.0
                is_bot = t > 0.84

                if (is_tip or is_bot) and rng.random() < 0.26:
                    ch = str(rng.choice(["*", ".", "+", "~", "'"]))
                    col = (218.0 + 30.0 * shade, 228.0 + 24.0 * shade, 248.0)
                    kind = "snow"
                elif adx < half_w - 3.2 and rng.random() < 0.052:
                    col = palette[int(rng.integers(0, len(palette)))]
                    ch = "@"
                    kind = "light"
                    lights.append({"r": r, "c": c, "color": col, "phase": float(rng.uniform(0, 2 * math.pi)), "freq": float(rng.uniform(1.6, 3.8))})
                else:
                    ch = ("\\" if dx > 0 else "/") if is_tip else str(rng.choice(["^", "#", "*", "+", "~", ":", "/", "\\", "."], p=[0.20, 0.15, 0.14, 0.13, 0.10, 0.09, 0.07, 0.07, 0.05]))
                    col = (12.0 + shade * 48.0, 48.0 + shade * 162.0, 24.0 + shade * 64.0)
                    kind = "pine"

                cells.append({"r": r, "c": c, "ch": ch, "color": col, "kind": kind, "phase": float(rng.uniform(0, 2 * math.pi)), "freq": float(rng.uniform(0.9, 2.5))})

    # Textured trunk
    for r in range(137, 154):
        for c in range(cx - 6, cx + 7):
            dx = (c - cx) / 6.0
            sh = clamp(0.84 - 0.56 * abs(dx) + float(rng.uniform(-0.1, 0.1)))
            ch = str(rng.choice(["|", "H", "#", "=", ":"], p=[0.26, 0.20, 0.20, 0.18, 0.16]))
            cells.append({"r": r, "c": c, "ch": ch, "color": (72.0 + 78.0 * sh, 46.0 + 48.0 * sh, 32.0 + 34.0 * sh), "kind": "trunk", "phase": 0.0, "freq": 0.0})

    return cells, lights


def build_sparkles(rng: np.random.Generator, count: int = 440) -> dict[str, np.ndarray]:
    angles = rng.uniform(-math.pi * 0.90, -math.pi * 0.10, count)
    speeds = rng.uniform(34.0, 138.0, count)
    return {
        "vx": (np.cos(angles) * speeds * 0.95).astype(np.float32),
        "vy": (np.sin(angles) * speeds * 0.85).astype(np.float32),
        "life": rng.uniform(1.0, 2.8, count).astype(np.float32),
        "delay": rng.uniform(0.0, 0.78, count).astype(np.float32),
        "ch": np.array(rng.choice(["*", "+", ".", "'", "@"], count, p=[0.30, 0.28, 0.22, 0.12, 0.08])),
        "warm": rng.uniform(0.0, 1.0, count).astype(np.float32),
    }


def draw_stars(buf: MicroCanvas, stars: dict, t: float, intensity: float) -> None:
    if intensity <= 0.01:
        return
    for i in range(len(stars["r"])):
        tw = 0.24 + 0.76 * (0.5 + 0.5 * math.sin(t * stars["freq"][i] + stars["phase"][i]))
        b = tw * intensity
        buf.put(int(stars["r"][i]), int(stars["c"][i]), str(stars["ch"][i]), (158 * b, 170 * b, 228 * b))


def draw_snow(buf: MicroCanvas, snow: dict, t: float, intensity: float) -> None:
    if intensity <= 0.01:
        return
    for i in range(len(snow["x"])):
        y = (snow["y"][i] + t * snow["vy"][i]) % ROWS
        x = (snow["x"][i] + math.sin(t * snow["freq"][i] + snow["phase"][i]) * snow["amp"][i]) % COLS
        b = float(snow["bright"][i]) * intensity
        buf.put(int(y), int(x), str(snow["ch"][i]), (216 * b, 228 * b, 250 * b))


def draw_ground_horizon(buf: MicroCanvas, pan_offset: float, t: float) -> None:
    """Gentle curved snowy ASCII horizon beneath the tree & envelope."""
    base_r = 138.0 - pan_offset
    for c in range(COLS):
        nx = (c - COLS / 2.0) / (COLS / 2.0)
        horizon_r = int(round(base_r - 2.6 * math.cos(nx * math.pi * 0.5)))
        for r in range(max(0, horizon_r), ROWS):
            depth = clamp((r - horizon_r) / 45.0)
            h = math.sin(c * 0.44 + r * 0.88) * math.cos(c * 0.18 - r * 0.36)
            ch = "=" if (h > 0.35 and depth > 0.28) else ("-" if h > 0.05 else (":" if h > -0.3 else "."))
            tw = 0.88 + 0.12 * math.sin(t * 0.7 + c * 0.20 + r * 0.25)
            sh = (22.0 + 46.0 * depth) * tw
            buf.put(r, c, ch, (sh * 0.94, sh * 0.94, sh * 1.14))


def draw_tree(buf: MicroCanvas, tree_cells: list[dict], lights: list[dict], t: float, pan_offset: float) -> None:
    cx = COLS // 2
    for cell in tree_cells:
        r = int(round(cell["r"] - pan_offset))
        c = cell["c"]
        if not (0 <= r < ROWS and 0 <= c < COLS):
            continue
        col = cell["color"]
        if cell["kind"] == "light":
            tw = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(t * cell["freq"] + cell["phase"]))
            buf.put(r, c, "@", (col[0] * tw, col[1] * tw, col[2] * tw))
        elif cell["kind"] == "snow":
            tw = 0.80 + 0.20 * math.sin(t * 1.1 + cell["phase"])
            buf.put(r, c, cell["ch"], (col[0] * tw, col[1] * tw, col[2] * tw))
        elif cell["kind"] == "pine":
            tw = 0.92 + 0.08 * math.sin(t * 0.8 + cell["phase"])
            buf.put(r, c, cell["ch"], (col[0] * tw, col[1] * tw, col[2] * tw))
        else:
            buf.put(r, c, cell["ch"], col)

    for lt in lights:
        r = int(round(lt["r"] - pan_offset))
        c = lt["c"]
        if not (1 <= r < ROWS - 1 and 1 <= c < COLS - 1):
            continue
        tw = 0.45 + 0.55 * (0.5 + 0.5 * math.sin(t * lt["freq"] + lt["phase"]))
        if tw > 0.78:
            col = lt["color"]
            halo = (col[0] * tw * 0.45, col[1] * tw * 0.45, col[2] * tw * 0.45)
            buf.put(r - 1, c, "+", halo)
            buf.put(r + 1, c, "+", halo)
            buf.put(r, c - 1, "+", halo)
            buf.put(r, c + 1, "+", halo)

    sr = int(round(20 - pan_offset))
    pulse = 0.82 + 0.18 * math.sin(t * 3.4)
    for dr in range(-5, 6):
        for dc in range(-7, 8):
            dist = math.sqrt((dr * 1.15) ** 2 + (dc * 0.90) ** 2)
            cross = (abs(dr) == 0 and abs(dc) <= 7) or (abs(dc) == 0 and abs(dr) <= 5)
            diag = abs(abs(dr) - abs(dc) * 0.72) < 0.65 and dist < 3.8
            if dist < 1.2:
                buf.put(sr + dr, cx + dc, "@", (255 * pulse, 250 * pulse, 212 * pulse))
            elif cross or diag:
                fall = clamp(1.0 - dist / 7.2)
                ch = "*" if fall > 0.55 else ("+" if fall > 0.28 else ".")
                buf.put(sr + dr, cx + dc, ch, (255 * fall * pulse, 214 * fall * pulse, 108 * fall * pulse))


def draw_sparkles(buf: MicroCanvas, sp: dict, origin_r: float, origin_c: float, local_t: float) -> None:
    if local_t <= 0.0:
        return
    gravity = 62.0
    for i in range(len(sp["vx"])):
        dt = local_t - float(sp["delay"][i])
        if dt <= 0.0 or dt >= float(sp["life"][i]):
            continue
        fade = 1.0 - (dt / float(sp["life"][i]))
        r = origin_r + float(sp["vy"][i]) * dt + 0.5 * gravity * dt * dt
        c = origin_c + float(sp["vx"][i]) * dt
        w = float(sp["warm"][i])
        buf.put(int(round(r)), int(round(c)), str(sp["ch"][i]), (255 * fade, (194 + 56 * w) * fade, (96 + 148 * w) * fade))


# ---------------------------------------------------------------------------
# Antique Parchment Card (High-Craft Typography & Drop Shadow)
# ---------------------------------------------------------------------------
def build_parchment_card_rgba(
    title_font: ImageFont.FreeTypeFont,
    sub_font: ImageFont.FreeTypeFont,
    mono_font: ImageFont.FreeTypeFont,
    type_progress: float,
    t: float,
    only_merry: bool = False,
) -> np.ndarray:
    """Return RGBA card with aged vignette, fibers, engraved filigree, and exact text."""
    cw, ch = 680, 420
    # Warm aged ivory base + soft radial burnt-umber vignette
    yy, xx = np.mgrid[:ch, :cw]
    nx = (xx - cw * 0.5) / (cw * 0.5)
    ny = (yy - ch * 0.5) / (ch * 0.5)
    edge_dist = np.clip(np.maximum(np.abs(nx), np.abs(ny)), 0.0, 1.0)
    vig = 1.0 - 0.19 * (edge_dist ** 2.6)

    rng_l = np.random.default_rng(17)
    fiber_fine = rng_l.integers(-8, 9, (ch, cw, 1), dtype=np.int16)
    base_rgb = np.array([242, 231, 208], dtype=np.float32) * vig[..., None]
    arr = np.clip(base_rgb.astype(np.int16) + fiber_fine, 0, 255).astype(np.uint8)

    img = Image.fromarray(arr).convert("RGBA")
    draw = ImageDraw.Draw(img)

    ink_dark = (40, 28, 22, 255)
    ink_crimson = (140, 24, 42, 255)
    ink_gold = (158, 124, 68, 255)
    ink_soft = (128, 98, 62, 210)

    # Engraved double border + subtle inner line
    draw.rectangle((14, 14, cw - 15, ch - 15), outline=ink_gold, width=3)
    draw.rectangle((24, 24, cw - 25, ch - 25), outline=ink_soft, width=1)
    draw.rectangle((29, 29, cw - 30, ch - 30), outline=ink_gold, width=1)

    # Ornamental corner filigree diamonds & crosshairs
    for (px, py, sx, sy) in ((29, 29, 1, 1), (cw - 30, 29, -1, 1), (29, ch - 30, 1, -1), (cw - 30, ch - 30, -1, -1)):
        draw.polygon([(px, py - 5), (px + 5, py), (px, py + 5), (px - 5, py)], fill=ink_crimson)
        draw.line((px + sx * 10, py, px + sx * 42, py), fill=ink_gold, width=2)
        draw.line((px, py + sy * 10, px, py + sy * 36), fill=ink_gold, width=2)
        draw.ellipse((px + sx * 44 - 3, py - 3, px + sx * 44 + 3, py + 3), fill=ink_crimson)
        draw.ellipse((px - 3, py + sy * 38 - 3, px + 3, py + sy * 38 + 3), fill=ink_crimson)

    # Delicate header ornament
    draw.line((cw // 2 - 90, 68, cw // 2 - 18, 68), fill=ink_gold, width=2)
    draw.line((cw // 2 + 18, 68, cw // 2 + 90, 68), fill=ink_gold, width=2)
    draw.polygon([(cw // 2, 60), (cw // 2 + 9, 68), (cw // 2, 76), (cw // 2 - 9, 68)], fill=ink_crimson)

    # Typewriter reveal (either "Merry Christmas" only, or both lines)
    active_sub = "" if only_merry else LETTER_LINE_2
    total_chars = len(LETTER_LINE_1) + len(active_sub)
    shown = int(round(clamp(type_progress) * total_chars))
    n1 = min(shown, len(LETTER_LINE_1))
    n2 = max(0, shown - len(LETTER_LINE_1))
    cursor_on = (0.0 < type_progress < 1.0) and (int(t * 4.5) % 2 == 0)

    b1 = draw.textbbox((0, 0), LETTER_LINE_1, font=title_font)
    w1 = b1[2] - b1[0]
    tx1 = (cw - w1) // 2
    ty1 = 166 if only_merry else 118
    # Tiny letterpress shadow
    draw.text((tx1 + 1, ty1 + 2), LETTER_LINE_1[:n1], fill=(210, 195, 170, 220), font=title_font)
    draw.text((tx1, ty1), LETTER_LINE_1[:n1] + ("|" if cursor_on and n2 == 0 else ""), fill=ink_crimson, font=title_font)

    if not only_merry:
        # Subtle divider between title and subtitle
        if n1 >= len(LETTER_LINE_1):
            draw.line((cw // 2 - 120, 196, cw // 2 - 12, 196), fill=ink_soft, width=1)
            draw.line((cw // 2 + 12, 196, cw // 2 + 120, 196), fill=ink_soft, width=1)
            draw.ellipse((cw // 2 - 4, 192, cw // 2 + 4, 200), fill=ink_gold)

        b2 = draw.textbbox((0, 0), active_sub, font=sub_font)
        w2 = b2[2] - b2[0]
        tx2, ty2 = (cw - w2) // 2, 220
        draw.text((tx2, ty2), active_sub[:n2] + ("|" if cursor_on and n2 > 0 else ""), fill=ink_dark, font=sub_font)

    # Subtle footer dots once finished
    if type_progress > 0.85:
        footer = "*  .  -  =  -  .  *"
        fb = draw.textbbox((0, 0), footer, font=mono_font)
        draw.text(((cw - (fb[2] - fb[0])) // 2, 312), footer, fill=ink_gold, font=mono_font)

    out = np.asarray(img, dtype=np.float32)

    # Soft warm diagonal shimmer sweep across the finished card
    if type_progress >= 1.0:
        sweep_pos = ((t * 0.42) % 1.4) - 0.2
        diag = (xx / cw) * 0.8 + (yy / ch) * 0.2
        shimmer = np.exp(-((diag - sweep_pos) ** 2) * 38.0) * 18.0
        out[..., :3] = np.clip(out[..., :3] + shimmer[..., None], 0.0, 255.0)

    return out.astype(np.uint8)


def composite_card_with_shadow(frame: np.ndarray, card_rgba: np.ndarray, x1: int, y1: int, pocket_y: int) -> None:
    ch, cw = card_rgba.shape[:2]
    vis_y2 = min(y1 + ch, pocket_y)
    if vis_y2 <= y1 + 10:
        return
    crop_h = vis_y2 - y1

    # Soft drop shadow behind card
    pad = 22
    sx1, sy1 = max(0, x1 - pad), max(0, y1 - 8)
    sx2, sy2 = min(WIDTH, x1 + cw + pad), min(HEIGHT, vis_y2 + 12)
    shadow_mask = np.zeros((sy2 - sy1, sx2 - sx1), dtype=np.float32)
    ix1, iy1 = x1 - sx1, y1 - sy1
    shadow_mask[max(0, iy1 + 4):min(shadow_mask.shape[0], iy1 + crop_h + 6), max(0, ix1 - 2):min(shadow_mask.shape[1], ix1 + cw + 4)] = 0.46
    shadow_mask = cv2.GaussianBlur(shadow_mask, (0, 0), sigmaX=11.0)[..., None]
    frame[sy1:sy2, sx1:sx2] = np.clip(frame[sy1:sy2, sx1:sx2].astype(np.float32) * (1.0 - shadow_mask), 0, 255).astype(np.uint8)

    frame[y1:vis_y2, x1:x1 + cw] = card_rgba[:crop_h, :, :3]


# ---------------------------------------------------------------------------
# Bottom VS Code-Style Live Code Editor Panel
# ---------------------------------------------------------------------------
_PY_KEYWORDS = frozenset({"import", "from", "for", "in", "def", "if", "return", "as", "True", "False", "None"})


def _tokenize_python_line(line: str) -> list[tuple[str, tuple[int, int, int]]]:
    """Minimal, fast Python syntax highlighter for the live editor panel."""
    c_default = (216, 222, 233)
    c_comment = (96, 107, 133)
    c_string = (168, 230, 163)
    c_kw = (199, 146, 234)
    c_num = (247, 140, 108)
    c_func = (130, 170, 255)

    stripped = line.lstrip()
    if stripped.startswith("#"):
        return [(line, c_comment)]

    tokens: list[tuple[str, tuple[int, int, int]]] = []
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if ch == "#":
            tokens.append((line[i:], c_comment))
            break
        if ch in ("'", '"'):
            quote = ch
            j = i + 1
            while j < n and line[j] != quote:
                j += 1
            if j < n:
                j += 1
            tokens.append((line[i:j], c_string))
            i = j
            continue
        if ch.isdigit() or (ch == "." and i + 1 < n and line[i + 1].isdigit()):
            j = i + 1
            while j < n and (line[j].isdigit() or line[j] == "."):
                j += 1
            tokens.append((line[i:j], c_num))
            i = j
            continue
        if ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (line[j].isalnum() or line[j] == "_"):
                j += 1
            word = line[i:j]
            if word in _PY_KEYWORDS:
                col = c_kw
            elif j < n and line[j] == "(":
                col = c_func
            elif word.isupper() and len(word) >= 2:
                col = c_num
            else:
                col = c_default
            tokens.append((word, col))
            i = j
            continue
        tokens.append((ch, c_default))
        i += 1
    return tokens


def compose_with_editor(
    stage_frame: np.ndarray,
    t: float,
    editor_font: ImageFont.FreeTypeFont,
    ui_font: ImageFont.FreeTypeFont,
) -> np.ndarray:
    """Place the full animation cleanly above a live typing code editor panel."""
    out = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    out[:EDITOR_TOP_Y, :] = (3, 3, 10)

    # Smoothly fit the 1080x1920 stage into the upper 1080x1350 viewport (no cropping!)
    target_h = EDITOR_TOP_Y
    target_w = int(round(WIDTH * (target_h / HEIGHT)))  # 759 px
    resized = cv2.resize(stage_frame, (target_w, target_h), interpolation=cv2.INTER_AREA)
    x_off = (WIDTH - target_w) // 2
    out[:target_h, x_off:x_off + target_w] = resized

    # Build the VS Code-style dark editor panel at y=1350..1920
    panel = Image.new("RGB", (WIDTH, EDITOR_HEIGHT), (11, 13, 20))
    draw = ImageDraw.Draw(panel)

    # Subtle top divider & tab bar
    draw.rectangle((0, 0, WIDTH, EDITOR_TAB_H), fill=(17, 20, 30))
    draw.line((0, 0, WIDTH, 0), fill=(42, 48, 68), width=2)
    draw.line((0, EDITOR_TAB_H, WIDTH, EDITOR_TAB_H), fill=(32, 37, 54), width=1)

    # Window traffic-light dots
    for idx, dot_col in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        dx = 26 + idx * 24
        draw.ellipse((dx - 6, EDITOR_TAB_H // 2 - 6, dx + 6, EDITOR_TAB_H // 2 + 6), fill=dot_col)

    # Active tab
    draw.rectangle((106, 6, 336, EDITOR_TAB_H), fill=(11, 13, 20))
    draw.line((106, 6, 336, 6), fill=(199, 146, 234), width=2)
    draw.text((126, 13), "christmas_reel_v3.py", fill=(224, 230, 240), font=ui_font)

    # Compute typing progress synced smoothly across the entire 17.5s video
    line_lengths = [max(1, len(ln)) for ln in EDITOR_CODE_LINES]
    total_units = sum(line_lengths)
    progress = clamp(t / (DURATION_SEC * 0.94))
    typed_units = progress * total_units

    cur_line = 0
    cur_col = 0
    acc = 0.0
    for idx, ln in enumerate(EDITOR_CODE_LINES):
        ulen = float(line_lengths[idx])
        if acc + ulen >= typed_units:
            cur_line = idx
            cur_col = int(round((typed_units - acc) / ulen * len(ln)))
            break
        acc += ulen
        cur_line = idx
        cur_col = len(ln)

    # Visible scrolling window inside the code area
    code_top = EDITOR_TAB_H + 14
    code_bot = EDITOR_HEIGHT - EDITOR_STATUS_H - 8
    max_visible = max(1, (code_bot - code_top) // EDITOR_LINE_H)
    start_line = max(0, cur_line - max_visible + 4)
    end_line = min(len(EDITOR_CODE_LINES), start_line + max_visible)

    gutter_w = 58
    code_x = gutter_w + 18
    draw.line((gutter_w, EDITOR_TAB_H, gutter_w, EDITOR_HEIGHT - EDITOR_STATUS_H), fill=(26, 30, 44), width=1)

    for draw_idx, line_idx in enumerate(range(start_line, end_line)):
        y = code_top + draw_idx * EDITOR_LINE_H
        if line_idx == cur_line:
            draw.rectangle((0, y - 2, WIDTH, y + EDITOR_LINE_H - 4), fill=(22, 26, 40))

        # Line number in gutter
        lnum = f"{line_idx + 1:>2}"
        lcol = (150, 160, 185) if line_idx == cur_line else (74, 85, 104)
        draw.text((22, y), lnum, fill=lcol, font=editor_font)

        # Text slice (full for completed lines, partial for active line)
        raw = EDITOR_CODE_LINES[line_idx]
        shown = raw if line_idx < cur_line else (raw[:cur_col] if line_idx == cur_line else "")
        if shown:
            cx_p = code_x
            for tok, tcol in _tokenize_python_line(shown):
                draw.text((cx_p, y), tok, fill=tcol, font=editor_font)
                cx_p += draw.textlength(tok, font=editor_font)
        else:
            cx_p = code_x

        # Blinking caret on active line
        if line_idx == cur_line and (int(t * 3.8) % 2 == 0 or progress < 1.0):
            draw.rectangle((int(cx_p) + 1, y + 2, int(cx_p) + 3, y + EDITOR_LINE_H - 6), fill=(240, 220, 235))

    # Bottom status bar
    sy = EDITOR_HEIGHT - EDITOR_STATUS_H
    draw.rectangle((0, sy, WIDTH, EDITOR_HEIGHT), fill=(20, 24, 36))
    draw.line((0, sy, WIDTH, sy), fill=(36, 42, 60), width=1)
    status_l = f"  Ln {cur_line + 1}, Col {cur_col + 1}    UTF-8    Python 3.10"
    status_r = "1080x1920  30 FPS  "
    draw.text((12, sy + 6), status_l, fill=(138, 148, 174), font=ui_font)
    rw = draw.textlength(status_r, font=ui_font)
    draw.text((WIDTH - rw - 12, sy + 6), status_r, fill=(138, 148, 174), font=ui_font)

    out[EDITOR_TOP_Y:, :] = np.asarray(panel)
    return out


# ---------------------------------------------------------------------------
# Full Renderer
# ---------------------------------------------------------------------------
class ReelV3Renderer:
    def __init__(self) -> None:
        self.rng = np.random.default_rng(2026)
        self.micro_font = find_font(
            (r"C:\Windows\Fonts\consolab.ttf", r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\DejaVuSansMono.ttf"),
            size=12,
        )
        self.card_mono = find_font(
            (r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\DejaVuSansMono.ttf"),
            size=15,
        )
        self.card_title = find_font(
            (r"C:\Windows\Fonts\georgiab.ttf", r"C:\Windows\Fonts\timesbd.ttf"),
            size=48,
        )
        self.card_sub = find_font(
            (r"C:\Windows\Fonts\georgiai.ttf", r"C:\Windows\Fonts\georgia.ttf"),
            size=34,
        )
        self.editor_font = find_font(
            (r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\DejaVuSansMono.ttf"),
            size=19,
        )
        self.editor_ui_font = find_font(
            (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\consola.ttf"),
            size=16,
        )
        self.show_editor = EDITOR_ENABLED
        self.only_merry = False
        self.phrase_grid: np.ndarray | None = None
        self.atlas = build_glyph_atlas(self.micro_font)
        self.buf = MicroCanvas()

        self.stars = build_stars(self.rng)
        self.snow = build_snow(self.rng)
        self.bokeh = build_bokeh(self.rng)
        self.tree_cells, self.tree_lights = build_tree(self.rng)
        self.sparkles = build_sparkles(self.rng)

        # Studio-lit hero photographs (crisp 135x160 ASCII grid)
        self.env_rgb, self.env_lum, self.env_h, self.env_w = load_cropped_envelope(target_w_cols=98)
        self.env_left = (COLS - self.env_w) // 2
        self.env_top = 88

        # Precompute triangular top-flap mask & front-pocket mask for crisp opening animation
        yy, xx = np.mgrid[:self.env_h, :self.env_w]
        nx = np.abs((xx - self.env_w * 0.5) / (self.env_w * 0.5))
        flap_boundary = self.env_h * 0.54 * (1.0 - nx)
        self.env_flap_mask = yy <= flap_boundary
        self.env_pocket_mask = yy > (self.env_h * 0.44)

        self.rose_rgb, self.rose_lum = load_hero_rose()

        # Coordinates for live rose rim shimmer wave & Option A growth reveal map
        self.rose_yy, self.rose_xx = np.mgrid[:ROWS, :COLS]
        # Normalized grow order: 0.0 = bottom of stem -> 0.48 = leaves/calyx -> 1.0 = outer petals
        stem_progress = np.clip((ROWS - self.rose_yy) / float(ROWS * 0.62), 0.0, 1.0)
        dist_bloom = np.sqrt(((self.rose_xx - COLS * 0.50) / (COLS * 0.42)) ** 2 + ((self.rose_yy - ROWS * 0.36) / (ROWS * 0.24)) ** 2)
        in_bloom = self.rose_yy < int(ROWS * 0.54)
        self.rose_grow_order = np.where(
            in_bloom,
            0.34 + np.clip(dist_bloom * 0.66, 0.0, 0.66),
            np.clip(stem_progress * 0.42, 0.0, 0.42),
        )
        # Subtle organic edge jitter so the ASCII reveal feels handcrafted
        self.rose_grow_order = np.clip(
            self.rose_grow_order + self.rng.uniform(-0.04, 0.04, (ROWS, COLS)), 0.0, 1.0
        )

    def _draw_envelope_scene(self, t: float, top_r: int, flap_open: float, glow: float) -> None:
        """Render the photorealistic studio envelope as crisp readable ASCII."""
        if flap_open <= 0.01:
            self.buf.blit_image_ascii(self.env_rgb, self.env_lum, top_r, self.env_left, bg_tint=0.05, phrase_grid=self.phrase_grid)
            return

        for r in range(top_r, min(ROWS, top_r + self.env_h)):
            rel_y = (r - top_r) / max(self.env_h - 1, 1)
            for c in range(self.env_left, min(COLS, self.env_left + self.env_w)):
                rel_x = (c - (self.env_left + self.env_w * 0.5)) / (self.env_w * 0.5)
                gl = glow * math.exp(-(rel_x ** 2) * 2.2) * (1.0 - rel_y * 0.85)
                if gl > 0.12:
                    ch = "@" if gl > 0.72 else ("*" if gl > 0.42 else "+")
                    self.buf.put(r, c, ch, (min(255.0, 225 + 30 * gl), min(255.0, 182 + 60 * gl), min(255.0, 96 + 108 * gl)))
                else:
                    self.buf.put(r, c, "." if (r + c) % 2 == 0 else ":", (36, 30, 32))

        if flap_open > 0.5:
            proj = (flap_open - 0.5) * 2.0
            fh = max(1, int(round(self.env_h * 0.52 * proj)))
            cx = self.env_left + self.env_w // 2
            for dr in range(fh):
                span = int(round((self.env_w * 0.5) * (1.0 - dr / max(fh, 1))))
                r = top_r - 1 - dr
                if not (0 <= r < ROWS):
                    continue
                for c in range(cx - span, cx + span + 1):
                    is_edge = abs(c - cx) >= span - 1
                    sh = 185.0 if is_edge else (92.0 + 36.0 * (dr / max(fh, 1)))
                    ch = "/" if (is_edge and c < cx) else ("\\" if (is_edge and c > cx) else (":" if (dr + c) % 2 == 0 else "."))
                    self.buf.put(r, c, ch, (sh * 0.98, sh * 0.92, sh * 0.84))
        else:
            proj = 1.0 - flap_open * 2.0
            flap_src_h = int(self.env_h * 0.54)
            flap_dst_h = max(1, int(round(flap_src_h * proj)))
            flap_rgb = cv2.resize(self.env_rgb[:flap_src_h], (self.env_w, flap_dst_h), interpolation=cv2.INTER_AREA)
            flap_lum = cv2.resize(self.env_lum[:flap_src_h], (self.env_w, flap_dst_h), interpolation=cv2.INTER_AREA)
            fmask = np.zeros((flap_dst_h, self.env_w), dtype=bool)
            for dr in range(flap_dst_h):
                span = int(round((self.env_w * 0.5) * (1.0 - dr / max(flap_dst_h, 1))))
                cx_l = self.env_w // 2
                fmask[dr, max(0, cx_l - span):min(self.env_w, cx_l + span)] = True
            self.buf.blit_image_ascii(flap_rgb, flap_lum, top_r, self.env_left, alpha_mask=fmask, bg_tint=0.05, phrase_grid=self.phrase_grid)

        self.buf.blit_image_ascii(self.env_rgb, self.env_lum, top_r, self.env_left, alpha_mask=~self.env_flap_mask, bg_tint=0.05, phrase_grid=self.phrase_grid)

    def _render_letter_scene(self, t: float) -> np.ndarray:
        local = t - T_OPEN_END
        slide_t = 0.30 + 0.70 * ease_out_cubic(clamp(local / 1.05))
        type_prog = clamp((local - 0.48) / 2.25)
        glow = 0.24 + 0.04 * math.sin(t * 2.0)

        draw_stars(self.buf, self.stars, t, 0.55)
        draw_ground_horizon(self.buf, 62.0, t)
        draw_tree(self.buf, self.tree_cells, self.tree_lights, t, 62.0)
        self._draw_envelope_scene(t, self.env_top, flap_open=1.0, glow=glow)
        draw_snow(self.buf, self.snow, t, 0.40)

        frame = self.buf.render(self.atlas)
        frame = apply_bloom(frame, threshold=148, strength=0.22)

        card_rgba = build_parchment_card_rgba(self.card_title, self.card_sub, self.card_mono, type_prog, t, only_merry=self.only_merry)
        card_x = (WIDTH - card_rgba.shape[1]) // 2
        target_y = (self.env_top - 33) * CELL_H
        start_y = (self.env_top + 5) * CELL_H
        card_y = int(round(start_y + (target_y - start_y) * slide_t))
        pocket_y = (self.env_top + int(self.env_h * 0.46)) * CELL_H
        composite_card_with_shadow(frame, card_rgba, card_x, card_y, pocket_y)

        pbuf = MicroCanvas()
        pbuf.blit_image_ascii(self.env_rgb, self.env_lum, self.env_top, self.env_left, alpha_mask=self.env_pocket_mask, bg_tint=0.05, phrase_grid=self.phrase_grid)
        pimg = pbuf.render(self.atlas)
        py1 = pocket_y
        py2 = min(HEIGHT, (self.env_top + self.env_h) * CELL_H)
        px1 = self.env_left * CELL_W
        px2 = (self.env_left + self.env_w) * CELL_W
        frame[py1:py2, px1:px2] = pimg[py1:py2, px1:px2]
        return frame

    def render_frame(self, t: float) -> np.ndarray:
        frame = self._render_stage(t)
        if self.show_editor:
            return compose_with_editor(frame, t, self.editor_font, self.editor_ui_font)
        return frame

    def _render_stage(self, t: float) -> np.ndarray:
        self.buf.clear()

        if t < T_TREE_END:
            draw_stars(self.buf, self.stars, t, 0.90)
            draw_ground_horizon(self.buf, 0.0, t)
            draw_tree(self.buf, self.tree_cells, self.tree_lights, t, 0.0)
            draw_snow(self.buf, self.snow, t, 0.95)
            frame = self.buf.render(self.atlas)
            frame = draw_bokeh(frame, self.bokeh, t, "snow", 0.22)
            return apply_bloom(frame, threshold=148, strength=0.25)

        if t < T_PAN_END:
            p = ease_in_out_cubic((t - T_TREE_END) / (T_PAN_END - T_TREE_END))
            pan = p * 62.0
            env_top_cur = int(round(self.env_top + (1.0 - p) * 70.0))
            draw_stars(self.buf, self.stars, t, 0.72)
            draw_ground_horizon(self.buf, pan, t)
            draw_tree(self.buf, self.tree_cells, self.tree_lights, t, pan)
            self._draw_envelope_scene(t, env_top_cur, flap_open=0.0, glow=0.0)
            draw_snow(self.buf, self.snow, t, 0.72)
            frame = self.buf.render(self.atlas)
            frame = draw_bokeh(frame, self.bokeh, t, "snow", 0.16)
            return apply_bloom(frame, threshold=150, strength=0.22)

        if t < T_OPEN_END:
            p = (t - T_PAN_END) / (T_OPEN_END - T_PAN_END)
            flap_open = smoothstep(clamp(p / 0.72))
            glow = 0.28 * smoothstep(clamp((p - 0.15) / 0.65))
            draw_stars(self.buf, self.stars, t, 0.65)
            draw_ground_horizon(self.buf, 62.0, t)
            draw_tree(self.buf, self.tree_cells, self.tree_lights, t, 62.0)
            self._draw_envelope_scene(t, self.env_top, flap_open=flap_open, glow=glow)
            draw_snow(self.buf, self.snow, t, 0.50)
            frame = self.buf.render(self.atlas)
            frame = apply_bloom(frame, threshold=148, strength=0.22)

            if p > 0.50:
                early_slide = ease_out_cubic(clamp((p - 0.50) / 0.50)) * 0.30
                card_rgba = build_parchment_card_rgba(self.card_title, self.card_sub, self.card_mono, 0.0, t, only_merry=self.only_merry)
                card_x = (WIDTH - card_rgba.shape[1]) // 2
                target_y = (self.env_top - 33) * CELL_H
                start_y = (self.env_top + 5) * CELL_H
                card_y = int(round(start_y + (target_y - start_y) * early_slide))
                pocket_y = (self.env_top + int(self.env_h * 0.46)) * CELL_H
                composite_card_with_shadow(frame, card_rgba, card_x, card_y, pocket_y)

                pbuf = MicroCanvas()
                pbuf.blit_image_ascii(self.env_rgb, self.env_lum, self.env_top, self.env_left, alpha_mask=self.env_pocket_mask, bg_tint=0.05, phrase_grid=self.phrase_grid)
                pimg = pbuf.render(self.atlas)
                py1 = pocket_y
                py2 = min(HEIGHT, (self.env_top + self.env_h) * CELL_H)
                px1 = self.env_left * CELL_W
                px2 = (self.env_left + self.env_w) * CELL_W
                frame[py1:py2, px1:px2] = pimg[py1:py2, px1:px2]
            return frame

        if t < T_LETTER_END:
            return self._render_letter_scene(t)

        if t < T_DISSOLVE_END:
            # Option A: Letter & envelope gently fade to dark while ASCII rose grows/draws in
            local = t - T_LETTER_END
            dur = T_DISSOLVE_END - T_LETTER_END
            p = clamp(local / dur)

            # Fade out the letter scene cleanly over the first 38%
            fade_out = 1.0 - smoothstep(clamp(p / 0.38))
            base_bg = np.broadcast_to(BG_RGB.astype(np.uint8), (HEIGHT, WIDTH, 3)).copy()
            if fade_out > 0.01:
                letter_frame = self._render_letter_scene(T_LETTER_END - 0.01)
                bg_layer = np.clip(
                    base_bg.astype(np.float32) * (1.0 - fade_out) + letter_frame.astype(np.float32) * fade_out,
                    0, 255,
                ).astype(np.uint8)
            else:
                bg_layer = base_bg

            # Grow the ASCII rose upward (stem -> leaves/calyx -> radial blooming petals)
            grow_p = ease_out_cubic(clamp((p - 0.16) / 0.84))
            draw_stars(self.buf, self.stars, t, 0.55 * smoothstep(clamp((p - 0.25) / 0.6)))
            if grow_p > 0.001:
                grow_mask = self.rose_grow_order <= grow_p
                # Subtle bright leading edge highlight as each row/petal draws in
                lead = np.exp(-((self.rose_grow_order - grow_p) ** 2) * 140.0) * 0.55
                rgb_grow = np.clip(self.rose_rgb * (1.0 + lead)[..., None], 0.0, 255.0)
                lum_grow = np.clip(self.rose_lum * (1.0 + lead), 0.0, 1.0)
                self.buf.blit_image_ascii(rgb_grow, lum_grow, top_r=0, left_c=0, alpha_mask=grow_mask, brightness=1.05, bg_tint=0.05, phrase_grid=self.phrase_grid)

            rose_frame = self.buf.render(self.atlas)
            # Composite drawn-in rose glyphs cleanly over fading letter layer
            mask_px = (self.buf.chars != SPACE_ID)
            mask_full = np.repeat(np.repeat(mask_px, CELL_H, axis=0), CELL_W, axis=1)
            bg_layer[mask_full] = rose_frame[mask_full]
            frame = draw_bokeh(bg_layer, self.bokeh, t, "rose", grow_p * 0.42)
            return apply_bloom(frame, threshold=145, strength=0.24)

        # Scene 6: Living photorealistic crimson rose in unmistakable crisp ASCII
        local = t - T_DISSOLVE_END
        draw_stars(self.buf, self.stars, t, 0.55)

        wave = np.sin(self.rose_xx * 0.064 + self.rose_yy * 0.036 - local * 1.65)
        breath = 1.0 + 0.06 * math.sin(local * 1.35)
        lum_anim = np.clip(self.rose_lum * (breath + 0.09 * wave), 0.0, 1.0)
        rgb_anim = np.clip(self.rose_rgb * (breath + 0.09 * wave)[..., None], 0.0, 255.0)
        self.buf.blit_image_ascii(rgb_anim, lum_anim, top_r=0, left_c=0, brightness=1.05, bg_tint=0.05, phrase_grid=self.phrase_grid)

        frame = self.buf.render(self.atlas)
        zoom = 1.0 + 0.03 * math.sin(local * 0.72)
        if zoom > 1.001:
            zw, zh = int(round(WIDTH * zoom)), int(round(HEIGHT * zoom))
            scaled = cv2.resize(frame, (zw, zh), interpolation=cv2.INTER_LINEAR)
            x0, y0 = (zw - WIDTH) // 2, (zh - HEIGHT) // 2
            frame = scaled[y0:y0 + HEIGHT, x0:x0 + WIDTH]

        frame = draw_bokeh(frame, self.bokeh, t, "rose", 0.45)
        return apply_bloom(frame, threshold=146, strength=0.22)


def save_previews(renderer: ReelV3Renderer, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, ts in (
        ("01_tree.png", 1.2),
        ("02_envelope.png", 4.9),
        ("03_open_burst.png", 6.0),
        ("04_letter.png", 9.8),
        ("05_dissolve.png", 12.3),
        ("06_rose.png", 16.0),
    ):
        Image.fromarray(renderer.render_frame(ts)).save(out_dir / name)
        print(f"Saved preview: {out_dir / name} (t={ts:.2f}s)")


def render_mp4(renderer: ReelV3Renderer, output_path: Path) -> int:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{WIDTH}x{HEIGHT}", "-r", str(FPS), "-i", "-",
        "-c:v", "libx264", "-preset", "medium", "-crf", "16",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(output_path),
    ]
    start = time.perf_counter()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None
    try:
        for i in range(TOTAL_FRAMES):
            frame = renderer.render_frame(i / FPS)
            proc.stdin.write(frame.tobytes())
            if (i + 1) % 45 == 0 or i == TOTAL_FRAMES - 1:
                print(f"Frame {i + 1}/{TOTAL_FRAMES} ({(i + 1) / TOTAL_FRAMES * 100:.0f}%) - {time.perf_counter() - start:.1f}s")
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        rc = proc.wait()
        if rc != 0:
            print(f"ffmpeg failed ({rc}):\n{stderr}", file=sys.stderr)
            return rc
    except BrokenPipeError:
        stderr = proc.stderr.read().decode("utf-8", errors="ignore") if proc.stderr else ""
        print(f"ffmpeg pipe broken:\n{stderr}", file=sys.stderr)
        return 1
    print(f"Done: {output_path} ({WIDTH}x{HEIGHT}, {FPS} fps, {DURATION_SEC:.1f}s) in {time.perf_counter() - start:.1f}s")
    return 0


def build_phrase_id_grid(phrase: str) -> np.ndarray:
    """Tile a repeating text phrase across the (ROWS, COLS) grid with slight row stagger."""
    grid = np.full((ROWS, COLS), SPACE_ID, dtype=np.int32)
    plen = len(phrase)
    if plen == 0:
        return grid
    ids = [CHAR_TO_ID.get(ch, SPACE_ID) for ch in phrase]
    for r in range(ROWS):
        offset = (r * 3) % plen
        for c in range(COLS):
            grid[r, c] = ids[(c + offset) % plen]
    return grid


def main() -> int:
    parser = argparse.ArgumentParser(description="Render realism ASCII Christmas Reel v3.")
    parser.add_argument("--preview", action="store_true", help="Save keyframe PNG previews.")
    parser.add_argument("--no-editor", action="store_true", help="Hide the bottom live code editor panel.")
    parser.add_argument("--only-merry", action="store_true", help="Show only 'Merry Christmas' on the letter card.")
    parser.add_argument("--phrase", type=str, default="", help="Spell the envelope & rose out of a repeating phrase (e.g. 'I LOVE YOU ').")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_MP4, help="Output MP4 path.")
    args = parser.parse_args()
    renderer = ReelV3Renderer()
    renderer.show_editor = not args.no_editor
    renderer.only_merry = args.only_merry
    if args.phrase:
        renderer.phrase_grid = build_phrase_id_grid(args.phrase)
    if args.preview:
        save_previews(renderer, OUT_DIR / "preview_v3_editor")
        return 0
    return render_mp4(renderer, args.out)


if __name__ == "__main__":
    raise SystemExit(main())
