#!/usr/bin/env python3
"""Convert a flat-shaded illustration or pixel sprite into a real brand fuse-bead pattern
using Hi-bit majority-vote downsampling (no blurry bilinear edge mud).

Outputs:
  - <slug>.fusebeads.io.json  (Studio project file)
  - <slug>.pattern.json       (Optional site pattern library JSON with --emit-site-pattern)
  - review.png                (Source | Bead Grid | Medium-Melt Preview | BOM)
  - meta.json                 (Deterministic build summary)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from collections import Counter
from pathlib import Path
from typing import List, Optional

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bead_core as bc  # noqa: E402


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Convert source image to fuse-bead pattern via majority-vote downsampling.")
    p.add_argument("--input", required=True, help="Source PNG/JPG/WebP path")
    p.add_argument("--output-dir", required=True, help="Output directory (created if needed)")
    p.add_argument("--slug", default="", help="Pattern slug (defaults to input filename stem)")
    p.add_argument("--title-en", default="", help="English title")
    p.add_argument("--title-zh", default="", help="Chinese title")
    p.add_argument("--brand", default="perler", choices=["perler", "artkal", "hama", "mard"])
    p.add_argument("--kit", default="full", choices=["starter-24", "kit-48", "full"])
    p.add_argument("--preset", default="", choices=[""] + list(bc.BOARD_PRESETS.keys()))
    p.add_argument("--width", type=int, default=29, help="Target bead columns (default 29)")
    p.add_argument("--height", type=int, default=29, help="Target bead rows (default 29)")
    p.add_argument("--max-colors", type=int, default=10, help="Max brand colors (0 = unlimited, default 10)")
    p.add_argument("--bg", default="auto", help="Background keying: auto | alpha | #RRGGBB")
    p.add_argument("--bg-tolerance", type=float, default=0.085, help="OKLab flood-fill tolerance (default 0.085)")
    p.add_argument("--coverage", type=float, default=0.45, help="Sub-pixel coverage threshold per bead (default 0.45)")
    p.add_argument(
        "--outline",
        default="none",
        choices=["none", "outside", "unify_edge"],
        help="Optional 1-bead silhouette outline (outside = expand 1px; unify_edge = clean existing rim)",
    )
    p.add_argument("--outline-code", default="", help="Brand code for outline (defaults to darkest neutral e.g. P18/H7)")
    p.add_argument("--no-despeckle", action="store_true", help="Disable isolated speck cleanup")
    p.add_argument("--emit-site-pattern", action="store_true", help="Also write <slug>.pattern.json for src/content/patterns/")
    p.add_argument("--category", default="food", choices=["animals", "food", "nature", "seasonal", "objects", "decor", "emoji", "practical"])
    p.add_argument("--difficulty", default="beginner", choices=["beginner", "intermediate", "advanced"])
    return p.parse_args()


def main() -> int:
    args = parse_args()
    in_path = Path(args.input).resolve()
    if not in_path.exists():
        print(f"error: input file not found: {in_path}", file=sys.stderr)
        return 1

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.preset:
        target_w, target_h, _ = bc.BOARD_PRESETS[args.preset]
    else:
        target_w, target_h = args.width, args.height

    slug = (args.slug or in_path.stem).lower().replace("_", "-").replace(" ", "-")
    title_en = args.title_en or slug.replace("-", " ").title()
    title_zh = args.title_zh or title_en

    palette = bc.load_brand_palette(args.brand, kit=args.kit, include_clear=False)
    outline_code = args.outline_code or palette["default_outline_code"]
    if outline_code not in palette["by_code"]:
        print(f"error: outline code {outline_code!r} not in {args.brand} ({args.kit})", file=sys.stderr)
        return 1

    src_img = Image.open(in_path).convert("RGBA")
    rgba = np.array(src_img)
    keyed = bc.chroma_key_background(rgba, bg_mode=args.bg, tolerance=args.bg_tolerance)

    grid = bc.majority_vote_downsample(
        keyed,
        target_w=target_w,
        target_h=target_h,
        palette=palette,
        coverage=args.coverage,
        pad_for_outline=(args.outline == "outside"),
    )

    if args.max_colors > 0:
        # Reserve 1 slot if outside outline will be added afterwards
        body_max = max(2, args.max_colors - 1) if args.outline == "outside" else args.max_colors
        preserve: List[str] = [outline_code] if args.outline == "unify_edge" else []
        grid = bc.consolidate_max_colors(grid, palette, max_colors=body_max, preserve_codes=preserve)

    if not args.no_despeckle:
        grid = bc.clean_isolated_beads(grid, palette, passes=2)

    if args.outline != "none":
        grid = bc.apply_1px_outline(grid, outline_code=outline_code, mode=args.outline)

    # Save Studio project JSON
    proj = bc.grid_to_project_json(grid, title=slug, brand=args.brand)
    proj_path = out_dir / f"{slug}.fusebeads.io.json"
    proj_path.write_text(json.dumps(proj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Optionally save site pattern JSON
    site_path: Optional[Path] = None
    if args.emit_site_pattern:
        site_json = bc.grid_to_site_pattern_json(
            grid,
            slug=slug,
            title_en=title_en,
            title_zh=title_zh,
            desc_en=f"Original {target_w}x{target_h} {args.brand.title()} fuse bead pattern for {title_en}.",
            desc_zh=f"原创 {target_w}×{target_h} 拼豆图纸：{title_zh}，适配单板制作与跨品牌色号换算。",
            category=args.category,
            difficulty=args.difficulty,
            tags_en=[slug, args.category, f"{target_w}x{target_h}"],
            tags_zh=[title_zh, f"{target_w}x{target_h}"],
            brand=args.brand,
            palette=palette,
            created_at=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        site_path = out_dir / f"{slug}.pattern.json"
        site_path.write_text(json.dumps(site_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Save visual review sheet
    review = bc.render_review_sheet(grid, palette, title=title_en, source_image=Image.fromarray(keyed, mode="RGBA"))
    review_path = out_dir / "review.png"
    review.save(review_path)

    counts = Counter(c for row in grid for c in row if c is not None)
    meta = {
        "slug": slug,
        "brand": args.brand,
        "kit": args.kit,
        "width": target_w,
        "height": target_h,
        "totalBeads": sum(counts.values()),
        "colorCount": len(counts),
        "bom": dict(counts.most_common()),
        "projectJson": str(proj_path),
        "sitePatternJson": str(site_path) if site_path else None,
        "reviewPng": str(review_path),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
