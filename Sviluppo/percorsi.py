"""Percorsi portabili, indipendenti dalla directory di lavoro."""
import sys
from pathlib import Path

FROZEN=getattr(sys,"frozen",False)
APP=Path(sys.executable if FROZEN else __file__).resolve().parent
# La preview condivide Output e runtime con il progetto che contiene Sviluppo.
ROOT=APP.parent if not FROZEN and APP.name=="Sviluppo" and (APP.parent/"pulizia.py").is_file() else APP
OUTPUT=ROOT/"Output"

CLEAN={
    "settings.json":{"texts":dict(ignore_tags="",ignore_loras="",copyright="",footer_note="")},
    "params_keep.json":{"enabled":True,"keep":["Steps","Sampler","CFG scale","Seed","Size"]},
    "model_links.json":[],
    "text_presets.json":[]
}

def initialize_profile(folder):
    """Fill missing defaults without replacing existing user data."""
    import json
    folder.mkdir(parents=True,exist_ok=True)
    for name,value in CLEAN.items():
        path=folder/name
        if path.exists():continue
        try:
            with path.open("x",encoding="utf8") as out:
                json.dump(value,out,indent=2)
        except FileExistsError:
            continue

def encode_path(value):
    if not value:return ""
    p=Path(value)
    for token,base in (("OUTPUT",OUTPUT),("APP",APP)):
        if p.is_relative_to(base) and ".." not in p.parts:
            return token+":"+p.relative_to(base).as_posix()
    return str(value)

def decode_path(value):
    for token,base in (("OUTPUT:",OUTPUT),("APP:",APP)):
        if isinstance(value,str) and value.startswith(token):
            rel=Path(value[len(token):])
            if rel.anchor or ".." in rel.parts or any(":" in part for part in rel.parts):
                raise ValueError("Percorso relativo non valido.")
            return str(base/rel)
    return value

def migrate(settings):
    for key in ("output/root","media/root","export/folder","firme/libreria","firme/ultima",
                "firme/cartella","cornici/frames","cornici/shapes","cornici/masks"):
        value=settings.value(key)
        if isinstance(value,str) and value and Path(value).is_absolute():
            portable=encode_path(value)
            if portable!=value:settings.setValue(key,portable)
    settings.sync()

def canvas_paths(data,convert):
    if not isinstance(data,dict) or not isinstance(data.get("layers"),list):return data
    layers=[]
    for layer in data["layers"]:
        if not isinstance(layer,dict):raise ValueError("Livello non valido.")
        row=layer.copy()
        for key in ("path","mask","texture"):
            if key=="path" and row.get("role")=="text":continue
            if row.get(key):
                if not isinstance(row[key],str):raise ValueError("Percorso non valido.")
                row[key]=convert(row[key])
        layers.append(row)
    result=dict(data,layers=layers)
    if result.get("source"):result["source"]=convert(result["source"])
    return result
