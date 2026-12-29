# Balance before styling

Read the installed resolve-post-production color, exposure and API guidance. Log source, data levels, gamma, primaries, decoded white balance, working and display space, output transform and reference timecodes. Preserve existing project settings. Exactly one verified normalization and one display rendering path. Never stack an input LUT over managed conversion.

| Material | Check before matching |
|---|---|
| BRAW or camera RAW | Inspect actual decode metadata, per-clip versus project scope, ISO and white balance. Confirm decoded gamut and transfer. |
| Sony S-Log3 | Confirm S-Gamut3.Cine versus S-Gamut3 in camera metadata or production notes. |
| Apple Log, DJI D-Log or D-Log M, Blackmagic Film | Confirm model, profile, generation and documented matching gamut. Different names are separate profiles. Use a verified vendor or Resolve transform. |
| Phone HDR or mixed SDR | Identify HLG, PQ, Dolby Vision or SDR. Resolve tone mapping and data levels first. Preserve an HDR master separately. |
| Unknown | Hold camera matching and gather metadata. A filename, JPEG or flat contrast cannot establish encoding. |

These looks operate on bounded SDR Rec.709 gamma 2.4 code values. Use a verified display-referred grading stage or a separate normalized SDR proof. In RCM or ACES a standard correction node can be upstream of the output transform. Avoid a second transform and never silently change the project pipeline.

## Local shot-match assistance

Select a reference under the same light and at least three corresponding diffuse gray regions over multiple levels. Read normalized RGB in the same pipeline using scopes or reliable full-quality exports. Preserve patch order. Exclude speculars, compressed blacks, colored reflections and moving shadows.

```json
{"space":"rec709-g24","reference":[[0.2,0.2,0.2],[0.4,0.4,0.4],[0.6,0.6,0.6]],"sample":[[0.19,0.20,0.21],[0.38,0.40,0.42],[0.57,0.60,0.63]]}
```

Run `python3 scripts/looks.py match pairs.json`. Add `--preview /new/Match.dctl` for a local correction candidate. Median channel ratios approximate a cast in code space. They are neither camera RAW settings nor a light measurement. A hold means avoid global correction. Check unrelated skin, shadows and bright areas for clipping or overcorrection. Boosted channels ease into a shoulder above 0.98. Verify all channels stay within 0–1 before styling. Check bright neutrals and gradients through both stages. Keep natural changes in time of day. Record patch error before and after on held-out regions. Never transfer an entire grade.
