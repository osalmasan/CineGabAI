"""Plan a reversible scene from checked ranges. Editorial scores are review cues."""
from collections import defaultdict
from fractions import Fraction

ROLES = {
    'establishing': ('wide', 'orient the viewer', 3.2),
    'action': ('action', 'advance the action', 3),
    'detail': ('detail', 'reveal a texture or object', 1.8),
    'reaction': ('face', 'leave room for the response', 4),
    'transition': ('bridge', 'signal a change of place or time', 2.4),
}
COVERAGE = ('detail','face','wide','perspective','angle')
WEIGHTS = dict(emotion=51,story=23,rhythm=10,eye_trace=7,composition=5,space=4)


def automatic(rows):
    from nomination import selects
    groups = defaultdict(list)
    selected = selects(rows)
    if not selected:
        return []
    paths = {r['path'] for r in selected}
    extras = defaultdict(list)
    for r in rows:
        if (r.get('checked') and r.get('role') in ROLES and r['path'] not in paths
                and abs(r['fps']-selected[0]['fps'])<=.001):
            extras[r['role']].append(r)
            paths.add(r['path'])
    for r in selected:
        groups[r['role']].append(r)
    beats = []
    while any(groups.values()):
        for role in ROLES:
            if not groups[role]:
                continue
            candidates = [groups[role].pop(0),*extras.pop(role,[])]
            # With no intervening coverage, compare similar takes at one beat.
            if not any(v for k,v in groups.items() if k!=role):
                candidates.extend(groups[role])
                groups[role].clear()
            choices = []
            for r in candidates:
                note = dict(id=r['id'],role=role)
                if role=='reaction' or r.get('breakdown',{}).get('emotion',0)>.6:
                    note['keep_range'] = True
                choices.append(note)
            beats.append(dict(choices[0],alternatives=choices[1:]))
    return beats


