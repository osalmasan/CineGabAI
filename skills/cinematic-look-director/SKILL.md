---
name: cinematic-look-director
description: Use when choosing, comparing or testing travel color grades, film palettes, shot matching and skin or landscape protection in Resolve.
---

# Direct the palette

Before applying a look, confirm every shot passed technical signoff in the [controller](../../docs/color-controller.md). Record post-look evidence before QC.
Follow the resolve-colorist scope checks by default before and after each pass. Require numeric waveform levels for exposure, RGB parade values on credible neutrals for white balance and vectorscope hue and chroma for skin. Mark missing evidence unverified. Require the [post-look check](../resolve-colorist/references/pipeline.md#post-look-check) on the full edit after each creative change, including film LUTs and their mix adjustments.


Start with the matched anchor from resolve-colorist. For a proposal without footage, label assumptions. Choose a feeling and a color to protect. Compare the balanced original with one motivated look and a contrasting option. Example — for a reunion at the pier, compare golden warmth with natural restraint. Keep the look where the face reads first.

Run `python3 scripts/looks.py list` or `show KEY` from this skill. Load only the relevant recipe. Free local tools and existing Resolve only. Avoid external assets, uploads and trials.

1. Verify capture, levels, working and output transforms with resolve-colorist. Read [pipeline and matching](references/pipeline.md) before matching or when encoding is unclear. Hold unknown sources. These shaders expect bounded, display-referred Rec.709 gamma 2.4. Never feed raw log, scene-linear or HDR through them.
2. Confirm graph scope, stack layer and affected shots with resolve-colorist. Use [application and checks](references/acceptance.md) before writes, look tests or approval. Respect resolve-post-production recovery rules. Protect skin with actual tracked isolation where needed. Hue weights are broad approximations.
3. Compare motion, faces, skies, foliage and water at the same timecodes. Coordinate texture with cinematic-effects-director once. Send neutral filenames to cinematic-critic before revealing identities. Return the selected look, mix, IDs, evidence, caveats and recovery route. Preserve a clean option if the look distracts.
