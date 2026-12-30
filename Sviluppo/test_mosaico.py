from PySide6.QtCore import QSettings
import tempfile,unittest
from pathlib import Path
from dataclasses import replace
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage,QColor
from PySide6.QtCore import Qt,QPointF
from editor import Editor
from livelli import Canvas
from progetti import Project
from mosaico import Stroke
from pubblicazione import render,plan,publish

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
class MosaicTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.photo=self.root/"photo.png"
        self.original=QImage(200,200,QImage.Format_ARGB32)
        for x in range(200):
            for y in range(200):
                self.original.setPixelColor(x,y,QColor("black" if (x+y)%2 else "white"))
        self.original.save(str(self.photo))
        self.c=Canvas()
        self.c.add([str(self.photo)])
        self.stroke=Stroke("rect",20,15,((130,135),(80,70)))

    def test_auto_folder(self):
        from unittest.mock import patch
        from cartelle import locations
        folder=self.root/"Immagini"
        cens=folder/"cens"
        settings=QSettings(str(self.root/"routing.ini"),QSettings.IniFormat)
        settings.setValue("export/folder",str(cens))
        w=Editor(settings)
        w.canvas=self.c
        w.sync()
        try:
            self.assertEqual(locations(settings)["Immagini"],folder)
            with patch("editor.publish",return_value=[self.root/"manual"/"result.png"]) as publish_mock:
                def check(expected):
                    w.export()
                    self.assertEqual(publish_mock.call_args.args[1],expected)
                    self.assertEqual(locations(settings)["Immagini"],expected.parent if expected.name=="cens" else expected)
                check(folder)
                self.c.mosaic(self.stroke)
                check(cens)
                self.c.undo()
                check(folder)
                self.c.redo()
                check(cens)
                self.c.edit(opacity=0)
                check(folder)
                self.c.edit(opacity=100,visible=False)
                check(folder)
                self.c.edit(visible=True,x=500)
                check(folder)
                self.c.edit(x=0)
                self.c.mosaic()
                check(folder)
                settings.setValue("output/root",str(self.root/"Custom"))
                self.c.mosaic(Stroke("brush",16,20,((10,20),(180,20))))
                check(self.root/"Custom"/"Immagini"/"cens")
                self.c.mosaic()
                check(self.root/"Custom"/"Immagini")
        finally:
            w.clean=w.canvas.data()
            w.close()

    def test_censored_names(self):
        c=self.c
        c.add([str(self.photo)])
        c.mosaic(self.stroke)
        self.assertEqual(plan(c)[2],"photo_censored")
        c.edit(visible=False)
        self.assertEqual(plan(c)[2],"photo")
        c.edit(visible=True,opacity=0)
        self.assertEqual(plan(c)[2],"photo")
        c.edit(opacity=100)
        c.mosaic()
        self.assertEqual(plan(c)[2],"photo")
        c.mosaic(Stroke("brush",16,20,((10,20),(180,20))))
        self.assertEqual(plan(c)[2],"photo_censored")
        overlay=QImage(100,100,QImage.Format_ARGB32)
        overlay.fill(0)
        for name in ("frame","Artist_minimal"):
            overlay.save(str(self.root/(name+".png")))
        c.overlay("frame",str(self.root/"frame.png"))
        c.sign(str(self.root/"Artist_minimal.png"))
        c.insert_stamp("manual","A_12")
        self.assertEqual(plan(c)[2:],("photo_censored_A_12_Artist","photo_censored_frame_A_12_Artist"))

    def test_two_publications(self):
        profile=self.root/"profile"
        profile.mkdir()
        import json
        from verifica_pacchetto import CLEAN
        for key,value in CLEAN.items():(profile/key).write_text(json.dumps(value),"utf8")
        folder=self.root/"out"
        publish(self.c,folder,profile)
        original=(folder/"photo.png").read_bytes()
        self.c.mosaic(self.stroke)
        publish(self.c,folder,profile)
        self.assertEqual((folder/"photo.png").read_bytes(),original)
        self.assertEqual({f.name for f in folder.iterdir()},{"photo.png","photo.txt","photo_censored.png","photo_censored.txt"})

    def test_rectangle_and_history(self):
        before=self.photo.read_bytes()
        self.assertNotIn("strokes",self.c.data()["layers"][0])
        self.c.mosaic(self.stroke)
        out=render(self.c)
        self.assertAlmostEqual(out.pixelColor(100,100).red(),127,delta=2)
        self.assertEqual(out.pixelColor(40,40),self.original.pixelColor(40,40))
        self.c.undo()
        self.assertEqual(render(self.c).pixelColor(100,100),QColor("white"))
        self.c.redo()
        self.assertEqual(out,render(self.c))
        self.c.mosaic()
        self.assertEqual(render(self.c).pixelColor(100,100),QColor("white"))
        self.c.undo()
        self.assertEqual(out,render(self.c))
        self.assertEqual(self.photo.read_bytes(),before)
        self.assertEqual(self.c.images[str(self.photo)].pixelColor(100,100),QColor("white"))

    def test_brush_project(self):
        self.c.mosaic(Stroke("brush",16,20,((10,20),(180,20))))
        self.c.mosaic(Stroke("brush",8,15,((40,80),)))
        out=render(self.c)
        for x,y in [(10,20),(80,20),(180,20),(40,80)]:
            self.assertAlmostEqual(out.pixelColor(x,y).red(),127,delta=2)
        self.assertEqual(out.pixelColor(60,80),QColor("white"))
        p=Project()
        p.data["canvas"]=self.c.data()
        file=self.root/"example.aveproject"
        p.save(file)
        copy=Project.open(file)
        self.assertEqual(copy.data,p.data)
        self.assertEqual(render(Canvas.restore(copy.data["canvas"])),out)

    def test_crop_and_mask(self):
        self.c.mosaic(self.stroke)
        f=QImage(100,100,QImage.Format_ARGB32)
        f.fill(0)
        f.save(str(self.root/"frame.png"))
        f.fill(Qt.black)
        f.save(str(self.root/"mask.png"))
        for mask in ("",str(self.root/"mask.png")):
            self.c.overlay("frame",str(self.root/"frame.png"),mask=mask)
            self.assertAlmostEqual(render(self.c,True).pixelColor(50,50).red(),127,delta=2)
            self.assertAlmostEqual(render(self.c).pixelColor(100,100).red(),127,delta=2)

    def test_independent_layers(self):
        self.c.arrange("duplicate")
        self.c.mosaic(self.stroke)
        self.assertFalse(self.c.state.layers[0].strokes)
        self.c.edit(visible=False)
        self.assertEqual(render(self.c).pixelColor(100,100),QColor("white"))
        with self.assertRaises(ValueError):self.c.mosaic()
        self.c.edit(visible=True,locked=True)
        with self.assertRaises(ValueError):self.c.mosaic()

    def test_tool_zoom(self):
        w=Editor(QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat))
        w.show()
        w.import_paths([str(self.photo)])
        w.canvas.edit(x=12,angle=90,scale=75)
        w.sync()
        app.processEvents()
        v=w.surface
        v.magnify(1.3)
        k,o=v.frame()
        mat=w.canvas.state.layers[0].matrix(self.original)
        point=lambda x,y:(o+mat.map(QPointF(x,y))*k).toPoint()
        for i in [1,2]:
            w.tool.setCurrentIndex(i)
            QTest.mousePress(v,Qt.LeftButton,pos=point(70,80))
            QTest.mouseMove(v,point(105,110))
            v.grab()
            QTest.mouseRelease(v,Qt.LeftButton,pos=point(115,120))
            strokes=w.canvas.state.layers[0].strokes
            self.assertEqual(len(strokes),i)
            self.assertEqual(strokes[-1].points[0],(70,80))
            self.assertEqual(strokes[-1].points[-1],(115,120))
        w.clear_mosaic.click()
        self.assertFalse(w.canvas.state.layers[0].strokes)
        w.undo.click()
        self.assertEqual(len(w.canvas.state.layers[0].strokes),2)
        w.clean=w.canvas.data()
        w.close()
