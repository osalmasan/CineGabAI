"""Local B-roll candidate search. Times are seconds, source ranges are half-open."""
import argparse
import broll_ai as ai
import csv
import hashlib
from functools import cache
import json
import math
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from contextlib import closing


def connect(db):
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS clips(path TEXT PRIMARY KEY, stamp TEXT, version TEXT,
        fps REAL, frames INTEGER, samples TEXT);
    CREATE TABLE IF NOT EXISTS votes(id TEXT PRIMARY KEY, choice TEXT, tags TEXT);
    """)
    return con


def stamp(path):
    info = path.stat()
    return f'{info.st_size}:{info.st_mtime_ns}'


def save(db, path, fps, frames, samples, version='manual'):
    with closing(connect(db)) as con, con:
        con.execute('REPLACE INTO clips VALUES(?,?,?,?,?,?)',
                    (str(path.resolve()), stamp(path), version, fps, frames,
                     json.dumps(samples, separators=(',', ':'))))


def jobs(root, inventory, previews):
    if inventory:
        with inventory.open(encoding='utf-8-sig') as stream:
            for row in csv.DictReader(stream):
                path = (root/row['relative_path']).resolve()
                path.relative_to(root)
                times = list(map(float, row['samples'].split()))
                images = [previews/f"{int(row['clip'])}-{n}.jpg" for n in range(len(times))]
                if not all(p.is_file() and p.resolve().is_relative_to(previews.resolve()) for p in images):
                    times, images = [], []
                yield path, images, times, float(row['fps']), int(row['frames'])
    else:
        for p in sorted(root.rglob('*')):
            if (p.suffix.lower() in {'.mp4','.mov','.m4v'} and not p.name.startswith('.')
                    and p.is_file() and p.resolve().is_relative_to(root)):
                yield p.resolve(), [], [], None, None


@cache
def worker_version():
    return hashlib.sha256(Path(__file__).with_suffix('.swift').read_bytes()).hexdigest()[:12]


def index_key(fps, frames, times, images):
    meta = [worker_version(), fps, frames, times, [(str(i),stamp(i)) for i in images]]
    return hashlib.sha256(json.dumps(meta).encode()).hexdigest()[:20]


def index(db, root, inventory=None, previews=None):
    if not root.is_dir() or bool(inventory) != bool(previews):
        raise ValueError('Need a source directory and either both cache arguments or neither')
    worker = Path(__file__).with_suffix('.swift')
    stats = dict(indexed=0, reused=0, samples=0, failed=[])
    with closing(connect(db)) as con:
        known = {r['path']:(r['stamp'],r['version']) for r in con.execute('SELECT * FROM clips')}
    with subprocess.Popen(['swift','-suppress-warnings',str(worker)], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as proc:
        for path, images, times, fps, frames in jobs(root.resolve(), inventory, previews):
            if not path.is_file():
                stats['failed'].append(str(path))
                continue
            sig = stamp(path)
            key = index_key(fps,frames,times,images)
            if known.get(str(path)) == (sig,key):
                stats['reused'] += 1
                continue
            job = dict(path=str(path), images=list(map(str,images)), times=times)
            proc.stdin.write(json.dumps(job)+'\n')
            proc.stdin.flush()
            result = json.loads(proc.stdout.readline())
            if not result.get('samples') or sig != stamp(path):
                stats['failed'].append(str(path))
                continue
            save(db,path,result.get('fps',fps),result.get('frames',frames),result['samples'],key)
            stats['samples'] += len(result['samples'])
            stats['indexed'] += 1
            if stats['indexed'] % 100 == 0:
                print(stats['indexed'], 'indexed', flush=True, file=sys.stderr)
        proc.stdin.close()
    if proc.returncode:
        raise RuntimeError('Local Vision worker failed')
    return stats


GROUPS = [
    'beach seaside coast ocean sea shore waterfront water water_body',
    'plane airplane aircraft flight airport',
    'city skyline cityscape skyscraper downtown urban buildings',
    'face faces portrait', 'person people adult human', 'couple pair duo',
    'food meal dining restaurant plate bowl tableware cuisine',
    'vehicle traffic transport car automobile conveyance',
    'nature greenery forest plant tree foliage', 'night nighttime night_sky',
    'road street', 'sunset dusk golden', 'outside outdoor outdoors',
    'inside indoor interior_room', 'boat ship watercraft', 'wide establishing',
    'steady still static calm', 'dynamic movement motion moving',
    'closeup close detail', 'dark dim', 'bright daylight sunny',
]
ALIASES = {word:set(group.split()) for group in GROUPS for word in group.split()}
for label in ai.LABELS:
    group = {label, *ai.SYNONYMS.get(label,'').split()}
    ALIASES.update(dict.fromkeys(group,group))
# Editorial mood queries expand to visible cues. Never store a mood as a fact.
ALIASES.update(dict.fromkeys('happy happiness joyful joy cheerful'.split(), {'smiling','laughing'}))
ALIASES.update(dict.fromkeys('sad sadness tearful'.split(), {'crying','frowning'}))
ALIASES.update(dict.fromkeys('surprise surprised'.split(), {'raised_eyebrows','open_mouth'}))
FILLER = set('find get give me show us the a an some of with on and or at from for in to by shots shot footage clips clip cinematic travel b roll my our video that have is are looking please'.split())


def terms(text):
    groups = []
    text = text.lower().replace('looking at the camera','looking_at_camera')
    text = re.sub(r'\bturn(?:s|ing)? (?:his |her |their )?head\b','turning_head',text)
    for label in ai.LABELS:
        if '_' in label:
            text = text.replace(label.replace('_',' '),label)
    for word in re.findall(r'\w+', text.lower().replace('close-up','closeup')):
        if word in FILLER:
            continue
        singular = word[:-1] if word.endswith('s') else word
        group = ALIASES.get(word, ALIASES.get(singular, {word,singular}))
        if group not in groups:
            groups.append(group)
    return groups


def observations(row):
    """Estimate change between samples. This cannot infer motion direction."""
    samples = json.loads(row['samples'])
    for i,sample in enumerate(samples):
        others = samples[max(0,i-1):i] + samples[i+1:i+2]
        if others:
            change = sum((int(sample['hash'],16)^int(s['hash'],16)).bit_count()
                         for s in others)/len(others)
            if change <= 6:
                sample['tags']['steady'] = .65
            elif change >= 23:
                sample['tags']['dynamic'] = .65
    return samples


def features(sample):
    tags = dict(sample['tags'])
    if sample['faces']:
        tags['face'] = 1
        if sample['faces'] == 2:
            tags['pair'] = 1
    if sample.get('close'):
        tags['close'] = 1
    elif tags.get('outdoor',0) > .4 and not sample['faces']:
        tags['wide'] = .65
    if sample['light'] < .28:
        tags['dark'] = 1
    if sample['light'] > .62:
        tags['bright'] = 1
    return tags


def identity(row, sample):
    raw = json.dumps([row['path'],row['stamp'],row['version'],sample['time']])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def vote(db, uid, choice):
    if choice not in ('keep','retained','reject','forget'):
        raise ValueError('Unknown choice')
    with closing(connect(db)) as con, con:
        if choice == 'forget':
            con.execute('DELETE FROM votes WHERE id=?',(uid,))
            return
        for row in con.execute('SELECT * FROM clips'):
            for sample in observations(row):
                if identity(row,sample) == uid and stamp(Path(row['path'])) == row['stamp']:
                    con.execute('REPLACE INTO votes VALUES(?,?,?)',
                                (uid,choice,json.dumps(features(sample))))
                    return
        raise ValueError('Unknown or stale selection')


def search(db, query, seconds, context=None, limit=10, horizontal=False, fps=None, ai_only=False, survey=False, pool=False):
    if not math.isfinite(seconds) or seconds <= 0 or limit < 1:
        raise ValueError('Need positive seconds and limit')
    context = context or {}
    used = set(context.get('used',[]))
    parts = re.split(r'\b(?:without|exclude|excluding|no)\b',query.lower(),maxsplit=1)
    wanted, avoid = terms(parts[0]), terms(parts[1] if len(parts)>1 else '')
    requested = [g for g in wanted if g & ai.LABELS]
    combine = any if re.search(r'\bor\b',parts[0]) else all
    with closing(connect(db)) as con:
        evidence = ai.cached(con)
        broad = {}
        if survey and not ai_only:
            import broll_survey
            broad = broll_survey.cached(con)
        rows = {r['path']:r for r in con.execute('SELECT * FROM clips ORDER BY path')}
        votes = {v['id']:v for v in con.execute('SELECT * FROM votes')}
    taste = {}
    for v in votes.values():
        for k,w in json.loads(v['tags']).items():
            taste[k] = taste.get(k,0) + (w if v['choice'] in ('keep','retained') else -w)
    neighbors = []
    for n in context.get('neighbors',[]):
        path = Path(n['path'])
        if str(path) in rows and path.is_file() and stamp(path)==rows[str(path)]['stamp']:
            neighbors.append(rows[str(path)])
    refs = [s for row in neighbors for s in observations(row)]
    light = sum(s['light'] for s in refs)/len(refs) if refs else None
    surrounding = {k for s in refs for k,w in features(s).items() if w>.4}
    candidates = []
    for path, row in rows.items():
        p = Path(path)
        if path in used or not p.is_file() or stamp(p) != row['stamp']:
            continue
        rate = row['fps']
        count = max(1,round(seconds*rate))
        if count > row['frames'] or (fps and abs(rate-fps)>.001):
            continue
        locations = set(re.findall('[a-z]+',str(p.parent).lower()))
        for sample in observations(row):
            if horizontal and not sample.get('horizontal'):
                continue
            uid = identity(row,sample)
            choice = votes[uid]['choice'] if uid in votes else None
            if choice == 'reject':
                continue
            start = max(0,min(row['frames']-count,round(sample['time']*rate)-count//2))
            exact = (uid,start,start+count)
            labels = evidence.get(exact,[])
            cues = broad.get(path,[]) if exact not in evidence else []
            available = labels or cues
            if ai_only and not labels:
                continue
            if requested and not combine(g.intersection(available) for g in requested):
                continue
            tags = features(sample)
            tags.update(dict.fromkeys(cues,.65))
            tags.update(dict.fromkeys(labels,1))
            if any(max((tags.get(k,0) for k in group),default=0)>=.15 for group in avoid):
                continue
            hits = {k:w for group in wanted for k in group
                    if (w:=tags.get(k,.55 if k in locations else 0)) >= .15}
            if wanted and not hits:
                continue
            relevance = sum(max((hits.get(k,0) for k in group),default=0) for group in wanted)
            affinity = sum(w*max(-1,min(1,taste.get(k,0))) for k,w in tags.items())
            personal = .22*(choice in ('keep','retained')) + .12*math.tanh(affinity)
            match = 0
            if refs:
                match = .16*(1-abs(sample['light']-light)) + .14*max(
                    (tags.get(k,0) for k in surrounding),default=0)
            if cues and requested and sample['faces']:
                relevance += .16 + .08*bool(sample.get('close'))
            candidates.append(dict(ai_labels=labels,survey_labels=cues,id=uid,path=path,fps=rate,frames=row['frames'],
                **{'in':start,'out':start+count}, time=sample['time'],hash=sample['hash'],
                tags=sorted(tags,key=tags.get,reverse=True)[:8],hits=sorted(hits),
                score=round(relevance+match+personal,4),context=round(match,4),
                personal=round(personal,4),stamp=row['stamp']))
            if pool:
                candidates[-1].update(strengths=tags,light=sample['light'],faces=sample['faces'],
                                      horizontal=sample.get('horizontal'))
    if pool:
        return candidates
    result = []
    for item in sorted(candidates,key=lambda x:-x['score']):
        if any(item['path']==r['path'] or
               (int(item['hash'],16)^int(r['hash'],16)).bit_count()<=4 for r in result):
            continue
        result.append(item)
        if len(result)>=limit:
            break
    return result


def proof(rows, sheet, ai_db=None):
    """Decode originals and check timing. Never infer editability from a proxy."""
    import av
    from PIL import Image, ImageDraw
    if not 1 <= len(rows) <= 30:
        raise ValueError('Select 1–30 candidates')
    board = Image.new('RGB',(720,160*len(rows)),'#151617')
    draw = ImageDraw.Draw(board)
    checked, images = [], []
    for j,row in enumerate(rows):
        path = Path(row['path'])
        start, end, fps = row['in'],row['out'],row['fps']
        why = 'unverified'
        try:
            if stamp(path)!=row['stamp'] or not 0<=start<end<=row['frames']:
                raise ValueError('changed or invalid range')
            with av.open(str(path)) as media:
                s = media.streams.video[0]
                if (not s.average_rate or abs(float(s.average_rate)-fps)>.001
                        or s.frames!=row['frames'] or s.start_time not in (0,None)):
                    raise ValueError('verify cadence or length manually')
                s.codec_context.thread_type = 'AUTO'
                media.seek(int(start/fps/s.time_base),stream=s)
                targets = [start,(start+end)//2,end-1]
                points = [start+round(i*(end-start-1)/5) for i in range(6)] if ai_db else []
                pictures = []
                expected = start
                for frame in media.decode(s):
                    pos = frame.pts*s.time_base*s.average_rate
                    if pos < start-.5:
                        continue
                    if abs(pos-expected)>.05:
                        raise ValueError('nonuniform timestamps')
                    if expected in points:
                        pictures.append(frame.to_image(width=320,height=max(1,round(320*frame.height/frame.width))))
                    if expected in targets:
                        pic = frame.to_image(width=240,height=135)
                        board.paste(pic,(240*targets.index(expected),j*160))
                    expected += 1
                    if expected==end:
                        break
                if expected!=end:
                    raise ValueError('short source')
                if ai_db:
                    if len(pictures)!=6:
                        raise ValueError('Need six distinct frames')
                    images.append(ai.grid(pictures))
                checked.append(dict(row,checked=True))
                why = 'CFR'
        except (OSError,ValueError,av.error.FFmpegError) as exc:
            why = 'HOLD '+str(exc)
        draw.text((5,j*160+138),f"{j}   {row['id']}   [{start}, {end})   {why}",fill='white')
    with sheet.open('xb') as out:
        board.save(out,'JPEG',quality=88)
    if ai_db:
        from qwen_review import infer
        print(json.dumps(ai.annotate(ai_db,checked,images,infer)),file=sys.stderr)
    return checked


def main():
    from broll_resolve import context_script, audition_script
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('db',type=Path)
    sub = parser.add_subparsers(dest='cmd',required=True)
    scan = sub.add_parser('index')
    scan.add_argument('root',type=Path)
    scan.add_argument('--inventory',type=Path)
    scan.add_argument('--previews',type=Path)
    bulk = sub.add_parser('survey',help='Run local AI on existing timed previews')
    for key in ('root','inventory','previews'):
        bulk.add_argument(key,type=Path)
    bulk.add_argument('--batch-size',type=int,default=16)
    ctx = sub.add_parser('context')
    ctx.add_argument('root',type=Path)
    ctx.add_argument('frame',type=int)
    nominate = sub.add_parser('nominate')
    nominate.add_argument('--brief',default='')
    nominate.add_argument('--project')
    nominate.add_argument('--context',type=Path)
    nominate.add_argument('--seconds',type=float,default=2)
    nominate.add_argument('--limit',type=int,default=15)
    nominate.add_argument('--horizontal',action='store_true')
    nominate.add_argument('--fps',type=float)
    find = sub.add_parser('find')
    find.add_argument('query')
    find.add_argument('--context',type=Path)
    find.add_argument('--seconds',type=float,default=2)
    find.add_argument('--limit',type=int,default=10)
    find.add_argument('--horizontal',action='store_true')
    find.add_argument('--survey',action='store_true',help='Include unlocalized clip-level leads')
    find.add_argument('--ai-only',action='store_true')
    find.add_argument('--fps',type=float)
    review = sub.add_parser('proof')
    review.add_argument('--ai',action='store_true')
    review.add_argument('rows',type=Path)
    review.add_argument('sheet',type=Path)
    dismiss = sub.add_parser('dismiss')
    dismiss.add_argument('id')
    dismiss.add_argument('start',type=int)
    dismiss.add_argument('end',type=int)
    dismiss.add_argument('label',choices=sorted(ai.LABELS))
    feedback = sub.add_parser('vote')
    feedback.add_argument('id')
    feedback.add_argument('choice',choices=['keep','retained','reject','forget'])
    draft = sub.add_parser('audition')
    draft.add_argument('context',type=Path)
    draft.add_argument('rows',type=Path)
    draft.add_argument('name')
    draft.add_argument('ids',nargs='*')
    draft.add_argument('--selects',action='store_true')
    draft.add_argument('--notes',type=Path)
    draft.add_argument('--report',type=Path)
    draft.add_argument('--sound',type=Path)
    args = parser.parse_args()
    if args.cmd not in ('index','context') and not args.db.is_file():
        parser.error('Index this library first')
    if args.cmd=='index':
        result = index(args.db,args.root,args.inventory,args.previews)
    elif args.cmd=='survey':
        import os
        from qwen_model import HOME
        python = HOME/'env/bin/python'
        if not python.is_file():
            parser.error('Set up local Qwen first. See docs/scout.md')
        os.execv(python,[str(python),'-B',str(Path(__file__).with_name('broll_survey.py')),
                         str(args.db),str(args.root),str(args.inventory),str(args.previews),
                         '--batch-size',str(args.batch_size)])
    elif args.cmd=='context':
        print(context_script(args.frame,args.root.resolve()))
        return
    elif args.cmd=='nominate':
        import nomination
        context = json.loads(args.context.read_text()) if args.context else None
        result = nomination.nominate(args.db,args.brief,context,args.limit,args.seconds,args.horizontal,args.fps)
        if args.project:
            from travel_agent import Run
            run = Run(Path.home()/'Movies'/'TravelAgent',args.project)
            nomination.bind(run.dir,args.db,args.brief,args.context,limit=args.limit,
                            seconds=args.seconds,horizontal=args.horizontal,fps=args.fps)
    elif args.cmd=='find':
        context = json.loads(args.context.read_text()) if args.context else None
        result = search(args.db,args.query,args.seconds,context,args.limit,args.horizontal,args.fps,args.ai_only,args.survey)
    elif args.cmd=='dismiss':
        ai.dismiss(args.db,args.id,args.start,args.end,args.label)
        return
    elif args.cmd=='vote':
        vote(args.db,args.id,args.choice)
        return
    elif args.cmd=='proof':
        rows = json.loads(args.rows.read_text())
        result = proof(rows['rows'] if isinstance(rows,dict) else rows,args.sheet,args.db if args.ai else None)
    else:
        ctx = json.loads(args.context.read_text())
        rows = json.loads(args.rows.read_text())
        checked = {r['id']:r for r in rows}
        from nomination import selects
        from editorial import plan, mix
        if args.ids or args.selects:
            if args.notes or args.report or args.sound or (args.ids and args.selects):
                parser.error('Use either a scene, explicit IDs or --selects')
            ordered = [checked[i] for i in args.ids] if args.ids else selects(list(checked.values()))
        else:
            notes = json.loads(args.notes.read_text()) if args.notes else None
            report = plan(rows,notes)
            ordered = report['shots']
        script = audition_script(ordered,args.name,ctx['project'],ctx['timeline'],args.sound)
        if args.report:
            with args.report.open('x') as f:
                json.dump(report,f,indent=2)
        if args.sound:
            mix(report,args.sound)
        print(script)
        return
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
