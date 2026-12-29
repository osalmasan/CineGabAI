import assert from 'node:assert/strict';
import {readFileSync, mkdtempSync, writeFileSync, rmSync} from 'node:fs';
import {execSync} from 'node:child_process';
import {tmpdir} from 'node:os';
const dir = mkdtempSync(tmpdir()+'/travel-bridge-');
const base = process.cwd()+'/skills/cinematic-travel-director/scripts';
const snapshot = {project_id:'p',timeline_id:'t',start:0,fps:24,tracks:{},items:{}};
const tools = {
    exec_command: async ({cmd}) => {
        try { return {exit_code:0,output:execSync(cmd,{encoding:'utf8',stdio:'pipe'})}; }
        catch { return {exit_code:1}; }
    },
    apply_patch: async patch => {
        const lines = patch.split('\n');
        assert.equal(lines.length,4);
        writeFileSync(lines[1].slice('*** Add File: '.length),lines[2].slice(1),{flag:'wx'});
    }
};
const capture = eval(readFileSync(base+'/capture.js','utf8'));
const run = async ({script}) => {
    assert.ok(script.includes('GetCurrentTimeline'));
    return {content:[{type:'text',text:JSON.stringify(snapshot)}]};
};
try {
    const first = await capture(tools,run,base,dir);
    snapshot.start=42;
    const next = await capture(tools,run,base,dir,first.file);
    assert.deepEqual(next.delta.metadata.start,[0,42]);
    assert.notEqual(first.file,next.file);
    snapshot.timeline_id='other';
    await assert.rejects(capture(tools,run,base,dir,first.file));
    await assert.rejects(capture(tools,async()=>({isError:true}),base,dir));
    console.log('Bridge capture, diff, identity and error checks passed');
} finally { rmSync(dir,{recursive:true,force:true}); }
