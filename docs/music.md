# Music-driven editing

Choose a mode before shaping the story. Keep the exact recording, permission evidence, cue sheet and proofs private. Use the offline Python environment in [setup](setup.md#free-local-optimization) for media commands. The default location workflow still accepts legacy stories without a sheet.

| Start option | Picture and recording |
| --- | --- |
| --music location | Location-led or silent. Keep the existing story timing. |
| --music music-led | Spot the supplied recording before shape. Compare unchanged, beat and phrase timings. |
| --music locked | Keep P1 picture. Optionally list authorized recording slips in frames in the sheet's slips array. Positive means starting later in the recording. |
| --music original | Give the composer the baseline frame map. Use the rendered original score for spotting and verification. Keep picture fixed. |

## Make the cue sheet

Start a fresh journal with a unique slug. The following example uses portable mode and assumes the private output directory already exists. Complete brief and discover with the journal's current checkpoints. Use an authorized, continuous PCM WAV stem spanning the edit. For a prepared song splice or tempo change supply the approved consolidated stem and retain the original and preparation notes. A song title is insufficient.

```sh
./cinegabai trip01 start "Open picture for a private journey" --edit --editorial --music music-led --edition portable
travel_python music_cut.py "$TRACK" "$PRIVATE/cues.json" --fps 30000/1001 --frames 810 --origin 0 --revision 0 --mode music-led --rights "User recording, private review only"
```

Use the same exact rate in the cue sheet and the corresponding numeric rate in the story rows. The origin is the absolute source sample at record frame zero. The draft hashes the recording and suggests unconfirmed spectral peaks. Listen to the actual recording. Review head, middle and tail, pickups, half-time ambiguity and changes of tempo. In Python, music_cut.tempo(samples, rate) returns local BPM from successive confirmed beat samples. Never classify SFX or speech as beats from amplitude alone.

Edit the private cues array. Confirm only supported markers. Use beat, downbeat, subdivision, pickup, phrase, build, energy, break, rest, drop, return or vocal. A vocal window needs an exclusive end sample. Give meaningful markers confidence from zero to one. An onset alone cannot drive timing. Keep evidence notes alongside each marker. Add at least one confirmed picture target. For example, these are two independent illustrative records.

```json
[
  {"sample":144000,"role":"downbeat","confirmed":true,"confidence":1,"shot":"door","event":"cut","offset":-2,"tolerance":1},
  {"sample":384000,"role":"return","confirmed":true,"confidence":0.95,"shot":"ride","event":142,"offset":0,"tolerance":1}
]
```

Use actual shot IDs. A cut is the incoming boundary after the opening shot. A numeric event is an absolute source frame inside the protected range. Negative offsets anticipate the music and positive ones let the picture follow. Tolerance is in frames. Mark sync speech in protected source ranges and add record-frame voice windows such as `"voices":[[90,150]]` to the sheet for vocal overlap warnings. Check levels and intelligibility separately. Keep local time in samples until converting to absolute record frames.

## Approve and hand off

Copy the complete sheet into the story brief's music field before running story_cut.py. Use strategy hold, beat or phrase in the sheet. Beat needs confirmed pulse markers. Phrase is the open-picture default. The planner retains the P1-selected order and runtime, shifts legal adjacent boundaries and slips interior actions within checked handles. An impossible target stays visible in holds and the event error. Re-spot or approve a deliberate offset before lock. Review all trials by ear. The P1 score and alternatives still describe the story selection.

```sh
travel_python story_cut.py "$PRIVATE/rows.json" "$PRIVATE/brief.json" "$PRIVATE/story.json"
./cinegabai trip01 record 2 shape "Selected protected gesture" --story "$PRIVATE/story.json"
./cinegabai trip01 record 3 spot "Checked entrance and release" --cues "$PRIVATE/cues.json"
```

Use current checkpoints on resumed projects. Read the music_handoff path in the journal packet. Its sheet, decision and picture define the recording, selected sample origin, markers, target frames, residuals and source ranges. Use a separate editable music track and timeline markers. Preserve the clean alternative. Record edit with --picture from the actual assembly. Revisions return to shape with a new revision number and need fresh spotting. Never repair an approved journal by editing JSON in place.

## Review

First gather independent impressions without labels or expected targets. Ask when attention drifts, what action lands, whether repeated cuts help, and whether the end resolves. Then run the normal stereo scan in review. The music check compares detected cuts and sampled source gestures near expected positions with target frames. It checks each audible second against the approved stem at zero lag and flags correlations below 0.5. Missing observations, target misses and weak sync block approval. Repetition, unmatched transients and voice overlaps are listening prompts. Unmatched transients are not confirmed errors.

This first pass assumes a continuous recording on the edit clock and source-linked straight cuts. Heavy mixing, motion effects, near-identical frames or strong grades may leave evidence unresolved. Check a clean proof and the final mix. Retain normal independent review and playback verification for the delivered files.
