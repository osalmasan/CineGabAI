# Blind review of four-shot travel scenes

**Story mode improved mean storytelling and editing scores, but creativity fell and neither version won overall.** Use it as an optional draft. Keep the original cut available for comparison.

| Mean out of five | Published pair editor | Discovery story mode |
| --- | ---: | ---: |
| Storytelling | 3.33 | 3.46 |
| Editing quality | 3.21 | 3.54 |
| Creativity | 3.50 | 3.33 |
| Storytelling on ten changed edits | 3.30 | 3.45 |
| Editing on ten changed edits | 3.10 | 3.50 |
| Creativity on ten changed edits | 3.50 | 3.30 |

Both reviewers preferred the new sequence in four trials and the original in four. Two trials were frame-identical ties. One trial split the vote and one had a baseline preference and a tie. That is nine votes for story mode, ten for the baseline and five ties. Differences in score magnitude explain why the means and preference counts point in different directions.

## What changed on screen

- **Follow an action.** Both reviewers preferred the scene that followed a group to a cafe, then moved from the drink to the stirring hand. Repeated visual detail gave the sequence a clear destination.
- **Protect the ending.** A competing edit delivered a bowl and then cut back to paperwork. Both reviewers favored saving the arrival of the food for the final shot.
- **Keep a surprising alternative.** A sequence that moved from a boarding sign to traffic and a quiet coastal walk before returning to the sign suggested a daydream. Both reviewers preferred that baseline version.

The new mode suggested connections at 21 of 36 joins and marked 10 of 48 shot roles for review. Those counts measure the software’s own coverage, not correctness. Neither the classifier nor these ratings verify identity, chronology or causality.

## Output tokens across 12 scenes

| Output | Published pair editor | Discovery story mode |
| --- | ---: | ---: |
| Brief | 2,001 | 1,290 |
| Full | 5,458 | 5,824 |

The brief report used 35.5% fewer tokens. Full evidence used 6.7% more. The shorter handoff omits component scores and detailed semantic evidence. Inspect the full result before committing an ambiguous edit.

## Method

The published baseline was 083477e. The comparison used its pair ranking and five-frame continuity checks twice, excluding the first pair’s sources before selecting the second. We set a common 0.72-second handle requirement for the 1.2-second shots. Story mode considered the whole four-shot sequence, including the middle join. Its broader search and semantic scoring both changed, so this test cannot attribute a difference to the classifier alone.

We froze the code before looking at two new excerpts. One came from a separate short edit. The other was a nonoverlapping 24-second section of an earlier travel film, starting at 172 seconds. Both versions detected the same events. Six trials per reference cycled through successive pairs of hard cuts. The first excerpt had only two cuts, so its targets repeated across different candidate groups. References guided appearance and motion. Story mode inferred themes from the candidates.

The pool contained 72 distinct Taiwan clips with no matching file hashes in either previous blind pool. We used positions 97–168 in the [earlier shuffle](visual-blind-protocol.md), sorted by inventory order and divided into groups of six. Both arms chose four distinct shots from each group. No manual tags were supplied. All 24 silent edits used four 36-frame shots at 30 fps with the same encoding and no overlays.

Two isolated AI reviewers saw independently randomized sides and trial orders. They inspected decoded temporal frame sheets and motion around the cuts without system labels, filenames or scores. We locked both vote files before opening the keys. Ratings range from 1 (distracting) through 3 (serviceable) to 5 (exceptional). Preference follows storytelling first, then editing quality, then creativity. Equal scores remain ties. This is a small model-based evaluation. It does not measure human audience response, music synchronization or long-form pacing.

[Anonymized trial scores](story-scores.csv) include the two reference cut frames, identical-output marker, number of unmatched roles, proposed connections and both reviewers’ ratings. Each output-token count uses compact JSON with o200k_base, without proof paths. The baseline handoff contains two pair reports. The new handoff summarizes one scene. These counts exclude model reasoning, reviewer context, images and local compute.
