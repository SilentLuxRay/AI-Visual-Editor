import tempfile,unittest,json
from unittest.mock import patch
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage,QColor,QPainter
from PySide6.QtCore import Qt
from testi import TextDialog,encode,decode,DEFAULT,draw_text
from livelli import Canvas
from pubblicazione import render,target
from progetti import Project

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)

class Advanced(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.book=self.root/"presets.json"
        self.c=Canvas()
        self.c.add([self.png("base","red",400)])
        self.frame=self.png("circular","transparent",200)
        mask=QImage(100,100,QImage.Format_RGB32)
        mask.fill(Qt.white)
        p=QPainter(mask);p.setBrush(Qt.black);p.setPen(Qt.NoPen)
        p.drawEllipse(0,0,100,100);p.end()
        self.mask=str(self.root/"mask.png")
        self.assertTrue(mask.save(self.mask))

    def png(self,name,color,size):
        im=QImage(size,size,QImage.Format_ARGB32)
        im.fill(QColor(color))
        path=str(self.root/(name+".png"))
        self.assertTrue(im.save(path))
        return path

    def test_manage_presets(self):
        from testi import PresetManager,QMessageBox
        data=[dict(name="Uno",text="Primo"),dict(name="Due",text="Secondo",rotation=27,extra="keep")]
        self.book.write_text(json.dumps(data),"utf8")
        dlg=PresetManager(None,self.book)
        dlg.search.setText("secondo")
        self.assertEqual(dlg.list.currentRow(),1)
        with patch("testi.QInputDialog.getText",return_value=(" UNO ",True)),patch.object(QMessageBox,"warning") as warn:
            dlg.rename()
            warn.assert_called_once()
        with patch("testi.QInputDialog.getText",return_value=("Nuovo",True)):dlg.rename()
        self.assertEqual(dlg.entries[1]["name"],"Nuovo")
        dlg.list.setCurrentRow(0)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):dlg.remove()
        self.assertEqual(json.loads(self.book.read_text("utf8")),data)
        dlg.commit()
        self.assertEqual(json.loads(self.book.read_text("utf8")),[dict(data[1],name="Nuovo")])
        dlg=PresetManager(None,self.book)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):dlg.remove()
        self.assertFalse(dlg.rename_btn.isEnabled())
        dlg.reject()
        self.assertEqual(len(json.loads(self.book.read_text("utf8"))),1)

    def test_preset_conflict(self):
        from testi import PresetManager,QMessageBox
        self.book.write_text('[{"name":"Old"}]',"utf8")
        dlg=PresetManager(None,self.book)
        with patch("testi.QInputDialog.getText",return_value=("New",True)):dlg.rename()
        self.book.write_text("[]","utf8")
        with patch.object(QMessageBox,"warning") as warn:
            dlg.commit()
            warn.assert_called_once()
        self.assertEqual(self.book.read_text("utf8"),"[]")

    def test_mask(self):
        self.c.overlay("frame",self.frame,mask=self.mask)
        crop=render(self.c,True)
        self.assertEqual(crop.pixelColor(0,0).alpha(),0)
        self.assertEqual(crop.pixelColor(100,100),QColor("red"))
        self.assertEqual(render(self.c).pixelColor(100,100),QColor("red"))
        self.c.overlay("extra",self.png("icon","blue",10))
        self.assertEqual(target(self.c,self.c.state.layers[-1]),"frame")
        self.c.edit(x=103,y=103)
        self.assertEqual(target(self.c,self.c.state.layers[-1]),"main")
        self.assertEqual(render(self.c).pixelColor(105,105),QColor("blue"))
        self.assertEqual(render(self.c,True).pixelColor(5,5).alpha(),0)

    def test_texture_and_undo(self):
        texture=self.png("pattern","blue",30)
        self.c.overlay("frame",self.frame,mask=self.mask,texture=texture)
        self.assertEqual(render(self.c,True).pixelColor(100,100),QColor("blue"))
        self.c.overlay("frame",self.frame)
        self.assertEqual(render(self.c,True).pixelColor(0,0),QColor("red"))
        self.c.undo()
        copied=Canvas.restore(self.c.data())
        self.assertEqual(render(copied,True),render(self.c,True))

    def test_text(self):
        style=dict(DEFAULT,text="Città\nseconda riga",stroke="#ff0000",color="#efcc33",align="right",size=24)
        self.c.overlay("text",encode(style),opacity=68,angle=12)
        before=self.c.state
        self.c.overlay("text",encode(dict(style,size=34)),True)
        self.assertEqual(len(self.c.state.layers),2)
        self.c.undo()
        self.assertEqual(self.c.state,before)
        self.c.overlay("frame",self.frame,mask=self.mask)
        doc=Project();doc.data["canvas"]=self.c.data()
        file=self.root/"test.aveproject"
        doc.save(file)
        copy=Canvas.restore(Project.open(file).data["canvas"])
        self.assertEqual(decode(copy.state.layers[1].path),style)
        self.assertEqual(render(copy,True),render(self.c,True))
        self.assertEqual(copy.state.layers[1].opacity,68)
        self.assertEqual(copy.state.layers[1].angle,12)

    def test_legacy_and_preset(self):
        self.book.write_text(json.dumps([dict(name="Old",text="Demo",size=45,outline=2,color="#00ffaa",align="center",opacity=128,rotation=-25)]))
        d=TextDialog(None,store=self.book)
        d.use_preset(0)
        style,opacity,angle=d.values()
        self.assertEqual((style["text"],opacity,angle),("Demo",50,-25))
        d.text.setPlainText("Alfa\nBeta")
        d.color("stroke","#ff5599")
        d.bold.setChecked(False)
        d.spins["opacity"].setValue(73)
        d.align.setCurrentIndex(2)
        with patch("testi.QInputDialog.getText",return_value=("New",True)):d.save_preset()
        e=TextDialog(None,store=self.book)
        e.use_preset(1)
        self.assertEqual(e.values(),d.values())
        self.assertTrue(e.refresh())
        d.reject();e.reject()

    def test_invalid(self):
        before=self.c.state
        with self.assertRaises(ValueError):self.c.overlay("frame",self.frame,mask=str(self.root/"missing.png"))
        with self.assertRaises(ValueError):self.c.overlay("text",encode(dict(DEFAULT,text=" ")))
        self.assertEqual(before,self.c.state)


    def test_replace_frame_keeps_scale_and_center(self):
        from pubblicazione import bounds
        self.c.overlay("frame",self.frame)
        self.c.edit(scale=30,x=85,y=119)
        ref=bounds(self.c,self.c.state.layers[-1])
        for n in (604,1024,211,200):
            path=self.png("alt"+str(n),"transparent",n)
            self.c.overlay("frame",path,mask=self.mask if n!=200 else "")
            layer=self.c.state.layers[-1]
            self.assertEqual((layer.scale,layer.x,layer.y),(30,85,119))
            self.assertEqual(bounds(self.c,layer).center(),ref.center())
            self.assertAlmostEqual(bounds(self.c,layer).width(),n*.30)
            self.assertAlmostEqual(bounds(self.c,layer).height(),n*.30)
            self.assertEqual(render(self.c,True).width(),n)
            restored=Canvas.restore(self.c.data())
            self.assertEqual(bounds(restored,restored.state.layers[-1]),bounds(self.c,layer))
        self.c.undo()
        self.assertAlmostEqual(bounds(self.c,self.c.state.layers[-1]).width(),211*.30)
        self.c.redo()
        self.assertEqual(bounds(self.c,self.c.state.layers[-1]),ref)
        self.c.edit(scale=50)
        self.assertEqual(bounds(self.c,self.c.state.layers[-1]).width(),100)
