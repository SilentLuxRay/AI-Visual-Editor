import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from livelli import Canvas
from motore import PYTHON,ROOT
from verifica_pacchetto import stage,verify

app=QApplication.instance() or QApplication([])

class Stability(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.files=[]
        for i in range(2):
            im=QImage(100,100,QImage.Format_RGB32)
            im.fill(i)
            p=str(self.root/f"{i}.png")
            self.assertTrue(im.save(p))
            self.files.append(p)

    def test_limit(self):
        c=Canvas()
        c.add(self.files[:1])
        state=c.state
        with patch("livelli.IMAGE_BUDGET",40000):
            self.assertIs(c.load(self.files[0]),c.images[self.files[0]])
            with self.assertRaises(MemoryError):c.add(self.files[1:])
        self.assertEqual(c.state,state)
        self.assertEqual(list(c.images),self.files[:1])
        c.add(self.files[1:])
        self.assertEqual(len(c.images),2)

    def test_before_decode(self):
        from PySide6.QtCore import QSize
        c=Canvas()
        with patch("livelli.QImageReader") as factory:
            reader=factory.return_value
            reader.format.return_value=b"png"
            for w,h in [(8001,8000),(65536,1),(0,0)]:
                reader.size.return_value=QSize(w,h)
                with self.assertRaises(ValueError):c.load(self.files[0])
            reader.read.assert_not_called()

    def test_corrupt_layer(self):
        c=Canvas()
        c.add(self.files[:1])
        bad=self.root/"broken.png"
        bad.write_bytes(Path(self.files[0]).read_bytes()[:18])
        with self.assertRaises(ValueError):c.overlay("frame",str(bad),mask=self.files[1])
        self.assertEqual(list(c.images),self.files[:1])
        self.assertEqual(len(c.state.layers),1)

    def test_clean_distribution(self):
        dest=self.root/"candidate"
        stage(dest)
        work=dest/"Sviluppo"
        extra=work/"personal.avecomic"
        extra.write_bytes(b"example")
        with self.assertRaises(ValueError):verify(dest)
        extra.unlink()
        self.assertFalse((work/"profilo").exists())
        (work/"profilo").mkdir()
        (work/"profilo/settings.json").write_text("{}")
        with self.assertRaises(ValueError):verify(dest)

    def test_manual_update(self):
        from percorsi import initialize_profile,CLEAN
        from verifica_pacchetto import manifest
        folder=self.root/"Sviluppo"/"profilo"
        folder.mkdir(parents=True)
        for name in [*CLEAN,"tag_locali.json","custom.json","../preferenze.ini"]:
            (folder/name).write_bytes(b"personal")
        before={p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        for name,data in manifest():
            path=self.root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
        initialize_profile(folder)
        self.assertEqual(before,{p:p.read_bytes() for p in before})
        missing=folder/"params_keep.json"
        missing.unlink()
        initialize_profile(folder)
        import json
        self.assertEqual(json.loads(missing.read_bytes()),CLEAN[missing.name])
        self.assertEqual((folder/"settings.json").read_bytes(),b"personal")

    def test_clean_launch(self):
        dest=self.root/"candidate"
        stage(dest)
        work=dest/"Sviluppo"
        result=subprocess.run([sys.executable,"-B","-E","-s","-c", """
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
import sys
import pubblicazione
from editor import Editor
from motore import Catalog
from profilo_pubblicazione import PublicationProfile
from aggiornamenti import inventory
from pathlib import Path
app=QApplication([])
w=Editor()
w.show()
app.processEvents()
assert len(inventory())==4
assert len(Catalog().items)==2 and all(not r.issue for r in Catalog().items)
prof=PublicationProfile(w)
prof.reject()
im=QImage(160,160,QImage.Format_RGB32)
im.fill(0)
im.setText("parameters","sky\\nSteps: 30, Seed: 57")
path=Path.cwd()/"sample.png"
assert im.save(str(path))
w.canvas.add([str(path)])
pubblicazione.PYTHON=Path(sys.argv[1])
out=pubblicazione.publish(w.canvas,Path.cwd()/"out")
assert "Seed: 57" in out[0].read_text("utf8")
""",str(PYTHON)],cwd=work,capture_output=True,timeout=30,env=dict(os.environ,QT_QPA_PLATFORM="offscreen"))
        self.assertEqual(result.returncode,0,result.stderr[-1400:])

    def test_dependencies(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        Ed25519PrivateKey.generate()
        subprocess.run([str(PYTHON),"-I","-B","-c","import PIL.Image, PIL.ImageTk, tkinter, tkinterdnd2"],check=True,timeout=10)
        for name in ("ffmpeg.exe","ffprobe.exe"):
            subprocess.run([str(ROOT/"tools"/name),"-version"],check=True,capture_output=True,timeout=10)
