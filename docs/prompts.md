# Prompting CineGabAI

Use one thread per film. The agent leaves its identity off your footage and exports. Open the CineGabAI checkout in Codex and address CineGabAI by name. For individual tasks, the existing specialist commands still work. Outside this repo use `$cinematic-travel-director` for the director skill. Replace bracketed text. Paste one phase at a time so you can choose the idea before authorizing edits. For a new thread, include the approved brief, exact project and timeline version, source paths and unresolved notes.

A useful brief names **what should change for the viewer**, the evidence to look for and what the editor may change. “Make it cinematic” leaves every decision open. “Keep us in the crowded market until the first quiet wide shot, then let the sea take over the sound” gives the editor a story to test.

## Try a music-led memory

> CineGabAI, review [footage folder] and [cleared local track] for a 45-second film. I want the feeling of remembering a summer years later. Find one sound that takes us back. Pitch three openings from the footage, each with a source timecode and a different relationship to the beat. Tell me which shot deserves to run past the downbeat. Plan only.

## Resume a film

> CineGabAI, resume island01. Summarize the last verified edit and the next decision. Keep Resolve read-only until I authorize changes.

## 1. Discover the story

> CineGabAI, use [absolute footage folder or exact Resolve bin] for a [45-second, 16:9] film about [arriving somewhere unfamiliar and feeling at home]. Preserve [the spontaneous laugh]. Check source frame rates and sound. Pitch three distinct stories with different first shots, turning points and endings. Cite clip names and source timecodes, flag unsampled gaps and recommend one. Analysis only. Use free local tools, no uploads or paid assets.

For a large drive, add this line.

> Limit discovery to [folder or bin]. Reuse verified previews. Sample broadly, then inspect promising and ambiguous moments at full speed with sound. Report coverage and exceptions in a compact table. Save detailed notes in [private work folder]. Expand the search if it could change the creative choice.

## 2. Choose one music path

### Cut to a song you have

> $music-supervisor Use my cleared recording [absolute audio file] for concept [B]. Listen for tempo changes, check downbeats by ear and label measured versus estimated BPM. Map the vocal entry, lift, break and return with source times and timeline frames. Suggest two possible excerpts. Keep the first vocal intelligible, hold one shot through a phrase change and leave space for [a ferry horn]. Give me a cue sheet before editing. Preserve the recording and flag any rights I still need to confirm.

Supply the audio file for a specific recording. A title alone communicates taste. Do not fetch music. If the actual arrangement has no obvious drop, use a change in texture, voice or silence.

### Write an original cue

> $cinematic-composer Use [locked proof, exact fps and frame count]. Write an original melodic house cue with acoustic textures. Introduce a short theme over the departure, pull back under [speech time range], then bring it back in a new register on [reveal frame]. Give me separate theme, harmony, bass and rhythm stems, a stereo preview and a cue map. Use the local offline renderer and free installed instruments. Check sync and leave room for the last sound to decay.

For a dreamier alternative, substitute this direction.

> Use hazy indie synth-pop with a buoyant bass line and soft, wide chords. Let the landscape drift across the pulse. Make the emotional peak a quiet human close-up. Keep the melody and arrangement original.

## 3. Authorize the build

> CineGabAI, build [B] using [approved song excerpt or score plan]. Create a separate Resolve project named [Trip - Proof 01] and a new [45-second, 1920×1080, 24 fps] timeline. Confirm the project and timing before writing. Preserve source files and existing projects. Use the approved cue sheet, cut on movement and let the strongest shot breathe. Compare one motivated transition with a clean cut. Export a review copy to [new private path]. Restore my original project and page. Report timeline, duration, recovery path and anything you could not verify. Free local tools only.

Choose fps after inspecting the footage. For a score written to picture, approve the picture lock first, then use the original cue prompt and add the stems to a new timeline version.

## 4. Refine one thing at a time

Use real timecodes from your proof. These examples show how to protect decisions you like.

> $cinematic-sound-designer In a new version, keep picture locked. At 00:12 the music disappears. Bring the theme forward between phrases, protect speech, and make the footsteps at 00:19 audible on small speakers. Carry the sea under the cut without repeating an obvious loop. Compare at matched loudness, check mono and peaks, and give me a short before/after.

> $cinematic-look-director Compare clean SDR with warm dusk and cool coastal treatments on the same face, sky and shadow frames. Protect skin and highlight texture. Show matched stills and flag clipping. Propose only until grading access is verified.

> $cinematic-effects-director Test a subtle push on the reveal at 00:27 versus the clean hold in a duplicate timeline. Preserve sync. Inspect edges and motion during playback. Keep the clean version if the effect draws attention to itself.

## 5. Review, measure and deliver

> CineGabAI, I authorize a fresh independent reviewer for [two exports]. Randomize A/B labels, hide filenames and mix notes, and loudness-match listening copies. Compare picture muted, audio alone, then the full films. Score emotional payoff, originality, continuity, music audibility, speech and location detail from 1–5 with timecoded evidence. Record the verdict before revealing versions. If independent playback is unavailable, say so and label any self-review.

> Compare this run with [baseline report] on the same sources, deliverables and review scope. Record token counters before and after discovery, planning, build and review. Separate cached and uncached input, output and reviewer usage. Mark missing counters unknown. Report any missed shots, audio defects or weaker creative options alongside savings.

> $delivery-supervisor Export only [approved project and timeline version] to [unused destination] for [platform, dimensions, fps, audio spec]. Check the rendered file for duration, opening and closing frames, sync, audible music and effects, clipping and offline media. Note what you watched and heard, remaining risks and how to reopen the approved edit. Keep all versions local.

Return to [setup and verification](../README.md) or see the [role handoffs](../skills/cinematic-travel-director/SKILL.md).

## Study an editing reference

> CineGabAI, use [Reference Scout](scout.md) on these links. Check the cue in each player, distinguish metadata from what you saw, and propose three ideas using the clips in my selects folder. Do not edit the project.

> CineGabAI, save this Reel as a private reference. Tell me what you can actually see. Use my authorized local copy to check the transition around six seconds. Compare the closest match and three diverse wide pairs from my selects. Show the timing and explain when a clean cut works better. Leave Resolve untouched.

[Reference commands and evidence limits](../skills/cinematic-travel-director/scripts/reference.md)

## Cinematic lettering

> Use [Typography Director](typography.md) on my local references. Inspect letter spacing and the order that the lines appear. Show three original layouts over the same scene. Use only installed, cleared faces and name substitutions. Stop before editing.
