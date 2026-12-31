"""Resolve-side functions appended to resolve_grade.py by pipeline.py."""


def source_inventory(project):
    inv = inspect_grade(project)
    t = project.GetCurrentTimeline()
    if (not inv['clips'] or inv['working'] != 'DaVinci WG/Intermediate'
            or inv['output'] != 'Rec.709 (Scene)'):
        raise ValueError('Require the verified DWG/Intermediate YRGB setup')
    for clip, item in zip(inv['clips'], t.GetItemListInTrack('video', 1)):
        if len(clip['nodes']) != 1:
            raise ValueError('Expected fresh single-node sources')
        check_target(dict(clip['nodes'][0], cdl=item.GetCDL(1)), '', 1, 1)
        media = item.GetMediaPoolItem()
        if media.GetClipProperty('Data Level') != 'Auto':
            raise ValueError('Check explicit levels before applying a profile')
        clip.update(path=media.GetClipProperty('File Path'), source=item.GetSourceStartFrame())
    inv['preset_safe'] = can_import_inputs(project)
    return inv


def load_templates(items, templates):
    """Copy only within a new, preflighted duplicate before any shot trims."""
    buckets = {}
    for item, template in zip(items, templates, strict=True):
        buckets.setdefault(template, []).append(item)
    for template, members in buckets.items():
        first, rest = members[0], members[1:]
        graph = first.GetNodeGraph(1)
        if not graph.ApplyGradeFromDRX(template,0):
            raise RuntimeError('CST still rejected')
        if not first.GetNodeGraph(1).SetNodeEnabled(11,False):
            raise RuntimeError('Cannot bypass film node')
        if rest and not first.CopyGrades(rest):
            raise RuntimeError('Partial template copy. Inspect the duplicate.')


INPUT_KEYS = ('sony-slog3-cine', 'nano-dlog-m', 'iphone-sdr')
PRESET_PREFIX = 'CineGabAI preset '


def can_import_inputs(project):
    groups = project.GetColorGroupsList()
    return groups is not None and all(
        not group.GetName().casefold().startswith(PRESET_PREFIX.casefold()) for group in groups)


def import_inputs(project, seed):
    """Transfer only new groups. A matching name could link an existing grade."""
    if not can_import_inputs(project):
        raise ValueError('Group collision risk')
    source = project.GetCurrentTimeline()
    old = {project.GetTimelineByIndex(i+1).GetUniqueId() for i in range(project.GetTimelineCount())}
    count = len(project.GetColorGroupsList())
    carrier = project.GetMediaPool().ImportTimelineFromFile(seed, dict(importSourceClips=False))
    if (not carrier or carrier.GetUniqueId() in old or not project.SetCurrentTimeline(carrier)):
        raise RuntimeError('Cannot load input preset')
    items = carrier.GetItemListInTrack('video',1)
    groups = {}
    if len(items) != 3 or len(project.GetColorGroupsList()) != count+3:
        raise RuntimeError('Unexpected preset structure')
    for key, item in zip(INPUT_KEYS, items):
        group = item.GetColorGroup()
        if (not group or group.GetName() != PRESET_PREFIX+key
                or len(group.GetClipsInTimeline(carrier)) != 1):
            raise RuntimeError('Unexpected input preset membership')
        groups[key] = group
    for item in items:
        if not item.RemoveFromColorGroup() or item.GetColorGroup():
            raise RuntimeError('Cannot isolate preset')
    if not project.SetCurrentTimeline(source):
        raise RuntimeError('Cannot return to duplicate')
    return groups, carrier


