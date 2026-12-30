#!/usr/bin/env python3
"""Core palette, OKLab color matching, majority-vote downsampling, and preview rendering
for fusebead-pattern-forge.

Dependencies: Python 3.9+, numpy, Pillow (zero scipy required).
"""
from __future__ import annotations

import json
import math
from collections import Counter, deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SKILL_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = Path(__file__).resolve().parents[4] if len(Path(__file__).resolve().parents) > 4 else SKILL_ROOT
PALETTE_SEARCH_DIRS = [
    SKILL_ROOT / "assets" / "palettes",
    PROJECT_ROOT / "fusebeads-studio" / "src" / "core" / "palettes",
    PROJECT_ROOT / "node_modules" / "@fusebeads" / "studio" / "src" / "core" / "palettes",
]

BOARD_PRESETS: Dict[str, Tuple[int, int, str]] = {
    "keychain-14": (14, 14, "14x14 Keychain"),
    "hairclip-20x8": (20, 8, "20x8 Hairclip (5.2cm)"),
    "couplet-29x9": (29, 9, "29x9 Mini Couplet"),
    "coaster-20": (20, 20, "20x20 Coaster"),
    "midi-29": (29, 29, "29x29 Single 5mm Board"),
    "mini-52": (52, 52, "52x52 Single 2.6mm Board"),
    "midi-2x2": (58, 58, "58x58 2x2 5mm Boards"),
}

SYMBOL_POOL = "KPRSGDLWBYOTMNCVHFJQUXZAE123456789abcdefghijkmnpqrstuvwxyz"


def find_palettes_dir() -> Path:
    for d in PALETTE_SEARCH_DIRS:
        if d.is_dir() and (d / "perler.json").exists():
            return d
    raise FileNotFoundError(
        "Could not locate @fusebeads/studio palettes directory in "
        + ", ".join(str(p) for p in PALETTE_SEARCH_DIRS)
    )


def hex_to_rgb(hex_str: str) -> Tuple[int, int, int]:
    h = hex_str.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"Invalid hex color: {hex_str!r}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(rgb: Sequence[int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(int(rgb[0]), int(rgb[1]), int(rgb[2]))


def srgb_to_oklab(rgb: np.ndarray) -> np.ndarray:
    """Convert uint8/float sRGB (..., 3) in [0, 255] to OKLab float64 (..., 3)."""
    c = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, np.power((c + 0.055) / 1.055, 2.4))
    l = 0.4122214708 * lin[..., 0] + 0.5363325363 * lin[..., 1] + 0.0514459929 * lin[..., 2]
    m = 0.2119034982 * lin[..., 0] + 0.6806995451 * lin[..., 1] + 0.1073969566 * lin[..., 2]
    s = 0.0883024619 * lin[..., 0] + 0.2817188376 * lin[..., 1] + 0.6299787005 * lin[..., 2]
    l_ = np.cbrt(np.maximum(l, 0.0))
    m_ = np.cbrt(np.maximum(m, 0.0))
    s_ = np.cbrt(np.maximum(s, 0.0))
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    a = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    b = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return np.stack([L, a, b], axis=-1)


def load_brand_palette(
    brand: str = "perler",
    kit: str = "full",
    include_clear: bool = False,
) -> Dict[str, Any]:
    """Load a brand palette JSON from fusebeads-studio."""
    brand = brand.lower()
    path = find_palettes_dir() / f"{brand}.json"
    if not path.exists():
        raise ValueError(f"Unknown brand {brand!r}; expected perler, artkal, hama, or mard")
    raw = json.loads(path.read_text(encoding="utf-8"))
    colors: List[Dict[str, Any]] = []
    clear_color: Optional[Dict[str, Any]] = None
    for entry in raw["colors"]:
        if entry.get("isClear"):
            clear_color = entry
            if not include_clear:
                continue
        sets = entry.get("sets") or ["full"]
        if kit != "full" and kit not in sets:
            continue
        rgb = hex_to_rgb(entry["hex"])
        item = dict(entry)
        item["rgb"] = rgb
        colors.append(item)

    if not colors:
        raise ValueError(f"No colors found for brand={brand!r}, kit={kit!r}")

    rgbs = np.array([c["rgb"] for c in colors], dtype=np.uint8)
    oklabs = srgb_to_oklab(rgbs)
    by_code = {c["code"]: c for c in colors}
    if clear_color is not None:
        cc = dict(clear_color)
        cc["rgb"] = hex_to_rgb(cc["hex"])
        by_code[cc["code"]] = cc
        clear_color = cc

    # Identify darkest neutral color as default black outline bead
    dark_idx = int(np.argmin(oklabs[:, 0] + 0.5 * np.hypot(oklabs[:, 1], oklabs[:, 2])))
    default_outline_code = colors[dark_idx]["code"]

    return {
        "brand": brand,
        "kit": kit,
        "raw": raw,
        "colors": colors,
        "rgbs": rgbs,
        "oklabs": oklabs,
        "by_code": by_code,
        "clear_color": clear_color,
        "default_outline_code": default_outline_code,
    }


