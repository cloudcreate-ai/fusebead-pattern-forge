# FuseBead Pattern Forge

Languages: **English** | [简体中文](./README.zh-CN.md) | [繁體中文](./README.zh-TW.md)

**An open-source Agent Skill & standalone Python toolkit that turns any idea or flat illustration into studio-grade, pegboard-ready, physically sturdy fuse bead patterns** for **Perler 5mm**, **Artkal S/C**, **Hama Midi**, and **MARD 2.6mm**.

Built for **Antigravity**, **Claude Code**, **Codex**, and standalone Python CLI — **100% self-contained** (Python 3.9+, `numpy`, and `Pillow` only; all 4 brand palettes bundled offline).

> **One-Prompt Quickstart (Just Paste to Your AI Agent):**
>
> ```text
> Install the fuse bead pattern skill from https://github.com/cloudcreate-ai/fusebead-pattern-forge, then use it to design a 29×29 single-board Perler 5mm cute tabby cat headshot pattern, pass physical 4-connectivity QA, and export a .fusebeads.io.json file I can open on fusebeads.io.
> ```
>
> *(For AI Agents & CLI users: `npx skills add cloudcreate-ai/fusebead-pattern-forge`)*

---

## Why Naive AI "Pixel Art" Fails for Fuse Beads

If you ask an image model directly for *"a 29×29 Perler bead pattern"*, it paints fake uneven blocks and muddy anti-aliased edges. If you simply shrink a smooth illustration, small eyes, eye shines, nostrils, and smiling mouths vanish into brown/grey noise.

