"""Read-only timeline context for the davinci_resolve run_script bridge."""


def context_script(frame, root):
    return f'''t = project.GetCurrentTimeline()
at = t.GetStartFrame() + {int(frame)}
assert t.GetStartFrame() <= at < t.GetEndFrame()
root = {str(root).rstrip('/')+'/'!r}
used = set()
near = []
for track in range(1, t.GetTrackCount("video")+1):
 if not t.GetIsTrackEnabled("video",track): continue
 for item in t.GetItemListInTrack("video",track):
  if not item.GetClipEnabled(): continue
  media = item.GetMediaPoolItem()
  if not media: continue
  path = media.GetClipProperty("File Path")
  if not path or not path.startswith(root): continue
  used.add(path)
  distance = max(item.GetStart()-at, at-item.GetEnd(), 0)
  near.append((distance,path,item.GetStart()-at,item.GetDuration()))
result = dict(project=project.GetUniqueId(),timeline=t.GetUniqueId(),frame=at,
              rate=t.GetSetting("timelineFrameRate"),used=sorted(used),
              neighbors=[dict(path=p,offset=o,length=n) for d,p,o,n in sorted(near)[:6]])'''


def audition_script(rows, name, original_id=None, timeline_id=None, sound=None):
    """Create a separate project. Stop on an uncertain write, never retry appends."""
    from pathlib import Path
    from broll import stamp
    if not name.strip() or not rows or len({r['path'] for r in rows})!=len(rows):
        raise ValueError('Choose distinct checked clips and a fresh project name')
    rate = round(rows[0]['fps'],2)
    cuts = []
    markers = []
    for row in rows:
        path = Path(row['path'])
        if (not row.get('checked') or not path.is_absolute() or stamp(path)!=row['stamp']
                or abs(row['fps']-rate)>.001 or not 0<=row['in']<row['out']<=row['frames']):
            raise ValueError('Check grade-independent source timing, rate and version first')
        markers.append((str(row.get('role','')),str(row.get('id',''))))
        cuts.append((str(path),int(row['frames']),int(row['in']),int(row['out'])))
    if not original_id or not timeline_id:
        raise ValueError('Bind the project and timeline before switching')
    return f'''pm = resolve.GetProjectManager()
assert project.GetUniqueId()=={original_id!r} and not project.IsRenderingInProgress()
old = project.GetCurrentTimeline()
assert old.GetUniqueId()=={timeline_id!r}
name = {name!r}
assert name not in pm.GetProjectListInCurrentFolder()
assert pm.SaveProject()
lab = pm.CreateProject(name)
assert lab and lab.GetUniqueId()!={original_id!r}
assert lab.SetSetting("timelineFrameRate",{str(rate)!r})
pool = lab.GetMediaPool()
cuts = {cuts!r}
media = pool.ImportMedia([r[0] for r in cuts])
assert media and len(media)==len(cuts)
by_path = {{m.GetClipProperty("File Path"):m for m in media}}
draft = pool.CreateEmptyTimeline(name)
assert draft and lab.SetCurrentTimeline(draft) and draft.GetUniqueId()!={timeline_id!r}
assert abs(float(draft.GetSetting("timelineFrameRate"))-{rate})<.001
cursor = draft.GetStartFrame()
proof = []
markers = {markers!r}
for (path,frames,start,end),(role,uid) in zip(cuts,markers):
 m = by_path[path]
 assert int(m.GetClipProperty("Frames"))==frames and abs(float(m.GetClipProperty("FPS"))-{rate})<.001
 added = pool.AppendToTimeline([dict(mediaPoolItem=m,mediaType=1,startFrame=start,endFrame=end)])
 assert added and len(added)==1
 i = added[0]
 assert i.GetMediaPoolItem().GetUniqueId()==m.GetUniqueId()
 assert i.GetStart()==cursor and i.GetLeftOffset()==start and i.GetDuration()==end-start
 if role:
  assert draft.AddMarker(cursor-draft.GetStartFrame(),'Blue',role.title(),uid,1)
 cursor = i.GetEnd()
 proof.append([i.GetLeftOffset(),i.GetDuration(),cursor])
assert len(draft.GetItemListInTrack("video",1))==len(cuts)
assert not any(draft.GetItemListInTrack("audio",a) for a in range(1,draft.GetTrackCount("audio")+1))
sound = {str(Path(sound).resolve()) if sound else None!r}
if sound:
 audio = pool.ImportMedia([sound])
 assert audio and len(audio)==1 and audio[0].GetClipProperty("File Path")==sound
 begin = draft.GetStartFrame()
 added = pool.AppendToTimeline([dict(mediaPoolItem=audio[0],mediaType=2,trackIndex=1,
                                     recordFrame=begin,startFrame=0,endFrame=cursor-begin)])
 assert added and len(added)==1 and added[0].GetStart()==begin and added[0].GetEnd()==cursor
assert draft.GetEndFrame()==cursor and pm.SaveProject()
result = [lab.GetUniqueId(),draft.GetUniqueId(),proof]'''
