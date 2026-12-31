# Manage Color page nodes

Start read-only. For a design request, draw the proposed tree and mark assumptions. For an existing grade, map the actual signal path first. Follow resolve-post-production for authorization, isolation and recovery. A review permits no switching versions, bypassing, renaming, grouping or rewiring.

## Find the grade that owns the change

Trace the input through color management, Group Pre-Clip → Clip stack → Group Post-Clip → Timeline, then through any remaining output processing. Include only stages present. Locate technical transforms before placing a look. A stack layer contains a graph. A Layer Mixer combines branches within a graph.

| Intended change | Candidate location | Check before choosing |
|---|---|---|
| One camera conversion across a group | Group Pre-Clip | Every member has the same verified input pair and needs that conversion. Skip it if already managed. |
| One face, exposure shift or tracked window | Clip | Verify a local grade and independent node. A remote version or shared node may reach other shots. |
| One scene palette after matching | Group Post-Clip | Confirm membership, common working space and exceptions. For a mixed-camera scene, normalize each input before the shared look. |
| Treatment of the complete composite | Timeline | Include graphics, titles, overlays and other scenes in review. Keep shot repairs out of this graph. |

A group used to normalize cameras may span different scenes. Never repurpose it for a scene look without checking all members. A shared node links future adjustments across its instances. A compound node hides a subgraph. Inspect the contained transforms, keys and dependencies before reusing it. Hold a local edit if sharing or affected scope is unresolved.

## Inspect with davinci_resolve

Check the connected build's tool descriptions and scripting stubs. Use available read methods only. Record missing fields as unknown. Never infer neutrality from a blank label.

1. Identify project, timeline, item ID, timecode, video track and current version. With stacked tracks, explicitly target the intended track. Confirm the returned track and item identity.
2. Where available, call `describe_grade(source="timeline_item", timecode=…, track=…, layer=1)`. Read the reported layer count, then inspect each remaining layer. Request `source="timeline"` separately without clip parameters. The topmost visible item or first stack layer alone can miss the intended correction.
3. For a grouped item use `GetColorGroup()`, then `GetClipsInTimeline(timeline)`, `GetPreClipNodeGraph()` and `GetPostClipNodeGraph()`. A membership list for one timeline proves only that scope. Inspect other affected timelines only within permission.
4. For each graph record scope, layer, 1-based index, label, enabled state, tools and LUT. Resolve 21.2.1 exposes `Graph.GetNodeEnabled(index)` alongside `GetNumNodes()`, `GetNodeLabel(index)`, `GetToolsInNode(index)` and `GetLUT(index)`. Preserve disabled nodes. `TimelineItem.GetCDL(index)` describes primary corrections only. It has no explicit layer argument. Reading a graph layer does not establish the target of a separate clip operation.
5. Check actual connections in the Color page when the inventory omits them. Follow RGB cables and key inputs separately. Node numbers and screen positions cannot establish processing order. If routing is hidden, report the uncertainty and stop before any dependent change.

## Choose the wiring

- **Serial** when the next operation needs the preceding result. Example — exposure → balance → contrast. If moving contrast changes a skin key, inspect the key source before tightening the qualifier.
- **Parallel Mixer** when multiple corrections should sample the same balanced image. Feed each branch from the same output, then combine. Inspect areas where selections overlap. Parallel branches have no foreground priority.
- **Layer Mixer** when a keyed foreground must take priority. With normal compositing the lower mixer input sits over the upper input. Verify the actual input sockets, matte polarity and blend mode. An opaque foreground can hide the entire background correction.
- **Outside node** for a complementary background correction driven by the subject key. Recheck both sides when refining the original matte. Avoid a second independent key that can drift apart.

Example for a protected face against stylized water in a common working space

```text
Balanced ─┬─ Water look ──────────── upper input ┐
          └─ Face + tracked key ──── lower input ┴─ Layer Mixer → scene trim
```

For a new tree, label by job such as Exposure, Skin or Sea. Keep technical transforms distinct. On an existing tree, propose the smallest change and retain the original labels, disabled experiments and connections unless explicitly authorized to reorganize them.

## Verify state and picture separately

Before a write, confirm the affected IDs, exact editable node, verified restore procedure and supported operation. Re-read the target after any graph change. Indices can shift. Avoid whole-grade copies and all-layer imports for a single correction.

After an authorized edit compare the inventory against the baseline, including enabled flags, versions and other layers. Check routing visually if changed. Compare rendered frames at matched timecodes and play the cut. Inspect a second group member and an unaffected control when relevant. Watch for matte seams, skin drift, clipped channels and unexpected title changes. Restore recorded bypass states after authorized diagnostics. Stop on unexplained changes.

Report the graph path, observed issue, narrowest proposed or applied change, affected shots, state comparison, playback verdict and recovery route. Mark untested steps explicitly.
