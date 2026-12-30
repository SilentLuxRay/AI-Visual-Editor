import json, tempfile, unittest, runpy, subprocess
from pathlib import Path
from PySide6.QtWidgets import QApplication,QWidget,QTabWidget
from PySide6.QtGui import QImage
from test_media import media,ROOT
from pubblicazione import publish
from anteprima_export import CheckExport
from livelli import Canvas
from galleria import scan,Event

app=QApplication.instance() or QApplication([])
TEXT="# sky  **stars**\n- [blue](example)  _light_"
TITLE="## Group **A**"

def graph(index):
    return {"nodes":[{"id":index,"type":"CLIPTextEncode","widgets_values":[TEXT]},
                     {"id":5,"type":"MarkdownNote","widgets_values":["PRIVATE"]}],
            "groups":[{"title":TITLE}],"links":[]}

def api(i):
    return {str(i):{"class_type":"CLIPTextEncode","inputs":{"text":TEXT}}}

MULTI={"workflow":[graph(1),graph(1),graph(2)],"prompt":api(1)}
API={"prompt":[api(1),api(2),api(1)]}
EMPTY={"prompt":"# A plain text prompt"}

class Multiple(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.out=self.root/"out"
        for name,obj in [("settings",{"texts":{"ignore_tags":"secret","ignore_loras":"","copyright":"","footer_note":""}}),
                         ("params_keep",{"keep":["Seed"],"enabled":True}),("model_links",[])]:
            (self.root/(name+".json")).write_text(json.dumps(obj),"utf8")

    def check_docs(self,paths,kind):
        self.assertEqual(len(paths),2 if kind else 0)
        for i,path in enumerate(paths,1):
            data=json.loads(path.read_bytes())
            self.assertNotIn("PRIVATE",str(data))
            if kind=="workflow":
                self.assertEqual(data["nodes"],graph(i)["nodes"][:1])
                self.assertEqual(data["groups"][0]["title"],TITLE)
            else:self.assertEqual(data,api(i))

    def test_images(self):
        for name,meta,kind in [("a",MULTI,"workflow"),("b",API,"api"),("c",EMPTY,None)]:
            im=QImage(100,100,QImage.Format_RGB32)
            im.fill(0)
            for k,v in meta.items():im.setText(k,json.dumps(v))
            src=self.root/(name+".png")
            self.assertTrue(im.save(str(src)))
            parent=QWidget()
            parent.canvas=Canvas()
            parent.canvas.add([str(src)])
            def review(names,text,found,workflow=None):
                dialog=CheckExport(parent,self.out,names,text,found,workflow)
                tabs=dialog.findChild(QTabWidget)
                if kind:
                    self.assertEqual(tabs.count(),3)
                    for i,f in enumerate(workflow[1:],1):
                        self.assertEqual(tabs.tabText(i),f.name)
                        self.assertIn(f.name,text)
                        self.assertEqual(tabs.widget(i).toPlainText(),f.read_text("utf8"))
                else:self.assertIsNone(tabs)
                return self.out
            saved=publish(parent.canvas,self.out,self.root,review)
            docs=[p for p in saved if p.suffix==".json"]
            self.check_docs(docs,kind)
            if kind:self.assertEqual([p.name for p in docs],[name+".json",f"{name}_{kind}_2.json"])
            entries,_=scan({"Immagini":self.out},Event(),{"frames":self.root,"shapes":self.root})
            self.assertEqual({f for e in entries if e[0]==saved[-1] for f in e[4]},set(saved[:-1]))

    def test_json(self):
        process=runpy.run_path(str(ROOT/"pulizia.py"))["process"]
        for meta,kind in [(MULTI,"workflow"),(API,"api"),(EMPTY,None)]:
            src=self.root/"source.json"
            src.write_text(json.dumps(meta),"utf8")
            original=src.read_bytes()
            folder,_,_=process(src,self.out)
            self.assertEqual(src.read_bytes(),original)
            docs=sorted([*folder.glob("workflow*.json"),*folder.glob("api*.json")])
            self.check_docs(docs,kind)

    def test_video_and_model(self):
        for meta,kind in [(MULTI,"workflow"),(API,"api"),(EMPTY,None)]:
            model=self.root/"demo.gltf"
            model.write_text(json.dumps({"asset":{"version":"2.0"},"extras":meta}),"utf8")
            video=self.root/"demo.mp4"
            subprocess.run([str(ROOT/"tools"/"ffmpeg.exe"),"-v","error","-f","lavfi","-i",
                "color=black:s=64x64:d=0.2","-c:v","mpeg4","-metadata","comment="+json.dumps(meta),
                "-y",str(video)],check=True,timeout=10)
            for src in (model,video):
                original=src.read_bytes()
                result=media["export"](src,self.out)
                self.assertEqual(src.read_bytes(),original)
                self.check_docs(sorted(Path(result["folder"]).glob("*.json")),kind)

    def test_two_wrapped_documents(self):
        raw="prefix "+json.dumps(graph(1))+" then "+json.dumps(graph(2))
        kind,docs=media["extract"]({"comment":raw})
        self.assertEqual(kind,"workflow")
        self.assertEqual([d["nodes"][0]["id"] for d in docs],[1,2])

    def test_collage(self):
        from pubblica_collage import publish as grid_export
        from editor import Editor
        from PySide6.QtCore import QSettings
        from unittest.mock import patch
        with patch("editor.BASE",self.root):
            w=Editor(QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat))
            w.nav.tabs.setCurrentIndex(1)
            g=w.collage
            try:
                sources=[]
                for i,meta in enumerate((MULTI,API)):
                    im=QImage(100,100,QImage.Format_RGB32)
                    im.fill(0)
                    for k,v in meta.items():im.setText(k,json.dumps(v))
                    src=self.root/f"{i}.png"
                    self.assertTrue(im.save(str(src)))
                    sources.append(str(src))
                g.insert(sources)
                g.change("W",400);g.change("H",400)
                self.out.mkdir()
                target=self.out/"Demo.png"
                def review(grid,images,paths):
                    self.assertEqual([p.name for p in paths],["Demo.txt","Demo_1.json","Demo_1_workflow_2.json",
                        "Demo_2.json","Demo_2_api_2.json"])
                    self.check_docs(paths[1:3],"workflow")
                    self.check_docs(paths[3:],"api")
                    return True
                saved=grid_export(g,target,True,self.root,review)
                entries,_=scan({"Immagini":self.out},Event(),{"frames":self.root,"shapes":self.root})
                self.assertEqual(set(entries[0][4]),set(saved)-{target})
            finally:
                g.clean=g.d
                w.close()
