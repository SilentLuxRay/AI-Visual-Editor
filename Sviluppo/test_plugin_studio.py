from pathlib import Path
import tempfile,unittest,zipfile,subprocess,sys,os

ROOT=Path(__file__).resolve().parent
FILES=("source_editor.py","ave.py","contract.py","studio.py","preview.py","README.md","GUIDA.md",
       "UPDATES.md","sign_update.py","Plugin Studio.cmd","example/reader.py")


class StudioKit(unittest.TestCase):
    def test_folder_mismatch(self):
        from motore import load
        with tempfile.TemporaryDirectory() as tmp:
            pid="org.example.demo"
            folder=Path(tmp)/(pid+"-0.1.0")
            folder.mkdir()
            (folder/"plugin.json").write_text('{"id":"org.example.demo","api":1,"kind":"workspace","version":"0.1.0","author":"Test","name":"Demo"}')
            (folder/"workspace.py").write_text("def create_workspace(host): pass")
            self.assertIn("plugins/"+pid+" ",load(folder).issue)
            self.assertFalse(load(folder.rename(Path(tmp)/pid)).issue)

    def test_extracted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"SDK test"
            with zipfile.ZipFile(ROOT/"AVE-Plugin-SDK-0.3.zip") as kit:
                self.assertCountEqual(kit.namelist(),FILES)
                for name in FILES:self.assertEqual(kit.read(name),(ROOT/"SDK"/name).read_bytes())
                kit.extractall(root)
            def run(*args,fail=False):
                p=subprocess.run([sys.executable,"-B",*args],cwd=root,timeout=25,
                    env=dict(os.environ,QT_QPA_PLATFORM="offscreen"),capture_output=True)
                self.assertEqual(p.returncode!=0,fail,p.stderr)
                return p.stdout
            run("-c",'''
from studio import *
from unittest.mock import patch
app=QApplication([])
w=Studio()
w.show()
w.author.setText("Alice")
w.name.setText("Dimensions")
assert w.key.text()=="io.github.alice.dimensions"
with patch.object(QFileDialog,"getExistingDirectory",return_value=str(ROOT)):
    w.make.click()
assert w.inspect()["kind"]=="image_reader"
assert w.actions[3].isVisible()
with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):
    w.actions[2].click()
    assert w.proc.waitForFinished(15000)
assert "640" in w.log.toPlainText(),w.log.toPlainText()
w.close()
''',"--it")
            reader="io.github.alice.dimensions"
            workspace="io.github.alice.studio"
            run("ave.py","new",workspace,"--author","Alice","--name","Studio","--kind","workspace")
            run("ave.py","run",workspace,"--headless")
            run("-c",'''
from studio import *
from source_editor import *
from unittest.mock import patch
app=QApplication([])
w=Studio()
w.select(ROOT/"io.github.alice.studio")
w.edit()
e=w.source
e.code.find("Hello")
def fill(d):
    assert d.allkeys[0]=="Hello, Visual Editor",d.allkeys
    d.table.item(0,1).setText("Ciao")
    d.save()
    return d.result()
with patch.object(Translations,"exec",fill):e.wrap()
assert "L(" in e.code.toPlainText(),e.status.text()
assert e.save()
path=catalog_path(w.folder,"it")
doc=json.loads(path.read_bytes())
assert doc["translations"]["Hello, Visual Editor"]=="Ciao"
doc["translations"]["Old"]="Precedente"
path.write_text(json.dumps(doc))
d=Translations(e,path,["Hello, Visual Editor","New {}"],tr)
assert d.table.item(0,1).text()=="Ciao"
d.table.item(1,1).setText("Nuovo")
d.save()
assert not d.result()
d.table.item(1,1).setText("Nuovo {}")
d.save()
assert d.result()
assert json.loads(path.read_bytes())["translations"]["Old"]=="Precedente"
assert keys('L("X");L("X");L(variable)')==["X"]
assert keys('self.L("A"); L("A"); self.L("Value {}", 2)')==["A","Value {}"]
assert not valid("Name {NAME}","Nome")
assert "from __future__"==localized("from __future__ import annotations\\nx='Yes'",38,"a.b.c")[:15]
e.change(1)
assert e.path.name=="plugin.json"
e.change(0)
assert e.verify()
e.close()
w.close()
''',"--it")
            source=root/workspace/"workspace.py"
            prior=source.read_text()
            source.write_text(prior+'\nassert L("Hello, Visual Editor")=="Ciao"\nassert L("New {}", 5)=="Nuovo 5"\n')
            run("ave.py","run",workspace,"--headless","--language","it")
            source.write_text(prior)
            for folder,script in [(workspace,"workspace.py"),(reader,"reader.py")]:
                (root/folder/"secret.txt").write_text("private")
                target=folder+".zip"
                run("ave.py","pack",folder,target)
                run("ave.py","pack",folder,target,fail=True)
                with zipfile.ZipFile(root/target) as archive:
                    self.assertCountEqual(archive.namelist(),["plugin.json",script])
            (root/workspace/"workspace.py").write_text("def create_workspace(host): return None")
            run("ave.py","run",workspace,"--headless",fail=True)
            for code in ["print('bad')","print('x'*520000)",'print(123)']:
                (root/reader/"reader.py").write_text(code)
                run("ave.py","run",reader,fail=True)
