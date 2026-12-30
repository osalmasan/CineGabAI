# Library-first SFX benchmark

Three locked edits were compared with the previous winning mixes in a separate DaVinci Resolve Studio 21.2.1 project. Existing software and local media were used with no additional purchase. Resolve Free automation was not tested. No recordings, stems, models or library manifests are included here.

| Treatment | Frames at 30 fps | LUFS-I original → render | Render dBTP | Render LRA | Full → brief tokens |
|---|---:|---:|---:|---:|---:|
| Closer | 1,030 | −20.85 → −20.84 | −2.68 | 4.9 | 1,968 → 221 |
| Heat | 1,057 | −19.36 → −19.34 | −1.85 | 3.1 | 1,961 → 228 |
| Afterlight | 1,079 | −19.76 → −19.75 | −3.30 | 5.9 | 1,968 → 214 |

All three 1080 portrait or landscape ProRes proofs had exactly the expected frame and 48 kHz sample counts. The original mix was on A1, the registered effects library on A2 and gap fills on A3. Subtracting the clean decode from each PCM render gave at least 0.99999 correlation with the planned additive stems. Protected intervals were silent on both added stems. These checks verify delivery and levels. They cannot establish listener preference.

## Creative review

The added layer used nine distinct files for nine cues, four from the registered pack, four from travel recordings and one generated air accent. No exact repeats. The initial accents were often masked. A second pass raised selected transients and moved the pulse away from speech. A final pass backed off the pulse and vinyl texture.

- **Closer** used a field texture, a ground contact and a low pulse before the touch. The pulse was subtle on a mono preview. Preserve the natural interaction.
- **Heat** joined motor noise to clock ticks and a transition click. This had the clearest rhythmic change in the level-matched comparison.
- **Afterlight** used vinyl texture, street air and a small night reveal accent. The change was subtle enough to keep the original as an option.

This was a self-review of paired cue excerpts, with no independent listening panel. Earshot compared loudness-matched event windows against one broad prompt per treatment. Two Heat windows shifted toward the prompt, seven windows were inconclusive. No general quality gain is inferred.

## Token scope

The test indexed 11 private pack effects and 11 fallback candidates. For each of nine final queries, serialize the eligible shortlist pool as compact JSON rows with file, tags, source, license and Real SFX features. Compare with the top three file, id and z records from the same query. Exclude prior selections within a treatment. Count with o200k_base. Total 5,897 → 663 tokens, down 88.8%. This measures metadata passed to the agent, excluding model setup, private processing, prompts, conversation and render costs. Caching reused the rankings locally. The [workflow](library-sfx.md) explains how to measure with your own material.
