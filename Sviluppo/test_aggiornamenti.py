import base64,io,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature
from SDK.sign_update import sign
import aggiornamenti as up

class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.key=Ed25519PrivateKey.generate()
        self.pub=base64.b64encode(self.key.public_key().public_bytes_raw()).decode()
        self.url="https://example.org/feed"
        self.cid="com.example.reader"
        self.d=self.root/"plugins"/self.cid
        self.d.mkdir(parents=True)
        self.m=dict(id=self.cid,version="1.0.0",author="Test",name="Demo",kind="image_reader",api=1,
                    update_url=self.url,update_key=self.pub)
        (self.d/"plugin.json").write_bytes(up.encode(self.m))
        (self.d/"reader.py").write_text("x=0")
        self.c=up.inventory(self.root)[1]
        self.allowed={self.c.permission}
        self.m["version"]="1.1.0"
        self.files={"plugin.json":up.encode(self.m),"reader.py":b"x=1"}
        self.queue_data()

    def queue_data(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            for n,b in self.files.items():z.writestr(n,b)
        self.data=buf.getvalue()
        self.entry=sign(self.key,self.c.id,"3.1.0" if self.c.id=="core" else "1.1.0",self.url,self.data,"3.0.0","4.0.0")

    def stage(self):
        up.stage(self.root,self.c,self.entry,"3.0.0",lambda *a:self.data)

    def test_consent(self):
        items=up.inventory(self.root)
        def get(*args):return up.encode({self.cid:self.entry})
        self.assertFalse(list(up.discover(items,set(),get)))
        self.assertEqual(list(up.discover(items,self.allowed,get)),[(self.c,self.entry,False)])
        self.stage()
        self.assertEqual(up.install(self.root,set()),"failed")
        self.assertEqual((self.d/"reader.py").read_text(),"x=0")

    def test_enabled(self):
        enabled=self.root/"abilitati.json"
        enabled.write_bytes(up.encode({self.cid:self.c.digest}))
        self.stage()
        self.assertEqual(up.install(self.root,self.allowed),"installed")
        up.commit(self.root)
        self.assertEqual(up.inventory(self.root)[1].version,"1.1.0")
        self.assertEqual(json.loads(enabled.read_bytes())[self.cid],up.inventory(self.root)[1].digest)
        self.assertFalse(up.recover(self.root))

    def test_crash(self):
        self.stage()
        self.assertEqual(up.install(self.root,self.allowed),"installed")
        self.assertFalse((self.root/"abilitati.json").exists())
        self.assertEqual(up.install(self.root,self.allowed),"recovered")
        self.assertEqual(up.inventory(self.root)[1],self.c)

    def test_disk(self):
        self.stage()
        real=up.atomic
        def fail(p,data):
            if p==self.d/"reader.py" and data==b"x=1":raise OSError()
            real(p,data)
        with patch.object(up,"atomic",fail):
            self.assertEqual(up.install(self.root,self.allowed),"failed")
        self.assertEqual(up.inventory(self.root)[1],self.c)

    def test_signature(self):
        self.entry["release"]["version"]="9.0.0"
        with self.assertRaises(InvalidSignature):self.stage()

    def test_hash(self):
        self.data+=b"!"
        with self.assertRaises(ValueError):self.stage()

    def test_zip(self):
        self.files["../editor.py"]=b"x=1"
        self.queue_data()
        with self.assertRaises(ValueError):self.stage()

    def test_api(self):
        self.entry=sign(self.key,self.cid,"1.1.0",self.url,self.data,"4.0.0","5.0.0")
        with self.assertRaises(ValueError):self.stage()

    def test_core_language(self):
        with patch.object(up,"FEED",(self.url,self.pub)):
            it=self.root/"languages"/"it"
            it.mkdir(parents=True)
            m=dict(language="it",name="Italiano",component="core",translations={})
            (it/"core.json").write_bytes(up.encode(m))
            profile=self.root/"profilo"/"settings.json"
            profile.parent.mkdir(exist_ok=True)
            profile.write_bytes(b"personal")
            self.c=up.inventory(self.root)[0]
            self.files={"editor.py":b"from avvia_update import start\n_ave_ready()"}
            self.queue_data()
            self.stage()
            self.c=up.inventory(self.root)[-1]
            self.files={"core.json":up.encode(dict(m,version="1.1.0"))}
            self.queue_data()
            self.stage()
            self.assertEqual(up.install(self.root,set()),"installed")
            self.assertEqual(profile.read_bytes(),b"personal")
            self.assertEqual([x.version for x in up.inventory(self.root)],["3.1.0","1.0.0","1.1.0"])
            self.assertTrue(up.recover(self.root))
            self.assertEqual(profile.read_bytes(),b"personal")
            self.assertFalse((self.root/"editor.py").exists())

    def test_panel(self):
        from PySide6.QtWidgets import QApplication,QMainWindow
        from PySide6.QtCore import QSettings
        import centro_update
        app=QApplication.instance() or QApplication([])
        parent=QMainWindow()
        parent.settings=QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat)
        with patch.object(centro_update,"inventory",lambda:up.inventory(self.root)):
            panel=centro_update.Updates(parent)
            self.assertEqual(panel.tree.topLevelItemCount(),2)
            self.assertFalse(panel.buttons[2].isEnabled())
            self.assertFalse(panel.trust[1].isChecked())
            panel.scan()
            panel.worker.wait()
            app.processEvents()
            self.assertIsNone(panel.worker)
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0,panel.accept)
            self.assertEqual(panel.exec(),1)
            parent.deleteLater()
