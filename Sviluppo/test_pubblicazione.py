from PySide6.QtCore import QSettings
import tempfile,unittest,struct
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QColor
from editor import Editor
from livelli import Canvas
from pubblicazione import *
from anteprima_export import CheckExport

app=QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)
class Publication(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.output=self.root/"out"
        for name,obj in [
            ("settings",{"texts":{"ignore_tags":"secret","ignore_loras":"hidden","footer_note":"Author {NAME}","copyright":""}}),
            ("params_keep",{"enabled":True,"keep":["Steps","Seed"]}),("model_links",{})]:
            (self.root/(name+".json")).write_text(json.dumps(obj),"utf8")
        for name,w,h,col in [("Base.v1",400,300,"red"),("Firma",40,20,"blue"),("Bordo",160,120,"transparent"),("Stella",30,30,"green")]:
            im=QImage(w,h,QImage.Format_ARGB32)
            im.fill(QColor(col))
            im.setText("parameters","sky, secret\nNegative prompt: blur\nSteps: 30, Seed: 42, Model: abc")
            if name=="Bordo":
                for x in range(w):im.setPixelColor(x,0,QColor("black"))
            self.assertTrue(im.save(str(self.root/(name+".png"))))
        self.base=self.root/"Base.v1.png"
        self.c=Canvas()
        self.c.add([str(self.base)])
        self.c.sign(str(self.root/"Firma.png"))
    def frame(self):
        self.c.overlay("frame",str(self.root/"Bordo.png"))
    def run_export(self):
        return publish(self.c,self.output,self.root)
    def test_texture_variants(self):
        from galleria import is_crop
        for pattern,color in (("Oro_chiaro","yellow"),("Argento","gray")):
            texture=self.root/("Bordo_"+pattern+".png")
            im=QImage(160,120,QImage.Format.Format_ARGB32)
            im.fill(QColor(color))
            self.assertTrue(im.save(str(texture)))
            self.c.overlay("frame",str(self.root/"Bordo.png"),mask=str(self.root/"Firma.png"),texture=str(texture))
            crop=self.output/("Base.v1_Bordo_"+pattern+"_Firma.png")
            files=self.run_export()
            self.assertTrue(is_crop(crop.stem,{"bordo",texture.stem.casefold()},{"base.v1_firma"},set()))
            if pattern=="Oro_chiaro":
                self.assertIn(crop,files)
                initial={p:p.read_bytes() for p in files}
            else:
                self.assertEqual(files,[crop])
                self.assertEqual(initial,{p:p.read_bytes() for p in initial})
        with self.assertRaises(AlreadySaved):self.run_export()
        self.frame()
        self.assertEqual(plan(self.c)[3],"Base.v1_Bordo_Firma")
    def test_signature_variant(self):
        from identita import stamp_info
        variant=self.root/"Artist_minimal_v2.png"
        variant.write_bytes((self.root/"Firma.png").read_bytes())
        self.c.insert_stamp("copyright","© {NAME}")
        self.c.sign(str(variant),True)
        self.frame()
        self.c.insert_stamp("manual","A_12")
        self.c=Canvas.restore(self.c.data())
        self.assertIn(str(variant),[l.path for l in self.c.state.layers])
        self.assertEqual(stamp_info(self.c.state.layers[2])["text"],"© Artist")
        files=self.run_export()
        self.assertEqual([p.name for p in files],["Base.v1_A_12_Artist.txt",
            "Base.v1_Bordo_A_12_Artist.png","Base.v1_A_12_Artist.png"])
        self.assertIn("Author Artist",files[0].read_text("utf8"))
        self.assertNotIn("minimal",files[0].read_text("utf8"))

    def test_stamp_export(self):
        from identita import read_seed
        self.frame()
        self.c.insert_stamp("seed",read_seed(str(self.base)))
        self.c.insert_stamp("copyright","© {NAME} {YEAR}")
        files=self.run_export()
        self.assertEqual([p.name for p in files],["Base.v1_Firma.txt","Base.v1_Bordo_Firma.png","Base.v1_Firma.png"])
        self.assertIn("Seed: 42",files[0].read_text("utf8"))
        for f in files[1:]:
            self.assertFalse(QImage(str(f)).textKeys())
        main=QImage(str(files[-1]))
        for y0 in (0,240):
            self.assertTrue(any(main.pixelColor(x,y)!=QColor("red")
                                for y in range(y0,y0+60) for x in range(300)))

    def test_profile_export(self):
        from profilo_pubblicazione import PublicationProfile
        dlg=PublicationProfile(folder=self.root)
        self.assertEqual(dlg.keep.toPlainText(),"Steps\nSeed")
        dlg.keep.setPlainText("Seed")
        dlg.fields["ignore_tags"].setPlainText("sky")
        dlg.fields["footer_note"].setPlainText("Test {NAME}")
        dlg.fields["copyright"].setPlainText("© {NAME}")
        dlg.store()
        reopened=PublicationProfile(folder=self.root)
        self.assertEqual(reopened.fields["copyright"].toPlainText(),"© {NAME}")
        self.assertEqual(reopened.keep.toPlainText(),"Seed")
        txt=self.run_export()[0].read_text("utf8")
        self.assertIn("Seed: 42",txt)
        self.assertNotIn("Steps:",txt)
        self.assertNotIn("sky",txt)
        self.assertIn("Test Firma",txt)

    def test_import_parameter_names(self):
        from profilo_pubblicazione import ParameterPicker,PublicationProfile
        from PySide6.QtCore import QEventLoop,QTimer,Qt
        im=QImage(str(self.base))
        im.setText("parameters",'sky\nNegative prompt: blur\nSteps: 30, Seed: 42, Extension score: 0.3, ADetailer prompt: "private, red: blue", extension SCORE: 0.4, Extra tags: {"x":1,"y":2}, Refiner: test')
        im.save(str(self.base))
        original=self.base.read_bytes()
        dlg=PublicationProfile(folder=self.root)
        dlg.keep.setPlainText("steps\nSeed\nADetailer*")
        def select(picker):
            loop=QEventLoop()
            picker.process.finished.connect(loop.quit)
            QTimer.singleShot(5000,loop.quit)
            loop.exec()
            self.assertEqual(picker.selected(),["Extension score","Extra tags","Refiner"],picker.status.text())
            picker.all.click()
            self.assertFalse(picker.add.isEnabled())
            picker.items.item(0).setCheckState(Qt.Checked)
            return True
        with patch.object(ParameterPicker,"exec",select):dlg.import_parameters(self.base)
        self.assertEqual(dlg.keep.toPlainText(),"steps\nSeed\nADetailer*\nExtension score")
        self.assertNotIn("Extension score",(self.root/"settings.json").read_text())
        self.assertTrue(dlg.temporary.isChecked())
        dlg.permanent.setChecked(True)
        dlg.store()
        self.assertNotIn("0.3",(self.root/"settings.json").read_text())
        self.assertIn("Extension score: 0.3",self.run_export()[0].read_text("utf8"))
        self.assertEqual(original,self.base.read_bytes())

    def test_picker_exif_and_empty(self):
        from profilo_pubblicazione import ParameterPicker
        from PySide6.QtCore import QEventLoop,QTimer
        subprocess.run([str(PYTHON),"-I","-B","-c",r"""
from PIL import Image
im=Image.new("RGB",(32,32))
ex=Image.Exif()
ex[34665]={37510:b'UNICODE\0'+"日本\nSteps: 20, Forge option: 8".encode("utf-16-be")}
im.save("ex.jpeg",exif=ex.tobytes())
im.save("ex.webp",exif=ex.tobytes())
im.save("empty.png")
"""],cwd=self.root,check=True)
        for file,keep,expected in [("ex.jpeg",["Steps"],["Forge option"]),("ex.webp",["S?eps"],["Forge option"]),
                                   ("empty.png",[],[]),("ex.jpeg",["*"],[]),("missing.png",[],[])]:
            picker=ParameterPicker(None,self.root/file,keep)
            loop=QEventLoop()
            picker.process.finished.connect(loop.quit)
            QTimer.singleShot(5000,loop.quit)
            loop.exec()
            self.assertEqual(picker.selected(),expected,picker.status.text())
            self.assertEqual(picker.add.isEnabled(),bool(expected))
            picker.reject()

    def test_session_parameters(self):
        from profilo_pubblicazione import PublicationProfile
        from PySide6.QtWidgets import QWidget
        host=QWidget()
        original={p:p.read_bytes() for p in self.root.glob("*.json")}
        dlg=PublicationProfile(host,self.root)
        dlg.keep.setPlainText("Seed")
        dlg.temporary.setChecked(True)
        with patch("profilo_pubblicazione.write_file") as write:
            dlg.store()
            write.assert_not_called()
        self.assertEqual(host.session_params,dict(enabled=True,keep=["Seed"]))
        txt=publish(self.c,self.output,self.root,parameters=host.session_params)[0].read_text("utf8")
        self.assertNotIn("Steps:",txt)
        self.assertIn("Seed: 42",txt)
        reopened=PublicationProfile(host,self.root)
        self.assertTrue(reopened.temporary.isChecked())
        self.assertEqual(reopened.keep.toPlainText(),"Seed")
        reopened.keep.clear()
        reopened.reject()
        self.assertEqual(host.session_params["keep"],["Seed"])
        self.assertEqual({p:p.read_bytes() for p in self.root.glob("*.json")},original)
        new_window=QWidget()
        default=PublicationProfile(new_window,self.root)
        self.assertEqual(default.keep.toPlainText(),"Steps\nSeed")
        self.assertTrue(default.permanent.isChecked())
        dlg=PublicationProfile(host,self.root)
        dlg.fields["footer_note"].setPlainText("New footer")
        dlg.store()
        saved=json.loads((self.root/"settings.json").read_bytes())
        self.assertNotIn("publication_params",saved)
        self.assertEqual(saved["texts"]["footer_note"],"New footer")
        dlg=PublicationProfile(host,self.root)
        dlg.restore_parameters()
        dlg.store()
        self.assertIsNone(host.session_params)
        self.assertEqual(dlg.keep.toPlainText(),"Steps\nSeed")

    def test_session_promote(self):
        from profilo_pubblicazione import PublicationProfile
        from PySide6.QtWidgets import QWidget
        host=QWidget()
        host.session_params=dict(enabled=False,keep=["Refiner"])
        dlg=PublicationProfile(host,self.root)
        dlg.permanent.setChecked(True)
        dlg.store()
        self.assertIsNone(host.session_params)
        default=PublicationProfile(folder=self.root)
        self.assertEqual(default.keep.toPlainText(),"Refiner")
        self.assertFalse(default.enabled_filter.isChecked())

    def test_profile_links(self):
        from profilo_pubblicazione import PublicationProfile,QMessageBox
        path=self.root/"model_links.json"
        path.write_text(json.dumps({"other":"https://example.org/other"}))
        dlg=PublicationProfile(folder=self.root)
        dlg.change_link(-1,"abc*","https://example.org/old")
        dlg.change_link(1,"abc*","https://example.org/custom")
        with self.assertRaises(ValueError):dlg.change_link(-1,"ABC*.ckpt","https://example.org/test")
        with self.assertRaises(ValueError):dlg.change_link(-1,"bad","file:///local")
        dlg.search.setText("other")
        self.assertTrue(dlg.table.isRowHidden(1))
        dlg.table.selectRow(0)
        with patch.object(QMessageBox,"question",return_value=QMessageBox.Yes):dlg.remove_link()
        self.assertEqual(len(dlg.links),1)
        self.assertEqual(json.loads(path.read_text()),{"other":"https://example.org/other"})
        dlg.store()
        im=QImage(str(self.base))
        im.setText("parameters","sky\nSteps: 30, Seed: 42, Model: abc_v2, Model hash: aa1234, Refiner: extra [bb5678]")
        self.assertTrue(im.save(str(self.base)))
        for custom,civitai in ((True,True),(False,True),(True,False),(False,False)):
            dlg=PublicationProfile(folder=self.root)
            self.assertEqual(dlg.table.rowCount(),1)
            dlg.flags["custom_links"].setChecked(custom)
            dlg.flags["civitai_links"].setChecked(civitai)
            dlg.store()
            self.output=self.root/f"out_{custom}_{civitai}"
            txt=self.run_export()[0].read_text("utf8")
            self.assertEqual("https://example.org/custom" in txt,custom,txt)
            self.assertEqual("query=bb5678" in txt,civitai,txt)
            self.assertNotIn("query=aa1234",txt)

    def test_link_conflict(self):
        from profilo_pubblicazione import PublicationProfile
        dlg=PublicationProfile(folder=self.root)
        dlg.change_link(-1,"abc","https://example.org")
        path=self.root/"model_links.json"
        path.write_text("[]")
        with self.assertRaises(ValueError):dlg.store()
        self.assertEqual(path.read_text(),"[]")

    def test_profile_conflict(self):
        from profilo_pubblicazione import PublicationProfile
        path=self.root/"settings.json"
        previous=path.read_bytes()
        dlg=PublicationProfile(folder=self.root)
        dlg.fields["copyright"].clear()
        dlg.reject()
        self.assertEqual(path.read_bytes(),previous)
        path.write_bytes(previous+b" ")
        with self.assertRaises(ValueError):dlg.store()
        self.assertEqual(path.read_bytes(),previous+b" ")

    def test_files(self):
        self.frame()
        self.c.overlay("rating",str(self.root/"Stella.png"))
        before=self.base.read_bytes()
        files=self.run_export()
        self.assertEqual([p.name for p in files],["Base.v1_Firma.txt","Base.v1_Bordo_Firma.png","Base.v1_Firma.png"])
        txt=files[0].read_text("utf8")
        for expected in ["Positive Prompt:\nsky","Negative Prompt:\nblur","Parameters:\nSteps: 30, Seed: 42","Models:","Author Firma"]:
            self.assertIn(expected,txt)
        self.assertNotIn("secret",txt)
        for f in files[1:]:
            b=f.read_bytes()[8:]
            while b:
                size,kind=struct.unpack(">I4s",b[:8])
                self.assertIn(kind,[b"IHDR",b"IDAT",b"IEND"])
                b=b[12+size:]
        crop=QImage(str(files[1]))
        self.assertEqual(crop.width(),160)
        self.assertEqual(crop.pixelColor(80,60),QColor("green"))
        self.assertEqual(crop.pixelColor(0,0),QColor("black"))
        main=QImage(str(files[2]))
        self.assertEqual(main.pixelColor(200,150),QColor("red"))
        self.assertEqual(main.pixelColor(120,90),QColor("red"))
        self.assertEqual(main.pixelColor(370,280),QColor("blue"))
        self.assertEqual(self.base.read_bytes(),before)
        with self.assertRaises(FileExistsError):self.run_export()
    def test_targets(self):
        self.frame()
        for role in ["rating","extra","text"]:
            self.c.overlay(role,"text:Titolo" if role=="text" else str(self.root/"Stella.png"))
            self.assertEqual(target(self.c,self.c.state.layers[-1]),"frame")
            self.c.edit(x=0,y=0)
            self.assertEqual(target(self.c,self.c.state.layers[-1]),"main")
            self.c.edit(target="frame")
            self.assertEqual(target(self.c,self.c.state.layers[-1]),"frame")
        restored=Canvas.restore(self.c.data())
        self.assertEqual(restored.data(),self.c.data())
        self.c.edit(target="main")
        self.assertEqual(target(self.c,self.c.state.layers[-1]),"main")
    def test_no_prompt(self):
        p=self.root/"empty.png"
        im=QImage(80,80,QImage.Format_RGB32)
        im.fill(0);im.save(str(p))
        c=Canvas();c.add([str(p)])
        def cancel(names,text,found):
            self.assertFalse(found)
            self.assertEqual(text,"No metadata found.")
            return None
        self.assertEqual(publish(c,self.output,self.root,cancel),[])
        self.assertFalse(self.output.exists())
    def test_graph_preview(self):
        from PySide6.QtWidgets import QWidget,QTabWidget
        note={"id":1,"type":"Markdown Note","widgets_values":["PRIVATE"]}
        graph={"nodes":[note,{"id":2,"type":"Sampler","inputs":[{"link":8}],
                              "outputs":[{"links":[9,10]}]},
                        {"id":3,"type":"SaveImage","inputs":[{"link":10}]}],
               "links":[[8,1,0,2,0,"TEXT"],[9,2,0,1,0,"TEXT"],[10,2,0,3,0,"IMAGE"]],
               "groups":[{"title":"# Group"}],"extra":{"nested":json.dumps({"nodes":[note]})}}
        api={"1":{"class_type":"Note","inputs":{"text":"PRIVATE"}},
             "2":{"class_type":"Sampler","inputs":{"text":"**sky**","note":["1",0],"model":["3",0]}},
             "3":{"class_type":"Model","inputs":{}}}
        for kind in ("graph","api"):
            im=QImage(str(self.base)) if kind=="graph" else QImage(100,100,QImage.Format_RGB32)
            if kind=="graph":im.setText("workflow",json.dumps(graph))
            else:im.fill(0)
            im.setText("prompt",json.dumps(api))
            path=self.root/(kind+".png")
            self.assertTrue(im.save(str(path)))
            c=Canvas()
            c.add([str(path)])
            parent=QWidget()
            parent.canvas=c
            seen=[]
            def check(names,text,found,workflow):
                self.assertEqual(workflow[0],kind)
                dlg=CheckExport(parent,self.output,names,text,found,workflow)
                tabs=dlg.findChild(QTabWidget)
                self.assertEqual(tabs.currentIndex(),0 if kind=="graph" else 1)
                seen.append(tabs.widget(1).toPlainText())
                return self.output
            files=publish(c,self.output,self.root,check)
            raw=files[1].read_text("utf8")
            self.assertEqual(seen,[raw])
            for f in files:self.assertNotIn(b"PRIVATE",f.read_bytes())
            result=json.loads(raw)
            if kind=="graph":
                self.assertEqual(result["groups"],graph["groups"])
                self.assertEqual(result["links"],graph["links"][2:])
                self.assertIsNone(result["nodes"][0]["inputs"][0]["link"])
                self.assertEqual(result["nodes"][0]["outputs"][0]["links"],[10])
            else:
                self.assertIn("Prompt API",files[0].read_text("utf8"))
                self.assertEqual(result["2"]["inputs"],{"text":"**sky**","model":["3",0]})

    def test_publication_forge_and_mixed_png(self):
        subprocess.run([str(PYTHON),"-I","-B","-c",r"""
from PIL import Image,PngImagePlugin
im=Image.new("RGB",(400,300))
raw="caff\u00e8 \u65e5\u672c, secret, <lora:hidden:1>, <lora:visible:1>\nNegative prompt: blur\nSteps: 25, Seed: 3420919451, Model: abc" + ', Hashes: {"lora:hidden":"1111","lora:visible":"2222"}'
ex=Image.Exif()
ex[34665]={37510:b'UNICODE\0'+raw.encode("utf-16-be")}
im.save("forge.jpeg",exif=ex.tobytes())
m=PngImagePlugin.PngInfo()
m.add_text("parameters",raw)
m.add_text("workflow",'{"nodes":[{"id":1,"type":"MarkdownNote","widgets_values":["PRIVATE"]},{"id":2,"type":"CLIPTextEncode","widgets_values":["sky, secret, <lora:hidden:1>, <lora:visible:1>"]}],"links":[]}')
im.save("mixed.png",pnginfo=m)
"""],cwd=self.root,check=True)
        for name in ("forge.jpeg","mixed.png"):
            with self.subTest(name=name):
                src=self.root/name
                before=src.read_bytes()
                canvas=Canvas()
                canvas.add([str(src)])
                canvas.sign(str(self.root/"Firma.png"))
                files=publish(canvas,self.output,self.root)
                self.assertEqual(src.read_bytes(),before)
                self.assertEqual([p.suffix for p in files],[".txt",".json",".png"] if name=="mixed.png" else [".txt",".png"])
                self.assertEqual({p.stem for p in files},{src.stem+"_Firma"})
                report=files[0].read_text("utf8")
                sections=["Positive Prompt:","caff\u00e8 \u65e5\u672c","Negative Prompt:","blur","Parameters:","Steps: 25, Seed: 3420919451","Models:","Author Firma"]
                positions=[report.index(s) for s in sections]
                self.assertEqual(positions,sorted(positions))
                self.assertNotIn("secret",report)
                self.assertNotIn("hidden",report)
                self.assertIn("visible",report)
                if name=="mixed.png":
                    graph=json.loads(files[1].read_bytes())
                    self.assertEqual([n["type"] for n in graph["nodes"]],["CLIPTextEncode"])
                    for token in ("PRIVATE","secret","hidden"):self.assertNotIn(token,str(graph))
                    self.assertIn("visible",str(graph))
                data=files[-1].read_bytes()[8:]
                while data:
                    size,kind=struct.unpack(">I4s",data[:8])
                    self.assertIn(kind,[b"IHDR",b"IDAT",b"IEND"])
                    data=data[12+size:]

    def test_broken_metadata_review(self):
        subprocess.run([str(PYTHON),"-I","-B","-c",r"""
from PIL import Image,PngImagePlugin
im=Image.new("RGB",(100,100))
ex=Image.Exif()
ex[34665]={37510:b'UNICODE\0\x01'}
im.save("bad.jpeg",exif=ex.tobytes())
m=PngImagePlugin.PngInfo()
m.add_text("workflow",'{"nodes":[')
m.add_text("parameters","sky\nSteps: 25, Seed: 42")
im.save("partial.png",pnginfo=m)
m.add_text("prompt",'{"1":{"class_type":"Sampler","inputs":{}}}')
im.save("fallback.png",pnginfo=m)
m=PngImagePlugin.PngInfo()
m.add_text("prompt",'{"1":{"class_type":')
im.save("api.png",pnginfo=m)
"""],cwd=self.root,check=True)
        from PySide6.QtWidgets import QWidget,QLabel
        for name,issue,word in [("bad.jpeg","exif","EXIF"),("partial.png","workflow","ComfyUI"),
                                ("fallback.png","workflow","ComfyUI"),("api.png","api","API")]:
            with self.subTest(name=name):
                parent=QWidget()
                parent.canvas=Canvas()
                parent.canvas.add([str(self.root/name)])
                def review(names,text,found,workflow=None,issues=()):
                    self.assertEqual(issues,[issue])
                    dlg=CheckExport(parent,self.output,names,text,found,workflow,issues)
                    self.assertTrue(any(word in label.text() for label in dlg.findChildren(QLabel)))
                    if issue=="workflow":
                        self.assertIn("Seed: 42",text)
                        if name=="fallback.png":self.assertEqual(workflow[0],"api")
                        else:self.assertIsNone(workflow)
                        return self.output
                    self.assertFalse(found)
                    return None
                files=publish(parent.canvas,self.output,self.root,review)
                self.assertEqual(len(files),{"partial.png":2,"fallback.png":3}.get(name,0))
        self.assertTrue(self.run_export())

    def test_output_denied_and_existing_txt(self):
        self.output.mkdir()
        with patch("pubblicazione.shutil.copyfile",side_effect=PermissionError("read only")):
            with self.assertRaises(PermissionError):self.run_export()
        self.assertEqual(list(self.output.iterdir()),[])
        report=self.output/"Base.v1_Firma.txt"
        report.write_text("custom report","utf8")
        with self.assertRaises(FileExistsError):self.run_export()
        self.assertEqual(list(self.output.iterdir()),[report])
        self.assertEqual(report.read_text("utf8"),"custom report")

    def test_metadata(self):
        subprocess.run([str(PYTHON),"-I","-B","-c",r"""
from PIL import Image,PngImagePlugin
im=Image.new("RGB",(100,100))
ex=Image.Exif()
ex[34665]={37510:b'UNICODE\0'+'caffè 日本\nSteps: 22, Seed: 57'.encode("utf-16-be")}
im.save("ex.jpeg",exif=ex.tobytes())
m=PngImagePlugin.PngInfo()
m.add_text("workflow",'{"nodes":[{"id":1,"type":"MarkdownNote","widgets_values":["PRIVATE"]},{"id":2,"type":"Sampler"}],"links":[]}')
im.save("workflow.png",pnginfo=m)
"""],cwd=self.root,check=True)
        for name in ["ex.jpeg","workflow.png"]:
            c=Canvas();c.add([str(self.root/name)])
            files=publish(c,self.output,self.root)
            if name=="ex.jpeg":
                self.assertIn("caffè 日本",files[0].read_text("utf8"))
            else:
                self.assertNotIn("PRIVATE",files[1].read_text("utf8"))
                self.assertIn("Sampler",files[1].read_text("utf8"))
    def test_rollback(self):
        self.frame()
        self.c.edit(x=-20)
        with self.assertRaises(ValueError):self.run_export()
        self.assertFalse(any(self.output.iterdir()))
        self.c.undo()
        original=os.rename
        def fail(src,dst):
            if str(dst).endswith(".png"):raise OSError("test")
            original(src,dst)
        with patch("pubblicazione.os.rename",side_effect=fail):
            with self.assertRaises(OSError):self.run_export()
        self.assertFalse(any(self.output.iterdir()))
    def test_dialog(self):
        self.frame()
        w=Editor(QSettings(str(self.root/"prefs.ini"),QSettings.IniFormat))
        w.canvas=self.c
        w.sync()
        d=CheckExport(w,self.output,["base.txt","frame.png","base.png"],"test",True)
        d.grab();d.reject()
        w.clean=self.c.data();w.close()


    def test_native_size_and_signature(self):
        self.c.position_signature(anchor=(1,1))
        self.frame()
        self.c.edit(scale=50)
        self.assertEqual(render(self.c).pixelColor(200,150),QColor("blue"))
        crop=render(self.c,True)
        self.assertEqual((crop.width(),crop.height()),(160,120))
        self.assertEqual(crop.pixelColor(80,60),QColor("red"))
        self.c.overlay("extra",str(self.root/"Stella.png"))
        self.assertEqual(render(self.c,True).pixelColor(80,60),QColor("green"))
        self.assertEqual(render(self.c).pixelColor(200,150),QColor("blue"))
        self.c.edit(target="main")
        self.assertEqual(render(self.c).pixelColor(200,150),QColor("green"))
        self.assertEqual(render(self.c,True).pixelColor(80,60),QColor("red"))

    def test_text_to_crop(self):
        self.frame()
        before=render(self.c,True)
        full=render(self.c)
        self.c.overlay("text","text:Test")
        self.assertNotEqual(before,render(self.c,True))
        self.assertEqual(full,render(self.c))
        self.c.edit(x=0,y=0,scale=10)
        self.c.edit(target="main")
        self.assertEqual(before,render(self.c,True))
        self.assertNotEqual(full,render(self.c))

    def test_alternate_frame_only(self):
        self.frame()
        self.c.edit(scale=30)
        initial={p:p.read_bytes() for p in self.run_export()}
        other=self.root/"Variante.png"
        other.write_bytes((self.root/"Bordo.png").read_bytes())
        self.c.overlay("frame",str(other))
        def choice(*args):return self.output,True
        files=publish(self.c,self.output,self.root,choice)
        self.assertEqual(files,[self.output/"Base.v1_Variante_Firma.png"])
        for path,original in initial.items():
            self.assertEqual(path.read_bytes(),original)
        with self.assertRaises(FileExistsError):publish(self.c,self.output,self.root,choice)

    def test_png_compression(self):
        from profilo_pubblicazione import PublicationProfile
        image=QImage(640,480,QImage.Format_ARGB32)
        image.fill(QColor(15,77,200,125))
        image.setPixelColor(2,2,QColor(11,10,9,0))
        image.setText("parameters","PRIVATE")
        paths=[self.root/"standard.png",self.root/"optimized.png"]
        for flag,path in enumerate(paths):
            dlg=PublicationProfile(folder=self.root)
            dlg.flags["optimize_png"].setChecked(bool(flag))
            dlg.store()
            self.assertEqual(optimize_png(self.root),bool(flag))
            png_pixels(image,path,optimize_png(self.root))
            decoded=QImage(str(path))
            self.assertEqual(decoded.convertToFormat(image.format()),image)
            self.assertEqual(decoded.textKeys(),[])
            self.assertNotIn(b"PRIVATE",path.read_bytes())
        self.assertNotEqual(paths[0].read_bytes(),paths[1].read_bytes())

    def test_new_frame_after_png_switch(self):
        from profilo_pubblicazione import PublicationProfile
        for first in (False,True):
            self.output=self.root/str(first)
            dlg=PublicationProfile(folder=self.root)
            dlg.flags["optimize_png"].setChecked(first)
            dlg.store()
            files=self.run_export()
            original={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in files}
            dlg.flags["optimize_png"].setChecked(not first)
            dlg.store()
            self.frame()
            self.assertEqual(self.run_export(),[self.output/"Base.v1_Bordo_Firma.png"])
            for p,pair in original.items():
                self.assertEqual((p.read_bytes(),p.stat().st_mtime_ns),pair)
            self.c.undo()

    def test_jpeg_frame(self):
        from profilo_pubblicazione import PublicationProfile
        from PySide6.QtWidgets import QWidget,QLabel,QPushButton
        dlg=PublicationProfile(folder=self.root)
        self.assertFalse(dlg.flags["jpeg_frames"].isChecked())
        dlg.flags["jpeg_frames"].setChecked(True)
        dlg.store()
        self.assertTrue(PublicationProfile(folder=self.root).flags["jpeg_frames"].isChecked())
        self.frame()
        parent=QWidget()
        parent.canvas=self.c
        def confirm(names,text,found):
            dlg=CheckExport(parent,self.output,names,text,found)
            labels=[w.text() for w in dlg.findChildren(QLabel) if w.text().endswith((".png",".jpg"))]
            self.assertEqual(labels,["Base.v1_Firma.png","Base.v1_Bordo_Firma.jpg"])
            self.assertTrue(any(b.text()==L("Export frame only") for b in dlg.findChildren(QPushButton)))
            return self.output,True
        saved=publish(self.c,self.output,self.root,confirm)
        self.assertEqual(saved,[self.output/"Base.v1_Bordo_Firma.jpg"])
        jpg=saved[0].read_bytes()
        self.assertTrue(jpg.startswith(b"\xff\xd8"))
        self.assertNotIn(b"parameters",jpg)
        self.assertNotIn(b"Exif",jpg)
        self.assertEqual(QImage(str(saved[0])).size(),QImage(str(self.root/"Bordo.png")).size())
        self.assertEqual([p.suffix for p in self.run_export()],[".txt",".png"])
        self.assertEqual(saved[0].read_bytes(),jpg)
        mask=self.root/"mask.png"
        im=QImage(160,120,QImage.Format_RGB32)
        im.fill(Qt.white)
        im.save(str(mask))
        self.c.overlay("frame",str(self.root/"Bordo.png"),mask=str(mask))
        self.assertEqual(self.run_export(),[self.output/"Base.v1_Bordo_Firma.png"])
        self.assertEqual(QImage(str(self.output/"Base.v1_Bordo_Firma.png")).pixelColor(80,60).alpha(),0)
        self.assertEqual(jpeg_background(render(self.c,True)).pixelColor(80,60),QColor("white"))

    def test_auto_variant(self):
        self.frame()
        settings=self.root/"settings.json"
        data=json.loads(settings.read_text("utf8"))
        data["texts"]["footer_note"]="Author {NAME} / {DATE} / {HOURS} / {YEAR}"
        settings.write_text(json.dumps(data),"utf8")
        files=self.run_export()
        report=files[0]
        body=report.read_text("utf8").split("\n\n---\n")[0]
        report.write_text(body+"\n\n---\nAuthor Firma / 01/01/2001 / 12:00 / 2001","utf8")
        before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in files}
        other=self.root/"Altra.png"
        other.write_bytes((self.root/"Bordo.png").read_bytes())
        self.c.overlay("frame",str(other))
        saved=publish(self.c,self.output,self.root,lambda *args:(self.output,False))
        self.assertEqual(saved,[self.output/"Base.v1_Altra_Firma.png"])
        for p,original in before.items():
            self.assertEqual((p.read_bytes(),p.stat().st_mtime_ns),original)
        with self.assertRaises(AlreadySaved):self.run_export()

    def test_reopened_gallery_image_missing_only(self):
        self.frame()
        files=self.run_export()
        files[0].write_text("Personal prompt","utf8")
        before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in files}
        reopened=Canvas()
        reopened.add([str(files[-1])])
        other=self.root/"Second.png"
        other.write_bytes((self.root/"Bordo.png").read_bytes())
        reopened.overlay("frame",str(other))
        def export():
            return publish(reopened,self.root,self.root,confirm=lambda *a:(self.output,False),skip_existing=True)
        self.assertEqual(export(),[self.output/"Base.v1_Firma_Second.png"])
        for p,original in before.items():
            self.assertEqual((p.read_bytes(),p.stat().st_mtime_ns),original)
        with self.assertRaises(AlreadySaved):export()
        files[0].unlink()
        self.assertEqual(export(),[files[0]])

    def test_real_conflict_blocks_variant(self):
        files=self.run_export()
        files[0].write_text("personale","utf8")
        self.frame()
        with self.assertRaises(FileExistsError):self.run_export()
        self.assertEqual(files[0].read_text("utf8"),"personale")
        self.assertFalse((self.output/"Base.v1_Bordo_Firma.png").exists())

    def test_conflict_main(self):
        files=self.run_export()
        main=files[-1].read_bytes()
        self.c.edit(opacity=24)
        self.frame()
        with self.assertRaises(FileExistsError):self.run_export()
        self.assertEqual(files[-1].read_bytes(),main)
        self.assertFalse((self.output/"Base.v1_Bordo_Firma.png").exists())
