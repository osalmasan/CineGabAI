# Fast Resolve iterations

For a soft correction, start with a feathered Power Window and track it if the subject moves. Check the beginning, extremes, crossings and end. For a simple composite use a Fusion Polygon. Reserve Magic Mask for difficult silhouettes, hair, changing occlusion or deformation that defeats simpler shapes. Document which edge needs it before passing `complex_edge=True` to the [native helpers](../roto.py). Preserve good existing solves.

## Run one batch

Use an authorized disposable project copy with the working timeline open. Save a backup first. Compare the copy against the original before the first edit. Confirm the IDs differ from the protected originals. Select an approved single-clip MOV preset with matching frame rate, audio layout and resolution. The runner changes render settings and leaves its job in that copy. Keep the job, reference files and output directory private, outside Git.

Use Python 3.12 with Resolve scripting configured, PyAV, NumPy and the tracking dependencies. Run from the checkout under a single operator, outside another Resolve claim.

```sh
python3.12 resolve_iteration.py /private/job.json /private/run-001 --apply
```

Example job for a timeline with one V1 shot. Supply actual IDs and absolute paths. Record the reference offsets before duplicating or importing. Each entry is MediaIn1 GlobalIn minus ClipTimeStart at frame zero, or null without MediaIn1. Stop on a mismatch and inspect alignment before reusing any solve.

```json
{
  "project": "working-project-unique-id",
  "timeline": "working-timeline-unique-id",
  "isolated": true,
  "revision": "edit-17",
  "mode": "review",
  "offsets": [0],
  "handles": 4,
  "tracked": true,
  "manifest": "/private/tracking.json",
  "master": "/private/approved.mov",
  "interactive": true,
  "changes": [
    {"index": 0, "tool": "PrintSoftness", "recipe": "softness", "value": 0.6}
  ]
}
```

- Use zero-based V1 indices and exact node names in the first Fusion comp. The runner checks the whole batch before writing static controls. Recipes target Blur XBlurSize, TextPlus Size, SurfaceTracker OverlayOpacity, Merge Blend and Transform Size via `softness`, `title-size`, `overlay`, `blend` and `zoom`. Animated, locked and unexpected controls stop the batch. Check output wiring independently.
- Use `tracked: false` and omit the manifest only for untracked footage. The master supplies reference audio. Set `picture_only: true` only for an intentionally silent picture test.
- Draft renders an adaptive preview capped at 720p or 540p under pressure or in interactive mode. Source media stays linked. Draft checks timing and applicable audio only. Review renders the affected interval at timeline resolution with handles and checks declared tracking samples against the clean plate. Mark any cross-shot or uncertain dependency with `"temporal": true` on that change for a full pass. Re-solve tracking separately when needed.
- Interactive mode slows polling and serializes checks. Otherwise independent playback and tracking checks can overlap on hosts with at least four cores and 4 GiB available. Resolve writes stay serial.
- Use delivery mode with a fresh directory for every final export. Verify full playback, visual integration and editable output wiring separately. A cached excerpt cannot approve a delivery.

## Recovery and measurement

Use one new directory per revision or changed job. Keep revision stable only while the copy is otherwise untouched. **Bump revision for any outside change**, including grades, routing, audio mix, render settings or dependency updates. The fingerprint checks edit structure, media metadata, targeted controls, evidence files and job settings. It cannot observe every host setting. Verified previews also require the saved movie hash.

Create a file named PAUSE in the run directory to stop at a checkpoint. An already running job may finish. Inspect the copy and queue, recover any outstanding host reservation, remove PAUSE and rerun the identical command to resume rendering checks or verification. Never replay a writing or queued checkpoint automatically. Inspect partial changes and the job list first, then use a fresh directory. Restore the operator's view after any interruption.

Compare median wall time across identical control sequences after a warmup. Separate cache hits from real edits. Check setup, render time, polling, QC, elapsed time and proof in checkpoint.json. Compare decoded pixels and audio against corresponding full renders and time the final full delivery separately.

## Memory watchdog

Run `./cinegabai memory` on the Mac before a direct benchmark. A zero exit code means the current readings pass. For longer work, run `./cinegabai memory --watch` in another terminal. It reports every five seconds until a limit is reached, measurement fails or you press Ctrl-C. The watcher only reports conditions. It does not control other processes.

| Reading | Pause new work |
| --- | --- |
| Combined physical footprint of Resolve processes | At least 80% of installed RAM, or 14.4 GiB on an 18 GiB Mac |
| System swap in use | At least 8 GiB |
| Free space on the startup data volume | Below 15 GiB |

These are conservative CineGabAI defaults. Readings use binary GiB. Finder may show higher decimal GB. The disk check covers the startup volume even when the render destination is external. Footprint includes memory that resident-only measurements miss. A rise of 4 GiB in footprint or 2 GiB in swap between samples triggers a warning. Recheck after the job settles to see how much remains allocated. Growth alone does not establish a leak.

Guarded writes, manual Resolve queue claims and their heartbeats check pressure on macOS. Tracking helpers, adaptive workflows and render runners check at operation boundaries and report changes on standard error. Asynchronous tracker launches can return before the solve finishes. Keep checking during the solve and after completion. Direct MCP operations require the operator to honor the checks. Offline tasks and built-in diagnostic reads remain available. Other operating systems skip automatic checks.

If a limit trips or sampling fails, stop submitting jobs. A running render or native call may still be active. Verify job status, timeline, saved state and any output before retrying. Hold the reservation for recovery if the state is uncertain. Save work before considering a manual Resolve restart. Run `./cinegabai memory` again and follow normal claim and recovery rules. A passing reading does not release a manual queue pause or authorize replay of an edit.
