---
name: fusebead-pattern-forge
description: Create original, copyright-safe, studio-grade, physically sturdy fuse bead patterns (Perler, Artkal, Hama, MARD) from a text prompt or flat illustration. Distilled from 0x0funky/agent-sprite-forge (MIT) into a 100% self-contained Python 3.9+ pipeline with bundled real-brand palettes: flat lineless art -> pegboard-safe Ruler + Side-by-Side Pixel Redraw -> 9-point strict lattice lock & sub-cell phase readback -> real brand OKLab 1:1 mapping -> physical 4-connectivity QA -> surgical text-grid editing -> Medium-Melt visual review. Use when generating new fuse bead patterns or converting illustrations into crisp pegboard-ready .fusebeads.io.json blueprints.
---

# FuseBead Pattern Forge

Turn any craft idea or flat illustration into a **pixel-artist-grade, real-brand, single-board-ready, physically sturdy fuse bead pattern**—with bundled official-style palettes for **Perler 5mm**, **Artkal S/C**, **Hama Midi**, and **MARD 2.6mm**.

All scripts live in `<skill-dir>/scripts/` and need only **Python 3.9+, `numpy`, and `Pillow`** (zero `scipy`, zero external repo). Brand palettes are bundled directly in `<skill-dir>/assets/palettes/`.

---

## Core Discipline (Verified on Live Runs)

1. **Match Subject Complexity to Real Pegboard Resolution First** (never cram a full-body animal + hat into `29×29`!):
   | Target Pegboard | Preset | Safe Ruler Size | Best Subjects | Target Colors |
   | --- | --- | --- | --- | --- |
   | `14×14` Keychain | `keychain-14` | `≤12×13` (`cell=30`) | Minimal single icon (heart, star, paw, berry) | 4–6 |
   | `20×8` Hairclip (5.2cm) | `hairclip-20x8` | direct / `8` rows | Wide horizontal lounging pet, bow, fruit bar | 5–7 |
   | **`29×29` 5mm Single Board** | **`midi-29`** | **`≤27×26` (`cell=22`)** | **Headshot portraits (big face + hat/fruit), single fruit/food, bold emoji** | **6–9** |
   | **`52×52` 2.6mm Single Board** | **`mini-52`** | **`≤50×48` (`cell=12`)** | **Full-body chibi pets, characters with accessories, layered desserts** | **8–12** |
   | `58×58` 2×2 5mm Boards | `midi-2x2` | `≤56×54` (`cell=11`) | Large detailed characters / posters | 10–15 |
   - **Why keep 2–4 beads of headroom inside the board?** Accessories (leaves, ears, hats) naturally rise 1–2 rows above the ruler during redraw. Built-in safety headroom ensures the final 1:1 pattern lands cleanly on one board!
2. **Choose the Right Pipeline Route:**
   - **Route A — Ruler + Side-by-Side Pixel Redraw (`bead_redraw.py`, DEFAULT for animals, faces, characters, detailed icons)**:
     Pure downsampling eats eye shines, nostrils, tiny mouths, and paw details. `bead_redraw.py ask` places a Hi-bit ruler on the left of a `1536×1024` canvas; the image model redraws the subject cleanly on the exact same pixel grid on the right (restoring 1px eye shines, crisp `w` mouths, and expressive shading); `bead_redraw.py read` locks the left ruler (`rulerFit.share ~ 0.98–1.00`), aligns sub-cell phase on the right figure, and maps 1:1 onto real brand beads.
   - **Route B — Fast Majority-Vote Direct (`image_to_beads.py`, for simple geometric icons, fruits, or existing crisp pixel art)**:
     Skip the second image generation when the subject has no delicate facial features or is already a clean 1x pixel sprite.
3. **Never prompt Step 1 for "pixel art" or a bead grid.** Prompt for **clean flat lineless 2D cel-shaded sticker art** on a solid chroma-key background (see [prompt-recipes.md](references/prompt-recipes.md)).
4. **Always inspect `redraw-compare.png` + `review.png` visually AND run `bead_qa.py`.** Never ship on numbers alone.
5. **Original & copyright-safe only.** Keep commercial copyrighted characters strictly for private personal hobby use.

---

## Route A — Studio-Grade Ruler + Pixel Redraw Pipeline (Recommended Default)

### Step 1 — Generate Clean Flat Lineless Source Art
- Follow [prompt-recipes.md](references/prompt-recipes.md) (flat cel-shaded 2–3 tones, zero outlines, solid `#00FF00` or `#0000FF` chroma-key background; headshot-only framing for `midi-29` animal portraits, 2-head chibi full-body for `mini-52`).
- Use your host's image generator (Antigravity `image-generator`, Codex `image_gen`, Gemini/OpenAI image API, etc.) and inspect the output before proceeding.

