"""Esportazione locale dei media in un processo separato."""
import json,runpy,subprocess,sys,tempfile
from pathlib import Path

if __name__=="__main__":
    ROOT=Path(sys.argv.pop(1))
    def L(key):return key
else:
    from percorsi import ROOT
    from lingue import translator
    L=translator("io.github.silentluxray.media")
core=runpy.run_path(str(ROOT/"pulizia.py"))
VIDEO={".mp4",".mov",".mkv"}
MODEL={".glb",".gltf"}

def extract(metadata):
    graphs=core["find_workflows"](metadata)
    if graphs:return "workflow",graphs
    prompts=[]
    def visit(item):
        if isinstance(item,str):
            for part in core["json_values"](item).values():visit(part)
        elif isinstance(item,list):
            for part in item:visit(part)
        elif isinstance(item,dict):
            if any(isinstance(v,dict) and isinstance(v.get("class_type"),str)
                   and isinstance(v.get("inputs"),dict) for v in item.values()):
                api=core["sanitize_notes"]({k:v for k,v in item.items()
                       if isinstance(v,dict) and "class_type" in v})
                if api and api not in prompts:prompts.append(api)
            else:
                for part in item.values():visit(part)
    visit(metadata)
    return "api",prompts

def tool(name,args):
    cmd=[core["binary_tool"](name),"-v","error","-protocol_whitelist","file","-format_whitelist","mov,matroska,webm",*args]
    p=subprocess.run(cmd,capture_output=True,timeout=1800,
                     creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    if p.returncode:raise ValueError(name+L(' cannot process this container or its tracks.'))
    return p.stdout

def probe(path):
    return json.loads(tool("ffprobe",["-show_format","-show_streams","-show_chapters","-of","json",str(path)]))

def export(source,root):
    source=Path(source).resolve(strict=True)
    ext=source.suffix.lower()
    if ext not in VIDEO|MODEL:raise ValueError(L('Unsupported format.'))
    video=ext in VIDEO
    folder=Path(root)/("Video" if video else "Modelli 3D")
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder,prefix=".ave-") as tmp:
        stage=Path(tmp)/"media"
        stage.mkdir()
        dest=stage/source.name
        if video:
            metadata=probe(source)
            if not any(s.get("codec_type")=="video" and not s.get("disposition",{}).get("attached_pic")
                       for s in metadata.get("streams",[])):
                raise ValueError(L('No video track.'))
            tool("ffmpeg",["-nostdin","-i",str(source),"-map","0:V","-map","0:a?","-c","copy",
                  "-map_metadata","-1","-map_metadata:s","-1","-map_chapters","-1","-fflags","+bitexact",
                  "-metadata","encoder=","-n",str(dest)])
            check=probe(dest)
            if extract(check)[1]:raise ValueError(L('Workflow still present in the copy.'))
        else:
            raw,metadata,_=core["model"](source.read_bytes(),ext)
            if metadata.get("asset",{}).get("version")!="2.0":raise ValueError(L('A glTF 2.0 model is required.'))
            dest.write_bytes(raw)
            del raw
            if extract(json.loads(dest.read_bytes()) if ext==".gltf" else core["model"](dest.read_bytes(),ext)[1])[1]:
                raise ValueError(L('Workflow still present in a model extension.'))
        kind,docs=extract(metadata)
        for i,doc in enumerate(docs,1):
            name=source.stem+"_"+kind+("_"+str(i) if i>1 else "")+".json"
            (stage/name).write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding="utf8")
        # La rinomina sullo stesso volume in Windows fallisce se la destinazione esiste.
        for n in range(1,10001):
            final=folder/(source.stem+"_clean"+("_"+str(n) if n>1 else ""))
            if final.exists():continue
            try:stage.rename(final)
            except FileExistsError:continue
            return dict(folder=str(final),kind=kind,count=len(docs))
        raise ValueError(L('Too many copies with the same name.'))

if __name__=="__main__":
    try:result=export(*sys.argv[1:])
    except Exception as exc:
        result={"error":str(exc) if type(exc) in (ValueError,OSError) else L('Invalid or inaccessible file (')+type(exc).__name__+")."}
    print(json.dumps(result))
    raise SystemExit(0)

