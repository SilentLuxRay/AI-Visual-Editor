"""Selective import of 2.38 preferences. Only the four documented JSON files are read."""
import json,tempfile
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QFileDialog,
    QTreeWidget,QTreeWidgetItem,QMessageBox,QPlainTextEdit)
from lingue import L
from profilo_pubblicazione import BASE,link_key,write_file
from testi import preset_values

SET="settings.json"
PARAM="params_keep.json"
PRE="text_presets.json"
LINK="model_links.json"

def read(path):
    if path.is_symlink() or path.stat().st_size>8*1024*1024:
        raise ValueError(L("Unsupported settings file: {}",path.name))
    return path.read_bytes()

def parse(raw,name):
    try:
        data=json.loads(raw)
        if name==SET:
            if not isinstance(data,dict) or not isinstance(data.get("texts",{}),dict):raise ValueError
        elif name==PARAM:
            if not isinstance(data,dict) or type(data.get("enabled",True))!=bool or not isinstance(data.get("keep"),list):raise ValueError
            if not all(isinstance(v,str) for v in data["keep"]):raise ValueError
            data=dict(enabled=data.get("enabled",True),keep=data["keep"])
        else:
            if name==LINK and isinstance(data,dict):data=[dict(name=k,url=v) for k,v in data.items()]
            if not isinstance(data,list):raise ValueError
            for item in data:
                if not isinstance(item,dict) or not isinstance(item.get("name"),str) or not item["name"].strip():raise ValueError
                if name==LINK:
                    if not isinstance(item.get("url"),str):raise ValueError
                    url=QUrl(item["url"].strip(),QUrl.StrictMode)
                    if not url.isValid() or url.scheme() not in ("http","https") or not url.host():raise ValueError
                else:
                    style,opacity,angle=preset_values(item)
                    if not isinstance(style["text"],str) or len(style["text"])>2000:raise ValueError
                    if not isinstance(style["font"],str) or type(style["bold"])!=bool:raise ValueError
                    if style["align"] not in ("left","center","right") or not all(isinstance(style[k],str) and QColor.isValidColorName(style[k]) for k in ("color","stroke")):raise ValueError
                    if (type(style["size"])!=int or not 8<=style["size"]<=600 or not 0<=style["outline"]<=50
                        or not 0<=opacity<=100 or type(angle)!=int or not -360<=angle<=360):raise ValueError
        return data
    except (TypeError,KeyError,ValueError,RecursionError,OverflowError):
        raise ValueError(L("Invalid settings file: {}",name)) from None

@dataclass
class Change:
    file:str
    key:object
    title:str
    old:object
    new:object

