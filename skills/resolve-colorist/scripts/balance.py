"""Fit a reversible chromatic trim from selected diffuse patches on an SDR proof."""
import argparse
import json
from pathlib import Path

import av
import numpy as np

Y=np.array([.2126,.7152,.0722])


def solve(patches,space):
    a=np.asarray(patches,dtype=float)
    if (a.ndim!=2 or a.shape[1]!=3 or len(a)<2 or not np.all((a>.06)&(a<.94))):
        raise ValueError('Need multiple unclipped, non-shadow patches')
    y=a@Y
    ratios=a/y[:,None]
    center=np.median(ratios,axis=0)
    if np.max(np.abs(ratios/center-1))>.09:
        raise ValueError('Inconsistent cast. Separate lighting zones or choose new references')
    # Preserve the measured luma of the representative neutral.
    gains=(center@Y)/center
    if space=='display':
        if np.max(abs(gains-1))>.15:
            raise ValueError('Strong cast. Inspect source decode and working space')
        slope,offset=gains,np.zeros(3)
    elif space=='dwg':
        # Empirical first probe in DaVinci Intermediate. Re-measure after the CST.
        slope,offset=np.ones(3),.16*np.log(gains)
        if np.max(abs(offset))>.08:
            raise ValueError('Cast exceeds probe range')
    else:
        raise ValueError('Unverified node space')
    return dict(slope=slope.round(6).tolist(),offset=offset.round(6).tolist())


def sample(video,points):
    values=[None]*len(points)
    for number,frame in enumerate(video.decode(video=0)):
        wanted=[i for i,p in enumerate(points) if p[0]==number]
        if not wanted:
            continue
        if frame.colorspace!=1 or frame.color_range!=1:
            raise ValueError('Require a video-range BT.709 proof')
        rgb=frame.to_ndarray(format='rgb48le')/65535
        for i in wanted:
            _,x,y,r=points[i]
            if not (type(r)==int and r>=2 and r<=x<frame.width-r and r<=y<frame.height-r):
                raise ValueError('Invalid patch bounds')
            region=rgb[y-r:y+r+1,x-r:x+r+1]
            if np.max(region.std(axis=(0,1)))>.05:
                raise ValueError('Patch crosses texture or edge')
            values[i]=np.median(region,axis=(0,1))
        if all(v is not None for v in values):
            return np.array(values)
    raise ValueError('Missing patch frame')


def evaluate(path,shot):
    fit=shot['fit']
    check=shot['check']
    if not check or any(i==j and abs(x-u)<=r+s and abs(y-v)<=r+s
                        for i,x,y,r in fit for j,u,v,s in check):
        raise ValueError('Use independent validation patches')
    with av.open(str(path)) as video:
        a=sample(video,fit+check)
    if not np.all((a>.06)&(a<.94)):
        raise ValueError('Patch too dark or clipped')
    return a[:len(fit)],a[len(fit):]


def feedback(a,b,clipped):
    # Interpolate toward the closest point to neutral along the observed change.
    origin=a-a.mean(axis=1,keepdims=True)
    delta=b-b.mean(axis=1,keepdims=True)-origin
    energy=float((delta*delta).sum())
    if energy<1e-7:
        return 0
    mix=-float((origin*delta).sum())/energy
    if mix<.95:
        mix*=.90
    return min(.60 if clipped else 1.,max(0.,mix))


def attenuate(trim,mix):
    return {key:[round(start+(x-start)*mix,6) for x in trim[key]]
            for key,start in [('slope',1.),('offset',0.)]}


def protect_blacks(trim,pivot):
    """Move a DWG bias to a slope around a chosen midtone, retaining zero."""
    if not .25<=pivot<=.55 or trim['slope']!=[1,1,1]:
        raise ValueError('Expected a DWG offset and midtone pivot')
    slope=1+np.asarray(trim['offset'])/pivot
    if np.max(abs(slope-1))>.15:
        raise ValueError('Slope outside the lab limits')
    return dict(slope=slope.round(6).tolist(),offset=[0,0,0])


def assess(shot,before,after=None,clipped=False):
    a,check=evaluate(before,shot)
    trim=solve(a,shot['space'])
    if 'applied' in shot:
        trim=shot['applied']
    def spread(rgb):
        return np.ptp(rgb,axis=1).round(5).tolist()
    report=dict(id=shot['id'],trim=trim,reference=shot['reference'],
                fit_rgb=a.round(4).tolist(),check_before=spread(check),decision='preview')
    if after:
        b,test=evaluate(after,shot)
        change=float(np.max(abs((test-check)@Y)))
        improved=np.all(np.ptp(test,axis=1)<np.ptp(check,axis=1))
        mix=feedback(a,b,clipped)
        if not improved or change>.035 or mix<=.1:
            decision='hold'
        elif mix<.95:
            decision='revise'
            report['revision']=attenuate(trim,mix)
        else:
            decision='review'
        if shot.get('shadows'):
            with av.open(str(before)) as first, av.open(str(after)) as second:
                dark=sample(first,shot['shadows'])
                changed=sample(second,shot['shadows'])
            if not .25<=shot.get('pivot',.36)<=.55:
                raise ValueError('Invalid DWG pivot')
            report.update(shadow_before=spread(dark),shadow_after=spread(changed))
            if np.any(np.ptp(changed,axis=1)>np.ptp(dark,axis=1)+.01):
                if shot['space']=='dwg' and trim['slope']==[1,1,1] and decision!='hold':
                    report['revision']=protect_blacks(report.get('revision',trim),shot.get('pivot',.36))
                    decision='revise'
                else:
                    decision='hold'
        if decision=='hold':
            report.pop('revision',None)
        report.update(check_after=spread(test),fit_after=b.round(4).tolist(),luma_drift=round(change,5),
                      decision=decision)
    return report


def compare_scopes(shots,before,after):
    import colorist
    shape,base=colorist.scan(before,shots)
    other,rows=colorist.scan(after,shots)
    if shape!=other or len(set(s['id'] for s in shots))!=len(shots):
        raise ValueError('Mismatched proof or duplicate ID')
    return {s['id']:dict(before=a,after=b,clipped=any(b[k]>a[k]+.002 for k in ('high_clip','black')))
            for s,a,b in zip(shots,base,rows,strict=True)}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('patches',type=Path)
    parser.add_argument('before')
    parser.add_argument('after',nargs='?')
    parser.add_argument('--scopes',type=Path,help='Shot boundaries and active crops, required for comparison')
    args=parser.parse_args()
    if args.after and not args.scopes:
        parser.error('Supply --scopes for aligned proof checks')
    scopes=compare_scopes(json.loads(args.scopes.read_text()),args.before,args.after) if args.after else {}
    for shot in json.loads(args.patches.read_text()):
        try:
            scope=scopes[shot['id']] if args.after else None
            report=assess(shot,args.before,args.after,scope and scope['clipped'])
            if scope:
                report['scope']=scope
            print(json.dumps(report))
        except ValueError as exc:
            print(json.dumps(dict(id=shot['id'],decision='hold',reason=str(exc))))
