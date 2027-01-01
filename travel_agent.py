"""CineGabAI • Cinematic travel editing and project review in Codex."""
import argparse
import color_pipeline
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
PHASES = {
    'brief': ('cinematic-travel-director', 'Confirm source, scope, constraints and protected moments.'),
    'discover': ('footage-intelligence travel-creative-director', 'Inspect scoped evidence. Compare three openings and payoffs.'),
    'shape': ('cinematic-story-editor visual-continuity-director', 'Choose and explain the story, source ranges, geography and continuity risks.'),
    'spot': ('music-supervisor cinematic-composer rhythm-editor', 'Map licensed music or an original score, phrase anchors, voice windows and protected frames.'),
    'edit': ('resolve-timeline-editor cinematic-effects-director cinematic-fusion-director', 'Build an isolated version. Compare clean and motivated changes. Verify cuts and timing. Keep transitions editable with Edit tools or source-linked Fusion nodes. Rendered inserts require explicit approval.'),
    'finish': ('resolve-colorist cinematic-look-director travel-motion-designer cinematic-sound-designer', 'On locked picture follow pipeline.md. Detect camera profiles, verify CSTs, balance, expose and match to a lighting anchor before styling. Require pipeline.py check --batch look against the matched control after each LUT, look or trim. Recheck exposure, shadows, highlights, neutral RGB, skin and shot matching across all cuts and returning scenes. Hold unresolved flags. Record timecodes and a playback verdict across cuts. Check titles and sound. Make a proof.'),
    'review': ('cinematic-critic', 'Scan all proofs. For stereo, run critic then verdict per docs/av-review.md. Require independent monitored playback. Cite timecodes, defects and evidence. Revise, pass or stop.'),
    'deliver': ('delivery-supervisor', 'Verify final files with playback.py and watch in real time with sound where present. Record deliver with --output for each proof in order and --monitored. Report recovery path, remaining limitations and restore the user view.'),
}
ORDER = list(PHASES)
TERMINAL = {'done', 'blocked'}

def validate(frames, rows):
    end = 0
    for rec, src, count, zoom in rows:
        if (any(type(i) is not int for i in (rec, src, count)) or
                rec < end or src < 0 or count <= 0 or max(rec, src)+count > frames
                or not 1 <= zoom <= 1.5):
            raise ValueError('Invalid or overlapping insert')
        end = rec + count

def save(path, data):
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as f:
        json.dump(data, f, indent=2)
    os.replace(f.name, path)

