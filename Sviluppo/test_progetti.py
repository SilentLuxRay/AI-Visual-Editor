import tempfile,unittest,shutil,json,base64
from pathlib import Path
from unittest.mock import patch
from avvio import Studio,QApplication
from finestra_progetto import Projects
from motore import BASE,Catalog
from progetti import Project

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)

class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.folder=self.root/"plugins"/"generazione"
        shutil.copytree(BASE/"fixtures"/"generazione",self.folder)
        self.cat=Catalog(self.root)
        self.r=self.cat.items[0]
        self.cat.toggle(self.r)
        self.file=self.root/"file.aveproject"
        self.page=self.root/"tavola.json"
        self.page.write_text(json.dumps(dict(W=1200,H=1600,panels=[dict(src="missing.png",x=.51)],bubbles=[],gap=18)),"utf8")
        self.p=Project()
        self.p.add_page(self.page)
        self.p.attach(self.r,"日本 • è")
        self.p.save(self.file)
    def test_roundtrip(self):
        self.cat.toggle(self.r)
        a=Project.open(self.file)
        self.assertEqual(list(a.status(self.cat)),[("generazione","disattivato")])
        self.folder.rename(self.root/"backup")
        a.data["title"]="Seconda stesura"
        a.save(self.file)
        b=Project.open(self.file)
        self.assertEqual(list(b.status(Catalog(self.root))),[("generazione","assente")])
        self.assertEqual(b.data["plugins"],self.p.data["plugins"])
        self.assertEqual(base64.b64decode(b.data["pages"][0]["source"]),self.page.read_bytes())
        (self.root/"backup").rename(self.folder)
        self.cat.toggle(self.r)
        self.assertEqual(list(b.status(self.cat)),[("generazione","attivo")])
    def test_future_payload(self):
        self.p.data["plugins"]["org.example.third"]={"version":"9.1.0","payload":'{"n":0.1234567890123456789}',"extra":[1,"test"]}
        self.p.save(self.file)
        self.assertEqual(Project.open(self.file).data,self.p.data)
    def test_no_overwrite(self):
        b=Project.open(self.file)
        b.data["title"]="B"
        b.save(self.file)
        with self.assertRaises(ValueError):self.p.save(self.file)
        self.assertEqual(Project.open(self.file).data["title"],"B")
        with self.assertRaises(ValueError):Project().save(self.file)
    def test_failure(self):
        before=self.file.read_bytes()
        with patch("progetti.QSaveFile") as fake:
            fake.return_value.write.side_effect=lambda b:len(b)
            fake.return_value.commit.return_value=False
            with self.assertRaises(OSError):self.p.save(self.file)
        self.assertEqual(before,self.file.read_bytes())
    def test_bad_input(self):
        for source in [b'{',b'{"version":1,"version":2}',b'{"format":"ave.project","version":2}',b'{"n":NaN}']:
            self.file.write_bytes(source)
            with self.assertRaises(ValueError):Project.open(self.file)
        with self.assertRaises(ValueError):self.p.attach(self.r,"overwrite")
    def test_extract(self):
        target=self.root/"nuova.json"
        Project.open(self.file).extract_page(0,target)
        self.assertEqual(self.page.read_bytes(),target.read_bytes())
        with self.assertRaises(ValueError):self.p.extract_page(0,target)

    def test_ui(self):
        ui=Studio(self.root)
        ui.result(True,"Esempio")
        d=Projects(ui)
        d.attach()
        d.title.setText("Test")
        copy=self.root/"secondo.aveproject"
        with patch("finestra_progetto.QFileDialog.getSaveFileName",return_value=(str(copy),"")):
            self.assertTrue(d.save())
        self.cat.toggle(self.r)
        ui.reload()
        with patch("finestra_progetto.QFileDialog.getOpenFileName",return_value=(str(copy),"")):
            d.open_file()
        self.assertIn("Disabled",d.items.item(0).text())
        self.assertEqual(d.title.text(),"Test")
        d.reject()
        ui.close()


