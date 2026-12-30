import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from functools import partial
from PySide6.QtCore import Qt,QSettings
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from editor import Editor
from progetti import Project
from testi import TextDialog,decode
from pubblicazione import publish,render
from pubblica_collage import render as grid_render
from verifica_pacchetto import CLEAN

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)

class NumericInput(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        for k,v in CLEAN.items():(self.root/k).write_text(json.dumps(v),"utf8")
        for name,w,h,col in [("photo",400,400,Qt.black),("signature",60,40,Qt.white)]:
            im=QImage(w,h,QImage.Format_RGB32)
            im.fill(col)
            im.save(str(self.root/(name+".png")))
        self.photo=str(self.root/"photo.png")
        self.sig=str(self.root/"signature.png")
        self.w=Editor(QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat))
        self.w.show()
        self.w.activateWindow()
        app.processEvents()

    def tearDown(self):
        if self.w.collage:self.w.collage.clean=self.w.collage.d
        self.w.clean=self.w.canvas.data()
        self.w.close()

    def type_value(self,field,n):
        field.setFocus()
        app.processEvents()
        self.assertTrue(field.hasFocus())
        field.selectAll()
        QTest.keyClicks(field,str(n))
        self.assertTrue(field.hasFocus())

    def text_dialog(self,dlg):
        dlg.show()
        dlg.activateWindow()
        app.processEvents()
        dlg.text.setPlainText("Test")
        spin=dlg.spins["size"]
        self.type_value(spin,42)
        self.assertEqual(dlg.sliders["size"].value(),42)
        dlg.sliders["size"].setValue(54)
        self.assertEqual(spin.value(),54)
        self.type_value(spin,42)
        dlg.apply()
        self.assertFalse(dlg.preview.pixmap().isNull())
        self.w.activateWindow()
        app.processEvents()
        return dlg.result()

    def test_editor(self):
        w=self.w
        w.import_paths([self.photo])
        w.canvas.sign(self.sig)
        w.sync()
        spin=w.values["opacity"]
        path=self.root/"edit.aveproject"
        self.type_value(spin,37)
        with patch("editor.QFileDialog.getSaveFileName",return_value=(str(path),"")):
            self.assertTrue(w.save())
        self.assertEqual(Project.open(path).data["canvas"]["layers"][-1]["opacity"],37)
        self.assertEqual(w.sliders["opacity"].value(),37)
        w.sliders["opacity"].setValue(70)
        self.assertEqual(spin.value(),70)
        self.type_value(spin,37)
        with patch("editor.roots",return_value={"Immagini":self.root}),patch("editor.publish",partial(publish,profile=self.root)),patch("editor.CheckExport.exec",return_value=1):
            w.export()
        expected=render(w.canvas)
        im=QImage(str(self.root/"photo_signature.png"))
        self.assertEqual(im.convertToFormat(expected.format()),expected)
        self.assertAlmostEqual(im.pixelColor(360,368).red(),94,delta=2)
        with patch.object(TextDialog,"exec",lambda dlg:self.text_dialog(dlg)):
            w.asset("text")
        self.assertTrue(w.save())
        layer=Project.open(path).data["canvas"]["layers"][-1]
        self.assertEqual(decode(layer["path"])["size"],42)
        saved=publish(w.canvas,self.root/"with_text",self.root)
        after=render(w.canvas)
        self.assertNotEqual(after,expected)
        self.assertEqual(QImage(str(saved[-1])).convertToFormat(after.format()),after)
        self.type_value(spin,61)
        QTest.keyClick(spin,Qt.Key_S,Qt.ControlModifier)
        app.processEvents()
        self.assertEqual(Project.open(path).data["canvas"]["layers"][-1]["opacity"],61)

    def test_collage(self):
        w=self.w
        w.nav.tabs.setCurrentIndex(1)
        g=w.collage
        g.insert([self.photo])
        for k,v in dict(W=400,H=400,cols=1,rows=1,gap=0).items():g.change(k,v)
        m=g.marks
        m.add("signature",self.sig)
        spin=m.fields["opacity"]
        path=self.root/"grid.avegrid"
        g.document=str(path)
        self.type_value(spin,37)
        QTest.keyClick(spin,Qt.Key_S,Qt.ControlModifier)
        app.processEvents()
        self.assertEqual(json.loads(path.read_bytes())["grid"]["marks"][0]["opacity"],37)
        self.assertEqual(m.opacity_slider.value(),37)
        history=len(g.hist)
        m.opacity_slider.setSliderDown(True)
        m.opacity_slider.setValue(49)
        m.opacity_slider.setValue(70)
        m.opacity_slider.setSliderDown(False)
        self.assertEqual(spin.value(),70)
        self.assertEqual(len(g.hist),history+1)
        g.undo()
        self.assertEqual(spin.value(),37)
        g.redo()
        self.assertEqual(spin.value(),70)
        self.type_value(spin,37)
        out=self.root/"collage.png"
        with patch("collage.locations",return_value={"Immagini":self.root}),patch("collage.QFileDialog.getSaveFileName",return_value=(str(out),"")):
            g.export()
        im=QImage(str(out))
        expected=grid_render(g)
        self.assertEqual(im.convertToFormat(expected.format()),expected)
        self.assertAlmostEqual(im.pixelColor(360,368).red(),94,delta=2)
        with patch.object(TextDialog,"exec",lambda dlg:self.text_dialog(dlg)):
            m.edit(False)
        self.assertTrue(g.save())
        mark=json.loads(path.read_bytes())["grid"]["marks"][-1]
        self.assertEqual(decode(mark["path"])["size"],42)
        from pubblica_collage import publish as grid_publish
        saved=grid_publish(g,self.root/"text.png",profile=self.root)
        after=grid_render(g)
        self.assertNotEqual(after,expected)
        self.assertEqual(QImage(str(saved[-1])).convertToFormat(after.format()),after)

    def test_outline_precision(self):
        from testi import encode
        from livelli import Layer
        dlg=TextDialog(self.w)
        dlg.show()
        dlg.activateWindow()
        app.processEvents()
        dlg.text.setPlainText("Example")
        field=dlg.spins["outline"]
        with patch.object(dlg,"pick") as pick:
            for raw,key,expected in [("2,75",Qt.Key_Return,2.75),("3.25",Qt.Key_Tab,3.25),("2.75",Qt.Key_Enter,2.75)]:
                self.type_value(field,raw)
                QTest.keyClick(field,key)
                self.assertTrue(dlg.isVisible())
                self.assertEqual(field.value(),expected)
                self.assertEqual(dlg.sliders["outline"].value(),round(expected*100))
                self.assertEqual(dlg.values()[0]["outline"],expected)
                if key==Qt.Key_Tab:self.assertFalse(field.hasFocus())
            pick.assert_not_called()
        for raw in ["50.01","2.555","2..5","-3","1,"]:
            self.type_value(field,raw)
            self.assertFalse(field.hasAcceptableInput())
            dlg.apply()
            self.assertTrue(dlg.isVisible())
            QTest.keyClick(field,Qt.Key_Escape)
            self.assertEqual(field.value(),2.75)
            self.assertTrue(field.hasAcceptableInput())
        self.type_value(field,"4,5")
        QTest.keyClick(field,Qt.Key_Escape)
        self.assertEqual(field.value(),2.75)
        dlg.apply()
        self.assertTrue(dlg.result())
        style=dlg.values()[0]
        other=TextDialog(self.w,Layer(encode(style),role="text"))
        self.assertEqual(other.values()[0]["outline"],2.75)
        self.assertTrue(other.refresh())
        other.reject()

    def test_incomplete_save(self):
        w=self.w
        w.import_paths([self.photo])
        w.canvas.sign(self.sig)
        w.sync()
        spin=w.values["opacity"]
        path=self.root/"edit.aveproject"
        self.type_value(spin,37)
        QTest.keyClick(spin,Qt.Key_Return)
        with patch("editor.QFileDialog.getSaveFileName",return_value=(str(path),"")):
            self.assertTrue(w.save())
        original=path.read_bytes()
        for bad in ["","101","-2","37.5","3,7"]:
            spin.selectAll()
            if bad:QTest.keyClicks(spin,bad)
            else:QTest.keyClick(spin,Qt.Key_Backspace)
            self.assertFalse(spin.hasAcceptableInput())
            QTest.keyClick(spin,Qt.Key_Tab)
            self.assertTrue(spin.hasFocus())
            self.assertFalse(w.save())
            self.assertEqual(path.read_bytes(),original)
            QTest.keyClick(spin,Qt.Key_Escape)
            self.assertEqual(spin.value(),37)
            self.assertTrue(spin.hasAcceptableInput())
            self.assertEqual(w.canvas.state.layers[-1].opacity,37)
            self.assertEqual(w.sliders["opacity"].value(),37)
        self.type_value(spin,72)
        QTest.keyClick(spin,Qt.Key_Tab)
        self.assertEqual(w.canvas.state.layers[-1].opacity,72)
        self.assertEqual(w.sliders["opacity"].value(),72)
