import json,shutil,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
import lingue
from editor import Editor,BASE
from motore import Catalog

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
MANGA="io.github.silentluxray.manga"
MEDIA="io.github.silentluxray.media"

class Languages(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.settings=QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat)
        for key in (MANGA,MEDIA):
            shutil.copytree(BASE/"plugins"/key,self.root/"plugins"/key)
        cat=Catalog(self.root)
        for r in cat.items:cat.toggle(r)
        shutil.copytree(lingue.ROOT,self.root/"languages")
        self.addCleanup(lingue.configure,"en")
        for key,value in (("editor.BASE",self.root),("lingue.ROOT",self.root/"languages")):
            ctx=patch(key,value)
            ctx.start()
            self.addCleanup(ctx.stop)
    def open(self):
        w=Editor(self.settings)
        self.addCleanup(w.deleteLater)
        return w
    def select(self,w,code):
        next(a for a in w.language_menu.actions() if a.data()==code).trigger()
        self.assertEqual(lingue.current,code)
    def test_change(self):
        w=self.open()
        self.assertEqual(w.nav.tabs.tabText(2),"Gallery")
        w.nav.tabs.setCurrentIndex(3)
        comic=w.nav.stack.currentWidget().widget
        comic.kind.setCurrentIndex(2)
        comic.newBubble()
        comic.text.setPlainText("Save")
        before=json.dumps(comic.pages)
        self.select(w,"it")
        self.assertEqual(w.nav.tabs.tabText(2),"Galleria")
        self.assertEqual(comic.kind.currentText(),"Urlo")
        self.assertEqual(comic.clip_dialog.text(),"Limita alla vignetta")
        self.assertEqual(comic.marks.title.text(),"Firma, copyright e testi")
        self.assertEqual(json.dumps(comic.pages),before)
        comic.newBubble()
        self.assertEqual(comic.d["bubbles"][-1]["kind"],"Urlo")
        w.nav.tabs.setCurrentIndex(4)
        media=w.nav.stack.currentWidget().widget
        self.assertEqual(media.add.text(),"Scegli file…")
        media.load_paths(["clip.mp4"])
        self.assertIn("File in coda",media.hint.text())
        self.assertEqual(w.nav.tabs.tabText(4),"Video e modelli 3D")
        self.select(w,"en")
        self.assertEqual(media.add.text(),"Choose files…")
        self.assertIn("Queued files",media.hint.text())
        self.assertEqual(comic.kind.currentText(),"Shout")
        self.assertEqual(comic.d["bubbles"][0]["text"],"Save")
        self.select(w,"it")
        comic.mark_clean()
        w.close()
        w2=self.open()
        self.assertEqual(w2.nav.tabs.tabText(2),"Galleria")
        w2.close()

    def test_missing(self):
        folder=lingue.ROOT/"it"
        (folder/(MANGA+".json")).unlink()
        path=folder/(MEDIA+".json")
        d=json.loads(path.read_bytes())
        d["translations"].pop("Choose files…")
        d["translations"]["Queued files · {}    Drop more videos or models to add them."]="invalid"
        path.write_text(json.dumps(d),"utf8")
        w=self.open()
        self.select(w,"it")
        w.nav.tabs.setCurrentIndex(3)
        comic=w.nav.stack.currentWidget().widget
        self.assertEqual(comic.kind.currentText(),"Dialogue")
        self.assertEqual(comic.clip_dialog.text(),"Clip to panel")
        self.assertEqual(comic.marks.title.text(),"Signature, copyright and text")
        w.nav.tabs.setCurrentIndex(4)
        media=w.nav.stack.currentWidget().widget
        self.assertEqual(media.add.text(),"Choose files…")
        self.assertEqual(media.start.text(),"Esporta copie")
        media.load_paths(["clip.mp4"])
        self.assertIn("Queued files",media.hint.text())
        w.close()

    def test_invalid_pack(self):
        (lingue.ROOT/"it"/(MANGA+".json")).write_text("{")
        lingue.configure("it")
        self.assertEqual(lingue.translator(MANGA)("Cover"),"Cover")
        self.assertEqual(lingue.L("Save"),"Salva")
        self.assertEqual(lingue.L("Delete preset “{}”?","{NAME}"),"Eliminare il preset «{NAME}»?")

    def test_no_language_packs(self):
        lingue.ROOT.rename(self.root/"unavailable")
        self.settings.setValue("ui/language","it")
        w=self.open()
        self.assertEqual(lingue.available(),{"en":"English"})
        self.assertEqual(lingue.current,"en")
        self.assertEqual(w.nav.tabs.tabText(2),"Gallery")
        w.nav.tabs.setCurrentIndex(3)
        self.assertEqual(w.nav.stack.currentWidget().widget.kind.currentText(),"Dialogue")
        w.nav.tabs.setCurrentIndex(4)
        self.assertEqual(w.nav.stack.currentWidget().widget.add.text(),"Choose files\u2026")
        w.close()

    def test_restart_and_late_plugin(self):
        import subprocess,sys,os
        w=self.open()
        self.select(w,"it")
        w.close()
        (lingue.ROOT/"it"/(MEDIA+".json")).unlink()
        code="""
import sys
from pathlib import Path
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication
import editor,lingue
app=QApplication([])
editor.BASE=Path(sys.argv[1])
lingue.ROOT=editor.BASE/"languages"
w=editor.Editor(QSettings(str(editor.BASE/"prefs.ini"),QSettings.IniFormat))
assert lingue.current=="it"
assert w.nav.tabs.tabText(2)=="Galleria"
w.nav.tabs.setCurrentIndex(4)
assert w.nav.stack.currentWidget().widget.add.text().startswith("Choose files")
w.nav.tabs.setCurrentIndex(3)
c=w.nav.stack.currentWidget().widget
assert c.tilt.text()=="Inclina lati"
assert c.kind.currentText()=="Dialogo"
w.close()
"""
        result=subprocess.run([sys.executable,"-B","-c",code,str(self.root)],cwd=BASE,
            env=dict(os.environ,QT_QPA_PLATFORM="offscreen"),capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr[-700:])

    def test_legacy_comic_output(self):
        from PySide6.QtWidgets import QFileDialog,QMessageBox
        from PySide6.QtGui import QImage,QTextCursor
        w=self.open()
        w.nav.tabs.setCurrentIndex(3)
        c=w.nav.stack.currentWidget().widget
        page=dict(W=800,H=1000,gap=0,panels=[dict(p=[[0,0],[1,0],[1,1],[0,1]],layers=[])],
            bubbles=[dict(x=.5,y=.15+i*.21,w=420,h=150,tx=.8,ty=.21+i*.21,size=32,kind=kind,text=text)
                for i,(kind,text) in enumerate(zip(("Dialogo","Pensiero","Urlo","Didascalia"),
                    ("Save","Dialogo","Galleria","\u65e5\u672c\u8a9e\nCaff\u00e8")))])
        path=self.root/"legacy.avecollage"
        original=json.dumps(dict(version=1,page=page)).encode()
        path.write_bytes(original)
        def output():
            with patch.object(QFileDialog,"getExistingDirectory",return_value=str(self.root)),patch.object(QMessageBox,"warning") as warn:
                old=set(self.root.glob("*/*.png"))
                self.assertTrue(c.export_images("PNG"),str(warn.call_args))
                new,=set(self.root.glob("*/*.png"))-old
                return QImage(str(new))
        with patch.object(QMessageBox,"warning") as warn:
            c.openProject(str(path))
            warn.assert_not_called()
        self.assertEqual(c.d["bubbles"],page["bubbles"])
        english=output()
        self.assertFalse(english.isNull())
        self.select(w,"it")
        self.assertEqual(output(),english)
        c.select_dialog(3)
        c.text.setPlainText("Save\nSalva")
        cursor=c.text.textCursor()
        cursor.setPosition(4)
        cursor.setPosition(2,QTextCursor.MoveMode.KeepAnchor)
        c.text.setTextCursor(cursor)
        before=json.dumps(c.pages)
        history=len(c.hist)
        modified=output()
        self.assertNotEqual(modified,english)
        self.select(w,"en")
        self.assertEqual(json.dumps(c.pages),before)
        self.assertEqual(len(c.hist),history)
        self.assertEqual(c.text.textCursor().position(),2)
        self.assertEqual(c.text.textCursor().selectedText(),"ve")
        self.assertEqual(output(),modified)
        self.assertEqual(path.read_bytes(),original)
        c.undo()
        self.assertEqual(c.d["bubbles"],page["bubbles"])
        c.mark_clean()
        w.close()

    def test_unsaved_editor_and_collage(self):
        from PySide6.QtGui import QImage
        from testi import encode,DEFAULT
        from pubblicazione import render
        from pubblica_collage import render as render_grid
        w=self.open()
        path=str(self.root/"Save.png")
        im=QImage(400,400,QImage.Format_RGB32)
        im.fill(0xff26788a)
        self.assertTrue(im.save(path))
        w.import_paths([path])
        key=encode(dict(DEFAULT,text="Save",size=26))
        w.canvas.overlay("text",key)
        w.sync()
        w.nav.tabs.setCurrentIndex(1)
        g=w.collage
        g.insert([path])
        g.change("W",440)
        g.change("H",460)
        g.marks.add("text",key)
        def snapshot():
            return (json.dumps(w.canvas.data()),json.dumps(g.d),len(w.canvas.past),len(g.hist),
                    render(w.canvas),render_grid(g))
        before=snapshot()
        for code in ("it","en"):
            self.select(w,code)
            self.assertEqual(snapshot(),before)
            self.assertNotEqual(w.clean,w.canvas.data())
            self.assertNotEqual(g.clean,g.d)
        w.clean=w.canvas.data()
        g.clean=g.d
        w.close()