class ImportPlan:
    def __init__(self,source,target=BASE):
        self.target=Path(target)
        source=Path(source)
        if source.resolve()==self.target.resolve():raise ValueError(L("Choose the 2.38 folder, not the current profile."))
        self.files={}
        self.changes=[]
        self.skipped=[]
        self.original={}
        for name in (SET,PARAM,PRE,LINK):
            file=self.target/name
            self.original[name]=read(file) if file.exists() else None
        settings=parse(self.original[SET] if self.original[SET] is not None else b'{}',SET)
        self.files[SET]=settings
        valid=0
        for name in (SET,PARAM,PRE,LINK):
            if not (source/name).is_file():continue
            try:
                incoming=parse(read(source/name),name)
                changes=self.compare(name,incoming,settings)
            except (OSError,ValueError):
                self.skipped.append(name)
                continue
            self.changes.extend(changes)
            valid+=1
        if not valid:raise ValueError(L("No readable 2.38 settings found in this folder."))

    def compare(self,name,data,settings):
        changes=[]
        def add(key,title,old,new):
            if old!=new:changes.append(Change(SET,key,title,old,new))
        if name==SET:
            for key,title in [("ignore_tags",L("Excluded tags")),("ignore_loras",L("Excluded LoRAs")),
                              ("copyright",L("Copyright")),("footer_note",L("TXT footer"))]:
                if key not in data.get("texts",{}):continue
                value=data["texts"][key]
                if not isinstance(value,str):raise ValueError
                add(("texts",key),title,settings.get("texts",{}).get(key),value)
            for key,title in [("sdnext_mode","SD.Next"),("custom_links",L("Custom links")),
                              ("civitai_links","Civitai"),("optimize_png",L("Optimize PNG files"))]:
                if key not in data:continue
                if type(data[key])!=bool:raise ValueError
                add(key,title,settings.get(key,key!="sdnext_mode"),data[key])
        elif name==PARAM:
            current=settings.get("publication_params")
            if current is None and self.original[PARAM] is not None:current=parse(self.original[PARAM],PARAM)
            add("publication_params",L("Saved parameter set"),current,data)
        else:
            entries=parse(self.original[name] if self.original[name] is not None else b"[]",name)
            self.files[name]=entries
            keyfn=link_key if name==LINK else lambda v:v.strip().casefold()
            index={keyfn(item["name"]):i for i,item in enumerate(entries)}
            seen=set()
            for item in data:
                key=keyfn(item["name"])
                if not key or key in seen:raise ValueError
                seen.add(key)
                i=index.get(key)
                old=entries[i] if i is not None else None
                if item!=old:
                    title=L("Link: {}",item["name"]) if name==LINK else L("Preset: {}",item["name"])
                    changes.append(Change(name,i,title,old,item))
        return changes

    def apply(self,indices):
        changed={}
        for i in sorted(set(indices)):
            change=self.changes[i]
            name,key=change.file,change.key
            if name not in changed:changed[name]=deepcopy(self.files[name])
            doc=changed[name]
            if key is None:doc.append(change.new)
            elif isinstance(key,tuple):doc.setdefault(key[0],{})[key[1]]=change.new
            else:doc[key]=change.new
        if not changed:return None
        def verify(name):
            path=self.target/name
            if path.is_symlink() or (read(path) if path.exists() else None)!=self.original[name]:
                raise ValueError(L("Profile changed on disk. Reopen it before saving."))
        for name in changed:verify(name)
        if SET in changed:verify(PARAM)
        parent=self.target/"backups"
        parent.mkdir(parents=True,exist_ok=True)
        backup=Path(tempfile.mkdtemp(prefix=datetime.now().strftime("pre-238-%Y%m%d-%H%M%S-"),dir=parent))
        for name in changed:
            if self.original[name] is not None:write_file(backup/name,self.original[name])
        written={}
        try:
            for name,doc in changed.items():
                raw=json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False).encode("utf8")
                verify(name)
                write_file(self.target/name,raw)
                written[name]=raw
        except (ValueError,OSError) as exc:
            failed=False
            for name,raw in written.items():
                path=self.target/name
                try:
                    if read(path)!=raw:failed=True
                    elif self.original[name] is None:path.unlink()
                    else:write_file(path,self.original[name])
                except (ValueError,OSError):failed=True
            if failed:raise OSError(L("Incomplete recovery. Backup: {}",backup)) from exc
            raise
        return backup

class ImportDialog(QDialog):
    def __init__(self,parent,plan):
        super().__init__(parent)
        self.plan=plan
        self.setWindowTitle(L("Import from 2.38…"))
        self.resize(720,540)
        layout=QVBoxLayout(self)
        info=QLabel(L("Only differences are listed. Select replacements manually. Existing files will be backed up.") if plan.changes else L("No differences in compatible settings."))
        info.setWordWrap(True)
        layout.addWidget(info)
        if plan.skipped:
            layout.addWidget(QLabel(L("Skipped files: {}",", ".join(plan.skipped))))
        self.tree=QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setHeaderLabels([L("Setting"),L("Action")])
        self.tree.setColumnWidth(0,460)
        layout.addWidget(self.tree,2)
        for c in plan.changes:
            item=QTreeWidgetItem(self.tree,[c.title,L("Add") if c.old is None else L("Replace")])
            item.setCheckState(0,Qt.Checked if c.old is None else Qt.Unchecked)
        boxes=QHBoxLayout()
        layout.addLayout(boxes,1)
        self.views=[]
        for title in [L("Current profile"),"2.38"]:
            column=QVBoxLayout()
            boxes.addLayout(column)
            column.addWidget(QLabel(title))
            view=QPlainTextEdit()
            view.setReadOnly(True)
            column.addWidget(view)
            self.views.append(view)
        row=QHBoxLayout()
        layout.addLayout(row)
        row.addStretch()
        cancel=QPushButton(L("Cancel"))
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.submit=QPushButton()
        self.submit.clicked.connect(self.save)
        row.addWidget(self.submit)
        self.tree.currentItemChanged.connect(self.preview)
        self.tree.itemChanged.connect(self.refresh)
        if plan.changes:self.tree.setCurrentItem(self.tree.topLevelItem(0))
        self.refresh()

    def preview(self,item):
        if item is None:return
        c=self.plan.changes[self.tree.indexOfTopLevelItem(item)]
        for view,value in zip(self.views,(c.old,c.new)):
            view.setPlainText("—" if value is None else value if isinstance(value,str) else json.dumps(value,ensure_ascii=False,indent=2))

    def refresh(self):
        self.selected=[i for i in range(len(self.plan.changes)) if self.tree.topLevelItem(i).checkState(0)==Qt.Checked]
        self.submit.setEnabled(bool(self.selected))
        self.submit.setText(L("Import ({})",len(self.selected)))

    def save(self):
        try:self.backup=self.plan.apply(self.selected)
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,self.windowTitle(),str(exc))
            return
        self.accept()
