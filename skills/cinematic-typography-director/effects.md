# Twelve native Fusion recipes

These are manual variations on the generated branch. Work on a duplicate, use the source clip as the background and leave a clean bypass. Adjust frame counts to cadence.

1. **Subject occlusion.** Merge the original image again above TypeReveal. Draw a Polygon around the foreground subject. Key the contour through the crossing. Feather just the edge and inspect hair against bright and dark frames.
2. **Environmental lettering.** Match the light and approximate surface color. Use a low-opacity Multiply merge on a wall, mask around seams and add a slight blur until the type shares the surface texture.
3. **Camera tracking.** Track a fixed high-contrast feature in Tracker. Apply match move to the title branch before TypeReveal. Check drift at the first and last frame. Split at occlusions.
4. **Kinetic accents.** Place Transform before the final merge. At a verified attack animate size from 1.06 to 1.00 over four frames. Ease the stop. Reserve the next phrase for a second word.
5. **Passing mask.** Connect Polygon to the reveal mask. Animate its leading edge to follow a post or vehicle. Leave the final lettering stationary after the crossing.
6. **Letter portal.** Use a heavy glyph as a matte for the second shot. Animate a Transform centered on a closed counter until the matte fills frame. Complete the cut only after no edge remains.
7. **Footage fill.** Route Text+ alpha into the mask of a Merge over the base. Put the second plate on foreground. Choose opposing luminance and keep motion inside letters slow.
8. **Perspective.** Track four surface landmarks or keyframe Corner Positioner corners on the lettering. Match vanishing lines. Stop before an extreme angle makes reading impossible.
9. **Character cascade.** Add a Follower to Styled Text. Offset opacity by one frame per character. Cap total delay at half a second and preserve the reading hold.
10. **Defocus.** Blur just the title branch. Animate blur to zero as focus reaches the subject. Measure the hold after full sharpness.
11. **Graphic match.** Align a round letter counter with a wheel or window. Keyframe scale and center on adjacent shots. Cut where size and movement agree.
12. **Archive date.** Set a small monospaced date and a contrasting display line. Reveal the date on a second accent, check locale and remove unsupported precision.

## Letter Lock

Default text scramble (C). Preserve the approved copy and font. Use native Fusion on a source-linked duplicate with the original available beneath. Keep each position fixed through the shuffle, including narrow letters.

1. Measure the widest possible glyph at maximum size including its outline. Use twice the largest horizontal reach from the center anchor, divided by frame width. Run `./cinegabai type scramble WONDER 30 0.113` with the actual word, timeline fps and measured fraction. This returns a plan only. The example gives 0.121 spacing and 5% minimum side margins. If it fails to fit, reduce the size and measure again. For multiple words, repeated single characters or other scripts, plan manually, preserving spaces and shaped clusters.
2. For each slot put a Text+ at its normalized x on the same baseline. Attach TextScramble to Styled Text. Set InputText to the letter and SubstituteChars to its pool. Key Randomness from 2 at frame zero to 1.9 one frame before lock, then zero at lock. Use a TimeStretcher after each glyph to hold swaps for swap_frames, returning to real time exactly at its own lock. Merge over MediaIn.
3. At 30 fps six letters lock left to right on frames 9, 12, 15, 18, 21 and 24 from title onset. Step the fill from navy (0.06, 0.16, 0.21) to gold (1, 0.89, 0.60) at each lock. Keep a thin dark outline. Pop to 1.157 times base size at lock and ease back over settle_frames. Hold the full word for hold_frames. Use the returned timings for other lengths and rates.
4. With cleared effects, put soft swap ticks and distinct lock clicks on editable audio tracks. Place the shutter on the final lock. Reopen and verify all modifiers, keys and sync. Inspect every rendered frame, including adjacent wide substitutes and peak pops. Require visible separation throughout. Refit and repeat if any outlines touch.
