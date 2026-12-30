from lingue import L
"""Consultazione locale delle esportazioni, senza scritture nell'archivio."""
import os,re,subprocess
from datetime import datetime,date,timedelta
from pathlib import Path
from threading import Event
from PySide6.QtCore import Qt,QSize,QUrl,QObject,Signal,QRunnable,QThreadPool
from PySide6.QtGui import QImage,QImageReader,QPixmap,QIcon,QDesktopServices,QShortcut,QKeySequence
from PySide6.QtWidgets import (QDialog,QTabBar,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QPushButton,
    QListWidget,QListWidgetItem,QListView,QMessageBox)
from motore import BASE
from tag_locali import Archive,TagDialog,tags,search_key
from interfaccia import Combo,icon

from percorsi import ROOT
KINDS={"Immagini":{".png",".jpg",".jpeg",".webp",".bmp"},"Video":{".mp4",".mov",".mkv"},
       "Modelli 3D":{".glb",".gltf"}}
PAGE=36
POOL=QThreadPool()
POOL.setMaxThreadCount(2)

from cartelle import locations as roots,frame_dirs,kind_label

def show_in_folder(path):
    if os.name!="nt":
        return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.parent)))
    # With zero children Windows selects the item identified by the full PIDL.
    import ctypes
    shell=ctypes.WinDLL("shell32")
    shell.ILCreateFromPathW.argtypes=[ctypes.c_wchar_p]
    shell.ILCreateFromPathW.restype=ctypes.c_void_p
    shell.ILFree.argtypes=[ctypes.c_void_p]
    shell.ILFree.restype=None
    select=shell.SHOpenFolderAndSelectItems
    select.argtypes=[ctypes.c_void_p,ctypes.c_uint,ctypes.c_void_p,ctypes.c_ulong]
    select.restype=ctypes.c_long
    ole=ctypes.OleDLL("ole32")
    ole.CoUninitialize.restype=None
    ole.CoInitializeEx(None,2)
    try:
        item=shell.ILCreateFromPathW(str(path.absolute()))
        if not item:return False
        try:return select(item,0,None,0)>=0
        finally:shell.ILFree(item)
    finally:ole.CoUninitialize()

def frame_names(dirs):
    return {p.stem.casefold() for sub in ("frames","shapes")
            for p in dirs[sub].glob("*.png") if p.is_file()}

def is_crop(stem,frames,images,reports):
    name=stem.casefold()
    if name in reports:return False
    for frame in frames:
        marker="_"+frame
        pos=name.find(marker,1)
        while pos!=-1:
            tail=name[pos+len(marker):]
            if not tail or tail.startswith("_"):
                # Anche con ID manuale composto, la parte dopo la cornice resta invariata.
                main=name[:pos]+tail
                if main in images or main in reports or tail.count("_")<=1:return True
            pos=name.find(marker,pos+1)
    return False

def scan(paths,stop,dirs):
    frames=frame_names(dirs)
    entries=[]
    errors=[]
    for kind,root in paths.items():
        if not root.is_dir():continue
        for base,dirs,files in os.walk(root,onerror=errors.append):
            if stop.is_set():return [],0
            dirs[:]=[d for d in dirs if not d.startswith(".") and not (Path(base)/d).is_junction()]
            attachments={}
            previews={}
            media_names={Path(n).stem.casefold() for n in files if Path(n).suffix.lower() in KINDS[kind]} if kind!="Immagini" else set()
            images=set()
            reports=set()
            for name in files:
                a=Path(base)/name
                if kind=="Immagini":
                    if a.suffix.lower() in KINDS[kind]:images.add(a.stem.casefold())
                    if a.suffix.lower()==".txt":reports.add(a.stem.casefold())
                elif a.suffix.lower() in KINDS["Immagini"] and not a.is_symlink():
                    # Exact stems win if both "clip" and "clip_preview" are media.
                    stem=a.stem.casefold()
                    for rank,suffix in ((2,""),(0,".preview"),(1,"_preview")):
                        key=stem.removesuffix(suffix)
                        if key in media_names:
                            previews.setdefault(key,[]).append((rank,a))
                            break
                if a.suffix.lower() not in (".txt",".json") or a.is_symlink():continue
                keys={a.stem.casefold()}
                if a.suffix.lower()==".json":
                    keys.add(re.sub(r"_(workflow|api)(?:_\d+)?$","",a.stem.casefold()))
                    if re.fullmatch(r"workflow(?:_\d+)?",a.stem.casefold()):keys.add("clean")
                for key in keys:attachments.setdefault(key,[]).append(a)
            if kind=="Immagini":
                # Solo i JSON numerati citati nel TXT cumulativo della composizione.
                for stem,linked in list(attachments.items()):
                    match=re.fullmatch(r"(.+?)_([1-9]\d{0,2})(?:_(?:workflow|api)_\d+)?",stem)
                    if not match or match[1] not in reports or match[1] not in images:continue
                    target=attachments.get(match[1],[])
                    txt=next((f for f in target if f.suffix.lower()==".txt"),None)
                    doc=next((f for f in linked if f.suffix.lower()==".json" and f.stem.casefold()==stem),None)
                    if not txt or not doc:continue
                    try:
                        with txt.open(encoding="utf-8-sig",errors="replace") as stream:
                            if any(line.strip() in ("Workflow ComfyUI: "+doc.name,"Prompt API ComfyUI: "+doc.name,
                                    "ComfyUI workflow: "+doc.name) for line in stream):
                                target.append(doc)
                    except OSError as err:errors.append(err)
            for name in files:
                p=Path(base)/name
                if p.suffix.lower() not in KINDS[kind] or p.is_symlink():continue
                try:stat=p.stat()
                except OSError as err:
                    errors.append(err)
                    continue
                key=p.stem.casefold()
                linked=tuple(sorted(attachments.get(key,())))
                linked+=tuple(a for _,a in sorted(previews.get(key,())))
                crop=kind=="Immagini" and is_crop(p.stem,frames,images,reports)
                entries.append((p,kind,stat.st_mtime,stat.st_size,linked,crop))
    return sorted(entries,key=lambda e:e[2],reverse=True),len(errors)

