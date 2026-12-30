from PySide6.QtCore import QSettings
import unittest,tempfile
from unittest.mock import patch
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint
from editor import *

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
class LayerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.sources=[]
        for color in ("red","blue"):
            im=QImage(160,120,QImage.Format_ARGB32)
            im.fill(QColor(color))
            if color=="blue":im.setPixelColor(0,0,QColor("transparent"))
            im.setText("parameters","PRIVATE")
            path=self.root/(color+".png")
            self.assertTrue(im.save(str(path)))
            self.sources.append(str(path))
        self.c=Canvas()
        self.c.add(self.sources)
    def render(self,name):
        p=self.root/(name+".png")
        self.c.export(p)
        return QImage(str(p))
    def test_blending(self):
        image=self.render("blend")
        self.assertEqual(image.pixelColor(0,0),QColor("red"))
        self.assertEqual(image.pixelColor(1,1),QColor("blue"))
        self.assertEqual(image.textKeys(),[])
        self.c.edit(opacity=50)
        self.assertAlmostEqual(self.render("half").pixelColor(30,40).red(),128,delta=2)
        self.c.arrange(-1)
        self.assertEqual(self.render("reorder").pixelColor(30,40),QColor("red"))
        self.c.edit(visible=False)
        self.c.undo()
        self.assertTrue(self.c.state.layers[0].visible)
    def test_snapshot(self):
        self.c.edit(x=12,y=21,scale=76,opacity=70,angle=14)
        self.c.arrange("duplicate")
        self.c.edit(locked=True)
        s=self.c.state
        self.c.edit(x=1)
        self.c.arrange("delete")
        self.assertEqual(self.c.state,s)
        self.c.undo();self.c.undo();self.c.redo();self.c.redo()
        self.assertEqual(self.c.state,s)
        self.c.undo();self.c.edit(x=45)
        self.assertFalse(self.c.future)
    def test_file_roundtrip(self):
        self.c.edit(angle=45,x=48,scale=67)
        ref=self.render("ref")
        doc=Project()
        doc.data["canvas"]=self.c.data()
        doc.data["plugins"]["org.example.absent"]={"version":"0.1.0","payload":"test"}
        path=self.root/"one.aveproject"
        doc.save(path)
        doc2=Project.open(path)
        self.c=Canvas.restore(doc2.data["canvas"])
        self.assertEqual(doc2.data,doc.data)
        self.assertEqual(ref,self.render("copy"))
    def test_no_overwrite(self):
        p=Path(self.sources[0])
        before=p.read_bytes()
        with self.assertRaises(ValueError):self.c.export(p)
        self.assertEqual(p.read_bytes(),before)
        s=self.c.state
        with self.assertRaises(ValueError):self.c.add([self.sources[0],str(self.root/"missing.png")])
        self.assertEqual(s,self.c.state)
    def test_screen(self):
        w=Editor(QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat))
        w.show()
        w.import_paths(self.sources)
        app.processEvents()
        w.grab()
        self.assertIsNone(w.plugins)
        spin=w.values["opacity"]
        spin.setFocus();spin.selectAll()
        QTest.keyClicks(spin,"37");QTest.keyClick(spin,Qt.Key_Return)
        self.assertEqual(w.canvas.state.layers[-1].opacity,37)
        QTest.mouseClick(w.undo,Qt.LeftButton)
        self.assertEqual(spin.value(),100)
        QTest.mouseClick(w.redo,Qt.LeftButton)
        self.assertEqual(spin.value(),37)
        slider=w.sliders["opacity"]
        self.assertEqual(slider.value(),37)
        slider.setSliderDown(True)
        slider.setValue(73)
        slider.setValue(81)
        slider.setSliderDown(False)
        self.assertEqual(spin.value(),81)
        QTest.mouseClick(w.undo,Qt.LeftButton)
        self.assertEqual(spin.value(),37)
        pt=w.surface.rect().center()
        QTest.mousePress(w.surface,Qt.LeftButton,pos=pt)
        QTest.mouseMove(w.surface,pt+QPoint(45,12))
        QTest.mouseRelease(w.surface,Qt.LeftButton,pos=pt+QPoint(45,12))
        self.assertGreater(w.canvas.state.layers[-1].x,0)
        file=self.root/"example.aveproject"
        with patch("editor.QFileDialog.getSaveFileName",return_value=(str(file),"")):self.assertTrue(w.save())
        old=w.canvas.data()
        w.new()
        with patch("editor.QFileDialog.getOpenFileName",return_value=(str(file),"")):w.open_project()
        self.assertEqual(old,w.canvas.data())
        w.close()



    def test_view_navigation(self):
        w=Editor(QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat))
        w.show()
        w.import_paths(self.sources)
        app.processEvents()
        v=w.surface
        original=w.canvas.data()
        history=len(w.canvas.past)
        ref=self.root/"prima.png"
        w.canvas.export(ref)
        pt=v.rect().center()
        k,o=v.frame()
        anchor=QPointF(pt)+QPointF(26,-15)
        local=(anchor-o)/k
        v.magnify(2,anchor)
        k2,o2=v.frame()
        self.assertAlmostEqual(k2,2*k)
        self.assertLess(((anchor-o2)/k2-local).manhattanLength(),1e-6)
        QTest.mousePress(v,Qt.MiddleButton,pos=pt)
        QTest.mouseMove(v,pt+QPoint(36,12))
        QTest.mouseRelease(v,Qt.MiddleButton,pos=pt+QPoint(36,12))
        self.assertEqual(v.frame()[1],o2+QPointF(36,12))
        QTest.keyClick(v,Qt.Key_H,Qt.ControlModifier)
        self.assertTrue(v.concealed)
        QTest.mousePress(v,Qt.LeftButton,pos=pt)
        QTest.mouseRelease(v,Qt.LeftButton,pos=pt+QPoint(35,12))
        QTest.keyClick(v,Qt.Key_H,Qt.ControlModifier)
        self.assertFalse(v.concealed)
        self.assertEqual(w.canvas.data(),original)
        self.assertEqual(len(w.canvas.past),history)
        after=self.root/"dopo.png"
        w.canvas.export(after)
        self.assertEqual(ref.read_bytes(),after.read_bytes())
        QTest.mousePress(v,Qt.LeftButton,pos=pt)
        QTest.mouseRelease(v,Qt.LeftButton,pos=pt+QPoint(55,0))
        self.assertEqual(w.canvas.state.layers[-1].x,round(55/k2))
        QTest.keyClick(v,Qt.Key_0,Qt.ControlModifier)
        self.assertEqual(v.frame(),(k,o))
        w.clean=w.canvas.data()
        w.close()

    def test_sidebar(self):
        import shutil
        for directory,name in [("frames","A"),("shapes","B"),("shapes","B_texture"),("masks","B"),("ratings","C"),("extras","D")]:
            folder=self.root/"resources"/directory
            folder.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(self.sources[0],folder/(name+".png"))
        presets=self.root/"presets.json"
        presets.write_text(json.dumps([{"name":"Example","text":"Demo","opacity":128,"rotation":8}]))
        with patch("editor.BASE",self.root),patch("editor.PRESETS",presets):
            w=Editor(QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat))
            w.resize(940,610)
            w.show()
            w.import_paths(self.sources[:1])
            app.processEvents()
            def pick(role,name):
                box=w.pickers[role]
                i=box.findText(name)
                self.assertGreaterEqual(i,0)
                box.setCurrentIndex(i)
                box.activated.emit(i)
            w.tool.setCurrentIndex(2)
            self.assertTrue(w.mosaic_group.isVisible())
            pick("frame","A")
            self.assertEqual(w.tool.currentIndex(),0)
            w.values["scale"].setValue(30)
            pick("frame","Shape · B")
            self.assertTrue(w.texture_group.isVisible())
            self.assertEqual(w.texture.count(),2)
            w.texture.setCurrentIndex(1)
            w.texture.activated.emit(1)
            self.assertTrue(w.canvas.state.layers[-1].texture.endswith("B_texture.png"))
            self.assertEqual(w.canvas.state.layers[-1].scale,30)
            pick("rating","C")
            self.assertTrue(w.dest_group.isVisible())
            pick("extra","D")
            app.processEvents()
            self.assertEqual(w.scroll.horizontalScrollBar().maximum(),0)
            w.preset.setCurrentIndex(0)
            w.preset.activated.emit(0)
            text=w.canvas.state.layers[-1]
            self.assertEqual((text.role,text.opacity,text.angle),("text",50,8))
            self.assertTrue(w.edit_btn.isVisible())
            self.assertTrue(w.import_btn.isVisible())
            self.assertTrue(w.publish_btn.isVisible())
            self.assertGreaterEqual(w.stack.height(),90)
            w.clean=w.canvas.data()
            w.close()

