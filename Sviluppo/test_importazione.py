import json,tempfile,unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from importazione import ImportPlan,ImportDialog,Path,SET,LINK,PARAM,PRE,Qt,write_file

class ImportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src=Path(tmp.name)/"old"
        self.dst=Path(tmp.name)/"new"
        self.src.mkdir()
        self.dst.mkdir()
        self.old=b'{"texts":{"copyright":"now"},"local":42}'
        (self.dst/SET).write_bytes(self.old)
        (self.src/SET).write_text('{"texts":{"copyright":"before"},"local":88,"keep_metadata":true}')
        (self.src/LINK).write_text('{"a":"https://example.org"}')

    def plan(self):return ImportPlan(self.src,self.dst)

    def test_select(self):
        plan=self.plan()
        backup=plan.apply([0])
        self.assertEqual((backup/SET).read_bytes(),self.old)
        self.assertEqual(json.loads((self.dst/SET).read_bytes()),dict(texts=dict(copyright="before"),local=42))
        self.assertFalse((self.dst/LINK).exists())
        self.assertEqual(len(self.plan().changes),1)

    def test_dialog(self):
        app=QApplication.instance() or QApplication([])
        dlg=ImportDialog(None,self.plan())
        self.assertEqual(dlg.selected,[1])
        dlg.tree.topLevelItem(1).setCheckState(0,Qt.Unchecked)
        self.assertFalse(dlg.submit.isEnabled())
        dlg.reject()
        self.assertFalse((self.dst/"backups").exists())

    def test_conflict(self):
        plan=self.plan()
        (self.dst/SET).write_text("{}")
        with self.assertRaises(ValueError):plan.apply([0,1])
        self.assertFalse((self.dst/LINK).exists())

    def test_failure(self):
        def fail(path,data):
            if path==self.dst/LINK:raise OSError()
            write_file(path,data)
        with patch("importazione.write_file",fail),self.assertRaises(OSError):
            self.plan().apply([0,1])
        self.assertEqual((self.dst/SET).read_bytes(),self.old)

    def test_invalid(self):
        (self.src/LINK).write_text('{"a":"file:///bad"}')
        self.assertEqual(self.plan().skipped,[LINK])
        (self.src/SET).write_text("bad")
        with self.assertRaises(ValueError):self.plan()

    def test_params(self):
        (self.src/PARAM).write_text('{"enabled":true,"keep":["Refiner"]}')
        (self.src/PRE).write_text('[{"name":"Sample","text":"Hello"}]')
        plan=self.plan()
        self.assertEqual(plan.skipped,[])
        plan.apply(range(len(plan.changes)))
        self.assertEqual(self.plan().changes,[])
        self.assertEqual(json.loads((self.dst/SET).read_bytes())["publication_params"]["keep"],["Refiner"])
        self.assertTrue((self.dst/PRE).exists())
