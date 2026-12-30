#!/usr/bin/env python3
"""Standalone Ruler + Side-by-Side Redraw + Exact Lattice Readback engine for fusebead-pattern-forge.

Distilled from 0x0funky/agent-sprite-forge (MIT License, pixel_look.py + forge_pixelgrid.py),
adapted for real fuse-bead brands (Perler, Artkal, Hama, MARD), real pegboard safety margins
(29x29 5mm single board -> 26-row ruler; 52x52 2.6mm single board -> 48-row ruler), and
Python 3.9+ with numpy + Pillow only (zero scipy, zero external repo dependency).

Subcommands:
  ask   Flat source illustration -> 1x ruler + 1536x1024 reference.png + design.png + prompt.txt
  read  Generated 3:2 side-by-side pair -> exact lattice lock on left ruler -> phase-aligned read
        of right figure -> 1:1 brand bead pattern (.fusebeads.io.json + review.png + QA)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from collections import Counter, deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bead_core as bc  # noqa: E402
import bead_qa as bqa  # noqa: E402

WIDE_W, WIDE_H = 1536, 1024
EQUAL_L1 = 75.0       # L1 RGB difference threshold for strict 9-point ruler matching
FLAT_RANGE = 110.0    # Sum of RGB channel ranges across 25 inner points for flat-cell phase score
KEY_DIST_RGB = 75.0   # RGB Euclidean distance threshold for background key detection

KEYS: Dict[str, Tuple[Tuple[int, int, int], str, str]] = {
    "blue": ((0, 0, 255), "pure blue (#0000FF)", "pure blue"),
    "magenta": ((255, 0, 255), "pure magenta (#FF00FF)", "pure magenta"),
    "green": ((0, 255, 0), "pure green (#00FF00)", "pure green"),
}

# Target board presets -> (safe_ruler_height, recommended_cell_px, max_w, max_h)
REDRAW_BOARD_PRESETS: Dict[str, Tuple[int, int, int, int]] = {
    "keychain-14": (13, 30, 14, 14),
    "coaster-20": (19, 26, 20, 20),
    "midi-29": (26, 22, 29, 29),     # Leaves 2-3 rows headroom for hats/ears/leaves inside 29x29
    "mini-52": (48, 12, 52, 52),     # Leaves 3-4 rows headroom inside 52x52
    "midi-2x2": (54, 11, 58, 58),
}


def pick_far_key(rgb_samples: np.ndarray) -> str:
    """Pick the chroma-key color (blue, magenta, green) farthest from foreground pixels."""
    if len(rgb_samples) == 0:
        return "blue"
    pts = rgb_samples.reshape(-1, 3).astype(np.float32)
    if len(pts) > 12000:
        step = max(1, len(pts) // 12000)
        pts = pts[::step]
    best_name = "blue"
    best_score = -1.0
    for name, (rgb, _, _) in KEYS.items():
        k = np.array(rgb, dtype=np.float32)
        d = np.sqrt(((pts - k) ** 2).sum(axis=1))
        # Use 2nd percentile distance so even small patches of that hue avoid collision
        score = float(np.percentile(d, 2))
        if score > best_score:
            best_score = score
            best_name = name
    return best_name


def choose_cell_size(w: int, h: int, requested: int = 0) -> int:
    """Choose integer cell size so ruler sits cleanly in the left half of 1536x1024."""
    if requested > 0:
        if requested < 7:
            raise ValueError("--cell must be at least 7 px")
        if (w + 4) * requested > WIDE_W // 2 or (h + 6) * requested > WIDE_H:
            raise ValueError(f"--cell {requested} does not fit {w}x{h} ruler in left half of {WIDE_W}x{WIDE_H}")
        return requested
    max_by_w = (WIDE_W // 2 - 48) // max(1, w + 4)
    max_by_h = (WIDE_H - 96) // max(1, h + 4)
    return max(7, min(28, max_by_w, max_by_h))


def build_redraw_prompt(subject: str, cell: int, key_name: str, pose: str = "") -> str:
    _, key_desc, key_avoid = KEYS[key_name]
    subj = subject.strip().rstrip(".")
    pose_line = pose.strip().rstrip(".") or "exactly the pose of the first figure: the same stance, facing, and framing"
    face_extra = (
        " The face too is drawn only with whole pixels of the grid in a few flat colours: "
        "no line finer than one pixel and no soft shading."
        if cell <= 8
        else ""
    )
    return "\n\n".join([
        "Create exactly ONE wide landscape image (3:2), the same size and layout as the FIRST attached image.",
        "Two images are attached.",
        f"The FIRST image: at its left stands a pixel-art game sprite on a flat {key_desc} background, shown enlarged. "
        f"Every square of {cell} px in it is one pixel of the sprite. The rest of the picture, to the right of it, is empty.",
        f"The SECOND image is a picture of the design to redraw cleanly as pixel art: {subj}. "
        "It shows WHO to draw: the face, expression, colours, and key details, not its smooth rendering style.",
        "Reproduce the FIRST image: the same figure at the left, at exactly the same size and in the same place, "
        "the same pixel art on the same coarse, regular square pixel grid, one flat colour per pixel, hard edges, "
        "the same dark outline one pixel wide, the same colours.",
        "THE ONLY CHANGE: in the empty area to the right, add a SECOND figure: the character/object of the SECOND image, "
        "drawn as a crisp pixel-art sprite by a master pixel artist, right beside the first sprite.",
        "The second figure is drawn on the same pixel grid, with pixels exactly as large as the first figure's, and "
        "stands on the same ground line: its bottom edge sits on the exact same horizontal line as the first figure's. "
        "It is the same height as the first figure: its main silhouette matches the top and bottom lines of the first figure "
        "(only small top accessories like a leaf, stem, or hat tip may rise 1-2 pixels above). "
        "It has the same compact build, the same 1-pixel dark outline, crisp flat color zones with 2-3 shading tones, and "
        "a small clean palette suitable for fuse beads. "
        "The face reads clearly at this size, as pixel artists draw it: each eye is whole pixels of the grid, a dark pixel "
        "block with a single light shine pixel where appropriate, and nostrils/mouth are crisp whole pixels—never a dot or "
        "line smaller than one pixel." + face_extra,
        f"Pose: {pose_line}.",
        f"The two figures stand well apart and do not touch. The background stays the same flat {key_desc} everywhere, "
        f"there is no {key_avoid} on the second figure, and there is no shadow, no floor, no glow, no text, and nothing else.",
    ]) + "\n"


def grid_to_rgba(grid: List[List[Optional[str]]], palette: Dict[str, Any]) -> np.ndarray:
    h = len(grid)
    w = len(grid[0]) if h else 0
    rgba = np.zeros((h, w, 4), dtype=np.uint8)
    by_code = palette["by_code"]
    for y in range(h):
        for x in range(w):
            c = grid[y][x]
            if c is not None:
                rgba[y, x, :3] = by_code[c]["rgb"]
                rgba[y, x, 3] = 255
    return rgba


def crop_grid(grid: List[List[Optional[str]]]) -> List[List[Optional[str]]]:
    h = len(grid)
    w = len(grid[0]) if h else 0
    ys = [y for y in range(h) for x in range(w) if grid[y][x] is not None]
    xs = [x for y in range(h) for x in range(w) if grid[y][x] is not None]
    if not ys:
        raise ValueError("Ruler grid is empty")
    y0, y1 = min(ys), max(ys) + 1
    x0, x1 = min(xs), max(xs) + 1
    return [row[x0:x1] for row in grid[y0:y1]]


def cmd_ask(args: argparse.Namespace) -> int:
    in_path = Path(args.input).resolve()
    if not in_path.exists():
        print(f"error: input image not found: {in_path}", file=sys.stderr)
        return 1

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.preset:
        preset_h, preset_cell, board_w, board_h = REDRAW_BOARD_PRESETS[args.preset]
        target_h = args.height if args.height > 0 else preset_h
        req_cell = args.cell if args.cell > 0 else preset_cell
    else:
        target_h = args.height if args.height > 0 else 48
        req_cell = args.cell
        board_w, board_h = args.max_width or target_h, args.max_height or target_h

    palette = bc.load_brand_palette(args.brand, kit=args.kit, include_clear=False)
    outline_code = args.outline_code or palette["default_outline_code"]

    src_img = Image.open(in_path).convert("RGBA")
    keyed = bc.chroma_key_background(np.array(src_img), bg_mode=args.bg, tolerance=args.bg_tolerance)
    fg_mask = keyed[..., 3] >= 128
    ys, xs = np.nonzero(fg_mask)
    if len(ys) == 0:
        print("error: source image has no foreground after background keying", file=sys.stderr)
        return 1
    crop_rgba = keyed[int(ys.min()) : int(ys.max()) + 1, int(xs.min()) : int(xs.max()) + 1]
    ch, cw = crop_rgba.shape[:2]

    # Compute aspect-preserving target width for the ruler (leaving 2px width & height headroom inside board)
    inner_h = max(6, target_h - 2)
    inner_w = max(6, int(round(cw * (inner_h / float(ch)))))
    ruler_w_cap = min(max(8, board_w - 2), inner_w + 2) if args.preset else (inner_w + 2)

    ruler_grid = bc.majority_vote_downsample(
        crop_rgba,
        target_w=ruler_w_cap,
        target_h=target_h,
        palette=palette,
        coverage=0.45,
        pad_for_outline=True,
    )
    if args.max_colors > 0:
        ruler_grid = bc.consolidate_max_colors(ruler_grid, palette, max_colors=max(2, args.max_colors - 1))
    ruler_grid = bc.clean_isolated_beads(ruler_grid, palette, passes=2)
    ruler_grid = bc.apply_1px_outline(ruler_grid, outline_code=outline_code, mode="outside")
    ruler_grid = crop_grid(ruler_grid)

    ruler_rgba = grid_to_rgba(ruler_grid, palette)
    rh, rw = ruler_rgba.shape[:2]
    cell = choose_cell_size(rw, rh, requested=req_cell)

    key_name = args.key if args.key != "auto" else pick_far_key(crop_rgba[crop_rgba[..., 3] >= 128, :3])
    key_rgb = KEYS[key_name][0]

    # Place ruler at left bottom-aligned ground line on 1536x1024 canvas
    cols_total = WIDE_W // cell
    rows_total = WIDE_H // cell
    at_x = 2
    at_y = max(2, rows_total - rh - 4)

    ref_arr = np.zeros((WIDE_H, WIDE_W, 3), dtype=np.uint8)
    ref_arr[:, :] = key_rgb
    enlarged = np.repeat(np.repeat(ruler_rgba, cell, axis=0), cell, axis=1)
    y0, x0 = at_y * cell, at_x * cell
    mask_e = enlarged[..., 3] > 0
    patch = ref_arr[y0 : y0 + rh * cell, x0 : x0 + rw * cell]
    patch[mask_e] = enlarged[mask_e, :3]
    ref_arr[y0 : y0 + rh * cell, x0 : x0 + rw * cell] = patch

    ref_path = out_dir / "reference.png"
    Image.fromarray(ref_arr, mode="RGB").save(ref_path)

    # Save clean design.png on neutral mid-grey so image model sees zero chroma-key conflict
    design_pad = max(32, int(round(max(cw, ch) * 0.12)))
    design_side = max(cw, ch) + design_pad * 2
    design_bg = Image.new("RGBA", (design_side, design_side), (128, 128, 134, 255))
    design_fg = Image.fromarray(crop_rgba, mode="RGBA")
    design_bg.alpha_composite(design_fg, ((design_side - cw) // 2, (design_side - ch) // 2))
    design_path = out_dir / "design.png"
    design_bg.convert("RGB").save(design_path)

    ruler_path = out_dir / "ruler.png"
    Image.fromarray(ruler_rgba, mode="RGBA").save(ruler_path)

    prompt_text = build_redraw_prompt(args.subject, cell=cell, key_name=key_name, pose=args.pose)
    prompt_path = out_dir / "prompt.txt"
    prompt_path.write_text(prompt_text, encoding="utf-8")

    request = {
        "schema": "fusebead.redraw_request.v1",
        "brand": args.brand,
        "kit": args.kit,
        "maxColors": args.max_colors,
        "outlineCode": outline_code,
        "preset": args.preset or None,
        "boardMax": [board_w, board_h],
        "canvas": [WIDE_W, WIDE_H],
        "cell": cell,
        "masterAt": [at_x, at_y],
        "rulerSize": [rw, rh],
        "key": key_name,
        "keyRgb": list(key_rgb),
        "subject": args.subject,
        "files": {
            "reference": str(ref_path),
            "design": str(design_path),
            "ruler": str(ruler_path),
            "prompt": str(prompt_path),
        },
    }
    req_path = out_dir / "request.json"
    req_path.write_text(json.dumps(request, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": "ok",
        "reference": str(ref_path),
        "design": str(design_path),
        "prompt": str(prompt_path),
        "request": str(req_path),
        "rulerSize": [rw, rh],
        "boardMax": [board_w, board_h],
        "cell": cell,
        "key": key_name,
    }, ensure_ascii=False))
    return 0


# --------------------------------------------------------------------------- lattice fitting & readback

def _place_ruler(
    img: np.ndarray,
    ruler: np.ndarray,
    cells: List[float],
    shifts: np.ndarray,
    at: Sequence[int],
) -> Tuple[int, float, float, float]:
    rows, cols = ruler.shape[:2]
    on = ruler[..., 3] > 0
    want = ruler[..., :3].astype(np.float32)
    h_lim, w_lim = img.shape[0] - 1, img.shape[1] - 1
    best = (-1, cells[len(cells) // 2], 0.0, 0.0)
    col_idx = at[0] + np.arange(cols) + 0.5
    row_idx = at[1] + np.arange(rows) + 0.5

    for c in cells:
        base_x = col_idx * c
        base_y = row_idx * c
        for dy in shifts:
            ys = np.clip(base_y + dy, 0, h_lim).astype(np.int64)
            for dx in shifts:
                xs = np.clip(base_x + dx, 0, w_lim).astype(np.int64)
                got = img[np.ix_(ys, xs)]
                score = int(((np.abs(got - want).sum(axis=2) < EQUAL_L1) & on).sum())
                if score > best[0]:
                    best = (score, float(c), float(dx), float(dy))
    return best


def fit_lattice(
    rgb: np.ndarray,
    ruler: np.ndarray,
    expected_cell: float,
    at: Sequence[int],
    spread: float = 1.2,
    reach: float = 42.0,
) -> Dict[str, Any]:
    """Locate the left ruler on the generated image via 9-point strict cell matching."""
    a = np.asarray(rgb, dtype=np.float32)[..., :3]
    rows, cols = ruler.shape[:2]
    on = ruler[..., 3] > 0
    want = ruler[..., :3].astype(np.float32)
    total = int(on.sum())
    h_lim, w_lim = a.shape[0] - 1, a.shape[1] - 1

    def strict(c: float, ox: float, oy: float) -> int:
        xs = ox + (at[0] + np.arange(cols) + 0.5) * c
        ys = oy + (at[1] + np.arange(rows) + 0.5) * c
        worst = np.zeros((rows, cols), dtype=np.float32)
        for dy in (-0.25 * c, 0.0, 0.25 * c):
            y_i = np.clip(ys + dy, 0, h_lim).astype(np.int64)
            for dx in (-0.25 * c, 0.0, 0.25 * c):
                x_i = np.clip(xs + dx, 0, w_lim).astype(np.int64)
                got = a[np.ix_(y_i, x_i)]
                worst = np.maximum(worst, np.abs(got - want).sum(axis=2))
        return int(((worst < EQUAL_L1) & on).sum())

    step = max(1.0, round(expected_cell / 5.0))
    coarse_cells = [float(c) for c in np.arange(max(4.0, expected_cell - spread), expected_cell + spread + 1e-6, 0.15)]
    _, c0, x0, y0 = _place_ruler(a, ruler, coarse_cells, np.arange(-reach, reach + 1e-6, step), at)

    mid_x, mid_y = at[0] + cols / 2.0, at[1] + rows / 2.0
    px, py = x0 + mid_x * c0, y0 + mid_y * c0
    slack = max(1, int(round(0.005 * total)))
    fine_cells = [float(c) for c in np.arange(max(4.0, c0 - 0.6), c0 + 0.6 + 1e-6, 0.05)]
    found = []
    for c in fine_cells:
        best_c = max(
            (strict(c, px + dx - mid_x * c, py + dy - mid_y * c), -abs(dx) - abs(dy), float(dx), float(dy))
            for dy in np.arange(-step, step + 1e-6, 1.0)
            for dx in np.arange(-step, step + 1e-6, 1.0)
        )
        found.append(best_c)

    top = max(item[0] for item in found)
    peak = max(range(len(fine_cells)), key=lambda i: (found[i][0], -abs(fine_cells[i] - expected_cell)))
    lo = hi = peak
    while lo > 0 and found[lo - 1][0] >= top - slack:
        lo -= 1
    while hi < len(fine_cells) - 1 and found[hi + 1][0] >= top - slack:
        hi += 1
    c1 = (fine_cells[lo] + fine_cells[hi]) / 2.0
    near = min(range(len(fine_cells)), key=lambda i: abs(fine_cells[i] - c1))
    x1 = px + found[near][2] - mid_x * c1
    y1 = py + found[near][3] - mid_y * c1
    count = strict(c1, x1, y1)

    def mid_shift(fn) -> float:
        s_lo = s_hi = 0
        lim = int(math.ceil(c1))
        while s_lo > -lim and fn(s_lo - 1) >= count - slack:
            s_lo -= 1
        while s_hi < lim and fn(s_hi + 1) >= count - slack:
            s_hi += 1
        return (s_lo + s_hi) / 2.0

    x1 += mid_shift(lambda d: strict(c1, x1 + d, y1))
    y1 += mid_shift(lambda d: strict(c1, x1, y1 + d))
    count = strict(c1, x1, y1)
    return {
        "cell": round(c1, 3),
        "offset": [round(x1, 2), round(y1, 2)],
        "equal": int(count),
        "cells": total,
        "share": round(count / float(max(1, total)), 4),
    }


def _flat_cells(a: np.ndarray, cell: float, ox: float, oy: float, cols: int, rows: int) -> np.ndarray:
    low = high = None
    h_lim, w_lim = a.shape[0] - 1, a.shape[1] - 1
    for fy in np.linspace(0.25, 0.75, 5):
        ys = np.clip(oy + (np.arange(rows) + fy) * cell, 0, h_lim).astype(np.int64)
        for fx in np.linspace(0.25, 0.75, 5):
            xs = np.clip(ox + (np.arange(cols) + fx) * cell, 0, w_lim).astype(np.int64)
            got = a[np.ix_(ys, xs)]
            low = got if low is None else np.minimum(low, got)
            high = got if high is None else np.maximum(high, got)
    return (high - low).sum(axis=2) < FLAT_RANGE


def find_right_phase(rgb: np.ndarray, cell: float, offset: Sequence[float], box: Tuple[int, int, int, int]) -> Tuple[float, float]:
    """Find sub-cell (dx, dy) where the right figure's cells are maximally flat."""
    a = np.asarray(rgb, dtype=np.float32)[..., :3]
    c0, r0, c1, r1 = box
    cols, rows = max(1, c1 - c0), max(1, r1 - r0)

    def flat_score(dx: float, dy: float) -> int:
        return int(_flat_cells(a, cell, offset[0] + dx + c0 * cell, offset[1] + dy + r0 * cell, cols, rows).sum())

    half = max(1, int(cell // 2))
    score, _, best_dx, best_dy = max(
        (flat_score(x, y), -abs(x) - abs(y), x, y)
        for y in range(-half, half + 1)
        for x in range(-half, half + 1)
    )
    slack = max(1, int(round(0.005 * score)))

    def mid_shift(fn) -> float:
        lo = hi = 0
        while lo > -half and fn(lo - 1) >= score - slack:
            lo -= 1
        while hi < half and fn(hi + 1) >= score - slack:
            hi += 1
        return (lo + hi) / 2.0

    dx = best_dx + mid_shift(lambda d: flat_score(best_dx + d, best_dy))
    dy = best_dy + mid_shift(lambda d: flat_score(best_dx, best_dy + d))
    return float(dx), float(dy)


def read_lattice(rgb: np.ndarray, cell: float, offset: Sequence[float], cols: int, rows: int, inner: float = 0.22) -> np.ndarray:
    a = np.asarray(rgb, dtype=np.float32)[..., :3]
    out = np.zeros((rows, cols, 3), dtype=np.float32)
    m = inner * cell
    h, w = a.shape[:2]
    for j in range(rows):
        y0 = max(0, int(round(offset[1] + j * cell + m)))
        y1 = min(h, max(y0 + 1, int(round(offset[1] + (j + 1) * cell - m))))
        if y0 >= h or y1 <= 0:
            continue
        for i in range(cols):
            x0 = max(0, int(round(offset[0] + i * cell + m)))
            x1 = min(w, max(x0 + 1, int(round(offset[0] + (i + 1) * cell - m))))
            if x0 >= w or x1 <= 0:
                continue
            part = a[y0:y1, x0:x1]
            if part.size:
                out[j, i] = np.median(part.reshape(-1, 3), axis=0)
    return out


def extract_right_sprite(
    pic_rgb: np.ndarray,
    fit: Dict[str, Any],
    request: Dict[str, Any],
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Extract the right-hand redrawn figure cleanly on its own phase-aligned lattice."""
    cell = float(fit["cell"])
    ox, oy = float(fit["offset"][0]), float(fit["offset"][1])
    h_px, w_px = pic_rgb.shape[:2]
    cols = max(1, int(math.floor((w_px - ox) / cell)))
    rows = max(1, int(math.floor((h_px - oy) / cell)))

    # Measure actual border key color from the generated image
    ring = 8
    border = np.concatenate([
        pic_rgb[:ring].reshape(-1, 3),
        pic_rgb[-ring:].reshape(-1, 3),
        pic_rgb[:, :ring].reshape(-1, 3),
        pic_rgb[:, -ring:].reshape(-1, 3),
    ], axis=0)
    key_rgb = np.median(border, axis=0).astype(np.float32)

    # First rough read to locate the right-hand figure beyond the left ruler
    rough = read_lattice(pic_rgb, cell, (ox, oy), cols, rows)
    dist_key = np.sqrt(((rough - key_rgb) ** 2).sum(axis=2))
    fg_rough = dist_key > KEY_DIST_RGB

    ruler_right_col = int(request["masterAt"][0]) + int(request["rulerSize"][0]) + 2
    right_mask = fg_rough.copy()
    right_mask[:, : min(cols, ruler_right_col)] = False

    # Keep the largest connected component(s) of reasonable size (>= 4 cells) on the right half
    ys, xs = np.nonzero(right_mask)
    if len(ys) == 0:
        raise ValueError("No second figure found to the right of the ruler in generated image")

    box = (max(0, int(xs.min()) - 1), max(0, int(ys.min()) - 1), min(cols, int(xs.max()) + 2), min(rows, int(ys.max()) + 2))
    dx, dy = find_right_phase(pic_rgb, cell, (ox, oy), box)

    b_cols = box[2] - box[0]
    b_rows = box[3] - box[1]
    fine_ox = ox + dx + box[0] * cell
    fine_oy = oy + dy + box[1] * cell
    fine = read_lattice(pic_rgb, cell, (fine_ox, fine_oy), b_cols, b_rows)

    # Background keying on fine cells: flood-fill from box border for key-like cells + strip key-tinted fringe
    d_key = np.sqrt(((fine - key_rgb) ** 2).sum(axis=2))
    is_bg_cand = d_key < KEY_DIST_RGB * 1.15
    visited = np.zeros((b_rows, b_cols), dtype=bool)
    q: deque = deque()
    for x in range(b_cols):
        for y in (0, b_rows - 1):
            if is_bg_cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    for y in range(b_rows):
        for x in (0, b_cols - 1):
            if is_bg_cand[y, x] and not visited[y, x]:
                visited[y, x] = True
                q.append((y, x))
    while q:
        cy, cx = q.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < b_rows and 0 <= nx < b_cols and not visited[ny, nx] and is_bg_cand[ny, nx]:
                visited[ny, nx] = True
                q.append((ny, nx))

    fg = ~visited
    # Strip outer edge cells strongly leaning toward the pure key channel (blue/green/magenta spill)
    key_high = key_rgb > 127.5
    for _ in range(2):
        if not fg.any():
            break
        # Edge cells touching background
        padded = np.pad(fg, 1, mode="constant", constant_values=False)
        is_edge = fg & ~(padded[:-2, 1:-1] & padded[2:, 1:-1] & padded[1:-1, :-2] & padded[1:-1, 2:])
        if key_high.any() and not key_high.all():
            lead = fine[..., key_high].min(axis=-1) - fine[..., ~key_high].max(axis=-1)
            spill = is_edge & ((d_key < KEY_DIST_RGB * 1.45) | (lead > 55.0))
        else:
            spill = is_edge & (d_key < KEY_DIST_RGB * 1.45)
        if not spill.any():
            break
        fg[spill] = False

    # Drop tiny detached specks (< 4 cells)
    seen = np.zeros_like(fg)
    comps: List[List[Tuple[int, int]]] = []
    for y in range(b_rows):
        for x in range(b_cols):
            if fg[y, x] and not seen[y, x]:
                comp = []
                qq: deque = deque([(y, x)])
                seen[y, x] = True
                while qq:
                    cy, cx = qq.popleft()
                    comp.append((cy, cx))
                    for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                        if 0 <= ny < b_rows and 0 <= nx < b_cols and fg[ny, nx] and not seen[ny, nx]:
                            seen[ny, nx] = True
                            qq.append((ny, nx))
                comps.append(comp)
    for comp in comps:
        if len(comp) < 4:
            for cy, cx in comp:
                fg[cy, cx] = False

    ys2, xs2 = np.nonzero(fg)
    if len(ys2) == 0:
        raise ValueError("Extracted right figure became empty after key cleanup")
    y0, y1 = int(ys2.min()), int(ys2.max()) + 1
    x0, x1 = int(xs2.min()), int(xs2.max()) + 1

    rgba = np.zeros((y1 - y0, x1 - x0, 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(np.round(fine[y0:y1, x0:x1]), 0, 255).astype(np.uint8)
    rgba[..., 3] = np.where(fg[y0:y1, x0:x1], 255, 0)
    rgba[rgba[..., 3] == 0, :3] = 0
    return rgba, {"phaseShift": [round(dx, 2), round(dy, 2)], "keyMeasured": [round(float(v), 1) for v in key_rgb]}


def cmd_read(args: argparse.Namespace) -> int:
    img_path = Path(args.image).resolve()
    req_dir = Path(args.request).resolve()
    req_path = req_dir / "request.json" if req_dir.is_dir() else req_dir
    if not img_path.exists() or not req_path.exists():
        print("error: --image or --request path not found", file=sys.stderr)
        return 1

    request = json.loads(req_path.read_text(encoding="utf-8"))
    ruler_path = Path(request["files"]["ruler"])
    if not ruler_path.exists():
        ruler_path = req_path.parent / "ruler.png"
    ruler_rgba = np.array(Image.open(ruler_path).convert("RGBA"))
    pic_rgb = np.array(Image.open(img_path).convert("RGB"))

    expected_cell = float(request["cell"]) * (pic_rgb.shape[1] / float(request["canvas"][0]))
    fit = fit_lattice(pic_rgb, ruler_rgba, expected_cell=expected_cell, at=request["masterAt"])
    if fit["share"] < 0.75:
        print(
            f"error: generated image did not reproduce the left ruler accurately "
            f"(rulerEqualShare={fit['share']}, expected >= 0.75). Regenerate with the exact prompt.",
            file=sys.stderr,
        )
        return 1

    sprite_rgba, read_meta = extract_right_sprite(pic_rgb, fit, request)
    sh, sw = sprite_rgba.shape[:2]

    brand = args.brand or request.get("brand") or "perler"
    kit = args.kit or request.get("kit") or "full"
    max_colors = args.max_colors if args.max_colors >= 0 else int(request.get("maxColors") or 10)
    palette = bc.load_brand_palette(brand, kit=kit, include_clear=False)

    # Exact 1:1 mapping of every opaque extracted pixel to real brand OKLab color
    fg = sprite_rgba[..., 3] >= 128
    idx_map = np.full((sh, sw), -1, dtype=np.int32)
    idx_map[fg] = bc.nearest_palette_indices(sprite_rgba[fg, :3], palette["oklabs"])
    colors = palette["colors"]
    grid: List[List[Optional[str]]] = [
        [None if idx_map[y, x] < 0 else colors[int(idx_map[y, x])]["code"] for x in range(sw)]
        for y in range(sh)
    ]

    if max_colors > 0:
        grid = bc.consolidate_max_colors(grid, palette, max_colors=max_colors)

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    slug = (args.slug or "pattern").lower().replace("_", "-").replace(" ", "-")
    title_en = args.title_en or slug.replace("-", " ").title()
    title_zh = args.title_zh or title_en

    # Save raw 1x extracted RGBA sprite + Studio project JSON + optional site pattern JSON
    sprite_path = out_dir / f"{slug}-1x.png"
    Image.fromarray(sprite_rgba, mode="RGBA").save(sprite_path)

    proj_path = out_dir / f"{slug}.fusebeads.io.json"
    proj_path.write_text(
        json.dumps(bc.grid_to_project_json(grid, title=slug, brand=brand), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    site_path: Optional[Path] = None
    if args.emit_site_pattern:
        site_json = bc.grid_to_site_pattern_json(
            grid,
            slug=slug,
            title_en=title_en,
            title_zh=title_zh,
            desc_en=args.desc_en or f"Original {sw}x{sh} {brand.title()} fuse bead pattern for {title_en}.",
            desc_zh=args.desc_zh or f"原创 {sw}×{sh} 拼豆图纸：{title_zh}，支持跨品牌色号换算与单板跟拼。",
            category=args.category,
            difficulty=args.difficulty,
            tags_en=[slug, args.category, f"{sw}x{sh}"],
            tags_zh=[title_zh, f"{sw}x{sh}"],
            brand=brand,
            palette=palette,
            created_at=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        site_path = out_dir / f"{slug}.pattern.json"
        site_path.write_text(json.dumps(site_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Side-by-side ruler vs extracted redraw comparison image
    zoom = max(4, min(14, 360 // max(sh, ruler_rgba.shape[0])))
    r_big = Image.fromarray(ruler_rgba, mode="RGBA").resize((ruler_rgba.shape[1] * zoom, ruler_rgba.shape[0] * zoom), Image.NEAREST)
    s_big = Image.fromarray(sprite_rgba, mode="RGBA").resize((sw * zoom, sh * zoom), Image.NEAREST)
    cmp_w = r_big.width + s_big.width + 64
    cmp_h = max(r_big.height, s_big.height) + 64
    cmp_img = Image.new("RGBA", (cmp_w, cmp_h), (78, 82, 92, 255))
    cmp_img.alpha_composite(r_big, (20, cmp_h - 20 - r_big.height))
    cmp_img.alpha_composite(s_big, (44 + r_big.width, cmp_h - 20 - s_big.height))
    cmp_rgb = cmp_img.convert("RGB")
    draw = ImageDraw.Draw(cmp_rgb)
    font = ImageFont.load_default()
    draw.text((20, 12), f"1. Ruler ({ruler_rgba.shape[1]}x{ruler_rgba.shape[0]})", fill=(244, 244, 245), font=font)
    draw.text((44 + r_big.width, 12), f"2. Redrawn 1x ({sw}x{sh}, rulerMatch={fit['share']*100:.1f}%)", fill=(167, 243, 208), font=font)
    cmp_path = out_dir / "redraw-compare.png"
    cmp_rgb.save(cmp_path)

    # Full bead review sheet
    review_path = out_dir / "review.png"
    bc.render_review_sheet(
        grid,
        palette,
        title=f"{title_en} (Redraw {sw}x{sh})",
        source_image=Image.fromarray(sprite_rgba, mode="RGBA"),
    ).save(review_path)

    # Run inline physical QA checks
    comps = bqa.find_4_components(grid)
    diag = bqa.find_diagonal_only_joints(grid)
    tips = bqa.find_fragile_tips(grid)
    counts = Counter(c for row in grid for c in row if c is not None)
    board_max = request.get("boardMax") or [sw, sh]
    fits_board = sw <= int(board_max[0]) and sh <= int(board_max[1])

    summary = {
        "status": "ok",
        "slug": slug,
        "brand": brand,
        "size": [sw, sh],
        "boardMax": board_max,
        "fitsTargetBoard": fits_board,
        "rulerFit": fit,
        "readMeta": read_meta,
        "totalBeads": sum(counts.values()),
        "colorCount": len(counts),
        "bom": dict(counts.most_common()),
        "qa": {
            "components": len(comps),
            "diagonalBridges": len(diag),
            "fragileTips": len(tips),
            "rareColors": {c: n for c, n in counts.items() if n <= 2},
        },
        "files": {
            "sprite1x": str(sprite_path),
            "projectJson": str(proj_path),
            "sitePatternJson": str(site_path) if site_path else None,
            "redrawComparePng": str(cmp_path),
            "reviewPng": str(review_path),
        },
    }
    (out_dir / "meta.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False))
    return 0


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Standalone Ruler + Side-by-Side Redraw engine for fuse beads.")
    sub = p.add_subparsers(dest="cmd", required=True)

    pa = sub.add_parser("ask", help="Build 1x ruler, 1536x1024 reference.png, design.png, and prompt.txt.")
    pa.add_argument("--input", required=True, help="Clean flat-shaded source illustration PNG/JPG")
    pa.add_argument("--output-dir", required=True, help="Output folder for ask artifacts")
    pa.add_argument("--subject", required=True, help="Short precise description of who/what is drawn")
    pa.add_argument("--pose", default="", help="Optional pose/framing wording")
    pa.add_argument("--brand", default="perler", choices=["perler", "artkal", "hama", "mard"])
    pa.add_argument("--kit", default="full", choices=["starter-24", "kit-48", "full"])
    pa.add_argument("--preset", default="midi-29", choices=[""] + list(REDRAW_BOARD_PRESETS.keys()))
    pa.add_argument("--height", type=int, default=0, help="Override ruler height in rows (0 = preset safe height)")
    pa.add_argument("--cell", type=int, default=0, help="Override cell size in px (0 = auto)")
    pa.add_argument("--max-width", type=int, default=0, help="Target board max width when --preset is empty")
    pa.add_argument("--max-height", type=int, default=0, help="Target board max height when --preset is empty")
    pa.add_argument("--max-colors", type=int, default=10, help="Target max brand colors (default 10)")
    pa.add_argument("--outline-code", default="", help="Optional brand outline code (e.g. P18, P12, H7, G13)")
    pa.add_argument("--bg", default="auto", help="Source background keying: auto | alpha | #RRGGBB")
    pa.add_argument("--bg-tolerance", type=float, default=0.12)
    pa.add_argument("--key", default="auto", choices=["auto", "blue", "magenta", "green"])
    pa.set_defaults(func=cmd_ask)

    pr = sub.add_parser("read", help="Read generated 3:2 side-by-side redraw onto exact 1:1 brand beads.")
    pr.add_argument("--image", required=True, help="Generated 3:2 side-by-side image")
    pr.add_argument("--request", required=True, help="Folder or request.json produced by 'ask'")
    pr.add_argument("--output-dir", required=True, help="Output folder for bead pattern & review sheets")
    pr.add_argument("--slug", default="pattern")
    pr.add_argument("--title-en", default="")
    pr.add_argument("--title-zh", default="")
    pr.add_argument("--desc-en", default="")
    pr.add_argument("--desc-zh", default="")
    pr.add_argument("--brand", default="", choices=["", "perler", "artkal", "hama", "mard"])
    pr.add_argument("--kit", default="", choices=["", "starter-24", "kit-48", "full"])
    pr.add_argument("--max-colors", type=int, default=-1, help="Override max colors (-1 = use request, 0 = unlimited)")
    pr.add_argument("--emit-site-pattern", action="store_true")
    pr.add_argument("--category", default="animals")
    pr.add_argument("--difficulty", default="beginner")
    pr.set_defaults(func=cmd_read)

    return p.parse_args()


def main() -> int:
    args = parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
