#!/usr/bin/env python3
"""Physical & aesthetic QA gate specifically engineered for fuse bead patterns.

Checks:
  1. single_component (4-connected): FAIL if detached islands exist (pieces fall apart after ironing)
  2. diagonal_bridges: WARN on beads touching another region only diagonally (snaps easily unless Clear-reinforced)
  3. fragile_tips: INFO/WARN on 1-neighbor hanging beads (easy to snap on keychains/hairclips)
  4. rare_colors: WARN on colors with <= 2 beads (wasteful for crafters unless intentional eyes/glints)
  5. color_budget: WARN if color count exceeds --max-colors
  6. outline_gaps & l_corners: optional check when --outline-code is provided (adapted from pixel_qa.py)

Outputs a deterministic JSON QA envelope + optional annotated PNG heatmap.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, deque
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bead_core as bc  # noqa: E402


def find_4_components(grid: List[List[Optional[str]]]) -> List[List[Tuple[int, int]]]:
    h = len(grid)
    w = len(grid[0]) if h else 0
    seen = [[False] * w for _ in range(h)]
    comps: List[List[Tuple[int, int]]] = []
    for y in range(h):
        for x in range(w):
            if grid[y][x] is None or seen[y][x]:
                continue
            comp: List[Tuple[int, int]] = []
            q: deque = deque([(y, x)])
            seen[y][x] = True
            while q:
                cy, cx = q.popleft()
                comp.append((cy, cx))
                for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                    if 0 <= ny < h and 0 <= nx < w and not seen[ny][nx] and grid[ny][nx] is not None:
                        seen[ny][nx] = True
                        q.append((ny, nx))
            comps.append(comp)
    comps.sort(key=len, reverse=True)
    return comps


def find_diagonal_only_joints(grid: List[List[Optional[str]]]) -> List[Tuple[int, int]]:
    """Find 2x2 checkerboard pinch points [[A, .], [., B]] or [[., A], [B, .]] where beads touch
    only corner-to-corner (high snap risk after ironing)."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    pinches: Set[Tuple[int, int]] = set()
    for y in range(h - 1):
        for x in range(w - 1):
            a = grid[y][x] is not None
            b = grid[y][x + 1] is not None
            c = grid[y + 1][x] is not None
            d = grid[y + 1][x + 1] is not None
            if (a and d and not b and not c) or (b and c and not a and not d):
                for py, px in ((y, x), (y, x + 1), (y + 1, x), (y + 1, x + 1)):
                    if grid[py][px] is not None:
                        pinches.add((py, px))
    return sorted(pinches)


