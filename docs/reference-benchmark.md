# Reference intelligence validation for v1.1.0

This is a local development benchmark on one travel project. It includes a supplied reference, a six-second extract and its parent edit, plus 18 selected camera originals. The extract and parent share one transition. They count as a single accuracy example. No media or private library records accompany this report.

| Check | Observation |
|---|---|
| Cut timing | 53 of 55 adjacent single-shot joins landed on the exact documented frame (96.4% recall). Two were missed. No extra cut flags appeared inside single-shot rows after excluding the boundary frames and their immediate neighbors. Complex layouts were excluded. |
| Tile timing | All nine arrivals matched the edit notes, in order, one frame apart. On the separate reference, a filmstrip confirmed a different order and a one-frame tail after the final arrival. |
| Source retrieval | The edited grid pair ranked first against 18 originals. Across that grid and four single-shot joins with both sources available, the expected pair ranked first 3/5 times and within three 4/5 times. One success used a nearby flash. Requiring the correct event as well gives 2/5 first and 3/5 within three. |
| Handoff size | A wide, diverse three-pair request used 585 tokens versus 2,715 for the same pairs with all events and 18 candidate summaries, a 78.5% reduction. |
| Creative range | With three wide suggestions, distinct clips rose from three to six and unordered pairings from two to three. The best pair stayed the same. The other two costs rose from 81.50 and 83.24 to 110.42 and 129.50. Greater variety reduced visual similarity. |

## Method and limits

Compare decoded frame indices with an independently written edit list. For retrieval, query the known time, preserve source order, ignore in-point differences and use the default ranking without an aspect filter. The target pair was among the candidates. These results do not measure general semantic retrieval or precision on arbitrary video.

For the context comparison, count compact UTF-8 JSON with o200k_base. Both packets include the reference summary and identical pairs. Substitute the selected event for the complete event list and candidate summaries. This measures text sent to an agent, excluding images, work prompts and session overhead. Offline analysis itself makes no model calls.

For creative review, compare the same wide query with and without `--diverse`. Inspect all six selected frames for story purpose and obstruction. The three approaches supported a change of setting, a graphic match and a human reveal. Only the graphic match warranted the grid in this self-review. This measures diversity and editorial judgment on stills. There was no blinded audience test or rendered edit comparison.
