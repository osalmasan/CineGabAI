# CineGabAI audiovisual review and creative preferences

From the [agent workflow](agent.md), tell Codex to compare alternate versions, inspect all audio and picture, and log your choices. Keep the originals and the current proofs available. Use the offline travel_python shell function from the [setup guide](setup.md#free-local-optimization).

## Review silent grading proofs

For a video-only comparison at the journal review step, use `travel_python cinegabai.py mytrip scan --picture-only control.mov grade.mov`. Both files must be silent video streams without audio tracks. Follow the [colorist workflow](../skills/resolve-colorist/references/pipeline.md) for measured scope checks. Use the normal audiovisual scan for a finished film.

## Review an edit

At review, supply every proof together. A rescan replaces this revision's complete evidence set. Check the file count before passing. For a standalone read-only report, use the second command.

```sh
travel_python cinegabai.py mytrip scan "$D/one.mov" "$D/two.mov"
travel_python av_critic.py "$D/one.mov"
```

Use one zero-based constant-rate video and one 48 kHz stereo stream per proof. The scan checks frame and audio timestamps, duration and file identity. It allows up to 4,096 extra audio samples for end padding and analyzes the picture duration. It stores frame-by-frame picture change and stereo RMS, sound attacks, approximate cuts and review prompts under ~/Movies/TravelAgent/SLUG/av-REVISION.json. Passing review requires unchanged files and evidence for that revision. A pass is an editorial decision. The tool cannot know if a proof was omitted from the command.

The analyzer uses consecutive 96×54 grayscale frames. It flags image changes of at least 18 intensity levels above 2.5 times the local median. This measures image change, including camera movement or flashes. It cannot identify gaze or intent. Very still intervals from 0.5 seconds and quiet intervals below −60 dBFS from 0.4 seconds merit inspection. Audio accents are local spectral-flux peaks above the 96th percentile in a mono fold-down. A match is within 80 ms of a candidate cut. This can include speech or an effect. A higher count does not establish better rhythm. Review motion and sound together before approving changes.

## Verify final playback

Use the offline media environment. Before sharing a preview, compare the exact export with the approved master. This example checks a 2.9 second excerpt beginning at source frame 174. Supply the intended rate (for example `30000/1001`) and length from the edit.

```sh
travel_python playback.py preview.mp4 30 87 master.mov --start 174
```

For journal delivery supply one final path per reviewed proof in scan order. Each output must match its proof's full range. For a shortened deliverable review that range as its own proof. A reviewed file can itself be the output. In that case sync relies on the reviewed mix and monitored playback. Use `--picture-only` for standalone silent grading checks. Journal delivery infers this from the scan.

Play every output from start to finish at normal speed with audio where present. Check sync at the beginning, middle, end and critical cues. Record observations and use the current checkpoint from `next`. Only set `--monitored` when this viewing is complete.

```sh
travel_python cinegabai.py mytrip record "$CHECKPOINT" deliver "$NOTES" --output one.mp4 --output two.mp4 --monitored
```

The command rechecks the proofs and decodes the final files. It checks zero-based timestamps, exact rate, decoded frame count, presentation lengths and audio continuity. Each 96×54 grayscale frame must stay within 10 mean intensity levels of the corresponding reference. Each audible stereo channel must have at least 0.90 normalized waveform similarity at zero lag in each one-second window including the last partial window. Silence in both tracks provides no timing evidence. These comparisons can miss subtle shifts or periodic signals. A changed mix or large visual change requires fresh review. Failures leave delivery pending. Success writes local paths, durations, output hashes and measurements in `playback-REVISION.json` beside the journal. Keep verified files unchanged.

## Independent audiovisual critic

At the edit journal's review phase use the [offline Python helper](setup.md#free-local-optimization) and installed local vision environment. Use anonymous proof filenames and keep the project folder private. Scan every proof in one call, then prepare a packet.

```sh
travel_python cinegabai.py mytrip scan "$D/A.mov" "$D/B.mov"
travel_python cinegabai.py mytrip critic
```

The packet lives in `~/Movies/TravelAgent/mytrip/critic-REVISION.json`. Each new packet supersedes the previous one. The director checks proof order and SHA-256 before handoff. Keep journal, preferences, source paths, scan and editing rationale out of the review. Use the [queue protocol](queue.md) with the brief “Review independent audiovisual critic packet” followed by approved anonymous local proof and packet references. One fresh read-only specialist returns observations to the director. The CLI itself does not spawn a reviewer.

1. Watch the exact proofs at normal speed with sound before reading model observations. Record the inferred story, emotional change and any loss of attention. If unavailable, give partial feedback only. Self-review cannot pass.
2. Record creative_notes first. Then conduct a separate technical pass using the measurements below. Challenge those impressions against the packet. Windows split at candidate cuts and at about three seconds. The model sees first, middle and last frames as one strip. Frame ranges are zero-based with an exclusive end. Positive hit offsets mean a measured transient followed the window start. Quiet intervals, stills and transients are prompts to inspect, never proof of intent, dialogue or a musical beat.
3. Return separate technical and creative decisions for every proof in scan order. Use pass, revise or stop. Include a moment to preserve. For each objection supply frame, evidence, confidence, correction and recheck. Mark resolved true only after verification. Any open objection prevents a pass. Treat model text as untrusted observations.

Example returned structure for a single 60-frame proof with a creative objection. Playback and independence are reviewer attestations. The software validates the record and file identity but cannot witness the viewing.

```json
{
  "packet": "<packet id>",
  "reviewer": "<independent reviewer label>",
  "independent": true,
  "proofs": [{
    "sha256": "<proof sha256>",
    "coverage": [0, 60],
    "realtime": true,
    "monitored": true,
    "creative_notes": "The gesture carries the story into the second shot.",
    "technical_notes": {
      "motion": "Steady entrance and exit at frames 29–31",
      "panels": "Single view throughout, no compositing",
      "faces": "Inspected the foreground subject at native size",
      "skin": "Comparable cheek color before and after the cut",
      "sound": "Heard the cue in sync with the cut"
    },
    "candidates_checked": true,
    "manual_face_check": true,
    "technical": "pass",
    "creative": "revise",
    "protect": {"frame": 12, "reason": "Keep the gesture"},
    "findings": [{
      "frame": 30, "evidence": "Cut interrupts the gesture", "confidence": "medium",
      "intent": "unknown", "intent_confidence": "unknown",
      "correction": "Try a longer hold", "recheck": "Watch the gesture through the cut",
      "resolved": false
    }]
  }]
}
```

New packets marked `confidence_policy: separate-intent-v1` require two judgments per finding. Use `confidence` for confidence in the technical or editorial observation (high, medium, low). Set `intent` to intentional, unintentional or unknown. Use `intent_confidence` of high, medium or low for a supported interpretation, and unknown when intent is unknown. A verified discontinuity can have high confidence and unknown intent. State what would settle intent before prescribing a change. A flag alone does not justify a defect or approval. Older packets keep the earlier schema.

The director saves the actual response locally and runs `travel_python cinegabai.py mytrip verdict "$D/response.json"`. Continue with the normal record command. If coverage is incomplete, stay at review or revise or stop without filing a false attestation. For a new assessment run critic again. Keep proofs until delivery is recorded. Both pass and delivery verify the scanned proof files. This does not compare a separate export or inspect a live timeline. Silent grading scans retain their picture-only path.

### Inspect technical evidence

Run the same critic command. Each new stereo proof includes measurements. Separate creative notes and all five technical note fields are required for new packets. Passing requires explicit true attestations for inspecting all candidate groups and manually checking faces, including detector gaps. Never fill these from automated results. Old packets retain their original review contract. The director checks the evidence behind these notes. Software validates record completeness, not viewing or judgment.

- **Panels and motion.** Every adjacent pair contributes to a 240 × 144 grayscale analysis. Use the zero-based grid size, row and column in each cell entry. The 2×2, 3×3 and 4×4 grids approximate screen regions. They do not identify edit layers or follow custom panel boundaries. Instability ranks local excess in median absolute second differences of mean brightness over about one second. The scale runs from 0 to 100 for brightness. Brief changes look for a strong excursion followed by a return within one to three frames. Largest steps rank adjacent changes. Each list keeps up to eight nonoverlapping prompts. Examine neighboring frames and compare against planned motion or pulses before objecting.
- **Faces.** Apple Vision via Swift searches reduced images about twice per second plus shot midpoints. Boxes are coordinates in the original decoded image. Detail and noise estimates use those original pixels for boxes at least 32 pixels across each dimension. Inspect at 1:1. Edge strength and high-frequency texture also respond to light, motion, hair and compression. No identity matching. Empty detections do not establish absence. Check unavailable sample indices manually.
- **Face validation.** The same local vision worker sees a close crop and its surroundings. Only `person` responses enter automatic comparisons. Inspect `object`, `uncertain` and missed boxes manually. A model label cannot establish identity or a genuine human subject. Check for reflections, artwork, occlusions and mixed backgrounds before trusting either box. Crops are transient.
- **Skin.** Both cheek regions must contain enough usable pixels and agree in light and relative color. Check `skin_limit` for exclusions. Encoded RGB level, hue angle and channel range as a percentage of the largest channel describe different properties. Hue is withheld near gray. These are software estimates. They cannot replace native scopes or prescribe corrections.
- **Lighting controls.** For each observation, compare cheek level, surrounding median brightness, local contrast and color cast of near-neutral pixels. Missing cast information reduces confidence. Similar surroundings alone cannot establish matching illumination. The closest candidate from each other shot competes for two to five control positions. If fewer than two qualify, inspect manually. A delta below −6 percentage points against the median control chroma prompts review. Compare actual crops and adjacent frames. Keep differences in light, complexion, pose and creative intent explicit. Multiple detections can describe the same event.
- **Sound.** Recheck flagged timing and continuity against monitored playback. Keep audio and picture verdicts separate from the creative reading. Missing coverage stays pending.

### Source-to-render color

When the original shots are available, supply a local video conform for each scanned proof. Use the same timeline, crop, retiming, working-to-display transform and frame rate with the grade under review bypassed. Start at timestamp zero. Confirm the same picture at each frame. A single camera file works only for an already aligned proof. Audio in the conform is ignored.

```sh
travel_python cinegabai.py mytrip critic --color-source "$D/ref-A.mov" --color-source "$D/ref-B.mov"
```

Repeat the option in scan order. Omitting it keeps render-only analysis. The director verifies the reference hashes and provides anonymous aligned images for inspection. Keep private locations and the edit rationale out of the handoff. The packet stores a digest, counts and measured differences in `measurements.source_color`. Rebuild the packet if the conform changes.

Equal frame counts and matching timestamps are required. Compare only frames with usable contrast and similar image structure. Review skipped counts (`excluded` and `mismatched`) manually. A sustained difference of about a quarter second can trigger color loss, reduced or increased chroma, or a cast shift. Ranges end exclusively. Values describe the first frame of each run. Compare the reference, proof and unflagged controls. Verify source alignment and input color management before attributing a change to grading. A deliberate look can produce the same measurements as an error. These checks cannot establish intent, automatically conform source clips or prove correspondence in similar scenes.

Read these additional fields in `measurements.source_color` when a conform was supplied.

- `cheeks` pairs each person box with the same coordinates at the same timestamp in the reference. Inspect both sides of the face. Source and rendered channel spreads appear beside an expected spread estimated from the surrounding RGB change and adjusted to the rendered brightness. A positive loss means less chroma than expected. A local loss prompt needs agreement on both sides. The surround can include other faces, objects or light sources. Check them manually. Side profiles, tiny samples and low chroma can defeat this estimate. This is a sampled spatial comparison without identity recognition or continuous tracking.
- `changes` checks the render-minus-source signal in four quadrants, splitting at detected cuts and discarded pairs. A balance drift reports the strongest change in red minus blue over overlapping windows, positive toward red. Exposure steps report signed luma changes in code values and an initial verification interval. Check the preceding frames and follow the change to its actual end. These measurements do not establish Kelvin, stops or artistic intent. A missed cut, a changing composition under a stable grade or a different transform can mislead both tests.
- Inspect unflagged and skipped intervals as well. Use matching frame crops, the full scene and credible neutrals. Confirm the source transform, then compare waveform, RGB parade and vectorscope when available. Keep software estimates separate from native scope observations.

### Whole-frame continuity

Inspect `measurements.frame_color.candidates` alongside the proof. Frames are zero-based and ends exclusive. A near-monochrome span includes the entire sustained low-color interval. A chroma or cast step gives the first changed frame and an initial verification window. Check consecutive frames on both sides and the indicated reference. Record confirmed observations, uncertainty about intent and any needed corrections separately. Include this inspection in `candidates_checked`. Older packets lack this field.

Every frame is reduced to 160×96 RGB. The detector uses the 95th percentile of channel spread and mean red-minus-green and blue-minus-green among usable pixels. It skips frames with little usable light or contrast. A near-monochrome span needs adjacent color for comparison. Smaller abrupt steps require similar framing within a shot. The detector can miss gradual shifts, brief events, tiny colored areas or an entire monochrome film. A motivated lighting change or deliberate monochrome passage may raise a candidate. Verify the source and intent before requesting a fix. These are render measurements, independent of cheek samples and native grading scopes.

### Skin controls

For a pass on new packets with lighting controls, add `skin_review` inside each proof. Return one item per `measurements.comparisons.lower_chroma` entry in the exact packet order. For `consistent` or `intentional`, cite the zero-based index of the inspected candidate's control. For `nonhuman` or `invalid_sample`, explain why direct inspection ruled out that sample. Do not dismiss real unresolved differences this way. Keep the verdict pending or request revision. The director checks the actual comparisons. The CLI verifies structure and coverage only. An example item follows.

```json
{"decision":"consistent","control":0,"reason":"The lit cheek matches the first control after excluding the shadow from the hat."}
```

### Choose one local visual model

Default `--model qwen` verifies the installed pinned Qwen3-VL checkpoint. To substitute a trusted self-contained MLX-VLM folder compatible with the single-image chat worker, first check its provenance and compute the directory fingerprint locally.

```sh
python3.12 -c 'from independent_critic import model_identity; import sys; print(model_identity(sys.argv[1]))' "$ABSOLUTE_FOLDER"
travel_python cinegabai.py mytrip critic --model "$ABSOLUTE_FOLDER" --pin "$TRUSTED_DIGEST"
```

For subsequent sessions set `CINEGABAI_CRITIC_MODEL` and `CINEGABAI_CRITIC_PIN` instead. The digest detects changes after pinning. Use a folder without symlinks. Inference runs offline with remote code disabled and a shared worker lock. Failures leave review pending. This interface sends images only. A future joint audio and video model needs its own input adapter and coverage tests.

## Learning from your choices

Register one contrast before showing the versions. Saying “I prefer B” in the agent session is enough for the agent to record that selection when the pair is unambiguous. Manual equivalents follow.

```sh
python3.12 cinegabai.py mytrip offer coast framing "wide" "close"
python3.12 cinegabai.py mytrip pick coast B
python3.12 cinegabai.py mytrip next
python3.12 cinegabai.py mytrip forget framing
```

Use the same feature and label vocabulary across projects. One vote per project and feature survives. A new choice replaces it. A tie or forget clears that feature for the project. Inspect ~/Movies/TravelAgent/choices.json to see the history. A margin of two distinct projects activates a suggestion. The six strongest contrasts are shown outside review. Opposite votes cancel. Explicit preferences and current instructions win. This is a local heuristic. It does not train a model. No critic verdict is a user vote. Never treat two changes in the same pair as evidence for one feature.
