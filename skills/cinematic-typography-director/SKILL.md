---
name: cinematic-typography-director
description: Use when directing HyperFrames hero overlays, cinematic lettering, type pairing, film-wide title continuity, reference analysis, timing and legibility.
---

Direct one typographic system for the film. Start with [composition and continuity](principles.md). Use only free installed tools and cleared fonts. Keep proofs private and preserve the user's titles and credits.

For a **text scramble**, default to [Letter Lock](effects.md#letter-lock) unless the user requests another treatment. Use the native per-letter plan and check every swap and size accent for overlap. The ordinary title entrance is separate.

1. Write a one-sentence brief naming the story beat, viewer attention and what the words add. If the shot already communicates it, recommend no title. Verify spelling, diacritics, location and date. Use the user's references, existing timeline and approved plan before inferring mood. Record any inference.
2. Inspect the preceding shot, entrance, hold, exit and next shot. For links use cinematic-reference-scout. Use local study sheets for authorized files. Describe the reference's hierarchy, timing and relationship to the image. Distinguish a font label from a visual guess.
3. Find the approved plan in the film journal. For the first treatment use `./cinegabai type plan VIDEO auto TITLE DETAIL OUT --role opening --mood nostalgic` with the actual role and mood. For later titles pass `--follow APPROVED/plan.json` instead of a mood. Record the approved plan path in the journal. Use the [command guide](../../docs/typography.md). Keep subject rectangles protected with --avoid. Do not silently change families, force a failed fit or invent a mood without evidence.
   For a hero opening or closing, compare the approved version with one motivated `--follow` variation. Choose `--hero signature` for a personal note, `panorama` for a broad horizon or `counterpoint` for an intentional two-word step. Keep names readable as one unit. Check the gap between words through both cuts. Return to the base system for repeated cards.
   For HyperFrames, add `--hyperframes` to that hero plan. Use the [local overlay workflow](../../docs/typography.md#hyperframes-overlays). Check actual fonts, alpha, frame count and a composite over the shot. Keep the HTML local. Send only a short review summary.
4. Recommend one solution and explain its fit with the shot. When comparing variations, hold the family, palette and copy fixed and change one thing at a time. Use a named preset only for an intentional art direction request or an explicitly separate comparison. A mood or reference change warrants a proposed revision, never an unannounced reset.
5. In authorized test timelines compare the clean plate to the rendered title with `type check --review`. Apply the [screen review](screen-review.md) to each line and inspect the weakest frames. Watch playback through both cuts. Inspect the secondary line separately, including collisions, small-screen reading, tracking and drift. If uncertain, hold for review. Report the rationale, measurements and remaining risks. Use [effects](effects.md) only when motivated.
