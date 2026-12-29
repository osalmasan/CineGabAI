import unittest
from types import SimpleNamespace
from resolve_pass import preflight

class GuardTest(unittest.TestCase):
    def test_guards(self):
        pm=SimpleNamespace(GetProjectListInCurrentFolder=lambda:['used'])
        p=SimpleNamespace(GetUniqueId=lambda:'id',IsRenderingInProgress=lambda:False)
        for name,uid in [('used','id'),('new','other')]:
            with self.assertRaises(RuntimeError):
                preflight(pm,p,name,uid)
        preflight(pm,p,'new','id')
        p.IsRenderingInProgress=lambda:True
        with self.assertRaises(RuntimeError):
            preflight(pm,p,'new','id')
