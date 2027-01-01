# Production automation

Use the installed media dependencies from `./install.sh`. Work under one private project slug. The launcher uses the local offline media environment for production checks. Keep manifests, evidence and exports outside Git.

## Confirm the brief

```sh
./cinegabai island intake "Edit a music-led film with sound design and transitions. Deliver a UHD master at 30 fps" > ~/Movies/island.json
# Review the proposal and fill the missing values before starting.
./cinegabai island start "Island crossing" --contract ~/Movies/island.json --edition portable
./cinegabai island production
```

Intake proposes settings from keywords. Confirm scope, edition, editorial mode, music, sound design and transitions. Set sources to existing absolute file or directory paths and rights to private or cleared. Private covers local use only. No setting authorizes distribution or host access. Explicit flags override the proposal, including --no-edit, --no-editorial and --no-sound-design. Keep the music mode consistent with editorial. Use a simple start without a contract for an exploratory plan.

Each target needs a distinct role. Here is a single example in the same JSON format as the targets array.

```json
[{"role":"master","width":3840,"height":2160,"aspect":"16/9","fps":"30","frames":900,"codec":"h264","layout":"stereo","sample_rate":48000,"colorspace":1,"color_range":1,"color_trc":1,"color_primaries":1}]
```

Use measured FFmpeg codec names and numeric tags. The example expects limited BT.709. Confirm each role separately, especially if two sizes appear in the brief. Use a rational string for fractional rates. For picture-only review set layout to silent and sample_rate to 0. The contract binds one graded proof to its study, preview or master derivatives on the same clock. Provide final --output paths in target order. Uncontracted journals retain one output per proof and a basic brief size check. Use explicit contracts for dependable verification.

## Run private checks

```sh
./cinegabai island production --check ~/Movies/island-check.json
./cinegabai island production --check ~/Movies/island-check.json --fresh
./cinegabai island production
```

The check JSON takes an absolute proof path and optionally outputs in target order. If outputs are absent the proof itself is checked against one target. Supply targets for an uncontracted journal. Include these values as applicable.

| Field | Evidence |
| --- | --- |
| picture | Actual picture rows array for the locked story |
| cues | Approved cue sheet object for music-led work |
| sound | Absolute sound manifest path |
| controls | Bound transition object including plan, archive and digest |
| reference, rows, look, intent | Aligned display reference path, ordered color rows, look name and optional approved offsets or tracked patches |

The check uses the existing journal story and transition plan. It can read the journal sound and controls after finish. Missing dependencies hold the affected work. A reserved media worker validates the picture, recording, stem and transition handoffs, checks the decoded proof, tests output playback and optionally compares aligned color. A proof checked against itself tests stream structure and cadence. It cannot independently establish creative sync. Review the report even on command success. A completed measurement can report blocked findings.

The director view lists P1–P6 states, active tasks, blockers, runnable automatic task IDs, claims without tokens, resource limits, current phase, checkpoint age, diagnostic runtime and queue wait. Recorded means checkpoint evidence exists. Partial indicates outstanding signoff. Waived indicates the route was outside scope. A study can never mark delivery verified.

Use [queue auto](queue.md) for eligible specialist reservations. Honor dependencies, recovery holds and existing media, Qwen and host limits. Do not send this report, earlier findings or filenames to blind readers. Use [anonymous screening](av-review.md), lock every reading, then run the serialized Qwen critic. Confirm full monitored playback and review objections independently. Only the normal review and deliver steps can approve outputs. They repeat mandatory checks even on a cache hit.

## Resume and recover

Repeat the check after a restart. Content and code signatures protect diagnostic reuse. Changed proof bytes require fresh audiovisual and output checks. Aligned color reuses measurements for identical display frame pairs and recalculates temporal, anchor and skin judgments. Use --fresh to ignore previous diagnostic entries. Each successful run saves a private report under diagnostics. The latest view also records rejected checks.

Check production before advancing. Any unresolved adaptive batch holds progress. Use the existing [working-copy protocol](adaptive-workflow.md) and verify readback after authorized access. Never replay an uncertain write. Keep one writer, a verified backup and the original edition and working copy. Honor any pause.

For a missing file, restore identical bytes and recheck. For changed work, use the current checkpoint from production. Example at checkpoint 7 follows.

```sh
./cinegabai island recover review "Replacement screening required" --at 7
```

Choose review for a repeat screening with the same approved grade, finish for a changed grade or mix, or edit for a picture change. Edit increments the revision within the existing limit and returns music-led edits to shape. Recovery archives prior evidence under history, retains the objection ledger and maps surviving shots by source position. Repeat the exact recovery command after an interruption. A monitor attestation, camera interpretation, native controls or creative decision cannot be inferred from a successful offline run.