def thumbnail(path,kind,previews=()):
    for preview in previews:
        if preview.is_symlink() or not preview.is_file():continue
        image=thumbnail(preview,"Immagini")
        if not image.isNull():return image
    if kind=="Modelli 3D":return QImage()
    if kind=="Video":
        cmd=[str(ROOT/"tools"/"ffmpeg.exe"),"-nostdin","-v","error","-protocol_whitelist","file",
             "-format_whitelist","mov,matroska,webm","-i",str(path),"-map","0:V:0","-frames:v","1",
             "-vf","scale=240:158:force_original_aspect_ratio=decrease","-f","image2pipe","-vcodec","png","-"]
        data=subprocess.check_output(cmd,stderr=subprocess.DEVNULL,timeout=10,
             creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        return QImage.fromData(data)
    reader=QImageReader(str(path))
    reader.setAutoTransform(True)
    if bytes(reader.format()).lower() not in (b"png",b"jpeg",b"webp",b"bmp"):return QImage()
    size=reader.size()
    if size.isValid():reader.setScaledSize(size.scaled(240,158,Qt.KeepAspectRatio))
    return reader.read()

class Result(QObject):
    ready=Signal(object)

class Task(QRunnable):
    def __init__(self,fn,args,stop,slot,key):
        super().__init__()
        self.fn,self.args,self.stop,self.key=fn,args,stop,key
        self.result=Result()
        self.result.ready.connect(slot,Qt.QueuedConnection)
    def run(self):
        if self.stop.is_set():return
        try:value=self.fn(*self.args)
        except Exception:value=None
        if not self.stop.is_set():self.result.ready.emit((self.stop,self.key,value))

class Gallery(QDialog):
    edit_requested=Signal(str)

    def __init__(self,parent):
        super().__init__(parent)
        self.finished.connect(self.deleteLater)
        self.setWindowTitle(L('Gallery · Output'))
        self.resize(1040,720)
        self.settings=parent.settings
        self.paths=roots(parent.settings)
        self.tag_path=Path(parent.settings.fileName()).parent/"profilo"/"tag_locali.json"
        self.tag_filter=""
        self.db=None
        self.hidden=parent.surface.concealed
        self.entries=[]
        self.page=0
        self.reading=Event()
        self.loading=Event()
        box=QVBoxLayout(self)
        box.setContentsMargins(18,18,18,18)
        box.setSpacing(12)
        def row():
            r=QHBoxLayout()
            box.addLayout(r)
            return r
        def button(r,title,fn):
            w=QPushButton(title)
            w.setAutoDefault(False)
            w.clicked.connect(fn)
            r.addWidget(w)
            return w
        self.kind=QTabBar()
        self.kind.setExpanding(False)
        for label in (kind_label("Immagini"),L("Censored images"),kind_label("Video"),kind_label("Modelli 3D")):
            self.kind.addTab(label)
        box.addWidget(self.kind)
        top=row()
        self.search=QLineEdit()
        self.search.setPlaceholderText(L('Search tags, filenames or folders…'))
        self.search.setToolTip(L('Use # to search tags only. Separate tags with commas to require all of them.'))
        self.search.setClearButtonEnabled(True)
        top.addWidget(self.search,1)
        self.period=Combo()
        self.period.addItems([L('All dates'),L('Today'),L('Last 7 days'),L('Last 30 days')])
        top.addWidget(self.period)
        self.privacy=button(top,"",self.toggle)
        QShortcut(QKeySequence("Ctrl+H"),self,activated=self.toggle)
        button(top,L('Refresh'),self.refresh)
        self.grid=QListWidget()
        self.grid.setViewMode(QListView.IconMode)
        self.grid.setMovement(QListView.Static)
        self.grid.setResizeMode(QListView.Adjust)
        self.grid.setIconSize(QSize(168,112))
        self.grid.setGridSize(QSize(193,170))
        self.grid.setTextElideMode(Qt.ElideMiddle)
        self.grid.setStyleSheet("QListWidget::item {padding:6px;border-radius:8px;} QListWidget::item:selected {background:#25444b;color:#83efda;} QListWidget::item:hover {background:#283545;}")
        box.addWidget(self.grid,1)
        nav=row()
        self.count=QLabel()
        nav.addWidget(self.count,1)
        self.crops=Combo()
        self.crops.addItems([L('Hide crops'),L('Include crops'),L('Crops only')])
        self.crops.setToolTip(L('Detects available frame and shape names. Refresh to reload libraries.'))
        nav.addWidget(self.crops)
        self.crops.currentIndexChanged.connect(self.filter)
        self.cloud_btn=button(nav,L('Tag cloud'),lambda:self.tag_dialog(False))
        self.clear_tag=button(nav,"×",self.reset_tags)
        self.clear_tag.setToolTip(L('Clear tag filter'))
        self.clear_tag.hide()
        self.prev=button(nav,L('‹ Previous'),lambda:self.show_page(self.page-1))
        self.next=button(nav,L('Next ›'),lambda:self.show_page(self.page+1))
        self.detail=QLabel()
        self.detail.setTextFormat(Qt.PlainText)
        self.detail.setWordWrap(True)
        info=row()
        info.addWidget(self.detail,1)
        self.edit_image=button(info,L('Open in Editor'),self.request_edit)
        bar=row()
        self.tag_btn=button(bar,L('Tags…'),lambda:self.tag_dialog(True))
        self.folder=button(bar,L('Show in folder'),lambda:self.open_file("folder"))
        self.links=Combo()
        bar.addWidget(self.links,1)
        self.side=button(bar,L('Open attachment'),lambda:self.open_file("link"))
        self.open=button(bar,L('Open file'),lambda:self.open_file("file"))
        self.open.setObjectName("primary")
        self.grid.currentRowChanged.connect(self.select)
        self.grid.itemDoubleClicked.connect(lambda _:self.open_file("file"))
        self.search.textChanged.connect(self.filter)
        self.kind.currentChanged.connect(self.filter)
        self.period.currentIndexChanged.connect(self.filter)
        self.finished.connect(self.stop)
        self.errors=0
        self.refresh()

    def reject(self):
        if self.isWindow():super().reject()

    def stop(self):
        self.reading.set()
        self.loading.set()

    def reset_tags(self):
        self.tag_filter=""
        self.cloud_btn.setText(L('Tag cloud'))
        self.clear_tag.hide()
        self.filter()

    def tag_dialog(self,edit):
        if self.db is None:
            QMessageBox.warning(self,L('Tags'),L('Cannot read library. No data changed.'))
            return
        i=self.grid.currentRow()
        if edit and i<0:return
        dlg=TagDialog(self,self.db,self.visible_rows[i] if edit else None,self.entries)
        if dlg.exec():
            if not edit:
                self.tag_filter=dlg.selected
                self.cloud_btn.setText(L('Tag filter active') if self.tag_filter else L('Tag cloud'))
                self.clear_tag.setVisible(bool(self.tag_filter))
            if not edit or self.tag_filter or self.search.text().strip():self.filter()
        dlg.deleteLater()

    def refresh(self):
        try:self.db=Archive(self.tag_path)
        except (ValueError,OSError):
            self.db=None
            self.tag_filter=""
        self.stop()
        self.reading=Event()
        self.entries=[]
        self.filter()
        self.count.setText(L('Reading folders…'))
        POOL.start(Task(scan,(self.paths,self.reading,frame_dirs(self.settings,BASE)),self.reading,self.scanned,None))

    def scanned(self,result):
        token,_,data=result
        if token is not self.reading or token.is_set():return
        self.entries,self.errors=data or ([],1)
        self.filter()

    def filter(self):
        query=self.search.text().strip().casefold()
        terms=tags(",".join(t.strip().removeprefix("#") for t in query.split(",")))
        terms=[search_key(t) for t in terms if search_key(t)]
        selected=search_key(self.tag_filter)
        def matches_query(entry):
            if not query:return True
            path,kind=entry[:2]
            if not query.startswith("#") and query in str(path.relative_to(self.paths[kind])).casefold():
                return True
            if not terms or not self.db:return False
            public,private=self.db.get(path)
            keys=[search_key(tag) for tag in public+private]
            return all(any(term in key for key in keys) for term in terms)
        days=(0,1,7,30)[self.period.currentIndex()]
        start=date.today()-timedelta(days=days-1)
        mode=self.crops.currentIndex()
        tab=self.kind.currentIndex()
        self.crops.setEnabled(tab in (0,1))
        def in_section(entry):
            path,kind=entry[:2]
            if tab>=2:return kind==("Video","Modelli 3D")[tab-2]
            if kind!="Immagini":return False
            folders=path.relative_to(self.paths[kind]).parent.parts
            censored=any(part.casefold()=="cens" for part in folders) or bool(
                re.search(r"_(?:censored|censured)(?:_|$)",path.stem,re.I))
            return censored==(tab==1)
        if not self.crops.isEnabled():mode=1
        self.matches=[e for e in self.entries if
            in_section(e)
            and (not self.tag_filter or any(selected==search_key(tag) for group in self.db.get(e[0]) for tag in group))
            and (mode==1 or e[5]==(mode==2))
            and (not days or datetime.fromtimestamp(e[2]).date()>=start)
            and matches_query(e)]
        self.show_page(0)

    def toggle(self):
        self.hidden=not self.hidden
        self.show_page(self.page)

    def show_page(self,index):
        self.loading.set()
        self.loading=Event()
        self.privacy.setText(L('Show thumbnails') if self.hidden else L('Hide thumbnails'))
        self.grid.clear()
        self.page=index
        n=len(self.matches)
        self.prev.setEnabled(index>0)
        self.next.setEnabled((index+1)*PAGE<n)
        status=L('{} items   ·   Page {} of {}', n, index + 1, (n + PAGE - 1) // PAGE) if n else L('No files found')
        self.count.setText(status+(L('   ·   Some locations are unavailable') if self.errors else ""))
        self.visible_rows=self.matches[index*PAGE:(index+1)*PAGE]
        for i,(path,kind,mtime,size,links,crop) in enumerate(self.visible_rows):
            item=QListWidgetItem(icon("hide" if self.hidden else "image" if kind=="Immagini" else "frame"),path.name+"\n"+(L('Crop') if crop else kind_label(kind)))
            item.setToolTip(str(path))
            item.setTextAlignment(Qt.AlignCenter)
            self.grid.addItem(item)
            if not self.hidden:
                previews=tuple(a for a in links if a.suffix.lower() in KINDS["Immagini"])
                if kind!="Modelli 3D" or previews:
                    POOL.start(Task(thumbnail,(path,kind,previews),self.loading,self.loaded,i))
        self.grid.setCurrentRow(0 if n else -1)
        self.select()

    def loaded(self,result):
        token,i,image=result
        if token is self.loading and not token.is_set() and image is not None and not image.isNull():
            self.grid.item(i).setIcon(QIcon(QPixmap.fromImage(image)))

    def select(self):
        i=self.grid.currentRow()
        self.links.clear()
        self.detail.clear()
        if i>=0:
            path,kind,mtime,size,links,crop=self.visible_rows[i]
            self.detail.setText(f"{path.name}    ·    {datetime.fromtimestamp(mtime):%d/%m/%Y %H:%M}    ·    {size/1048576:.2f} MB")
            for link in links:self.links.addItem(link.name,str(link))
        if self.links.count():self.links.setCurrentIndex(0)
        self.links.setPlaceholderText(L('No attachments'))
        self.side.setEnabled(bool(self.links.count()))
        self.tag_btn.setEnabled(i>=0)
        self.folder.setEnabled(i>=0)
        self.open.setEnabled(i>=0)
        self.edit_image.setVisible(self.kind.currentIndex() in (0,1))
        self.edit_image.setEnabled(i>=0 and self.visible_rows[i][1]=="Immagini")

    def request_edit(self):
        i=self.grid.currentRow()
        if i>=0 and self.visible_rows[i][1]=="Immagini":
            self.edit_requested.emit(str(self.visible_rows[i][0]))

    def open_file(self,mode):
        i=self.grid.currentRow()
        if i<0:return
        p=self.visible_rows[i][0]
        if mode=="link":
            if not self.links.currentData():return
            p=Path(self.links.currentData())
        try:
            opened=p.is_file() and (show_in_folder(p) if mode=="folder" else
                                   QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))))
        except OSError:
            opened=False
        if not opened:
            QMessageBox.warning(self,L('Gallery'),L('Could not open this location. Refresh the gallery.'))
