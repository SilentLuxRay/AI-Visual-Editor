from lingue import L
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QFileDialog,QMessageBox,QLineEdit
from motore import BASE

from percorsi import OUTPUT,encode_path,decode_path
SIG=BASE/"resources"/"signatures"

def kind_label(key):
    return L({"Immagini":"Images","Video":"Video","Modelli 3D":"3D models"}[key])

FRAME_DIRS={"frames":"Frames","shapes":"Shapes and textures","masks":"Masks"}

def frame_dirs(settings,base=BASE):
    return {key:Path(decode_path(settings.value("cornici/"+key)) or base/"resources"/key) for key in FRAME_DIRS}

def media_root(settings):
    return Path(decode_path(settings.value("output/root") or settings.value("media/root")) or OUTPUT)

def locations(settings):
    root=media_root(settings)
    images=root/"Immagini"
    if not settings.value("output/root"):
        images=Path(decode_path(settings.value("export/folder")) or images)
        # Older builds remembered the last single export as the gallery root.
        if images.name.casefold()=="cens" and images.parent.name.casefold()=="immagini":
            images=images.parent
    return {"Immagini":images,"Video":root/"Video","Modelli 3D":root/"Modelli 3D"}

class Folders(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.settings=parent.settings
        self.root=media_root(self.settings)
        self.shared=bool(self.settings.value("output/root"))
        self.signature=parent.signature_dir()
        self.setWindowTitle(L('Folders'))
        self.resize(640,420)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(22,18,22,18)
        layout.setSpacing(12)
        def label(text):
            w=QLabel(text)
            w.setTextFormat(Qt.PlainText)
            w.setWordWrap(True)
            layout.addWidget(w)
            return w
        def row():
            r=QHBoxLayout()
            layout.addLayout(r)
            return r
        def button(r,title,fn):
            w=QPushButton(title)
            w.clicked.connect(fn)
            r.addWidget(w)
            return w
        label(L('Output and gallery')).setObjectName("heading")
        self.paths=label("")
        r=row()
        button(r,L('Choose parent folder…'),lambda:self.choose(False))
        button(r,L('Use default output'),lambda:self.set_root(OUTPUT))
        label(L('Signature library')).setObjectName("heading")
        self.library=label("")
        r=row()
        button(r,L('Choose signature folder…'),lambda:self.choose(True))
        button(r,L('Use resources/signatures'),lambda:self.set_signature(SIG))
        label(L('Frames and shapes')).setObjectName("heading")
        self.dirs=frame_dirs(self.settings)
        self.fields={}
        for key,title in FRAME_DIRS.items():
            r=row()
            caption=QLabel(L(title))
            caption.setMinimumWidth(132)
            r.addWidget(caption)
            field=QLineEdit()
            field.setReadOnly(True)
            self.fields[key]=field
            r.addWidget(field,1)
            button(r,L('Choose…'),lambda checked=False,k=key:self.choose_frame(k))
            button(r,L('Reset'),lambda checked=False,k=key:self.set_frame(k,BASE/"resources"/k))
        layout.addStretch()
        label(L('New locations apply to future exports and the gallery. Existing files and tags stay in place.'))
        r=row()
        r.addStretch()
        button(r,L('Cancel'),self.reject)
        button(r,L('Apply'),self.accept).setObjectName("primary")
        self.update_paths()

    def update_paths(self):
        dirs=locations(self.settings)
        self.paths.setText("\n".join(f"{kind_label(key)}    ·    {self.root/key if self.shared else path}" for key,path in dirs.items()))
        self.library.setText(str(self.signature))
        for key,field in self.fields.items():
            field.setText(str(self.dirs[key]))
            field.setToolTip(field.text())

    def set_frame(self,key,path):
        self.dirs[key]=Path(path)
        self.update_paths()

    def choose_frame(self,key):
        path=QFileDialog.getExistingDirectory(self,L(FRAME_DIRS[key]),str(self.dirs[key]))
        if path:self.set_frame(key,path)

    def set_root(self,path):
        self.shared=True
        self.root=Path(path)
        self.update_paths()

    def set_signature(self,path):
        self.signature=Path(path)
        self.update_paths()

    def choose(self,signature):
        folder=QFileDialog.getExistingDirectory(self,L('Signature library') if signature else L('Parent folder'),
                str(self.signature if signature else self.root))
        if folder:
            if signature:self.set_signature(folder)
            else:self.set_root(folder)

    def accept(self):
        if self.shared:
            try:
                for key in locations(self.settings):
                    (self.root/key).mkdir(parents=True,exist_ok=True)
            except OSError as err:
                QMessageBox.warning(self,L('Destination unavailable'),str(err))
                return
            self.settings.setValue("output/root",encode_path(self.root))
        self.settings.setValue("firme/libreria","" if self.signature==SIG else encode_path(self.signature))
        for key,path in self.dirs.items():
            self.settings.setValue("cornici/"+key,"" if path==BASE/"resources"/key else encode_path(path))
        self.settings.sync()
        if self.settings.status()!=self.settings.Status.NoError:
            QMessageBox.warning(self,L('Folders'),L('Could not save preferences.'))
            return
        super().accept()
