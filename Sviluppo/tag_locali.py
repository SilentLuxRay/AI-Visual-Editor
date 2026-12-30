from lingue import L
import json,re,html,unicodedata
from percorsi import encode_path
from collections import Counter
from pathlib import Path
from PySide6.QtCore import Qt,QSaveFile,QIODevice
from PySide6.QtWidgets import (QApplication,QDialog,QLabel,QLineEdit,QPlainTextEdit,QPushButton,
    QVBoxLayout,QHBoxLayout,QTextBrowser,QMessageBox,QTabWidget,QWidget,QScrollArea,QGridLayout)

def tag_key(value):
    # Use one spelling for comparisons, local search and publication.
    value=unicodedata.normalize("NFC",value.casefold())
    value=value.replace("\u200b","").replace("\ufeff","").strip()
    # A pasted Forge weight and the corresponding suggestion must compare alike.
    weighted=re.fullmatch(r"\(([^()]+):[+-]?(?:\d+\.?\d*|\.\d+)\)",value)
    if weighted:value=weighted[1].strip()
    value=re.sub(r"^(?:#\s*)+","",value)
    return re.sub(r"[\s_]+","_",value)

def search_key(tag):
    # Only for matching normalized tags. Preserve spelling for storage and copying.
    return tag.replace("_","")

def tags(text):
    return list(dict.fromkeys(t for x in re.split(r"[,;\r\n\u3001\uff0c\uff1b]",text)
                               if (t:=tag_key(x))))

def public(text,private):
    hidden=set(tags(private))
    return [t for t in tags(text) if t not in hidden]

_POSITIVE=re.compile(r"(?im)^[ \t]*(?:positive[ _]+prompt|prompt[ _]+positivo)[ \t]*:[ \t]*")
_END=re.compile(r"(?im)^[ \t]*(?:(?:negative[ _]+prompt|prompt[ _]+negativo|parameters|parametri|models|modelli|loras?|steps|workflow comfyui|prompt api comfyui|comfyui workflow)[ \t]*:|---[ \t]*$|#\d+[ \t]*$)")
_RAW=re.compile(r"(?im)^[ \t]*(?:negative[ _]+prompt[ \t]*:|steps[ \t]*:[ \t]*\d+)")

def positive_tags(text,embedded=False):
    """Read labelled reports, numbered collage blocks, or Forge generation parameters."""
    text=text.replace("\r\n","\n").replace("\r","\n").lstrip("\ufeff \t\n")
    prompts=[]
    # Only an explicit positive section can reopen a numbered collage block.
    for block in re.split(r"(?m)^[ \t]*#\d+[ \t]*$",text) if not embedded else [text]:
        header=_POSITIVE.search(block)
        if header:
            raw=block[header.end():]
        elif embedded or (_RAW.search(block) and not re.search(r"(?im)^[ \t]*(?:parameters|models|workflow comfyui|prompt api comfyui):",block)):
            raw=block
        else:
            continue
        raw=_END.split(raw,1)[0]
        raw=re.split(r"(?i)\bnegative[ _]+prompt[ \t]*:",raw,maxsplit=1)[0]
        raw=re.sub(r"<[^>\n]*>","",raw).strip()
        if raw and raw.casefold() not in ("none","no metadata found."):
            prompts.append(raw)
    return tags("\n".join(prompts))[:160]


def prompt_tags(path):
    if not path:return []
    with path.open(encoding="utf-8-sig") as f:text=f.read(256000)
    return positive_tags(text)


