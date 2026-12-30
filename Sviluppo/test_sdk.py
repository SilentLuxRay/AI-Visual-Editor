import test_motore
from motore import Catalog,load,BASE
import json,unittest,subprocess,sys,tempfile
from pathlib import Path

class ExtensionTests(unittest.TestCase):
    run_reader=test_motore.Tests.run_reader
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        (self.root/"plugins").mkdir()
    def cli(self,*args,ok=True):
        p=subprocess.run([sys.executable,str(BASE/"SDK/ave.py"),*args],capture_output=True)
        self.assertEqual(p.returncode==0,ok,p.stderr)
    def create(self,author):
        p=self.root/"plugins"/("io.github."+author+".dimensions")
        self.cli("new",p,"--author",author,"--name","Dimensions")
        return p
    def test_workspace_kit(self):
        folder=self.root/"plugins"/"io.github.alice.workspace"
        self.cli("new",folder,"--author","Alice","--name","Demo","--kind","workspace")
        self.cli("check",folder)
        self.assertEqual(load(folder).kind,"workspace")
        (folder/"workspace.py").write_text("raise RuntimeError('invalid contract')","utf8")
        self.cli("check",folder,ok=False)
        self.assertTrue(load(folder).issue)

    def test_namespace(self):
        a,b=self.create("alice"),self.create("bob")
        self.cat=Catalog(self.root)
        self.r=load(a)
        self.cat.toggle(self.r)
        self.assertEqual(len(self.cat.items),2)
        self.assertFalse(Catalog(self.root).active(load(b)))
        from PySide6.QtGui import QImage
        img=QImage(15,9,QImage.Format_RGB32)
        img.fill(0)
        sample=self.root/"sample.png"
        self.assertTrue(img.save(str(sample)))
        self.assertIn("15 × 9",self.run_reader(sample))
    def test_no_execution_or_overwrite(self):
        p=self.create("alice")
        code=p/"reader.py"
        code.write_text("raise RuntimeError('must not run')")
        self.cli("check",p)
        self.cli("new",p,"--author","x","--name","X",ok=False)
        self.assertIn("RuntimeError",code.read_text())
        code.write_text("if :")
        self.cli("check",p,ok=False)
    def test_contract(self):
        p=self.create("alice")
        f=p/"plugin.json"
        m=json.loads(f.read_text())
        for field,value in [("id","org.other.demo"),("author",""),("api",2),("kind","other"),("version","1")]:
            f.write_text(json.dumps({**m,field:value}))
            self.cli("check",p,ok=False)
            self.assertTrue(load(p).issue)
        self.cli("new",self.root/"short","--name","Test","--author","A",ok=False)

