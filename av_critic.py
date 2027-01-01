"""Offline picture and stereo review for CFR Resolve proofs. Times are relative."""
from pathlib import Path
import sys
from fractions import Fraction
import hashlib
import json

import av
import numpy as np

sys.path.insert(0, str(Path(__file__).parent/'skills/cinematic-sound-designer/scripts'))
from soundcheck import measure, RATE


def check_time(seconds, index, rate):
    if seconds is None or abs(seconds*rate-index) > .1:
        raise ValueError(f'Missing, offset or discontinuous PTS at {index} / {rate}')


def spans(mask, minimum):
    edges = np.flatnonzero(np.diff(np.r_[False, mask, False].astype(int)))
    return [[int(a), int(b)] for a, b in edges.reshape(-1, 2) if b-a >= minimum]


def picture_stats(y, fps):
    n=len(y)
    if n<2:
        raise ValueError('Need at least two frames')
    delta = np.zeros(n)
    for i in range(1, n):
        delta[i] = np.mean(np.abs(y[i].astype(float)-y[i-1]))
    # Local contrast rejects most fast pans. A cut remains a candidate.
    cuts = [i for i in range(1,n) if delta[i] >= 18 and
            delta[i] > 2.5*np.median(delta[max(0,i-5):i+6])]
    still = spans(delta < .12, float(fps)*.5)
    resumes = []
    for _, end in still:
        if end not in cuts:
            continue
        # Retain hard cuts after a still. A likely resume needs both matching
        # structure and substantial unchanged background across the jump.
        a, b = (np.asarray(y[i], dtype=float) for i in (end-1, end))
        if (np.mean(abs(a-b) < 12) >= .4 and min(a.std(), b.std()) > 5
                and np.corrcoef(a.ravel(), b.ravel())[0, 1] >= .75):
            resumes.append(end)
            cuts.remove(end)
    groups = np.diff([0]+cuts+[n])/fps
    return dict(frames=n, fps=str(fps), cuts=cuts,
                median_shot_s=round(float(np.median(groups)),2),
                longest_s=round(float(max(groups)),2),
                still=still, resumes=resumes,
                strongest_change=int(np.argmax(delta)),
                motion=[round(float(v),2) for v in delta])


def analyze(y, x, fps):
    n = len(y)
    bounds = np.rint(np.arange(n+1)*RATE/fps).astype(int)
    if n < 2 or x.shape != (2, bounds[-1]) or not np.isfinite(x).all():
        raise ValueError('Expected aligned stereo for the entire picture')
    picture=picture_stats(y,fps)
    cuts=picture['cuts']
    power = np.add.reduceat(np.mean(x.astype(float)**2, axis=0), bounds[:-1])/np.diff(bounds)
    db = 10*np.log10(np.maximum(power, 1e-12))
    # Spectral flux across adjacent short windows catches hits over sustained music.
    mono = x.mean(axis=0)
    blocks = np.lib.stride_tricks.sliding_window_view(mono, 960)[::480]
    mag = np.abs(np.fft.rfft(blocks*np.hanning(960)))
    flux = np.maximum(0, np.diff(mag, axis=0)).sum(axis=1)
    idx = np.flatnonzero((flux > max(1e-5, np.percentile(flux, 96))) &
                         (flux >= np.roll(flux, 1)) & (flux > np.roll(flux, -1)))
    hits = np.unique(np.rint((idx+2)*fps/100).astype(int)).tolist()
    accents = [i for i in cuts if any(abs(h-i)/fps <= .08 for h in hits)]
    return dict(picture, samples=int(bounds[-1]), accented=accents, hits=hits,
                quiet=spans(db < -60, float(fps)*.4), loudest=int(np.argmax(db)),
                rms_db=[round(float(v),1) for v in db])


