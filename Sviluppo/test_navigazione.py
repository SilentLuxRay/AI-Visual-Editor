import shutil,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
from PySide6.QtCore import QSettings,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMenu
from PySide6.QtGui import QImage
from editor import Editor
from motore import BASE,Catalog
from avvio import Studio
from galleria import POOL

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)

class NavigationTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.settings=QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat)
        self.settings.setValue("export/folder",tmp.name)
        self.settings.setValue("media/root",tmp.name)
        base=patch("editor.BASE",self.root)
        base.start()
        self.addCleanup(base.stop)

    def enable_media(self):
        pid="io.github.silentluxray.media"
        shutil.copytree(BASE/"plugins"/pid,self.root/"plugins"/pid)
        cat=Catalog(self.root)
        cat.toggle(cat.items[0])

    def test_media_lifecycle(self):
        self.enable_media()
        w=Editor(self.settings)
        page=w.nav.stack.widget(3)
        self.assertIsNone(page.widget)
        w.manage()
        ui=w.plugins
        self.assertIn("ComfyUI",ui.report.toPlainText())
        ui.place(0)
        w.nav.other.actions()[0].trigger()
        media=page.widget
        self.assertIsNotNone(media)
        media.worker=object()
        try:
            ui.switch()
            self.assertTrue(Catalog(self.root).active(ui.current()))
            self.assertFalse(w.close())
            with self.assertRaises(ValueError):w.configure_folders()
        finally:media.worker=None
        ui.switch()
        self.assertEqual(w.nav.tabs.count(),3)
        w.close()

    def test_tabs(self):
        self.enable_media()
        w=Editor(self.settings)
        w.resize(980,650)
        w.show()
        app.processEvents()
        menus=[w.nav.header.itemAt(i).widget().menu() for i in (3,4,5)]
        self.assertEqual([[a.text() for a in m.actions()] for m in menus[:2]],
          [["New","Open project…","Save","Save as…"],["Profiles…","Text presets…","Folders…","Plugins…","Import from 2.38…","Updates…","Language"]])
        tabs=w.nav.tabs.mapTo(w,w.nav.tabs.rect().topLeft())
        canvas=w.surface.mapTo(w,w.surface.rect().topLeft())
        self.assertEqual(canvas.x(),tabs.x())
        self.assertEqual(canvas.y(),tabs.y()+w.nav.tabs.height())
        self.assertEqual(menus[0].actions()[2].shortcut().toString(),"Ctrl+S")
        p=self.root/"photo.png"
        im=QImage(100,100,QImage.Format_RGB32)
        im.fill(0)
        im.save(str(p))
        w.import_paths([str(p)])
        state=w.canvas.state
        w.nav.tabs.setCurrentIndex(2)
        app.processEvents()
        self.assertTrue(w.gallery.isVisible())
        self.assertFalse(w.gallery.isWindow())
        w.gallery.search.setText("test")
        w.nav.tabs.setCurrentIndex(3)
        self.assertTrue(w.nav.stack.widget(3).widget.isVisible())
        w.nav.stack.widget(3).widget.load_paths([str(self.root/"clip.mp4")])
        w.nav.tabs.setCurrentIndex(2)
        self.assertEqual(w.gallery.search.text(),"test")
        self.assertFalse(any(a.isEnabled() for a in w.editor_actions))
        w.nav.tabs.setCurrentIndex(3)
        self.assertEqual(w.nav.stack.widget(3).widget.files.count(),1)
        w.nav.tabs.setCurrentIndex(0)
        self.assertEqual(w.canvas.state,state)
        w.clean=w.canvas.data()
        w.close()
        POOL.waitForDone(3000)

    def test_zip_install(self):
        from PySide6.QtWidgets import QFileDialog,QMessageBox
        from zipfile import ZipFile
        import json
        pid="org.example.test"
        path=self.root/"test-0.1.0.zip"
        ui=Studio(self.root,self.settings)
        manifest=dict(id=pid,name="Test",author="Test",version="0.1.0",api=1,kind="workspace")
        def make(source,extra=False):
            with ZipFile(path,"w") as archive:
                archive.writestr("plugin.json",json.dumps(manifest))
                archive.writestr("workspace.py",source)
                if extra:archive.writestr("../bad.txt","bad")
        source="raise RuntimeError('must never run')\ndef create_workspace(host): pass"
        make(source)
        with patch.object(QFileDialog,"getOpenFileName",return_value=(str(path),"")),patch.object(QMessageBox,"exec",return_value=QMessageBox.No) as ask,patch.object(QMessageBox,"warning") as warn:
            ui.install.click()
            self.assertFalse(ui.cat.items)
            ask.return_value=QMessageBox.Yes
            ui.install.click()
            warn.assert_not_called()
            self.assertEqual(ui.current().folder.name,pid)
            self.assertFalse(ui.cat.active(ui.current()))
            self.assertTrue(ui.toggle.isEnabled())
            make("def create_workspace(host): pass")
            ui.install.click()
            warn.assert_called_once()
            self.assertEqual((ui.current().folder/"workspace.py").read_text(),source)
        ui.close()

    def test_zip_rejections(self):
        import json,zipfile
        cat=Catalog(self.root)
        path=self.root/"sample.zip"
        pid="org.example.reader"
        def make(key,script,extra):
            with zipfile.ZipFile(path,"w") as archive:
                archive.writestr("plugin.json",json.dumps(dict(id=key,api=1,kind="image_reader",version="0.1.0",author="Test",name="A")))
                archive.writestr("reader.py",script)
                if extra:archive.writestr("../escape.py","bad")
        for key,script,extra in [(pid,"print(1)",True),("../other","print(1)",False),(pid,"def invalid(",False)]:
            make(key,script,extra)
            with self.assertRaises(ValueError):cat.install_zip(path,lambda m:True)
            self.assertFalse(Catalog(self.root).items)
        make(pid,"print(1)",False)
        cat.install_zip(path,lambda m:True)
        cat=Catalog(self.root)
        cat.toggle(cat.items[0])
        shutil.rmtree(self.root/"plugins"/pid)
        cat.install_zip(path,lambda m:True)
        self.assertFalse(Catalog(self.root).active(cat.items[0]))

    def test_plugin(self):
        shutil.copytree(BASE/"fixtures"/"generazione",self.root/"plugins"/"generazione")
        cat=Catalog(self.root)
        cat.toggle(cat.items[0])
        w=Editor(self.settings)
        self.assertTrue(w.nav.other.actions()[0].isEnabled())
        ui=Studio(self.root,self.settings)
        ui.changed.connect(w.nav.rebuild)
        ui.place(1)
        self.assertEqual(w.nav.tabs.count(),4)
        w.nav.tabs.setCurrentIndex(3)
        self.assertTrue(w.nav.stack.currentWidget().pick.isEnabled())
        ui.reload()
        self.assertEqual(ui.placement.currentIndex(),1)
        ui.place(0)
        self.assertEqual(w.nav.tabs.currentIndex(),0)
        self.assertEqual(w.nav.tabs.count(),3)
        ui.place(1)
        ui.switch()
        self.assertEqual(w.nav.tabs.count(),3)
        self.assertFalse(w.nav.other.actions()[0].isEnabled())
        w.close()

    def test_shared_folders(self):
        self.enable_media()
        from cartelle import Folders,locations
        w=Editor(self.settings)
        before=locations(self.settings)
        root=self.root/"shared"
        dlg=Folders(w)
        dlg.set_root(root)
        dlg.reject()
        self.assertEqual(locations(self.settings),before)
        self.assertFalse(root.exists())
        dlg=Folders(w)
        dlg.set_root(root)
        dlg.set_signature(self.root)
        dlg.accept()
        self.assertEqual(w.signature_dir(),self.root)
        for key,path in locations(self.settings).items():
            self.assertEqual(path,root/key)
            self.assertTrue(path.is_dir())
        w.nav.tabs.setCurrentIndex(3)
        self.assertEqual(w.nav.stack.widget(3).widget.root,root)
        w.nav.tabs.setCurrentIndex(2)
        self.assertEqual(w.gallery.paths,locations(self.settings))
        w.close()
        POOL.waitForDone(3000)

    def test_frame_folders(self):
        from cartelle import Folders,frame_dirs
        w=Editor(self.settings)
        dlg=Folders(w)
        im=QImage(100,100,QImage.Format_ARGB32)
        im.fill(0xffffffff)
        for key,names in {"frames":["Plain"],"shapes":["Oval","Oval_Gold"],"masks":["Oval"]}.items():
            folder=self.root/("custom_"+key)
            folder.mkdir()
            for name in names:im.save(str(folder/(name+".png")))
            dlg.set_frame(key,folder)
        dlg.accept()
        w.reload_assets()
        box=w.pickers["frame"]
        self.assertGreaterEqual(box.findText("Plain"),0)
        self.assertGreaterEqual(box.findText("Shape · Oval"),0)
        self.assertEqual(frame_dirs(self.settings),dlg.dirs)
        self.assertEqual(w.shape_masks[str(dlg.dirs["shapes"]/"Oval.png")],str(dlg.dirs["masks"]/"Oval.png"))
        for name in ("photo","photo_Plain","photo_Oval_Gold"):
            im.save(str(self.root/(name+".png")))
        w.nav.tabs.setCurrentIndex(2)
        POOL.waitForDone(3000)
        app.processEvents()
        self.assertEqual({e[0].stem for e in w.gallery.entries if e[5]},{"photo_Plain","photo_Oval_Gold"})
        w.close()
        POOL.waitForDone(3000)

    def test_collage_without_plugins(self):
        w=Editor(self.settings)
        self.assertFalse((self.root/"plugins").exists())
        w.nav.tabs.setCurrentIndex(1)
        self.assertEqual(w.collage.d['cols'],2)
        self.assertEqual([w.nav.tabs.tabText(i) for i in range(3)],["Editor","Collage","Gallery"])
        w.close()

    def test_workspace_lifecycle(self):
        pid="io.github.silentluxray.manga"
        folder=self.root/"plugins"/pid
        shutil.copytree(BASE/"plugins"/pid,folder)
        w=Editor(self.settings)
        self.assertEqual(w.nav.tabs.count(),3)
        w.manage()
        ui=w.plugins
        from PySide6.QtWidgets import QMessageBox
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):ui.switch()
        self.assertEqual(w.nav.tabs.count(),4)
        page=w.nav.stack.widget(3)
        self.assertIsNone(page.widget)
        w.nav.tabs.setCurrentIndex(3)
        self.assertIn('multipage comics',ui.report.toPlainText())
        comic=page.widget
        comic.newBubble()
        ui.place(0)
        self.assertFalse(w.nav.tabs.isTabVisible(3))
        w.nav.other.actions()[0].trigger()
        self.assertIs(w.nav.stack.currentWidget().widget,comic)
        self.assertTrue(comic.d["bubbles"])
        ui.place(1)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Cancel):ui.switch()
        self.assertTrue(Catalog(self.root).active(ui.current()))
        self.assertEqual(w.nav.tabs.count(),4)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Discard):ui.switch()
        self.assertEqual(w.nav.tabs.count(),3)
        self.assertFalse(Catalog(self.root).active(ui.current()))
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):ui.switch()
        with (folder/"workspace.py").open("a") as out:out.write("\n# updated\n")
        ui.reload()
        self.assertEqual(w.nav.tabs.count(),3)
        self.assertFalse(ui.cat.active(ui.current()))
        w.close()
