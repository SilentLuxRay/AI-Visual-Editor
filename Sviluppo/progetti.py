from lingue import L
"""Versioned project storage. Readers are never invoked by this module."""
import base64
import hashlib
import json

from pathlib import Path
from PySide6.QtCore import QIODevice, QSaveFile
from SDK.contract import unique, validate_id

LIMIT = 16 * 1024 * 1024

def invalid(value):
    raise ValueError(L('Invalid number'))

def parse(data, numbers=invalid):
    return json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique,
                      parse_constant=invalid, parse_float=numbers)

def read(path):
    with path.open("rb") as stream:
        raw = stream.read(LIMIT+1)
    if len(raw)>LIMIT:
        raise ValueError(L('File too large for the experimental format.'))
    return raw

def digest(raw):
    return hashlib.sha256(raw).digest()

def check(doc):
    if not isinstance(doc,dict) or doc.get("format")!="ave.project" or type(doc.get("version")) is not int or doc["version"]!=1:
        raise ValueError(L('Unsupported project format or version.'))
    if not isinstance(doc.get("title"),str) or not doc["title"].strip() or len(doc["title"])>160:
        raise ValueError(L('Enter a title of 1 to 160 characters.'))
    if not isinstance(doc.get("plugins"),dict) or not isinstance(doc.get("pages"),list):
        raise ValueError(L('Incomplete structure.'))
    for key,entry in doc["plugins"].items():
        if key!="generazione":
            validate_id(key)
        if not isinstance(entry,dict) or not isinstance(entry.get("version"),str) or not isinstance(entry.get("payload"),str):
            raise ValueError(L('Incomplete plugin block.'))
    for page in doc["pages"]:
        if not isinstance(page,dict) or not isinstance(page.get("source"),str):
            raise ValueError(L('Invalid page.'))
        raw = base64.b64decode(page["source"],validate=True)
        validate_page(raw)

def validate_page(raw):
    d=parse(raw,str)
    if not isinstance(d,dict) or not all(type(d.get(k)) is int and 300<=d[k]<=8000 for k in ("W","H")) or not isinstance(d.get("panels"),list) or not d["panels"] or not isinstance(d.get("bubbles"),list):
        raise ValueError(L('Not a preview JSON page.'))

class Project:
    def __init__(self):
        self.data=dict(format="ave.project",version=1,title="Nuovo progetto",pages=[],plugins={})
        self.path=None
        self.fingerprint=None

    @classmethod
    def open(cls,path):
        raw=read(Path(path))
        doc=parse(raw)
        check(doc)
        result=cls()
        result.data=doc
        result.path=Path(path).resolve()
        result.fingerprint=digest(raw)
        return result

    def add_page(self,path):
        raw=read(Path(path))
        validate_page(raw)
        self.data["pages"].append(dict(name=Path(path).name,source=base64.b64encode(raw).decode("ascii")))

    def extract_page(self,index,path):
        raw=base64.b64decode(self.data["pages"][index]["source"],validate=True)
        validate_page(raw)
        path=Path(path)
        if path.suffix.lower()!=".json" or path.exists():
            raise ValueError(L('Choose an unused JSON filename.'))
        out=QSaveFile(str(path))
        out.setDirectWriteFallback(False)
        if not out.open(QIODevice.WriteOnly) or out.write(raw)!=len(raw) or not out.commit():
            raise OSError(L('Extraction failed.'))

    def attach(self,reader,text):
        key=reader.folder.name
        if key in self.data["plugins"]:
            raise ValueError(L('This plugin already has a block. Previous content unchanged.'))
        self.data["plugins"][key]=dict(version=reader.version,payload=json.dumps({"report":text},ensure_ascii=False))

    def status(self,cat):
        current={r.folder.name:r for r in cat.items}
        for key,entry in self.data["plugins"].items():
            r=current.get(key)
            if not r: state="assente"
            elif r.issue: state="incompatibile"
            elif not cat.active(r): state="disattivato"
            elif r.version!=entry["version"]: state="versione diversa"
            else: state="attivo"
            yield key,state

    def save(self,path):
        path=Path(path).resolve()
        if path.suffix.lower()!=".aveproject":
            raise ValueError(L('Use the .aveproject extension'))
        check(self.data)
        buf=json.dumps(self.data,ensure_ascii=False,allow_nan=False,indent=2).encode("utf-8")
        if len(buf)>LIMIT:
            raise ValueError(L('Project exceeds the 16 MiB limit.'))
        if path==self.path:
            if not path.exists() or digest(read(path))!=self.fingerprint:
                raise ValueError(L('Original file changed. Save under a new name.'))
        elif path.exists():
            raise ValueError(L('Name already in use. Choose another.'))
        out=QSaveFile(str(path))
        out.setDirectWriteFallback(False)
        if not out.open(QIODevice.WriteOnly) or out.write(buf)!=len(buf) or not out.commit():
            raise OSError(L('Save failed.'))
        self.path=path
        self.fingerprint=digest(buf)