def find_fragile_tips(grid: List[List[Optional[str]]]) -> List[Tuple[int, int]]:
    """Find foreground beads with <= 1 orthogonal (4-connected) neighbor."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    tips: List[Tuple[int, int]] = []
    for y in range(h):
        for x in range(w):
            if grid[y][x] is None:
                continue
            deg = 0
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < h and 0 <= nx < w and grid[ny][nx] is not None:
                    deg += 1
            if deg <= 1:
                tips.append((y, x))
    return tips


def check_outline(
    grid: List[List[Optional[str]]],
    outline_code: str,
) -> Tuple[List[Tuple[int, int]], List[Tuple[int, int]]]:
    """Return (outline_gaps, l_corners) adapted from pixel_qa.py."""
    h = len(grid)
    w = len(grid[0]) if h else 0
    gaps: List[Tuple[int, int]] = []
    l_corners: List[Tuple[int, int]] = []

    for y in range(h):
        for x in range(w):
            c = grid[y][x]
            if c is None:
                continue
            touches_empty = False
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if not (0 <= ny < h and 0 <= nx < w) or grid[ny][nx] is None:
                    touches_empty = True
                    break
            if touches_empty and c != outline_code:
                gaps.append((y, x))

            if c == outline_code:
                up = y > 0 and grid[y - 1][x] == outline_code
                dn = y + 1 < h and grid[y + 1][x] == outline_code
                lt = x > 0 and grid[y][x - 1] == outline_code
                rt = x + 1 < w and grid[y][x + 1] == outline_code
                # Check if removing this outline bead leaves an L-corner redundant
                if (up and rt and (y > 0 and x + 1 < w and grid[y - 1][x + 1] is None)) or \
                   (up and lt and (y > 0 and x > 0 and grid[y - 1][x - 1] is None)) or \
                   (dn and rt and (y + 1 < h and x + 1 < w and grid[y + 1][x + 1] is None)) or \
                   (dn and lt and (y + 1 < h and x > 0 and grid[y + 1][x - 1] is None)):
                    # Only count as redundant L-corner if it doesn't expose an interior non-outline bead
                    exposes_interior = False
                    for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                        if 0 <= ny < h and 0 <= nx < w and grid[ny][nx] not in (None, outline_code):
                            exposes_interior = True
                            break
                    if not exposes_interior:
                        l_corners.append((y, x))
    return gaps, l_corners


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run fuse-bead physical and aesthetic QA checks.")
    p.add_argument("--input", required=True, help="Path to .fusebeads.io.json or pattern .json")
    p.add_argument("--max-colors", type=int, default=12, help="Recommended max brand color count (default 12)")
    p.add_argument("--outline-code", default="", help="Optional outline brand code to check outline continuity (e.g. P18)")
    p.add_argument("--annotated-png", default="", help="Optional output path for QA-highlighted grid PNG")
    p.add_argument("--report", default="", help="Optional output path for JSON QA report")
    p.add_argument("--strict", action="store_true", help="Exit 1 on FAIL checks")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    in_path = Path(args.input).resolve()
    grid, info = bc.load_project_json(in_path)
    palette = bc.load_brand_palette(info["brand"], include_clear=True)

    h, w = info["height"], info["width"]
    counts = Counter(c for row in grid for c in row if c is not None)
    total_beads = sum(counts.values())

    comps = find_4_components(grid)
    detached_cells = [pt for comp in comps[1:] for pt in comp]
    diag_joints = find_diagonal_only_joints(grid)
    fragile_tips = find_fragile_tips(grid)
    rare_colors = {c: n for c, n in counts.items() if n <= 2}

    checks: List[Dict[str, Any]] = []
    checks.append({
        "id": "single_component",
        "status": "pass" if len(comps) <= 1 else "fail",
        "value": len(comps),
        "threshold": 1,
        "detail": f"{len(comps)} 4-connected component(s); {len(detached_cells)} detached bead(s)",
        "cells": [[x + 1, y + 1] for y, x in detached_cells[:20]],
    })
    checks.append({
        "id": "diagonal_bridges",
        "status": "pass" if len(diag_joints) == 0 else "warn",
        "value": len(diag_joints),
        "threshold": 0,
        "detail": "Corner-only diagonal pinch points (high snap risk; reinforce with Clear or widen to 2px)",
        "cells": [[x + 1, y + 1] for y, x in diag_joints[:20]],
    })
    checks.append({
        "id": "fragile_tips",
        "status": "pass" if len(fragile_tips) <= 2 else "warn",
        "value": len(fragile_tips),
        "threshold": 2,
        "detail": "Beads with <= 1 orthogonal neighbor",
        "cells": [[x + 1, y + 1] for y, x in fragile_tips[:20]],
    })
    checks.append({
        "id": "color_budget",
        "status": "pass" if len(counts) <= args.max_colors else "warn",
        "value": len(counts),
        "threshold": args.max_colors,
        "detail": f"{len(counts)} unique {info['brand'].upper()} colors",
    })
    checks.append({
        "id": "rare_colors",
        "status": "pass" if len(rare_colors) == 0 else "warn",
        "value": len(rare_colors),
        "threshold": 0,
        "detail": f"Colors with <= 2 beads: {rare_colors}",
    })

    outline_gaps: List[Tuple[int, int]] = []
    if args.outline_code:
        outline_gaps, l_corners = check_outline(grid, args.outline_code)
        checks.append({
            "id": "outline_gaps",
            "status": "pass" if len(outline_gaps) == 0 else "warn",
            "value": len(outline_gaps),
            "threshold": 0,
            "detail": f"Boundary beads not using outline {args.outline_code}",
            "cells": [[x + 1, y + 1] for y, x in outline_gaps[:20]],
        })
        checks.append({
            "id": "l_corners",
            "status": "pass" if len(l_corners) <= 8 else "warn",
            "value": len(l_corners),
            "threshold": 8,
            "detail": f"Redundant outer L-corner beads on {args.outline_code}",
        })

    overall = "fail" if any(c["status"] == "fail" for c in checks) else ("warn" if any(c["status"] == "warn" for c in checks) else "pass")

    # Board sizing telemetry
    midi_boards = ((w + 28) // 29) * ((h + 28) // 29)
    mini_boards = ((w + 51) // 52) * ((h + 51) // 52)
    report = {
        "input": str(in_path),
        "status": overall,
        "brand": info["brand"],
        "width": w,
        "height": h,
        "totalBeads": total_beads,
        "colorCount": len(counts),
        "bom": dict(counts.most_common()),
        "boardFit": {
            "midi5mmCm": [round(w * 0.5, 1), round(h * 0.5, 1)],
            "midi29Boards": midi_boards,
            "mini26mmCm": [round(w * 0.26, 1), round(h * 0.26, 1)],
            "mini52Boards": mini_boards,
        },
        "checks": checks,
    }

    if args.annotated_png:
        highlights: Dict[Tuple[int, int], Tuple[int, int, int]] = {}
        for pt in diag_joints:
            highlights[pt] = (245, 158, 11)  # Amber
        for pt in outline_gaps:
            highlights[pt] = (59, 130, 246)  # Blue
        for pt in detached_cells:
            highlights[pt] = (239, 68, 68)   # Red
        img = bc.render_bead_grid_panel(grid, palette, cell_px=24 if max(w, h) <= 32 else 16, qa_highlights=highlights)
        out_png = Path(args.annotated_png).resolve()
        out_png.parent.mkdir(parents=True, exist_ok=True)
        img.save(out_png)
        report["annotatedPng"] = str(out_png)

    if args.report:
        rp = Path(args.report).resolve()
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False))
    if args.strict and overall == "fail":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
