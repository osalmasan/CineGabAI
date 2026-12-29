# Paste into davinci_resolve.run_script with injected project and resolve.
# Read-only. Use a stationary timeline. Do not accept partial results.
cut = project.GetCurrentTimeline()
result = {
    "project_id": project.GetUniqueId(), "timeline_id": cut.GetUniqueId(),
    "start": cut.GetStartFrame(), "fps": cut.GetSetting("timelineFrameRate"),
    "tracks": {}, "items": {}
}
for kind in ("video", "audio", "subtitle"):
    for index in range(1, cut.GetTrackCount(kind) + 1):
        track = kind + str(index)
        result["tracks"][track] = {
            "name": cut.GetTrackName(kind, index),
            "enabled": cut.GetIsTrackEnabled(kind, index),
            "locked": cut.GetIsTrackLocked(kind, index)
        }
        for item in cut.GetItemListInTrack(kind, index):
            uid = item.GetUniqueId()
            if not uid or uid in result["items"]:
                raise ValueError("Missing or duplicate item ID")
            source = item.GetMediaPoolItem()
            result["items"][uid] = {
                "track": track, "name": item.GetName(), "enabled": item.GetClipEnabled(),
                "start": item.GetStart(True), "end": item.GetEnd(True),
                "source_id": source.GetUniqueId() if source else None,
                "source_start": item.GetSourceStartFrame() if source else None,
                "source_end": item.GetSourceEndFrame() if source else None
            }
live = resolve.GetProjectManager().GetCurrentProject()
if (live.GetUniqueId() != result["project_id"] or
        live.GetCurrentTimeline().GetUniqueId() != result["timeline_id"]):
    raise ValueError("Project or timeline changed during capture")