def nearest_palette_indices(
    rgb_arr: np.ndarray,
    palette_oklab: np.ndarray,
    chunk_size: int = 32768,
) -> np.ndarray:
    """Map (..., 3) uint8 RGB pixels to nearest OKLab palette index."""
    orig_shape = rgb_arr.shape[:-1]
    flat = rgb_arr.reshape(-1, 3)
    lab = srgb_to_oklab(flat)
    out = np.empty(len(flat), dtype=np.int32)
    for start in range(0, len(flat), chunk_size):
        blk = lab[start : start + chunk_size]
        diff = blk[:, None, :] - palette_oklab[None, :, :]
        dist2 = (diff * diff).sum(axis=-1)
        out[start : start + chunk_size] = np.argmin(dist2, axis=-1)
    return out.reshape(orig_shape)


def chroma_key_background(
    rgba: np.ndarray,
    bg_mode: str = "auto",
    tolerance: float = 0.085,
) -> np.ndarray:
    """Remove flat background connected to image borders via OKLab flood-fill.

    bg_mode:
      - 'alpha': trust existing transparency only
      - 'auto': if border has >= 50% transparent pixels, keep alpha; otherwise flood-fill corner color
      - '#RRGGBB': flood-fill from image borders matching given hex color
    """
    out = rgba.copy()
    h, w = out.shape[:2]
    alpha = out[..., 3]

    if bg_mode == "alpha":
        out[..., 3] = np.where(alpha >= 128, 255, 0)
        return out

    border_pixels = np.concatenate(
        [out[0, :, :], out[h - 1, :, :], out[:, 0, :], out[:, w - 1, :]], axis=0
    )
    if bg_mode == "auto":
        transparent_ratio = float((border_pixels[:, 3] < 128).mean())
        if transparent_ratio >= 0.5:
            out[..., 3] = np.where(alpha >= 128, 255, 0)
            return out
        # Estimate dominant corner/border opaque color (median)
        opaque_border = border_pixels[border_pixels[:, 3] >= 128][:, :3]
        if len(opaque_border) == 0:
            out[..., 3] = np.where(alpha >= 128, 255, 0)
            return out
        key_rgb = np.median(opaque_border, axis=0).astype(np.uint8)
    else:
        key_rgb = np.array(hex_to_rgb(bg_mode), dtype=np.uint8)

    key_lab = srgb_to_oklab(key_rgb)
    img_lab = srgb_to_oklab(out[..., :3])
    dist = np.linalg.norm(img_lab - key_lab, axis=-1)
    is_bg_candidate = (alpha < 128) | (dist <= tolerance)

    visited = np.zeros((h, w), dtype=bool)
    q: deque = deque()
    for x in range(w):
        for y in (0, h - 1):
            if is_bg_candidate[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    for y in range(h):
        for x in (0, w - 1):
            if is_bg_candidate[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))

    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and is_bg_candidate[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    # Strip 1px fringe strongly tinted by key color
    fg = (~visited) & (alpha >= 128)
    out[..., 3] = np.where(fg, 255, 0)
    out[~fg, :3] = 0
    return out


def majority_vote_downsample(
    rgba: np.ndarray,
    target_w: int,
    target_h: int,
    palette: Dict[str, Any],
    *,
    coverage: float = 0.45,
    pad_for_outline: bool = False,
    supersample: int = 8,
) -> List[List[Optional[str]]]:
    """Hi-bit style majority-vote downsampling onto exact brand bead codes.

    1. Trim transparent padding around the subject.
    2. Fit into (target_w - 2*pad, target_h - 2*pad) preserving aspect ratio.
    3. Sample at supersample x supersample sub-pixels per bead cell.
    4. Index every opaque sub-pixel directly to brand palette in OKLab, then take
       strict majority vote (mode) per bead cell — NEVER averaging across edges.
    """
    h, w = rgba.shape[:2]
    fg = rgba[..., 3] >= 128
    ys, xs = np.nonzero(fg)
    if len(ys) == 0:
        raise ValueError("Source image has no visible foreground pixels after background keying")

    y0, y1 = int(ys.min()), int(ys.max()) + 1
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    crop = rgba[y0:y1, x0:x1]
    ch, cw = crop.shape[:2]

    pad = 1 if pad_for_outline else 0
    inner_w = max(1, target_w - 2 * pad)
    inner_h = max(1, target_h - 2 * pad)

    scale = min(inner_w / float(cw), inner_h / float(ch))
    fit_w = max(1, min(inner_w, int(round(cw * scale))))
    fit_h = max(1, min(inner_h, int(round(ch * scale))))

    ss_w = fit_w * supersample
    ss_h = fit_h * supersample

    # Resize RGB and alpha separately with nearest/box to avoid color bleeding from transparent area
    pil_crop = Image.fromarray(crop, mode="RGBA")
    # For crisp pixel sources where source <= target*2, NEAREST avoids blurring; otherwise LANCZOS RGB + BILINEAR alpha
    if cw <= target_w * 2 and ch <= target_h * 2:
        resized = np.array(pil_crop.resize((ss_w, ss_h), Image.NEAREST))
    else:
        # Premultiplied-safe resize: fill transparent RGB with nearest opaque neighbor average
        rgb_part = crop[..., :3].astype(np.float32)
        a_part = (crop[..., 3] >= 128).astype(np.float32)[..., None]
        # Simple 3x3 dilation of RGB into transparent ring to stop black halos during resize
        dilated = crop[..., :3].copy()
        fg_mask = crop[..., 3] >= 128
        for _ in range(3):
            empty = ~fg_mask
            if not empty.any():
                break
            shifted_sum = np.zeros_like(dilated, dtype=np.int32)
            shifted_cnt = np.zeros(fg_mask.shape, dtype=np.int32)
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                sy0, sy1 = max(0, -dy), ch - max(0, dy)
                sx0, sx1 = max(0, -dx), cw - max(0, dx)
                ty0, ty1 = max(0, dy), ch - max(0, -dy)
                tx0, tx1 = max(0, dx), cw - max(0, -dx)
                m = fg_mask[sy0:sy1, sx0:sx1]
                shifted_sum[ty0:ty1, tx0:tx1] += dilated[sy0:sy1, sx0:sx1] * m[..., None]
                shifted_cnt[ty0:ty1, tx0:tx1] += m
            fill_now = empty & (shifted_cnt > 0)
            if not fill_now.any():
                break
            dilated[fill_now] = (shifted_sum[fill_now] // shifted_cnt[fill_now, None]).astype(np.uint8)
            fg_mask = fg_mask | fill_now

        rgb_resized = np.array(Image.fromarray(dilated, mode="RGB").resize((ss_w, ss_h), Image.LANCZOS))
        a_resized = np.array(Image.fromarray(crop[..., 3], mode="L").resize((ss_w, ss_h), Image.BILINEAR))
        resized = np.dstack([rgb_resized, a_resized])

    sub_alpha = resized[..., 3] >= 128
    sub_idx = np.full((ss_h, ss_w), -1, dtype=np.int32)
    if sub_alpha.any():
        sub_idx[sub_alpha] = nearest_palette_indices(resized[sub_alpha, :3], palette["oklabs"])

    grid: List[List[Optional[str]]] = [[None for _ in range(target_w)] for _ in range(target_h)]
    off_x = (target_w - fit_w) // 2
    off_y = (target_h - fit_h) // 2
    min_votes = max(1, int(math.ceil(supersample * supersample * coverage)))
    colors = palette["colors"]

    for gy in range(fit_h):
        for gx in range(fit_w):
            block = sub_idx[
                gy * supersample : (gy + 1) * supersample,
                gx * supersample : (gx + 1) * supersample,
            ]
            valid = block[block >= 0]
            if len(valid) < min_votes:
                continue
            vals, counts = np.unique(valid, return_counts=True)
            best_idx = int(vals[int(np.argmax(counts))])
            grid[off_y + gy][off_x + gx] = colors[best_idx]["code"]

    return grid


def consolidate_max_colors(
    grid: List[List[Optional[str]]],
    palette: Dict[str, Any],
    max_colors: int,
    preserve_codes: Sequence[str] = (),
) -> List[List[Optional[str]]]:
    """Keep top frequent / perceptually distinct colors up to max_colors; remap low-frequency
    stray colors to the OKLab-nearest kept brand color."""
    if max_colors <= 0:
        return grid
    counts = Counter(c for row in grid for c in row if c is not None)
    if len(counts) <= max_colors:
        return grid

    by_code = palette["by_code"]
    kept: List[str] = []
    for code in preserve_codes:
        if code in counts and code not in kept and len(kept) < max_colors:
            kept.append(code)

    # Greedy frequency + perceptual spread (keep highest frequency first, then farthest-weighted)
    sorted_codes = [c for c, _ in counts.most_common() if c not in kept]
    if not kept and sorted_codes:
        kept.append(sorted_codes.pop(0))

    labs = {c: srgb_to_oklab(np.array(by_code[c]["rgb"], dtype=np.uint8)) for c in counts}

    while len(kept) < max_colors and sorted_codes:
        # Score each remaining color by count^0.55 * min_oklab_dist_to_kept
        best_c = None
        best_score = -1.0
        for c in sorted_codes:
            d_min = min(float(np.linalg.norm(labs[c] - labs[k])) for k in kept)
            score = (counts[c] ** 0.55) * (d_min + 0.015)
            if score > best_score:
                best_score = score
                best_c = c
        if best_c is None:
            break
        kept.append(best_c)
        sorted_codes.remove(best_c)

    remap: Dict[str, str] = {}
    for c in counts:
        if c in kept:
            remap[c] = c
        else:
            remap[c] = min(kept, key=lambda k: float(np.linalg.norm(labs[c] - labs[k])))

    return [[remap[c] if c is not None else None for c in row] for row in grid]


def clean_isolated_beads(
    grid: List[List[Optional[str]]],
    palette: Dict[str, Any],
    keep_contrast: float = 0.24,
    passes: int = 2,
) -> List[List[Optional[str]]]:
    """Remove 1-bead detached islands and replace lone interior specks with their 4-neighbor
    majority color, unless the bead strongly contrasts (like an eye or highlight glint)."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    by_code = palette["by_code"]
    lab_cache: Dict[str, np.ndarray] = {}

    def get_lab(code: str) -> np.ndarray:
        if code not in lab_cache:
            lab_cache[code] = srgb_to_oklab(np.array(by_code[code]["rgb"], dtype=np.uint8))
        return lab_cache[code]

    cur = [row[:] for row in grid]
    for _ in range(passes):
        nxt = [row[:] for row in cur]
        for y in range(h):
            for x in range(w):
                c = cur[y][x]
                if c is None:
                    continue
                n4 = []
                for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    if 0 <= ny < h and 0 <= nx < w and cur[ny][nx] is not None:
                        n4.append(cur[ny][nx])
                if len(n4) == 0:
                    # Completely detached 1-bead island -> remove
                    nxt[y][x] = None
                    continue
                if c in n4:
                    continue
                # No 4-neighbor shares its color -> check contrast vs neighbor majority
                maj_code, maj_cnt = Counter(n4).most_common(1)[0]
                if maj_cnt >= 2:
                    dist = float(np.linalg.norm(get_lab(c) - get_lab(maj_code)))
                    if dist < keep_contrast:
                        nxt[y][x] = maj_code
        cur = nxt
    return cur


def apply_1px_outline(
    grid: List[List[Optional[str]]],
    outline_code: str,
    mode: str = "outside",
) -> List[List[Optional[str]]]:
    """Add a continuous 1-bead 4-connected outline around the foreground silhouette.

    mode:
      - 'outside': draw outline on empty 4-neighbors of the silhouette (preserves interior)
      - 'unify_edge': replace outer boundary beads darker than L<0.45 with outline_code,
        and seal any gaps on the silhouette boundary
    """
    h = len(grid)
    w = len(grid[0]) if h else 0
    out = [row[:] for row in grid]

    if mode == "outside":
        to_paint: List[Tuple[int, int]] = []
        for y in range(h):
            for x in range(w):
                if grid[y][x] is not None:
                    continue
                touches_fg = False
                for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    if 0 <= ny < h and 0 <= nx < w and grid[ny][nx] is not None:
                        touches_fg = True
                        break
                if touches_fg:
                    to_paint.append((y, x))
        for y, x in to_paint:
            out[y][x] = outline_code
    elif mode == "unify_edge":
        for y in range(h):
            for x in range(w):
                if grid[y][x] is None:
                    continue
                touches_empty = False
                for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                    if not (0 <= ny < h and 0 <= nx < w) or grid[ny][nx] is None:
                        touches_empty = True
                        break
                if touches_empty:
                    out[y][x] = outline_code
    return out


def grid_to_project_json(
    grid: List[List[Optional[str]]],
    title: str,
    brand: str,
) -> Dict[str, Any]:
    h = len(grid)
    w = len(grid[0]) if h else 0
    flat_codes = [c for row in grid for c in row]
    return {
        "format": "fusebeads-project-v1",
        "title": title,
        "brand": brand,
        "width": w,
        "height": h,
        "codes": flat_codes,
    }


def load_project_json(path: Path) -> Tuple[List[List[Optional[str]]], Dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") == "fusebeads-project-v1":
        w, h = int(data["width"]), int(data["height"])
        codes = data["codes"]
        grid = [[codes[y * w + x] for x in range(w)] for y in range(h)]
        return grid, {
            "title": data.get("title") or path.stem,
            "brand": data.get("brand") or "perler",
            "width": w,
            "height": h,
        }
    # Also support site pattern library JSON (src/content/patterns/*.json)
    if "grid" in data and "legend" in data:
        brand = data.get("defaultPalette", "perler")
        pal = load_brand_palette(brand, include_clear=True)
        sym_to_code: Dict[str, str] = {}
        for sym, hx in data["legend"].items():
            if str(hx).upper() == "CLEAR":
                sym_to_code[sym] = pal["clear_color"]["code"] if pal["clear_color"] else "P19"
            else:
                rgb = np.array(hex_to_rgb(hx), dtype=np.uint8)
                idx = int(nearest_palette_indices(rgb, pal["oklabs"]))
                sym_to_code[sym] = pal["colors"][idx]["code"]
        grid = [
            [None if ch in (".", " ") else sym_to_code[ch] for ch in row]
            for row in data["grid"]
        ]
        title = data.get("title", {}).get("en") if isinstance(data.get("title"), dict) else data.get("slug", path.stem)
        return grid, {
            "title": title or path.stem,
            "brand": brand,
            "width": int(data["width"]),
            "height": int(data["height"]),
        }
    raise ValueError(f"Unsupported pattern JSON format in {path}")


def grid_to_site_pattern_json(
    grid: List[List[Optional[str]]],
    *,
    slug: str,
    title_en: str,
    title_zh: str,
    desc_en: str,
    desc_zh: str,
    category: str,
    difficulty: str,
    tags_en: List[str],
    tags_zh: List[str],
    brand: str,
    palette: Dict[str, Any],
    created_at: str,
) -> Dict[str, Any]:
    h = len(grid)
    w = len(grid[0]) if h else 0
    counts = Counter(c for row in grid for c in row if c is not None)
    by_code = palette["by_code"]
    code_to_sym: Dict[str, str] = {}
    legend: Dict[str, str] = {}

    used_syms = set()
    # Give outline/black 'K' and clear 'C' when present
    for code, _ in counts.most_common():
        cinfo = by_code[code]
        if cinfo.get("isClear") and "C" not in used_syms:
            sym = "C"
        elif code == palette["default_outline_code"] and "K" not in used_syms:
            sym = "K"
        else:
            sym = next(ch for ch in SYMBOL_POOL if ch not in used_syms)
        used_syms.add(sym)
        code_to_sym[code] = sym
        legend[sym] = "CLEAR" if cinfo.get("isClear") else cinfo["hex"].upper()

    str_grid = ["".join("." if c is None else code_to_sym[c] for c in row) for row in grid]
    return {
        "slug": slug,
        "title": {"en": title_en, "zh": title_zh},
        "description": {"en": desc_en, "zh": desc_zh},
        "category": category,
        "difficulty": difficulty,
        "tags": {"en": tags_en, "zh": tags_zh},
        "width": w,
        "height": h,
        "defaultPalette": brand,
        "legend": legend,
        "grid": str_grid,
        "createdAt": created_at,
    }


def _contrasting_text_color(rgb: Tuple[int, int, int]) -> Tuple[int, int, int]:
    luma = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return (24, 24, 27) if luma > 145 else (255, 255, 255)


def render_bead_grid_panel(
    grid: List[List[Optional[str]]],
    palette: Dict[str, Any],
    cell_px: int = 24,
    show_codes: bool = True,
    qa_highlights: Optional[Dict[Tuple[int, int], Tuple[int, int, int]]] = None,
) -> Image.Image:
    """Render blueprint grid with coordinate ruler and optional bead codes / QA highlights."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    margin = 26
    img = Image.new("RGB", (w * cell_px + margin + 8, h * cell_px + margin + 8), (255, 255, 255))
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    by_code = palette["by_code"]

    # Checkerboard empty cells + filled beads
    for y in range(h):
        for x in range(w):
            x0 = margin + x * cell_px
            y0 = margin + y * cell_px
            c = grid[y][x]
            if c is None:
                bg = (248, 248, 250) if (x + y) % 2 == 0 else (240, 240, 244)
                draw.rectangle([x0, y0, x0 + cell_px - 1, y0 + cell_px - 1], fill=bg)
            else:
                rgb = by_code[c]["rgb"]
                draw.rectangle([x0, y0, x0 + cell_px - 1, y0 + cell_px - 1], fill=rgb)
                if show_codes and cell_px >= 20:
                    tc = _contrasting_text_color(rgb)
                    draw.text((x0 + 2, y0 + max(1, (cell_px - 10) // 2)), c[:4], fill=tc, font=font)

            if qa_highlights and (y, x) in qa_highlights:
                hc = qa_highlights[(y, x)]
                draw.rectangle([x0, y0, x0 + cell_px - 1, y0 + cell_px - 1], outline=hc, width=2)

    # Grid lines & 5-cell major lines
    for x in range(w + 1):
        px = margin + x * cell_px
        col = (140, 140, 152) if x % 5 == 0 else (220, 220, 228)
        draw.line([(px, margin), (px, margin + h * cell_px)], fill=col, width=1)
        if x < w and (x == 0 or (x + 1) % 5 == 0 or x == w - 1):
            draw.text((px + 2, 6), str(x + 1), fill=(80, 80, 92), font=font)
    for y in range(h + 1):
        py = margin + y * cell_px
        col = (140, 140, 152) if y % 5 == 0 else (220, 220, 228)
        draw.line([(margin, py), (margin + w * cell_px, py)], fill=col, width=1)
        if y < h and (y == 0 or (y + 1) % 5 == 0 or y == h - 1):
            draw.text((4, py + 4), str(y + 1), fill=(80, 80, 92), font=font)

    return img


def render_medium_melt_panel(
    grid: List[List[Optional[str]]],
    palette: Dict[str, Any],
    cell_px: int = 24,
) -> Image.Image:
    """Simulate a Medium-Melt ironed finish (rounded bead squares + subtle sheen + tiny pinhole)."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    pad = 16
    img = Image.new("RGB", (w * cell_px + pad * 2, h * cell_px + pad * 2), (247, 245, 242))
    draw = ImageDraw.Draw(img)
    by_code = palette["by_code"]

    for y in range(h):
        for x in range(w):
            c = grid[y][x]
            if c is None:
                continue
            r, g, b = by_code[c]["rgb"]
            x0 = pad + x * cell_px
            y0 = pad + y * cell_px
            x1 = x0 + cell_px - 1
            y1 = y0 + cell_px - 1
            dark = (max(0, int(r * 0.78)), max(0, int(g * 0.78)), max(0, int(b * 0.78)))
            hi = (min(255, int(r + (255 - r) * 0.28)), min(255, int(g + (255 - g) * 0.28)), min(255, int(b + (255 - b) * 0.28)))
            hole = (max(0, int(r * 0.58)), max(0, int(g * 0.58)), max(0, int(b * 0.58)))
            rad = max(2, cell_px // 5)
            # Outer melted wall
            draw.rounded_rectangle([x0, y0, x1, y1], radius=rad, fill=dark)
            draw.rounded_rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], radius=max(1, rad - 1), fill=(r, g, b))
            # Soft top-left specular highlight
            draw.arc([x0 + 2, y0 + 2, x1 - 2, y1 - 2], start=200, end=290, fill=hi, width=max(1, cell_px // 12))
            # Center medium-melt pinhole
            cx = (x0 + x1) // 2
            cy = (y0 + y1) // 2
            hr = max(1, cell_px // 8)
            draw.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=hole)
    return img


def render_review_sheet(
    grid: List[List[Optional[str]]],
    palette: Dict[str, Any],
    *,
    title: str,
    source_image: Optional[Image.Image] = None,
    qa_summary: Optional[str] = None,
) -> Image.Image:
    """Create a side-by-side visual review sheet: [Source] | Grid + Codes | Medium Melt | BOM."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    cell_px = 24 if max(w, h) <= 32 else 16
    grid_panel = render_bead_grid_panel(grid, palette, cell_px=cell_px, show_codes=(cell_px >= 20))
    melt_panel = render_medium_melt_panel(grid, palette, cell_px=cell_px)

    panels: List[Tuple[str, Image.Image]] = []
    if source_image is not None:
        src = source_image.convert("RGBA")
        # Composite onto soft checker/light background
        bg = Image.new("RGBA", src.size, (245, 245, 248, 255))
        bg.alpha_composite(src)
        src_rgb = bg.convert("RGB")
        target_side = grid_panel.height
        scale = min(target_side / float(src_rgb.width), target_side / float(src_rgb.height))
        resample = Image.NEAREST if max(src_rgb.width, src_rgb.height) <= 96 else Image.LANCZOS
        src_fit = src_rgb.resize(
            (max(1, int(round(src_rgb.width * scale))), max(1, int(round(src_rgb.height * scale)))),
            resample,
        )
        panels.append(("1. Source Art", src_fit))
    panels.append((f"2. Bead Grid ({w}x{h} · {palette['brand'].upper()})", grid_panel))
    panels.append(("3. Medium-Melt Preview", melt_panel))

    counts = Counter(c for row in grid for c in row if c is not None)
    total_beads = sum(counts.values())
    bom_w = 210
    header_h = 44
    gap = 16
    max_panel_h = max(p.height for _, p in panels)
    bom_h = max(max_panel_h, 40 + len(counts) * 22)
    total_w = gap + sum(p.width + gap for _, p in panels) + bom_w + gap
    total_h = header_h + 24 + bom_h + gap

    sheet = Image.new("RGB", (total_w, total_h), (250, 250, 252))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    header_text = f"{title}  |  {w}x{h}  |  {total_beads} beads  |  {len(counts)} colors ({palette['brand'].upper()})"
    if qa_summary:
        header_text += f"  |  {qa_summary}"
    draw.rectangle([0, 0, total_w, header_h], fill=(24, 24, 27))
    draw.text((16, 15), header_text, fill=(255, 255, 255), font=font)

    cur_x = gap
    top_y = header_h + 24
    for label, p in panels:
        draw.text((cur_x, header_h + 7), label, fill=(63, 63, 70), font=font)
        sheet.paste(p, (cur_x, top_y))
        cur_x += p.width + gap

    # BOM column
    draw.text((cur_x, header_h + 7), f"4. BOM ({len(counts)} colors)", fill=(63, 63, 70), font=font)
    draw.rectangle([cur_x, top_y, cur_x + bom_w, top_y + bom_h - 4], fill=(255, 255, 255), outline=(228, 228, 231))
    by = top_y + 10
    by_code = palette["by_code"]
    for code, cnt in counts.most_common():
        cinfo = by_code[code]
        rgb = cinfo["rgb"]
        draw.rectangle([cur_x + 10, by, cur_x + 26, by + 16], fill=rgb, outline=(161, 161, 170))
        name_en = cinfo.get("name", {}).get("en", "")
        draw.text((cur_x + 34, by + 3), f"{code:<4} {cnt:>3}  {name_en[:14]}", fill=(39, 39, 42), font=font)
        by += 22

    return sheet
