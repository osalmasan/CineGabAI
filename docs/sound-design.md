# Sound design on a locked picture

Use the [offline media Python](setup.md#free-local-optimization) for all media and journal commands below. Keep the story, recordings, working directories and reviewers’ files private. No extra plugin is required for the role mixer.

## Start with the actual location

Start with a fresh slug and use the appropriate [music mode](music.md). Include --sound-design with --editorial to require an explicit sound decision at finish. Existing editorial journals can supply --sound at finish without restarting.

```sh
travel_python cinegabai.py trip01 start "Travel by rail" --edit --editorial --sound-design --music music-led --edition portable
```

Complete the usual discovery, shape, spotting and edit steps. Set STORY to the verified story JSON and PRIVATE to a private working folder. The survey reads the selected recordings locally. Use scenes up to 120 seconds.

```sh
travel_python sound_design.py "$STORY" "$PRIVATE/plan.json"
```

Listen through before deciding. The survey checks stereo timestamps and flags possible clipping, cancellation, missing handles or heavy low frequencies. A warning alone does not identify wind, speech or music. Mark important lines, laughter, footsteps and intentional quiet. Omit unclear recordings and document any reconstructed sounds. Keep sync and production rights separate from general rights to use the picture.

## Choose the layers

The plan is bound to picture order, source ranges, protected actions, rate, revision, music source and placement. Keep its lock unchanged. Rebuild after a revision. Use these lanes when needed.

| Lane | Role | Intended content |
| --- | --- | --- |
| A1 | Dialogue | Approved sync speech or narration |
| A2 | Location | Original sync production audio |
| A3 | Ambience | Reviewed room tone or environmental beds |
| A4 | Foley | Physical detail matched to a surface |
| A5 | Transitions | Sound bridges and motivated movement |
| A6 | Accents | Occasional punctuation |
| A7 | Music | Automatically placed from the approved cue sheet |
| A8 | Score | Additional authorized score layers |

Use zero-based frames and exclusive ends. The voices array holds dialogue windows. Competing layers duck smoothly by duck_db, default 6 dB. Protect windows silence added layers while preserving the music and dialogue. Retain inherited rests and voice windows. Use the clean master as a control. Never double the same music on A7 and A8.

The survey suggests listening points. In Python use sound_design.spot(plan, frames, stereo_bed, actions=observations) with an array shaped samples by two, and a map from integer frames to observed action descriptions. It checks existing attacks and approved musical returns. Missing action evidence calls for audition. No suggestion inserts sound. Compare with the dry cut before approving an event. For approved effects use the [local library](library-sfx.md) or [zero-library route](zero-sfx.md).

Add event objects to the events array. Each needs frame, action and reason. Use keep to document a dry moment. Silence and duck need an exclusive until frame. Silence suppresses added material. Duck lowers music and score. Add and bridge place clips.

```python
import sound_design as sd

story = sd.load(story_path)
plan = sd.load(plan_path)
plan["events"].append(sd.location(
    story, shot_id, rights_evidence, "Carry train air over the join",
    lead=4, tail=3, db=-8))
plan["events"].append(dict(
    role="Foley", action="add", reason="Verified wheel contact",
    frame=contact_frame, start=0, length=24000, anchor=4800,
    source=sd.asset(wav_path, "user-local", source_label),
    db=-6, pan=0.1, fade=240))
sd.save(new_plan_path, plan)
```

Substitute reviewed values. Event start, length, anchor and fade are **48 kHz samples**. Anchor is the contact offset from the chosen clip start. Use the contact point even if a later peak is louder. External sources need a 48 kHz stereo WAV, license, provenance and applicable credit. Source hashes are rechecked. A camera event uses shot and rights instead of source. Sync roles must retain their offset. Check the extra handles before extending audio across a join. Optional lowpass is in Hz. Pan ranges from −1 to 1. Layering a detail over a confirmed major musical accent requires a written override. Suppressed cues require correction or an explicit allow_silence flag after listening.

## Build and check

```sh
travel_python sound_design.py "$STORY" "$PRIVATE/mix01" --plan "$PRIVATE/approved.json"
travel_python sound_design.py "$STORY" "$PRIVATE/edit01.fcpxml" --manifest "$PRIVATE/mix01/sound.json" --picture-xml "$PRIVATE/picture.fcpxml"
```

Use a fresh directory for each build. Preserve the clean alternative. The optional XML step accepts one source-linked straight-cut sequence with video-only clips and optionally the approved connected music clip. It copies the sequence and connects each active stereo role once. Verify the import and track mapping in the target host when authorized. Individual stems can be moved, muted and adjusted. Clip envelopes, filtering and panning are rendered into the stems. Edit the plan and rebuild for per-event changes. Never stack Mix.wav on the active stems.

At the current finish checkpoint supply --sound clean for the untouched baseline or --sound with the full path to sound.json. Use the current checkpoint number in place of N. Normal grade and playback gates still apply.

```sh
travel_python cinegabai.py trip01 record N finish "Reviewed stereo and mono" --sound "$PRIVATE/mix01/sound.json"
travel_python cinegabai.py trip01 scan "$PRIVATE/proof.mov"
```

Review the matched copies blind before reading intended cues. Check quiet passages, dialogue over vocals, room transitions, repeated dips, doubled attacks, missing tails and the end on headphones and small speakers. Treat clustered cues as listening prompts. A null test cannot establish taste or intelligibility.

The scan replays the plan, verifies stems and compares the decoded program in 20 ms blocks after a small global gain allowance. It checks true peak and reports mono loss. Music timing uses its isolated stem. Delivery repeats the program check alongside normal playback verification. Prefer PCM proofs. Lossy encoders or external processing may require investigation. Recheck the clean reference and actual output before approval.

## Speech competition

Rescan verified stems after changing the mix. The critic checks the Dialogue stem and the marked voice windows on Location. Without marks, macOS 12 or newer with Swift and SoundAnalysis can estimate speech locally on the isolated Location track. On other hosts supply frame ranges in `voices` or use Dialogue. Check `design.speech.location_status` for missing coverage.

A speech question flags at least two consecutive 200 ms blocks where competing layers are within about 6 dB of the target or louder in the 300–4000 Hz band. The margin is target minus competing power in dB. Check channel cancellation separately. Location can contain several voices and background noise. Speech estimates can miss words or confuse incidental voices with intended dialogue. Listen before ducking any layer. No transcription or automatic approval is involved.
