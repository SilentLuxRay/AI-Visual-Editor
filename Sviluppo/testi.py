from lingue import L
from interfaccia import Number,DecimalNumber,commit_number
from percorsi import APP
import json
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QSaveFile,QIODevice
from PySide6.QtGui import QFont,QFontMetricsF,QColor,QImage,QPainter,QPainterPath,QPen,QPixmap,QTransform
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QPlainTextEdit,QComboBox,
    QLineEdit,QListWidget,QPushButton,QSlider,QFontComboBox,QCheckBox,QLabel,QColorDialog,QInputDialog,QMessageBox)

PRESETS=APP/"profilo"/"text_presets.json"
DEFAULT=dict(font="Segoe UI",size=48,bold=True,color="#ffffff",stroke="#000000",outline=2,align="left",text="")
def decode(key):
    if key.startswith("text:"):
        return dict(DEFAULT,text=key[5:],size=100,outline=2.5)
    if not key.startswith("styled:"):raise ValueError(L('Invalid text format'))
    return dict(DEFAULT,**json.loads(key[7:]))
def encode(style):
    return "styled:"+json.dumps(style,ensure_ascii=False,sort_keys=True)

def preset_values(d):
    style={k:d.get(k,default) for k,default in DEFAULT.items()}
    return style,round(100*d.get("opacity",255)/255),d.get("rotation",0)

def draw_text(style):
    text=style["text"]
    if not isinstance(text,str) or not text.strip() or len(text)>2000:
        raise ValueError(L('Enter 1 to 2000 characters.'))
    size,outline=style["size"],style["outline"]
    if not (8<=size<=600 and 0<=outline<=50):raise ValueError(L('Invalid dimensions'))
    font=QFont(style["font"])
    font.setPixelSize(size)
    font.setBold(style["bold"])
    fm=QFontMetricsF(font)
    lines=text.splitlines()
    widths=[fm.horizontalAdvance(line) for line in lines]
    align={"left":0,"center":.5,"right":1}[style["align"]]
    path=QPainterPath()
    width=max(widths)
    for i,(line,w) in enumerate(zip(lines,widths)):
        path.addText((width-w)*align,i*fm.lineSpacing(),font,line)
    pad=outline+2
    rect=path.boundingRect().adjusted(-pad,-pad,pad,pad).toAlignedRect()
    if rect.width()*rect.height()>16000000 or max(rect.width(),rect.height())>30000:
        raise ValueError(L('Shorten the text or split it across layers.'))
    image=QImage(rect.size(),QImage.Format_ARGB32_Premultiplied)
    if image.isNull():raise MemoryError(L('Not enough memory'))
    image.fill(0)
    p=QPainter(image)
    try:
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(-rect.topLeft())
        if outline:
            pen=QPen(QColor(style["stroke"]),2*outline)
            pen.setJoinStyle(Qt.RoundJoin)
            p.strokePath(path,pen)
        p.fillPath(path,QColor(style["color"]))
    finally:p.end()
    return image

def read_presets(store):
    raw=store.read_bytes() if store.exists() else b""
    entries=json.loads(raw.decode("utf-8-sig")) if raw else []
    if not isinstance(entries,list) or not all(isinstance(d,dict) and isinstance(d.get("name"),str) for d in entries):
        raise ValueError(L('Invalid preset library.'))
    return raw,entries

def write_presets(store,initial,entries):
    store.parent.mkdir(parents=True,exist_ok=True)
    if (store.read_bytes() if store.exists() else b"")!=initial:
        raise OSError(L('Library changed in another window. Reopen this dialog.'))
    buf=json.dumps(entries,ensure_ascii=False,indent=2).encode()
    out=QSaveFile(str(store))
    out.setDirectWriteFallback(False)
    if not out.open(QIODevice.WriteOnly) or out.write(buf)!=len(buf) or not out.commit():
        raise OSError(L('Could not save presets.'))
    return buf

