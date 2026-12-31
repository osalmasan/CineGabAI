"""Measure aligned SDR proofs and suggest a bounded exposure pass."""
import argparse
import json
from pathlib import Path
import av
import numpy as np


def measure(rgb, crop):
    h,w=rgb.shape[:2]
    x,y,r,b=crop
    if not (0<=x<r<=1 and 0<=y<b<=1):
        raise ValueError('Invalid active picture')
    pixels=rgb[int(y*h):int(b*h),int(x*w):int(r*w)]
    if not pixels.size:
        raise ValueError('Empty sample')
    luma=pixels @ [.2126,.7152,.0722]
    low,mid,high=np.percentile(luma,[1,50,99])
    return dict(low=float(low),mid=float(mid),high=float(high),
                high_clip=float((pixels.max(axis=2)>=.999).mean()),
                black=float((pixels.max(axis=2)<=.001).mean()),
                rgb=pixels.mean(axis=(0,1)).tolist())


def propose(current,target,gain,base=None):
    if not .05<=target<=.95 or not .88<=gain<=1.12:
        raise ValueError('Check the reference level and previous gain')
    error=target-current['mid']
    if abs(error)<=.012:
        return gain
    step=.6*error
    if base is not None and gain!=1:
        # Estimate the response through this shot's actual transform chain.
        response=(current['mid']-base['mid'])/(gain-1)
        if response<.05:
            return gain
        step=error/response
        if current['high_clip']>base['high_clip']+.0002:
            step=min(step,.015)
    return round(min(1.12,max(.88,gain+step)),4)


def verdict(base,current,target):
    if any(current[k]>base[k]+.002 for k in ('high_clip','black')):
        return 'reject'
    error=abs(current['mid']-target)
    if error>abs(base['mid']-target)+.001:
        return 'reject'
    return 'review' if error<=.012 else 'revise'


def exposure_check(base,current,target):
    """Keep full-picture safeguards even when metering a moving subject."""
    if any(current[k]>base[k]+.002 for k in ('high_clip','black')):
        return 'reject'
    if ((current['high']>=.98 and current['high']>base['high']+.01)
            or (current['low']<=.005 and current['low']<base['low']-.005)):
        return 'reject'
    if 'subject_color' in base:
        drift=np.abs(np.array(current['subject_color'])-np.array(base['subject_color']))
        if drift.max()>.035:
            return 'reject'
    errors=[]
    for a,b in zip(base['subject'],current['subject'],strict=True):
        if abs(b-target)>abs(a-target)+.01 or ((a-target)*(b-target)<0 and abs(b-target)>.02):
            return 'reject'
        errors.append(abs(b-target))
    return 'review' if max(errors)<=.02 else 'revise'


def scan(path,shots):
    rows=[]
    with av.open(str(path)) as video:
        stream=video.streams.video[0]
        frames=video.decode(video=0)
        for shot in shots:
            samples=[]
            if type(shot['frames'])!=int or shot['frames']<1:
                raise ValueError('Invalid shot length')
            points=shot.get('subject',[])
            subject=[]
            colors=[]
            if 'subject' in shot and len({p[0] for p in points})<2:
                raise ValueError('Mark at least two visible subject frames')
            for frame_index in range(shot['frames']):
                frame=next(frames,None)
                if frame is None or frame.colorspace!=1 or frame.color_range!=1:
                    raise ValueError('Expected complete video-range BT.709 proof')
                raw=frame.to_ndarray(format='rgb48le')
                rgb=raw[::4,::4].astype(float)/65535
                for n,x,y,r in points:
                    if n!=frame_index:
                        continue
                    left,top,right,bottom=shot['crop']
                    if not (type(r)==int and r>=2 and left*frame.width+r<=x<right*frame.width-r
                            and top*frame.height+r<=y<bottom*frame.height-r):
                        raise ValueError('Subject patch outside active picture')
                    region=raw[y-r:y+r+1,x-r:x+r+1]/65535
                    patch=region @ [.2126,.7152,.0722]
                    channels=np.median(region,axis=(0,1))
                    colors.append((channels/channels.mean()).tolist())
                    if patch.std()>.06 or not .04<float(np.median(patch))<.95:
                        raise ValueError('Check subject patch for occlusion or clipping')
                    subject.append(float(np.median(patch)))
                sample=measure(rgb,shot['crop'])
                if points:
                    # Keep sparse luma percentiles but count even single clipped pixels.
                    x,y,right,bottom=shot['crop']
                    active=raw[int(y*frame.height):int(bottom*frame.height),
                               int(x*frame.width):int(right*frame.width)]
                    peak=active.max(axis=2)
                    sample.update(high_clip=float((peak>=.999*65535).mean()),
                                  black=float((peak<=.001*65535).mean()))
                samples.append(sample)
            summary={}
            for key in samples[0]:
                values=[s[key] for s in samples]
                summary[key]=max(values) if key in ('high_clip','black') else np.median(values,axis=0).tolist()
            if points:
                if len(subject)!=len(points):
                    raise ValueError('Missing subject frame')
                summary['subject']=subject
                summary['subject_color']=colors
                summary['picture_mid']=summary['mid']
                summary['mid']=float(np.median(subject))
                summary['low']=min(s['low'] for s in samples)
                summary['high']=max(s['high'] for s in samples)
            rows.append(summary)
        if next(frames,None) is not None:
            raise ValueError('Unmapped frames')
        return (stream.codec_context.width,stream.codec_context.height,str(stream.average_rate)),rows


def review(shots,proofs):
    if not shots or not 1<=len(proofs)<=3:
        raise ValueError('Supply shots and control plus at most two revisions')
    geometry,base=scan(proofs[0],shots)
    gains=[1.]*len(shots)
    history=[]
    for index,path in enumerate(proofs):
        if index:
            shape,rows=scan(path,shots)
            if shape!=geometry:
                raise ValueError('Proof geometry or rate changed')
        else:
            rows=base
        report=[]
        for i,(shot,row) in enumerate(zip(shots,rows)):
            if shot.get('protect'):
                if row!=base[i]:
                    raise ValueError('Protected shot measurements changed')
                report.append(dict(shot=shot['id'],scope=row,decision='protected',gain=1.,next_gain=None))
                continue
            target=shot['target']
            judge=exposure_check if 'subject' in row else verdict
            decision=judge(base[i],row,target)
            if index and judge(history[-1][i]['scope'],row,target)=='reject':
                decision='reject'
            new=propose(row,target,gains[i],base[i])
            if decision=='revise' and (index==2 or new==gains[i]):
                decision='hold'
            report.append(dict(shot=shot['id'],scope=row,decision=decision,gain=gains[i],
                               next_gain=new if decision=='revise' else None))
            gains[i]=new
        history.append(report)
        if index+1<len(proofs) and (any(r['decision'] in ('reject','hold') for r in report)
                                   or not any(r['decision']=='revise' for r in report)):
            raise ValueError('Unexpected revision after stop')
    return history


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('shots',type=Path)
    parser.add_argument('proofs',nargs='+',type=Path)
    args=parser.parse_args()
    print(json.dumps(review(json.loads(args.shots.read_text()),args.proofs),indent=2))