def normalize(project, expected, routes, templates, lut, name, seed=None):
    """Apply only the verified local 13-node CST pack on a new timeline."""
    if not name.strip() or expected != source_inventory(project):
        raise ValueError('Source inventory changed or empty destination')
    if not project.GetName().startswith(('ScopeLab-', 'ColorLab-')):
        raise ValueError('Require an isolated grading lab')
    if len(routes) != len(expected['clips']) or len(templates) != len(routes):
        raise ValueError('Incomplete routes')
    for idx in range(1, project.GetTimelineCount()+1):
        if project.GetTimelineByIndex(idx).GetName() == name:
            raise ValueError('Choose a new timeline name')
    for clip, route in zip(expected['clips'], routes):
        if clip['path'] != route['path']:
            raise ValueError('Mismatched media')
    source = project.GetCurrentTimeline()
    dest = source.DuplicateTimeline(name)
    if not dest or not project.SetCurrentTimeline(dest):
        raise RuntimeError('Could not activate duplicate')
    copied = source_inventory(project)
    original_ids = {c['item'] for c in expected['clips']}
    if copied['timeline'] == expected['timeline'] or len(copied['clips']) != len(routes):
        raise RuntimeError('Unexpected timeline copy')
    for old, new in zip(expected['clips'], copied['clips']):
        if new['item'] in original_ids or dict(new, item=old['item']) != old:
            raise RuntimeError('Clip identity changed')
    group = None
    report = []
    items = dest.GetItemListInTrack('video',1)
    load_templates(items, templates)
    imported, carrier = import_inputs(project, seed) if seed else ({}, None)
    for key, camera in imported.items():
        prefix = 'Nano' if key=='nano-dlog-m' else key
        if not camera.SetName(prefix+' '+dest.GetUniqueId()):
            raise RuntimeError('Cannot name private group')
    for item, route in zip(items, routes):
        if imported:
            camera = imported[route['profile']]
            if not item.AssignToColorGroup(camera):
                raise RuntimeError('Cannot assign imported group')
        elif route['profile'] == 'nano-dlog-m':
            if group is None:
                group = project.AddColorGroup('Nano '+dest.GetUniqueId())
                if not group:
                    raise RuntimeError('No private Nano group')
                pre = group.GetPreClipNodeGraph()
                if (pre.GetNumNodes()!=1 or pre.GetLUT(1) or pre.GetToolsInNode(1)
                        or not pre.GetNodeEnabled(1) or not pre.SetLUT(1,lut) or pre.GetLUT(1)!=lut):
                    raise RuntimeError('Nano input LUT failed')
            if not item.AssignToColorGroup(group) or item.GetColorGroup().GetName()!=group.GetName():
                raise RuntimeError('Nano group mismatch')
        graph = item.GetNodeGraph(1)
        if (graph.GetNumNodes()!=13 or graph.GetNodeLabel(11)!='FILM LUT'
                or graph.GetNodeEnabled(11) is not False):
            raise RuntimeError('Unexpected look state')
        for k in (1,10):
            if not graph.GetNodeEnabled(k) or 'OFX: Color Space Transform' not in graph.GetToolsInNode(k):
                raise RuntimeError('Missing input or output CST')
        report.append(dict(item=item.GetUniqueId(), profile=route['profile']))
    if carrier and not project.GetMediaPool().DeleteTimelines([carrier]):
        raise RuntimeError('Cannot retire temporary input timeline')
    if not project.SetCurrentTimeline(source) or source_inventory(project)!=expected:
        raise RuntimeError('Source changed, stop and inspect')
    if not project.SetCurrentTimeline(dest):
        raise RuntimeError('Cannot reactivate result')
    return dict(timeline=dest.GetUniqueId(), clips=report, status='render and verify')


def stage_groups(project, expected, routes, templates, lut, name, groups, seed=None):
    """Stage a private copy and transfer the shared CSTs when a preset is available."""
    report = normalize(project, expected, routes, templates, lut, name, seed)
    timeline = project.GetCurrentTimeline()
    items = timeline.GetItemListInTrack('video', 1)
    for key, indices in groups.items():
        if seed or key == 'nano-dlog-m':
            group = items[indices[0]].GetColorGroup()
        else:
            group = project.AddColorGroup(key+' '+timeline.GetUniqueId())
            if not group:
                raise RuntimeError('Cannot create private group')
            for i in indices:
                if items[i].GetColorGroup() or not items[i].AssignToColorGroup(group):
                    raise RuntimeError('Cannot assign camera group')
        if any(items[i].GetColorGroup().GetName()!=group.GetName() for i in indices):
            raise RuntimeError('Incorrect camera membership')
    plan = dict(timeline=report['timeline'], groups=groups, items=[c.GetUniqueId() for c in items])
    if seed:
        activate_groups(project, plan)
        return dict(plan, status='Grouped. Verify reference pixels before grading')
    return dict(plan, status='Copy CSTs and verify before grading')


def graph_state(graph):
    return [[graph.GetNodeLabel(i), graph.GetNodeEnabled(i), graph.GetToolsInNode(i),
             graph.GetLUT(i)] for i in range(1, graph.GetNumNodes()+1)]


