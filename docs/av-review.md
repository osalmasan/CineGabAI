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

Use the [offline Python helper](setup.md#free-local-optimization) and the existing local Qwen installation. Keep the journal, previous verdicts, filenames that disclose the treatment, brief and director notes private. Give each fresh reviewer only anonymous media in their assigned order. The CLI records assignments. The director handles [reviewer reservations](queue.md).

### Lock first impressions

Scan the stereo files once. For a locked editorial grade use its single approved proof. Use separate auditions for other options. One reviewer is enough for routine review. Add distinct aliases after reader1 for a panel.

```sh
travel_python cinegabai.py mytrip scan "$D/A.mov"
travel_python cinegabai.py mytrip screen reader1 > "$D/assignment.json"
```

Each assignment rotates the order of proof hashes. Give the reviewer their own order only. Collect one notes object per hash in viewing order. Replace all sample values. Each frame is zero-based. If no turn, payoff or lull is apparent, explain why with an example. Consider emotion, progression, composition, musicality, immersion, continuity, color and originality.

```json
{
  "batch":"<assignment id>",
  "reviewer":"reader1",
  "order":["<proof sha256>"],
  "modes":["sheets"],
  "notes":[{
    "story":{"frame":3,"note":"The map makes the travelers' uncertainty clear."},
    "turn":{"frame":15,"note":"The exchanged smile relaxes the waiting group."},
    "payoff":{"frame":52,"note":"They finally share the same view."},
    "strongest":{"frame":30,"note":"The doorway draws my eye to the child."},
    "attention":{"frame":40,"note":"The second wide repeats the empty space."}
  }]
}
```

Modes are sheets, frames, silent, listening and synchronized. Report only what actually happened across all assigned proofs. Use synchronized only for complete normal-speed viewing with monitored audio. Other modes produce partial evidence and cannot authorize delivery. The director records each reading exactly once. First readings cannot be edited in place. For a fresh screening create a new assignment. Retain the prior records.

```sh
travel_python cinegabai.py mytrip reading "$D/reader1.json"
# Repeat for every assigned reviewer before diagnostics.
travel_python cinegabai.py mytrip critic
```

### Inspect after locking

The second stage requires all readings. Supply the new anonymous critic packet and the relevant JPEG sheets from `focus/PACKET_ID/PROOF_HASH/` under the private journal. Keep other reviewers' answers hidden. Inspect the actual proof before relying on Qwen text. The model describes three frames per window and does not hear the soundtrack. Focus sheets cover additional consecutive samples. A generated sheet does not prove anyone saw it.

After locking blind readings, check the following evidence.

- For each skin question, inspect the original frame and its neighbors. Body or hand evidence can locate exposed skin. For cross-shot comparisons require exposed cheeks and two lighting-matched reference shots. For aligned source checks compare the same box at the same time. Keep missing coverage explicit, including unresolved grade checks. Detector availability depends on the host.
- For `speech` questions, listen to the isolated voice and the same interval in the mix, then report which words are clear and whether they matter. See [speech checks](sound-design.md#speech-competition). The alert measures competing energy and cannot establish comprehension.
- For verified stereo role stems, audibility checks 200 ms windows above −60 dBFS RMS. A masking prompt needs at least 60% of target energy in bands where competing energy is at least 10 dB stronger for two consecutive windows. A mono loss over 9 dB also prompts listening. Review each entry in the role’s `incidents` list. Each has an inclusive start, exclusive end and a peak frame. Mask severity is the fraction of energy in competing bands. Mono severity is loss in dB. The older summary fields remain available. Silent roles have no audibility result. Check missing cues against the cue ledger. Rescan older proofs to generate these diagnostics.
- Compare anonymous, level-matched excerpts before revealing the role names. Then solo the stem and compare the mix in stereo and mono. Record what the listener heard separately from technical integrity. Qwen receives images only. Neither the spectral estimate nor model output approves a mix.

For each passing proof return a checks object keyed by every diagnostics.questions ID with a specific observation. Compare opening and payoff, gestures, phrase timing, sound layers, transition purpose, lighting returns and an unflagged interval. Keep technical_notes.color for editorial grades. Compare creative intent only after the independent interpretation is saved. Submit verdict proofs in scan order. Reviewer names must match their assignment.

1. Watch the exact proofs at normal speed with sound before reading model observations. Record the inferred story, emotional change and any loss of attention. If unavailable, give partial feedback only. Self-review cannot pass.
2. Record creative_notes first. Then conduct a separate technical pass using the measurements below. Challenge those impressions against the packet. Windows split at candidate cuts and at about three seconds. Qwen sees first, middle and last frames separately. A scene candidate requires agreement on two distinct frames. Unsupported replies become uncertain. Person positions are frame-specific hypotheses. Check them against the full image and body detections. Sampled luma differences measure picture change and cannot identify the moving subject. Frame ranges are zero-based with an exclusive end. Positive hit offsets mean a measured transient followed the window start. Quiet intervals, stills and transients are prompts to inspect, never proof of intent, dialogue or a musical beat.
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
      "frame": 30, "end": 32, "skill": "rhythm-editor", "severity": "major",
      "evidence": "Cut interrupts the gesture", "confidence": "medium",
      "intent": "unknown", "intent_confidence": "unknown",
      "correction": "Try a longer hold", "recheck": "Watch the gesture through the cut",
      "resolved": false
    }]
  }]
}
```

New packets marked `confidence_policy: separate-intent-v1` require two judgments per finding. Use `confidence` for confidence in the technical or editorial observation (high, medium, low). Set `intent` to intentional, unintentional or unknown. Use `intent_confidence` of high, medium or low for a supported interpretation, and unknown when intent is unknown. A verified discontinuity can have high confidence and unknown intent. State what would settle intent before prescribing a change. A flag alone does not justify a defect or approval. Older packets keep the earlier schema.

The director saves the actual response locally and runs `travel_python cinegabai.py mytrip verdict "$D/response.json"`. Continue with the normal record command. If coverage is incomplete, stay at review or revise or stop without filing a false attestation. For a new assessment run critic again. Keep proofs until delivery is recorded. Both pass and delivery verify the scanned proof files. This does not compare a separate export or inspect a live timeline. Silent grading scans retain their picture-only path.

### Resolve objections and disagreements

Each finding needs an exclusive end frame, skill, severity (minor, major or blocking), observed evidence, confidence, intent, correction and proposed recheck. An already resolved observation also needs the actual result. For a panel, submit one verdict per reviewer per packet. Optional ranking is an ordered list of tiers of proof hashes. Put tied options in the same tier. First-choice credit splits equally on ties. Preferences cannot overrule a hold.

The director keeps review-history.json private. Run next after revising to see open objections and their current source positions. A new packet never clears them. Keep the original source IDs stable. After the next independent reading, supply unresolved issues for verification. Include a top-level rechecks object keyed by every open ID in each passing verdict. Each entry needs the current sha256, frame, result, preserved observation and decision. Use fixed for a changed proof or adjudicated for an explained disagreement from a different reviewer with a reason. If a source frame was trimmed or removed, include removal explaining the replacement and inspect its landing. Never claim a fixed proof for a mere preference change. Use a fresh panel when adjudication needs another reviewer.

An older approved record can still be read. For new verdicts start at screen. Before upgrading, bring any outstanding pre-panel objections into the new review manually. File checks validate submissions and cannot authenticate personal independence or witness actual playback.

### Inspect technical evidence

Run the same critic command. Each new stereo proof includes measurements. Separate creative notes and all five technical note fields are required for new packets. Passing requires explicit true attestations for inspecting all candidate groups and manually checking faces, including detector gaps. Never fill these from automated results. Old packets retain their original review contract. The director checks the evidence behind these notes. Software validates record completeness, not viewing or judgment.

- **Hold exits.** A sudden change immediately after at least half a second of near-still frames can be a resume. The scan separates it from cut candidates when both frames have texture, their correlation reaches 0.75 and at least 40% of pixels differ by less than 12 levels. Inspect the resume question for jumps and edits with similar backgrounds.
- **Aligned cheeks.** Compare both cheek patches after correcting for the surrounding grade. Where a broad patch could dilute a small change, boxes at least 64 pixels across also permit a paired inner check above local noise. Inspect each flagged frame. When the proof hides a candidate, the critic checks both original cheek areas at the same coordinates for usable color, texture and preserved luminance structure, then screens the original crop with the configured local model. A `source_assisted` alert keeps `cheeks_visible` false on the proof. Verify both frames, including obstructions, at full size before deciding. A color change in an obscured or ambiguous region can trigger a separate manual region check. Keep it out of verified cheek measurements. A cross-shot warning with a measured, unflagged aligned match moves to `comparisons.source_checked` for reference. Unavailable matches retain the original review requirement. A clear local check cannot rule out global grade issues.
- **Panels and motion.** Every adjacent pair contributes to a 240 × 144 grayscale analysis. Use the zero-based grid size, row and column in each cell entry. The 2×2, 3×3 and 4×4 grids approximate screen regions. They do not identify edit layers or follow custom panel boundaries. Instability ranks local excess in median absolute second differences of mean brightness over about one second. The scale runs from 0 to 100 for brightness. Brief changes look for a strong excursion followed by a return within one to three frames. Largest steps rank adjacent changes. Each list keeps up to eight nonoverlapping prompts. Examine neighboring frames and compare against planned motion or pulses before objecting.
- **Faces.** Apple Vision via Swift searches reduced images about twice per second plus shot midpoints. Boxes are coordinates in the original decoded image. Detail and noise estimates use those original pixels for boxes at least 32 pixels across each dimension. Inspect at 1:1. Edge strength and high-frequency texture also respond to light, motion, hair and compression. No identity matching. Empty detections do not establish absence. Check unavailable sample indices manually.
- **Face validation.** The same local vision worker sees a close crop and its surroundings. A `COVERED` response preserves person evidence and excludes cheek measurement. Automatic skin checks require visible cheeks and at least 48 pixels on each box dimension. Verify both at full size. Inspect `object`, `uncertain` and missed boxes manually. A model label cannot establish identity or a genuine human subject. Check for reflections, artwork, occlusions and mixed backgrounds before trusting either box. Crops are transient.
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

## Personal creative profile

CineGabAI reads phase-specific guidance on start and resume. The agent interprets ordinary feedback and calls the local commands. There is no background listener or model training. A standalone profile query works without creating a film journal. Use the actual film slug for local overrides.

```sh
python3.12 cinegabai.py mytrip profile
python3.12 cinegabai.py mytrip feedback color density "Prefer rich color and natural faces" --kind preference
python3.12 cinegabai.py mytrip feedback rhythm pace "Hold longer on arrivals" --kind project
python3.12 cinegabai.py mytrip feedback workflow matte "Inspect window coverage after resizing" --kind lesson
python3.12 cinegabai.py mytrip unlearn rhythm pace
```

Domains are color, story, rhythm, transitions, typography, sound and workflow. The default kind is provisional. Repeating an inference cannot promote it. Use the same key to correct an entry. A preference replaces its provisional version. Project choices override shared settings on that film. Unlearn removes the named shared entries and the current project's override. The existing prefer and A/B stores remain separate.

For a native Rec.709 proof validated by density.py, use the offline environment from setup. The report folder must contain summary.json and hsv.json. The validator uses hsv as the candidate field even for a DWG look. Capture the trial first. Run approve-look only after explicit approval for future reuse.

```sh
travel_python cinegabai.py mytrip measure-look dusk "$D/Final-scope" "$D/Final.mov" "$D/marks.json"
python3.12 cinegabai.py mytrip approve-look dusk
python3.12 cinegabai.py mytrip unlearn look dusk
```

The reader checks proof and mark hashes, frame counts and shot IDs. It keeps the proof hash, shot count, mean waveform percentiles (1, 50, 99), mean relative change in upper chroma, usable skin vectors, flagged shot count and a 12-bin palette. Palette bins are 30° steps from positive Cb toward Cr, sampled every eight pixels in the active picture above 0.04 chroma. Metrics depend on subject and lighting. Retain source reports for detailed review. Changed measurements reset approval. Trials appear in profile inspection only.

To move to a new Mac, copy creative-profile.json and any existing choices.json and preferences.json from ~/Movies/TravelAgent into the same private directory. Keep these files outside the repository. The profile includes source slugs. Review those before sharing. Blind review packets omit profile guidance. Fresh sessions outside the CineGabAI workflow need to explicitly load it.
