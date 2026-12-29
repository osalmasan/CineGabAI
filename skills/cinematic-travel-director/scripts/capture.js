// Codex functions.exec adapter. Pass the registered run_script tool as run.
// Never emit the raw tool response into context. Retain a private local copy.
(async function capture(tools, run, scripts, scratch, before) {
    const quote = s => "'" + s.replaceAll("'", "'\\''") + "'";
    async function shell(cmd) {
        const r = await tools.exec_command({cmd, max_output_tokens: 8000});
        if (r.exit_code !== 0) throw Error('Capture failed. Check live identity and snapshot integrity.');
        return r.output.trim();
    }
    if (!scratch.startsWith('/') || /[\r\n]/.test(scratch)) throw Error('Use absolute scratch path');
    const script = await shell('cat ' + quote(scripts + '/resolve_snapshot.py'));
    const reply = await run({script});
    if (reply.isError || reply.content?.length !== 1 || reply.content[0].type !== 'text')
        throw Error('Resolve read incomplete. Recheck state.');
    const json = JSON.parse(reply.content[0].text);
    const data = json.result ?? json;
    if (!data.items || !data.tracks) throw Error('Unknown MCP result format');
    const dir = await shell('mktemp -d ' + quote(scratch + '/snapshot.XXXXXXXX'));
    const file = dir + '/timeline.json';
    await tools.apply_patch('*** Begin Patch\n*** Add File: ' + file +
        '\n+' + JSON.stringify(data) + '\n*** End Patch');
    const output = await shell('python3 ' + quote(scripts + '/timeline.py') + ' ' +
        quote(before || file) + ' ' + quote(file) + ' --compact');
    return {file, project:data.project_id, timeline:data.timeline_id,
            items:Object.keys(data.items).length, delta:before ? JSON.parse(output) : null};
})