def prepare(row, note, prev):
    role = note.get('role',row['role'])
    view, purpose, seconds = ROLES[role]
    view = note.get('view',view)
    purpose = note.get('purpose',purpose).strip()
    sound = note.get('sound','silence')
    lead, tail = note.get('lead',0),note.get('tail',0)
    if (sound not in ('sync','ambient','silence') or
            any(type(v)!=int or v<0 for v in (lead,tail)) or
            (sound=='silence' and (lead or tail))):
        raise ValueError('Check sound approval and bridge lengths')
    lo,hi = row['in'],row['out']
    protected = [lo,hi] if note.get('keep_range') else note.get('protect')
    if protected:
        start,end = protected
        if not lo<=start<end<=hi or any(type(v)!=int for v in protected):
            raise ValueError('Prove the entire gesture or phrase first')
    else:
        start = end = (lo+hi)//2
    length = min(hi-lo,max(end-start,round(note.get('seconds',seconds)*row['fps'])))
    if length<=0:
        raise ValueError('Need a positive beat length')
    left = max(lo,min(hi-length,(start+end-length)//2))
    right = left+length
    if left-lead<lo or right+tail>hi:
        raise ValueError('Prove longer source handles for the sound bridge')
    shot = dict(row,role=role,view=view,purpose=purpose,motif=note.get('motif'),
                sound=sound,lead=lead,tail=tail,protect=protected,
                **{'in':left,'out':right})
    evidence = row.get('breakdown',{})
    values = dict(emotion=max(float(bool(note.get("protect"))),evidence.get('emotion',0)),
                  story=max(evidence.get('story',0),float(bool(note.get('purpose')))),
                  rhythm=min(1,length/row['fps']),eye_trace=.5,
                  composition=float(not prev or prev['view']!=view),space=.5)
    values.update(note.get('ratings',{}))
    if values.keys()!=WEIGHTS.keys() or not all(0<=v<=1 for v in values.values()):
        raise ValueError('Use six editorial criteria with ratings from zero to one')
    score = sum(values[k]*v for k,v in WEIGHTS.items())
    reason = None
    if not purpose:
        reason = 'no new purpose'
    elif prev and view==prev['view'] and not protected and (
            (shot['motif'] and shot['motif']==prev['motif']) or purpose==prev['purpose']):
        reason = 'repeats the previous beat'
    return shot,dict(id=row['id'],ratings=values,score=round(score,3),hold=reason)


def plan(rows, beats=None):
    if len({r['id'] for r in rows})!=len(rows):
        raise ValueError('Use distinct candidate IDs')
    checked = {r['id']:r for r in rows if r.get('checked')}
    if beats is None:
        beats = automatic(rows)
    shots, decisions, callbacks = [],[],[]
    seen = {}
    rate = None
    for beat in beats:
        options = []
        for note in [beat,*beat.get('alternatives',[])]:
            row = checked[note['id']]
            rate = rate or row['fps']
            if abs(row['fps']-rate)>.001:
                raise ValueError('Choose one compatible rate')
            shot,review = prepare(row,note,shots[-1] if shots else None)
            if any(s['path']==row['path'] for s in shots):
                review['hold'] = 'source already used'
            options.append((shot,review))
        # Keep the proposed insert on ties. Never replace a protected moment.
        valid = [x for x in options if not x[1]['hold']]
        if beat.get('protect'):
            if options[0][1]['hold']:
                raise ValueError('Resolve the conflict with a protected moment')
            valid = options[:1]
        choice = 'HOLD'
        if valid:
            best,review = max(valid,key=lambda x:x[1]['score'])
            choice = 'INSERT' if best['id']==beat['id'] else 'REPLACE'
            motif = best['motif']
            if motif:
                if motif in seen and len(shots)-seen[motif]>1:
                    callbacks.append([shots[seen[motif]]['id'],best['id'],motif])
                seen.setdefault(motif,len(shots))
            shots.append(best)
        decisions.append(dict(choice=choice,options=[r for _,r in options],
                              selected=shots[-1]['id'] if shots else None))
    cursor = 0
    for s in shots:
        s['record'] = cursor
        cursor += s['out']-s['in']
    for s in shots:
        s['lead'] = min(s['lead'],s['record'])
        s['tail'] = min(s['tail'],cursor-s['record']-s['out']+s['in'])
    return dict(shots=shots,frames=cursor,decisions=decisions,callbacks=callbacks,
                missing=sorted(set(COVERAGE)-{s['view'] for s in shots}))


def mix(report, path):
    """Mix only approved handles, aligning source audio PTS to video zero."""
    import av
    import numpy as np
    import wave
    fps = round(report['shots'][0]['fps'],2)
    rate = Fraction(round(fps)*1000,1001) if fps in (23.98,29.97,59.94,119.88) else Fraction(str(fps))
    def sample(frame):
        return round(frame*48000/rate)
    track = np.zeros(sample(report['frames']),dtype=np.float32)
    for s in report['shots']:
        if s['sound']=='silence':
            continue
        at = sample(s['record']-s['lead'])
        stop = sample(s['record']+s['out']-s['in']+s['tail'])
        start = sample(s['in']-s['lead'])
        part = np.full(stop-at,np.nan,dtype=np.float32)
        with av.open(s['path']) as media:
            res = av.AudioResampler(format='fltp',layout='mono',rate=48000)
            def frames():
                for frame in media.decode(audio=0):
                    yield from res.resample(frame)
                yield from res.resample(None)
            for f in frames():
                offset = round(f.pts*f.time_base*48000)-start
                if offset>=len(part):
                    break
                a,b = max(0,offset),min(len(part),offset+f.samples)
                if b>a:
                    part[a:b] = f.to_ndarray()[0,a-offset:b-offset]
        if not np.isfinite(part).all():
            raise ValueError('Missing audio samples. Check the approved range')
        fade = min(3600,len(part)//2)
        ramp = np.linspace(0,1,fade)
        part[:fade] *= ramp
        part[-fade:] *= ramp[::-1]
        target = .095 if s['sound']=='sync' else .035
        part *= min(4,target/max(1e-6,np.mean(part**2)**.5))
        track[at:stop] += part
    peak = np.max(abs(track))
    if not peak:
        raise ValueError('No audible approved production audio')
    track *= min(1,.88/peak)
    with path.open('xb') as raw, wave.open(raw,'wb') as wav:
        wav.setparams((1,2,48000,0,'NONE','NONE'))
        wav.writeframes((track*32767).astype('<i2').tobytes())
