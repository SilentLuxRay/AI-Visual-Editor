import unittest,tempfile,json
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import QSettings
from percorsi import encode_path,decode_path,migrate,canvas_paths
from cartelle import locations,frame_dirs
from tag_locali import Archive

class Portable(unittest.TestCase):
    def test_move(self):
        with tempfile.TemporaryDirectory() as t:
            old=Path(t)/"Editor A"
            new=Path(t)/"Editor B"
            old.mkdir()
            external=Path(t)/"other"
            ini=QSettings(str(Path(t)/"test.ini"),QSettings.IniFormat)
            photo=old/"Output"/"Immagini"/"test.png"
            frame=old/"resources"/"custom"/"Test.png"
            db=Path(t)/"tags.json"
            db.write_text(json.dumps({str(photo):[["test"],[]]}))
            with patch("percorsi.APP",old),patch("percorsi.OUTPUT",old/"Output"):
                ini.setValue("cornici/frames",str(frame.parent))
                ini.setValue("output/root",str(old/"Output"))
                ini.setValue("firme/libreria",str(external))
                migrate(ini)
                Archive(db).migrate()
                data=canvas_paths(dict(source=str(photo),layers=[dict(path=str(frame)),dict(role="text",path="text:hello")]),encode_path)
                self.assertNotIn(str(old),str(data))
                self.assertEqual(ini.value("cornici/frames"),"APP:resources/custom")
            with patch("percorsi.APP",new),patch("percorsi.OUTPUT",new/"Output"):
                self.assertEqual(locations(ini)["Immagini"],new/"Output"/"Immagini")
                self.assertEqual(frame_dirs(ini)["frames"],new/"resources"/"custom")
                self.assertEqual(decode_path(ini.value("firme/libreria")),str(external))
                restored=canvas_paths(data,decode_path)
                self.assertEqual(restored["layers"][0]["path"],str(new/frame.relative_to(old)))
                self.assertEqual(Archive(db).get(restored["source"]),[["test"],[]])
    def test_reject_escape(self):
        for path in ["APP:../private","OUTPUT:/absolute","APP:C:/test"]:
            with self.assertRaises(ValueError):decode_path(path)
