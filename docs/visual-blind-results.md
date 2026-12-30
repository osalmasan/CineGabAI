# Blind A/B review of visual judgment

**CineGabAI won four comparisons and lost one. Seven edits were identical.** This test compared the published editor with appearance and motion ranking alone. No weights were changed. [Locked protocol](visual-blind-protocol.md) · [Anonymous score sheet](visual-blind-scores.csv)

## What the reviewers saw

Two isolated AI reviewers independently scored randomized, silent A/B pairs from 48 distinct Taiwan clips. Each trial used the same four candidates, reference event and playback window on both sides. The editor reranked the shortlist for attention, composition, motion and face conflicts. Reviewers inspected decoded frame sequences, cut-adjacent images and motion evidence. They received no source names, system scores or answer key. They agreed on the preferred side or tie in all 12 trials. These are two AI judgments per trial, with possible shared biases. They are not 24 independent trials or a human audience study.

| Mean score out of five | Appearance and motion | With editorial checks |
| --- | ---: | ---: |
| Editing quality, all 12 | 3.00 | 3.38 |
| Creativity, all 12 | 3.04 | 3.29 |
| Editing quality, five changed | 2.90 | 3.80 |
| Creativity, five changed | 3.20 | 3.80 |

Creativity rewarded a distinctive connection that conveyed place. A narrow lane opening into a river valley preserved the viewer’s line of sight. A lantern-to-bowl cut echoed warm shapes across a change of scale. The losing choice cut away from a pointing gesture too soon. Both reviewers preferred the baseline connection from food preparation to a traveler enjoying the food. **Check whether the action has paid off before accepting a visually smooth cut.**

Seven exact repeats help check side bias. The five changed cases offer limited evidence of preference. All tested edits were straight cuts. Sound sync, full-sequence rhythm and transitions the detector missed remain untested by these votes.

## Detection on two held-out edits

An independent labeler inspected two 15-second reference excerpts at 30 fps. Both were new to this visual-learning benchmark. Each comparison used a fresh library. The scoring set contained supported events only. Decorative overlays, film burns, map graphics, soft wipes and collage changes were excluded. We counted two same-shot jump cuts as edits.

| Excerpt | Correct | Missed | False detections |
| --- | ---: | ---: | ---: |
| R1, travel montage | 11 | 2 cuts | 0 |
| R2, effects montage | 3 | 4 cuts and 2 grids | 0 |

Matching the same kind within one frame gave **100% precision, 63.6% recall and 77.8% F1**. All 14 matches were frame-exact. The detector recovered 14 of 20 cuts and neither grid. Its earlier 21/21 result was on development material. The held-out test exposes a gap on layered edits and repeated footage. For shot comparisons we used the first six detections from R1 and cycled R2’s three twice across different groups.

## Output tokens

The 12 baseline handoffs totaled 739 tokens. The equivalent fields for the new selections totaled 740. Adding the editor decision, warnings and face-check status cost 156 more tokens. The full results totaled 2,636 tokens and the brief results 896, a 66.0% saving. The brief handoff costs 21.2% more than the stripped baseline. Counts use compact JSON and o200k_base without proof paths. They exclude inference, prompts, visual inputs and reviewer tokens.

For an audit, each score sheet row is one trial. Compare each judge’s quality score first, then creativity to resolve ties. Average each column pair across both judges and all trials. Restrict to identical=0 for the changed-only analysis. Token columns are totals per trial. Media, face data, source paths and presentation keys remain private.