class PresetManager(QDialog):
    def __init__(self,parent,store=PRESETS):
        super().__init__(parent)
        self.store=store
        self.initial,self.entries=read_presets(store)
        self.setWindowTitle(L('Text presets'))
        self.resize(540,480)
        box=QVBoxLayout(self)
        note=QLabel(L('Presets are shared by Editor, Collage and Manga. Changes do not affect existing text layers.'))
        note.setWordWrap(True)
        box.addWidget(note)
        self.search=QLineEdit()
        self.search.setPlaceholderText(L('Search by name or text…'))
        self.search.setClearButtonEnabled(True)
        box.addWidget(self.search)
        self.list=QListWidget()
        self.list.addItems([d["name"] for d in self.entries])
        box.addWidget(self.list,1)
        self.preview=QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setMaximumHeight(100)
        box.addWidget(self.preview)
        row=QHBoxLayout()
        box.addLayout(row)
        def button(label,fn):
            w=QPushButton(label)
            w.setAutoDefault(False)
            w.clicked.connect(fn)
            row.addWidget(w)
            return w
        self.rename_btn=button(L('Rename…'),self.rename)
        self.delete_btn=button(L('Delete'),self.remove)
        row.addStretch()
        button(L('Cancel'),self.reject)
        self.save_btn=button(L('Save'),self.commit)
        self.save_btn.setObjectName("primary")
        self.save_btn.setEnabled(False)
        self.list.currentRowChanged.connect(self.select)
        self.list.itemDoubleClicked.connect(lambda *_:self.rename())
        self.search.textChanged.connect(self.filter)
        self.filter()

    def select(self,i):
        self.rename_btn.setEnabled(i>=0)
        self.delete_btn.setEnabled(i>=0)
        self.preview.setPlainText(str(self.entries[i].get("text","")) if i>=0 else "")
        self.preview.setPlaceholderText(L('No presets available') if not self.entries else L('No results') if i<0 else L('Preset without text'))

    def filter(self):
        term=self.search.text().strip().casefold()
        visible=[]
        for i,d in enumerate(self.entries):
            match=term in d["name"].casefold() or term in str(d.get("text","")).casefold()
            self.list.item(i).setHidden(not match)
            if match:visible.append(i)
        if self.list.currentRow() not in visible:self.list.setCurrentRow(visible[0] if visible else -1)
        self.select(self.list.currentRow())

    def rename(self):
        i=self.list.currentRow()
        if i<0:return
        old=self.entries[i]["name"]
        name,ok=QInputDialog.getText(self,L('Rename preset'),L('Name'),text=old)
        name=name.strip()
        if not ok or name==old:return
        if not name or any(j!=i and d["name"].strip().casefold()==name.casefold() for j,d in enumerate(self.entries)):
            QMessageBox.warning(self,L('Preset'),L('Choose a unique, nonempty name.'))
            return
        self.entries[i]["name"]=name
        self.list.item(i).setText(name)
        self.search.clear()
        self.save_btn.setEnabled(True)

    def remove(self):
        i=self.list.currentRow()
        if i<0:return
        if QMessageBox.question(self,L('Preset'),L('Delete preset “{}”?', self.entries[i]['name']),
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.list.setCurrentRow(-1)
        self.entries.pop(i)
        self.list.takeItem(i)
        self.filter()
        self.save_btn.setEnabled(True)

    def commit(self):
        try:self.initial=write_presets(self.store,self.initial,self.entries)
        except OSError as err:
            QMessageBox.warning(self,L('Preset'),str(err))
            return
        self.accept()

class TextDialog(QDialog):
    def __init__(self,parent,layer=None,store=PRESETS):
        super().__init__(parent)
        self.store=store
        self.setWindowTitle(L('Text and styles'))
        self.resize(710,630)
        layout=QVBoxLayout(self)
        row=QHBoxLayout();layout.addLayout(row)
        self.presets=QComboBox()
        self.presets.setPlaceholderText(L('Choose a preset…'))
        self.presets.setMinimumContentsLength(12)
        self.presets.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        row.addWidget(self.presets,1)
        save=QPushButton(L('Save preset…'));row.addWidget(save)
        save.clicked.connect(self.save_preset)
        manage=QPushButton(L('Manage…'))
        row.addWidget(manage)
        manage.clicked.connect(self.manage_presets)
        self.manage_btn=manage
        self.text=QPlainTextEdit()
        self.text.setPlaceholderText(L('Enter text, including multiple lines…'))
        layout.addWidget(self.text,1)
        fields=QHBoxLayout();layout.addLayout(fields)
        first=QFormLayout();second=QFormLayout();fields.addLayout(first,1);fields.addLayout(second,1)
        self.font=QFontComboBox();self.font.setMinimumWidth(140)
        self.bold=QCheckBox(L('Bold'))
        self.align=QComboBox();self.align.addItems([L('Left'),L('Center'),L('Right')])
        first.addRow(L('Font'),self.font);first.addRow("",self.bold);first.addRow(L('Alignment'),self.align)
        self.colors={}
        self.buttons={}
        for k,label in [("color",L('Text')),("stroke",L('Outline'))]:
            btn=QPushButton()
            btn.clicked.connect(lambda _,key=k:self.pick(key))
            self.buttons[k]=btn;first.addRow(label,btn)
        self.spins={}
        self.sliders={}
        for key,label,lo,hi,unit in [("size",L('Size'),8,600," px"),("outline",L('Thickness'),0,50," px"),
                                      ("opacity",L('Opacity'),0,100," %"),("rotation",L('Rotation'),-360,360,"°")]:
            w=DecimalNumber() if key=="outline" else Number()
            w.setRange(lo,hi);w.setSuffix(unit)
            slider=QSlider(Qt.Horizontal)
            factor=100 if key=="outline" else 1
            slider.setRange(lo*factor,hi*factor);slider.setValue(round(w.value()*factor))
            self.sliders[key]=slider
            if key=="outline":
                slider.valueChanged.connect(lambda v,spin=w:spin.setValue(v/100) if spin.value()!=v/100 else None)
                w.valueChanged.connect(lambda v,bar=slider:bar.setValue(round(v*100)))
            else:
                slider.valueChanged.connect(w.setValue)
                w.valueChanged.connect(slider.setValue)
            pair=QHBoxLayout();pair.addWidget(slider,1);pair.addWidget(w)
            self.spins[key]=w;second.addRow(label,pair)
        self.preview=QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setFixedHeight(154)
        self.preview.setStyleSheet("background:#536477;border-radius:8px")
        layout.addWidget(self.preview)
        row=QHBoxLayout();layout.addLayout(row)
        cancel=QPushButton(L('Cancel'));cancel.clicked.connect(self.reject);row.addWidget(cancel)
        self.ok=QPushButton(L('Apply text'));self.ok.setObjectName("primary")
        self.ok.clicked.connect(self.apply);row.addWidget(self.ok)
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.timeout.connect(self.refresh)
        for signal in [self.text.textChanged,self.font.currentFontChanged,self.align.currentIndexChanged,
                       self.bold.toggled]+[w.valueChanged for w in self.spins.values()]:
            signal.connect(lambda *args:self.timer.start(90))
        self.presets.activated.connect(self.use_preset)
        self.entries=[]
        try:
            self.initial,self.entries=read_presets(store)
            self.presets.addItems([d["name"] for d in self.entries])
        except (OSError,ValueError,RecursionError):
            manage.setEnabled(False)
            save.setEnabled(False);self.presets.setPlaceholderText(L('Unreadable library'))
        self.presets.setCurrentIndex(-1)
        self.populate(decode(layer.path) if layer else DEFAULT,layer.opacity if layer else 100,layer.angle if layer else 0)
        self.text.setFocus()

    def populate(self,style,opacity,angle):
        self.text.setPlainText(style["text"])
        self.font.setCurrentFont(QFont(style["font"]))
        self.bold.setChecked(style["bold"])
        self.align.setCurrentIndex(["left","center","right"].index(style["align"]))
        for key in self.buttons:self.color(key,style[key])
        for k,v in dict(size=style["size"],outline=style["outline"],opacity=opacity,rotation=angle).items():
            self.spins[k].setValue(v if k=="outline" else int(v))
        self.refresh()

    def use_preset(self,i):
        d=self.entries[i]
        try:
            self.populate(*preset_values(d))
        except (TypeError,ValueError,KeyError):
            QMessageBox.warning(self,L('Preset'),L('Cannot read preset.'))

    def color(self,k,v):
        self.colors[k]=v
        self.buttons[k].setText(v)
        fg="black" if QColor(v).lightness()>135 else "white"
        self.buttons[k].setStyleSheet(f"background:{v};color:{fg}")
        self.timer.start(80)

    def pick(self,k):
        value=QColorDialog.getColor(QColor(self.colors[k]),self)
        if value.isValid():self.color(k,value.name())

    def values(self):
        style=dict(text=self.text.toPlainText(),font=self.font.currentFont().family(),bold=self.bold.isChecked(),
                   size=self.spins["size"].value(),outline=self.spins["outline"].value(),**self.colors,
                   align=["left","center","right"][self.align.currentIndex()])
        return style,self.spins["opacity"].value(),self.spins["rotation"].value()

    def refresh(self):
        style,opacity,angle=self.values()
        try:
            im=draw_text(style)
            pix=QPixmap.fromImage(im)
            if pix.width()>540 or pix.height()>140:
                pix=pix.scaled(540,140,Qt.KeepAspectRatio,Qt.SmoothTransformation)
            if angle:
                pix=pix.transformed(QTransform().rotate(angle),Qt.SmoothTransformation)
                if pix.width()>540 or pix.height()>140:
                    pix=pix.scaled(540,140,Qt.KeepAspectRatio,Qt.SmoothTransformation)
            surface=QPixmap(pix.size());surface.fill(Qt.transparent)
            p=QPainter(surface);p.setOpacity(opacity/100);p.drawPixmap(0,0,pix);p.end()
            self.preview.setPixmap(surface)
            self.ok.setEnabled(True)
            return True
        except (ValueError,MemoryError) as err:
            self.preview.setText(str(err));self.ok.setEnabled(False)
            return False

    def apply(self):
        if not commit_number(self):return False
        if self.refresh():self.accept()

    def manage_presets(self):
        try:manager=PresetManager(self,self.store)
        except (ValueError,OSError,RecursionError) as err:
            QMessageBox.warning(self,L('Preset'),str(err))
            return
        if manager.exec():
            self.initial,self.entries=manager.initial,manager.entries
            self.presets.clear()
            self.presets.addItems([d["name"] for d in self.entries])
            self.presets.setCurrentIndex(-1)
        manager.deleteLater()

    def save_preset(self):
        if not commit_number(self):return
        if not self.refresh():return
        name,ok=QInputDialog.getText(self,L('Save preset'),L('Name'))
        name=name.strip()
        if not ok or not name:return
        entries=self.entries.copy()
        idx=next((i for i,d in enumerate(entries) if d["name"].casefold()==name.casefold()),len(entries))
        style,opacity,angle=self.values()
        data=dict(style,name=name,opacity=round(opacity*255/100),rotation=angle)
        if idx<len(entries):
            if QMessageBox.question(self,L('Preset'),L('Replace existing preset?'),QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
            entries[idx]=data
        else:entries.append(data)
        try:
            self.initial=write_presets(self.store,self.initial,entries)
            self.entries=entries
            self.presets.clear();self.presets.addItems([d["name"] for d in entries])
            self.presets.setCurrentIndex(idx)
        except OSError as err:QMessageBox.warning(self,L('Preset'),str(err))

