"""Paste into davinci_resolve.run_script with inspect_grade or apply_pass.
Only for fresh local copies in a dedicated recovered test project.
"""

def neutral(index, gain=1.0):
    return dict(NodeIndex=index, Slope=' '.join(['%.6f' % gain]*3),
                Offset='0.000000 0.000000 0.000000', Power='1.000000 1.000000 1.000000',
                Saturation=1.0)


def correction(index, gain):
    if type(gain) in (int,float):
        if not .88<=gain<=1.12:
            raise ValueError('Invalid exposure gain')
        return neutral(index,gain)
    slope,offset=gain['slope'],gain['offset']
    if (len(slope)!=3 or len(offset)!=3 or not all(.85<=x<=1.15 for x in slope)
            or not all(-.08<=x<=.08 for x in offset)
            or (slope!=[1,1,1] and offset!=[0,0,0])):
        raise ValueError('Invalid balance trim')
    payload=neutral(index)
    payload['Slope']=' '.join('%.6f' % x for x in slope)
    payload['Offset']=' '.join('%.6f' % x for x in offset)
    return payload


def check_target(node, label, index, gain):
    correction(index,gain)
    if node != dict(
            label=label, enabled=True, tools=[], lut='', cdl=neutral(index)):
        raise ValueError('Hold: target is not an enabled neutral corrector or gain outside limits')


def nodes(item):
    graph=item.GetNodeGraph(1)
    return [dict(label=graph.GetNodeLabel(i), enabled=graph.GetNodeEnabled(i),
                 tools=graph.GetToolsInNode(i), lut=graph.GetLUT(i))
            for i in range(1,graph.GetNumNodes()+1)]


def inspect_grade(project):
    t=project.GetCurrentTimeline()
    if (not t or project.IsRenderingInProgress() or str(project.GetSetting('nodeStackLayers'))!='1'
            or project.GetSetting('colorScienceMode')!='davinciYRGB'
            or t.GetTrackCount('video')!=1 or t.GetNodeGraph().GetNumNodes()!=0):
        raise ValueError('Hold: require idle single-layer YRGB lab, V1 only, empty timeline graph')
    clips=[]
    for item in t.GetItemListInTrack('video',1):
        version=item.GetCurrentVersion()
        if item.GetColorGroup() is not None or version['versionType']!=0 or not item.GetClipEnabled():
            raise ValueError('Hold: grouped, remote or disabled clip')
        clips.append(dict(item=item.GetUniqueId(), media=item.GetMediaPoolItem().GetUniqueId(),
                          start=item.GetStart(), frames=item.GetDuration(), version=version,
                          nodes=nodes(item)))
    return dict(project=project.GetUniqueId(), timeline=t.GetUniqueId(), clips=clips,
                working=project.GetSetting('colorSpaceTimeline'), output=project.GetSetting('colorSpaceOutput'))


def apply_pass(project, expected, targets):
    """One bounded CDL per new item. No retries on partial or ambiguous writes."""
    if not project.GetName().startswith('ColorLab-') or not targets or inspect_grade(project)!=expected:
        raise ValueError('Hold: lab or inventory changed')
    items=project.GetCurrentTimeline().GetItemListInTrack('video',1)
    if len(items)!=len(targets):
        raise ValueError('Hold: incomplete shot list')
    for item, clip, target in zip(items,expected['clips'],targets):
        if target is None:
            continue
        index,label,gain=target
        if type(index)!=int or not 1<=index<=len(clip['nodes']):
            raise ValueError('Hold: invalid node')
        check_target(dict(clip['nodes'][index-1],cdl=item.GetCDL(index)),label,index,gain)
    report=[]
    for item, target in zip(items,targets):
        if target is None:
            report.append(None)
            continue
        index,label,gain=target
        payload=correction(index,gain)
        if gain!=1 and not item.SetCDL(payload):
            raise RuntimeError('Stop: ambiguous write, inspect before recovery')
        actual=item.GetCDL(index)
        if actual!=payload:
            raise RuntimeError('Stop: CDL readback mismatch')
        report.append(actual)
    after=inspect_grade(project)
    for old,new,target in zip(expected['clips'],after['clips'],targets):
        if target is None:
            continue
        index,label,gain=target
        entry=new['nodes'][index-1]
        # 21.2.1 marks the saturation group even when the CDL reads 1.0.
        if entry['tools'] not in ([],['Primary Balance'],['Primary Balance','Saturation, Hue & Lum Mix']):
            raise RuntimeError('Stop: unexpected tool')
        entry['tools']=old['nodes'][index-1]['tools']
    if after!=expected:
        raise RuntimeError('Stop: graph changed outside the requested correction')
    return report
