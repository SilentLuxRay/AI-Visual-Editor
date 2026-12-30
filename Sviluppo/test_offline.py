"""T12. Two independent processes with isolated preferences and synthetic output."""
import json,os,subprocess,sys,tempfile,unittest
from pathlib import Path

def session(root,first):
    attempts=[]
    def offline(event,args):
        if event in ("socket.connect","socket.getaddrinfo","socket.gethostbyname","socket.sendto"):
            attempts.append(event)
            raise OSError("Offline test")
    sys.addaudithook(offline)
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication,QWidget
    from PySide6.QtGui import QImage
    from PySide6.QtCore import QSettings
    from galleria import Gallery,POOL,roots
    from tag_locali import TagDialog
    from test_media import media,ROOT
    from verifica_pacchetto import CLEAN
    from pubblicazione import publish
    from livelli import Canvas

    app=QApplication([])
    parent=QWidget()
    parent.surface=SimpleNamespace(concealed=True)
    parent.settings=QSettings(str(root/"prefs.ini"),QSettings.IniFormat)
    output=root/"Output"
    if first:
        parent.settings.setValue("output/root",str(output))
        parent.settings.sync()
    paths=roots(parent.settings)
    colors={"Immagini":0xff009944,"Video":0xffdd3399,"Modelli 3D":0xff2244cc}
    assert paths=={k:output/k for k in colors}
    def picture(target,kind,graph=None):
        image=QImage(160,120,QImage.Format_RGB32)
        image.fill(colors[kind])
        if graph:image.setText("workflow",json.dumps(graph))
        assert image.save(str(target))

    if first:
        profile=root/"profilo"
        profile.mkdir()
        for name,obj in CLEAN.items():(profile/name).write_text(json.dumps(obj),"utf8")
        for i,kind in enumerate(paths,1):
            graph={"nodes":[{"id":i,"type":"Sampler"}],"links":[]}
            if kind=="Immagini":
                src=root/"item.png"
                picture(src,kind,graph)
                canvas=Canvas()
                canvas.add([str(src)])
                publish(canvas,paths[kind],profile)
                continue
            if kind=="Video":
                src=root/"item.mp4"
                subprocess.run([str(ROOT/"tools"/"ffmpeg.exe"),"-nostdin","-v","error","-f","lavfi",
                    "-i","color=black:s=64x64:d=0.2","-c:v","mpeg4","-metadata",
                    "comment="+json.dumps(graph),str(src)],check=True,timeout=10)
            else:
                src=root/"item.gltf"
                src.write_text(json.dumps({"asset":{"version":"2.0"},"extras":{"workflow":graph}}),"utf8")
            folder=Path(media["export"](src,output)["folder"])
            picture(folder/("item.preview.png" if kind=="Video" else "item_preview.png"),kind)
    before={f:f.read_bytes() for f in output.rglob("*") if f.is_file()}
    def wait():
        for _ in range(2):
            assert POOL.waitForDone(5000)
            app.processEvents()
    dlg=Gallery(parent)
    dlg.show()
    wait()
    assert dlg.hidden and len(dlg.entries)==3 and dlg.grid.count()==1
    dlg.toggle()
    wait()
    for tab in (0,2,3):
        dlg.kind.setCurrentIndex(tab)
        wait()
        entry,=dlg.visible_rows
        row=0
        path,kind,_,_,links,_=entry
        idx=list(paths).index(kind)+1
        assert path.is_relative_to(paths[kind])
        assert len(links)==2
        doc,=[f for f in links if f.suffix==".json"]
        assert json.loads(doc.read_bytes())["nodes"][0]["id"]==idx
        dlg.grid.setCurrentRow(row)
        assert dlg.links.count()==2
        pix=dlg.grid.item(row).icon().pixmap(80,60).toImage()
        assert pix.pixel(pix.width()//2,pix.height()//2)==colors[kind],kind
        if first:
            edit=TagDialog(dlg,dlg.db,entry,dlg.entries)
            edit.pub.setPlainText("blue sky, sample "+str(idx))
            edit.private.setText("private "+str(idx))
            edit.save()
    if not first:
        dlg.search.setText("#blue sky")
        for i,kind in enumerate(paths,1):
            dlg.kind.setCurrentIndex((0,2,3)[i-1])
            dlg.search.setText("#blue sky")
            assert [e[1] for e in dlg.matches]==[kind]
            dlg.search.setText(f"#private {i}, #sample {i}")
            assert [e[1] for e in dlg.matches]==[kind]
        dlg.kind.setCurrentIndex(0)
        dlg.search.setText("#private 1, #sample 2")
        assert not dlg.matches
    dlg.stop()
    wait()
    dlg.reject()
    assert before=={f:f.read_bytes() for f in output.rglob("*") if f.is_file()}
    assert not attempts,attempts

class OfflineGallery(unittest.TestCase):
    def test_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            for mode in ("first","restart"):
                proc=subprocess.run([sys.executable,"-B",str(Path(__file__).resolve()),tmp,mode],
                    env=dict(os.environ,QT_QPA_PLATFORM="offscreen"),cwd=tmp,capture_output=True,timeout=25)
                self.assertEqual(proc.returncode,0,proc.stderr[-1000:])

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[2] in ("first","restart"):
        session(Path(sys.argv[1]),sys.argv[2]=="first")
    else:unittest.main()
