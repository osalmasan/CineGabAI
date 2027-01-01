# Resolve edition awareness

CineGabAI separates the **host** running Resolve, the **target** for editable work and the **bridge** that can control the host. These settings are independent of the Essential, Full Cinematic and Custom installation profiles.

## Choose a project mode

```sh
./cinegabai harbor start "A weekend at the harbor" --edition portable
./cinegabai harbor edition
./cinegabai harbor edition --live
./cinegabai harbor edition --comp /private/shot.comp
```

Use start only for a new journal. Use `./cinegabai harbor edition free`, `studio`, `portable` or `auto` to change an existing one between batches. The choice persists in that journal. This does not grant editing permission. Use `CINEGABAI_EDITION=portable` to select a default for new projects, older journals without a mode and standalone helpers. An explicit project choice takes precedence.

| Mode | Editing policy |
| --- | --- |
| Auto (default) | Use the detected desktop edition. Unknown or ambiguous installs use Free routes. |
| Free | Plan Free-compatible tools even on a Studio workstation. |
| Studio | Use Studio routes where available. A Free or unknown host still gets fallbacks. |
| Portable | Keep Free-compatible edit dependencies. On a Studio authoring host, also audit the active timeline before and after journaled writes. |

Offline detection reads macOS application metadata. It cannot confirm activation, individual registrations or a working bridge. The optional live read uses ResolveMCP to check the product, build and Fusion tool registrations without opening or editing a project. A missing or unreadable registration overrides the edition. A registration alone never unlocks a paid tool. Features without distinct Fusion registrations use edition rules. Live results describe that connection only. An unavailable bridge leaves offline planning, analysis and manual instructions available.

## Select a technique

| Requested feature | Free or Portable route | Check before accepting |
| --- | --- | --- |
| Magic Mask | Corrected tracked window or animated Polygon | Hair, fingers, gaps, spill and occlusions |
| IntelliTrack | Standard point tracker | Select a textured feature, inspect drift and re-anchor |
| Surface Tracker | Planar track and corrective keys | Cloth folds and deformation may need manual work |
| Camera Tracker | Planar attachment | Use for flat attachments only. True 3D parallax needs a separate solve or a redesigned shot |
| Speed Warp | TimeStretcher retime | Check cadence and interpolation artifacts |
| Resolve FX Motion Blur | Animated Transform shutter blur | Only covers transform motion |
| Temporal noise reduction | Hold for manual review | Avoid automatic smoothing that loses texture |

Basic Text+, standard tracking, keyframes, Power Windows and polygons are separate from AI features. A missing Planar Tracker falls back to point tracking, then an animated polygon. A missing TextScramble modifier falls back to keyed Text+. Review the returned feature map for the current host. The desktop policy follows Blackmagic's [Resolve 21.1 comparison](https://documents.blackmagicdesign.com/SupportNotes/DaVinci_Resolve_Studio_21_Features.pdf) and [Fusion training](https://documents.blackmagicdesign.com/UserManuals/DaVinci-Resolve-20-Fusion-Visual-Effects.pdf). Check the actual build for differences, especially Mac App Store restrictions on scripting and camera tracking.

## Operator integration

Run `./cinegabai harbor plan-revision change.json` to see requested and selected techniques offline. Use feature IDs from `edition` as change kinds. For example a surface change on Portable selects planar and retains the original verification handles. Include exported Fusion text paths in the job's optional `comps` array to reject recognized incompatible nodes and AI tracking flags before applying edits.

Inside an authorized live session, pass the actual Resolve handle to the journal workflow.

```python
flow = run.workflow(project_id, timeline_id, resolve=resolve)
result = flow.run(job, apply_batch, verify, snapshot, guard)
```

The operator receives the selected kind and, for substitutions, `fallback_for`. Validate that the chosen tool meets the shot's intent and has the right controls before applying. Rebuild the attachment and verify it. Never transplant old solve values or send Studio settings to a fallback node. Unsupported manual routes stop before mutation. Direct helpers outside the workflow should use `with run.edition(resolve).active():` around their guarded calls. Standalone static iterations accept an `edition` field in the spec.

Portable checks read clip Color tool labels and export Fusion compositions to a temporary local directory. They flag known dependencies without modifying the graph. Rebuild incompatible effects on a separate working copy. The audit cannot certify third-party plugins, every nested effect, codecs, fonts, inactive grades or licensing on a recipient's system. Verify the reopened project and an actual render on the intended Free installation before claiming Free playback. A Studio test alone establishes Studio behavior.
