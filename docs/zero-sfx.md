# Sound design with no personal library

> Use zero-library mode. Find clean detail in my camera audio. Keep voices and music clear. Give the market one rhythmic accent and leave the last wide shot quiet. Stay offline and let me hear the additions separately.

This workflow ignores all registered packs, even if one is connected. Use a fresh private folder outside Git for each film. The normal CineGabAI offline analysis environment and FFmpeg are sufficient. The optional [Earshot setup](library-sfx.md) adds perceptual review. No provider account, subscription or download is required for local work.

## Start offline

Run from the checkout. Change the example film path and use your actual clip. Use a locked constant-frame-rate excerpt with audio up to 120 seconds.

```sh
film="$HOME/Movies/MyFilm"
cache="$film/zero"
./cinegabai sound zero "$cache" kit
./cinegabai sound zero "$cache" extract "$film/camera.mov"
```

Extraction scores 750 ms windows from the first two minutes, rejecting near-silence and clipped peaks. It returns up to three spaced candidates with start times. Listen to each ID.wav. Reject speech, music, wind damage and misleading actions. This is a signal screen, not rights clearance. For an approved sound, substitute its ID and the intended role.

```sh
./cinegabai sound zero "$cache" accept ID rain
```

## Optional online searches

Only discover and fetch contact providers. Use generic terms. No footage, library metadata or credentials are transmitted. Discovery uses [Openverse](https://api.openverse.org/v1/) for Freesound previews and [MediaWiki imageinfo](https://www.mediawiki.org/wiki/API:Imageinfo) for Commons. Shortlists include up to three entries with creator and recognized CC0 or CC BY metadata. Review the source page, author, terms and actual subject before choosing a number. Skip music, speech and unclear rights. Results can be mislabeled or unavailable. If the search service is busy, stay local or try later.

```sh
./cinegabai sound zero "$cache" discover freesound "clock ticking"
./cinegabai sound zero "$cache" discover commons footsteps
# Only after checking the first result is a suitable effect
./cinegabai sound zero "$cache" fetch commons footsteps 1 --confirmed-sfx
```

Fetch saves up to eight seconds of decoded audio from a file up to 12 MiB. Audition before using accept. Searches and fetched excerpts are cached per folder. Use a fresh folder to refresh listings and verify the rights again before release. Check credits.txt for required attribution and retain ledger.json privately. Never publish cache contents.

## Plan a cut

Write cues.json beside your film. Adjust frame count, frame rate, zero-based peak frames and half-open protected intervals. The following example is ten seconds at 30 fps.

```json
{"fps":"30/1","frames":300,"protect":[[0,45],[190,220]],
 "cues":[{"frame":72,"intent":"rain","seconds":0.65,"db":-26},
         {"frame":176,"intent":"whoosh","seconds":0.7,"db":-23}]}
```

```sh
./cinegabai sound zero "$cache" plan "$film/cues.json" --save "$film/draft.json"
# Audition the selected WAVs, edit levels and remove unwanted cues first
./cinegabai sound zero "$cache" mix "$film/draft.json" "$film/cut.mp4" "$film/proof"
```

Use a new draft and output folder on every revision. Each cue checks approved camera recordings first, then accepted free effects. Gaps use locally synthesized variations of pulse, click, wood, step, whoosh, rise, air, rain, crackle, wash, rustle or impact. Motor and traffic require recordings. Unsupported intents stay silent. A supported HyperFrames origin such as whip or album can supply a default intent. Ordinary picture cuts stay quiet. Changed selections require a fresh plan.

Keep the original on A1, Recordings.wav on A2 and Design.wav on A3. Mix.wav is the combined preview. Check protected intervals, meter the render and audition against Clean.wav. If Earshot is installed, run `./cinegabai sound review "$film/proof" "soft wind and rain"` once for level-matched comparisons. Keep the simpler version on a tie.

## Three-treatment verification

We compared nine cue windows against the original travel mixes. No registered library was accessed. All masters were re-created offline from the reviewed cache with identical PCM output. Each 30 fps Resolve Studio proof had the exact expected frame and sample counts. The added tracks had zero signal during protected intervals. Correlation of the rendered difference with the planned stems was at least 0.99999. Free-edition Resolve automation was not tested.

| Cut | Frames | LUFS-I before → render | Render dBTP | Full → compact tokens |
|---|---:|---:|---:|---:|
| Closer | 1,030 | −20.85 → −20.84 | −2.68 | 401 → 78 |
| Heat | 1,057 | −19.36 → −19.32 | −1.85 | 365 → 77 |
| Afterlight | 1,079 | −19.76 → −19.75 | −3.30 | 291 → 82 |

Three camera extracts, two online recordings and four synthesized sounds produced nine distinct cues. The paired self-review found the clock accent in Heat the clearest change. Closer used rain, gravel and a pulse. Afterlight used crackle, street air and a soft rising texture. Earshot favored the revised rhythmic prompt in one Heat window. Eight results were inconclusive. This measures prompt fit, not a blind listening panel or a claim of superior quality.

Counted with o200k_base on the same nine selections serialized as compact JSON. Full cached records used 1,057 tokens and plan responses used 237, down 77.6%. This excludes setup, searches, chat and rendering. The earlier library-first benchmark counted candidate lists and is not directly comparable.

Private audition sources included [Footstep on Gravel by Gravity Sound](https://commons.wikimedia.org/wiki/File:Footstep_on_Gravel_(Gravity_Sound).mp3) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) and [Clock ticking by olver](https://freesound.org/people/olver/sounds/130388/) under [CC0](https://creativecommons.org/publicdomain/zero/1.0/). Excerpts were trimmed, faded and mixed. No media is bundled.
