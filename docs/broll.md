# Local B-roll finder

Ask CineGabAI to find unused two-second cutaways around a specific cut, review their first, middle and last frames, and audition your picks in a separate Resolve project. It uses the Footage Intelligence role. Search and indexing run on the Mac without model downloads or services.

## Build a private index

Use macOS with Swift, Vision and Python 3.12. For proof sheets use the [offline analysis environment](setup.md#free-local-optimization) with uv, PyAV and Pillow. Keep the database and reports outside Git and cloud sync. Use a separate database per authorized library. It contains source paths, scene labels and feedback.

```sh
P="$HOME/Movies/TravelProof/my-trip"
mkdir -p "$P"
ROOT="/Volumes/MyDrive/Trip"
B="$P/shots.db"
./cinegabai broll "$B" index "$ROOT"
./cinegabai broll "$B" find 'show me city streets without crowds' --horizontal --seconds 2
```

Rerun index after changes. Size and modification time identify source revisions. Missing or changed sources are skipped at search time. Scans add to the library, so use a new database when narrowing permission. MOV, MP4 and M4V files are sampled in memory at up to twelve points per clip. No proxies or frame folders are generated. Review the failed list. Long takes can hide actions between samples.

For a trusted existing survey add both `--inventory discovery.csv --previews /path/to/samples`. The CSV needs clip, relative_path, fps, frames and samples (space-separated seconds). JPEGs use CLIP-0.jpg, CLIP-1.jpg and so on, in timestamp order. Verify the mapping and regenerate stale surveys before using this shortcut. Missing JPEGs trigger source sampling.

## Find a cutaway

Use the same absolute media root as Resolve. The context command prints a read-only Python script. Run it through davinci_resolve run_script on the intended timeline. Save its result object as context.json in the private folder. The frame argument is relative to timeline start.

```sh
./cinegabai broll "$B" context "$ROOT" 660
./cinegabai broll "$B" find 'people city streets and food' --seconds 2 --horizontal --fps 29.97 --context "$P/context.json" --limit 15 > "$P/options.json"
./cinegabai broll "$B" proof "$P/options.json" "$P/sheet.jpg" > "$P/checked.json"
```

Search ranks partial matches to English keywords, aliases and folder names. Inspect hits and labels. People counts cannot identify relationships. Wide, close, bright, dark, steady and dynamic are estimates from face size, outdoor labels, grayscale and visual change. Verify expressions, movement direction, sound, color and continuity manually. The shortlist suppresses similar frame hashes and repeated source paths. Timeline context excludes direct sources on enabled video tracks and favors similar lighting and labels from up to six nearby clips. Nested timelines, proxies with different paths and hidden composite contents require manual inspection.

Each result gives a sample time in seconds plus zero-based source in and exclusive out frames. FPS filters are independent of the surrounding edit. A proof decodes the proposed range and holds uncertain rates, offsets, lengths or irregular timestamps. Only checked ranges go to the audition. Inspect the sheet and watch the original at speed before deciding.

## Survey a large library

Use the [local Qwen environment](scout.md#label-footage-with-local-qwen) and the same trusted CSV and preview directory used for indexing. Use absolute paths consistently. This mode accepts two to four ordered JPEGs per source. It keeps the model loaded, groups inference into batches and checkpoints labels after each batch. Source media stays in place. Rerun the same command after an interruption. Lower the batch size if memory is tight.

```sh
./cinegabai broll "$B" survey "$ROOT" "$CSV" "$PREVIEWS" --batch-size 16
./cinegabai broll "$B" find 'walking and smiling' --survey --context "$P/context.json" --limit 10 > "$P/leads.json"
./cinegabai broll "$B" proof "$P/leads.json" "$P/review.jpg" --ai > "$P/ranges.json"
```

The survey reuses existing timed samples. It stores recognized cues and source and model version information in the index. It discards the temporary image grids and model descriptions. Use a matching survey and index after changing source files or preview mappings. The index relies on source size and modification time.

`survey_labels` describe a whole clip from sparse samples. Candidate in/out points are proposals. Two actions can involve different people at different times. Inspect the source around each sample and verify the actual range before an audition. `ai_labels` come from the independent six-frame range pass. A reviewed range takes precedence even if it has no labels. `--ai-only` always restricts results to positive range labels. Empty results can reflect sampling gaps or limited action vocabulary.

## Find actions and visible reactions

Use the [optional local Qwen installation](scout.md#label-footage-with-local-qwen) on Apple silicon. Reuse an existing installation. No downloads happen during a search. Run the ordinary index first, then shortlist faces, places or objects. Use a fresh sheet filename for each pass.

```sh
./cinegabai broll "$B" find 'faces people close' --seconds 2 --context "$P/context.json" --limit 12 > "$P/people.json"
./cinegabai broll "$B" proof "$P/people.json" "$P/reactions.jpg" --ai > "$P/reactions.json"
./cinegabai broll "$B" find 'walking and smiling' --seconds 2 --context "$P/context.json" --ai-only
./cinegabai broll "$B" find 'waving or holding hands' --seconds 2 --ai-only
```

The model sees six ordered frames from each timing-checked range. It runs offline on up to 30 candidates per proof. The sheet shows three frames for review. Only recognized visual terms are cached in SQLite, keyed to source sample, exact range and model/prompt version. The intermediate frame grids and raw descriptions stay in memory. A repeat proof still checks original timing but skips cached inference. The report counts analyzed, reused and held replies. An empty label list gives no positive evidence.

Use the same duration for subsequent searches. Search reads existing labels without launching the model. If coverage is thin, analyze another shortlist. An empty search does not rule out an action elsewhere. AI terms must occur together within a range unless you use “or”. They may belong to different people or occur in a different order. Try turning head, looking at the camera, lifting food, pouring, dancing or hugging. “Joyful” searches for smiling or laughing, “sad” for crying or frowning, and “surprised” for raised eyebrows or an open mouth. Review the returned `ai_labels` and play the original to verify the gesture and its context. These cues cannot establish a person's feelings. Avoid interpreting dialogue or identity. Leave uncertain results out of the assembly.

If a cue is visibly wrong, use `./cinegabai broll "$B" dismiss ID IN OUT LABEL` with the exact ID, source frame range and label from the result. This removes just that cached prediction. It leaves the original, other labels and personal votes untouched.

## Nominate shots

CineGabAI starts sequence work by nominating shots. Use an existing journal slug and authorized local index. Capture the timeline context above when working from an edit. A first project without a timeline can omit the context flag for discovery. Keep every output in a private directory and use fresh filenames.

```sh
./cinegabai broll "$B" nominate --project my-trip --brief 'walking, street food and smiles' --context "$P/context.json" --limit 20 > "$P/nominees.json"
./cinegabai broll "$B" proof "$P/nominees.json" "$P/frames.jpg" > "$P/checked.json"
./cinegabai broll "$B" audition "$P/context.json" "$P/checked.json" 'Travel selects 01'
```

The first command links the database, filters and optional context snapshot in that local journal. Use the same command again to change them. Journal packets recompute nominations during discovery, shaping and editing, plus brief and spotting when linked. The critic receives no nominations. Refresh the snapshot after the timeline changes. For existing journals without a library, scope the source footage before linking anything.

Read the coverage and gaps in the report. Establishing, action, detail, reaction and transition are suggested uses. Counts describe this shortlist. Missing roles may need a wider search or shorter duration. Candidates are ranked by brief terms, visible expression cues, framing, estimated movement, exposure headroom, available handles, nearby lighting and subjects, role fit and local votes. Scores are relative heuristics. Verify actual focus, motion, lighting, performance and sound. A checked range has passed timing checks only. Review the frames and play the originals before using them.

Add `--ai` to proof for the optional local model. Add `--horizontal` or `--fps 29.97` to nominate for a specific audition. Use the default scene pass for a cut or add `--selects` for the role reel of up to ten distinct checked nominees at one rate. It emits a guarded Resolve script with timeline markers. Review and run it only with edit permission as described below. Supply checked IDs in order to curate a different pass. When the selected action needs more time, check a longer range before assembling it.

## Audition and learn

```sh
./cinegabai broll "$B" audition "$P/context.json" "$P/checked.json" 'Trip selects 01' ID1 ID2 ID3
./cinegabai broll "$B" vote ID1 keep
./cinegabai broll "$B" vote ID2 reject
./cinegabai broll "$B" vote ID2 forget
```

Replace IDs with the sample IDs from your results, in cut order. The audition command prints a script. Review it and use Resolve Timeline Editor with explicit edit permission. Record original project, timeline, bin, page and playhead. Pause playback and rendering. Running the script saves the open project and switches to a new uniquely named project. It imports references to originals and builds a timeline (silent unless you requested a sound mix) at one source rate. It checks every insertion including the first. If interrupted, inspect the current IDs and actual cuts before resuming. Reopen the original by verified identity and restore its state after the test. Review color and mixed-rate conform separately before any final edit.

Use `./cinegabai broll "$B" vote ID retained` for a shot the editor confirms was retained in a final cut. It has the same positive weight as keep. Only record explicit selections. Keep raises a moment and gently favors related labels. Reject hides that moment and lowers related scores. Other moments from the same file can still appear. Forget removes the vote and its influence. Each library learns independently. No training or uploads occur.

## Default scene pass

After nomination and proof, run audition without explicit IDs. It groups up to ten beats at one rate, cycles through available roles and compares spare takes. Keep the JSON, mix and generated script private. Review before running the script with edit permission.

1. Ask what each shot adds. Use geography, information, atmosphere, emotion or a change of time as a starting point. Replace generic role descriptions with a specific purpose after viewing.
2. Look for detail or hands, face, wide, perspective and an unexpected angle. The plan reports missing views. Verify suggested framing against the original. Skip angles the story does not need.
3. Allow more time for reactions. The automatic pass keeps the checked range on likely emotional beats. Mark an exact gesture, dialogue or laugh with `protect` after listening. Extend proof first if it crosses the range.
4. Compare options in Rule of Six order. The review weights are emotion 51, story 23, rhythm 10, eye trace 7, composition 5 and spatial continuity 4. These are heuristics. Eye trace and space start at 0.5 pending review. Override individual `ratings` with values from zero to one. Review actual movement across each cut.
5. HOLD skips a redundant or purposeless beat without retiming the previous shot. INSERT uses the proposal. REPLACE uses a stronger alternative. Ties keep the proposal. Explicit protection locks the proposed take. Check the result against an uninterrupted playback.
6. Listen for location sound, texture and useful silence. Audio is opt-in per shot. Use `sync` for foreground sound or `ambient` for quieter backgrounds. A positive `lead` starts audio early (J cut). A positive `tail` carries audio across the cut (L cut). Check overlap and speech intelligibility by ear. The mix uses short fades and peak headroom. Keep the mono 48 kHz WAV linked to Resolve.
7. Label verified recurring images with the same `motif`. The report pairs nonadjacent occurrences. Confirm the return changes how the opening feels. Avoid implying a shared location, relationship or reaction from similar tags.

For a directed pass, save an ordered JSON array as notes. Replace the example IDs and frame numbers with checked material. All ranges are source frames with exclusive ends. Both picture and audio must fit inside proof. Unmarked audio stays silent. The example assumes each checked range covers frames 0 through 179 at 30 fps.

```json
[
  {"id":"a","view":"wide","purpose":"Show the empty platform","motif":"clock","sound":"ambient","tail":6},
  {"id":"b","view":"detail","purpose":"Show the ticket","alternatives":[{"id":"c","view":"perspective","purpose":"Read the destination","ratings":{"story":1,"eye_trace":0.9}}]},
  {"id":"d","view":"face","purpose":"Let the goodbye finish","protect":[40,125],"sound":"sync","lead":5,"seconds":3.5},
  {"id":"e","view":"angle","purpose":"Return to the clock after departure","motif":"clock"}
]
```

```sh
./cinegabai broll "$B" audition "$P/context.json" "$P/checked.json" 'Scene 01' --notes "$P/notes.json" --report "$P/scene.json" --sound "$P/location.wav" > "$P/audition.py"
```

Omit notes and sound for an automatic silent pass. Keep the report to inspect decisions, gaps and timing. The planner uses only checked metadata and supplied observations. It cannot certify a complete performance, sound rights or a causal connection. Review the render, including the transitions and ending, before proposing any change to the working timeline.

For multiple treatments, nonoverlapping returns to one source and revision-bound picture verification, use the [story-led comparison workflow](editorial-intelligence.md) with checked moments.
