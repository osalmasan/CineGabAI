# Editable transitions

Use an editorial journal. Start with an approved story and a verified straight assembly. Keep the order, speed, framing, grade and sound constant while comparing joins. Save clean playback first. Try an existing audio bridge and one motivated visual change. Keep the cut on a tie.

## Spot the joins

Supply a JSON list in timeline frames, zero based. Frame is the first incoming frame. The effect runs from frame minus before through frame plus after, excluding the endpoint. Tail extends sound review after the landing in whole frames. Example for a cut at frame 120

```json
[{"frame":120,"kind":"zoom_push","before":8,"after":7,
  "motivation":"scale","reason":"Follow the same person into a closer view",
  "faces_safe":true,"focus_gap":0.1,"stable":true,"strength":0.12,"tail":4}]
```

Inspect both shots. Supply measured normalized focus displacement and verified face safety, movement direction, foreground coverage and landing evidence. Pass continuity warnings in flags, opposing motion as opposed, a crossing seam as face_seam and a verified foreground reveal as coverage. These are operator inputs. Never assume a pass from missing footage. Use sound_bridge when sound already carries the change. Only request an audition after listening dry. Preserve the planned musical offset and the existing mix on a strong anchor.

Choose scale, motion, reveal, time, callback or chapter as motivation. Unlisted joins stay clean. Manual mode keeps coverage and continuity checks. Adaptive mode adds two frames around gestures, declines closely spaced or repetitive moves and protects audio bridges. Overlaps require extra incoming head and outgoing tail. Set allow_shorten only for flexible durations. For speed changes provide samples as two increasing arrays of source frame positions, one per visible frame on each side or per frame of overlap for both sources. Check interpolated and motion blur footprints separately.

## Build the three options

Use the media Python environment from setup. Change mode and output name together for clean, manual and adaptive. Omit --sound only for an undesigned mix. Build the sound interchange before adding transforms. Keep the same sound manifest for all following steps.

```sh
travel_python transitions.py story.json joins.json adaptive.json --mode adaptive --edition portable --sound field/sound.json --xml roles.fcpxml
travel_python transitions.py story.json joins.json verified.json --mode adaptive --edition portable --sound field/sound.json --controls proof.npz
```

The first command writes a plan and a separate FCPXML. The second binds the independent comparison data to a regenerated plan. Attach --picture and --transition-plan adaptive.json at edit, then --sound field/sound.json and --transitions verified.json at finish. Recreate the plan and proofs after changing the story, sources, recipe, cues, graph parameters or sound. Include a graph digest in the cue for custom graphs. Use transitions.changes(plan) as changes in a resolve_workflow job to include sound tails and source dependencies.

## Check editability and playback separately

Only straight video cuts, zoom_push and pan_slide have XML output. The exporter expects the source-linked story interchange, validates trims and checks linked role placements when a sound manifest is supplied. It refuses existing effects and unsupported graphs. Inspect the actual imported transform timing, units and interpolation. Other catalog entries require host work. Check the edition again on the host. A Loader prototype is a study. Build custom graphs from linked MediaIn sources. Obtain explicit approval before inserting any baked clip.

After reopening, check both source IDs, the active output path and animated values. For transitions.native(event, evidence) record linked, active, reopened and reversible as true only after testing. Supply observed sources, route, keys and a numeric probe array of original, changed and restored values. For graph tools supply graph_verified, recipe and span as well. This validates operator evidence. Offline playback never establishes host editability.

Supply a NumPy archive with clean and control arrays at 96 by 54 grayscale, one image per timeline frame. Build control independently from the intended curves and plates. Never copy the candidate as its own reference. Include aligned outgoing and incoming arrays named out120 and in120 for a gradual event at frame 120. Dissolves use blend progression. Tile wipes and strip reveals use incoming area. Weak or ambiguous evidence stays unresolved. Other unmeasured graph recipes need a specific observer before automatic signoff.

Scan the full file. Inspect borders, held frames, flashes, mistiming and changes beyond the effect. Compare the clean version and watch the actual delivery with audio in real time before claiming monitored playback. Reduced grayscale checks cannot judge color, subtle facial distortion or dramatic value. Give blind reviewers neutral files with no plans or issue lists.