from PySide6.QtCore import QThread,Signal,Qt,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QFileDialog,QListWidget,QListWidgetItem)
from motore import PYTHON
from cartelle import media_root
from percorsi import encode_path

class Batch(QThread):
    progress=Signal(int,str,str)
    def __init__(self,parent,paths,root):
        super().__init__(parent)
        self.paths=paths
        self.root=root

    def run(self):
        for i,path in enumerate(self.paths):
            if self.isInterruptionRequested():break
            self.progress.emit(i,'Processing…',"")
            try:
                raw=subprocess.check_output([str(PYTHON),"-I","-B","-",str(ROOT),path,str(self.root)],
                    input=__ave_source__,
                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
                result=json.loads(raw)
                if "error" in result:raise ValueError(result["error"])
                count=result["count"]
                status=('Workflow' if result["kind"]=="workflow" else 'API prompt only')+f" · {count}"
                self.progress.emit(i,status if count else 'Copy without workflow',result["folder"])
            except (OSError,ValueError,KeyError,subprocess.SubprocessError) as err:
                self.progress.emit(i,'Error · '+str(err),"")

class MediaDialog(QDialog):
    exported=Signal()
    folders_requested=Signal()
    def __init__(self,parent):
        super().__init__()
        self.setWindowTitle(L('Video and 3D models · ComfyUI'))
        self.resize(760,510)
        self.settings=parent.settings
        self.root=media_root(self.settings)
        self.worker=None
        box=QVBoxLayout(self)
        box.setContentsMargins(20,18,20,18)
        box.setSpacing(12)
        def note(text):
            label=QLabel(text)
            label.setWordWrap(True)
            label.setTextFormat(Qt.PlainText)
            box.addWidget(label)
            return label
        self.finished_batch=False
        self.setAcceptDrops(True)
        self.hint=note(L('Drop files here · MP4, MOV, MKV, GLB and self-contained glTF 2.0'))
        note(L('Each file gets a folder under Video or Modelli 3D with the copy and any JSON files. Originals remain intact.'))
        row=QHBoxLayout()
        box.addLayout(row)
        def button(title,fn):
            w=QPushButton(title)
            w.setAutoDefault(False)
            w.clicked.connect(fn)
            row.addWidget(w)
            return w
        self.add=button(L('Choose files…'),self.choose)
        self.change=button(L('Output folder…'),self.destination)
        self.where=note(str(self.root))
        self.files=QListWidget()
        self.files.setWordWrap(True)
        box.addWidget(self.files,1)
        self.files.currentRowChanged.connect(lambda _:self.update_open())
        self.files.itemDoubleClicked.connect(lambda _:self.reveal())
        note(L('Video · Keeps only video and audio without re-encoding. 3D · Removes names, extras, author and generator. Check embedded resources and JSON text before sharing.'))
        row=QHBoxLayout()
        box.addLayout(row)
        self.open_btn=button(L('Open result'),self.reveal)
        row.addStretch()
        self.start=button(L('Export copies'),self.process)
        self.start.setObjectName("primary")
        self.start.setEnabled(False)
        self.open_btn.setEnabled(False)

    def choose(self):
        files=QFileDialog.getOpenFileNames(self,L('Select videos or models'),"","Media (*.mp4 *.mov *.mkv *.glb *.gltf)")[0]
        if not files:return
        self.load_paths(files)

    def dropped_paths(self,event):
        if self.worker or not (event.possibleActions() & Qt.CopyAction):return []
        return [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()
                and Path(u.toLocalFile()).suffix.lower() in {".mp4",".mov",".mkv",".glb",".gltf"}
                and Path(u.toLocalFile()).is_file()]

    def dragEnterEvent(self,event):
        if self.dropped_paths(event):
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:event.ignore()

    def dropEvent(self,event):
        paths=self.dropped_paths(event)
        if not paths:
            event.ignore()
            return
        self.load_paths(paths,append=True)
        event.setDropAction(Qt.CopyAction)
        event.accept()

    def load_paths(self,files,append=False):
        if not append or self.finished_batch:
            self.files.clear()
        self.finished_batch=False
        known={Path(self.files.item(i).data(Qt.UserRole)) for i in range(self.files.count())}
        for path in files:
            if Path(path) in known:continue
            known.add(Path(path))
            item=QListWidgetItem(Path(path).name)
            item.setToolTip(path)
            item.setData(Qt.UserRole,path)
            self.files.addItem(item)
        self.start.setText(L('Export copies'))
        self.start.setEnabled(True)
        self.hint.setText(L('Queued files · {}    Drop more videos or models to add them.', self.files.count()))

    def destination(self):
        if self.settings.value("output/root"):
            self.folders_requested.emit()
            return
        folder=QFileDialog.getExistingDirectory(self,L('Parent folder'),str(self.root))
        if folder:
            self.root=Path(folder)
            self.where.setText(str(self.root))
            self.settings.setValue("media/root",encode_path(folder))

    def update_open(self):
        item=self.files.currentItem()
        self.open_btn.setEnabled(bool(item and item.data(Qt.UserRole+1)))

    def reveal(self):
        item=self.files.currentItem()
        if item and item.data(Qt.UserRole+1):
            QDesktopServices.openUrl(QUrl.fromLocalFile(item.data(Qt.UserRole+1)))

    def process(self):
        if self.worker:
            self.worker.requestInterruption()
            self.start.setEnabled(False)
            return
        paths=[]
        for i in range(self.files.count()):
            item=self.files.item(i)
            paths.append(item.data(Qt.UserRole))
            self.progress(i,'Waiting',"")
        self.worker=Batch(self,paths,self.root)
        self.worker.progress.connect(self.progress)
        self.worker.finished.connect(self.complete)
        self.add.setEnabled(False)
        self.change.setEnabled(False)
        self.hint.setText(L('Processing queue…'))
        self.start.setText(L('Stop after this file'))
        self.worker.start()

    def language_changed(self):
        if self.files.count() and not self.worker and not self.finished_batch:
            self.hint.setText(L('Queued files · {}    Drop more videos or models to add them.', self.files.count()))
        for i in range(self.files.count()):
            item=self.files.item(i)
            status=item.data(Qt.UserRole+2)
            if status:self.show_status(item,status)

    def show_status(self,item,status):
        if status.startswith("Error · "):
            message=status[len("Error · "):]
            prefix="Invalid or inaccessible file ("
            suffix=" cannot process this container or its tracks."
            if message.startswith(prefix):message=L(prefix)+message[len(prefix):]
            elif message.endswith(suffix):message=message[:-len(suffix)]+L(suffix)
            else:message=L(message)
            display=L("Error · ")+message
        else:
            title,separator,count=status.partition(" · ")
            display=L(title)+separator+count
        item.setText(Path(item.data(Qt.UserRole)).name+"    ·    "+display)

    def progress(self,i,status,folder):
        item=self.files.item(i)
        item.setData(Qt.UserRole+2,status)
        self.show_status(item,status)
        item.setData(Qt.UserRole+1,folder)
        self.files.setCurrentRow(i)
        self.update_open()

    def complete(self):
        self.worker.deleteLater()
        self.worker=None
        self.add.setEnabled(True)
        self.change.setEnabled(True)
        self.exported.emit()
        self.finished_batch=True
        self.hint.setText(L('Queue finished · Drop new files to start another queue.'))
        self.start.setText(L('Export again'))
        self.start.setEnabled(True)
        for i in range(self.files.count()):
            if self.files.item(i).data(Qt.UserRole+2)=='Waiting':self.progress(i,'Skipped',"")

    def reject(self):
        if not self.isWindow():return
        if self.worker:self.process()
        else:super().reject()

    def ok(self):
        if self.worker is None:return True
        self.hint.setText(L('Wait for the queue to finish before closing or disabling the plugin.'))
        return False

    def can_change_folders(self):
        if self.worker is not None:
            raise ValueError(L('Wait for the queue to finish before changing folders.'))
        return True

    def folders_changed(self):
        self.root=media_root(self.settings)
        self.where.setText(str(self.root))

def create_workspace(host):
    page=MediaDialog(host)
    page.exported.connect(host.media_updated)
    page.folders_requested.connect(lambda:host.guard(host.configure_folders))
    return page
