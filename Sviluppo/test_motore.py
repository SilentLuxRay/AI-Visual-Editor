import json, tempfile, shutil, subprocess, unittest
from PySide6.QtCore import QEventLoop,QTimer
from avvio import *
import lingue

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
class Tests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(lingue.configure,lingue.current)
        lingue.configure('en')
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.folder=self.root/"plugins"/"generazione"
        shutil.copytree(BASE/"fixtures"/"generazione",self.folder)
        self.cat=Catalog(self.root)
        self.r=self.cat.items[0]
        self.cat.toggle(self.r)
    def run_reader(self,path="",delay=5000,success=True):
        job=Job()
        loop=QEventLoop()
        res=[]
        job.finished.connect(lambda ok,msg:(res.append((ok,msg)),loop.quit()))
        job.run(self.cat,self.r,path,delay)
        if not res:
            timer=QTimer(loop);timer.timeout.connect(loop.quit);timer.start(delay+2000)
            loop.exec()
        self.assertEqual(len(res),1)
        self.assertEqual(res[0][0],success,res)
        return res[0][1]
    def test_formats(self):
        from motore import PYTHON
        subprocess.run([str(PYTHON),"-I","-B","-c",r"""
from PIL import Image,PngImagePlugin
im=Image.new("RGB",(32,32),"navy")
s="caffè 日本\nSteps: 23, Seed: 42"
meta=PngImagePlugin.PngInfo()
meta.add_itxt("parameters",s)
meta.add_text("workflow",'{"nodes":[]}')
im.save("uno.png",pnginfo=meta)
ex=Image.Exif()
ex[34665]={37510:b'UNICODE\0'+s.encode("utf-16-be")}
for suffix in ["jpeg","webp"]:
    im.save("due."+suffix,exif=ex.tobytes())
im.save('vuoto.png')
"""],cwd=self.root,check=True)
        for name in ["uno.png","due.jpeg","due.webp"]:
            p=self.root/name
            original=p.read_bytes()
            msg=self.run_reader(p)
            self.assertIn("caffè 日本",msg)
            self.assertIn("Seed: 42",msg)
            if name.endswith("png"): self.assertIn("ComfyUI",msg)
            self.assertEqual(original,p.read_bytes())
        self.assertIn("Nessun parametro",self.run_reader(self.root/"vuoto.png"))
    def test_bad_image(self):
        p=self.root/"rotto.jpg"
        p.write_bytes(b"bad")
        self.run_reader(p,success=False)
        self.assertEqual(p.read_bytes(),b"bad")
    def test_disabled_missing(self):
        self.assertTrue(Catalog(self.root).active(self.r))
        self.cat.toggle(self.r)
        self.assertFalse(Catalog(self.root).active(self.r))
        self.run_reader(success=False)
        self.cat.toggle(self.r)
        self.folder.rename(self.root/"spostato")
        ui=Studio(self.root)
        self.assertFalse(ui.open.isEnabled())
        self.assertIn("Missing plugins",ui.report.toPlainText())
        ui.close()
    def test_invalid(self):
        for value in ["{",json.dumps(dict(id="generazione",api=2,name="A"))]:
            (self.folder/"plugin.json").write_text(value)
            ui=Studio(self.root)
            self.assertFalse(ui.open.isEnabled())
            self.assertFalse(ui.toggle.isEnabled())
            ui.close()
    def test_broken_settings(self):
        self.cat.file.write_text("{")
        self.assertFalse(Catalog(self.root).active(self.r))
    def test_runtime_failures(self):
        for source in ["raise SystemExit(2)","print('bad')","import time;time.sleep(20)","print('X'*600000)"]:
            (self.folder/"reader.py").write_text(source)
            self.run_reader(success=False)
            self.r=Catalog(self.root).items[0]
            self.assertFalse(self.cat.active(self.r))
            self.cat.toggle(self.r)
            msg=self.run_reader(delay=400 if "sleep" in source else 3000,success=False)
            if "sleep" in source:self.assertIn("timed out",msg)
    def test_repeat_and_close(self):
        ui=Studio(self.root)
        ui.show()
        for i in range(10):
            loop=QEventLoop()
            ui.job.finished.connect(loop.quit)
            ui.job.run(ui.cat,ui.current(),self.root/"missing.png")
            loop.exec()
            ui.job.finished.disconnect(loop.quit)
            self.assertIn("Could not read",ui.report.toPlainText())
        ui.job.run(ui.cat,ui.current(),self.root/"missing.png")
        ui.close()
        self.assertIsNone(ui.job.proc)
        app.processEvents()
    def test_extension(self):
        p=self.root/"plugins"/"secondo"
        p.mkdir()
        (p/"reader.py").write_text("""print('{"text":"ok"}')""")
        (p/"plugin.json").write_text(json.dumps(dict(id="secondo",name="Demo",api=1,version="1.0.0")))
        ui=Studio(self.root)
        self.assertEqual(ui.list.count(),2)
        self.r=ui.cat.items[1]
        self.assertFalse(ui.cat.active(self.r))
        self.cat.toggle(self.r)
        self.assertEqual(self.run_reader(),"ok")
        ui.close()

if __name__=="__main__":unittest.main(verbosity=2)



