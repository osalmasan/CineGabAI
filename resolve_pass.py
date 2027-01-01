"""Isolated 30 fps picture pass using approved same-length Resolve proof files."""
import argparse
import json
from pathlib import Path
import time

from travel_agent import validate
from resolve_guard import live_access
import memory_watchdog
from exposure_monitor import require_clean


def require(ok, what):
    if not ok:
        raise RuntimeError(what)


def preflight(pm, project, name, uid):
    require(project and project.GetUniqueId() == uid, 'Active project changed')
    require(not project.IsRenderingInProgress(), 'Active render')
    require(name and name not in pm.GetProjectListInCurrentFolder(), 'Choose an unused project name')


def timelines(p):
    return [p.GetTimelineByIndex(i+1) for i in range(p.GetTimelineCount())]


def check(t, rows, proof):
    items = t.GetItemListInTrack('video', 2)
    require(len(items) == len(rows) and t.GetIsTrackEnabled('video', 2), 'Insert track')
    for item, (rec, src, length, zoom) in zip(items, rows):
        require(item.GetStart()-t.GetStartFrame()==rec and item.GetLeftOffset()==src
                and item.GetDuration()==length and item.GetClipEnabled()
                and Path(item.GetMediaPoolItem().GetClipProperty('File Path'))==proof
                and abs(item.GetProperty('ZoomX')-zoom)<0.001, 'Insert readback')


@memory_watchdog.monitored
def render(p, t, dest, codec='ProRes422'):
    require(p.SetCurrentTimeline(t), 'Timeline selection')
    time.sleep(.4)
    w,h = [int(t.GetSetting('timelineResolution'+v)) for v in ('Width','Height')]
    require(p.LoadRenderPreset('ProRes 422 HQ') and p.SetCurrentRenderMode(1)
            and p.SetCurrentRenderFormatAndCodec('mov',codec), 'ProRes unavailable')
    require(p.SetRenderSettings(dict(SelectAllFrames=True, TargetDir=str(dest),
            CustomName=t.GetName(), ExportVideo=True, ExportAudio=True, AudioCodec='aac',
            FormatWidth=w, FormatHeight=h, FrameRate=30, DataLevel='Video',
            ColorSpaceTag='Rec.709', GammaTag='Gamma 2.4')), 'Render settings')
    memory_watchdog.check()
    require_clean(t)
    job=p.AddRenderJob()
    require(job and p.StartRendering([job],False), 'Render failed to start')
    while p.IsRenderingInProgress():
        time.sleep(.5)
    require(p.GetRenderJobStatus(job)['JobStatus']=='Complete'
            and (dest/(t.GetName()+'.mov')).is_file(), 'Render incomplete')


def execute(resolve, uid, name, archive, plan, dest, *, approved_insert=False):
    if approved_insert is not True:
        raise ValueError("Proof inserts require explicit insert approval")
    with live_access("Isolated Resolve proof pass", write=True) as checkpoint:
        return _execute(resolve, uid, name, archive, plan, dest, checkpoint)


