from pathlib import Path
import subprocess as sp, tempfile, json, sys
root=Path(__file__).resolve().parents[1]/'skills'
names='cinematic-travel-director travel-creative-director footage-intelligence cinematic-story-editor music-supervisor cinematic-composer rhythm-editor cinematic-sound-designer visual-continuity-director resolve-timeline-editor resolve-colorist cinematic-critic travel-motion-designer delivery-supervisor cinematic-effects-director cinematic-look-director cinematic-reference-scout cinematic-typography-director cinematic-hyperframes cinematic-fusion-director cinematic-style-learner'.split()
def run(*args,ok=True):
    p=sp.run(args,capture_output=True,text=True)
    assert (p.returncode==0)==ok,(args,p.stdout,p.stderr)
    return p.stdout
if 'skills' in sys.argv:
    for n in names:
        doc=(root/n/'SKILL.md').read_text()
        assert doc.startswith(f'---\nname: {n}\ndescription: Use when ') and 'free' in doc.lower()
        assert n in (root/names[0]/'SKILL.md').read_text()
        if 'installed' in sys.argv:
            locations = [Path.home()/folder/'skills'/n for folder in ('.agents', '.codex')]
            matches = [p for p in locations if p.exists() or p.is_symlink()]
            assert matches, f'Missing skill {n}. Check {locations}'
            for link in matches:
                assert link.exists() and link.samefile(root/n), f'Check skill link {link} -> {link.resolve()}'
    print(len(names), 'skill contracts passed')
with tempfile.TemporaryDirectory() as d:
    cut=Path(d)/'edit.csv'
    tool=root/'resolve-timeline-editor/scripts/check.py'
    base='id,frames,in,out\nA,72,0,48\nB,144,24,120\nC,96,0,96\n'
    cut.write_text(base)
    args=[sys.executable,tool,cut,'240']
    assert 'C 144 240' in run(*args)
    for bad in ('0,97','-1,95','0,95','1,1','0,96,1'):
        cut.write_text(base.replace('0,96',bad))
        run(*args,ok=False)
    print('6 cut checks passed')
    if 'media' in sys.argv:
        clip=Path(d)/'sample.mov'
        run('swift',Path(__file__).with_name('fixture.swift'),clip)
        original=clip.read_bytes()
        target=Path(d)/'samples'
        args=['swift',root/'footage-intelligence/scripts/sample.swift',clip,target,'3']
        run(*args)
        data=json.loads((target/'index.json').read_text())
        assert len(data['samples'])==3 and len(list(target.glob('*.jpg')))==3
        assert data['fps']==24 and data['audioTracks']==0
        run(*args,ok=False)
        assert original==clip.read_bytes()
        print('media, collision and preservation passed')
