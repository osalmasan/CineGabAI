"""Reproducible local comparison. Run via the uv environment in README."""
import copy
import json
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
from test_adaptive import make_clip
from test_timeline import snapshot
from timeline import diff
from travel import Project, encode, tokens

ROOT = Path(__file__).resolve().parents[1]
SAMPLER = ROOT/'skills/footage-intelligence/scripts/sample.swift'


def counts(old, new):
    a, b = tokens(encode(old)), tokens(encode(new))
    return [a, b, round((1-b/a)*100, 1)]


def run(base):
    reel = base/'rushes'
    reel.mkdir()
    source = Project(base/'state')
    kinds = ['static', 'gesture', 'motion', 'audio', 'moving_gesture']
    for kind in kinds:
        make_clip(reel/(kind+'.mp4'), kind)
    original = {path:path.read_bytes() for path in reel.iterdir()}
    old_frames = {}
    for movie in original:
        folder = base/movie.stem
        subprocess.run(['swift', SAMPLER, movie, folder, '6'], check=True)
        samples = json.loads((folder/'index.json').read_text())['samples']
        old_frames[movie.stem] = [round(s['seconds']*24) for s in samples]
    start = perf_counter()
    cold = source.scan(reel)
    elapsed = perf_counter()-start
    assert not cold['errors'] and cold['decoded']==len(kinds)
    initial = [source.inspect(row['id']) for row in source.rows()]
    warm = []
    for _ in range(5):
        start = perf_counter()
        report = source.scan(reel)
        warm.append(perf_counter()-start)
        assert report['decoded']==0 and report['reused']==len(kinds)
        assert [source.inspect(r['id']) for r in source.rows()] == initial
    assert all(path.read_bytes()==raw for path, raw in original.items())
    data = {Path(r['path']).stem:r['analysis'] for r in initial}
    new_frames = {k:[s['frame'] for s in d['samples']] for k,d in data.items()}
    assert set(new_frames['gesture']) & {37,38}
    assert set(new_frames['moving_gesture']) & {37,38}
    assert any(36 <= frame <= 60 for frame in new_frames['motion'])
    assert min(abs(t-2.25) for t in data['audio']['audio_peaks']) <= 1/24
    assert max(new_frames['motion']) - min(new_frames['motion']) >= 90

    # A separate retrieval workload. Distinct paths, four repeated source contents.
    for i in range(len(kinds),100):
        (reel/f'shot-{i:03}.mp4').write_bytes((reel/(kinds[i%len(kinds)]+'.mp4')).read_bytes())
    assert source.scan(reel)['reused']==100
    rows = source.rows()
    relevant = []
    for i,r in enumerate(rows):
        selected = i%10 == 1
        if selected:
            relevant.append(r['id'])
        source.annotate(r['id'], dict(shot='detail' if selected else 'wide',
                                     action='threshold' if selected else 'landscape',
                                     evidence='synthetic', handles=[8,8], span=[8,88]))
    memory = dict(brief='Reveal the journey through small details', pins=[relevant[-1]],
                  proof='v2', restrictions='No invented continuity')
    source.remember(memory)
    full = dict(memory=memory, shots=source.rows())
    packet = source.packet('shape','threshold')
    assert {r['id'] for r in packet['shots']} == set(relevant)
    assert packet['memory']==memory and packet['omitted']==90
    assert 'brief' not in encode(source.packet('review'))
    # The same two treatments must retain different coverage and shared protected moments.
    alt = source.packet('shape','landscape', limit=6)
    assert relevant[-1] in [r['id'] for r in alt['shots']]
    assert any(r['note']['action']=='landscape' for r in alt['shots'])
    assert not any(r['note']['action']=='landscape' for r in packet['shots'])
    offset = pages = discovery = 0
    covered = set()
    while offset < len(rows)-len(memory['pins']):
        batch = source.packet('discover', offset=offset)
        ids = {item['id'] for item in batch['shots']}
        assert ids - covered
        covered.update(ids)
        offset += len(ids - set(memory['pins']))
        pages += 1
        discovery += tokens(encode(batch))
    assert covered == {r['id'] for r in rows}
    compact = tokens(encode(memory))
    decoded = []
    while len(decoded)<len(rows):
        page = source.catalog(offset=len(decoded))
        compact += tokens(encode(page))
        decoded.extend(dict(zip(page['columns'],row)) for row in page['rows'])
    assert decoded == full['shots']
    before = snapshot(100)
    after = copy.deepcopy(before)
    after['items']['i7']['enabled'] = False
    after['items']['i80']['name'] = 'Pick up'
    delta = diff(before,after)
    assert set(delta['changed'])=={'i7','i80'} and not delta['added'] and not delta['removed']
    sizes = {f.parent.name:tokens(f.read_text()) for f in (ROOT/'skills').glob('*/SKILL.md')}
    fx = ROOT/'skills/cinematic-effects-director'
    recipe = {p.stem:tokens(p.read_text()) for p in (fx/'references').glob('*.md')}
    style = subprocess.check_output(['python3', fx/'scripts/cue.py','style','tropical'],text=True)
    fx_root = sizes[fx.name]
    full_library = fx_root+sum(recipe.values())+tokens((fx/'styles/cinematic-presets.json').read_text())
    focused = fx_root+recipe['transitions']+tokens(style)
    assert focused < full_library
    look = ROOT/'skills/cinematic-look-director'
    def lookup(key):
        return tokens(subprocess.check_output(['python3',look/'scripts/looks.py','show',key],text=True))
    recipe_keys = json.loads((look/'scripts/palettes.json').read_text())
    all_profiles = sum(map(lookup,recipe_keys))
    focused_profile = lookup('tropical')
    refs = sum(tokens(f.read_text()) for f in (look/'references').glob('*.md'))
    look_stats = dict(router=sizes[look.name], tropical=focused_profile, all_profiles=all_profiles,
                      full_guidance=refs+sizes[look.name]+focused_profile)
    for k in kinds:
        assert len(old_frames[k])==6
    return dict(looks=look_stats, effects=dict(all_text=full_library, tropical_join=focused,
                             with_checks=focused+recipe['quality-control'],
                             director=sizes['cinematic-travel-director']),
                coverage=[len(covered),pages,discovery,compact],
                previews=[sum(map(len,group.values())) for group in (old_frames,new_frames)],
                fixed=old_frames, adaptive=new_frames, audio_seconds=data['audio']['audio_peaks'],
                decoded=[cold['decoded'],report['decoded']], scan_ms=[round(1000*elapsed,2),round(1000*median(warm),2)],
                inventory_tokens=counts(full,packet), timeline_tokens=counts(after,delta),
                workflow_guide=tokens((ROOT/'skills/cinematic-travel-director/scripts/workflow.md').read_text()),
                skill_text_all=sum(sizes.values()), skill_text_discovery=sum(sizes[k] for k in
                   ['cinematic-travel-director','footage-intelligence','travel-creative-director']))


if __name__ == '__main__':
    with TemporaryDirectory() as tmp:
        print(json.dumps(run(Path(tmp)),indent=2))
