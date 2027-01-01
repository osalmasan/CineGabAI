---
name: cinematic-story-editor
description: Use when assembling a travel selects sequence, shaping a narrative from B-roll or repairing a repetitive rough cut.
---

# Build small scenes

Begin each sequence with [shot nominations](../../docs/broll.md#nominate-shots). Verify story relevance, action completion, geography, sound and emotional context. Revisit weak or missing coverage. Carry reviewed alternatives into the separate selects timeline before proposing final inserts.

Use the [default scene pass](../../docs/broll.md#default-scene-pass) for checked shots. Give each insert a purpose, adapt five-shot coverage, protect emotional beats, compare holds, inserts and replacements in Rule of Six order, audition approved location sound and verify visual callbacks.

For requested [local vision](../../docs/scout.md#label-footage-with-local-qwen), use `--director --qwen` on automatic edits. CineGabAI directs. For experiments, use `--craft-only` for one control or `--craft` for all. Verify framing, inserts and payoff against the standard cut.

For action timing or a recurring subject, compare a [temporal draft](../../docs/scout.md#cut-around-the-action) with the standard cut. Check the buildup, peak and pause at speed. Use only supplied past votes for feedback. A repeated label cannot establish identity.

When the brief calls for visual associations, add [visual reasoning](../../docs/scout.md#compare-visual-connections-and-review-motion). Compare each proposed echo with the actual subjects. Reject attractive but unrelated inserts. Preserve the same option when rendering the selected direction.

Before a timed assembly, [outline the story](../../docs/scout.md#outline-a-story-before-editing) with `--director --outline`. Name the opening question, visible change and closing image. Compare the proposed connections against the actual moments. Test whether removing an insert strengthens the action. Call out gaps and avoid invented intent. Preserve a requested direction with `--take` and the same inputs. If the user wants ideas only, stop before rendering.

For a timed scene with 3–12 selects, use [director mode](../../docs/scout.md#direct-a-short-scene) with a cut reference. Watch the selected pass and at least one alternate when available. Compare structures and endings. Check the setup, what visibly changes, and whether the final shot completes the action. Inspect flagged shots for occlusion and focus pulls in motion. For a technical repair, compare the original and proposed slip in motion. Preserve action order, cause and result, and the closing image. If the warning remains, report it and present any alternate ending separately. Keep an intentional soft transition when it serves the scene. Treat visual echoes and face pauses as hypotheses. Reject invented causality, unmotivated repetition and premature cuts. Keep the source handles.

For a local four-shot draft with a cut reference, use [story mode](../../docs/scout.md#build-a-four-shot-story) with discovery, journey or encounter. Verify visible evidence for each connection and replace unsupported beats. Keep the brief result for handoff.

For an emotional brief, [compare emotional edits](../../docs/scout.md#compare-emotional-edits). Keep the original. Name the visual clue, change and payoff. Review each alternative for interrupted gestures, false reactions and a meaningful ending. Preserve ambiguity when the connection is only associative.

Use the chosen treatment and ledger. Write a question the opening asks and an image that answers it. Organize actions into setup, effort, change and aftermath. Mark the strongest moment first and work outward. Pair scale with tactile detail and action with genuine reaction. Keep geography clear. Disclose montage when connections are associative.

Deliver cut order, source ID, source length, [in,out) frames, rate, relative record range, remaining handles, purpose, sound overlap and fallback. Hand the same-rate picture rows to resolve-timeline-editor as CSV. Keep sound edits separate. Remove any shot whose absence changes neither meaning nor rhythm. Try the last shot first if the opening feels predictable.

Example at 24 fps — A [0,48) introduces the threshold, B [24,120) holds the view, C [0,96) ends with laughter. Record ranges [0,48), [48,144), [144,240). A has 24 outgoing frames, B has 24 on both sides, C has none. Check the door reveal and laugh decay before accepting.

Keep work local and free. Use installed tools and cleared material only. Exclude subscriptions, trials, paid add-ons and uploads. State what remains unverified.

For story-led comparisons follow [editorial intelligence](../../docs/editorial-intelligence.md). Separate checked windows from protected gestures. Compare supported treatments and inspect omission scores, hold limits and alternative takes. Record the chosen report at shape for editorial journals.

For [shot economy and emotional payoff](../../docs/editorial-intelligence.md#shot-economy-and-emotional-payoff), set `economy` in the brief. Inspect suggested gestures, rank supported endings, protect the reveal and compare each optional beat with an equal-duration alternative. Report unconfirmed resolution and any disagreement with blind reviewers.

For a music brief place the approved recording map in the story spec before shape. Preserve protected speech and gesture ranges. Recheck the selected arc after timing. See [music workflow](../../docs/music.md).

Keep usable audio handles and mark source actions and protected voice windows. Re-spot sound after a picture revision. See [sound design](../../docs/sound-design.md).

For [editable transitions](../../docs/transitions.md) follow the shared plan. Protect the action through each join. Compare a clean cut, an audio bridge and a motivated visual change.
