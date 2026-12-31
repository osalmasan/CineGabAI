"""Read the active Resolve project through its installed local Python bridge."""
import argparse
import json
from pathlib import Path


def checked(pm, uid):
    project = pm.GetCurrentProject()
    if not uid or not project or project.GetUniqueId() != uid:
        raise ValueError('Expected project is not active')
    return project


def folders(pm, uid):
    pending = [checked(pm, uid).GetMediaPool().GetRootFolder()]
    while pending:
        folder = pending.pop()
        yield folder.GetName(), folder
        pending.extend(folder.GetSubFolderList())


def lookup(pm, uid, query, offset):
    if offset < 0:
        raise ValueError('Negative offset')
    names = sorted(name for name, _ in folders(pm, uid)
                   if query.casefold() in name.casefold())
    checked(pm, uid)
    return dict(total=len(names), offset=offset, bins=names[offset:offset+20])


def inventory(pm, uid, names):
    selected = dict.fromkeys(names)
    if not selected or len(selected) != len(names) or not all(names):
        raise ValueError('Supply distinct exact bin names')
    for name, folder in folders(pm, uid):
        if name in selected:
            if selected[name] is not None:
                raise ValueError('Ambiguous bin name. Select unique bins instead.')
            selected[name] = folder
    if None in selected.values():
        raise ValueError('Missing bin. Check names with lookup.')
    rows, issues, counts = [], [], {}
    for name, folder in selected.items():
        before = len(rows)
        for item in folder.GetClipList():
            path = item.GetClipProperty('File Path')
            if path and Path(path).is_absolute() and Path(path).is_file():
                rows.append([name, path])
            else:
                issues.append([name, path])
        counts[name] = len(rows) - before
    checked(pm, uid)
    return sorted(rows), issues, dict(counts=counts, online=len(rows), unresolved=len(issues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project_id')
    sub = parser.add_subparsers(dest='action', required=True)
    search = sub.add_parser('lookup')
    search.add_argument('query', nargs='?', default='')
    search.add_argument('--offset', type=int, default=0)
    scan = sub.add_parser('scan')
    scan.add_argument('dest', type=Path)
    scan.add_argument('bins', nargs='+')
    args = parser.parse_args()
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from resolve_guard import live_access
    with live_access("Read project inventory"):
        _discover(args)


def _discover(args):
    import DaVinciResolveScript
    pm = DaVinciResolveScript.scriptapp('Resolve').GetProjectManager()
    if args.action == 'lookup':
        result = lookup(pm, args.project_id, args.query, args.offset)
    else:
        rows, issues, result = inventory(pm, args.project_id, args.bins)
        args.dest.mkdir(mode=0o700, parents=True, exist_ok=False)
        (args.dest/'issues.json').write_text(json.dumps(issues))
        (args.dest/'scope.json').write_text(json.dumps(dict(project=args.project_id, **result)))
        (args.dest/'raw.json').write_text(json.dumps(rows))
    print(json.dumps(result, ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    main()
