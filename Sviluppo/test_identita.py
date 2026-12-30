import tempfile,unittest
from datetime import date
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from livelli import Canvas
from identita import read_seed,stamp_info
from pubblicazione import plan

app=QApplication.instance() or QApplication([])
class Identity(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.paths=[]
        for name in ("Original","One","Two"):
            im=QImage(800,600,QImage.Format_ARGB32)
            im.fill(0xffffffff)
            if name=="Original":im.setText("parameters","Seed: 77, prompt\nSteps: 30, Variation seed: 56, Seed: 1234, Size: 800x600")
            path=str(Path(tmp.name)/(name+".png"))
            self.assertTrue(im.save(path))
            self.paths.append(path)
        self.c=Canvas()
        self.c.add(self.paths[:1])

    def test_seed(self):
        self.assertEqual(read_seed(self.paths[0]),"1234")
        self.assertEqual(read_seed(self.paths[1]),"")
        self.c.insert_stamp("seed","1234")
        self.assertEqual(plan(self.c)[2],"Original")
        self.c.add(self.paths[1:2])
        from dataclasses import replace
        self.c.state=replace(self.c.state,index=0)
        self.c.arrange("delete")
        self.assertFalse(any(stamp_info(l) for l in self.c.state.layers))

    def test_manual(self):
        c=self.c
        c.sign(self.paths[1])
        c.overlay("frame",self.paths[2])
        with self.assertRaises(ValueError):c.insert_stamp("manual","../abc")
        c.insert_stamp("manual","A-12")
        self.assertEqual(plan(c)[2:],("Original_A-12_One","Original_Two_A-12_One"))
        c.edit(visible=False)
        self.assertEqual(plan(c)[2],"Original_One")

    def test_dynamic(self):
        c=self.c
        c.insert_stamp("copyright","{NAME} {YEAR} {DATE}")
        with self.assertRaises(ValueError):plan(c)
        c.sign(self.paths[1])
        c.sign(self.paths[2],True)
        def label(obj):
            return next(stamp_info(l)["text"] for l in obj.state.layers if stamp_info(l))
        self.assertEqual(label(Canvas.restore(c.data())),"Two "+date.today().strftime("%Y %d/%m/%Y"))
        c.undo()
        self.assertTrue(label(c).startswith("One "))
        c.redo()
        c.edit(opacity=0)
        with self.assertRaises(ValueError):plan(c)
