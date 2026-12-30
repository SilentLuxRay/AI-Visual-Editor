import tempfile,unittest
from tag_locali import *
app=QApplication.instance() or QApplication([])
class Tags(unittest.TestCase):
    def test_gallery_sources(self):
        from PIL import Image,PngImagePlugin
        from threading import Event
        from galleria import scan
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            raw="Blue sky, (sun:1.2), <lora:ignore:1>\nNegative prompt: blur, rain\nSteps: 30, Seed: 44"
            info=PngImagePlugin.PngInfo()
            info.add_text("parameters",raw)
            photo=root/"image.png"
            Image.new("RGB",(24,24)).save(photo,pnginfo=info)
            original=photo.read_bytes()
            entries,_=scan({"Immagini":root},Event(),dict.fromkeys(["frames","masks","shapes"],root/"assets"))
            def suggestions():
                dlg=TagDialog(None,Archive(root/"tags.json"),entries[0],entries)
                self.assertEqual(dlg.chosen(),[])
                return dlg.findChild(QTabWidget).widget(1).values
            self.assertEqual(suggestions(),["blue_sky","sun"])
            txt=photo.with_suffix(".txt")
            txt.write_text(raw,"utf8")
            self.assertEqual(suggestions(),["blue_sky","sun"])
            txt.write_text("\ufeff  Positive prompt : edited, cloud\nNegative prompt: no\nSteps: 40","utf8")
            self.assertEqual(suggestions(),["edited","cloud"])
            txt.write_text("#1\nPositive Prompt:\nsnow, tree\nNegative Prompt:\nblur\nParameters:\nSteps: 20\n\n#2\nPositive Prompt:\nlake, tree\nNegative Prompt:\nfog\n---\nprivate footer","utf8")
            self.assertEqual(suggestions(),["snow","tree","lake"])
            txt.write_text("Positive Prompt:\n\nNegative Prompt:\nfog","utf8")
            self.assertEqual(suggestions(),[])
            self.assertEqual(original,photo.read_bytes())

    def test_exif_suggestions(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            image=Image.new("RGB",(24,24))
            for ext in (".jpg",".webp"):
                path=Path(tmp)/("image"+ext)
                exif=Image.Exif()
                exif[34665]={37510:b"UNICODE\0"+"sun, sea\nNegative prompt: blur\nSteps: 12".encode("utf-16-be")}
                image.save(path,exif=exif)
                self.assertEqual(image_prompt_tags(path),["sun","sea"])
            self.assertEqual(positive_tags("private footer, text"),[])

    def test_copy(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/"test.png"
            txt=path.with_suffix(".txt")
            txt.write_text("Positive Prompt:\nblue sky, lake\nNegative Prompt:\nblur")
            self.assertEqual(prompt_tags(txt),["blue_sky","lake"])
            db=Archive(Path(t)/"local.json")
            e=(path,None,None,None,[txt])
            dlg=TagDialog(None,db,e,[e])
            tabs=dlg.findChild(QTabWidget)
            self.assertEqual(tabs.count(),2)
            self.assertEqual(tabs.currentIndex(),1)
            self.assertEqual(tabs.currentWidget().values,["blue_sky","lake"])
            self.assertEqual(dlg.chosen(),[])
            dlg.pub.setPlainText("blue sky, Blue_sky, lake, private tag")
            dlg.private.setText("Private_Tag")
            dlg.toggle("lake")
            dlg.toggle("sunflowers")
            from unittest.mock import patch
            with patch("tag_locali.QApplication") as qt:
                dlg.copy()
                qt.clipboard.return_value.setText.assert_called_once_with("blue_sky, sunflowers")
            dlg.save()
            self.assertEqual(Archive(db.path).get(path),[["blue_sky","sunflowers"],["private_tag"]])
            cloud=TagDialog(None,db,None,[e])
            cloud.filter_tag("private_tag")
            self.assertEqual(cloud.selected,"private_tag")

    def test_equivalent_spellings(self):
        private="Studio privato, caf\u00e9, #proof tag"
        text="Studio__Privato, studio _ privato; #STUDIO PRIVATO\nCafe\u0301, proof_tag, lake, Lake, lake view, lake__view"
        self.assertEqual(public("(Studio privato:1.2), ##proof tag",private),[])
        self.assertEqual(public(text,private),["lake","lake_view"])
        self.assertEqual(public("lake view, lake","lake"),["lake_view"])
        self.assertEqual(tags("Blue Sky\uff0cblue_sky\u3001sea\uff1bgreen"),["blue_sky","sea","green"])
        self.assertEqual(tags("C#, #Blue Sky, moon\u200blight"),["c#","blue_sky","moonlight"])

    def test_private_suggestions_and_clipboard(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            file=root/"image.png"
            file.write_bytes(b"synthetic")
            txt=file.with_suffix(".txt")
            txt.write_text("Positive Prompt:\n(studio privato:1.2), sun, cloud, <lora:model:1>\nNegative Prompt:\nmoon","utf8")
            original=txt.read_bytes()
            db=Archive(root/"profile"/"tag_locali.json")
            other=root/"other.png"
            db.save(other,"Studio privato, Cloud","")
            entry=(file,None,None,None,[txt])
            dlg=TagDialog(None,db,entry,[entry,(other,)])
            prompt=dlg.findChild(QTabWidget).widget(1)
            self.assertEqual(prompt.values,["studio_privato","sun","cloud"])
            dlg.pub.setPlainText("Studio__Privato, Cloud; cloud, sun")
            dlg.private.setText("#Studio privato, SUN")
            self.assertEqual(prompt.values,["cloud"])
            self.assertEqual(dlg.local.values,["cloud"])
            dlg.toggle("studio privato")
            dlg.toggle("studio privato")
            self.assertEqual(dlg.chosen(),["cloud"])
            with patch("tag_locali.QApplication") as qt:
                dlg.findChild(QPushButton,"primary").click()
                qt.clipboard.return_value.setText.assert_called_once_with("cloud")
                qt.reset_mock()
                dlg.private.setText("studio privato, sun, cloud")
                dlg.copy()
                qt.clipboard.assert_not_called()
            self.assertEqual(db.get(file),[[],[]])
            dlg.save()
            fresh=Archive(db.path)
            self.assertEqual(fresh.get(file),[[],["studio_privato","sun","cloud"]])
            self.assertEqual(fresh.get(other),[["studio_privato","cloud"],[]])
            self.assertEqual(file.read_bytes(),b"synthetic")
            self.assertEqual(txt.read_bytes(),original)
            search=TagDialog(None,fresh,None,[entry,(other,)])
            search.findChild(QLineEdit).setText("#STUDIO   privato")
            self.assertEqual(search.findChild(Cloud).values,["studio_privato"])

    def test_legacy_conflict_read_only(self):
        with tempfile.TemporaryDirectory() as t:
            file=Path(t)/"image.png"
            archive=Path(t)/"tags.json"
            raw=json.dumps({str(file):[["red__fox","sun","Sun"],["Red fox"]]}).encode()
            archive.write_bytes(raw)
            db=Archive(archive)
            self.assertEqual(db.get(file),[["sun"],["red_fox"]])
            self.assertEqual(archive.read_bytes(),raw)
