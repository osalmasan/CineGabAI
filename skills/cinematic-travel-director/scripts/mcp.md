# Compact timeline reads

Inspect the installed run_script schema, sandbox and getters first. Require a confirmed stationary project and timeline. Read resolve_snapshot.py and capture.js before running. Use the actual registered tool name. This functions.exec example expects an existing private absolute scratch directory and the installed scripts path.

```js
const scripts = (await tools.exec_command({cmd:'cd ~/.codex/skills/cinematic-travel-director/scripts && pwd -P'})).output.trim()
const source = await tools.exec_command({cmd:'cat ~/.codex/skills/cinematic-travel-director/scripts/capture.js'})
if (source.exit_code) throw Error('Missing adapter')
const capture = eval(source.output)
const reading = await capture(tools, tools.mcp__davinci_resolve__run_script,
    scripts, '/absolute/private/scratch', load('travel-baseline'))
text(reading)
```

For the first read omit the last argument. After confirming IDs and coverage, store the returned path with store('travel-baseline', reading.file) in the same invocation or store the verified literal path later. Never auto-advance after a timeout. Use separate baselines per timeline. Check full snapshots before edits and recovery. Full snapshots still travel over local MCP and stay out of the model response. For summary_only inspect relevant rows from both files locally. For unsupported responses use timeline.py with two complete JSON snapshots. If data is incomplete, hold writes.

Only listed structural fields are compared. Grade, mix, transitions, effects, markers, links, retimes, content and actual playback require separate checks. A clean structural diff cannot certify an export.
