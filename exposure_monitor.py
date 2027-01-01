"""Timeline-only, post-output false color. Caller owns the authorized live session."""
from contextlib import contextmanager
from resolve_edition import current

LABEL = 'False Color | Monitor'


def _monitors(graph):
    count = graph.GetNumNodes()
    if type(count) is not int or count < 0:
        raise RuntimeError('Cannot verify timeline node count')
    for index in range(1, count + 1):
        label = graph.GetNodeLabel(index)
        tools = graph.GetToolsInNode(index)
        if not isinstance(tools, (list, tuple)) or not isinstance(label, str):
            raise RuntimeError('Cannot verify timeline tools')
        if label == LABEL or any('falsecolor' in str(t).lower().replace(' ', '') for t in tools):
            yield index


def require_clean(timeline):
    """Refuse a picture render with an active or unreadable timeline diagnostic."""
    graph = timeline.GetNodeGraph()
    for index in _monitors(graph):
        if graph.GetNodeEnabled(index) is not False:
            raise RuntimeError('Bypass timeline False Color and verify the clean image before rendering')


@contextmanager
def monitor(project, timeline_id, *, verified_output_tail):
    """Inspect a prepared, bypassed Studio node on an isolated timeline.

    Verify the RGB wiring and output path externally. Node indices do not prove
    signal order. Never add a second CST or toggle a pre-existing user effect.
    """
    timeline = project.GetCurrentTimeline()
    caps = current()
    if (verified_output_tail is not True or not caps.studio or caps.source != 'live'
            or project.IsRenderingInProgress() is not False
            or not timeline_id or timeline.GetUniqueId() != timeline_id
            or project.GetSetting('colorScienceMode') != 'davinciYRGB'
            or project.GetSetting('colorSpaceOutput') != 'Rec.709 Gamma 2.4'):
        raise ValueError('Use a confirmed post-transform SDR proof for offline analysis')
    graph = timeline.GetNodeGraph()
    indices = list(_monitors(graph))
    if len(indices) != 1:
        raise ValueError('Verify one final timeline False Color monitor')
    index = indices[0]
    if (graph.GetNodeLabel(index) != LABEL or graph.GetToolsInNode(index) != ['False Color']
            or graph.GetNodeEnabled(index) is not False):
        raise ValueError('Expected the dedicated, bypassed False Color node')
    try:
        if not graph.SetNodeEnabled(index, True) or graph.GetNodeEnabled(index) is not True:
            raise RuntimeError('Cannot verify False Color activation')
        yield
    finally:
        if (graph.GetNodeLabel(index) != LABEL or graph.GetToolsInNode(index) != ['False Color']
                or not graph.SetNodeEnabled(index, False) or graph.GetNodeEnabled(index) is not False):
            raise RuntimeError('Check timeline monitor identity and bypass before continuing')