def shared_state(project, plan):
    t = project.GetCurrentTimeline()
    if (project.IsRenderingInProgress() or t.GetUniqueId() != plan['timeline']
            or not project.GetName().startswith(('ScopeLab-', 'ColorLab-'))
            or t.GetTrackCount('video') != 1 or str(project.GetSetting('nodeStackLayers')) != '1'):
        raise ValueError('Wrong timeline or lab state')
    items = t.GetItemListInTrack('video', 1)
    groups = plan['groups']
    if sorted(i for ids in groups.values() for i in ids) != list(range(len(items))):
        raise ValueError('Incomplete group coverage')
    state = dict(groups=groups, pre={}, post={}, timeline=graph_state(t.GetNodeGraph()),
                 items=[c.GetUniqueId() for c in items])
    if state['items'] != plan['items']:
        raise ValueError('Clip identity changed')
    for key, ids in groups.items():
        name = ('Nano' if key == 'nano-dlog-m' else key)+' '+plan['timeline']
        for i in ids:
            group = items[i].GetColorGroup()
            if not group or group.GetName() != name:
                raise ValueError('Group membership changed. Recheck timeline.')
        state['pre'][key] = graph_state(group.GetPreClipNodeGraph())
        state['post'][key] = graph_state(group.GetPostClipNodeGraph())
    return state


def activate_groups(project, plan):
    """Only disable the local copies after all shared graph checks pass."""
    state = shared_state(project, plan)
    if state['timeline'] not in ([], [['', True, [], '']]):
        raise ValueError('Expected one fresh timeline look slot')
    cst = ['OFX: Color Space Transform']
    for key, pre in state['pre'].items():
        if key == 'nano-dlog-m':
            lut = 'DJI/DJI OSMO Osmo Nano D-Log M to Rec.709 V1.cube'
            if not pre or not pre[0][1] or pre[0][3] != lut:
                raise ValueError('Missing Nano LUT')
            pre = pre[1:]
        if pre != [['>DWG', True, cst, '']] or state['post'][key] != [['>709', True, cst, '']]:
            raise ValueError('Missing or extra group processing')
    items = project.GetCurrentTimeline().GetItemListInTrack('video', 1)
    for item in items:
        graph = graph_state(item.GetNodeGraph(1))
        if (item.GetCurrentVersion()['versionType'] != 0 or not item.GetClipEnabled()
                or len(graph) != 13 or graph[0] != ['>DWG', True, cst, '']
                or graph[9] != ['>709', True, cst, ''] or graph[10][1]):
            raise ValueError('Unexpected local grade')
    for item in items:
        graph = item.GetNodeGraph(1)
        for i in (1,10):
            if not graph.SetNodeEnabled(i, False) or graph.GetNodeEnabled(i) is not False:
                raise RuntimeError('Partial handoff. Inspect before recovery.')
    return state


def grouped_trim(project, plan, expected, node, trims):
    """A single pass on fresh clip correctors, leaving both shared graphs alone."""
    labels = {2:'EXP', 3:'BALANCE', 4:'EXTRA', 12:'HSL', 13:'CHECK'}
    if node not in labels or shared_state(project, plan) != expected:
        raise ValueError('Invalid node or changed shared state')
    items = project.GetCurrentTimeline().GetItemListInTrack('video', 1)
    if len(items) != len(trims):
        raise ValueError('Incomplete trim list')
    for item, trim in zip(items, trims):
        graph = nodes(item)
        if (item.GetCurrentVersion()['versionType'] != 0 or not item.GetClipEnabled()
                or len(graph)!=13 or any(graph[k-1]['enabled'] for k in (1,10,11))):
            raise ValueError('Verify active group routing')
        if trim is not None:
            check_target(dict(graph[node-1], cdl=item.GetCDL(node)), labels[node], node, trim)
    for item, trim in zip(items, trims):
        if trim is not None:
            value = correction(node, trim)
            if not item.SetCDL(value) or item.GetCDL(node) != value:
                raise RuntimeError('Ambiguous trim. Inspect before recovery.')
    if shared_state(project, plan) != expected:
        raise RuntimeError('Shared grade changed')
    return [item.GetCDL(node) for item in items]


def finish_groups(project, plan, expected, lut):
    state = shared_state(project, plan)
    if state != expected or state['timeline'] != [['', True, [], '']]:
        raise ValueError('Verify shared graphs and empty timeline slot')
    t = project.GetCurrentTimeline()
    for item in t.GetItemListInTrack('video',1):
        graph = item.GetNodeGraph(1)
        if graph.GetNumNodes()!=13 or any(graph.GetNodeEnabled(i) for i in (1,10,11)):
            raise ValueError('Check clip routing before styling')
    graph = t.GetNodeGraph()
    if not graph.SetLUT(1, lut) or graph.GetLUT(1) != lut:
        raise RuntimeError('Cannot verify timeline look')
    return shared_state(project, plan)
