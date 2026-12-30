import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from PIL import Image
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication,QFileDialog
from editor import Editor
from livelli import Canvas
from motore import Catalog
from SDK.contract import validate_catalog
import lingue

app=QApplication.instance() or QApplication([])


class HostTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        settings=QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat)
        settings.setValue("export/folder",str(self.root))
        settings.setValue("media/root",str(self.root))
        base=patch("editor.BASE",self.root)
        base.start()
        self.addCleanup(base.stop)
        self.win=Editor(settings)
        self.addCleanup(self.close_window)

    def close_window(self):
        self.win.clean=self.win.canvas.data()
        self.win.close()

    def test_document(self):
        w=self.win
        self.assertIsNone(w.get_document_size())
        self.assertIsNone(w.get_current_image())
        self.assertIsNone(w.get_selected_layer())
        self.assertEqual(w.get_current_language(),"en")
        self.assertEqual(w.get_output_folder(),self.root)
        with self.assertRaises(ValueError):w.edit_selected_layer(x=5)
        image=Image.new("RGB",(64,32),"red")
        image.info["parameters"]="private"
        src=self.root/"source.png"
        w.add_layer(image,save_to=src)
        self.assertEqual(w.get_document_size(),(64,32))
        snapshot=w.get_current_image()
        self.assertEqual(snapshot.getpixel((0,0)),(255,0,0,255))
        snapshot.paste("blue",(0,0,64,32))
        self.assertEqual(w.get_current_image().getpixel((0,0)),(255,0,0,255))
        with patch.object(QFileDialog,"getSaveFileName",return_value=("","")):
            self.assertIsNone(w.add_layer(snapshot))
        with self.assertRaises(ValueError):w.add_layer(snapshot,save_to=src)
        out=self.root/"layer.png"
        w.add_layer(snapshot,save_to=out)
        self.assertEqual(w.get_current_image().getpixel((1,1)),(0,0,255,255))
        layer=w.get_selected_layer()
        layer["x"]=40
        self.assertEqual(w.get_selected_layer()["x"],0)
        old=w.canvas.state
        w.edit_selected_layer(x=7,opacity=75,flip_x=True)
        self.assertEqual(w.get_selected_layer()["opacity"],75)
        w.canvas.undo()
        self.assertEqual(w.canvas.state,old)
        w.canvas.redo()
        self.assertEqual(w.get_selected_layer()["x"],7)
        w.resize_canvas(100,50)
        self.assertEqual(w.get_current_image().size,(100,50))
        self.assertEqual(Canvas.restore(w.canvas.data()).data(),w.canvas.data())
        w.canvas.undo()
        self.assertEqual(w.get_document_size(),(64,32))
        w.canvas.edit(locked=True)
        with self.assertRaises(ValueError):w.edit_selected_layer(opacity=30)
        with self.assertRaises(ValueError):w.resize_canvas(0,1)
        w.canvas.edit(locked=False)
        with self.assertRaises(ValueError):w.edit_selected_layer(path="bad")
        with self.assertRaises(ValueError):w.edit_selected_layer(scale=-5)
        w.add_layer(src)
        self.assertEqual(w.get_selected_layer()["index"],2)

    def test_complete_install(self):
        import subprocess,sys
        kit=Path(__file__).parent/"SDK"/"ave.py"
        pid="org.example.demo"
        folder=self.root/pid
        def cli(*args):
            subprocess.run([sys.executable,str(kit),*args],check=True,capture_output=True)
        cli("new",folder,"--author","Example","--name","Demo","--kind","workspace")
        (folder/"workspace.py").write_text("""from PySide6.QtWidgets import QLabel
from lingue import translator,get_current_language
L=translator("org.example.demo")
def create_workspace(host):
    assert host.get_current_language()==get_current_language()
    return QLabel(L("Page {}",3))
""","utf8")
        for code,value in [("it","Pagina {}"),("fr","Page {}")]:
            path=folder/"languages"/code/(pid+".json")
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(dict(component=pid,language=code,translations={"Page {}":value})),"utf8")
        dest=self.root/"dist"/"demo.zip"
        cli("pack",folder,dest,"--full")
        with ZipFile(dest) as z:self.assertEqual(len(z.namelist()),4)
        cat=Catalog(self.root)
        target=self.root/"languages"/"it"/(pid+".json")
        target.parent.mkdir(parents=True)
        target.write_text("custom","utf8")
        with self.assertRaises(ValueError):cat.install_zip(dest,lambda info:True)
        self.assertEqual(target.read_text(),"custom")
        self.assertFalse((self.root/"plugins"/pid).exists())
        self.assertFalse((self.root/"languages/fr"/(pid+".json")).exists())
        target.unlink()
        self.assertEqual(cat.install_zip(dest,lambda info:info["catalogs"]==["fr","it"]),pid)
        cat=Catalog(self.root)
        self.assertFalse(cat.active(cat.items[0]))
        self.assertTrue(target.is_file())
        with patch.object(lingue,"ROOT",self.root/"languages"),patch.object(lingue,"current","it"),patch.object(lingue,"_catalogs",{}):
            lingue.reload_component(pid)
            self.assertEqual(lingue.translator(pid)("Page {}",3),"Pagina 3")

    def test_bad_catalog(self):
        for name in ["languages/it/core.json","../evil","languages/it/org.example.demo.json"]:
            with self.assertRaises(ValueError):
                validate_catalog(name,b'{"language":"it","component":"org.example.demo","translations":{"Page {}":"Pagina"}}',"org.example.demo")
