import json,tempfile,unittest,struct,subprocess
from pathlib import Path
import runpy
plugin_path=Path(__file__).parent/"plugins"/"io.github.silentluxray.media"/"workspace.py"
media=runpy.run_path(str(plugin_path),init_globals={"__ave_source__":plugin_path.read_bytes()})
export,probe,ROOT,extract,MediaDialog=(media[key] for key in ("export","probe","ROOT","extract","MediaDialog"))

class Media(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.out=self.root/"output"
        from test_note import sample
        self.graph=sample()
        self.model={"asset":{"version":"2.0","generator":"PRIVATE"},"extras":{"workflow":self.graph,
                     "other":{"nodes":[{"id":4,"type":"Other"}]}},"scenes":[{"nodes":[0]}],"nodes":[{"name":"PRIVATE"}]}

    def check(self,path,group,count):
        before=path.read_bytes()
        result=export(path,self.out)
        self.assertEqual(before,path.read_bytes())
        folder=Path(result["folder"])
        self.assertEqual(folder.parent,self.out/group)
        self.assertTrue((folder/path.name).is_file())
        self.assertEqual(result["count"],count)
        self.assertEqual(len(list(folder.glob("*.json"))),count)
        for f in folder.iterdir():self.assertNotIn(b"PRIVATE",f.read_bytes())
        return folder

    def test_video(self):
        for ext in ("mp4","mov","mkv"):
            with self.subTest(ext=ext):
                path=self.root/("clip."+ext)
                subprocess.run([str(ROOT/"tools"/"ffmpeg.exe"),"-v","error","-f","lavfi","-i",
                     "color=black:s=64x64:d=0.2","-f","lavfi","-i","anullsrc","-shortest","-c:v","mpeg4","-c:a","aac",
                     "-metadata","comment="+json.dumps(self.graph),str(path)],check=True)
                folder=self.check(path,"Video",1)
                self.assertEqual([s["codec_type"] for s in probe(folder/path.name)["streams"]],["video","audio"])

    def test_models(self):
        path=self.root/"scene.gltf"
        path.write_text(json.dumps(self.model))
        a=self.check(path,"Modelli 3D",2)
        b=self.check(path,"Modelli 3D",2)
        self.assertNotEqual(a,b)
        raw=path.read_bytes()
        raw+=b" "*(-len(raw)%4)
        glb=path.with_suffix(".glb")
        glb.write_bytes(struct.pack("<4sIIII",b"glTF",2,20+len(raw),len(raw),0x4e4f534a)+raw)
        self.check(glb,"Modelli 3D",2)

    def test_api(self):
        path=self.root/"api.gltf"
        self.model["extras"]={"prompt":{"1":{"class_type":"MarkdownNote","inputs":{"text":"PRIVATE"}},
                              "2":{"class_type":"Sampler","inputs":{"note":["1",0]}}}}
        path.write_text(json.dumps(self.model))
        folder=self.check(path,"Modelli 3D",1)
        self.assertEqual(json.loads((folder/"api_api.json").read_text())["2"]["inputs"],{})
        del self.model["extras"]
        path.write_text(json.dumps(self.model))
        self.check(path,"Modelli 3D",0)
        self.model["buffers"]=[{"uri":"external.bin"}]
        path.write_text(json.dumps(self.model))
        with self.assertRaises(ValueError):export(path,self.out)
        self.assertEqual(len(list(folder.parent.iterdir())),2)

    def test_dialog(self):
        from PySide6.QtWidgets import QApplication,QWidget,QFileDialog
        from PySide6.QtCore import QSettings,QEventLoop,QTimer
        from unittest.mock import patch
        app=QApplication.instance() or QApplication([])
        parent=QWidget()
        parent.settings=QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat)
        parent.settings.setValue("media/root",str(self.out))
        dlg=MediaDialog(parent)
        path=self.root/"scene.gltf"
        path.write_text(json.dumps(self.model))
        with patch.object(QFileDialog,"getOpenFileNames",return_value=([str(self.root/"missing.glb"),str(path)],"")):
            dlg.choose()
        loop=QEventLoop()
        dlg.process()
        dlg.worker.finished.connect(loop.quit)
        QTimer.singleShot(10000,loop.quit)
        loop.exec()
        app.processEvents()
        self.assertIsNone(dlg.worker)
        self.assertIn("Error",dlg.files.item(0).text())
        self.assertIn("Workflow",dlg.files.item(1).text())
        self.assertTrue(dlg.open_btn.isEnabled())

    def test_drop(self):
        from PySide6.QtWidgets import QApplication,QWidget
        from PySide6.QtCore import QSettings,QMimeData,QPoint,QUrl,Qt
        from PySide6.QtGui import QDragEnterEvent,QDropEvent
        app=QApplication.instance() or QApplication([])
        parent=QWidget()
        parent.settings=QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat)
        dlg=MediaDialog(parent)
        self.assertTrue(dlg.acceptDrops())
        def drop(*names):
            mime=QMimeData()
            urls=[]
            for name in names:
                path=self.root/name
                path.touch()
                urls.append(QUrl.fromLocalFile(str(path)))
            mime.setUrls(urls)
            for cls in (QDragEnterEvent,QDropEvent):
                e=cls(QPoint(10,10),Qt.CopyAction,mime,Qt.LeftButton,Qt.NoModifier)
                QApplication.sendEvent(dlg,e)
                if not e.isAccepted():return False
            return True
        self.assertFalse(drop("skip.txt"))
        self.assertTrue(drop("clip.MP4","skip.txt","a.glb"))
        self.assertTrue(drop("a.glb","b.gltf"))
        self.assertEqual(dlg.files.count(),3)
        self.assertTrue(dlg.start.isEnabled())
        dlg.finished_batch=True
        self.assertTrue(drop("next.mov"))
        self.assertEqual(dlg.files.count(),1)
