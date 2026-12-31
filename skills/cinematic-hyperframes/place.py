"""Call explicitly in a Resolve scripting session on an authorized QA timeline."""


def place(project, project_id, timeline_id, path, start, frames, *, approved_insert=False):
    """Place a complete silent movie in an empty V2 range. Never retry a write."""
    if approved_insert is not True:
        raise ValueError("Rendered V2 placement requires explicit insert approval")
    timeline = project.GetCurrentTimeline()
    if (
        not timeline
        or project.GetUniqueId() != project_id
        or timeline.GetUniqueId() != timeline_id
        or project.IsRenderingInProgress()
    ):
        raise ValueError("Verify target IDs and stop any render before placement")
    origin = timeline.GetStartFrame()
    lo = origin + start
    hi = lo + frames
    if (
        start < 0
        or frames < 1
        or hi > timeline.GetEndFrame()
        or timeline.GetTrackCount("video") < 2
    ):
        raise ValueError("Provide a V2 track and a valid interval")
    existing = timeline.GetItemListInTrack("video", 2)
    if existing is None or any(i.GetStart() < hi and i.GetEnd() > lo for i in existing):
        raise ValueError("Could not confirm a vacant V2 range")
    pool = project.GetMediaPool()
    clips = pool.ImportMedia([str(path)])
    if not clips or len(clips) != 1:
        raise RuntimeError("Inspect import before continuing")
    clip = clips[0]
    if int(clip.GetClipProperty("Frames")) != frames or float(
        clip.GetClipProperty("FPS")
    ) != float(timeline.GetSetting("timelineFrameRate")):
        raise ValueError("Check source duration and timeline rate")
    inserted = pool.AppendToTimeline(
        [
            {
                "mediaPoolItem": clip,
                "startFrame": 0,
                "endFrame": frames,
                "recordFrame": lo,
                "trackIndex": 2,
                "mediaType": 1,
            }
        ]
    )
    if (
        not inserted
        or len(inserted) != 1
        or (inserted[0].GetStart(), inserted[0].GetEnd()) != (lo, hi)
    ):
        raise RuntimeError(
            "Inspect V2 before any retry. Unexpected insertion or duration."
        )
    return start, start + frames
