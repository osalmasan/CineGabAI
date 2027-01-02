"""CineGabAI • Cinematic travel editing and project review in Codex."""
import argparse
import color_pipeline
import resolve_edition as editions
import fcntl
import json
import os
from pathlib import Path
import music_cut
import re
import subprocess
import sys
import tempfile
import time
from creative_profile import Profile, DOMAINS, KINDS, measure

ROOT = Path(__file__).resolve().parent
PHASES = {
    'brief': ('cinematic-travel-director', 'Confirm source, scope, constraints and protected moments.'),
    'discover': ('footage-intelligence travel-creative-director', 'Inspect scoped evidence. Compare three openings and payoffs.'),
    'shape': ('cinematic-story-editor visual-continuity-director', 'Choose and explain the story, source ranges, geography and continuity risks.'),
    'spot': ('music-supervisor cinematic-composer rhythm-editor', 'Map licensed music or an original score, phrase anchors, voice windows and protected frames.'),
    'edit': ('resolve-timeline-editor cinematic-effects-director cinematic-fusion-director', 'Build an isolated version. Use Run.workflow per docs/adaptive-workflow.md for revisions. Prefer tracked Power Windows for local corrections and Polygons for simple cutouts. For precise isolation run docs/adaptive-isolation.md. Follow the Resolve edition packet for failed tracking. Compare clean and motivated changes. Verify cuts and timing. For tracked composites record edit with --tracked and prepare tracking sidecars per the tracking reference. Keep transitions editable with Edit tools or source-linked Fusion nodes. Rendered inserts require explicit approval.'),
    'finish': ('resolve-colorist cinematic-look-director cinematic-style-learner travel-motion-designer cinematic-sound-designer', 'On locked picture follow pipeline.md. Detect camera profiles, verify CSTs, balance, expose and match to a lighting anchor before styling. Read scope_review at each checkpoint. Use color curves and color trial for creative curve decisions. Require pipeline.py check --batch look against the matched control after each LUT, look or trim. Recheck exposure, shadows, highlights, neutral RGB, skin and shot matching across all cuts and returning scenes. Hold unresolved flags. Record timecodes and a playback verdict across cuts. Check titles and sound. Make a proof.'),
    'review': ('cinematic-critic', 'Scan all proofs. For stereo, use screen, reading, critic and verdict in order per docs/av-review.md. Require independent monitored playback. Cite timecodes, defects and evidence. Revise, pass or stop.'),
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
        self.creative = Profile(self.home, name)

    def edition(self, resolve=None):
        mode = json.loads(self.state.read_text()).get('edition') if self.state.exists() else None
        return editions.detect(mode, resolve)

    def set_edition(self, mode):
        if not self.state.exists() or mode not in editions.MODES:
            raise ValueError('Start a project and choose a supported Resolve mode')
        with (self.dir/'.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = json.loads(self.state.read_text())
            state['edition'] = mode
            save(self.state, state)

    def start(self, brief, scope, *, edition=None, editorial=False, music="location", sound_design=False, contract=None):
        if not brief.strip() or scope not in ('plan','edit'):
            raise ValueError('Missing brief or scope')
        if music not in music_cut.MODES or (music!="location" and not editorial):
            raise ValueError("Choose a supported music mode with --editorial")
        if sound_design and not editorial:
            raise ValueError("Sound design requires --editorial")
        import production
        required = production.contract(contract, editorial) if contract is not None else None
        self.dir.mkdir(mode=0o700, parents=True)
        save(self.state, dict(brief=brief, scope=scope, phase='brief', revision=0, log=[], started=time.time(), **({'contract':required} if required else {}),
                              edition=editions.detect(edition).mode, editorial=editorial, **({"sound_design":True} if sound_design else {}), **({"music":music} if music!="location" else {})))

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
        options = {}
        if packet.get('music'):
            options['music_story'] = json.loads(self.state.read_text())['story']
        if packet.get('sound_manifest'):
            options['sound_manifest'] = packet['sound_manifest']
            options['sound_story'] = json.loads(self.state.read_text())['story']
        state=json.loads(self.state.read_text())
        if state.get('transition_controls'):
            options.update(transition_story=state['story'],transition_manifest=state['transition_controls'])
        reports = [inspect(p, picture_only=picture_only, **options) for p in paths]
        if len({r['file'] for r in reports}) != len(paths):
            raise ValueError('Duplicate proof')
        with (self.dir/'.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = json.loads(self.state.read_text())
            if (state['phase'] != 'review' or state['revision'] != packet['revision']
                    or len(state['log']) != packet['checkpoint'] or (self.dir/'recovering.json').exists()):
                raise ValueError('Stale scan')
            if state.get('contract'):
                from color_consistency import reviewed
                reviewed(color_pipeline.locked(self),reports)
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
        state = json.loads(self.state.read_text())
        if state.get('editorial') or state.get('contract'):
            from color_consistency import reviewed
            reviewed(color_pipeline.locked(self), reports)
        if state.get('transition_plan'):
            from transitions import validate as validate_transitions
            validate_transitions(state['story'],state['transition_controls'],sound=state.get('sound_manifest'))
            if not all(r.get('transitions',{}).get('passed') and r['transitions']['plan']==state['transition_plan']['id'] for r in reports):
                raise ValueError('Transition proof missing or unresolved')
        if state.get('sound_manifest'):
            from sound_design import validate, digest
            path=Path(state['sound_manifest'])
            validate(state['story'],path)
            if digest(path)!=state['sound_hash'] or not all(
                r.get('design',{}).get('passed') and r['design']['manifest']==state['sound_hash'] for r in reports):
                raise ValueError('Review current stems and final mix')
        if state.get('music'):
            from story_cut import verify, picture
            verify(state['story'], picture(state['story']))
            if not all(p.get('music',{}).get('passed') for p in reports):
                raise ValueError('Resolve missing music events or recording sync before approval')
        for proof in reports:
            with open(proof['file'],'rb') as f:
                if hashlib.file_digest(f,'sha256').hexdigest()!=proof['sha256']:
                    raise ValueError('Proof changed after scan')
        return f"av-{revision}.json"

    def verify_review(self, revision):
        from independent_critic import require_pass
        name = self.verify_scan(revision)
        reports = json.loads((self.dir/name).read_text())
        if all(r.get('picture_only') is True for r in reports):
            from independent_critic import ledger
            if ledger(self)['open']:
                raise ValueError('Resolve audiovisual objections before approval')
            return name
        return name + ' ' + require_pass(self, revision)

    def workflow(self, project, timeline, *, resolve=None):
        from resolve_workflow import Workflow
        journal = json.loads(self.state.read_text())
        if journal['scope'] != 'edit' or journal['phase'] not in ('edit','finish'):
            raise ValueError('Open an authorized edit or finish phase first')
        caps = self.edition(resolve)
        if resolve is not None and caps.host != 'studio':
            raise ValueError('External Resolve editing unavailable. Use offline planning and manual steps.')

        def audit():
            if self.edition(resolve) != caps:
                raise ValueError('Resolve mode or capabilities changed. Replan the edit.')
            if resolve is None:
                if not caps.studio:
                    raise ValueError('Use offline planning or supply the verified Studio host.')
                return
            if caps.mode == 'portable':
                active = resolve.GetProjectManager().GetCurrentProject()
                cut = active.GetCurrentTimeline()
                if active.GetUniqueId() != project or cut.GetUniqueId() != timeline:
                    raise ValueError('Portable audit requires the authorized working copy')
                blocked = caps.inspect_timeline(cut)
                if blocked:
                    raise ValueError(f'Rebuild Studio dependencies on the working copy: {blocked}')

        return Workflow(self.dir, project, timeline, edition=caps, audit=audit)

    def next(self):
        s = json.loads(self.state.read_text())
        s.pop('branding', None)  # Ignore retired placement settings in older journals.
        log = s.pop('log')
        s.pop('started',None)
        if log:
            log[-1].pop('at',None)
        story = s.pop('story', None)
        s.pop('transition_controls',None)
        approved=s.pop('transition_plan',None)
        s.pop('story_history', None)
        if not s.get('editorial'):
            s.pop('editorial', None)
        elif story and s['phase'] != 'review':
            s['story_choice'] = dict(treatment=story['treatment'], frames=story['frames'],
                                     revision=story['spec']['revision'])
        if log and len(log[-1]['evidence'].encode()) > 800:
            log[-1]['evidence'] = (log[-1]['evidence'].encode()[:700].decode(errors='ignore')
                                   + ' … read complete evidence in journal before proceeding')
        roles, goal = PHASES.get(s['phase'], ('','Stop and report.'))
        if s['phase']=='brief' and re.search(
                r'\b(?:^tropical(?=[.!? ]*$)|(?:try|use|apply|preview|audition|compare|skip) (?:the )?tropical|'
                r'tropical (?:paradise|look|style|grade|colou?r ?grad(?:e|ing))|tropical[- ]v3|palm bay(?:.s)?(?:[- ]inspired)? (?:look|style|grade|tropical)|'
                r'learned (?:style|look)s?|(?:choose|compare|suggest|audition).{0,50}(?:looks?|grades?))\b',
                s['brief'], re.I):
            roles += ' cinematic-look-director'
            goal += ' Consult the optional learned style library. Never apply a suggestion automatically.'
        if s['phase']=='brief' and re.search(
                r'\b(?:color ?grading style|style learner|learned look|reference grade|'
                r'(?:study|learn|match|extract).{0,60}(?:grade|grading|palette|look|color style))\b',
                s['brief'], re.I):
            roles += ' cinematic-style-learner'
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
        if s['phase'] in ('edit','finish','review','deliver'):
            from production import adaptive
            s['adaptive'] = adaptive(self.dir)
            if s['adaptive']['pending']:
                goal = 'Hold. Reconcile or verify the pending batch before advancing.'
        if s['phase']=='review':
            s.pop('contract', None)
        if s['phase'] in ('shape','edit','finish'):
            from independent_critic import ledger, relocate
            issues={k:dict(v,current_frame=relocate(v,story)) for k,v in ledger(self)['open'].items()}
            if issues:s['objections']=issues
        if s['phase']=='finish':
            s['color']=color_pipeline.summary(self)
            goal += ' Follow docs/color-controller.md. Resume from color.next and verify every clip before recording finish.'
        if s['phase'] == 'review':
            s.pop('edition', None)
        else:
            caps = self.edition()
            s['resolve'] = caps.packet()
            if s['phase'] in ('edit','finish'):
                goal += (' Use a verified local Magic Mask version for complex failed isolation.'
                         if caps.choose('magic_mask') == 'magic_mask' else
                         ' Use tracked polygons and corrective keys for complex isolation.')
                if s['resolve']['automation'] == 'manual / offline':
                    goal += ' Prepare editable settings and manual steps. No external Resolve writes.'
                if caps.mode == 'portable':
                    goal += ' Audit existing effects and exported compositions for Studio dependencies.'
        if s.get('sound_design') and s['phase'] in ('brief','shape','finish'):
            if s['phase']!='finish':
                roles += ' cinematic-sound-designer'
            goal += ' Preserve stereo handles and follow docs/sound-design.md. Finish with --sound clean or a verified sound.json.'
        if s.get('music'):
            if s['phase'] in ('brief','shape'):
                roles += ' music-supervisor rhythm-editor'
                if s['music']=='original':
                    roles += ' cinematic-composer'
                goal += ' Pre-spot before picture approval using docs/music.md.'
            if s['phase']=='spot':
                goal += ' Confirm the exact approved sheet with --cues.'
            if story and s['phase'] in ('spot','edit','finish'):
                s['music_handoff'] = str(self.dir/f"music-{s['revision']}.json")
        if s.get('editorial'):
            if s['phase']=='shape':
                goal += ' Attach the verified story_cut report with --story.'
            if s['phase']=='edit':
                goal += ' Compare actual picture rows with --picture. Attach a new --story on revision.'
        if approved and s['phase']!='review':
            s['transition_id']=approved['id']
            if s['phase']=='finish':
                goal+=' Attach matching --transitions controls from docs/transitions.md.'
        if s['phase']=='edit' and s.get('editorial'):
            goal+=' For transitions attach --transition-plan per docs/transitions.md.'
        return dict(s, skills=roles.split(), goal=goal, taste=[] if s['phase']=='review' else self.taste(),
                    creative=self.creative.packet(s['phase']),
                    learned=[] if s['phase']=='review' else self.learned(),
                    last=log[-1:] if s['phase']!='review' else [],
                    checkpoint=len(log), journal=str(self.state))

    def verify_delivery(self, revision, outputs, monitored, tracked=False):
        self.verify_review(revision)
        if not outputs or not monitored:
            raise ValueError("Delivery requires --output per proof and real-time playback (--monitored)")
        proofs = json.loads((self.dir/f'av-{revision}.json').read_text())
        state=json.loads(self.state.read_text())
        targets=state.get('contract',{}).get('targets')
        if targets and len(proofs)==1:
            proofs=proofs*len(targets)
        if (targets and len(targets)!=len(outputs)) or len(outputs) != len(proofs) or len({Path(p).resolve() for p in outputs}) != len(outputs):
            raise ValueError("Supply one distinct output per reviewed proof in scan order")
        from playback import verify
        reports = [verify(path, proof['fps'], proof['frames'], proof['file'],
                          picture_only=proof.get('picture_only', False), tracked=tracked,
                          target=targets[i] if targets else None, sdr=bool(state.get('editorial')))
                   for i,(path, proof) in enumerate(zip(outputs, proofs))]
        state=json.loads(self.state.read_text())
        if not targets:
            from production import propose
            expected=propose(state['brief'])['targets'][0]
            if expected['width'] and any(any(r['actual'][k]!=expected[k] for k in ('width','height')) for r in reports):
                raise ValueError('Output dimensions differ from brief. Declare explicit roles at intake.')
        if state.get('sound_manifest'):
            from sound_design import delivery
            for result,path in zip(reports,outputs,strict=True):
                result['design']=delivery(state['story'],state['sound_manifest'],path)
        if state.get('transition_controls'):
            from transitions import delivery as transition_delivery
            for result,path in zip(reports,outputs,strict=True):
                result['transitions']=transition_delivery(state['story'],state['transition_controls'],path,sound=state.get('sound_manifest'))
        self.verify_scan(revision)
        from production import digest
        if any(digest(r['file']) != r['sha256'] for r in reports):
            raise ValueError('Output changed during verification')
        name = f'playback-{revision}.json'
        save(self.dir/name, reports)
        return name

    def step(self, phase, note, decision='', checkpoint=None, *, outputs=None, monitored=False, tracked=False, story=None, picture_rows=None, cues=None, sound=None, transition_plan=None, transitions=None):
        with (self.dir/'.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            s = json.loads(self.state.read_text())
            if (s['phase']!=phase or phase in TERMINAL or not note.strip() or
                    checkpoint is not None and checkpoint!=len(s['log'])):
                raise ValueError('Stale phase, terminal state or empty evidence')
            import production
            production.gate(self.dir)
            contract=s.get('contract')
            if phase=='edit' and contract and contract['transitions'] and not transition_plan:
                raise ValueError('Attach the required transition plan')
            if transition_plan is not None and (phase!='edit' or not s.get('editorial')):
                raise ValueError('Transition plan requires editorial edit')
            if transitions is not None and (phase!='finish' or not s.get('transition_plan')):
                raise ValueError('Transition controls require an approved edit plan')
            if sound is not None and (phase!='finish' or not s.get('editorial')):
                raise ValueError('Supply sound evidence at editorial finish')
            if phase=='finish' and (s.get('sound_design') or sound is not None):
                if not sound:
                    raise ValueError('Choose --sound clean or a verified sound manifest')
                if str(sound)!='clean':
                    from sound_design import validate, digest
                    path=Path(sound).resolve()
                    validate(s['story'],path)
                    s.update(sound_manifest=str(path),sound_hash=digest(path))
                else:
                    s['clean_sound']=True
            if phase=='finish' and s.get('transition_plan'):
                from transitions import validate as validate_transitions
                if not transitions or transitions.get('plan')!=s['transition_plan']:
                    raise ValueError('Attach reviewed controls for this transition plan')
                validate_transitions(s['story'],transitions,sound=s.get('sound_manifest'))
                s['transition_controls']=transitions
            if cues is not None and (phase!='spot' or not s.get('music')):
                raise ValueError('Supply --cues at music spotting only')
            if s.get('music') and phase=='spot':
                from story_cut import picture, verify
                if cues != s['story']['spec']['music']:
                    raise ValueError('Confirm the approved recording and markers with --cues')
                verify(s['story'], picture(s['story']))
            if story is not None and (phase not in ('shape','edit') or not s.get('editorial')):
                raise ValueError('Story evidence requires an editorial shape or edit')
            if picture_rows is not None and (phase != 'edit' or not s.get('editorial')):
                raise ValueError('Picture evidence requires an editorial edit')
            if s.get('editorial') and phase in ('shape','edit'):
                from story_cut import picture, verify
                chosen = story if story is not None else s.get('story')
                if not chosen or chosen['spec']['revision'] != s['revision']:
                    raise ValueError('Supply a current editorial report')
                if phase == 'edit' and s.get('story',{}).get('spec',{}).get('revision') == s['revision'] and chosen != s['story']:
                    raise ValueError('The approved direction changed')
                verify(chosen, picture(chosen) if phase == 'shape' else picture_rows)
                if contract:
                    production.check_story(contract,chosen)
                sheet = chosen['spec'].get('music')
                if (sheet and sheet['mode']) != s.get('music'):
                    raise ValueError('Music mode does not match brief')
                if sheet:
                    save(self.dir/f"music-{s['revision']}.json",
                         dict(sheet=sheet, decision=chosen['music'], picture=picture(chosen)))
                s['story'] = chosen
                if phase == 'edit':
                    if transition_plan is not None:
                        from transitions import verify as verify_transitions
                        verify_transitions(chosen,transition_plan,sound_hash=transition_plan.get('sound_hash'))
                        if s.get('edition') in ('portable','free') and transition_plan['edition']['mode'] not in ('portable','free'):
                            raise ValueError('Check transition edition')
                        s['transition_plan']=transition_plan
                    s.setdefault('story_history',[]).append(chosen)
            if tracked:
                if phase != 'edit':
                    raise ValueError('Declare tracking at edit')
                s['tracked'] = True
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
                    for field in ('sound_manifest','sound_hash','clean_sound','transition_controls','transition_plan'):
                        s.pop(field,None)
                    s['revision']+=1
                    target='shape' if s.get('music') else 'edit'
            elif decision:
                raise ValueError('Only review accepts a decision')
            elif phase=='deliver':
                evidence = self.verify_delivery(s['revision'], outputs, monitored, s.get('tracked', False))
                note += f' [monitored, {evidence}]'
                target='done'
            elif (phase=='spot' and s['scope']=='plan'):
                target='done'
            else:
                target=ORDER[ORDER.index(phase)+1]
            s['log'].append(dict(phase=phase, evidence=note, decision=decision, at=time.time()))
            s['phase']=target
            save(self.state,s)

def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project')
    sub=parser.add_subparsers(dest='action',required=True)
    start=sub.add_parser('start')
    start.add_argument('brief')
    start.add_argument('--edit',action=argparse.BooleanOptionalAction,default=None)
    start.add_argument('--contract',type=Path)
    sub.add_parser('intake').add_argument('brief')
    production=sub.add_parser('production',help='Director status or reserved offline diagnostics')
    production.add_argument('--check',type=Path)
    production.add_argument('--fresh',action='store_true')
    recover=sub.add_parser('recover')
    recover.add_argument('target',choices=('review','finish','edit'))
    recover.add_argument('note')
    recover.add_argument('--at',type=int,required=True)
    start.add_argument('--editorial',action=argparse.BooleanOptionalAction,default=None)
    start.add_argument('--sound-design',action=argparse.BooleanOptionalAction,default=None)
    start.add_argument('--music',choices=music_cut.MODES)
    start.add_argument('--edition', choices=editions.MODES, type=str.lower)
    edition = sub.add_parser('edition', help='Inspect Resolve or change the project target')
    edition.add_argument('mode',nargs='?',choices=editions.MODES,type=str.lower)
    edition.add_argument('--live',action='store_true',help='Read the connected Resolve registry')
    edition.add_argument('--comp',type=Path,help='Check a Fusion text export without executing it')
    sub.add_parser('next')
    sub.add_parser('performance', help='Show private revision timings and recovery state')
    sub.add_parser('plan-revision', help='Plan affected frames offline').add_argument('spec', type=Path)
    sub.add_parser('run')
    sub.add_parser('prefer').add_argument('preference')
    sub.add_parser('profile')
    feedback = sub.add_parser('feedback')
    feedback.add_argument('domain', choices=DOMAINS)
    feedback.add_argument('key')
    feedback.add_argument('text')
    feedback.add_argument('--kind', choices=KINDS, default='provisional')
    look = sub.add_parser('measure-look')
    look.add_argument('key')
    for field in ('folder','proof','marks'):
        look.add_argument(field, type=Path)
    sub.add_parser('approve-look').add_argument('key')
    remove = sub.add_parser('unlearn')
    remove.add_argument('domain', choices=(*DOMAINS, 'look'))
    remove.add_argument('key')
    sub.add_parser('screen').add_argument('reviewers',nargs='+')
    sub.add_parser('reading').add_argument('file',type=Path)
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
    step.add_argument('--story', type=Path)
    step.add_argument('--transition-plan',type=Path)
    step.add_argument('--transitions',type=Path)
    step.add_argument('--sound',help='clean or path to sound.json')
    step.add_argument('--cues',type=Path)
    step.add_argument('--picture', type=Path)
    step.add_argument('--output', action='append', type=Path, help='Final file per proof in scan order')
    step.add_argument('--tracked', action='store_true', help='Require tracking verification at delivery')
    step.add_argument('--monitored', action='store_true', help='Confirm full real-time playback of final outputs with audio where present')
    step.add_argument('checkpoint',type=int)
    step.add_argument('phase',choices=PHASES)
    step.add_argument('note')
    step.add_argument('decision',nargs='?',default='')
    color=sub.add_parser('color', help='Offline grading evidence and resume dashboard')
    color.add_argument('operation',choices=(*color_pipeline.ACTIONS, "check", "compare", "curves", "trial"))
    color.add_argument('file',type=Path,nargs='?')
    color.add_argument('--at',help='REVISION:VERSION from color status')
    study = sub.add_parser('style-study', help='Study cleared SDR references for one lighting condition')
    preview = sub.add_parser('style-preview', help='Audition a study on a matched SDR target offline')
    for command in (study, preview):
        command.add_argument('key')
        command.add_argument('--rec709', action='store_true', required=True,
                             help='Confirm bounded display Rec.709 gamma 2.4 inputs')
    study.add_argument('references', type=Path, nargs='+')
    study.add_argument('--before', type=Path, nargs='+', help='Aligned controls in reference order')
    preview.add_argument('target', type=Path)
    preview.add_argument('--mix', type=float, default=0.6)
    args=parser.parse_args()
    run=Run(Path.home()/'Movies'/'TravelAgent',args.project)
    if args.action == 'edition':
        try:
            caps = run.edition()
            if args.mode:
                from dataclasses import replace
                caps = replace(caps, mode=args.mode)
            if args.live:
                from onboarding import live, mcp_path
                bridge = mcp_path()
                if not bridge:
                    raise ValueError('ResolveMCP unavailable. Omit --live for offline planning.')
                caps = live(bridge, mode=caps.mode)
            report = caps.packet()
            report['features'] = {k:caps.choose(k) for k in editions.FEATURES}
            if args.comp:
                report['dependencies'] = caps.inspect_comp(args.comp.read_text(encoding='utf8'))
            if args.mode:
                run.set_edition(args.mode)
            print(json.dumps(report, indent=2))
        except (OSError, ValueError, KeyError, RuntimeError) as error:
            parser.error(str(error))
        return 0
    if args.action in ('performance', 'plan-revision'):
        from resolve_workflow import dashboard, plan
        try:
            result = dashboard(run.dir) if args.action == 'performance' else plan(json.loads(args.spec.read_text()), edition=run.edition())
        except (ValueError, KeyError, OSError, TypeError) as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return 0
    if args.action in ('style-study', 'style-preview'):
        try:
            import style_learner
            print(json.dumps(style_learner.command(run, args), allow_nan=False))
        except ImportError:
            parser.error('Use travel_python with PyAV, NumPy and Pillow per docs/setup.md')
        except (ValueError, OSError, KeyError, EOFError) as error:
            parser.error(str(error))
        return 0
    if args.action=='color':
        try:
            result = color_pipeline.command(run,args)
            print(json.dumps(result))
            if result.get("decision") == "hold" or result.get("passed") is False:
                return 1
        except (KeyError,ValueError,OSError,TypeError) as error:
            parser.error(str(error))
        return 0
    if args.action == 'feedback':
        run.creative.feedback(args.domain, args.key, args.text, args.kind)
    elif args.action == 'measure-look':
        run.creative.reference(args.key, measure(args.folder, args.proof, args.marks))
    elif args.action == 'approve-look':
        run.creative.approve(args.key)
    elif args.action == 'unlearn':
        run.creative.remove(args.domain, args.key)
    if args.action in ('profile', 'feedback', 'measure-look', 'approve-look', 'unlearn'):
        print(json.dumps(dict(run.creative.packet(inspect=True), taste=run.taste(), learned=run.learned()),
                         ensure_ascii=False))
        return 0
    if args.action in ('start','intake','production','recover'):
        import production as director
        try:
            if args.action=='start':
                spec=director.read(args.contract) if args.contract else {}
                def choice(key, default):
                    value=getattr(args,key)
                    return spec.get(key,default) if value is None else value
                scope=spec.get('scope','plan') if args.edit is None else ('edit' if args.edit else 'plan')
                run.start(args.brief,scope,edition=choice('edition',None),editorial=choice('editorial',False),
                          music=choice('music','location'),sound_design=choice('sound_design',False),
                          contract=spec if args.contract else None)
            elif args.action=='intake':
                print(json.dumps(director.propose(args.brief),indent=2))
                return 0
            else:
                if args.action=='recover':
                    director.recover(run,args.target,args.note,args.at)
                elif args.check:
                    director.coordinate(run,director.read(args.check),fresh=args.fresh)
                print(json.dumps(director.status(run),indent=2))
                return 0
        except (OSError,ValueError,RuntimeError,TypeError,KeyError) as error:
            parser.error(str(error))
    if args.action=='prefer':
        run.prefer(args.preference)
    if args.action in ('screen','reading','critic','verdict'):
        import independent_critic as critic
        try:
            result = (critic.screen(run,args.reviewers) if args.action=='screen'
                      else critic.reading(run,json.loads(args.file.read_text())) if args.action=='reading'
                      else critic.prepare(run,args.model,args.pin,args.color_source) if args.action=='critic'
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
                     outputs=args.output, monitored=args.monitored, tracked=args.tracked,
                     story=json.loads(args.story.read_text()) if args.story else None,
                     transition_plan=json.loads(args.transition_plan.read_text()) if args.transition_plan else None,
                     transitions=json.loads(args.transitions.read_text()) if args.transitions else None,
                     sound=args.sound, cues=json.loads(args.cues.read_text()) if args.cues else None,
                     picture_rows=json.loads(args.picture.read_text()) if args.picture else None)
        except (ValueError, OSError) as error:
            parser.error(str(error))
    packet=run.next()
    if args.action=='run' and packet['phase'] not in TERMINAL:
        prompt=(ROOT/'agent.md').read_text()+'\nProject slug '+args.project+'\n'+json.dumps(packet)
        return subprocess.call(['codex',prompt],cwd=ROOT)
    print(json.dumps(packet,ensure_ascii=False))

if __name__=='__main__':
    sys.exit(main())
