# Story-led picture auditions

Use this offline path for a supervised story comparison with 3–12 checked moments. The ordinary B-roll audition remains available for quick selects and control cuts. This path requires source observations from the editor or agent. It does not identify people or infer real reactions from a face tag.

## Prepare the evidence

1. Use [nomination and proof](broll.md#nominate-shots). Watch the source handles. Keep the full checked window, even when only a short gesture must survive. If a later moment comes from the same file, give it a new ID and check that interval too.
2. Add the fields below to each checked row. Keep the original id, absolute path, stamp, fps, frames, checked, in and out. Use integer source frames with exclusive ends. Put all files outside Git.
3. Compare a setup, visible change and payoff with any optional beats. If the source only supports a fragment, keep it as a manual audition and report the gap.

| Field | Meaning |
|---|---|
| stage | setup, beat, change or payoff. Use one order group for each required stage. Only beat groups can be omitted. |
| order | Integer story position. Give interchangeable takes the same position and stage. Supply the observed event order before comparing treatments. |
| purpose | What the viewer learns. Use the same wording for redundant information. |
| protect | Two frame numbers covering the complete action within the checked window. |
| role | Existing nomination role for duration guidance. A reaction requires a nonempty reaction_evidence note. |
| place, movement | Observed place and horizontal direction, −1 left, 0 neutral, 1 right. Leave unknowns absent. |
| exit_x, entry_x | Optional outgoing and incoming focal positions from 0 to 1. Recheck on the actual trimmed frames. |
| motif | Optional verified callback. Repeated labels alone do not prove identity. |

Example brief.json for a 20-second, 30 fps scene

```json
{"question":"Will the ferry arrive?", "change":"The ramp lowers", "payoff":"The first passenger steps ashore", "frames":600, "fps":30, "revision":0}
```

## Compare and lock

Run from the checkout with Python 3.12 and a private working folder. Use a fresh project slug and output path.

```sh
python3.12 cinegabai.py ferry start --edit --editorial "Waiting for the ferry"
python3.12 story_cut.py "$work/rows.json" "$work/brief.json" "$work/report.json"
```

The planner compares chronological and payoff-first arrangements. A return needs the opening motif at the payoff or in the preceding optional beat. An ending that already echoes the opening may have the same order as the chronological version. Compare the actual shot lists. To choose a supported direction set treatment to chronological, payoff-first or return in the brief and regenerate to a new file.

The score rewards new purposes and compatible joins, penalizes redundancy, direction reversals, large eye jumps and departures from role timing. The question, change and payoff are editorial commitments for review. They are not machine-scored prose. Rate defaults to the first candidate. Incompatible shots are excluded and missing required stages stop planning. No retiming or automatic conform occurs.

Inspect alternatives, excluded shots and joins. The omission score is the best feasible sequence without that moment, allowing replacements. Null means no valid sequence. Hold frames show how far the cut can move later without crossing a protected gesture or exhausting handles. Check reversals and unknowns at speed. Supply corrected observations and replan before locking.

## Handoff and revision

Record brief and discovery normally. Use the current checkpoint from the journal. Example first pass after those two records

```sh
python3.12 cinegabai.py ferry record 2 shape "Keep the complete crossing" --story "$work/report.json"
python3.12 cinegabai.py ferry record 3 spot "Silent comparison"
python3.12 cinegabai.py ferry record 4 edit "Compared assembled picture" --picture "$work/actual.json"
```

Read actual.json from the assembled picture list or parsed interchange, independently of the plan. Each row needs id, path, frames, fps, in, out and relative record start. Use the original moment ID, source file length and source-relative frame numbers. Compare against the report with story_cut.verify. Never submit a copy of story_cut.picture(report) as readback. An offline comparison verifies the list only. Separately confirm imported source links, trims and playback before delivery.

Keep the first viewing blind. After collecting feedback use story_cut.feedback(report, relative_frame, note) to map observations to a source frame and revision. Keep the original cut. Following a review revision, supply both a fresh --story matching the journal revision and --picture at edit. The journal preserves prior edit decisions.

## Shot economy and emotional payoff

Set `"economy": true` in the private brief to plan backward from a final image. Keep the existing checked rows and revision workflow. This option is separate from the earlier `payoff-first` treatment, which shows the ending first. Omit treatment or use chronological.

1. **Find human moments.** Run `python3.12 payoff.py "$work/rows.json" "$work/cues.json"` with PyAV, Pillow and NumPy. The local macOS Vision helper samples about five frames a second for face or hand detections near movement settling. Camera motion and bystanders can produce suggestions. Missing observations return unavailable. On other platforms inspect the sources manually or pass a local detector to `payoff.discover`. Inspect the full action and confirm only observable behavior. An optional `moment` such as `{"frame":84,"evidence":"The passenger turns back toward the doorway"}` must fall inside protect. Never infer identity, intent or an emotional response from a detection.
2. **Compare endings.** Give payoff alternatives the same final order. For each provide `ending` describing the visible image, a `strength` from 1 to 3 and a source frame `reveal` within protect. Use 1 for a weak suggestion, 2 for visible progress and 3 for a clear answer. The strongest feasible tier wins, then the planner compares sequences leading to it. When the pool contains only one ending, disclose that limitation.
3. **Protect anticipation.** Use `lead_frames` for minimum buildup before the reveal in that shot. Set `finish_by` to the exclusive last usable boundary to avoid a camera drop. On an earlier shot set `reveals` to the ID of an ending it would spoil. The planner rejects that pairing. Keep thresholds inside the proof.
4. **Check redundancy.** Assign the same `information` value to shots that tell the viewer the same thing. The planner compares those groups, normalized purposes and equal-length visual hashes with at most four differing bits. A confirmed new gesture can justify a repeated view. Check exceptions at playback speed.
5. **Compare one change at a time.** Run story_cut.py as above. For each optional beat, `trials` removes a selected shot or restores an excluded one. Each feasible trial lists source IDs and exclusive intervals at fixed total duration. A score delta compares that trial with the selected plan. An incompatible take or insufficient handles can make a trial infeasible. These are paper edits. Render close alternatives before deciding by eye.
6. **Check the arc.** Read `arc` for the change, confirmed gestures, reveal, remaining frames and warnings. An ending only records a `resolution` when backed by an observed frame and evidence in the protected interval at or after the reveal. Otherwise it stays unconfirmed. A clean diagnostic cannot certify emotional impact. Ask fresh reviewers to describe the change and ending before disclosing the plan.

Keep the original comparison, ratings and feedback private. Recheck the exact final picture list after changes. The existing workflow without economy remains available.
