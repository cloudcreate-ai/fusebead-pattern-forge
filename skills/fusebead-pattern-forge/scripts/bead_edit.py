#!/usr/bin/env python3
"""Surgical cell-by-cell fuse bead pattern editor (adapted from agent-sprite-forge's pixel_edit.py).

Subcommands:
  show   Print the bead grid as a 1-indexed coordinate ASCII matrix + symbol-to-brand-code legend
  apply  Apply declarative JSON edits with optional `keep` protection boxes, and emit before/after diff

Supported edit verbs inside edits.json:
  {
    "keep": [[x1, y1, x2, y2]],            // 1-indexed inclusive boxes that may NOT be modified
    "edits": [
      {"put": ["..KK..", ".KRRK."], "at": [x1, y1], "codes": {"K": "P18", "R": "P05"}},
      {"erase": [x1, y1, x2, y2], "only": ["P12"]},
      {"recolor": [x1, y1, x2, y2], "map": {"P88": "P18", "P82": "P18"}},
      {"fill": [x1, y1, x2, y2], "code": "P18", "only": ["P88"]},
      {"outline": "unify_edge", "code": "P18"},
      {"outline": "outside", "code": "P18"},
      {"reinforce_clear": true}
    ]
  }
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bead_core as bc  # noqa: E402


def cmd_show(args: argparse.Namespace) -> int:
    in_path = Path(args.input).resolve()
    grid, info = bc.load_project_json(in_path)
    palette = bc.load_brand_palette(info["brand"], include_clear=True)
    h, w = info["height"], info["width"]

    if args.box:
        x1, y1, x2, y2 = [int(v) for v in args.box.split(",")]
    else:
        x1, y1, x2, y2 = 1, 1, w, h

    x1, y1 = max(1, x1), max(1, y1)
    x2, y2 = min(w, x2), min(h, y2)

    counts = Counter(c for row in grid for c in row if c is not None)
    code_to_sym: Dict[str, str] = {}
    used = set()
    for code, _ in counts.most_common():
        cinfo = palette["by_code"][code]
        if cinfo.get("isClear") and "C" not in used:
            sym = "C"
        elif code == palette["default_outline_code"] and "K" not in used:
            sym = "K"
        else:
            sym = next(ch for ch in bc.SYMBOL_POOL if ch not in used)
        used.add(sym)
        code_to_sym[code] = sym

    print(f"# {info['title']} ({w}x{h} · {info['brand'].upper()} · {sum(counts.values())} beads · {len(counts)} colors)")
    print("# Legend:")
    for code, cnt in counts.most_common():
        cinfo = palette["by_code"][code]
        name = cinfo.get("name", {}).get("en", "")
        print(f"#   {code_to_sym[code]} = {code:<4} ({cinfo['hex']}, {name}, {cnt} beads)")
    print("#   . = empty")

    # 1-indexed column tens/ones header
    cols = list(range(x1, x2 + 1))
    print("     " + "".join(str(c // 10) if c >= 10 else " " for c in cols))
    print("     " + "".join(str(c % 10) for c in cols))
    for y in range(y1, y2 + 1):
        line = "".join("." if grid[y - 1][x - 1] is None else code_to_sym[grid[y - 1][x - 1]] for x in cols)
        print(f"{y:>3}: {line}")

    if args.output_png:
        out_png = Path(args.output_png).resolve()
        out_png.parent.mkdir(parents=True, exist_ok=True)
        bc.render_bead_grid_panel(grid, palette, cell_px=26 if max(w, h) <= 32 else 18).save(out_png)
    return 0


def _in_box(x1: int, y1: int, box: List[int]) -> bool:
    bx1, by1, bx2, by2 = box
    return bx1 <= x1 <= bx2 and by1 <= y1 <= by2


def _reinforce_diagonal_pinches(
    grid: List[List[Optional[str]]],
    clear_code: str,
) -> List[List[Optional[str]]]:
    """Fill one empty corner of each 2x2 diagonal-only pinch with a Clear bead so it stays sturdy."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    out = [row[:] for row in grid]
    for y in range(h - 1):
        for x in range(w - 1):
            a = out[y][x] is not None
            b = out[y][x + 1] is not None
            c = out[y + 1][x] is not None
            d = out[y + 1][x + 1] is not None
            if a and d and not b and not c:
                out[y][x + 1] = clear_code
            elif b and c and not a and not d:
                out[y][x] = clear_code
    return out