**FuseBead Pattern Forge** solves this with a 4-stage pipeline distilled from [0x0funky/agent-sprite-forge](https://github.com/0x0funky/agent-sprite-forge) (MIT) and engineered specifically for physical fuse beads:

1. **Flat Lineless Art → Pegboard-Safe Ruler (`bead_redraw.py ask`)**: Downsamples clean flat art by 8×8 majority vote (never blurry averaging) with built-in headroom (`26` rows for a `29×29` 5mm board, `48` rows for a `52×52` 2.6mm board).
2. **Side-by-Side Pixel Redraw → 100% Strict Lattice Lock (`bead_redraw.py read`)**: The image model redraws the subject right beside the ruler on the exact same coarse pixel grid—restoring **1px eye shines, crisp `w` mouths, and expressive shading**—then 9-point strict ruler matching + 25-point sub-cell phase alignment reads every cell back cleanly at 1:1.
3. **Real Brand OKLab Mapping + Physical QA Gate (`bead_qa.py`)**: Maps 1:1 to real **Perler / Artkal / Hama / MARD** palettes (including `starter-24` and `kit-48` kit limits) and checks **4-connected structural integrity**, diagonal-only snap points, fragile 1-neighbor tips, and wasteful rare colors.
4. **Surgical Text-Grid Editing (`bead_edit.py`)**: Dumps a 1-indexed ASCII coordinate grid so an AI agent (or human) can polish single beads, unify outlines, or auto-insert Clear reinforcement beads with a visual before/after diff.

---

## Real Results (Zero Manual Bead Edits)

### 1. Single 2.6mm Mini Board (`52×52`) — Full-Body Capybara with Yuzu (`37×50`, 9 MARD Colors)

> Left: pure majority-vote ruler (dull eyes, broken mouth). Right: side-by-side pixel redraw locked at `rulerMatch = 100.0%` (`1267/1267` cells) → 1:1 mapped to **MARD 2.6mm** (`1,269` beads, `9.6 × 13.0 cm` on 1 single `52×52` board, all physical QA checks PASS).

<p align="center">
  <img src="./docs/showcase/capybara-redraw-compare.webp" alt="Capybara ruler vs 100% locked 37x50 pixel redraw" width="540" />
</p>
<p align="center">
  <img src="./docs/showcase/capybara-mard-review.webp" alt="Capybara 37x50 MARD 2.6mm bead blueprint and Medium-Melt preview" width="880" />
</p>

Download ready-to-open project: [`examples/capybara-yuzu-37x50-mard.fusebeads.io.json`](./examples/capybara-yuzu-37x50-mard.fusebeads.io.json)

---

### 2. Single 5mm Standard Board (`29×29`) — Strawberry Bear Headshot (Warm Brown `P12` Outline, 8 Perler Colors)

> Using warm chocolate-brown `P12` outline instead of pitch black, `bead_redraw.py` locks `567/567` ruler cells (`100.0%`) and restores sparkling eye shines, rosy cheeks, smiling mouth, and cream strawberry seeds automatically.

<p align="center">
  <img src="./docs/showcase/strawberry-bear-redraw-compare.webp" alt="Strawberry Bear ruler vs 100% locked pixel redraw" width="600" />
</p>
<p align="center">
  <img src="./docs/showcase/strawberry-bear-perler-review.webp" alt="Strawberry Bear Perler blueprint and Medium-Melt preview" width="880" />
</p>

Download ready-to-open project: [`examples/strawberry-bear-head-perler.fusebeads.io.json`](./examples/strawberry-bear-head-perler.fusebeads.io.json)

---

## Pegboard Size Guide

| Pegboard Target | Preset | Safe Ruler Size | Best Subjects | Recommended Colors |
| --- | --- | --- | --- | --- |
| `14×14` Keychain | `keychain-14` | `≤12×13` (`cell=30`) | Minimal single icons (heart, star, paw) | 4–6 |
| `20×8` Hairclip (5.2cm) | `hairclip-20x8` | Direct `20×8` | Wide lounging pets, bows, fruit bars | 5–7 |
| **`29×29` 5mm Single Board** | **`midi-29`** | **`≤27×26` (`cell=22`)** | **Headshot portraits, single fruits/food, bold emojis** | **6–9** |
| **`52×52` 2.6mm Single Board** | **`mini-52`** | **`≤50×48` (`cell=12`)** | **Full-body chibi animals, characters with accessories** | **8–12** |
| `58×58` 2×2 5mm Boards | `midi-2x2` | `≤56×54` (`cell=11`) | Detailed posters & large sprites | 10–15 |

---

## Quickstart

### 1. Paste One Prompt to Your AI Agent (Recommended)
```text
Install the fuse bead pattern skill from https://github.com/cloudcreate-ai/fusebead-pattern-forge, then use it to design a cute 29×29 Perler headshot of a shiba inu wearing a tiny strawberry beret, warm brown P12 outline, max 9 colors, pass 4-connectivity physical QA, and export a .fusebeads.io.json file for fusebeads.io.
```

### 2. Agent / CLI Reference (Manual & Scripted Installs)

- **Universal Skills CLI (Antigravity / Claude Code / Codex / Cursor)**:
  ```bash
  npx skills add cloudcreate-ai/fusebead-pattern-forge
  ```
- **Python Dependencies (Python 3.9+)**:
  ```bash
  python3 -m pip install -r requirements.txt
  # Only numpy and Pillow are required (zero scipy, zero external repos)
  ```
- **Manual workspace install**:
  Copy `skills/fusebead-pattern-forge/` into `.agents/skills/fusebead-pattern-forge/` (project) or `~/.agents/skills/fusebead-pattern-forge/` (global).

---

## Standalone CLI Usage

### Route A — Ruler + Side-by-Side Pixel Redraw (Recommended for Animals & Faces)
```bash
# 1. Build pegboard-safe ruler + 1536x1024 reference.png + design.png + prompt.txt
python3 skills/fusebead-pattern-forge/scripts/bead_redraw.py ask \
  --input source-flat-art.png \
  --output-dir out/ask \
  --subject "cute pastel teddy bear headshot with a small red strawberry on top" \
  --brand perler \
  --preset midi-29 \
  --outline-code P12 \
  --max-colors 9

# 2. Generate a 3:2 image using out/ask/reference.png (1st), out/ask/design.png (2nd), and out/ask/prompt.txt

# 3. Lock lattice, extract right figure 1:1, map to real brand beads & render review sheet
python3 skills/fusebead-pattern-forge/scripts/bead_redraw.py read \
  --image generated-3x2-pair.jpg \
  --request out/ask \
  --output-dir out/v1 \
  --slug strawberry-bear \
  --brand perler \
  --max-colors 9
```

### Route B — Direct Majority-Vote Conversion (Fruits, Simple Icons & Existing Pixel Art)
```bash
python3 skills/fusebead-pattern-forge/scripts/image_to_beads.py \
  --input flat-watermelon.png \
  --output-dir out/watermelon \
  --brand perler \
  --preset midi-29 \
  --max-colors 8 \
  --outline outside
```

### Physical QA Gate & Surgical Text-Grid Editing
```bash
# Run physical durability & palette QA checks
python3 skills/fusebead-pattern-forge/scripts/bead_qa.py \
  --input out/v1/strawberry-bear.fusebeads.io.json \
  --max-colors 10 \
  --outline-code P12 \
  --annotated-png out/v1/qa-annotated.png

# Print 1-indexed ASCII coordinate grid for surgical cell edits
python3 skills/fusebead-pattern-forge/scripts/bead_edit.py show \
  --input out/v1/strawberry-bear.fusebeads.io.json
```

---

## Craft, Print 1:1 PDF & Switch Brands Online (Free & Local)

Every generated `.fusebeads.io.json` opens directly in our free companion tools (100% browser-local, zero sign-up):

- **[FuseBeads.io](https://fusebeads.io)** — Free online fuse bead pattern maker, interactive pattern library, cross-brand color charts, and pegboard size calculator.
- **[studio.fusebeads.io](https://studio.fusebeads.io)** — Installable offline PWA Studio with **Play Mode** (row-by-row tracker, run-length bead count badges, board view) and **1:1 real-scale printable PDF** export.
- **[cloudcreate-ai/fusebeads-studio](https://github.com/cloudcreate-ai/fusebeads-studio)** — Open-source Studio engine & offline desktop app (Windows / macOS).

---

## License & Attribution

- Licensed under the **MIT License** ([`LICENSE`](./LICENSE)).
- The Ruler + Side-by-Side Pixel Redraw workflow, 9-point strict lattice lock, sub-cell phase alignment, and text-grid surgical editor concepts are distilled and adapted from **[0x0funky/agent-sprite-forge](https://github.com/0x0funky/agent-sprite-forge)** (MIT License).