def inspect(path, picture_only=False, *, music_story=None, sound_manifest=None, sound_story=None, transition_manifest=None, transition_story=None):
    path = Path(path).resolve()
    stamp = path.stat()
    with av.open(str(path)) as c:
        if picture_only and (len(c.streams.video)!=1 or c.streams.audio):
            raise ValueError('Picture-only review needs one video and no audio streams')
        if not picture_only and (len(c.streams.video)!=1 or len(c.streams.audio)!=1):
            raise ValueError('One video and one audio stream required')
        v=c.streams.video[0]
        a=None if picture_only else c.streams.audio[0]
        if a is not None and (a.cctx.sample_rate!=RATE or a.cctx.channels!=2):
            raise ValueError('Use 48 kHz stereo')
        fps = v.average_rate
        if not fps or not 1 <= fps <= 120:
            raise ValueError('Invalid frame rate')
        v.cctx.thread_count=6
        y, samples, cursor = [], [], 0
        rs = av.AudioResampler(format='fltp', layout='stereo', rate=RATE)
        for f in (c.decode(v) if picture_only else c.decode(v,a)):
            if isinstance(f,av.VideoFrame):
                check_time(f.time,len(y),fps)
                y.append(f.reformat(width=96,height=54,format='gray').to_ndarray())
            else:
                check_time(f.time,cursor,RATE)
                cursor += f.samples
                samples.extend(z.to_ndarray() for z in rs.resample(f))
        if not picture_only:
            samples.extend(z.to_ndarray() for z in rs.resample(None))
        if (not picture_only and not samples) or not y or (v.frames and len(y)!=v.frames):
            raise ValueError('Incomplete decode')
    if picture_only:
        report=picture_stats(y,float(fps))
        report.update(fps=str(fps),file=str(path),sound='no audio stream',picture_only=True)
    else:
        count = round(len(y)*RATE/fps)
        x = np.hstack(samples)
        if not 0 <= x.shape[1]-count <= 4096:
            raise ValueError('Audio duration mismatch')
        x = x[:,:count]
        report = analyze(y,x,float(fps))
        report.update(fps=str(fps), sound=measure(x,count), file=str(path))
    handoffs=None
    if transition_manifest is not None:
        from transitions import check as check_transitions
        qc=check_transitions(transition_story,transition_manifest,y,fps,sound=sound_manifest)
        report["transitions"]=qc
        if qc["passed"]:
            handoffs=qc["observed"]
    music_audio = None
    if sound_manifest:
        if picture_only:
            raise ValueError('Designed sound requires stereo playback')
        from sound_design import check,read
        report['design']=check(sound_story,sound_manifest,x)
        if music_story is not None:
            music_audio=read(Path(sound_manifest).parent/'Music.wav').T
    if music_story is not None:
        if picture_only:
            raise ValueError('Music review requires sound')
        from music_cut import review
        report['music'] = review(music_story,report,y,music_audio if music_audio is not None else x,handoffs=handoffs)
    with path.open('rb') as f:
        report['sha256'] = hashlib.file_digest(f,'sha256').hexdigest()
    # Reading a newly rendered file may update atime.
    current = path.stat()
    if any(getattr(current, k)!=getattr(stamp, k)
           for k in ('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')):
        raise ValueError('Proof changed during review')
    return report


def notes(report):
    """Suggest listening and viewing tests, never infer intent from a threshold."""
    fps = float(Fraction(report['fps']))
    points = []
    def add(i, cue):
        points.append(dict(frame=i, seconds=round(i/fps,3), cue=cue))
    for a,b in report['still'][:2]:
        add(a, f'Check {b-a} near-still frames for an intended hold or frozen image.')
    for a,b in report['quiet'][:2]:
        add(a, f'Listen across {b-a} quiet frames for an intentional pause or dropout.')
    i = report['strongest_change']
    if i in report['cuts']:
        add(i, 'Strongest transition. Check focal position across the cut.')
    if report['accented']:
        add(min(report['accented'],key=lambda j: abs(i-j)),
            'Sound accent near a picture change. Compare the landing with a held shot.')
    edges = [0]+report['cuts']+[report['frames']]
    a,b = max(zip(edges,edges[1:]),key=lambda pair:pair[1]-pair[0])
    add(a,f'Longest hold, {(b-a)/fps:.2f}s. Does the action or sound sustain attention?')
    add(report['loudest'],'Check voice and music balance around the loudest frame.')
    return points


def compact(report):
    if report.get('picture_only'):
        return {k:report[k] for k in ('frames','fps','sound','cuts','still','strongest_change')}
    out = {k:report[k] for k in ('frames','fps','median_shot_s','longest_s','strongest_change',
                                 'loudest','sound')}
    out.update(cuts=len(report['cuts']), accented=len(report['accented']))
    for key in ('still','quiet'):
        out[key] = report[key][:3]
        out[key+'_count'] = len(report[key])
    if 'transitions' in report:
        out['transitions']=report['transitions']
    if 'design' in report:
        out['design']=report['design']
    if 'music' in report:
        out['music'] = report['music']
    out['review'] = notes(report)
    return out


if __name__=='__main__':
    for name in sys.argv[1:]:
        print(name,json.dumps(compact(inspect(name))),flush=True)
