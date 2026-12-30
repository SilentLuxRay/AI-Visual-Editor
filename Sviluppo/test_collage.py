from PySide6.QtGui import QImage
import tempfile,unittest
from unittest.mock import patch
from PySide6.QtTest import QTest
from editor import *
from motore import Catalog
import shutil
from PySide6.QtCore import QPoint

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
class CollageTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        pid="io.github.silentluxray.manga"
        shutil.copytree(BASE/"plugins"/pid,self.root/"plugins"/pid)
        cat=Catalog(self.root)
        cat.toggle(cat.items[0])
        base=patch("editor.BASE",self.root)
        base.start();self.addCleanup(base.stop)
        self.w=Editor(QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat))
        self.w.settings.setValue("export/folder",tmp.name)
        self.w.show()
        self.w.nav.tabs.setCurrentIndex(3)
        app.processEvents()
        self.c=self.w.nav.stack.currentWidget().widget
        self.files=[]
        for i,col in enumerate((Qt.red,Qt.blue)):
            im=QImage(600,400,QImage.Format_ARGB32)
            im.fill(col)
            path=str(self.root/f"{i}.png")
            im.save(path)
            self.files.append(path)

    def tearDown(self):
        self.c.mark_clean()
        self.w.close()

    def test_global_open(self):
        doc=str(self.root/"story.avecomic")
        self.c.newBubble()
        self.c.text.setPlainText("Pagina")
        with patch.object(QFileDialog,"getSaveFileName",return_value=(doc,"")):
            self.assertTrue(self.c.save())
        self.c.new()
        self.w.nav.tabs.setCurrentIndex(0)
        with patch.object(QFileDialog,"getOpenFileName",return_value=(doc,"")) as dialog:
            self.w.project_action(self.w.open_project)
        for ext in ("*.avecomic","*.avecollage","*.aveproject","*.avegrid"):
            self.assertIn(ext,dialog.call_args.args[3].split(";;")[0])
        self.assertEqual(self.w.nav.tabs.currentIndex(),3)
        self.assertEqual(self.c.d["bubbles"][0]["text"],"Pagina")

    def test_disabled_formats_hidden(self):
        cat=Catalog(self.root)
        cat.toggle(cat.items[0])
        self.w.nav.rebuild()
        with patch.object(QFileDialog,"getOpenFileName",return_value=("","")) as dialog:
            self.w.project_action(self.w.open_project)
        filters=dialog.call_args.args[3]
        self.assertNotIn("*.avecomic",filters)
        self.assertNotIn("*.avecollage",filters)
        self.assertIn("*.avegrid",filters)

    def test_number_render(self):
        c=self.c
        c.d.update(W=600,H=600)
        for i in range(6):
            c.number_position.setCurrentIndex(i)
            image=QImage(600,600,QImage.Format_ARGB32)
            image.fill(Qt.white)
            painter=QPainter(image)
            try:c.page.renderPage(painter)
            finally:painter.end()
            for j in range(6):
                x=(0,260,520)[j%3]
                y=540 if j>=3 else 0
                dark=any(image.pixelColor(a,b).lightness()<100
                         for a in range(x,x+80) for b in range(y,y+60))
                self.assertEqual(dark,i==j)

    def test_dialog_mask(self):
        c=self.c
        c.insert(self.files,grid=True)
        c.d.update(W=600,H=600,gap=20)
        top,bottom=c.d['panels']
        top['p']=[[0,0],[1,0],[1,.7],[0,.3]]
        bottom['p']=[[0,.3],[1,.7],[1,1],[0,1]]
        c.newBubble()
        b=c.d['bubbles'][0]
        b.update(x=.5,y=.48,w=400,h=200,text="",tx=.5,ty=.8)
        original=b.copy()
        self.assertEqual(c.render_image(0).pixelColor(200,320),QColor(Qt.white))
        c.clip_dialog.click()
        self.assertEqual(b['clip_panel'],0)
        im=c.render_image(0)
        self.assertEqual(im.pixelColor(200,320),QColor(Qt.blue))
        self.assertEqual(im.pixelColor(400,310),QColor(Qt.white))
        self.assertEqual(im.pixelColor(300,420),QColor(Qt.blue))
        c.newBubble()
        self.assertFalse(c.clip_dialog.isChecked())
        c.remove()
        doc=str(self.root/"mask.avecomic")
        with patch.object(QFileDialog,"getSaveFileName",return_value=(doc,"")):
            self.assertTrue(c.save())
        c.new()
        c.openProject(doc)
        c.select_dialog(0)
        self.assertTrue(c.clip_dialog.isChecked())
        c.bind_dialog(1)
        self.assertEqual(c.render_image(0).pixelColor(400,310),QColor(Qt.red))
        c.clip_dialog.click()
        self.assertEqual(c.d['bubbles'][0],original)
        c.undo()
        self.assertEqual(c.d['bubbles'][0]['clip_panel'],1)
        c.single()
        self.assertEqual(c.d['bubbles'][0]['clip_panel'],0)

    def test_bubble_style_and_wrap(self):
        from testi import TextDialog
        c=self.c
        c.newBubble()
        def edit(dialog):
            dialog.text.setPlainText("Sky over the hills")
            dialog.spins["size"].setValue(40)
            dialog.spins["outline"].setValue(2.75)
            dialog.spins["opacity"].setValue(87)
            dialog.apply()
            return dialog.result()
        with patch.object(TextDialog,"exec",edit):
            c.style_btn.click()
        b=c.d["bubbles"][0]
        self.assertEqual((b["text"],b["size"]),("Sky over the hills",40))
        self.assertEqual(b["style"]["opacity"],87)
        self.assertEqual(b["style"]["outline"],2.75)
        c.fields["h"].setValue(170)
        c.fields["w"].setValue(950)
        self.assertTrue(c.overflow.isHidden())
        c.fields["w"].setValue(320)
        self.assertFalse(c.overflow.isHidden())
        c.fields["h"].setValue(480)
        self.assertTrue(c.overflow.isHidden())
        self.assertEqual(b["text"],"Sky over the hills")
        self.assertEqual(b["size"],40)
        c.text.setPlainText("longword"*30)
        self.assertFalse(c.overflow.isHidden())
        c.text.setPlainText("")
        self.assertTrue(c.overflow.isHidden())

    def test_snap_segments_and_corners(self):
        from PySide6.QtCore import QPointF
        c=self.c
        c.d.update(W=1000,H=700,gap=20)
        c.insert(self.files,grid=True)
        a,b=c.d["panels"]
        a["p"]=[[0,0],[1,0],[.8,.26],[0,.2]]
        b["p"]=[[0,.3],[1,.7],[1,1],[0,1]]
        c.i=0
        c.sync()
        app.processEvents()
        view=c.page
        W,H,k,o=view.frame()
        def screen(x,y):return (o+QPointF(x*W,y*H)*k).toPoint()
        def drag(dest,guide):
            start=screen(*a["p"][2])
            QTest.mousePress(view,Qt.LeftButton,pos=start)
            self.assertEqual(view.drag,"vertex")
            QTest.mouseMove(view,dest)
            self.assertEqual(view.snap_guide is not None,guide)
            if guide:view.grab()
            QTest.mouseRelease(view,Qt.LeftButton,pos=dest)
            self.assertIsNone(view.snap_guide)
        drag(screen(.8,.62)+QPoint(0,-3),True)
        x,y=a["p"][2]
        self.assertAlmostEqual(y,.3+.4*x,places=7)
        drag(screen(.75,.4),False)
        self.assertGreater(abs(a["p"][2][1]-.6),.1)
        drag(screen(1,.7)+QPoint(-2,-2),True)
        self.assertEqual(a["p"][2],b["p"][1])
        c.undo()
        self.assertNotEqual(c.d["panels"][0]["p"][2],b["p"][1])
        c.redo()
        self.assertEqual(c.d["panels"][0]["p"][2],b["p"][1])

    def test_twenty_pixel_gutters(self):
        from PySide6.QtCore import QPointF
        c=self.c
        c.d.update(W=800,H=800,gap=20,numbered=False)
        c.insert(self.files,grid=True)
        c.i=0
        a,b=c.d["panels"]
        def measure(im,x,y,nx,ny):
            # In a strip 40 px long along the seam, integrate each half separately.
            # Both photos have zero green, white paper is 255.
            areas=[0.,0.]
            for i in range(round(x)-38,round(x)+39):
                for j in range(round(y)-38,round(y)+39):
                    dx=i+.5-x;dy=j+.5-y
                    distance=nx*dx+ny*dy
                    along=nx*dy-ny*dx
                    if not -20<=along<20 or abs(distance)>16:continue
                    fraction=im.pixelColor(i,j).green()/255
                    if abs(distance)<9.2:self.assertEqual(fraction,1)
                    if abs(distance)>10.8:self.assertEqual(fraction,0)
                    # A pixel crossing the centre line contributes to both sides.
                    share=max(0.,min(1.,.5+distance))
                    areas[1]+=fraction*share/40
                    areas[0]+=fraction*(1-share)/40
            for half in areas:self.assertAlmostEqual(half,10,delta=.05)
            self.assertAlmostEqual(sum(areas),20,delta=.05)
        measure(c.render_image(0),400,400,0,1)
        a["p"]=[[0,0],[.5,0],[.5,1],[0,1]]
        b["p"]=[[.5,0],[1,0],[1,1],[.5,1]]
        measure(c.render_image(0),400,400,1,0)
        a["p"]=[[0,0],[1,0],[1,.875],[0,.125]]
        b["p"]=[[0,.125],[1,.875],[1,1],[0,1]]
        c.sync()
        measure(c.render_image(0),400,400,-.6,.8)
        c.cut.setChecked(True)
        app.processEvents()
        W,H,k,o=c.page.frame()
        start=(o+QPointF(200,40)*k).toPoint()
        end=(o+QPointF(200,190)*k).toPoint()
        QTest.mousePress(c.page,Qt.LeftButton,pos=start)
        QTest.mouseMove(c.page,end)
        QTest.mouseRelease(c.page,Qt.LeftButton,pos=end)
        self.assertEqual(len(c.d["panels"]),3)
        c.insert(self.files[1:])
        x=c.d["panels"][0]["p"]
        split_x=next(pt[0] for pt in x if 0<pt[0]<1)*800
        with patch.object(QFileDialog,"getExistingDirectory",return_value=str(self.root)),patch.object(QMessageBox,"warning") as warn:
            self.assertTrue(c.export_images("PNG"),str(warn.call_args))
        path,=self.root.glob("*_PNG/*.png")
        out=QImage(str(path))
        self.assertEqual(out.size(),QSize(800,800))
        measure(out,400,400,-.6,.8)
        measure(out,split_x,120,1,0)
        # Drag from the short side of the junction. The two smaller panels
        # must still meet the longer one along the whole diagonal.
        c.i=next(i for i,f in enumerate(c.d["panels"][:2]) if [0,.125] in f["p"])
        c.sync()
        start=(o+QPointF(0,100)*k).toPoint()
        end=start+QPoint(0,25)
        QTest.mousePress(c.page,Qt.LeftButton,pos=start)
        QTest.mouseMove(c.page,end)
        QTest.mouseRelease(c.page,Qt.LeftButton,pos=end)
        left=c.d["panels"][2]["p"][0][1]
        self.assertGreater(left,.125)
        for f in c.d["panels"][:2]:
            joint=next(v for v in f["p"] if 0<v[0]<1 and v[1]>0)
            self.assertAlmostEqual(joint[1],left+(.875-left)*joint[0],places=8)
        c.undo()
        self.assertEqual(c.render_image(0),out.convertToFormat(QImage.Format_RGB32))

    def test_tilt_sides(self):
        from copy import deepcopy
        from PySide6.QtCore import QPointF
        c=self.c
        c.d.update(W=600,H=600)
        c.sync()
        view=c.page
        def tilt(side):
            c.tilt.setChecked(True)
            app.processEvents()
            _,_,k,o=view.frame()
            before=deepcopy(c.d["panels"][0]["p"])
            pt=lambda v:QPointF(v[0]*600,v[1]*600)
            start=(o+pt(before[side])*k).toPoint()
            move=((pt(before[side-1])-pt(before[side]))*(k*.14)).toPoint()
            QTest.mousePress(view,Qt.LeftButton,pos=start)
            self.assertEqual(view.drag,"tilt")
            QTest.mouseMove(view,start+move)
            QTest.mouseRelease(view,Qt.LeftButton,pos=start+move)
            after=c.d["panels"][0]["p"]
            for j in range(4):
                first=pt(before[(j+1)%4])-pt(before[j])
                last=pt(after[(j+1)%4])-pt(after[j])
                cross=first.x()*last.y()-first.y()*last.x()
                if j==side:self.assertGreater(abs(cross),1000)
                else:self.assertAlmostEqual(cross,0,places=6)
        for side in range(4):
            tilt(side)
            c.undo()
        for side in range(4):tilt(side)
        self.assertTrue(all(0<x<1 or 0<y<1 for x,y in c.d["panels"][0]["p"]))

    def test_cut_layout_double(self):
        from PySide6.QtCore import QPointF
        from copy import deepcopy
        import json
        c=self.c
        c.d.update(W=600,H=600,gap=12,numbered=False)
        c.sync()
        def cut(a,b):
            c.cut.setChecked(True)
            app.processEvents()
            W,H,k,o=c.page.frame()
            pos=lambda pt:(o+QPointF(pt[0]*W,pt[1]*H)*k).toPoint()
            QTest.mousePress(c.page,Qt.LeftButton,pos=pos(a))
            QTest.mouseMove(c.page,pos=pos(b))
            QTest.mouseRelease(c.page,Qt.LeftButton,pos=pos(b))
            self.assertEqual(len(c.d["panels"]),2)
        for a,b in [((.4,0),(0,.4)),((0,.4),(.4,0)),((.3,0),(.7,1))]:
            cut(a,b)
            self.assertEqual(sorted(len(f["p"]) for f in c.d["panels"]),[3,5] if a[1]+b[1]<1 else [4,4])
            c.undo()
        cut((0,.3),(1,.7))
        for i,path in enumerate(self.files):
            c.i=i;c.li=-1
            c.insert([path])
            c.current().update(border=5,ink="#00ff00")
        c.sync()
        original=c.render_image(0)
        polys=deepcopy([f["p"] for f in c.d["panels"]])
        doc=self.root/"template.avelayout"
        with patch.object(QFileDialog,"getSaveFileName",return_value=(str(doc),"")):
            self.assertTrue(c.save_layout())
        raw=doc.read_bytes()
        self.assertNotIn(b"src",raw)
        self.assertNotIn(b".png",raw)
        c.add_page()
        c.d.update(W=1200,H=1200,numbered=False)
        c.sync()
        def apply():
            with patch.object(QFileDialog,"getOpenFileName",return_value=(str(doc),"")):
                return c.apply_layout()
        self.assertTrue(apply())
        self.assertEqual(c.d["gap"],24)
        self.assertEqual([f["p"] for f in c.d["panels"]],polys)
        for i,path in enumerate(self.files):
            c.i=i;c.li=-1
            c.insert([path])
            self.assertEqual(c.current()["border"],10)
        larger=c.render_image(1)
        for y in range(600):
            if original.pixelColor(300,y)==original.pixelColor(300,max(0,y-1))==original.pixelColor(300,min(599,y+1)):
                self.assertEqual(original.pixelColor(300,y),larger.pixelColor(600,2*y))
        for image,n in [(original,1),(larger,2)]:
            colors=[image.pixelColor(300*n,y) for y in range(250*n,350*n)]
            self.assertAlmostEqual(colors.count(QColor(Qt.white)),12*n*1.077,delta=2)
            self.assertAlmostEqual(colors.count(QColor(Qt.green)),10*n*1.077,delta=3)
            self.assertIn(QColor(Qt.red),colors)
            self.assertIn(QColor(Qt.blue),colors)
        before=deepcopy(c.d)
        corrupt=json.loads(raw)
        corrupt["panels"].pop()
        doc.write_text(json.dumps(corrupt))
        with patch.object(QMessageBox,"warning") as warn:
            self.assertFalse(apply())
            warn.assert_called_once()
        self.assertEqual(c.d,before)
        doc.write_bytes(raw)
        history=len(c.hist)
        self.assertTrue(apply())
        self.assertEqual(c.d,before)
        self.assertEqual(len(c.hist),history)
        c.fields["gap"].setValue(8)
        self.assertTrue(apply())
        self.assertEqual(c.d,before)
        c.undo()
        self.assertEqual(c.d["gap"],8)
        c.redo()
        self.assertEqual(c.d,before)

    def test_vector_bubble_roundtrip(self):
        from testi import encode,DEFAULT
        from copy import deepcopy
        from PySide6.QtCore import QPointF
        c=self.c
        c.d.update(W=3000,H=3600,color="#627389",numbered=False)
        text="First line\nSecond line"
        c.marks.add("text",encode(dict(DEFAULT,text=text,size=72,outline=2.5,color="#153040",stroke="#f0f0f0")))
        c.marks.update(x=.27,y=.28)
        original=deepcopy(c.d)
        self.assertFalse(c.convert_btn.isHidden())
        c.convert_btn.click()
        self.assertEqual(len(c.d["bubbles"]),1)
        self.assertFalse(c.d["marks"])
        c.undo()
        self.assertEqual(c.d,original)
        c.redo()
        c.select_dialog(0)
        b=c.d["bubbles"][0]
        self.assertEqual((b["text"],b["x"],b["y"],b["size"]),(text,.27,.28,72))
        self.assertEqual(b["style"]["outline"],2.5)
        c.fields["h"].setValue(40)
        self.assertFalse(c.overflow.isHidden())
        c.fields["h"].setValue(550)
        c.fields["w"].setValue(1150)
        self.assertTrue(c.overflow.isHidden())
        c.newBubble()
        c.d["bubbles"][1].update(x=.73,y=.62,tx=.83,ty=.8,w=1000,h=500,size=64,text="A second bubble")
        c.sync()
        view=c.page
        for i in (0,1):
            c.select_dialog(1-i)
            before=deepcopy(c.d["bubbles"])
            b=before[i]
            _,_,k,o=view.frame()
            start=(o+QPointF(b["tx"]*3000,b["ty"]*3600)*k).toPoint()
            move=QPoint(-24,17)
            QTest.mousePress(view,Qt.LeftButton,pos=start)
            self.assertEqual(view.drag,"tip")
            QTest.mouseMove(view,start+move)
            QTest.mouseRelease(view,Qt.LeftButton,pos=start+move)
            after=c.d["bubbles"][i]
            self.assertEqual(before[1-i],c.d["bubbles"][1-i])
            for key in ("x","y","w","h","text","size"):self.assertEqual(b[key],after[key])
            self.assertAlmostEqual(after["tx"],b["tx"]+move.x()/k/3000)
            self.assertAlmostEqual(after["ty"],b["ty"]+move.y()/k/3600)
        direct=deepcopy(c.d)
        reference=c.render_image(0)
        for x,y in [(810,1008),(2190,2232)]:
            pixels=[reference.pixelColor(i,j).lightness() for i in range(x-300,x+300,4) for j in range(y-130,y+130,4)]
            self.assertLess(min(pixels),85)
            self.assertGreater(max(pixels),240)
        for i,b in enumerate(direct["bubbles"]):
            c.select_dialog(1-i)
            for _ in range(4):
                for w,h in [(200,90),(1900,1000),(b["w"],b["h"])]:
                    c.fields["w"].setValue(w)
                    c.fields["h"].setValue(h)
        self.assertEqual(c.d,direct)
        dest=str(self.root/"bubbles.avecomic")
        with patch.object(QFileDialog,"getSaveFileName",return_value=(dest,"")):
            self.assertTrue(c.save())
        c.new()
        with patch.object(QMessageBox,"warning") as warn:
            c.openProject(dest)
            warn.assert_not_called()
        self.assertEqual(c.d["bubbles"],direct["bubbles"])
        with patch.object(QFileDialog,"getExistingDirectory",return_value=str(self.root)),patch.object(QMessageBox,"warning") as warn:
            self.assertTrue(c.export_images("PNG"),str(warn.call_args))
        exported,=self.root.glob("*_PNG/*.png")
        self.assertEqual(QImage(str(exported)).convertToFormat(reference.format()),reference)

    def test_resize_bubble(self):
        from copy import deepcopy
        c=self.c
        c.newBubble()
        v=c.page
        for key,delta in [((1,0),QPoint(27,0)),((0,-1),QPoint(0,-17)),((-1,1),QPoint(-21,32))]:
            old=deepcopy(c.d)
            before=old['bubbles'][0]
            count=len(c.hist)
            _,_,k,o=v.frame()
            start=(o+v.bubble_handles()[key]*k).toPoint()
            QTest.mousePress(v,Qt.LeftButton,pos=start)
            QTest.mouseMove(v,start+delta)
            QTest.mouseRelease(v,Qt.LeftButton,pos=start+delta)
            b=c.d["bubbles"][0]
            for field,amount in [("w",abs(delta.x())),("h",abs(delta.y()))]:
                self.assertEqual(b[field],before[field]+round(amount/k))
                self.assertEqual(c.fields[field].value(),b[field])
            for field in ("tx","ty","text","size"):self.assertEqual(b[field],before[field])
            self.assertEqual(len(c.hist),count+1)
            c.undo()
            self.assertEqual(c.d,old)
            c.select_dialog(0)

        c.redo()
        ref=c.render_image(0)
        self.reopen_book()
        self.assertEqual(self.single_png().convertToFormat(ref.format()),ref)

    def test_dialog_stack(self):
        c=self.c
        for word in ("Prima","Seconda"):
            c.newBubble()
            c.text.setPlainText(word)
        c.backward.click()
        self.assertEqual([b["text"] for b in c.d["bubbles"]],["Seconda","Prima"])
        c.select_dialog(1)
        self.assertEqual(c.text.toPlainText(),"Seconda")
        c.forward.click()
        self.assertEqual(c.bi,1)
        c.undo()
        self.assertEqual(c.d["bubbles"][0]["text"],"Seconda")

    def test_fill_rotated(self):
        c=self.c
        c.insert(self.files)
        c.d.update(W=600,H=600)
        c.d["panels"][0]["p"]=[[0,0],[1,.3],[.8,1],[.2,.7]]
        c.current().update(angle=30,z=33,x=.3)
        c.fill_panel()
        self.assertEqual(c.current()["angle"],30)
        im=QImage(600,600,QImage.Format_ARGB32)
        painter=QPainter(im)
        try:c.page.renderPage(painter)
        finally:painter.end()
        for x,y in [(15,15),(580,190),(475,580),(130,410),(300,300)]:
            self.assertEqual(im.pixelColor(x,y),QColor(Qt.blue))
        self.assertEqual(im.pixelColor(20,560),QColor(Qt.white))
        c.undo()
        self.assertEqual(c.current()["z"],33)

    def test_image_series(self):
        from unittest.mock import Mock
        c=self.c
        c.d.update(W=480,H=360,color="#ff0000")
        c.add_page()
        c.d.update(W=360,H=480,color="#0000ff",numbered=False)
        c.add_cover()
        c.d.update(W=400,H=500,color="#00ff00")
        c.goto(1)
        for fmt,ext in (("PNG","png"),("JPEG","jpg")):
            folder=self.root/("Fumetto_"+fmt)
            folder.mkdir()
            with patch.object(QFileDialog,"getExistingDirectory",return_value=str(self.root)),patch.object(QMessageBox,"warning") as warn:
                self.assertTrue(c.export_images(fmt),str(warn.call_args))
            self.assertFalse(list(folder.iterdir()))
            files=sorted(self.root.joinpath(folder.name+" (2)").iterdir())
            self.assertEqual([f.name for f in files],[f"Fumetto_{n}.{ext}" for n in ("000_Copertina","001","002")])
            for f,page in zip(files,c.pages):
                im=QImage(str(f))
                self.assertEqual(im.size(),QSize(page["W"],page["H"]))
                for a,b in zip(im.pixelColor(10,10).getRgb(),QColor(page["color"]).getRgb()):
                    self.assertLessEqual(abs(a-b),3)
        self.assertEqual(c.active,1)
        before=set(self.root.iterdir())
        progress=Mock()
        progress.wasCanceled.side_effect=[False,True]
        self.assertIsNone(c.write_images(self.root,"PNG",progress))
        self.assertEqual(before,set(self.root.iterdir()))

    def test_complete_pdf(self):
        import subprocess,shutil
        self.load_fonts()
        c=self.c
        c.d.update(W=480,H=360,color="#ff0000")
        c.newBubble()
        c.text.setPlainText("Prova")
        c.add_page()
        c.d.update(W=360,H=480,color="#0000ff",numbered=False)
        c.add_cover()
        c.d.update(W=400,H=500,color="#00ff00")
        c.goto(2)
        doc=self.root/"book.pdf"
        with patch.object(QFileDialog,"getSaveFileName",return_value=(str(doc),"")),patch.object(QMessageBox,"warning") as warn:
            self.assertTrue(c.export_pdf(),str(warn.call_args))
        self.assertEqual(c.active,2)
        original=doc.read_bytes()
        self.assertTrue(original.startswith(b"%PDF-"))
        self.assertTrue(original.rstrip().endswith(b"%%EOF"))
        if shutil.which("pdftoppm"):
            subprocess.run(["pdftoppm","-r","144","-png",str(doc),str(self.root/"sheet")],check=True)
            files=sorted(self.root.glob("sheet-*.png"))
            self.assertEqual(len(files),3)
            for path,page in zip(files,c.pages):
                image=QImage(str(path))
                self.assertEqual(image.size(),QSize(page["W"],page["H"]))
                self.assertEqual(image.pixelColor(10,10),QColor(page["color"]))
        from unittest.mock import Mock
        progress=Mock()
        progress.wasCanceled.side_effect=[False,True]
        self.assertFalse(c.write_pdf(doc,progress))
        self.assertEqual(original,doc.read_bytes())

    def test_cover_drag(self):
        c=self.c
        c.add_page()
        c.add_cover()
        c.reorder(2)
        self.assertEqual(c.active,0)
        self.assertFalse(c.numbered.isChecked())
        t=c.timeline
        app.processEvents()
        src=t.visualItemRect(t.item(1)).center()
        dst=t.visualItemRect(t.item(2)).center()
        moved=c.pages[1]
        QTest.mousePress(t.viewport(),Qt.LeftButton,pos=src)
        QTest.mouseMove(t.viewport(),dst,20)
        QTest.mouseRelease(t.viewport(),Qt.LeftButton,pos=dst)
        self.assertIs(c.pages[2],moved)
        self.assertEqual(c.counter.text(),"2 / 2")
        self.assertEqual(t.item(1).text(),"01")
        doc=str(self.root/"cover.avecomic")
        with patch.object(QFileDialog,"getSaveFileName",return_value=(doc,"")):
            self.assertTrue(c.save())
        c.new()
        c.openProject(doc)
        self.assertEqual(c.offset(),1)
        c.goto(0)
        c.toggle_cover()
        self.assertEqual(c.counter.text(),"1 / 3")
        c.undo()
        self.assertEqual(c.counter.text(),"Cover")

    def test_page_numbers(self):
        c=self.c
        try:
            self.assertEqual(c.number_position.currentIndex(),4)
            c.number_position.setCurrentIndex(2)
            c.numbered.click()
            self.assertFalse(c.number_position.isEnabled())
            c.add_page()
            self.assertEqual(c.number_position.currentIndex(),2)
            c.number_position.setCurrentIndex(3)
            c.undo()
            self.assertEqual(c.number_position.currentIndex(),2)
            c.redo()
            self.assertTrue(c.numbered.isChecked())
            c.reorder(0)
            self.assertEqual([d["numbered"] for d in c.pages],[True,False])
            c.number_all()
            self.assertTrue(all(d["numbered"] for d in c.pages))
            c.undo()
            doc=str(self.root/"numbers.avecomic")
            with patch.object(QFileDialog,"getSaveFileName",return_value=(doc,"")):
                self.assertTrue(c.save())
            c.new()
            c.openProject(doc)
            self.assertEqual([d["number_position"] for d in c.pages],[3,2])
            self.assertEqual([d["numbered"] for d in c.pages],[True,False])
            c.goto(1)
            self.assertFalse(c.numbered.isChecked())
        finally:c.mark_clean()

    def reopen_book(self):
        dest=str(self.root/"story.avecomic")
        with patch.object(QFileDialog,"getSaveFileName",return_value=(dest,"")),patch.object(QMessageBox,"warning") as warn:
            self.assertTrue(self.c.save())
            self.c.new()
            self.c.openProject(dest)
            warn.assert_not_called()

    def single_png(self):
        with patch.object(QFileDialog,"getExistingDirectory",return_value=str(self.root)),patch.object(QMessageBox,"warning") as warn:
            self.assertTrue(self.c.export_images("PNG"),str(warn.call_args))
        path,=self.root.glob("*_PNG/*.png")
        return QImage(str(path))

    def test_layer_spill(self):
        from PySide6.QtWidgets import QInputDialog
        from PySide6.QtGui import QPainter
        c=self.c
        c.insert(self.files,True)
        c.d.update(W=600,H=800,gap=20,numbered=False)
        c.i=c.li=0
        for x,col in [(100,Qt.green),(250,Qt.yellow)]:
            im=QImage(600,400,QImage.Format_ARGB32)
            im.fill(Qt.transparent)
            painter=QPainter(im)
            painter.fillRect(x,0,200,400,QColor(col))
            painter.end()
            path=str(self.root/f"sprite{x}.png")
            im.save(path)
            c.insert([path])
            c.current()['y']=.125
        c.arrange(-1)
        c.spill.click()
        self.assertTrue(c.current()['overflow'])
        c.lock.click()
        self.assertFalse(c.spill.isEnabled())
        c.arrange(1)
        self.assertEqual(c.li,1)
        with patch.object(QInputDialog,"getItem",side_effect=lambda *a:(a[3][1],True)):
            c.duplicate_btn.click()
        self.assertEqual(c.i,1)
        c.lock.click()
        c.spill.click()
        c.flip("visible")
        ref=c.render_image(0)
        self.reopen_book()
        layer=c.d['panels'][0]['layers'][1]
        self.assertTrue(layer['locked'] and layer['overflow'])
        self.assertFalse(c.d['panels'][1]['layers'][1]['overflow'])
        out=self.single_png()
        self.assertEqual(out.convertToFormat(ref.format()),ref)
        for x,y,col in [(50,200,Qt.red),(270,200,Qt.green),(150,450,Qt.blue),(270,450,Qt.yellow),(350,400,Qt.yellow)]:
            self.assertEqual(out.pixelColor(x,y),QColor(col),(x,y))

    def test_full_sheet(self):
        c=self.c
        im=QImage(self.files[0])
        for x,y,col in [(0,0,Qt.green),(599,0,Qt.blue),(0,399,Qt.yellow),(599,399,Qt.black)]:
            im.setPixelColor(x,y,QColor(col))
        im.save(self.files[0])
        c.insert(self.files[:1])
        c.d.update(W=600,H=400,gap=0,numbered=False)
        c.newBubble()
        c.text.setPlainText("Hello")
        c.d['bubbles'][0].update(w=180,h=90,size=22)
        self.reopen_book()
        out=self.single_png()
        self.assertEqual(out.size(),im.size())
        for x in (0,599):
            for y in (0,399):self.assertEqual(out.pixelColor(x,y),im.pixelColor(x,y))
        self.assertNotEqual(out.convertToFormat(im.format()),im)
        self.assertEqual(out.convertToFormat(c.render_image(0).format()),c.render_image(0))

    def load_fonts(self):
        from PySide6.QtGui import QFontDatabase
        if app.platformName()=="offscreen" and "Segoe UI" not in QFontDatabase.families():
            for face in ("segoeui","segoeuib"):
                font=Path("C:/Windows/Fonts")/(face+".ttf")
                if font.exists():
                    key=QFontDatabase.addApplicationFont(str(font))
                    if key>=0:self.addCleanup(QFontDatabase.removeApplicationFont,key)
    def test_twelve_resume(self):
        c=self.c
        self.load_fonts()
        c.page.hidden=False
        c.newBubble()
        c.text.setPlainText("A")
        for _ in range(11):c.add_page()
        c.insert(self.files,True)
        def thumb():return c.timeline.item(0).icon().pixmap(120,120).toImage()
        old=thumb()
        self.assertFalse(old.isNull())
        c.first_btn.click()
        c.bi=0;c.sync()
        c.text.setPlainText("Revised dialogue")
        c.return_btn.click()
        self.assertNotEqual(old,thumb())
        self.reopen_book()
        self.assertEqual(c.active,11)
        self.assertEqual(c.pages[0]['bubbles'][0]['text'],"Revised dialogue")
        c.i=c.li=0;c.sync()
        c.fields['z'].setValue(120)
        self.assertEqual(c.current()['z'],120)
        self.assertEqual(len(c.d['panels']),2)

    @unittest.skipUnless(shutil.which("pdftoppm"),"Poppler required")
    def test_book_formats(self):
        import subprocess
        self.load_fonts()
        c=self.c
        for n in range(12):
            if n:c.add_page()
            if n%2:c.insert(self.files,True)
            c.d.update(W=480,H=600,color=QColor(20*n,150,90).name(),gap=20 if n%2 else 0,numbered=True)
        c.goto(0)
        c.newBubble()
        c.text.setPlainText("New")
        c.fields["size"].setValue(32)
        c.goto(11)
        refs=[c.render_image(i) for i in range(12)]
        def compare(paths):
            self.assertEqual(len(paths),12)
            for i,path in enumerate(paths):
                im=QImage(str(path))
                self.assertEqual(im.size(),refs[i].size())
                for x,y in [(4,4),(30,70),(430,550),(100,300)]:
                    a,b=im.pixelColor(x,y),refs[i].pixelColor(x,y)
                    self.assertLess(max(abs(u-v) for u,v in zip(a.getRgb(),b.getRgb())),14,(path.name,x,y))
                if not i:
                    self.assertTrue(any(im.pixelColor(x,y).lightness()<70 for x in range(200,280) for y in range(284,316)))
                self.assertNotIn(str(self.root).encode(),path.read_bytes())
        for fmt,ext in [("PNG","png"),("JPEG","jpg")]:
            with patch.object(QFileDialog,"getExistingDirectory",return_value=str(self.root)),patch.object(QMessageBox,"warning") as warn:
                self.assertTrue(c.export_images(fmt),str(warn.call_args))
            paths=sorted(self.root.glob(f"*_{fmt}/*.{ext}"))
            self.assertEqual([p.stem[-3:] for p in paths],[f"{i:03}" for i in range(1,13)])
            compare(paths)
            if fmt=="PNG":
                for path,ref in zip(paths,refs):self.assertEqual(QImage(str(path)).convertToFormat(ref.format()),ref)
        doc=self.root/"comic.pdf"
        with patch.object(QFileDialog,"getSaveFileName",return_value=(str(doc),"")),patch.object(QMessageBox,"warning") as warn:
            self.assertTrue(c.export_pdf(),str(warn.call_args))
        self.assertEqual(list(self.root.glob("*.pdf")),[doc])
        self.assertNotIn(str(self.root).encode(),doc.read_bytes())
        subprocess.run(["pdftoppm","-r","144","-png",str(doc),str(self.root/"sheet")],check=True)
        compare(sorted(self.root.glob("sheet-*.png")))

    def test_layers(self):
        c=self.c
        self.assertEqual([self.w.nav.tabs.tabText(i) for i in range(4)],["Editor","Collage","Gallery","Manga"])
        c.insert(self.files)
        c.fit()
        page=c.page
        center=page.rect().center()
        QTest.mousePress(page,Qt.LeftButton,pos=center)
        QTest.mouseMove(page,center+QPoint(40,0))
        QTest.mouseRelease(page,Qt.LeftButton,pos=center+QPoint(40,0))
        self.assertGreater(c.current()['x'],0)
        self.assertEqual(c.d['panels'][0]['layers'][0]['x'],0)
        c.undo()
        self.assertEqual(c.current()['x'],0)
        c.flip('visible')
        target=str(self.root/'t.png')
        with patch("collage.QFileDialog.getSaveFileName",return_value=(target,"")):c.export()
        im=QImage(target)
        self.assertEqual(im.size(),QSize(600,400))
        self.assertEqual(im.pixelColor(300,200),QColor(Qt.red))
        c.newBubble()
        c.text.setPlainText("Prova")
        doc=str(self.root/'t.avecollage')
        with patch("collage.QFileDialog.getSaveFileName",return_value=(doc,"")):self.w.project_action(self.w.save)
        self.assertEqual(self.w.nav.stack.currentWidget().module.read_page(doc)[0],c.d)
        c.new()
        with patch("collage.QFileDialog.getOpenFileName",return_value=(doc,"")):self.w.project_action(self.w.open_project)
        self.assertEqual(c.d['bubbles'][0]['text'],"Prova")
        self.w.nav.tabs.setCurrentIndex(0)
        self.assertFalse(self.w.canvas.state.layers)

    def test_grid(self):
        c=self.c
        c.insert(self.files,True)
        self.assertEqual(len(c.d['panels']),2)
        c.single()
        self.assertEqual(len(c.d['panels'][0]['layers']),2)
        page=c.page
        center=page.rect().center()
        c.cut.setChecked(True)
        QTest.mousePress(page,Qt.LeftButton,pos=center-QPoint(40,30))
        QTest.mouseMove(page,center+QPoint(40,30))
        QTest.mouseRelease(page,Qt.LeftButton,pos=center+QPoint(40,30))
        self.assertEqual(len(c.d['panels']),2)
        c.undo()
        self.assertEqual(len(c.d['panels']),1)
        c.redo()
        self.assertEqual(len(c.d['panels']),2)

    def test_thumbnail_grid(self):
        self.w.nav.tabs.setCurrentIndex(1)
        g=self.w.collage
        self.addCleanup(lambda:setattr(g,'clean',g.d))
        tall=QImage(100,300,QImage.Format_RGB32)
        tall.fill(Qt.green)
        path=str(self.root/'tall.png')
        tall.save(path)
        g.insert([self.files[0],path,self.files[1],path])
        g.change('W',430);g.change('H',430);g.change('gap',10)
        self.assertEqual(g.boxes,[(10,10,200,200),(220,10,200,200),(10,220,200,200),(220,220,200,200)])
        def render():
            name=str(self.root/'grid.png')
            with patch('collage.QFileDialog.getSaveFileName',return_value=(name,'')):g.export()
            return QImage(name)
        try:
            g.fit_all(False)
            im=render()
            for x,y,col in [(20,20,Qt.white),(110,110,Qt.red),(230,110,Qt.white),(320,110,Qt.green),(110,320,Qt.blue)]:
                self.assertEqual(im.pixelColor(x,y),QColor(col))
            g.fit_all(True)
            im=render()
            for x,y,col in [(20,20,Qt.red),(230,110,Qt.green),(214,110,Qt.white),(0,0,Qt.white)]:
                self.assertEqual(im.pixelColor(x,y),QColor(col))
            with patch("griglia.QInputDialog.getText",return_value=("Miniature",True)):g.save_layout()
            self.assertNotIn("panels",self.w.settings.value("collage/layouts/Miniature"))
            g.change("cols",1)
            self.assertEqual(len(g.boxes),4)
            g.use_layout(0)
            self.assertEqual(g.d["cols"],2)
            g.change("auto",True)
            self.assertEqual(g.d["H"],300)
            g.move_item(1)
            self.assertEqual(g.d["H"],1230)
            doc=str(self.root/"demo.avegrid")
            with patch("griglia.QFileDialog.getSaveFileName",return_value=(doc,"")):self.w.project_action(self.w.save)
            saved=g.d
            g.new()
            with patch("griglia.QFileDialog.getOpenFileName",return_value=(doc,"")):self.w.project_action(self.w.open_project)
            self.assertEqual(g.d,saved)
            self.assertFalse(self.c.d["panels"][0]["layers"])
        finally:g.clean=g.d

    def test_paper_borders(self):
        import json
        self.w.nav.tabs.setCurrentIndex(1)
        grid=self.w.collage
        try:
            for page in [grid,self.c]:
                page.insert(self.files,True) if page is self.c else page.insert(self.files)
                with patch("collage.QColorDialog.getColor",return_value=QColor("#224466")):page.background()
                page.thickness.setValue(8)
                page.set_border("ink","#00ff00")
                self.assertEqual(page.d["panels"][1]["layers"][0]["border"],0)
                if page is grid:
                    page.change("W",430);page.change("H",430);page.change("gap",10)
                    page.fit_all(True)
                else:
                    page.d.update(W=400,H=400,gap=20)
                    page.d['panels'][0]['p']=[[0,0],[1,0],[1,.25],[0,.75]]
                    page.d['panels'][1]['p']=[[0,.75],[1,.25],[1,1],[0,1]]
                    page.d['panels'][1]['layers'][0]['locked']=True
                path=str(self.root/'sample.png')
                with patch("collage.QFileDialog.getSaveFileName",return_value=(path,"")):page.export()
                im=QImage(path)
                self.assertEqual(im.pixelColor(1,1),QColor("#224466"))
                if page is grid:
                    self.assertEqual(im.pixelColor(12,100),QColor("#00ff00"))
                    self.assertEqual(im.pixelColor(223,100),QColor(Qt.blue))
                else:
                    self.assertEqual(im.pixelColor(200,200),QColor("#224466"))
                    self.assertEqual(im.pixelColor(200,185),QColor("#00ff00"))
                page.copy_border()
                self.assertEqual(page.d["panels"][1]["layers"][0]["border"],8 if page is grid else 0)
                doc=self.root/("test.avegrid" if page is grid else "test.avecollage")
                with patch("collage.QFileDialog.getSaveFileName",return_value=(str(doc),"")):page.save()
                page.new()
                with patch("collage.QFileDialog.getOpenFileName",return_value=(str(doc),"")):page.openProject()
                self.assertEqual(page.d["color"],"#224466")
                self.assertEqual(page.current()["ink"],"#00ff00")
                old=json.loads(doc.read_bytes())
                d=old.get("grid") or old["page"]
                if page is self.c:del d["color"]
                for f in d["panels"]:
                    for l in f["layers"]:del l["ink"],l["border"]
                doc.write_text(json.dumps(old))
                with patch("collage.QFileDialog.getOpenFileName",return_value=(str(doc),"")):page.openProject()
                self.assertEqual(page.current()["border"],0)
        finally:grid.clean=grid.d

    def test_grid_layer_panel(self):
        from testi import encode,DEFAULT
        self.w.nav.tabs.setCurrentIndex(1)
        g=self.w.collage
        g.insert(self.files)
        g.marks.add("signature",self.files[0])
        g.marks.add("text",encode(dict(DEFAULT,text="Caption")))
        with patch("elementi_pagina.copyright_default",return_value="Copyright {NAME}"):
            g.marks.copyright()
        self.assertEqual(g.tabs.currentIndex(),1)
        self.assertEqual(g.list.count(),5)
        self.assertEqual(g.list.item(0).text(),"Copyright")
        g.list.setCurrentRow(1)
        self.assertEqual(g.marks.index,1)
        self.assertTrue(g.photo_controls.isHidden())
        g.raise_btn.click()
        self.assertEqual(g.marks.items[-1]["kind"],"text")
        self.assertEqual(g.list.currentRow(),0)
        self.assertFalse(g.raise_btn.isEnabled())
        g.undo()
        self.assertEqual(g.marks.items[-1]["kind"],"copyright")
        g.redo()
        g.list.setCurrentRow(2)
        g.remove_btn.click()
        self.assertEqual(g.list.count(),4)
        self.assertEqual(len(g.d["panels"]),2)
        g.list.setCurrentRow(3)
        self.assertEqual(g.i,1)
        self.assertEqual(g.marks.index,-1)
        self.assertFalse(g.photo_controls.isHidden())
        g.raise_btn.click()
        self.assertEqual(g.current()["src"],self.files[1])
        self.assertFalse(g.raise_btn.isEnabled())
        g.clean=g.d

    def test_marks(self):
        from elementi_pagina import source,decode
        from datetime import date
        folder=self.root/"signatures"
        folder.mkdir()
        for name in ("Artist_minimal","Maker_v2"):
            im=QImage(120,60,QImage.Format_ARGB32)
            im.fill(Qt.green)
            im.save(str(folder/(name+".png")))
        self.w.settings.setValue("firme/libreria",str(folder))
        self.w.refresh_signatures()
        self.w.nav.tabs.setCurrentIndex(1)
        grid=self.w.collage
        try:
            for page in [grid,self.c]:
                self.w.nav.tabs.setCurrentIndex(1 if page is grid else 3)
                app.processEvents()
                page.insert(self.files[:1])
                m=page.marks
                m.signatures.setCurrentIndex(0)
                m.sign()
                with patch("elementi_pagina.copyright_default",return_value="© {NAME} {YEAR}"):m.copyright()
                def label():return decode(source(m.items[1],m.items))["text"]
                self.assertEqual(label(),f"© Artist {date.today().year}")
                m.signatures.setCurrentIndex(1)
                m.sign()
                self.assertEqual(m.filename("Tavola"),"Tavola_Maker.png")
                self.assertEqual(label(),f"© Maker {date.today().year}")
                page.undo()
                self.assertIn("Artist",label())
                page.redo()
                m.select(1)
                m.update(x=.5,y=.5)
                _,_,k,o=page.page.frame()
                anchor=m.handles()[-1,-1]
                start=(o+m.handles()[1,1]*k).toPoint()
                end=start+QPoint(28,14)
                scale=m.items[0]["scale"]
                QTest.mousePress(page.page,Qt.LeftButton,pos=start)
                QTest.mouseMove(page.page,end)
                self.assertGreater(m.fields["scale"].value(),scale)
                QTest.mouseRelease(page.page,Qt.LeftButton,pos=end)
                self.assertLess((m.handles()[-1,-1]-anchor).manhattanLength(),.01)
                page.undo()
                self.assertEqual(m.items[0]["scale"],scale)
                m.select(1)
                point=page.page.rect().center()
                QTest.mousePress(page.page,Qt.LeftButton,pos=point)
                QTest.mouseMove(page.page,point+QPoint(30,0))
                QTest.mouseRelease(page.page,Qt.LeftButton,pos=point+QPoint(30,0))
                self.assertGreater(m.items[0]["x"],.5)
                m.update(x=.75,y=.25)
                self.w.preset.addItem("Test",dict(name="Test",text="Ciao",size=35,rotation=12))
                m.presets.setCurrentIndex(m.presets.count()-1)
                m.preset()
                self.assertEqual(m.items[-1]["angle"],12)
                self.assertEqual(decode(m.items[-1]["path"])["text"],"Ciao")
                self.assertFalse(m.handles())
                path=str(self.root/("signed_grid.png" if page is grid else "signed.png"))
                with patch("collage.QFileDialog.getSaveFileName",return_value=(path,"")):page.export()
                image=QImage(path)
                self.assertEqual(image.pixelColor(int(.75*image.width()),image.height()//4),QColor(Qt.green))
                doc=str(self.root/("marks.avegrid" if page is grid else "marks.avecollage"))
                with patch("collage.QFileDialog.getSaveFileName",return_value=(doc,"")):self.assertTrue(page.save())
                saved=page.d
                page.new()
                with patch("collage.QFileDialog.getOpenFileName",return_value=(doc,"")):page.openProject()
                self.assertEqual(saved,page.d)
                m.select(1);m.remove()
                with self.assertRaises(ValueError):m.validate_export()
        finally:grid.clean=grid.d

    def test_free_cells(self):
        import celle_libere as free
        self.w.nav.tabs.setCurrentIndex(1)
        g=self.w.collage
        try:
            g.insert(self.files)
            g.change("mode",1)
            g.change("mode",3)
            g.change("W",600);g.change("H",600);g.change("gap",20)
            g.fit_all(True)
            for horizontal in (True,False):
                for slant in (100,-100,50,0):
                    g.slant.setValue(slant)
                    g.diagonal(horizontal)
                    self.assertTrue(all(free.valid(poly) for poly in g.d["free"]))
                    self.assertEqual(g.d["gap"],20)
                    self.assertFalse(any(free.shape(g.d,i).isEmpty() for i in range(2)))
            g.slant.setValue(100);g.diagonal(False)
            path=str(self.root/"oblique.png")
            with patch("collage.QFileDialog.getSaveFileName",return_value=(path,"")):g.export()
            im=QImage(path)
            for x,y,col in [(1,100,Qt.white),(100,100,Qt.red),(300,300,Qt.white),(500,500,Qt.blue)]:
                self.assertEqual(im.pixelColor(x,y),QColor(col))
            g.slant.setValue(25);g.diagonal(False)
            original=g.d['free'][0]
            g.turn(1)
            self.assertNotEqual(g.d['free'][0],original)
            g.turn(-1)
            for a,b in zip(original,g.d['free'][0]):
                for x,y in zip(a,b):self.assertAlmostEqual(x,y)
            g.turn(0)
            g.undo()
            app.processEvents()
            _,_,k,o=g.page.frame()
            pt=(free.points(g.d,0)[1]*k+o).toPoint()
            before=g.d["free"][0][1][0]
            QTest.mousePress(g.page,Qt.LeftButton,pos=pt)
            QTest.mouseMove(g.page,pt-QPoint(40,0))
            QTest.mouseRelease(g.page,Qt.LeftButton,pos=pt-QPoint(40,0))
            self.assertLess(g.d["free"][0][1][0],before)
            g.undo()
            self.assertEqual(g.d["free"][0][1][0],before)
            g.redo()
            doc=str(self.root/"free.avegrid")
            with patch("griglia.QFileDialog.getSaveFileName",return_value=(doc,"")):g.save()
            saved=g.d
            g.new()
            with patch("griglia.QFileDialog.getOpenFileName",return_value=(doc,"")):g.openProject()
            self.assertEqual(g.d,saved)
            with patch("griglia.QInputDialog.getText",return_value=("Obliquo",True)):g.save_layout()
            g.change("mode",0)
            g.use_layout(0)
            self.assertEqual(g.d["free"],saved["free"])
        finally:g.clean=g.d

    def test_collage_names(self):
        from pubblica_collage import suggested_name
        self.w.nav.tabs.setCurrentIndex(1)
        g=self.w.collage
        (self.root/"Collage_0000_Artist.txt").touch()
        (self.root/"Collage_0001_Frame_Artist.png").touch()
        with patch("pubblica_collage.random.choice",side_effect=lambda free:free[0]),patch.object(g.marks,"filename",side_effect=lambda base:base+"_Artist.png"):
            self.assertEqual(suggested_name(g,self.root),"Collage_0002_Artist.png")
        try:
            g.insert(self.files)
            for report in (False,True):
                with patch.object(QFileDialog,"getSaveFileName",return_value=("","")) as dialog:
                    g.export(report)
                self.assertRegex(Path(dialog.call_args.args[2]).name,r"^Collage_[0-9]{4}\.png$")
        finally:g.clean=g.d

    def test_failed_grid_load_and_history(self):
        self.w.nav.tabs.setCurrentIndex(1)
        g=self.w.collage
        bad=self.root/"invalid.png"
        bad.write_bytes(b"not an image")
        try:
            g.insert(self.files[:1])
            with patch("griglia.QMessageBox.warning") as warning:
                g.insert([self.files[1],str(bad)])
                warning.assert_called_once()
            self.assertEqual(list(g.images),self.files[:1])
            self.assertEqual(len(g.d["panels"]),1)
            g.insert(self.files[1:])
            g.undo()
            self.assertIn(self.files[1],g.images)
            g.redo()
            self.assertEqual(len(g.d["panels"]),2)
            g.undo()
            g.change("gap",20)
            self.assertNotIn(self.files[1],g.images)
            self.assertIs(g.images,g.cache.images)
        finally:g.clean=g.d

    def test_nested_notes_public_files(self):
        from test_note import sample,PUBLIC
        import json
        from pubblica_collage import publish as publish_grid
        self.w.nav.tabs.setCurrentIndex(1)
        g=self.w.collage
        try:
            for name,obj in [("settings",{"texts":{"ignore_tags":"","ignore_loras":"","footer_note":"","copyright":""}}),
                             ("params_keep",{"enabled":True,"keep":["Seed"]}),("model_links",{})]:
                (self.root/(name+".json")).write_text(json.dumps(obj),"utf8")
            path=self.files[0]
            im=QImage(path)
            im.setText("workflow",json.dumps(sample()))
            im.setText("parameters","sky\\nSteps: 30, Seed: 42")
            im.save(path)
            original=Path(path).read_bytes()
            g.insert([path])
            g.change("W",400);g.change("H",400)
            from pubblicazione import publish
            from livelli import Canvas
            canvas=Canvas()
            canvas.add([path])
            single=publish(canvas,self.root/"out",self.root)
            grid=publish_grid(g,self.root/"Grid.png",True,self.root,lambda *a:True)
            for files in (single,grid):
                self.assertEqual({f.suffix for f in files},{".png",".json",".txt"})
                for f in files:
                    self.assertNotIn(b"PRIVATE",f.read_bytes())
                    if f.suffix==".json":
                        data=json.loads(f.read_bytes())
                        self.assertEqual(data["extra"]["ordinary"],PUBLIC)
                        self.assertEqual(data["links"],[[9,2,0,3,0,"LATENT"]])
                    if f.suffix==".png":self.assertFalse(QImage(str(f)).textKeys())
            self.assertEqual(Path(path).read_bytes(),original)
        finally:g.clean=g.d

    def test_mixed_review(self):
        import json
        from pubblica_collage import publish,render
        from PySide6.QtWidgets import QDialog,QTabWidget,QPlainTextEdit,QLabel
        from PySide6.QtGui import QPixmap,QColor
        self.w.nav.tabs.setCurrentIndex(1)
        g=self.w.collage
        try:
            for name,obj in [("settings",{"texts":{"ignore_tags":"secret","ignore_loras":"","footer_note":"End","copyright":""}}),
                             ("params_keep",{"enabled":True,"keep":["Seed"]}),("model_links",{})]:
                (self.root/(name+".json")).write_text(json.dumps(obj),"utf8")
            sources=[]
            for i,(color,data) in enumerate([
                (Qt.red,{"parameters":"red sky, secret\nSteps: 30, Seed: 42, Model: abc"}),
                (Qt.green,{"workflow":json.dumps({"nodes":[{"id":1,"type":"Sampler"},{"id":2,"type":"Note","widgets_values":["PRIVATE"]}]})}),
                (Qt.yellow,{}),
                (Qt.blue,{"workflow":'{"nodes":[',"prompt":json.dumps({"9":{"class_type":"SaveImage","inputs":{}}})})]):
                im=QImage(100,100,QImage.Format_RGB32)
                im.fill(color)
                for key,value in data.items():im.setText(key,value)
                path=self.root/f"source{i}.png"
                self.assertTrue(im.save(str(path)))
                sources.append(str(path))
            originals=[Path(p).read_bytes() for p in sources]
            g.insert(sources)
            g.i=3
            g.move_item(-3)
            g.change("W",430);g.change("H",430);g.change("gap",10)
            g.fit_all(True)
            target=self.root/"Mixed.png"
            expected=render(g)
            docs={}
            def review(dlg):
                tabs=dlg.findChild(QTabWidget)
                for n in range(tabs.count()):
                    docs[tabs.tabText(n)]=tabs.widget(n).toPlainText()
                alerts=[w.toPlainText() for w in dlg.findChildren(QPlainTextEdit) if not tabs.isAncestorOf(w)]
                self.assertEqual(len(alerts),1)
                self.assertEqual([line.split()[0] for line in alerts[0].splitlines()],["#1","#4"])
                pix=next(w.pixmap() for w in dlg.findChildren(QLabel) if not w.pixmap().isNull())
                self.assertEqual(pix.toImage(),QPixmap.fromImage(expected.scaled(380,310,Qt.KeepAspectRatio,Qt.SmoothTransformation)).toImage())
                return 1
            with patch.object(QDialog,"exec",review):
                saved=publish(g,target,True,self.root)
            self.assertEqual(list(docs),["Mixed.txt","Mixed_1.json","Mixed_3.json"])
            self.assertEqual({p.name for p in saved},set(docs)|{"Mixed.png"})
            for name,body in docs.items():
                self.assertEqual(body,(self.root/name).read_text("utf8"))
                for private in ("secret","PRIVATE"):self.assertNotIn(private,body)
            blocks=docs["Mixed.txt"].split("\n\n#")
            self.assertEqual(len(blocks),4)
            for block,token in zip(blocks,["Mixed_1.json","Seed: 42","Mixed_3.json","No metadata found."]):
                self.assertIn(token,block)
            self.assertIn("red sky",blocks[1])
            self.assertEqual(json.loads(docs["Mixed_1.json"])["9"]["class_type"],"SaveImage")
            self.assertEqual(json.loads(docs["Mixed_3.json"])["nodes"][0]["type"],"Sampler")
            image=QImage(str(target))
            self.assertEqual(image.convertToFormat(expected.format()),expected)
            for (x,y,w,h),color in zip(g.boxes,[Qt.blue,Qt.red,Qt.green,Qt.yellow]):
                self.assertEqual(image.pixelColor(x+w//2,y+h//2),QColor(color))
            self.assertFalse(image.textKeys())
            self.assertEqual(originals,[Path(p).read_bytes() for p in sources])
        finally:g.clean=g.d

    def test_publication_frame(self):
        import json
        from pubblica_collage import publish,frame_data,decorate,render
        from PySide6.QtGui import QPainter
        self.w.settings.setValue("cornici/frames",str(self.root))
        frame=QImage(500,400,QImage.Format_ARGB32)
        frame.fill(Qt.transparent)
        p=QPainter(frame)
        p.fillRect(10,10,480,380,Qt.black)
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.fillRect(50,50,400,300,Qt.transparent)
        p.end()
        path=str(self.root/"Border.png")
        frame.save(path)
        self.w.nav.tabs.setCurrentIndex(1)
        g=self.w.collage
        try:
            for name,obj in [("settings",{"texts":{"ignore_tags":"secret","ignore_loras":"","footer_note":"Author {NAME}","copyright":""}}),
                             ("params_keep",{"enabled":True,"keep":["Seed"]}),("model_links",{})]:
                (self.root/(name+".json")).write_text(json.dumps(obj),"utf8")
            im=QImage(self.files[0])
            im.setText("parameters","sky, secret\nNegative prompt: blur\nSteps: 30, Seed: 42, Model: abc")
            im.save(self.files[0])
            im=QImage(self.files[1])
            im.setText("workflow",json.dumps({"nodes":[{"id":1,"type":"Note","widgets_values":["PRIVATE"]},{"id":2,"type":"Sampler"}]}))
            im.save(self.files[1])
            g.insert(self.files)
            g.change("mode",1);g.change("W",600);g.change("H",600);g.change("gap",0)
            g.fit_all(True)
            g.choose_frame(g.frames.findData(path))
            self.assertEqual(frame_data(g.cache,path)[1],QRectF(50,50,400,300))
            self.assertEqual(decorate(g,render(g)).pixelColor(60,200),QColor(Qt.white))
            g.change("fill",True)
            self.assertEqual(decorate(g,render(g)).pixelColor(60,200),QColor(Qt.red))
            doc=str(self.root/"framed.avegrid")
            with patch("griglia.QFileDialog.getSaveFileName",return_value=(doc,"")):g.save()
            g.new()
            with patch("griglia.QFileDialog.getOpenFileName",return_value=(doc,"")):g.openProject()
            self.assertEqual(g.d["frame"],path)
            target=self.root/"Demo.png"
            self.assertFalse(publish(g,target,True,self.root,lambda *a:False))
            self.assertFalse(target.exists())
            saved=publish(g,target,True,self.root,lambda *a:True)
            self.assertEqual({p.name for p in saved},{"Demo.png","Demo_Border.png","Demo.txt","Demo_2.json"})
            txt=target.with_suffix(".txt").read_text("utf8")
            self.assertIn("Seed: 42",txt)
            self.assertIn("Demo_2.json",txt)
            self.w.session_params=dict(enabled=True,keep=["Steps"])
            publish(g,self.root/"Temporary.png",True,self.root,lambda *a:True)
            temp_txt=(self.root/"Temporary.txt").read_text("utf8")
            self.assertIn("Steps: 30",temp_txt)
            self.assertNotIn("Seed: 42",temp_txt)
            self.w.session_params=None
            from galleria import scan,Event
            entries,_=scan({"Immagini":self.root},Event(),{"frames":self.root,"shapes":self.root})
            self.assertEqual({a.name for e in entries if e[0]==target for a in e[4]},{"Demo.txt","Demo_2.json"})
            self.assertEqual(txt.count("Author"),1)
            self.assertNotIn("secret",txt)
            self.assertNotIn("PRIVATE",(self.root/"Demo_2.json").read_text())
            self.assertEqual(QImage(str(self.root/"Demo_Border.png")).size(),frame.size())
            self.assertEqual(QImage(str(target)).size(),QSize(600,600))
            settings=self.root/"settings.json"
            data=json.loads(settings.read_text("utf8"))
            data["jpeg_frames"]=True
            settings.write_text(json.dumps(data),"utf8")
            self.assertEqual(publish(g,target,False,self.root),[self.root/"Demo_Border.jpg"])
            self.assertEqual(QImage(str(self.root/"Demo_Border.jpg")).size(),frame.size())
            entries,_=scan({"Immagini":self.root},Event(),{"frames":self.root,"shapes":self.root})
            self.assertTrue(any(e[0].name=="Demo_Border.jpg" and e[5] for e in entries))
            g.change("fill",False)
            with self.assertRaises(FileExistsError):publish(g,target,False,self.root)
        finally:g.clean=g.d

    def test_mirror(self):
        from pubblicazione import render
        image=QImage(400,400,QImage.Format_RGB32)
        image.fill(Qt.red)
        from PySide6.QtGui import QPainter
        p=QPainter(image)
        p.fillRect(200,0,200,200,Qt.blue)
        p.fillRect(0,200,200,200,Qt.green)
        p.fillRect(200,200,200,200,Qt.yellow)
        p.end()
        src=str(self.root/"quarters.png")
        image.save(src)
        w=self.w
        w.nav.tabs.setCurrentIndex(0)
        w.import_paths([src])
        w.mirror.buttons["flip_x"].click()
        self.assertEqual(render(w.canvas).pixelColor(50,50),QColor(Qt.blue))
        w.mirror.buttons["flip_y"].click()
        self.assertEqual(render(Canvas.restore(w.canvas.data())).pixelColor(50,50),QColor(Qt.yellow))
        w.canvas.undo()
        self.assertEqual(render(w.canvas).pixelColor(50,50),QColor(Qt.blue))
        w.clean=w.canvas.data()
        w.nav.tabs.setCurrentIndex(1)
        grid=w.collage
        try:
            for page,index in [(grid,1),(self.c,3)]:
                w.nav.tabs.setCurrentIndex(index)
                page.insert([src])
                if page is grid:
                    page.change("mode",1);page.change("gap",0);page.change("W",400);page.change("H",400)
                else:page.fit()
                page.mirror.buttons["flip_y"].click()
                def color():
                    from pubblica_collage import render
                    return render(page).pixelColor(50,50)
                self.assertEqual(color(),QColor(Qt.green))
                page.mirror.buttons["flip_x"].click()
                self.assertEqual(color(),QColor(Qt.yellow))
                page.undo()
                self.assertEqual(color(),QColor(Qt.green))
                page.redo()
                path=str(self.root/("mirror.avegrid" if index==1 else "mirror.avecollage"))
                with patch.object(QFileDialog,"getSaveFileName",return_value=(path,"")):page.save()
                page.new()
                with patch.object(QFileDialog,"getOpenFileName",return_value=(path,"")):page.openProject()
                self.assertEqual(color(),QColor(Qt.yellow))
                self.assertTrue(page.mirror.buttons["flip_x"].isChecked())
                if index==4:
                    page.flip("locked")
                    self.assertFalse(page.mirror.isEnabled())
            self.assertEqual(QImage(src).pixelColor(50,50),QColor(Qt.red))
        finally:
            w.clean=w.canvas.data()
            grid.clean=grid.d

    def test_book(self):
        c=self.c
        try:
            c.insert(self.files,True)
            c.newBubble()
            c.text.setPlainText("Prima")
            c.add_page(True)
            self.assertEqual(len(c.pages),2)
            self.assertIsNot(c.d['panels'][0],c.pages[0]['panels'][0])
            c.d['panels'][0]['layers'][0]['x']=.25
            self.assertEqual(c.pages[0]['panels'][0]['layers'][0]['x'],0)
            for i in range(10):c.add_page()
            self.assertEqual(c.timeline.count(),12)
            c.newBubble()
            c.text.setPlainText("Ultima")
            c.first_btn.click()
            self.assertEqual(c.active,0)
            c.bi=0;c.sync()
            c.text.setPlainText("Prima corretta")
            c.return_btn.click()
            self.assertEqual(c.active,11)
            self.assertEqual(c.d['bubbles'][0]['text'],"Ultima")
            self.assertEqual(c.pages[0]['bubbles'][0]['text'],"Prima corretta")
            c.reorder(1)
            self.assertEqual(c.active,1)
            self.assertEqual(c.pages[1]['bubbles'][0]['text'],"Ultima")
            with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):c.delete_page()
            self.assertEqual(len(c.pages),11)
            c.undo()
            self.assertEqual(c.d["bubbles"][0]["text"],"Ultima")
            c.redo();c.undo()
            self.assertEqual(len(c.pages),12)
            self.assertFalse(c.timeline.item(1).icon().isNull())
            c.hide_page()
            self.assertTrue(all(c.timeline.item(i).icon().isNull() for i in range(12)))
            c.hide_page()
            doc=str(self.root/"demo.avecomic")
            with patch.object(QFileDialog,"getSaveFileName",return_value=(doc,"")):self.w.project_action(self.w.save)
            before=c.pages
            c.new()
            self.assertEqual(len(c.pages),1)
            with patch.object(QFileDialog,"getOpenFileName",return_value=(doc,"")):self.w.project_action(self.w.open_project)
            self.assertEqual(c.pages,before)
            self.assertEqual(c.active,1)
            self.assertEqual(c.timeline.currentRow(),1)
            self.assertTrue(c.ok())
            c.goto(0)
            c.bi=0;c.sync()
            c.text.setPlainText("Editing")
            c.goto(2)
            c.undo()
            self.assertEqual(c.active,0)
            self.assertEqual(c.d["bubbles"][0]["text"],"Prima corretta")
            c.redo()
            self.assertEqual(c.d["bubbles"][0]["text"],"Editing")
        finally:c.reset(self.w.nav.stack.currentWidget().module.fresh(),Canvas())

    def test_single_import(self):
        c=self.c
        try:
            c.insert(self.files)
            legacy=self.root/"old.avecollage"
            with patch.object(QFileDialog,"getSaveFileName",return_value=(str(legacy),"")):self.assertTrue(c.save())
            before=legacy.read_bytes()
            c.new()
            with patch.object(QFileDialog,"getOpenFileName",return_value=(str(legacy),"")):c.openProject()
            c.add_page()
            with patch.object(QFileDialog,"getSaveFileName",return_value=(str(self.root/"new.avecomic"),"")):self.assertTrue(c.save())
            self.assertEqual(legacy.read_bytes(),before)
            bad=self.root/"bad.avecomic"
            bad.write_text('{"format":"ave.comic","version":1,"active":4,"pages":[]}')
            with patch.object(QMessageBox,"warning") as warn,patch.object(QFileDialog,"getOpenFileName",return_value=(str(bad),"")):
                c.openProject()
                warn.assert_called_once()
            self.assertEqual(len(c.pages),2)
        finally:c.reset(self.w.nav.stack.currentWidget().module.fresh(),Canvas())
