# /// script
# requires-python = ">=3.12"
# dependencies = ["av==19.1.0", "numpy==2.6.0", "pillow==13.0.0", "tiktoken==0.14.0"]
# ///
"""Private project cache. Run with uv run --python 3.12 travel.py --help."""
import argparse
from functools import cache
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

MEDIA = set('.mov .mp4 .m4v .mxf .avi .webm .mkv .mts .m2ts .braw .r3d .insv .mpg .3gp'.split())
PHASES = 'discover shape assemble effects review look finish delivery'.split()


def encode(item):
    return json.dumps(item, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


@cache
def encoding():
    import tiktoken
    cache_dir = Path(os.environ.setdefault('TIKTOKEN_CACHE_DIR',
                     str(Path.home()/'.cache/travel-tokenizer')))
    file = cache_dir/'fb374d419588a4632f3f557e76b4b70aebbca790'
    expected = '446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d'
    if not file.is_file() or digest(file) != expected:
        raise ValueError('Missing or damaged local vocabulary. Run travel.py setup as documented.')
    return tiktoken.get_encoding('o200k_base')


def tokens(text):
    return len(encoding().encode_ordinary(text))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def proof_paths(value):
    if value is None or (isinstance(value, str) and value.strip()):
        return value
    if (isinstance(value, list) and len(value) == 2
            and all(isinstance(v, str) and v.strip() for v in value)
            and value[0].strip() != value[1].strip()):
        return value
    raise ValueError('proof must be a path or two distinct unlabeled paths')


class Project:
    def __init__(self, directory):
        self.home = Path(directory).resolve()
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.home/'travel.sqlite')
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT);
            CREATE TABLE IF NOT EXISTS media(hash TEXT PRIMARY KEY, folder TEXT, data TEXT);
            CREATE TABLE IF NOT EXISTS active(id TEXT PRIMARY KEY, path TEXT UNIQUE, hash TEXT);
            CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY, data TEXT);
            CREATE TABLE IF NOT EXISTS decisions(rev INTEGER PRIMARY KEY, data TEXT);
            CREATE TABLE IF NOT EXISTS usage(phase TEXT, count INTEGER);
        """)

    def scan(self, root, analyzer=None):
        root = Path(root).resolve(strict=True)
        if not root.is_dir() or self.home.is_relative_to(root) or root.is_relative_to(self.home):
            raise ValueError('separate cache and media directories required')
        if analyzer is None:
            from adaptive import analyze as analyzer
        version = digest(Path(sys.modules[analyzer.__module__].__file__))
        report = dict(decoded=0, reused=0, errors={}, skipped=0)
        with self.db as db:
            db.execute("INSERT OR IGNORE INTO settings VALUES('root',?)", (str(root),))
            if db.execute("SELECT value FROM settings WHERE key='root'").fetchone()[0] != str(root):
                raise ValueError('project already belongs to a different media root')
            db.execute('DELETE FROM active')
            def failed(error):
                raise error
            for directory, dirs, files in os.walk(root, onerror=failed):
                report['skipped'] += sum((Path(directory)/d).is_symlink() for d in dirs)
                for name in sorted(files):
                    path = Path(directory)/name
                    rel = str(path.relative_to(root))
                    if path.is_symlink() or path.suffix.lower() not in MEDIA or not path.is_file():
                        report['skipped'] += 1
                        continue
                    try:
                        initial = path.stat()
                        key = digest(path) + version
                        hit = db.execute('SELECT folder,data FROM media WHERE hash=?', (key,)).fetchone()
                        if hit and all((self.home/hit[0]/s['file']).is_file()
                                       for s in json.loads(hit[1])['samples']):
                            report['reused'] += 1
                        else:
                            dest = Path(tempfile.mkdtemp(dir=self.home, prefix='frames-'))
                            data = analyzer(path, dest)
                            if not data['samples']:
                                raise ValueError('no samples')
                            if digest(path) + version != key:
                                raise ValueError('source changed during analysis')
                            db.execute('REPLACE INTO media VALUES(?,?,?)', (key, dest.name, encode(data)))
                            report['decoded'] += 1
                        current = path.stat()
                        if (initial.st_ino, initial.st_ctime_ns) != (current.st_ino, current.st_ctime_ns):
                            raise ValueError('source changed during scan')
                    except (OSError, ValueError, RuntimeError) as error:
                        report['errors'][rel] = str(error)
                        continue
                    uid = hashlib.sha256(os.fsencode(rel) + key[:64].encode()).hexdigest()[:16]
                    db.execute('INSERT INTO active VALUES(?,?,?)', (uid, rel, key))
            db.execute("REPLACE INTO settings VALUES('scan',?)", (encode(report),))
        return report

    def rows(self, query=''):
        words = query.casefold().split()
        result = []
        for uid, path, raw, notes in self.db.execute("""
            SELECT a.id,a.path,m.data,n.data FROM active a JOIN media m USING(hash)
            LEFT JOIN notes n USING(id) ORDER BY a.path"""):
            if not all(w in (path+' '+(notes or '')).casefold() for w in words):
                continue
            data = json.loads(raw)
            result.append(dict(id=uid, path=path, fps=data['fps'], frames=data['frames'],
                               warnings=data['warnings'], note=json.loads(notes or '{}')))
        return result

    def inspect(self, uid):
        row = self.db.execute("""SELECT path,folder,m.data,n.data FROM active JOIN media m USING(hash)
                                 LEFT JOIN notes n USING(id) WHERE id=?""", (uid,)).fetchone()
        if not row:
            raise ValueError('unknown or stale source id')
        path, folder, data, note = row
        return dict(id=uid, path=path, folder=str(self.home/folder),
                    analysis=json.loads(data), note=json.loads(note or '{}'))

    def annotate(self, uid, note):
        if not isinstance(note, dict) or not note.get('evidence'):
            raise ValueError('provide a note object with evidence status')
        previous = self.inspect(uid)['note']
        merged = previous | note
        if 'beats' in note:
            if not isinstance(note['beats'], list):
                raise ValueError('beats must be an array')
            beats = previous.get('beats', []).copy()
            for beat in note['beats']:
                if not isinstance(beat, dict):
                    raise ValueError('each beat needs a record')
                entry = dict(beat, evidence=beat.get('evidence', note['evidence']))
                if entry not in beats:
                    beats.append(entry)
            merged['beats'] = beats
        with self.db:
            self.db.execute('REPLACE INTO notes VALUES(?,?)', (uid, encode(merged)))

    def memory(self):
        row = self.db.execute('SELECT rev,data FROM decisions ORDER BY rev DESC LIMIT 1').fetchone()
        return (row[0], json.loads(row[1])) if row else (0, {})

    def remember(self, patch):
        with self.db:
            rev, old = self.memory()
            new = old | patch
            proof_paths(new.get("proof"))
            pins = new.get('pins', [])
            if not isinstance(pins, list):
                raise ValueError('pins must be an array')
            for uid in pins:
                self.inspect(uid)
            self.db.execute('INSERT INTO decisions VALUES(?,?)', (rev+1, encode(new)))
        return rev+1

    def catalog(self, offset=0, budget=1200):
        """Lossless column layout for exhaustive review without repeated brief or pins."""
        if offset < 0:
            raise ValueError('invalid offset')
        rows = self.rows()
        columns = list(rows[0]) if rows else []
        page = dict(columns=columns, total=len(rows), offset=offset, rows=[])
        used = tokens(encode(page))
        for row in rows[offset:]:
            values = [row[field] for field in columns]
            used += tokens(encode(values)) + 1
            if used > budget and page['rows']:
                break
            page['rows'].append(values)
        while page['rows'] and tokens(encode(page)) > budget:
            page['rows'].pop()
        if (not page['rows'] and offset < len(rows)) or tokens(encode(page)) > budget:
            raise ValueError('increase budget for catalog')
        return page

    def packet(self, phase, query='', limit=10, budget=1200, offset=0):
        if phase not in PHASES or limit < 1 or offset < 0:
            raise ValueError('invalid phase, limit or offset')
        rev, memory = self.memory()
        scan = self.db.execute("SELECT value FROM settings WHERE key='scan'").fetchone()
        if not scan:
            raise ValueError('scan media first')
        report = json.loads(scan[0])
        all_rows = self.rows()
        result = dict(phase=phase, revision=rev, inventory=len(all_rows),
                      unreadable=len(report['errors']), skipped=report['skipped'],
                      flagged=sum(bool(r['warnings']) for r in all_rows),
                      unlogged=sum(not r['note'] for r in all_rows))
        if phase == 'review':
            result['proof'] = proof_paths(memory.get('proof'))
            if tokens(encode(result)) > budget:
                raise ValueError('increase budget for proof')
            return result
        by_id = {r['id']:r for r in all_rows}
        pins = list(dict.fromkeys(memory.get('pins', [])))
        if any(uid not in by_id for uid in pins):
            raise ValueError('missing pin, reconcile sources and update memory before proceeding')
        candidates = [r for r in (self.rows(query) if query else all_rows) if r['id'] not in pins]
        result.update(memory=memory, shots=[by_id[uid] for uid in pins],
                      matched=len(candidates), offset=offset, omitted=len(all_rows)-len(pins))
        if tokens(encode(result)) > budget:
            raise ValueError('increase budget for decisions and pins')
        for row in candidates[offset:]:
            if len(result['shots']) >= limit:
                break
            result['shots'].append(row)
            result['omitted'] -= 1
            if tokens(encode(result)) > budget:
                result['shots'].pop()
                result['omitted'] += 1
                if len(result['shots']) == len(pins):
                    raise ValueError('increase budget to fit next shot')
                break
        return result

    def profile(self, phase, text):
        count = tokens(text)
        with self.db:
            self.db.execute('INSERT INTO usage VALUES(?,?)', (phase, count))
            total = self.db.execute('SELECT SUM(count) FROM usage WHERE phase=?', (phase,)).fetchone()[0]
        return dict(tokens=count, phase_total=total)


def main():
    if sys.argv[1:] == ['setup']:
        import tiktoken
        os.environ.setdefault('TIKTOKEN_CACHE_DIR', str(Path.home()/'.cache/travel-tokenizer'))
        tiktoken.get_encoding('o200k_base')
        print('Verified', encoding().name)
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path, help='private directory outside the footage tree')
    commands = parser.add_subparsers(dest='cmd', required=True)
    commands.add_parser('scan').add_argument('root', type=Path)
    commands.add_parser('inspect').add_argument('id')
    note = commands.add_parser('note')
    note.add_argument('id')
    note.add_argument('json')
    commands.add_parser('remember').add_argument('json')
    commands.add_parser('memory')
    commands.add_parser('history')
    commands.add_parser('status')
    profile = commands.add_parser('profile')
    profile.add_argument('phase')
    profile.add_argument('text', type=Path)
    catalog = commands.add_parser('catalog')
    catalog.add_argument('--budget', type=int, default=1200)
    catalog.add_argument('--offset', type=int, default=0)
    packet = commands.add_parser('packet')
    packet.add_argument('phase', choices=PHASES)
    packet.add_argument('--query', default='')
    packet.add_argument('--budget', type=int, default=1200)
    packet.add_argument('--limit', type=int, default=10)
    packet.add_argument('--offset', type=int, default=0)
    args = parser.parse_args()
    if args.cmd == 'scan':
        root = args.root.resolve(strict=True)
        if args.project.resolve().is_relative_to(root):
            parser.error('cache must be outside footage')
    project = Project(args.project)
    match args.cmd:
        case 'scan':
            out = project.scan(args.root)
        case 'inspect':
            out = project.inspect(args.id)
        case 'note':
            project.annotate(args.id, json.loads(args.json))
            out = dict(updated=args.id)
        case 'remember':
            out = dict(revision=project.remember(json.loads(args.json)))
        case 'memory':
            out = project.memory()[1]
            project.profile('discover', encode(out))
        case 'history':
            out = [dict(revision=n, memory=json.loads(data))
                   for n, data in project.db.execute('SELECT rev,data FROM decisions ORDER BY rev')]
        case 'status':
            out = dict(revision=project.memory()[0], clips=len(project.rows()),
                       submitted_text_estimates=dict(project.db.execute(
                           'SELECT phase,SUM(count) FROM usage GROUP BY phase')))
        case 'profile':
            out = project.profile(args.phase, args.text.read_text())
        case 'catalog':
            out = project.catalog(args.offset,args.budget)
            project.profile('discover',encode(out))
        case 'packet':
            out = project.packet(args.phase, args.query, args.limit, args.budget, args.offset)
            project.profile(args.phase, encode(out))
    print(encode(out))


if __name__ == '__main__':
    os.umask(0o077)
    try:
        main()
    except (ValueError, OSError, sqlite3.Error, TypeError) as error:
        sys.exit(f'Stopped: {error}')