class Run:
    def __init__(self, home, name):
        if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}', name):
            raise ValueError('Use a short project slug')
        self.home = Path(home)
        self.dir = self.home / name
        self.state = self.dir / 'journal.json'
        self.profile = self.home / 'preferences.json'

    def start(self, brief, scope):
        if not brief.strip() or scope not in ('plan','edit'):
            raise ValueError('Missing brief or scope')
        self.dir.mkdir(mode=0o700, parents=True)
        save(self.state, dict(brief=brief, scope=scope, phase='brief', revision=0, log=[]))

    def taste(self):
        return json.loads(self.profile.read_text()) if self.profile.exists() else []

    def prefer(self, text):
        choices = self.taste()
        if not text.strip():
            raise ValueError('Empty preference')
        if text not in choices:
            save(self.profile, choices+[text])

    def offer_path(self, pair):
        if not re.fullmatch('[a-z0-9-]{1,48}',pair):
            raise ValueError('Invalid pair')
        return self.dir/f'pair-{pair}.json'

    def offer(self, pair, feature, a, b):
        if not re.fullmatch('[a-z][a-z-]{0,31}',feature) or not a.strip() or not b.strip() or (
                a.lower().strip()==b.lower().strip() or max(len(a),len(b))>80):
            raise ValueError('Specify one contrast with two short distinct labels')
        with self.offer_path(pair).open('x') as f:
            json.dump([feature,a,b],f)

    def pick(self, pair, choice):
        topic,a,b = json.loads(self.offer_path(pair).read_text())
        alternatives = {'A':(a,b), 'B':(b,a), 'tie':('','')}
        self.vote(topic,*alternatives[choice])

    def vote(self, topic, winner, loser):
        """One user choice per project and dimension. Empty pair retracts it."""
        if not self.state.is_file() or not re.fullmatch('[a-z][a-z-]{0,31}',topic):
            raise ValueError('Expected existing project and short feature name')
        pair = [v.strip().lower() for v in (winner,loser)]
        if any(pair) and (not all(pair) or pair[0]==pair[1] or max(map(len,pair))>80):
            raise ValueError('Expected two different short alternatives')
        path = self.home/'choices.json'
        with (self.home/'.choices.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = json.loads(path.read_text()) if path.exists() else {}
            choices = data.setdefault(self.dir.name,{})
            if any(pair):
                choices[topic] = pair
            else:
                choices.pop(topic,None)
            save(path,data)

    def learned(self):
        from collections import Counter
        path = self.home/'choices.json'
        if not path.exists():
            return []
        scores = Counter()
        for project in json.loads(path.read_text()).values():
            for topic, pair in project.items():
                key = (topic,*sorted(pair))
                scores[key] += 1 if pair[0]==key[1] else -1
        return [dict(feature=t, favor=a if n>0 else b, over=b if n>0 else a, margin=abs(n))
                for (t,a,b),n in sorted(scores.items(), key=lambda z:-abs(z[1]))
                if abs(n)>=2][:6]

    def scan(self, paths, picture_only=False):
        from av_critic import inspect, compact
        packet = self.next()
        if packet['phase']!='review' or not paths:
            raise ValueError('Scan all proofs at review')
        reports = [inspect(p, picture_only=picture_only) for p in paths]
        if len({r['file'] for r in reports}) != len(paths):
            raise ValueError('Duplicate proof')
        with (self.dir/'.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = json.loads(self.state.read_text())
            if state['phase'] != 'review' or state['revision'] != packet['revision']:
                raise ValueError('Stale scan')
            save(self.dir/f"av-{packet['revision']}.json", reports)
        return [compact(r) for r in reports]

    def verify_scan(self, revision):
        import hashlib
        path = self.dir/f'av-{revision}.json'
        if not path.is_file():
            raise ValueError('Scan this revision before passing review')
        reports = json.loads(path.read_text())
        if not reports:
            raise ValueError('No reviewed proofs')
        for proof in reports:
            with open(proof['file'],'rb') as f:
                if hashlib.file_digest(f,'sha256').hexdigest()!=proof['sha256']:
                    raise ValueError('Proof changed after scan')
        return path.name

    def verify_review(self, revision):
        from independent_critic import require_pass
        name = self.verify_scan(revision)
        reports = json.loads((self.dir/name).read_text())
        if all(r.get('picture_only') is True for r in reports):
            return name
        return name + ' ' + require_pass(self, revision)

    def next(self):
        s = json.loads(self.state.read_text())
        s.pop('branding', None)  # Ignore retired placement settings in older journals.
        log = s.pop('log')
        if log and len(log[-1]['evidence'].encode()) > 800:
            log[-1]['evidence'] = (log[-1]['evidence'].encode()[:700].decode(errors='ignore')
                                   + ' … read complete evidence in journal before proceeding')
        roles, goal = PHASES.get(s['phase'], ('','Stop and report.'))
        if s['phase']=='brief' and re.search(
                r'\b(?:visual learning|learn from (?:this |the )?reference|reference (?:video|clip|edit)|reuse learned transitions?)\b|'
                r'https://(?:[\w-]+\.)*(?:youtube\.com|youtu\.be|instagram\.com|tiktok\.com)/',
                s['brief'], re.I):
            roles += ' cinematic-reference-scout'
        if s['phase']=='brief' and re.search(r'\b(typography|typefaces?|fonts?|titles?|lettering)\b',s['brief'],re.I):
            roles += ' cinematic-typography-director'
        if s['phase']=='brief' and re.search(r'\b(hyperframes|film burns?|light leaks?|memory collages?|animated (?:routes?|maps?)|procedural shaders?|subject masks?|transition preferences?|effect repetition)\b',s['brief'],re.I):
            roles += ' cinematic-hyperframes'
        if s['phase']=='brief' and re.search(
                r'\b(?:fusion|transitions?|(?:grid|tile)[- ]wipes?|frozen[- ]cutouts?|subject[- ]flicker|speed[- ]ramps?|(?:vertical[- ])?strip[- ]reveals?|(?:synchronized )?tile[- ]wipes?|native (?:effects?|transitions?)|triptych|memory mosaic|subject (?:carry|prelap)|silhouette reveal|motion smear|nested window|nine-shot burst|burst to stillness)\b',
                s['brief'],re.I):
            roles += ' cinematic-fusion-director'
        if s['phase'] in ('discover','shape','edit') or (
                s['phase'] in ('brief','spot') and (self.dir/'nomination.json').exists()):
            from nomination import packet
            s['nominations'] = packet(self.dir,s['brief'])
        if s['phase']=='finish':
            s['color']=color_pipeline.summary(self)
            goal += ' Follow docs/color-controller.md. Resume from color.next and verify every clip before recording finish.'
        return dict(s, skills=roles.split(), goal=goal, taste=[] if s['phase']=='review' else self.taste(),
                    learned=[] if s['phase']=='review' else self.learned(),
                    last=log[-1:] if s['phase']!='review' else [],
                    checkpoint=len(log), journal=str(self.state))

    def verify_delivery(self, revision, outputs, monitored):
        self.verify_review(revision)
        if not outputs or not monitored:
            raise ValueError("Delivery requires --output per proof and real-time playback (--monitored)")
        proofs = json.loads((self.dir/f'av-{revision}.json').read_text())
        if len(outputs) != len(proofs) or len({Path(p).resolve() for p in outputs}) != len(outputs):
            raise ValueError("Supply one distinct output per reviewed proof in scan order")
        from playback import verify
        reports = [verify(path, proof['fps'], proof['frames'], proof['file'],
                          picture_only=proof.get('picture_only', False))
                   for path, proof in zip(outputs, proofs)]
        self.verify_scan(revision)
        name = f'playback-{revision}.json'
        save(self.dir/name, reports)
        return name

    def step(self, phase, note, decision='', checkpoint=None, *, outputs=None, monitored=False):
        with (self.dir/'.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            s = json.loads(self.state.read_text())
            if (s['phase']!=phase or phase in TERMINAL or not note.strip() or
                    checkpoint is not None and checkpoint!=len(s['log'])):
                raise ValueError('Stale phase, terminal state or empty evidence')
            if phase in ('finish','deliver') or (phase=='review' and decision=='pass'):
                color_pipeline.require_ready(self)
            if phase=='review':
                if decision not in ('pass','revise','stop'):
                    raise ValueError('Explicit review decision required')
                target = 'blocked'
                if decision=='pass':
                    note += ' [' + self.verify_review(s['revision']) + ']'
                    target='deliver'
                elif decision=='revise' and s['revision']<2:
                    s['revision']+=1
                    target='edit'
            elif decision:
                raise ValueError('Only review accepts a decision')
            elif phase=='deliver':
                evidence = self.verify_delivery(s['revision'], outputs, monitored)
                note += f' [monitored, {evidence}]'
                target='done'
            elif (phase=='spot' and s['scope']=='plan'):
                target='done'
            else:
                target=ORDER[ORDER.index(phase)+1]
            s['log'].append(dict(phase=phase, evidence=note, decision=decision))
            s['phase']=target
            save(self.state,s)

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project')
    sub=parser.add_subparsers(dest='action',required=True)
    start=sub.add_parser('start')
    start.add_argument('brief')
    start.add_argument('--edit',action='store_true')
    sub.add_parser('next')
    sub.add_parser('run')
    sub.add_parser('prefer').add_argument('preference')
    critic=sub.add_parser('critic')
    critic.add_argument('--model',default=os.environ.get('CINEGABAI_CRITIC_MODEL','qwen'))
    critic.add_argument('--color-source',type=Path,action='append',
                        help='Aligned ungraded reference, once per proof in scan order')
    critic.add_argument('--pin',default=os.environ.get('CINEGABAI_CRITIC_PIN'))
    sub.add_parser('verdict').add_argument('file',type=Path)
    scan=sub.add_parser('scan')
    scan.add_argument('--picture-only',action='store_true',help='Require silent video-only grading proofs')
    scan.add_argument('proofs',nargs='+')
    offer=sub.add_parser('offer')
    for field in ('pair','feature','a','b'):
        offer.add_argument(field)
    pick=sub.add_parser('pick')
    pick.add_argument('pair')
    pick.add_argument('choice',choices=['A','B','tie'])
    vote=sub.add_parser('choice')
    vote.add_argument('feature')
    vote.add_argument('selected')
    vote.add_argument('rejected')
    sub.add_parser('forget').add_argument('feature')
    step=sub.add_parser('record')
    step.add_argument('--output', action='append', type=Path, help='Final file per proof in scan order')
    step.add_argument('--monitored', action='store_true', help='Confirm full real-time playback of final outputs with audio where present')
    step.add_argument('checkpoint',type=int)
    step.add_argument('phase',choices=PHASES)
    step.add_argument('note')
    step.add_argument('decision',nargs='?',default='')
    color=sub.add_parser('color', help='Offline grading evidence and resume dashboard')
    color.add_argument('operation',choices=color_pipeline.ACTIONS)
    color.add_argument('file',type=Path,nargs='?')
    color.add_argument('--at',help='REVISION:VERSION from color status')
    args=parser.parse_args()
    run=Run(Path.home()/'Movies'/'TravelAgent',args.project)
    if args.action=='color':
        try:
            print(json.dumps(color_pipeline.command(run,args)))
        except (KeyError,ValueError,OSError,TypeError) as error:
            parser.error(str(error))
        return 0
    if args.action=='start':
        run.start(args.brief,'edit' if args.edit else 'plan')
    if args.action=='prefer':
        run.prefer(args.preference)
    if args.action in ('critic','verdict'):
        import independent_critic as critic
        try:
            result = (critic.prepare(run,args.model,args.pin,args.color_source) if args.action=='critic'
                      else critic.verdict(run,json.loads(args.file.read_text())))
        except (ValueError,OSError,subprocess.SubprocessError) as error:
            parser.error(str(error))
        print(json.dumps(result))
        return 0
    if args.action=='scan':
        print(json.dumps(run.scan(args.proofs,args.picture_only)))
        return 0
    if args.action=='offer':
        run.offer(args.pair,args.feature,args.a,args.b)
    if args.action=='pick':
        run.pick(args.pair,args.choice)
    if args.action=='choice':
        run.vote(args.feature,args.selected,args.rejected)
    if args.action=='forget':
        run.vote(args.feature,'','')
    if args.action=='record':
        if args.phase != 'deliver' and (args.output or args.monitored):
            parser.error('Playback flags apply only to delivery')
        try:
            run.step(args.phase,args.note,args.decision,args.checkpoint,
                     outputs=args.output, monitored=args.monitored)
        except (ValueError, OSError) as error:
            parser.error(str(error))
    packet=run.next()
    if args.action=='run' and packet['phase'] not in TERMINAL:
        prompt=(ROOT/'agent.md').read_text()+'\nProject slug '+args.project+'\n'+json.dumps(packet)
        return subprocess.call(['codex',prompt],cwd=ROOT)
    print(json.dumps(packet,ensure_ascii=False))

if __name__=='__main__':
    sys.exit(main())