def image_prompt_tags(path):
    if not path or path.suffix.lower() not in (".png",".jpg",".jpeg",".webp") or path.is_symlink():
        return []
    from PIL import Image
    try:
        # Read headers only, without decoding the image for each gallery entry.
        with Image.open(path,formats=["PNG","JPEG","WEBP"]) as im:
            fields={key.casefold():value for key,value in im.info.items() if isinstance(key,str)}
            raw=fields.get("parameters") or fields.get("positive_prompt") or fields.get("positive prompt")
            if not raw and "exif" in fields:
                raw=im.getexif().get_ifd(34665).get(37510)
                if isinstance(raw,bytes):
                    if raw.startswith(b"UNICODE\0"):
                        data=raw[8:]
                        raw=data.decode("utf-16" if data.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-16-be")
                    else:
                        raw=raw.removeprefix(b"ASCII\0\0\0").decode("utf8")
                if not isinstance(raw,str) or not (_RAW.search(raw) or _POSITIVE.search(raw)):return []
            if isinstance(raw,bytes):raw=raw.decode("utf8")
            if isinstance(raw,str):return positive_tags(raw[:256000].strip("\x00"),embedded=True)
    except (OSError,ValueError,TypeError,SyntaxError,KeyError,AttributeError,Image.DecompressionBombError):
        pass
    return []

class Archive:
    def __init__(self,path):
        self.path=path
        self.original=path.read_bytes() if path.exists() else None
        self.data=json.loads(self.original) if self.original is not None else {}
        if not isinstance(self.data,dict) or not all(isinstance(pair,list) and len(pair)==2 and
            all(isinstance(group,list) and all(isinstance(v,str) for v in group) for group in pair)
            for pair in self.data.values()):raise ValueError(L('Invalid tag library.'))
        converted={encode_path(k):v for k,v in self.data.items()}
        if len(converted)!=len(self.data):raise ValueError(L('Duplicate tag paths.'))
        self.changed=converted!=self.data
        self.data=converted
        self.normalized={}
    def migrate(self):
        if self.changed:self.write(self.data)
    def get(self,path):
        key=encode_path(path)
        if key not in self.data:return [[],[]]
        if key not in self.normalized:
            a,b=self.data[key]
            private=", ".join(b)
            self.normalized[key]=[public(", ".join(a),private),tags(private)]
        return self.normalized[key]
    def save(self,path,text,private):
        data=self.data.copy()
        pair=[public(text,private),tags(private)]
        if any(pair):data[encode_path(path)]=pair
        else:data.pop(encode_path(path),None)
        self.write(data)
    def write(self,data):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        if (self.path.read_bytes() if self.path.exists() else None)!=self.original:
            raise ValueError(L('Library changed in another window. Refresh the gallery.'))
        raw=json.dumps(data,ensure_ascii=False).encode()
        out=QSaveFile(str(self.path))
        if not out.open(QIODevice.WriteOnly) or out.write(raw)!=len(raw) or not out.commit():
            raise OSError(L('Could not save tags.'))
        self.data,self.original=data,raw
        self.normalized.clear()
        self.changed=False

class Cloud(QTextBrowser):
    def __init__(self,choose):
        super().__init__()
        self.setOpenLinks(False)
        self.anchorClicked.connect(lambda link:choose(self.values[int(link.toString())]))
    def display(self,counts):
        self.values=list(counts)
        maximum=max(counts.values(),default=1) or 1
        self.setHtml(" &nbsp; ".join(
          f'<a style="color:#71dfcc;text-decoration:none;font-size:{13+int(9*(n/maximum)**.5) if n else 14}px" href="{i}">{html.escape(tag)}</a> <span style="color:#99abc1">{n or ""}</span>'
          for i,(tag,n) in enumerate(counts.items())) or L('No tags available.'))

class PromptPanel(QWidget):
    """Native controls keep the prompt readable independently of the HTML palette."""
    def __init__(self,choose):
        super().__init__()
        self.choose=choose
        self.values=[]
        self.buttons=[]
        outer=QVBoxLayout(self)
        row=QHBoxLayout()
        self.source=QLabel()
        self.source.setTextFormat(Qt.PlainText)
        row.addWidget(self.source,1)
        self.refresh=QPushButton(L("Read prompt again"))
        self.refresh.setAutoDefault(False)
        row.addWidget(self.refresh)
        outer.addLayout(row)
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.content=QWidget()
        self.grid=QGridLayout(self.content)
        self.grid.setAlignment(Qt.AlignLeft|Qt.AlignTop)
        self.grid.setSpacing(6)
        self.scroll.setWidget(self.content)
        outer.addWidget(self.scroll,1)
        self.message=QLabel()
        self.message.setWordWrap(True)
        outer.addWidget(self.message)
        self.content.setStyleSheet("""
            QPushButton {color:#81e7d2; background:#203943; border:1px solid #335459;
                         padding:5px 9px; border-radius:6px; text-align:left}
            QPushButton:hover {background:#315462}
            QPushButton:checked {background:#76e1cc; color:#10262d}
        """)

    def display(self,values,empty):
        self.values=values
        for button in self.buttons:
            self.grid.removeWidget(button)
            button.hide()
            button.deleteLater()
        self.buttons=[]
        self.message.setText(empty)
        self.message.setVisible(not values)
        self.scroll.setVisible(bool(values))
        for tag in values:
            button=QPushButton(self.content)
            button.setAutoDefault(False)
            button.setCheckable(True)
            button.setAccessibleName(tag)
            button.setToolTip(html.escape(tag))
            button.clicked.connect(lambda checked=False,value=tag:self.choose(value))
            self.buttons.append(button)
        self.arrange()

    def mark(self,selected):
        for button,tag in zip(self.buttons,self.values):
            button.setChecked(tag in selected)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.arrange()

    def arrange(self):
        if not self.buttons:return
        while self.grid.count():self.grid.takeAt(0)
        width=max(96,self.scroll.width()-48)
        columns=max(1,min(5,width//165))
        cell=(width-(columns-1)*6)//columns
        for i,(tag,button) in enumerate(zip(self.values,self.buttons)):
            button.setFixedWidth(cell)
            button.setText(button.fontMetrics().elidedText(tag,Qt.ElideRight,cell-26).replace("&","&&"))
            self.grid.addWidget(button,i//columns,i%columns)
            button.show()

class TagDialog(QDialog):
    def __init__(self,parent,db,entry,entries):
        super().__init__(parent)
        self.db=db
        self.path=entry[0] if entry else None
        self.selected=None
        self.setWindowTitle(L('Tags · ')+self.path.name if entry else L('Filter by tag'))
        self.resize(690,570 if entry else 420)
        box=QVBoxLayout(self)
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
        counts=Counter()
        for e in entries:
            a,b=db.get(e[0])
            counts.update(dict.fromkeys(a if entry else a+b,1))
        if not entry:
            box.addWidget(QLabel(L('Local tags, including private tags · Select a tag to filter the gallery')))
            query=QLineEdit()
            query.setPlaceholderText(L('Search tags…'))
            box.addWidget(query)
            cloud=Cloud(self.filter_tag)
            box.addWidget(cloud)
            def update(text):
                term=search_key(tag_key(text))
                cloud.display({k:n for k,n in counts.most_common() if term in search_key(k) and (term or not text.strip())})
            query.textChanged.connect(update)
            update("")
            button(row(),L('Show all'),lambda:self.filter_tag(""))
            return
        a,b=db.get(self.path)
        box.addWidget(QLabel(L('Public tags · Separate with commas. Click a suggestion to add or remove it.')))
        self.pub=QPlainTextEdit(", ".join(a))
        self.pub.setMaximumHeight(90)
        box.addWidget(self.pub)
        self.private=QLineEdit(", ".join(b))
        self.private.setPlaceholderText(L('Private tags · Local search only'))
        box.addWidget(self.private)
        tabs=QTabWidget()
        tabs.setStyleSheet("QTabBar::tab {padding:8px 14px;background:#202b39;color:#bdcadd} QTabBar::tab:selected {color:#68dfcc;border-bottom:2px solid #68dfcc}")
        box.addWidget(tabs,1)
        self.local=Cloud(self.toggle)
        tabs.addTab(self.local,L('Frequent tags'))
        prompt=PromptPanel(self.toggle)
        tabs.addTab(prompt,L('Positive prompt'))
        candidates=[]
        empty=""
        frequent=counts.most_common()
        def mark():
            prompt.mark(set(self.chosen()))
        def suggestions():
            hidden=set(tags(self.private.text()))
            self.local.display({k:n for k,n in frequent if k not in hidden})
            if not frequent:self.local.setPlainText(L('Public tags appear here after you click Save tags.'))
            visible=[t for t in candidates if t not in hidden]
            prompt.display(visible,L("All suggestions are private.") if candidates else empty)
            mark()
            tabs.setTabText(1,L('Positive prompt ({})',len(visible)) if visible else L('Positive prompt'))
        def read_prompt():
            nonlocal candidates,empty
            candidates=[]
            txt=next((p for p in entry[4] if p.suffix.lower()==".txt" and p.is_file()),self.path.with_suffix(".txt"))
            if txt.is_file() and not txt.is_symlink():
                prompt.source.setText(L("Source: matching TXT"))
                prompt.source.setToolTip(html.escape(txt.name))
                try:
                    candidates=prompt_tags(txt)
                    empty=L('The TXT contains no recognizable positive prompt.')
                except (OSError,UnicodeError):empty=L('Cannot read TXT.')
            else:
                candidates=image_prompt_tags(self.path)
                prompt.source.setText(L("Source: image metadata") if candidates else L("No matching TXT"))
                prompt.source.setToolTip("")
                empty=L('No positive prompt in the image or matching TXT.')
            suggestions()
        prompt.refresh.clicked.connect(read_prompt)
        self.private.textChanged.connect(suggestions)
        self.pub.textChanged.connect(mark)
        read_prompt()
        tabs.setCurrentIndex(1 if prompt.values else 0)
        self.status=QLabel()
        box.addWidget(self.status)
        r=row()
        button(r,L('Copy all'),self.copy).setObjectName("primary")
        r.addStretch()
        button(r,L('Cancel'),self.reject)
        button(r,L('Save tags'),self.save)
        self.pub.textChanged.connect(self.update_count)
        self.private.textChanged.connect(self.update_count)
        self.update_count()

    def update_count(self):
        self.status.setText(L('{} tags to copy · Private tags take precedence and are excluded.', len(self.chosen())))

    def filter_tag(self,tag):
        self.selected=tag
        self.accept()

    def chosen(self):
        return public(self.pub.toPlainText(),self.private.text())

    def toggle(self,tag):
        current=tags(self.pub.toPlainText())
        for t in tags(tag):
            if t in current:current.remove(t)
            elif t not in tags(self.private.text()):current.append(t)
        self.pub.setPlainText(", ".join(current))

    def copy(self):
        chosen=self.chosen()
        if not chosen:
            self.status.setText(L('No public tags to copy. Clipboard unchanged.'))
            return
        QApplication.clipboard().setText(", ".join(chosen))
        self.status.setText(L('Copied {} public tags. Click Save tags to keep them in the gallery.', len(chosen)))

    def save(self):
        try:self.db.save(self.path,self.pub.toPlainText(),self.private.text())
        except (OSError,ValueError) as err:
            QMessageBox.warning(self,L('Tags not saved'),str(err))
            return
        self.accept()