def cmd_apply(args: argparse.Namespace) -> int:
    in_path = Path(args.input).resolve()
    spec_path = Path(args.edits).resolve()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    before, info = bc.load_project_json(in_path)
    palette = bc.load_brand_palette(info["brand"], include_clear=True)
    h, w = info["height"], info["width"]
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    keep_boxes: List[List[int]] = spec.get("keep") or []
    edits: List[Dict[str, Any]] = spec.get("edits") or []

    grid = [row[:] for row in before]

    def can_edit(x1: int, y1: int) -> bool:
        return not any(_in_box(x1, y1, kb) for kb in keep_boxes)

    for idx, ed in enumerate(edits):
        if "put" in ed:
            rows = ed["put"]
            at_x, at_y = ed.get("at", [1, 1])
            codes_map = ed.get("codes") or {}
            for dy, rstr in enumerate(rows):
                for dx, ch in enumerate(rstr):
                    if ch == ".":
                        continue
                    x1, y1 = at_x + dx, at_y + dy
                    if not (1 <= x1 <= w and 1 <= y1 <= h):
                        raise ValueError(f"edit[{idx}] put out of bounds at ({x1},{y1})")
                    if not can_edit(x1, y1):
                        continue
                    if ch == "_":
                        grid[y1 - 1][x1 - 1] = None
                    else:
                        code = codes_map[ch]
                        if code not in palette["by_code"]:
                            raise ValueError(f"edit[{idx}] unknown brand code {code!r}")
                        grid[y1 - 1][x1 - 1] = code
        elif "erase" in ed:
            bx1, by1, bx2, by2 = ed["erase"]
            only = set(ed["only"]) if ed.get("only") else None
            for y1 in range(max(1, by1), min(h, by2) + 1):
                for x1 in range(max(1, bx1), min(w, bx2) + 1):
                    if not can_edit(x1, y1):
                        continue
                    cur = grid[y1 - 1][x1 - 1]
                    if cur is not None and (only is None or cur in only):
                        grid[y1 - 1][x1 - 1] = None
        elif "recolor" in ed:
            bx1, by1, bx2, by2 = ed["recolor"]
            cmap: Dict[str, str] = ed["map"]
            for dst in cmap.values():
                if dst not in palette["by_code"]:
                    raise ValueError(f"edit[{idx}] unknown brand code {dst!r}")
            for y1 in range(max(1, by1), min(h, by2) + 1):
                for x1 in range(max(1, bx1), min(w, bx2) + 1):
                    if not can_edit(x1, y1):
                        continue
                    cur = grid[y1 - 1][x1 - 1]
                    if cur in cmap:
                        grid[y1 - 1][x1 - 1] = cmap[cur]
        elif "fill" in ed:
            bx1, by1, bx2, by2 = ed["fill"]
            code = ed["code"]
            if code not in palette["by_code"]:
                raise ValueError(f"edit[{idx}] unknown brand code {code!r}")
            only = set(ed["only"]) if ed.get("only") else None
            for y1 in range(max(1, by1), min(h, by2) + 1):
                for x1 in range(max(1, bx1), min(w, bx2) + 1):
                    if not can_edit(x1, y1):
                        continue
                    cur = grid[y1 - 1][x1 - 1]
                    if cur is not None and (only is None or cur in only):
                        grid[y1 - 1][x1 - 1] = code
        elif "outline" in ed:
            mode = ed["outline"]
            code = ed.get("code") or palette["default_outline_code"]
            outlined = bc.apply_1px_outline(grid, outline_code=code, mode=mode)
            for y1 in range(1, h + 1):
                for x1 in range(1, w + 1):
                    if can_edit(x1, y1):
                        grid[y1 - 1][x1 - 1] = outlined[y1 - 1][x1 - 1]
        elif ed.get("reinforce_clear"):
            clear_code = ed.get("code") or (palette["clear_color"]["code"] if palette["clear_color"] else None)
            if not clear_code:
                raise ValueError(f"Brand {info['brand']} has no Clear bead defined")
            reinforced = _reinforce_diagonal_pinches(grid, clear_code)
            for y1 in range(1, h + 1):
                for x1 in range(1, w + 1):
                    if can_edit(x1, y1):
                        grid[y1 - 1][x1 - 1] = reinforced[y1 - 1][x1 - 1]
        else:
            raise ValueError(f"edit[{idx}] has unrecognized verb: {list(ed.keys())}")

    changed_cells = [
        (x + 1, y + 1)
        for y in range(h)
        for x in range(w)
        if before[y][x] != grid[y][x]
    ]

    slug = (args.slug or info["title"]).lower().replace("_", "-").replace(" ", "-")
    proj_path = out_dir / f"{slug}.fusebeads.io.json"
    proj_path.write_text(
        json.dumps(bc.grid_to_project_json(grid, title=slug, brand=info["brand"]), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    site_path: Optional[Path] = None
    if args.emit_site_pattern:
        site_json = bc.grid_to_site_pattern_json(
            grid,
            slug=slug,
            title_en=args.title_en or slug.replace("-", " ").title(),
            title_zh=args.title_zh or args.title_en or slug,
            desc_en=args.desc_en or f"Hand-polished {w}x{h} {info['brand'].title()} fuse bead pattern.",
            desc_zh=args.desc_zh or f"精修 {w}×{h} 拼豆图纸，单板适配、色号纯净。",
            category=args.category,
            difficulty=args.difficulty,
            tags_en=[slug, args.category, f"{w}x{h}"],
            tags_zh=[args.title_zh or slug, f"{w}x{h}"],
            brand=info["brand"],
            palette=palette,
            created_at=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        site_path = out_dir / f"{slug}.pattern.json"
        site_path.write_text(json.dumps(site_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Render before/after diff + review sheet
    cell_px = 22 if max(w, h) <= 32 else 15
    p_before = bc.render_medium_melt_panel(before, palette, cell_px=cell_px)
    p_after = bc.render_medium_melt_panel(grid, palette, cell_px=cell_px)
    diff = Image.new("RGB", (p_before.width + p_after.width + 36, max(p_before.height, p_after.height) + 46), (250, 250, 252))
    draw = ImageDraw.Draw(diff)
    font = ImageFont.load_default()
    draw.text((12, 12), f"Before ({info['title']})", fill=(63, 63, 70), font=font)
    draw.text((p_before.width + 24, 12), f"After ({len(changed_cells)} cells edited)", fill=(22, 101, 52), font=font)
    diff.paste(p_before, (12, 34))
    diff.paste(p_after, (p_before.width + 24, 34))
    diff_path = out_dir / "before-after.png"
    diff.save(diff_path)

    review_path = out_dir / "review.png"
    bc.render_review_sheet(grid, palette, title=f"{slug} (edited)").save(review_path)

    counts = Counter(c for row in grid for c in row if c is not None)
    summary = {
        "slug": slug,
        "changedCells": len(changed_cells),
        "totalBeads": sum(counts.values()),
        "colorCount": len(counts),
        "bom": dict(counts.most_common()),
        "projectJson": str(proj_path),
        "sitePatternJson": str(site_path) if site_path else None,
        "beforeAfterPng": str(diff_path),
        "reviewPng": str(review_path),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="Show or surgically edit fuse-bead patterns.")
    sub = p.add_subparsers(dest="cmd", required=True)

    ps = sub.add_parser("show", help="Print 1-indexed ASCII coordinate grid and legend.")
    ps.add_argument("--input", required=True)
    ps.add_argument("--box", default="", help="Optional 1-indexed crop x1,y1,x2,y2")
    ps.add_argument("--output-png", default="", help="Optional labeled grid PNG")
    ps.set_defaults(func=cmd_show)

    pa = sub.add_parser("apply", help="Apply declarative JSON edits.")
    pa.add_argument("--input", required=True)
    pa.add_argument("--edits", required=True)
    pa.add_argument("--output-dir", required=True)
    pa.add_argument("--slug", default="")
    pa.add_argument("--emit-site-pattern", action="store_true")
    pa.add_argument("--title-en", default="")
    pa.add_argument("--title-zh", default="")
    pa.add_argument("--desc-en", default="")
    pa.add_argument("--desc-zh", default="")
    pa.add_argument("--category", default="food")
    pa.add_argument("--difficulty", default="beginner")
    pa.set_defaults(func=cmd_apply)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