### Step 2 — Build Pegboard-Safe Ruler & Redraw Prompt (`bead_redraw.py ask`)
```bash
python3 "<skill-dir>/scripts/bead_redraw.py" ask \
  --input <source.png> \
  --output-dir <work-dir>/ask \
  --subject "<concise visual identity: face, expression, colors, accessories>" \
  --brand perler \
  --preset midi-29 \
  --max-colors 9
```
- Writes `reference.png` (FIRST image), `design.png` (SECOND image on neutral grey), `ruler.png`, `prompt.txt`, and `request.json`.
- For `52×52` 2.6mm full-body designs, pass `--brand mard --preset mini-52 --max-colors 10`.
- Pro tip: for cute pastel animals or cozy desserts, pass `--outline-code P12` (Perler Brown) or `--outline-code G13` (MARD Dark Chocolate) instead of pitch black!
- Optional kit constraint: `--kit starter-24` or `--kit kit-48`.

### Step 3 — Generate the 3:2 Side-by-Side Pixel Redraw
- Call your image generator attaching **BOTH** reference images in exact order:
  1. FIRST image: `<work-dir>/ask/reference.png`
  2. SECOND image: `<work-dir>/ask/design.png`
- Paste `<work-dir>/ask/prompt.txt` verbatim.

### Step 4 — Lock Lattice, Read Right Figure 1:1 & Map to Brand Beads (`bead_redraw.py read`)
```bash
python3 "<skill-dir>/scripts/bead_redraw.py" read \
  --image <generated-3x2-pair.jpg> \
  --request <work-dir>/ask \
  --output-dir <work-dir>/v1 \
  --slug <slug> \
  --title-en "<English Title>" \
  --title-zh "<中文标题>" \
  --brand perler \
  --max-colors 9
```
- Verify JSON output:
  - `rulerFit.share >= 0.90` (typically `0.98–1.00`, confirming exact pixel-grid lock);
  - `fitsTargetBoard: true`;
  - `qa.components == 1`, `qa.diagonalBridges == 0`.
- Visually inspect `<work-dir>/v1/redraw-compare.png` and `<work-dir>/v1/review.png`!

---

## Route B — Fast Direct Majority-Vote Conversion (Simple Objects / Existing Pixel Sprites)

```bash
python3 "<skill-dir>/scripts/image_to_beads.py" \
  --input <source.png> \
  --output-dir <work-dir>/v1 \
  --slug <slug> \
  --title-en "<English Title>" \
  --brand perler \
  --preset midi-29 \
  --max-colors 9 \
  --bg auto \
  --outline outside
```
(For existing 1:1 pixel sprites, pass `--width W --height H --bg alpha --outline none --no-despeckle`.)

---

## Step 5 — Strict Physical QA Gate (`bead_qa.py`)

```bash
python3 "<skill-dir>/scripts/bead_qa.py" \
  --input <work-dir>/v1/<slug>.fusebeads.io.json \
  --max-colors 10 \
  --outline-code P12 \
  --annotated-png <work-dir>/v1/qa-annotated.png \
  --report <work-dir>/v1/qa.json
```
- `single_component` (**FAIL if > 1**): detached islands fall apart after ironing.
- `diagonal_bridges` (**WARN if > 0**): corner-only joints snap easily; widen or reinforce with Clear beads.
- `fragile_tips` (**WARN if > 2**): 1-neighbor hanging tips.
- `rare_colors` (**WARN if > 0**): colors with `≤ 2` beads (acceptable only for intentional eye shines).
- `outline_gaps` / `l_corners`: checks clean 1px outline continuity.

---

## Step 6 — Optional Surgical Cell-by-Cell Polish (`bead_edit.py`)

```bash
# Inspect 1-indexed ASCII coordinate grid + brand code legend
python3 "<skill-dir>/scripts/bead_edit.py" show \
  --input <work-dir>/v1/<slug>.fusebeads.io.json

# Apply declarative edits.json (put / erase / recolor / fill / outline / reinforce_clear / keep)
python3 "<skill-dir>/scripts/bead_edit.py" apply \
  --input <work-dir>/v1/<slug>.fusebeads.io.json \
  --edits <work-dir>/edits.json \
  --output-dir <work-dir>/v2
```

---

## Step 7 — Craft, Print 1:1 PDF, or Tweak Interactively

Open the generated `<slug>.fusebeads.io.json` directly in **[FuseBeads.io](https://fusebeads.io)** or the offline PWA **[studio.fusebeads.io](https://studio.fusebeads.io)** (`Import → Project JSON`) to:
- Switch instantly between **Perler, Artkal S/C, Hama Midi, and MARD 2.6mm** via CIEDE2000;
- Follow along row-by-row in **Play Mode** (with run-length bead count badges & board view);
- Export **1:1 real-scale printable PDF** templates, PNG blueprints, or SVG vectors.

---

## Attribution
The Ruler + Side-by-Side Pixel Redraw and 9-point strict lattice / sub-cell phase readback algorithms in `scripts/bead_redraw.py` are distilled and adapted from **[0x0funky/agent-sprite-forge](https://github.com/0x0funky/agent-sprite-forge)** (MIT License).
