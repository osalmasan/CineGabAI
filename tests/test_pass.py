import unittest
from types import SimpleNamespace
from resolve_pass import execute, preflight

class GuardTest(unittest.TestCase):
    def test_rendered_proof_requires_approval(self):
        with self.assertRaisesRegex(ValueError, "approval"):
            execute(None, "id", "copy", None, {}, None)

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
