import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage,QColor
from PySide6.QtCore import Qt,QPointF,QRectF,QSettings
from PySide6.QtTest import QTest
from editor import Editor
from livelli import Canvas
from progetti import Project

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)

class Signatures(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.paths=[]
        for name,w,h in [('base',800,600),('firma',400,100),('altra',200,80)]:
            im=QImage(w,h,QImage.Format_ARGB32)
            im.fill(QColor('red' if name=='base' else 'blue'))
            if name!='base':
                for x in range(10):
                    for y in range(10):im.setPixelColor(x,y,QColor('transparent'))
            im.setText("parameters","PRIVATE")
            path=self.root/(name+'.png')
            self.assertTrue(im.save(str(path)))
            self.paths.append(str(path))
        self.c=Canvas()
        self.c.add(self.paths[:1])
        self.c.sign(self.paths[1])

    def rect(self):
        l=self.c.state.layers[-1]
        im=self.c.images[l.path]
        return l.matrix(im).mapRect(QRectF(im.rect()))

    def test_geometry_and_export(self):
        self.assertEqual(self.rect(),QRectF(576,532,200,50))
        self.c.position_signature(anchor=(0,0))
        self.assertEqual(self.rect(),QRectF(24,18,200,50))
        self.c.edit(opacity=50)
        path=self.root/'out.png'
        self.c.export(path)
        out=QImage(str(path))
        self.assertEqual(out.pixelColor(25,19),QColor("red"))
        self.assertAlmostEqual(out.pixelColor(50,30).blue(),128,delta=2)
        self.assertEqual(out.textKeys(),[])

    def test_replace(self):
        self.c.edit(opacity=45,angle=12)
        old=self.c.state
        center=self.rect().center()
        self.c.sign(self.paths[2],True)
        self.assertAlmostEqual((center-self.rect().center()).manhattanLength(),0)
        layer=self.c.state.layers[-1]
        self.assertEqual((layer.scale,layer.angle,layer.opacity),(100,12,45))
        self.c.undo()
        self.assertEqual(old,self.c.state)
        self.c.redo()
        self.assertEqual(self.c.state.layers[-1],layer)

    def test_project(self):
        p=Project()
        p.data["canvas"]=self.c.data()
        del p.data["canvas"]["layers"][0]["role"]
        path=self.root/"test.aveproject"
        p.save(path)
        copy=Canvas.restore(Project.open(path).data["canvas"])
        self.assertEqual(copy.state,self.c.state)
        self.assertEqual(copy.signature_index(),1)

    def test_protection(self):
        self.c.edit(locked=True)
        s=self.c.state
        self.c.position_signature(anchor=(0,0))
        with self.assertRaises(ValueError):self.c.sign(self.paths[2],True)
        self.assertEqual(self.c.state,s)
        self.c.edit(locked=False)
        s=self.c.state
        with self.assertRaises(ValueError):self.c.sign(str(self.root/'missing.png'),True)
        self.assertEqual(self.c.state,s)

    def test_scale_handles(self):
        from testi import encode,DEFAULT
        w=Editor(QSettings(str(self.root/"handle.ini"),QSettings.IniFormat))
        w.show()
        w.canvas=self.c
        try:
            v=w.surface
            for kind in ["signature","frame","shaped","extra","rating"]:
                role="frame" if kind=="shaped" else kind
                if role!="signature":self.c.overlay(role,self.paths[2],mask=self.paths[1] if kind=="shaped" else "")
                self.c.edit(angle=0 if role=="frame" else 32,scale=60)
                w.sync();app.processEvents()
                v.zoom=1.3
                k,o=v.frame()
                initial=self.c.state
                points=v.handles(initial)
                anchor=points[-1,-1]
                start=(o+points[1,1]*k).toPoint()
                end=(o+(points[1,1]+(points[1,1]-anchor)*.3)*k).toPoint()
                count=len(self.c.past)
                QTest.mousePress(v,Qt.LeftButton,pos=start)
                QTest.mouseMove(v,end)
                self.assertIs(self.c.state,initial)
                self.assertAlmostEqual(w.values["scale"].value(),78,delta=1)
                QTest.mouseRelease(v,Qt.LeftButton,pos=end)
                self.assertEqual(len(self.c.past),count+1)
                self.assertLess((v.handles(self.c.state)[-1,-1]-anchor).manhattanLength(),1.1)
                self.assertEqual(self.c.state.layers[-1].scale,w.values["scale"].value())
                before=self.rect()
                project=Project()
                project.data["canvas"]=self.c.data()
                dest=self.root/f"{kind}.aveproject"
                project.save(dest)
                restored=Canvas.restore(Project.open(dest).data["canvas"])
                self.assertEqual(restored.state,self.c.state)
                target=self.root/f"{kind}.png"
                restored.export(target)
                self.assertFalse(QImage(str(target)).isNull())
                self.c.undo()
                self.assertEqual(initial,self.c.state)
                after=self.rect()
                self.assertAlmostEqual(before.width()/before.height(),after.width()/after.height())
            self.c.edit(locked=True)
            self.assertFalse(v.handles(self.c.state))
            self.c.overlay("text",encode(dict(DEFAULT,text="Text")))
            self.assertFalse(v.handles(self.c.state))
        finally:
            w.clean=w.canvas.data()
            w.close()

    def test_drag_selected_signature(self):
        w=Editor(QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat))
        w.show()
        w.import_paths(self.paths[:1])
        app.processEvents()
        pt=w.surface.rect().center()
        ini=QSettings(str(self.root/'test.ini'),QSettings.IniFormat)
        with patch("editor.QSettings",return_value=ini),patch("editor.QFileDialog.getOpenFileName",return_value=(self.paths[1],"")) as picker:
            QTest.mouseClick(w.surface,Qt.RightButton,pos=pt)
            picker.assert_not_called()
            w.choose_signature()
            w.sync()
        self.assertEqual(ini.value("firme/cartella"),str(self.root))
        self.assertEqual(w.canvas.signature_index(),1)
        self.assertTrue(w.positions.isEnabled())
        w.positions.actions()[0].trigger()
        self.assertEqual(w.canvas.state.layers[-1].x,-76)
        s=w.canvas.state
        n=len(w.canvas.past)
        for button in (Qt.LeftButton,Qt.RightButton):
            QTest.mouseClick(w.surface,button,pos=pt)
            self.assertEqual(w.canvas.state,s)
            self.assertEqual(len(w.canvas.past),n)
        k,o=w.surface.frame()
        start=(o+QPointF(95,44)*k).toPoint()
        delta=QPointF(70*k,40*k).toPoint()
        QTest.mousePress(w.surface,Qt.LeftButton,pos=start)
        QTest.mouseMove(w.surface,start+delta)
        self.assertEqual(w.surface.preview.layers[0],s.layers[0])
        self.assertEqual(w.surface.preview.layers[1].x,s.layers[1].x+round(delta.x()/k))
        QTest.mouseRelease(w.surface,Qt.LeftButton,pos=start+delta)
        self.assertEqual(w.canvas.state.layers[1].y,s.layers[1].y+round(delta.y()/k))
        self.assertEqual(len(w.canvas.past),n+1)
        w.canvas.undo()
        self.assertEqual(w.canvas.state,s)
        w.canvas.edit(locked=True)
        locked=w.canvas.state
        QTest.mousePress(w.surface,Qt.LeftButton,pos=pt)
        QTest.mouseMove(w.surface,pt+delta)
        QTest.mouseRelease(w.surface,Qt.LeftButton,pos=pt+delta)
        self.assertEqual(w.canvas.state,locked)
        QTest.mouseClick(w.surface,Qt.LeftButton,Qt.ControlModifier,pos=pt)
        self.assertEqual(w.canvas.state.index,0)
        w.clean=w.canvas.data()
        w.close()

    def test_library(self):
        import shutil
        folder=self.root/"scelte"
        folder.mkdir()
        a=folder/"Alfa.png";b=folder/"Beta.PNG"
        shutil.copyfile(self.paths[1],a)
        shutil.copyfile(self.paths[2],b)
        (folder/"altro.txt").write_text("skip")
        ini=QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat)
        ini.setValue("firme/libreria",str(folder))
        w=Editor(ini)
        w.show()
        w.import_paths(self.paths[:1])
        box=w.signatures
        self.assertEqual(box.count(),2)
        self.assertEqual(box.currentIndex(),-1)
        with patch("editor.QFileDialog.getOpenFileName",side_effect=AssertionError):
            box.setCurrentIndex(0)
            box.activated.emit(0)
            self.assertEqual(w.canvas.state.layers[-1].path,str(a))
            w.canvas.edit(opacity=38)
            box.setCurrentIndex(1)
            box.activated.emit(1)
            self.assertEqual(len(w.canvas.state.layers),2)
            self.assertEqual(w.canvas.state.layers[-1].opacity,38)
            w.undo.click()
            self.assertEqual(box.currentText(),"Alfa")
            w.redo.click()
            self.assertEqual(box.currentText(),"Beta")
            w.clean=w.canvas.data()
            w.close()
            w=Editor(QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat))
            w.import_paths(self.paths[:1])
            self.assertIsNone(w.canvas.signature_index())
            self.assertEqual(w.signatures.currentText(),"Beta")
            w.apply_sign.click()
            self.assertEqual(w.canvas.state.layers[-1].path,str(b))
            shutil.copyfile(self.paths[1],folder/"Nuova.png")
            w.refresh_signatures()
            self.assertEqual(w.signatures.count(),3)
            w.clean=w.canvas.data()
            w.close()