def _execute(resolve, uid, name, archive, plan, dest, checkpoint):
    pm=resolve.GetProjectManager()
    original=pm.GetCurrentProject()
    preflight(pm,original,name,uid)
    t=original.GetCurrentTimeline()
    before=[original.GetName(),uid,t.GetUniqueId(),t.GetCurrentTimecode(),resolve.GetCurrentPage()]
    require(archive.is_file() and plan and all(Path(k).name==k and k for k in plan), 'Inputs')
    proofs={k:archive.parent/(k+'-proof.mov') for k in plan}
    require(all(f.is_file() for f in proofs.values()), 'Missing local proof')
    dest.mkdir(mode=0o700)
    (dest/'before.json').write_text(json.dumps(before))
    try:
        checkpoint()
        require(pm.ImportProject(str(archive),name), 'Import')
        p=pm.LoadProject(name)
        require(p and p.GetName()==name and p.GetUniqueId()!=uid, 'Imported identity')
        pool=p.GetMediaPool()
        ts=timelines(p)
        require(len(ts)==len(plan) and {x.GetName() for x in ts}==set(plan), 'Timeline mismatch')
        for t in ts:
            checkpoint()
            k=t.GetName()
            rows=plan[k]
            require(p.SetCurrentTimeline(t) and float(t.GetSetting('timelineFrameRate'))==30
                    and t.GetTrackCount('video')==1, 'Expected single video track at 30 fps')
            n=t.GetEndFrame()-t.GetStartFrame()
            validate(n,rows)
            for kind in ('video','audio'):
                for i in range(1,t.GetTrackCount(kind)+1):
                    for clip in t.GetItemListInTrack(kind,i):
                        require(Path(clip.GetMediaPoolItem().GetClipProperty('File Path')).is_file(),
                                'Offline source')
            media=pool.ImportMedia([str(proofs[k])])[0]
            require(int(media.GetClipProperty('Frames'))==n and float(media.GetClipProperty('FPS'))==30,
                    'Wrong proof length or rate')
            require(t.AddTrack('video') and t.SetTrackName('video',2,'Agent inserts'), 'New track')
            for rec,src,length,zoom in rows:
                checkpoint()
                item=pool.AppendToTimeline([dict(mediaPoolItem=media,startFrame=src,
                    endFrame=src+length,recordFrame=t.GetStartFrame()+rec,mediaType=1,trackIndex=2)])[0]
                require(item.SetProperty('ZoomX',zoom) and item.SetProperty('ZoomY',zoom), 'Zoom')
            check(t,rows,proofs[k])
            require(pm.SaveProject(), 'Save')
        checkpoint()
        require(pm.CloseProject(p), 'Close test project')
        p=pm.LoadProject(name)
        require(p and p.GetName()==name and p.GetUniqueId()!=uid,'Reopen')
        for t in timelines(p):
            require(p.SetCurrentTimeline(t),'Select on reopen')
            check(t,plan[t.GetName()],proofs[t.GetName()])
            checkpoint()
            render(p,t,dest)
            print('Rendered',t.GetName(),flush=True)
        checkpoint()
        require(pm.SaveProject() and pm.ExportProject(name,str(dest/'Agent.drp'),True),'Backup')
    finally:
        restore(resolve,pm,uid,name,before)


def restore(resolve,pm,uid,name,before):
    active=pm.GetCurrentProject()
    if active and active.GetName()==name and active.GetUniqueId()!=uid:
        require(not active.IsRenderingInProgress() and pm.CloseProject(active),'Test still active')
        active=None
    p=active or pm.LoadProject(before[0])
    require(p and p.GetUniqueId()==uid,'Unexpected project, stopped restoration')
    if p.GetCurrentTimeline().GetUniqueId()!=before[2]:
        require(p.SetCurrentTimeline(next(x for x in timelines(p) if x.GetUniqueId()==before[2])),
                'Restore timeline')
    if resolve.GetCurrentPage()!=before[4]:
        resolve.OpenPage(before[4])
    t=p.GetCurrentTimeline()
    if t.GetCurrentTimecode()!=before[3]:
        t.SetCurrentTimecode(before[3])
    require([p.GetName(),p.GetUniqueId(),t.GetUniqueId(),t.GetCurrentTimecode(),
             resolve.GetCurrentPage()]==before,'Restore view')
    print('Restored',before[0],before[3:])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for field in ('uid','name','archive','plan','dest'):
        parser.add_argument(field)
    parser.add_argument('--approved-insert', action='store_true', required=True,
                        help='Confirm explicit approval for baked inserts on the QA copy')
    a=parser.parse_args()
    with live_access("Isolated Resolve proof pass", write=True) as checkpoint:
        import DaVinciResolveScript as d
        _execute(d.scriptapp('Resolve'),a.uid,a.name,Path(a.archive).resolve(),
                 json.loads(Path(a.plan).read_text()),Path(a.dest).resolve(),checkpoint)
