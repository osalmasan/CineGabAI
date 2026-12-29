"""Audit a short travel stem or apply an explicit, reversible edit list."""
import argparse
import json
from pathlib import Path
import wave
import numpy as np
from soundcheck import RATE, load


def repeats(x):
    """Gain-invariant 400 ms matches, 1/30 s grid. Return strongest per lag."""
    hop, size = 40, 480
    y = x.mean(axis=0)
    y = y[:len(y)//40*40].reshape(-1,40).mean(axis=1)
    if len(y) < size:
        return []
    frames = np.lib.stride_tricks.sliding_window_view(y,size)[::hop]
    frames = frames - frames.mean(axis=1,keepdims=True)
    frames /= np.maximum(np.linalg.norm(frames,axis=1,keepdims=True),.0001)
    best = {}
    for start in range(0,len(frames),256):
        matrix = frames[start:start+256] @ frames.T
        for i,j in zip(*np.where(matrix >= .83)):
            lag = int(j-i-start)
            if lag < 12:
                continue
            score = min(1.,float(matrix[i,j]))
            if lag not in best or best[lag][2] < score:
                best[lag] = (round(int(start+i)/30,4),round(int(j)/30,4),score)
    return sorted(best.values(),key=lambda row:-row[2])


def spikes(x):
    """Find abrupt 5 ms peaks relative to adjacent 100 ms on both sides."""
    n = RATE//200
    p = np.max(np.abs(x[:,:x.shape[1]//n*n].reshape(2,-1,n)), axis=(0,2))
    if not len(p):
        return []
    ref = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(p,20,mode='edge'),41),axis=1)
    db = 20*np.log10(np.maximum(p,1e-8)/np.maximum(ref,.002))
    hits = []
    for i in np.argsort(-db):
        if db[i] < 10 or p[i] < .03:
            continue
        if all(abs(i/200-t)>.06 for t,_ in hits):
            hits.append((float(i/200),round(float(db[i]),1)))
    return hits


def apply(x, voice=(), repairs=(), protect=(), depth=4, attack=.12, release=.35):
    """Attenuate selected ranges. Protection wins over all gain envelopes."""
    if x.ndim != 2 or x.shape[0]!=2 or not np.isfinite(x).all():
        raise ValueError('Expected finite stereo')
    if not (0 <= depth <= 18 and 0 < attack <= 5 and 0 < release <= 5):
        raise ValueError('Check depth and ramp durations')
    n=x.shape[1]
    def bounds(a,b):
        if not 0 <= a < b <= n/RATE:
            raise ValueError('Range outside lock')
        return round(a*RATE),round(b*RATE)
    def envelope(a,b,pre,post):
        i,j=bounds(a,b)
        lo,hi=max(0,i-round(pre*RATE)),min(n,j+round(post*RATE))
        r=np.ones(hi-lo)
        r[:i-lo]=np.sin(np.linspace(0,np.pi/2,i-lo,endpoint=False))**2
        r[j-lo:]=np.cos(np.linspace(0,np.pi/2,hi-j,endpoint=False))**2
        return slice(lo,hi),r
    gain=np.zeros(n)
    for a,b,d in repairs:
        if not 0 <= d <= 18:
            raise ValueError('Repair depth must be 0–18 dB')
        sl,r=envelope(a,b,.008,.045)
        gain[sl]=np.maximum(gain[sl],r*d)
    for a,b in voice:
        sl,r=envelope(a,b,attack,release)
        gain[sl]=np.maximum(gain[sl],r*depth)
    for a,b in protect:
        sl,r=envelope(a,b,.015,.015)
        gain[sl]*=1-r
    return x*10**(-gain/20)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stem')
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--out',type=Path)
    args=parser.parse_args()
    x=load(args.stem)
    if bool(args.out)!=bool(args.plan):
        parser.error('Provide both --plan and --out')
    if args.out:
        y=apply(x,**json.loads(args.plan.read_text()))
        if np.max(np.abs(y))>1:
            raise ValueError('Overload')
        with args.out.open('xb') as stream, wave.open(stream,'wb') as w:
            w.setparams((2,2,RATE,0,'NONE',''))
            w.writeframes(np.clip(np.rint(y.T*32768),-32768,32767).astype('<i2').tobytes())
    else:
        loops= repeats(x)
        peaks=spikes(x)
        print(json.dumps(dict(matches=len(loops),repeats=[[a,b,round(v,3)] for a,b,v in loops[:8]],
                              peaks=len(peaks),spikes=peaks[:10])))
