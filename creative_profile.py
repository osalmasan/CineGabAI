"""Local creative direction and compact evidence for CineGabAI."""
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
from statistics import mean
import tempfile

DOMAINS = ('color', 'story', 'rhythm', 'transitions', 'typography', 'sound', 'workflow')
KINDS = ('preference', 'provisional', 'lesson', 'project')
FOCUS = {'shape': ('story','rhythm'), 'spot': ('sound','rhythm'),
         'edit': ('rhythm','transitions','story'), 'finish': ('color','typography','sound'),
         'deliver': (), 'done': (), 'blocked': ()}
ALTERNATIVES = {
    'color': ('background density', 'Build a restrained palette around one accent color'),
    'story': ('the opening image', 'Start from the emotional payoff and work back'),
    'rhythm': ('shot duration', 'Let natural movement set the pace through one passage'),
    'transitions': ('transition timing', 'Bridge scenes with a visual match cut'),
    'typography': ('type scale', 'Place one title within the scene'),
    'sound': ('ambience level', 'Open with location sound alone'),
}


class Profile:
    def __init__(self, home, project):
        self.path = Path(home)/'creative-profile.json'
        self.project = project

    def read(self):
        if not self.path.exists():
            return dict(version=1, entries={}, looks={})
        data = json.loads(self.path.read_text())
        if data['version'] != 1:
            raise ValueError('Unknown creative profile version')
        return data

    def update(self, edit):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.path.with_suffix('.lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = self.read()
            edit(data)
            with tempfile.NamedTemporaryFile('w', dir=self.path.parent, delete=False) as out:
                json.dump(data, out, indent=2, allow_nan=False)
            os.replace(out.name, self.path)

    def feedback(self, domain, key, text, kind):
        check_key(key)
        if domain not in DOMAINS or kind not in KINDS or not 0 < len(text.strip()) <= 300:
            raise ValueError('Use a known domain, kind and 1–300 characters')
        # Local overrides and tentative observations cannot replace explicit taste.
        def edit(data):
            entries = data['entries']
            suffix = domain+'/'+key
            prefix = self.project+'/' if kind == 'project' else ''
            if kind == 'preference':
                entries.pop('provisional/'+suffix, None)
            entries[kind+'/'+prefix+suffix] = dict(
                domain=domain, key=key, kind=kind, text=text.strip(), source=self.project)
        self.update(edit)

    def reference(self, key, measurements):
        check_key(key)
        def edit(data):
            previous = data['looks'].get(key, {})
            if previous:
                old_style = previous['metrics'].get('schema') == 'style-v1'
                new_style = measurements.get('schema') == 'style-v1'
                if old_style != new_style or (old_style and previous['source'] != self.project):
                    raise ValueError('Choose a distinct key for each style study and measured grade')
            approved = previous.get('approved', False) and previous['metrics'] == measurements
            data['looks'][key] = dict(source=self.project, approved=approved, metrics=measurements)
        self.update(edit)

    def approve(self, key):
        def edit(data):
            if key not in data['looks']:
                raise ValueError('Unknown look')
            data['looks'][key]['approved'] = True
        self.update(edit)

    def remove(self, domain, key):
        def edit(data):
            if domain == 'look':
                data['looks'].pop(key, None)
            else:
                for name, row in list(data['entries'].items()):
                    if (row['domain'],row['key']) == (domain,key) and self.visible(row):
                        del data['entries'][name]
        self.update(edit)

    def visible(self, row):
        return row['kind'] != 'project' or row['source'] == self.project

    def packet(self, phase='brief', inspect=False):
        if phase == 'review':
            return {}
        data = self.read()
        focus = DOMAINS if inspect else FOCUS.get(phase, DOMAINS)
        result = dict(preferences={}, provisional={}, lessons={}, project={}, references={})
        groups = dict(preference='preferences', lesson='lessons', provisional='provisional', project='project')
        for row in data['entries'].values():
            domain = row['domain']
            if self.visible(row) and domain in (*focus,'workflow'):
                result[groups[row['kind']]][domain+'/'+row['key']] = row['text']
        if 'color' in focus:
            result['references'] = {k:v['metrics'] for k,v in data['looks'].items() if v['approved']}
        if inspect:
            result['trials'] = {k:v['metrics'] for k,v in data['looks'].items() if not v['approved']}
        if focus:
            anchors = {**result['preferences'], **result['project']}
            keys = [k for d in focus for k in anchors if k.startswith(d+'/') and d in ALTERNATIVES]
            domain = keys[0].split('/')[0] if keys else focus[0]
            variable, alternative = ALTERNATIVES[domain]
            result['directions'] = {
                'Signature': [anchors[k] for k in keys[:3]] or ['Follow the current brief and explicit taste'],
                'Refined': f'Change only {variable} against Signature and compare',
                'Experimental': alternative}
        return result


def check_key(key):
    if not re.fullmatch('[a-z][a-z0-9-]{0,47}', key):
        raise ValueError('Use a short lowercase key with optional hyphens')


def measure(folder, proof, marks):
    """Read a density validation bundle. Never store paths, images or patch positions."""
    import av
    import numpy as np
    summary = json.loads((folder/'summary.json').read_text())
    for key, path in [('hsv', proof), ('marks', marks)]:
        with path.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest() != summary['sha256'][key]:
                raise ValueError('Changed proof or marks')
    shots = json.loads((folder/'hsv.json').read_text())['shots']
    rows = summary['methods']['hsv']
    regions = json.loads(marks.read_text())
    shifts, angles, chroma = [], [], []
    counts = np.zeros(12, dtype=int)
    with av.open(str(proof)) as video:
        frames = video.decode(video=0)
        for s, r, region in zip(shots, rows, regions, strict=True):
            if not (s['id']==r['id']==region['id'] and len(s['frames'])==region['frames']):
                raise ValueError('Scope alignment failed')
            if s['before']['chroma90'] > 0:
                shifts.append(100*(s['after']['chroma90']/s['before']['chroma90']-1))
            if r['skin']=='within limits':
                for patch in s['skin']:
                    angles.append(patch['after']['angle'])
                    chroma.append(patch['after']['chroma'])
            for _ in s['frames']:
                frame = next(frames, None)
                if frame is None:
                    raise ValueError('Short proof')
                w, h = frame.width, frame.height
                x,y,u,v = [round(a*b) for a,b in zip(region['crop'],(w,h,w,h),strict=True)]
                if not (0 <= x < u <= w and 0 <= y < v <= h):
                    raise ValueError('Invalid picture bounds')
                rgb = frame.reformat(format='rgb24',src_colorspace='ITU709').to_ndarray()[y:v:8,x:u:8]
                red, green, blue = np.moveaxis(rgb.astype(float)/255, -1, 0)
                luma = .2126*red+.7152*green+.0722*blue
                cb, cr = (blue-luma)/1.8556, (red-luma)/1.5748
                hue = np.degrees(np.arctan2(cr,cb)) % 360
                counts += np.histogram(hue[np.hypot(cb,cr)>.04], bins=12, range=(0,360))[0]
        if next(frames,None) is not None or not shots:
            raise ValueError('Unexpected proof length')
    return dict(sha256=summary['sha256']['hsv'], shots=len(shots),
                luma_ire=[round(100*mean(s['after'][k] for s in shots),2) for k in ('low','mid','high')],
                c90_change_pct=round(mean(shifts),2) if shifts else None,
                skin_samples=len(angles), skin_chroma=round(mean(chroma),4) if chroma else None,
                skin_degrees=round(math.degrees(math.atan2(sum(math.sin(math.radians(a)) for a in angles),
                                                          sum(math.cos(math.radians(a)) for a in angles)))%360,2) if angles else None,
                palette_pct=(counts*100/max(1,counts.sum())).round(2).tolist(),
                flagged_shots=sum(bool(r['flags']) for r in rows))
