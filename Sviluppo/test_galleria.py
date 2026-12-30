import tempfile,unittest,os,time
from types import SimpleNamespace
from galleria import *
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtCore import QSettings
from PySide6.QtTest import QTest

app=QApplication.instance() or QApplication([])
class GalleryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name)
        self.parent=QWidget()
        self.parent.settings=QSettings(str(root/"test.ini"),QSettings.IniFormat)
        self.parent.surface=SimpleNamespace(concealed=True)
        self.parent.settings.setValue("media/root",str(root))
        self.parent.settings.setValue("export/folder",str(root/"custom"))
        self.paths=roots(self.parent.settings)
        for folder in self.paths.values():folder.mkdir()
        im=QImage(80,60,QImage.Format_RGB32)
        im.fill(0xff00ff00)
        for i in range(38):im.save(str(root/"custom"/f"photo_{i}.png"))
        (root/"custom"/"photo_1.txt").touch()
        (root/"custom"/"photo_1.json").touch()
        (root/"custom"/"photo_10.txt").touch()
        p=root/"Video"/"clip_clean"
        p.mkdir()
        (p/"clip.mp4").touch()
        (p/"clip_workflow_2.json").touch()
        (p/"clip_workflow.json").touch()
        m=root/"Modelli 3D"/"model.glb"
        m.touch()
        os.utime(m,(time.time()-86400*40,)*2)

    def test_gallery(self):
        dlg=Gallery(self.parent)
        dlg.show()
        POOL.waitForDone(3000)
        app.processEvents()
        self.assertEqual(len(dlg.entries),40)
        self.assertEqual(dlg.grid.count(),36)
        dlg.next.click()
        self.assertEqual(dlg.grid.count(),2)
        dlg.search.setText("photo_1.png")
        self.assertEqual(dlg.links.count(),2)
        self.assertTrue(dlg.hidden)
        dlg.toggle()
        POOL.waitForDone(3000)
        app.processEvents()
        self.assertFalse(dlg.grid.item(0).icon().isNull())
        dlg.toggle()
        dlg.search.clear()
        dlg.kind.setCurrentIndex(2)
        self.assertEqual(dlg.links.count(),2)
        dlg.kind.setCurrentIndex(3)
        self.assertEqual(dlg.grid.count(),1)
        dlg.period.setCurrentIndex(3)
        self.assertEqual(dlg.grid.count(),0)
        self.assertFalse(dlg.open.isEnabled())
        dlg.reject()

    def test_sections(self):
        root=self.paths["Immagini"]
        files=["CENS/sub/example.png","old_Censured_Name.png","new_censored.png"]
        for name in files+["uncensored.png"]:
            p=root/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.touch()
        dlg=Gallery(self.parent)
        POOL.waitForDone(3000)
        app.processEvents()
        names=lambda:{e[0].name for e in dlg.matches}
        self.assertEqual(len(names()),39)
        self.assertIn("uncensored.png",names())
        dlg.kind.setCurrentIndex(1)
        self.assertEqual(names(),{Path(n).name for n in files})
        dlg.search.setText("example")
        self.assertEqual(names(),{"example.png"})
        dlg.kind.setCurrentIndex(0)
        self.assertFalse(names())
        dlg.reject()

    def test_show_in_folder(self):
        from unittest.mock import patch
        path=self.paths["Immagini"]/"Cens"/"Prova, citt\u00e0 1.png"
        path.parent.mkdir()
        path.touch()
        dlg=Gallery(self.parent)
        POOL.waitForDone(3000)
        app.processEvents()
        dlg.kind.setCurrentIndex(1)
        dlg.search.setText("Prova")
        with patch("galleria.show_in_folder",return_value=True) as reveal, patch("galleria.QDesktopServices") as desktop:
            dlg.folder.click()
            reveal.assert_called_once_with(path)
            desktop.openUrl.assert_not_called()
            dlg.open.click()
            desktop.openUrl.assert_called_once_with(QUrl.fromLocalFile(str(path)))
            path.unlink()
            with patch("galleria.QMessageBox.warning") as warning:
                dlg.folder.click()
                warning.assert_called_once()
                self.assertEqual(reveal.call_count,1)
        dlg.reject()

    def test_editor_from_filtered_gallery(self):
        from editor import Editor
        from unittest.mock import patch
        w=Editor(self.parent.settings)
        w.nav.tabs.setCurrentIndex(2)
        dlg=w.gallery
        POOL.waitForDone(3000)
        app.processEvents()
        dlg.kind.setCurrentIndex(2)
        self.assertTrue(dlg.edit_image.isHidden())
        dlg.kind.setCurrentIndex(0)
        dlg.search.setText("absent")
        self.assertFalse(dlg.edit_image.isEnabled())
        dlg.search.setText("photo_17.png")
        dlg.edit_image.click()
        self.assertEqual(w.nav.tabs.currentIndex(),0)
        root=self.paths["Immagini"]
        self.assertEqual(w.canvas.state.source,str(root/"photo_17.png"))
        old=w.canvas
        w.nav.tabs.setCurrentIndex(2)
        dlg.search.setText("photo_1.png")
        with patch("editor.QMessageBox.question",return_value=QMessageBox.Cancel):
            dlg.edit_image.click()
        self.assertIs(w.canvas,old)
        self.assertEqual(w.nav.tabs.currentIndex(),2)
        with patch("editor.QMessageBox.question",return_value=QMessageBox.Discard):
            dlg.edit_image.click()
        self.assertEqual(w.canvas.state.source,str(root/"photo_1.png"))
        self.assertEqual(len(w.canvas.state.layers),1)
        self.assertIsNone(w.project.path)
        w.nav.tabs.setCurrentIndex(2)
        old=w.canvas
        (root/"photo_1.png").unlink()
        with patch("editor.QMessageBox.warning") as warning:
            dlg.edit_image.click()
            warning.assert_called_once()
        self.assertIs(w.canvas,old)
        w.clean=w.canvas.data()
        w.close()

    def test_video(self):
        p=self.paths["Video"]/"test.mp4"
        subprocess.run([str(BASE.parent/"tools"/"ffmpeg.exe"),"-v","error","-f","lavfi","-i","color=black:s=64x64:d=0.2","-c:v","mpeg4",str(p)],check=True)
        self.assertFalse(thumbnail(p,"Video").isNull())

        preview=p.with_name("test.preview.png")
        preview.write_bytes(b"corrupt")
        self.assertFalse(thumbnail(p,"Video",[preview]).isNull())

    def test_model_preview_fallback(self):
        folder=self.paths["Modelli 3D"]
        model=folder/"model.glb"
        self.assertTrue(thumbnail(model,"Modelli 3D").isNull())
        preview=folder/"model.preview.png"
        preview.write_bytes(b"corrupt")
        exact=folder/"model.png"
        image=QImage(24,24,QImage.Format_RGB32)
        image.fill(0xff1144cc)
        self.assertTrue(image.save(str(exact)))
        (folder/"model_preview.glb").touch()
        separate=folder/"model_preview.png"
        self.assertTrue(image.save(str(separate)))
        entries,errors=scan(self.paths,Event(),{"frames":folder,"shapes":folder})
        self.assertFalse(errors)
        links={e[0]:e[4] for e in entries if e[1]=="Modelli 3D"}
        self.assertEqual(len(links),2)
        self.assertEqual(links[model],(preview,exact))
        self.assertEqual(links[folder/"model_preview.glb"],(separate,))
        self.assertEqual(thumbnail(model,"Modelli 3D",links[model]).pixel(1,1),0xff1144cc)
        exact.unlink()
        self.assertTrue(thumbnail(model,"Modelli 3D",links[model]).isNull())

    def test_crop_filter(self):
        from unittest.mock import patch
        root=self.paths["Immagini"]
        for name in ["x_Firma.png","x_Firma.txt","x_Bordo_Firma.jpg","x_Cerchio_Oro_A_12_Firma.png",
                     "x_A_12_Firma.png","solo_bordo.png","x_Bordone_Firma.png","main_Bordo.png","main_Bordo.txt"]:
            (root/name).touch()
        for sub,name in [("frames","Bordo.png"),("shapes","Cerchio_Oro.png")]:
            folder=root.parent/"resources"/sub
            folder.mkdir(parents=True)
            (folder/name).touch()
        with patch("galleria.BASE",root.parent):
            dlg=Gallery(self.parent)
            POOL.waitForDone(3000)
            app.processEvents()
            names=lambda:{e[0].name for e in dlg.matches}
            self.assertIn("main_Bordo.png",names())
            self.assertIn("x_Bordone_Firma.png",names())
            self.assertNotIn("x_Bordo_Firma.jpg",names())
            dlg.crops.setCurrentIndex(2)
            self.assertEqual(names(),{"x_Bordo_Firma.jpg","x_Cerchio_Oro_A_12_Firma.png","solo_bordo.png"})
            dlg.kind.setCurrentIndex(2)
            self.assertEqual(names(),{"clip.mp4"})
            dlg.kind.setCurrentIndex(0)
            dlg.crops.setCurrentIndex(1)
            self.assertEqual(len(names()),45)
            dlg.reject()

    def test_tag_separators(self):
        from tag_locali import Cloud,QLineEdit
        dlg=Gallery(self.parent)
        POOL.waitForDone(3000)
        app.processEvents()
        photo=self.paths["Immagini"]/"photo_1.png"
        model=self.paths["Modelli 3D"]/"model.glb"
        dlg.db.save(photo,"red_eyes, lake","")
        dlg.db.save(model,"","redeyes")
        for spelling in ("red_eyes","Red Eyes","redeyes","#red__eyes"):
            dlg.search.setText(spelling)
            self.assertEqual({e[0] for e in dlg.matches},{photo})
            dlg.kind.setCurrentIndex(3)
            self.assertEqual({e[0] for e in dlg.matches},{model})
            dlg.kind.setCurrentIndex(0)
        dlg.search.setText("#redeyes, #lake")
        self.assertEqual([e[0] for e in dlg.matches],[photo])
        dlg.search.clear()
        cloud=TagDialog(None,dlg.db,None,dlg.entries)
        cloud.findChild(QLineEdit).setText("red eyes")
        self.assertEqual(set(cloud.findChild(Cloud).values),{"red_eyes","redeyes"})
        dlg.tag_filter="red_eyes"
        dlg.filter()
        self.assertEqual({e[0] for e in dlg.matches},{photo})
        dlg.kind.setCurrentIndex(3)
        self.assertEqual({e[0] for e in dlg.matches},{model})
        dlg.kind.setCurrentIndex(0)
        self.assertEqual(dlg.db.get(photo),[["red_eyes","lake"],[]])
        self.assertEqual(dlg.db.get(model),[[],["redeyes"]])
        cloud.reject()
        dlg.reject()

    def test_local_tag_search(self):
        dlg=Gallery(self.parent)
        POOL.waitForDone(3000)
        app.processEvents()
        photo=self.paths["Immagini"]/"photo_1.png"
        dlg.db.save(photo,"blue sky, lake","draft, studio privato")
        dlg.db.save(self.paths["Modelli 3D"]/"model.glb","blue_sky","")
        for query,n in [("BLUE SKY",1),("#blue_sky, lake",1),("draft",1),("#Studio__Privato",1),("#studio privato, #lake",1),("#photo",0),("photo",38),("lake, forest",0)]:
            dlg.search.setText(query)
            self.assertEqual(len(dlg.matches),n,query)
        dlg.reject()
