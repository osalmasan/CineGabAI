# Travel workflow benchmark

Local macOS synthetic run, Dec 29, 2026. Reproduce with the commands in [README](../README.md). The table compares individual text payloads encoded with tiktoken o200k_base. Timings and token counts may vary with versions. Rows measure distinct operations and must not be added together.

| Operation | Reference | Optimized | Reduction |
|---|---:|---:|---:|
| Complete 100-shot catalog plus brief | 6,371 tokens | 5,499 tokens | 13.7% |
| Find 10 previously annotated matching shots with one pinned | 6,371 tokens | 709 tokens | 88.9% |
| Inspect two structural edits after establishing a baseline | 4,059 tokens | 65 tokens | 98.4% |
| Previews across five four-second clips | 30 images | 22 images | 26.7% |
| Decode unchanged clips on rescan | 5 decodes | 0 decodes | 100% |

### What was tested

- Discovery compared one compact JSON object per shot to column-based pages with a 1,200-token budget and one copy of memory. All 100 rows reconstructed exactly. Repeating full handoff packets over 11 pages took 7,937 tokens. Use catalog for complete review.
- Retrieval used 100 paths sharing five source contents with deliberately assigned synthetic notes. Matching retained all ten labeled hits. A contrasting search kept an out-of-query pin. No visual semantic search or automatic emotion classification was measured. The cost of annotating the clips is outside that comparison.
- A fake 100-item Resolve timeline changed one item name and disabled another. The comparison counts the updated full snapshot versus the delta object only. Initial capture, adapter code, envelope, scratch paths and unmeasured fields are excluded. Both complete snapshots still traverse local MCP. Separate tests exercise identity mismatch, invalid reads and the adapter. No live timeline changes were made.
- The original Swift sampler returned frames 8, 24, 40, 56, 72 and 88 on each 96-frame source. The adaptive sampler chose 2 static, 2 audio, 4 brief-change, 6 motion and 8 combined-motion previews. It retained frame 37 in both two-frame visual events, which the fixed grid missed. These events are synthetic pixel changes. The audio onset at 2.25 s was flagged at 2.24 s. Overflow warnings and middle motion coverage have regression tests.
- One cold scan took 140 ms and the median of five warm scans took 0.88 ms on tiny local clips. Warm runs read and hash all source bytes. They preserved matching analysis and avoided decoding. Full-frame local analysis can be slower than sparse sampling on long high-resolution footage.
- The 13 skill bodies total 3,982 estimated tokens. The three discovery skills total 1,112 plus a 748-token guide when loaded. The prior director already routed by phase. No new savings are claimed from this comparison.

### Quality and limits

These are fixture results. They do not establish an overall session cost reduction or artistic equivalence. The workflow retains raw media, previous decisions, multiple beats, distinct treatments, protected shots, alternate searches and playback requirements. If a brief gesture, unusual sound or weakly lit shot is ambiguous, expand coverage. Never approve a cut or grade from the preview set or a clean structural diff.

For a real comparison use identical authorized sources, duration and brief. Measure matched phases with the thread meter. Blind-review both proof files, check frame and sound alignment, compare story and emotional payoff, then reconsider any change that loses a protected moment. No real travel rushes or render were provided in this repository.
