# Color Pipeline Controller

Use the controller for standalone grading and the finish phase of an edit. It records observations and decisions outside Git. It never opens an editor, measures native scopes, approves a live operation or changes a grade. A plan-only journal stops before finishing.

## Resume before grading

Run `./cinegabai coast color status` using your actual slug. A new standalone grade uses a fresh slug without an existing film journal. An edit uses its current journal at finish. Read the returned revision and version before every change. For example, `standalone:0` means a new standalone grade and `0:0` means a new grade in revision zero. Every successful write increments version. A stale writer must reload and reconcile. Keep inputs and reports in a private project directory.

```sh
./cinegabai coast color status
./cinegabai coast color init inventory.json --at standalone:0
./cinegabai coast color record camera.json --at standalone:1
```

Inventory contains the complete locked picture in edit order. Use unique shot occurrence IDs, inclusive frame counts, a shared transform key in camera, and one anchor within each lighting group. Each appearance of a returning location belongs to the appropriate group. Include a skin field even when faces are absent.

```json
{"timeline":"cut-v1","operator":"colorist","clips":[
  {"id":"A","frames":72,"camera":"main-log","group":"pier","anchor":"A","skin":true},
  {"id":"B","frames":48,"camera":"phone","group":"pier","anchor":"A","skin":false}
]}
```

A camera record might read as follows. Substitute verified values throughout.

```json
{"clip":"A","stage":"camera","actor":"colorist","profile":"S-Log3 / S-Gamut3.Cine","transform":"verified camera input to DWG Intermediate, SDR output","verdict":"pass","note":"Original metadata and input assignment agree"}
```

Use the dashboard's next clip and stage. Each row has its verified stages, corrections and blockers. The film's `next` packet includes a compact summary. All records require clip, stage, actor, verdict and a meaningful note. Use the inventory operator until independent QC. Use verdict `hold` with a reason when evidence is missing or unsafe. A hold keeps the same stage open. Submit a fresh pass for that stage once resolved.

## Checks in order

| Stage | Evidence required for a pass |
|---|---|
| camera | Source profile and transform path. Investigate conflicts first. |
| cst | Verify normalization and absence of duplicate transforms. Record correction. |
| baseline | Record scopes on the normalized picture before changes. |
| rough | Record correction and scopes after initial exposure. |
| balance | Record correction and scopes. Validate white balance against a credible neutral. |
| exposure | Record correction and scopes. Recheck black floor, highlight detail, subject level and neutrals. |
| skin | Record correction and scopes. Inspect faces, window tracking and spill where applicable. Explain no-face cases. |
| match | After all skin checks, match each anchor first. Supply anchor, report and scopes. |
| technical | Set balance_verified, exposure_verified, subject_verified and match_verified to true only after verification. All shots must pass before styling. |
| look | Name the creative intent and strength in the note. Record correction, including a deliberately preserved clean image. |
| post | After all look decisions, compare the look with the matched control. Supply report and scopes. |
| qc | Once all post checks pass, a separate reviewer supplies actor, note, motion, detail and continuity. All three checks must be true. |

**Correction** is `adjusted` or `preserved`. Explain what changed or why the existing result was retained. Preserve motivated lighting. For sample structure only, an exposure record could look like this.

```json
{"clip":"A","stage":"exposure","actor":"colorist","verdict":"pass","note":"Sky detail retained, face separates from background","correction":"adjusted","source":"render","frame":12,"waveform":[5,49,93],"black":0.002,"clipped":0.001,"neutral":"gray card beside subject","rgb":[48,49,48],"skin":[124,0.12]}
```

Use clip-relative frame numbers from zero. Record low, median and high waveform readings on a 0–100 SDR scale, RGB patch levels on that scale and black and clipped fractions from 0–1. For decoded proofs use the analyzer's P01/P50/P99. Skin uses hue in degrees from positive Cb, normalized to 0–360, and chroma radius from 0–1. Only mark source `native` for observed native scope readings. Render estimates use `render`. Never invent missing measurements.

A low reading above 10 or an endpoint fraction above 0.01 requires a specific tonal_review explanation. These are review triggers. Preserve intentional haze, deep silhouettes and specular highlights when supported by the image. If no reliable neutral exists, omit rgb, set wb to `hold`, provide neutral_exception and preserve global balance. An unresolved batch neutral hold still blocks approval. Return to the [scope workflow](../skills/resolve-colorist/references/grade.md) for patch selection and technical decisions.

## Batch reports

Follow the [camera and scope workflow](../skills/resolve-colorist/references/pipeline.md) to prepare aligned video-range Rec.709 proofs and marks. Use the exact IDs, frame counts and scene names from the inventory. Mark confirmed neutrals on multiple frames and identify exposure references, skin and lighting anchors. Use a fresh report path per version. With the media environment active, run from the checkout.

```sh
pipeline=skills/resolve-colorist/scripts/pipeline.py
python "$pipeline" check --batch match corrected.mov matched.mov marks.json > match.json
python "$pipeline" check --batch look matched.mov styled.mov marks.json > post.json
```

Record each stage separately. For a rendered match or post, provide source, frame, neutral description and report filename. Choose a frame with the required neutral and skin patches. The controller imports numeric measurements from the report. A native reading remains separate and requires the full numeric fields. Both routes require passing batch reports. Do not relabel an estimate. Regenerate older look reports to include the video hash.

```json
{"clip":"A","stage":"match","actor":"colorist","verdict":"pass","anchor":"A","source":"render","frame":12,"neutral":"gray card","report":"match.json","note":"Checked against the returning pier shot"}
```

## Review, recovery and final playback

Give a separate reviewer the local proof and neutral shot IDs. Use the [shared review slots](queue.md) when available. Record their actual evidence. If no independent reviewer is available, keep QC on hold. The controller checks distinct actor labels and attestations. It cannot authenticate a person's identity, observe playback or detect unreported editor changes.

If a correction changes, run `./cinegabai coast color reset reset.json --at REVISION:VERSION` with a record such as `{"clip":"A","stage":"balance","note":"Replaced invalid neutral"}`. This clears that stage onward and withdraws sequence approval. Resetting a lighting anchor through match also reopens dependent matches. For a shared camera or CST change include `"shared":true`. Reset all other affected shots for a shared creative change. A changed report blocks further recording until affected shots are reset. Keep old evidence files intact. Use a new edit revision or standalone slug for changed inventory.

For final signoff run `./cinegabai coast color sequence playback.json --at REVISION:VERSION`. Supply the actual full proof used for the post-look report, ordered IDs, total frames and every zero-based cut boundary. Check returning lighting groups, full motion and saved/reloaded output. For the sample inventory the shape is

```json
{"actor":"independent-reviewer","verdict":"pass","order":["A","B"],"frames":120,"cuts":[72],"proof":"styled.mov","playback":true,"returns":true,"reload":true,"note":"Inspected the cut at frame 72 and checked the reopened grade"}
```

Only ready grades may leave finish. Review approval and delivery recheck the saved reports and playback proof. Keep them through delivery. A revised edit starts fresh grading evidence. The [main journal](../travel_agent.py) still requires its separate audiovisual review. After an interruption, check status again. A crash during an external operation requires inspecting that operation before retrying.
