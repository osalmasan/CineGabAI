# Adaptive Resolve revisions

Start with a journal in edit scope and a saved, isolated Resolve working copy. Use one operator under the [shared queue](queue.md). The controller is a Python API for the director. Its two CLI commands are read-only. Keep paths, renders, timing logs and shot annotations outside Git.

## Plan a revision

```sh
python3.12 cinegabai.py island plan-revision /private/change.json
python3.12 cinegabai.py island performance
```

Example change.json for a 30 fps cut with a shared transition control

```json
{
  "id": "landing-02",
  "revision": "cut-07",
  "frames": 300,
  "size": [1920, 1080],
  "mode": "review",
  "changes": [
    {"kind": "transition", "start": 210, "end": 230, "depends": ["landing"]}
  ],
  "shots": [
    {"start": 210, "end": 300, "motion": "moving", "dependencies": ["landing"]}
  ]
}
```

Use zero-based frames with exclusive ends. Batch compatible edits into changes. Include every affected track, sound tail, shared effect and returning shot. Declare source paths in sources. Give the job a new ID and revision after external changes. The planner expands to complete linked shots plus handles. With no shot list it trusts the supplied intervals. Use uncertain for unknown dependencies and global or ripple on edits affecting the whole sequence.

| Kind | Route | Minimum handles |
| --- | --- | ---: |
| title | Text+ | 4 |
| transition | Native Edit or Fusion | 12 |
| face | Feathered tracked Power Window | 4 |
| replacement | Source-linked picture with matching handles | 12 |
| tracking | [Measured isolation fallback](adaptive-isolation.md) | 8 |
| sfx | Fairlight cue including tails | 8 |
| hyper_slide, zoom_push | Transform motion, remapped frames and handoff | 12 |
| scramble | TextScramble, letter lock and hold | 6 |
| flicker | Subject isolation and flash cadence | 4 |
| mosaic | Tile entrances, foreground and grid exit | 6 |
| planar, surface | Plane and surface solves with attached overlays | 8 |
| camera3d | Camera solve, geometry and renderer | 8 |
| speed_ramp | TimeStretcher and shutter blur | 12 |
| combo | Transition, local grade and sound layers together | 12 |

## Verify native effects

List each complete effect in changes. Include both sides of a cut, the entire retime curve, all affected layers, holds and audio tails. Handles are extra safety frames. Recheck the whole affected solve after changing a track. Use tracking for subject isolation escalation. A planar or camera revision alone does not trigger Magic Mask.

Overlapping or adjacent ranges share a render. A batch involving these effect kinds can report several disjoint passes. Workflow.run applies the batch once, calls verify separately for each pass and records the actual checked frame total. Allocate a fresh file per call. On failure inspect the working copy before retrying. A retry rechecks the whole batch. Unknown coverage, ripple edits and delivery retain full verification.

After duplicating a graph, inspect the actual polygon shapes at motion extremes. Tracker coordinates and a full set of spline key times can survive while individual shape values disappear. Restore missing shape values from the approved editable composition and recheck after reopening. Verify MediaIn and MediaOut connections, editable controls and keyframes after reopening. Compare unchanged transferred effects to a previously reviewed independent render. Two renders of the same broken graph can agree. For example, add this to the evidence passed to native_check.

```python
evidence["effect_controls"] = [
    dict(path=approved_clip, start=80, end=128, reference_start=0)
]
```

Each overlapping frame is checked at output resolution against the corresponding RGB frame of the approved clip. The default is exact. Set tolerance only for a justified maximum per-frame mean channel difference on the 0–255 scale. For intended visual changes use independent placement measurements or a new approved control. Keep the aligned stereo master and tracking sidecar checks. Confirm playback at normal speed and inspect effect timing and transitions into and out of each checked interval.

Set motion, layers, occlusion and deformation from verified shot analysis. The planner reports simple, moving or complex shots. Complexity informs tool choice. A complex label alone never authorizes a solve. For broad corrections keep the lightest stable window.

## Run a batch

Use the media Python environment with Resolve scripting configured. Obtain run from the active travel_agent.Run journal. The operator supplies the following bindings based on the specific project.

```python
from resolve_workflow import native_check
from resolve_guard import live_access

with live_access("Revise isolated cut", write=True) as checkpoint:
    def guard():
        checkpoint()
        confirm_working_copy_and_clip_ids()

    guard()
    flow = run.workflow(project_id, timeline_id, resolve=resolve)
    source_info = flow.analysis(source_path, analysis_version, inspect_source)
    flow.remember("shot-preview", ["landing"], preview_evidence)

    def check(schedule):
        return native_check(project, timeline_id, fresh_output(), schedule,
                            {"master": approved_post_edit_conform}, guard)

    result = flow.run(job, apply_batch, check, snapshot, guard)
```

- Confirm IDs, permission, backups, locked tracks, frame rate, resolution, media and selected single-clip stereo MOV settings before starting. Use live_access only outside an existing reservation. A director already holding a claim uses its checkpoint and guard.
- Supply callable functions, never executable input from job files. Validate all changes before mutation. apply_batch receives the ordered list once. Apply through editable native controls, recheck guard before each write, verify readback and persist the working copy. Use [static control batching](resolve-iteration.md) where applicable. snapshot must return JSON-stable data covering source ranges, active versions, graph parameters, audio and settings. Include manual revision identifiers for unobservable changes.
- For tracking pass isolation as a keyword mapping with clip, probe, mask_version and optionally repairs. Use a single isolation target per batch. Pass a [ShotProbe](adaptive-isolation.md) as probe to share one decode across regions. The performance report records diagnostic renders and hits for each tracking decision under tracking.diagnostics. The controller follows [edition policy](resolve-editions.md), probes the tracked window, selects and rechecks the prepared correction if needed, then calls apply_batch to restore the intended creative adjustment. Never transplant an unmatched solve.
- The verification callback receives the schedule and must raise on failure and return a JSON report with the actual frame count. native_check checks dimensions, frame timing and stereo sync against an aligned conform. For declared tracked composites supply tracked and the matching manifest. When changing the picture or mix, build an updated independent reference or provide shot-specific measurements. Always inspect the intended change and any artifacts.
- Draft uses adaptive output resolution up to 540p in interactive mode or 720p with headroom. Review retains timeline resolution. Delivery covers every frame. Qwen inference shares the render lock. A busy model defers the batch before writing. Run independent reviews after leaving the lock. Offline playback and tracking checks overlap only with spare cores and memory.

## Reuse and recovery

Store compact JSON analyses by source identity and analysis version including model and options. Register dependencies with remember. The controller invalidates affected descendants and retains unrelated evidence. Check retained files before reuse. A cache entry cannot replace a final verification.

The private adaptive.json journal records per-batch plans, edit and check times, invalidations, recovery and evidence. Read performance for the dashboard. After interrupted verification, retry the identical job with fresh output and unchanged post-edit snapshot. An interrupted write requires inspection. If the exact original state was restored, call flow.reconcile(batch_id, snapshot, guard, evidence) with a written reason. Resolve outstanding queue recovery separately. Never replay an uncertain mutation blindly.

Reopen and inspect the actual timeline. Run the complete delivery, technical and independent review procedures on the final file. Return Resolve to its original view.
