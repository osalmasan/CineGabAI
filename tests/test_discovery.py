import sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace as Obj
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'skills/cinematic-travel-director/scripts'))
from discovery import inventory, lookup


class Discovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = str(Path(tmp.name)/'clip.mov')
        Path(self.path).touch()
        self.ids = iter(['one']*10)
        self.bins = [self.folder('Trip', [self.path, self.path, '', 'missing']),
                     self.folder('Pack', None)]
        root = self.folder('Master', None, self.bins)
        p = Obj(GetUniqueId=lambda: next(self.ids), GetMediaPool=lambda: Obj(GetRootFolder=lambda: root))
        self.pm = Obj(GetCurrentProject=lambda: p)

    def folder(self, name, paths, children=()):
        def clips():
            if paths is None:
                self.fail('read unrelated bin')
            return [Obj(GetClipProperty=lambda key, v=v:v) for v in paths]
        return Obj(GetName=lambda:name, GetSubFolderList=lambda:children, GetClipList=clips)

    def test_preserve_rows_and_warnings(self):
        rows, issues, result = inventory(self.pm, 'one', ['Trip'])
        self.assertEqual(rows, [['Trip', self.path]]*2)
        self.assertEqual(len(issues), 2)
        self.assertNotIn(self.path, str(result))
        self.assertEqual(result['unresolved'], 2)

    def test_wrong_or_changed_project(self):
        for ids in [['other'], ['one','other']]:
            self.ids = iter(ids)
            with self.assertRaises(ValueError):
                inventory(self.pm, 'one', ['Trip'])

    def test_missing_or_ambiguous(self):
        self.bins.append(self.folder('Trip', []))
        for name in ['Trip', 'Unknown']:
            with self.assertRaises(ValueError):
                inventory(self.pm, 'one', [name])

    def test_lookup_without_clip_reads(self):
        self.bins.extend(self.folder('Trip'+str(i), None) for i in range(25))
        first = lookup(self.pm,'one','trip',0)
        self.assertEqual(first['total'],26)
        self.assertEqual(len(first['bins']),20)
        self.assertEqual(len(lookup(self.pm,'one','trip',20)['bins']),6)
