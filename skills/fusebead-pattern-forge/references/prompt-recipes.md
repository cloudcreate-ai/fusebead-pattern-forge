# Flat-Art Prompt Recipes for Fuse Bead Pattern Generation

**Core Rule (adapted from `agent-sprite-forge` Hi-bit discipline):**
**NEVER** ask an image model for `"pixel art"`, `"29x29 grid"`, `"fuse beads"`, or `"perler beads"`. Image models paint fake uneven squares, soft anti-aliased edges, and plastic glare that turn into muddy noise when quantized.

Instead, ask the image model for **clean, flat, lineless cel-shaded vector-style sticker art** on a solid chroma-key background—then let `image_to_beads.py` perform majority-vote downsampling onto real brand bead codes and add a crisp 1-bead outline!

---

## Universal Style Block (Include Verbatim)

```text
Clean flat lineless 2D cel-shaded illustration, bold simple vector-like color blocks with hard crisp edges.
Maximum 2 to 3 flat tones per material (base, crisp highlight, crisp shadow).
Zero outlines (no black stroke—outline will be synthesized at 1-bead resolution).
Zero gradients, zero airbrush, zero texture noise, zero drop shadow, zero glow, zero pixel grid.
Centered single object with generous empty margin on all four sides, nothing touching the canvas edge.
Solid completely flat uniform background in pure chroma-key <KEY_COLOR> (no shadow on background, no text, no watermark).
```

### Choosing `<KEY_COLOR>`
- Default: **pure magenta `#FF00FF`** (best for blue, green, yellow, orange, brown, white, and red subjects).
- For **pink / purple / red-magenta** subjects (strawberries, cherry blossoms, Kirby-like pink mascots, flamingos): use **pure lime green `#00FF00`** or **pure cyan `#00FFFF`** (pick whichever color does NOT appear in the subject!).

---

## Proportion Rules by Target Pegboard Size

### 1. Small Icons & Keychains (`14×14` to `20×20`, 5–8 colors)
- Keep to **1 unmistakable silhouette** (fruit, heart, star, drink, paw, simple emoji).
- Avoid fingers, tiny eyelashes, text, or intricate collars.
- Target `--max-colors 6` to `8`, `--outline outside`.

### 2. Single 5mm Standard Board (`29×29`, 6–9 colors — Best for Headshots & Single Icons!)
- **CRITICAL LESSON**: Do **NOT** cram a full-body seated animal + hat + paws into `29×29` (the inner area is only `~21×27` beads, which crushes noses and mouths).
- **Animals / Characters at `29×29`**: Always frame as a **Head-Only Close-Up Portrait Icon** (rounded head + ears + optional small top fruit/hat; **NO body, NO neck, NO paws**), roughly `1:1` square silhouette so the face fills almost the entire board generously! Then run `bead_redraw.py ask --preset midi-29` (uses safe `26`-row ruler, `cell=22`, leaving 2–3 rows of headroom so ears/leaves stay inside `29×29`).
- **Food / Props**: Slightly angled 3/4 or straight front icon view, strong silhouette, chunky specular highlights (at least 10% of width).
- Target `--max-colors 6` to `9`.

### 3. Practical Hairclips (`20×8`, 5.2cm) & Couplets (`29×9`)
- Explicitly specify **"horizontal wide composition filling roughly 2.5:1 width-to-height ratio"** (e.g., a lounging cat, ribbon bow, sleeping corgi, strawberry row).
- Avoid thin dangling ears or tails narrower than 2 beads—keep everything solidly connected (`>= 2` beads thick) so it won't snap on a clip.

### 4. Single 2.6mm Mini Board (`52×52`, 8–12 colors — Golden Size for Full-Body Cute Animals!)
- **Full-Body Animals / Chibi Characters**: This is the sweet spot (`37×50` to `48×52` inside a single `52×52` MARD / Artkal C mini pegboard, ~`10–13 cm` finished).
- Explicitly specify **"tiny cute 2-head-tall chibi proportions: big round head taking half the height, chunky compact body, bold oversized dark oval eyes, short thick limbs, no thin whiskers or detached sparkles"**.
- Run `bead_redraw.py ask --preset mini-52 --brand mard` (uses safe `48`-row ruler, `cell=12`, leaving 3–4 rows headroom inside `52×52`).

---

## Example Prompts Ready to Copy

### Example A — Cute 29×29 Animal (Shiba / Cat / Capybara)
> A cute chunky capybara sitting calmly with a small bright orange yuzu fruit balanced on top of its head, front-facing 3/4 view, tiny 2-head-tall chibi proportions with a big rounded head, large solid dark eyes, compact chunky paws tucked close to the body, no thin whiskers. Clean flat lineless 2D cel-shaded illustration, bold simple vector-like color blocks with hard crisp edges, max 3 flat warm-brown tones for fur and 2 bright orange tones for the yuzu. Zero outlines, zero gradients, zero airbrush, zero texture noise, zero drop shadow, zero pixel grid. Centered single figure with generous margin on all sides, solid completely flat pure `#00FF00` lime-green background, no text.

### Example B — 29×29 Cozy Food / Drink
> A cute iced matcha latte in a clear rounded cup with a creamy white foam top, pale green matcha body, a small red cherry on top, and a chunky coral straw tilting slightly right, bold compact silhouette. Clean flat lineless 2D cel-shaded sticker art, max 2–3 flat tones per color, crisp hard edges, zero outlines, zero gradients, zero texture noise, zero drop shadow, zero pixel grid. Centered single object with generous margin on all sides, solid completely flat pure `#FF00FF` magenta background, no text.
