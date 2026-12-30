# P0 blind retest

**One unanimous preference for the new edit, one split decision and ten frame-identical comparisons.** A small numerical improvement across two changed edits is insufficient to establish a general advantage.

We froze the P0 code before inspecting the new references. We compared it against public commit f9f3795, including that version’s existing editorial checks. Both ran offline with separate libraries. No model retraining, threshold tuning or taste votes were applied during evaluation.

## New material

An independent AI labeler inspected two previously unused 18-second edited excerpts, a location film at 24 fps and a commercial at 30 fps. We matched events by kind and onset within one frame. Both versions found exactly the three and nine labeled cuts, with zero extra calls and exact timing. Neither excerpt contained a grid. The result cannot establish improved grid detection.

We reused the [blind protocol](visual-blind-protocol.md) with 48 other Taiwan reserve clips, positions 49–96 in the same seeded shuffle. We checked that clip hashes did not overlap the prior pool. Six groups of four per reference used the first six common cuts in order, cycling the first reference’s three. Both versions could select different shots or anchor times. Two isolated AI reviewers had separate randomized order and side assignments. They inspected silent frame sequences and motion around each cut, without seeing system scores or keys. This measures short visual edits, not audio sync or long-form pacing.

| Mean out of five | Published | P0 |
| --- | ---: | ---: |
| Editing quality across 12 | 3.00 | 3.17 |
| Creative specificity across 12 | 3.13 | 3.17 |
| Quality on two changed edits | 2.75 | 3.75 |
| Creativity on two changed edits | 3.25 | 3.50 |

Both reviewers preferred the window-to-food action over a cut to a crowded screen. The second choice divided them. One favored a portrait followed by a glance. The other preferred the visual connection between transit signs. The reviewers agreed on all ten identical pairs. [Anonymous scores and token counts](visual-p0-scores.csv)

## Tracking evidence

Repeating all 12 rankings reproduced the decisions. Among shortlisted pairs, the audit counted 14 outgoing face tracks, four fingertip tracks and one localized motion track. Two face tracks had incoming counterparts. Counts include repeated anchors. Neither changed winner had a reliable outgoing track. No gesture penalty fired in the ranked comparisons. The votes therefore cannot isolate a benefit from gesture detection. Five samples can miss an action or confuse camera movement with a hand gesture.

A separate outgoing-only sweep used five frames spaced four frames apart across 912 overlapping windows of the same 48 clips. It found 35 fingertip tracks and flagged eight possible mid-gesture windows across three clips. One showed a hand working a spoon. These are overlapping alerts, not eight independent gestures or an accuracy estimate.

## Grid stress test

The previous development material yielded all 22 labeled events plus two partial-grid warnings on overlays. It was used to debug the detector, so it is excluded from the blind results.

Separately, we constructed 18 tile sequences and six unchanged controls using moving footage from the new pool. Each used the first 48 frames of successive clip pairs at 192 × 108. We shuffled nine indices with Python seed 62055, taking nine, seven, six or zero cells in rotation. Starting on frame nine, pairs of tiles blended over three frames every four frames. Success required a single correct grid type, all observed times within one frame and all missing cells left unknown.

| Controlled case | Published | P0 |
| --- | ---: | ---: |
| Complete timing, nine tiles | 0/6 | 3/6 |
| Partial timing, seven tiles | 0/6 | 2/6 |
| Partial timing, six tiles | 0/6 | 0/6 |
| Controls without grid calls | 6/6 | 6/6 |

P0 flagged 12 of 18 grid sequences, including incomplete warnings, but only five passed the strict timing check. Treat partial timing as an inspection lead. Do not fill gaps automatically.

## Token cost

The 12 brief results increased from 873 to 986 tokens, about 9.4 additional tokens per comparison. Full JSON increased from 2,604 to 2,719. Brief output saved 63.7% versus full P0 results. Counts cover serialized compact JSON with o200k_base, excluding prompts, media, reviewers and inference. No private clips, raw face observations or review keys are included.
