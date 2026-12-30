"""Rank local shot candidates, keeping nominations distinct from edit decisions."""
from collections import Counter
from contextlib import closing
import json
from pathlib import Path

import broll

ROLES = {
    'establishing': 'wide cityscape mountain beach skyline landscape',
    'action': 'cooking pouring dancing eating lifting_food feeding walking running playing drinking serving',
    'detail': 'food dish bowl plate utensil flower drink hands hand sign tableware chopsticks drinking_glass coffee lifting_food',
    'reaction': 'smiling laughing waving hugging crying raised_eyebrows frowning holding_hands',
    'transition': 'road street train walking automobile stairs vehicle bridge sunset dynamic',
}
REACTIONS = set(ROLES['reaction'].split())


def rank(row, groups):
    tags = row.pop('strengths')
    cues = set(row['ai_labels'] or row['survey_labels'])
    emotional = bool(cues & REACTIONS)
    motion = max(tags.get('dynamic',0),tags.get('steady',0),
                 .8 if cues - REACTIONS else 0)
    handles = min(row['in'],row['frames']-row['out'])/row['fps']
    # Screening only. A headroom estimate cannot certify exposure or focus.
    light = row.pop('light')
    quality = .6*min(1,min(light,1-light)*6)+.4*min(1,handles*4)
    story = sum(max((tags.get(t,0) for t in g),default=0) for g in groups)
    parts = dict(story=min(1,story),emotion=float(emotional)*(.65+.35*bool(row['faces'])),
                 composition=max(tags.get('wide',0),tags.get('close',0),.5*bool(row['faces'])),
                 motion=motion,quality=quality,continuity=min(1,row['context']/.3))
    row['breakdown'] = {k:round(v,3) for k,v in parts.items()}
    row['roles'] = {role:round(max(tags.get(k,0) for k in keys.split()),3)
                    for role,keys in ROLES.items()}
    row['score'] = round(20*parts['story']+12*parts['emotion']+10*parts['composition']
                         +10*motion+15*quality+13*parts['continuity']+25*row['personal'],2)
    return row


def choose(rows, limit):
    """Assign scarce roles first, rotating through alternatives without repeating sources."""
    chosen = []
    order = sorted(ROLES,key=lambda role:sum(r['roles'][role]>=.4 for r in rows))
    choices = {role:sorted((r for r in rows if r['roles'][role]>=.4),
                           key=lambda r:r['score']+20*r['roles'][role],reverse=True)
               for role in order}
    while len(chosen)<limit:
        before = len(chosen)
        for role in order:
            for r in choices[role]:
                if any(p['path']==r['path'] or
                       (int(p['hash'],16)^int(r['hash'],16)).bit_count()<=4 for p in chosen):
                    continue
                chosen.append(dict(r,role=role,editorial=round(r['score']+20*r['roles'][role],2)))
                break
            if len(chosen)>=limit:
                break
        if before==len(chosen):
            break
    return sorted(chosen,key=lambda r:list(ROLES).index(r['role']))


def nominate(db, brief='', context=None, limit=15, seconds=2, horizontal=False, fps=None):
    if not Path(db).is_file() or not 1<=limit<=30:
        raise ValueError('Need an existing library and 1–30 candidates')
    with closing(broll.connect(db)) as con:
        paths = {r['path'] for r in con.execute('SELECT path FROM clips')}
    groups = broll.terms(brief)
    rows = [rank(r,groups) for r in broll.search(db,'',seconds,context,
            horizontal=horizontal,fps=fps,survey=True,pool=True)]
    selected = choose(rows,limit)
    counts = Counter(r['role'] for r in selected)
    return dict(indexed=len(paths),used=len(paths.intersection((context or {}).get('used',[]))),
                eligible=len({r['path'] for r in rows}),coverage=dict(counts),
                gaps=[k for k in ROLES if not counts[k]],rows=selected)


def selects(rows,limit=10):
    """Keep checked moments, preserving role balance at one source rate."""
    ready = [r for r in rows if r.get('checked') and 'role' in r]
    if not ready:
        return []
    groups = {}
    for row in ready:
        groups.setdefault(round(row['fps'],2),[]).append(row)
    options = [choose(items,limit) for items in groups.values()]
    return max(options,key=lambda rs:(len({r['role'] for r in rs}),len(rs),
                                      sum(r['editorial'] for r in rs)))


def bind(directory, db, brief, context, **options):
    from travel_agent import save
    if not (directory/'journal.json').is_file():
        raise ValueError('Start a project journal before linking footage')
    save(directory/'nomination.json',dict(db=str(Path(db).resolve()),brief=brief,options=options,
         context=str(Path(context).resolve()) if context else None))


def packet(directory, brief):
    link = directory/'nomination.json'
    if not link.exists():
        return dict(action='Link an authorized library with broll nominate --project before shot selection')
    info = json.loads(link.read_text())
    if not Path(info['db']).is_file() or (info['context'] and not Path(info['context']).is_file()):
        return dict(action='Reconnect the local library or refresh the edit snapshot')
    context = json.loads(Path(info['context']).read_text()) if info['context'] else None
    report = nominate(info['db'],info['brief'] or brief,context,**info.get('options',{}))
    report['next_edit'] = ('Check purpose and five-shot coverage. Protect reactions, compare holds, '
                           'inserts and replacements in Rule of Six order, review sound bridges '
                           'and confirm visual callbacks before the default scene audition.')
    report['shortlist'] = [(r['role'],r['id']) for r in report.pop('rows')]
    return report
