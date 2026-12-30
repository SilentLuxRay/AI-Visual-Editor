"""AI Visual Editor reader contract. Standard library only, Python 3.10+."""
import ast
import hashlib
import json
import re
import stat
from pathlib import Path

class FolderMismatch(ValueError):
    def __init__(self,expected):
        self.expected=expected
        super().__init__("Expected plugin folder: "+expected)


class Incompatible(ValueError):
    pass

def unique(items):
    result = {}
    for key,value in items:
        if key in result:
            raise ValueError("Duplicate JSON key: " + key)
        result[key] = value
    return result

def validate_id(key):
    parts = key.split(".")
    reserved = {"con","prn","aux","nul"} | {f"{x}{n}" for x in ("com","lpt") for n in range(1,10)}
    if (len(key)>120 or len(parts)<3 or
            any(not re.fullmatch("[a-z][a-z0-9_]{0,47}",x) or x in reserved for x in parts)):
        raise ValueError("Use a lowercase reverse-domain ID such as io.github.alice.dimensions")

def validate(folder, legacy=False):
    folder = Path(folder)
    manifest=folder/"plugin.json"
    workspace=(folder/"workspace.py").exists()
    script=folder/("workspace.py" if workspace else "reader.py")
    if workspace and (folder/"reader.py").exists():raise ValueError("Ambiguous plugin")
    for p in (folder,manifest,script):
        info=p.lstat()
        if p.is_symlink() or getattr(info,"st_file_attributes",0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError("Links and reparse points are not supported")
    if manifest.stat().st_size>8192 or script.stat().st_size>1000000:
        raise ValueError("Size limit exceeded")
    data,code=manifest.read_bytes(),script.read_bytes()
    m=json.loads(data.decode("utf-8-sig"),object_pairs_hook=unique)
    if isinstance(m,dict) and isinstance(m.get("id"),str) and m["id"]!=folder.name:
        validate_id(m["id"])
        raise FolderMismatch(m["id"])
    if not isinstance(m,dict) or m.get("id")!=folder.name:
        raise ValueError("Folder name must equal manifest id")
    if type(m.get("api")) is not int or m["api"]!=1:
        raise Incompatible("Unsupported API version")
    old=legacy and re.fullmatch("[a-z][a-z0-9_]{0,47}",folder.name)
    if not old:validate_id(folder.name)
    extensions=m.get("project_extensions",[])
    if (not isinstance(extensions,list) or len(extensions)>8 or (extensions and not workspace)
        or any(not isinstance(x,str) or not re.fullmatch(r"[.][a-z][a-z0-9]{0,20}",x)
               or x in (".aveproject",".avegrid") for x in extensions)
        or len(set(extensions))!=len(extensions)):
        raise ValueError("Invalid project_extensions")
    if workspace:
        if old or m.get("kind")!="workspace":raise ValueError("Expected workspace")
        tree=ast.parse(code.decode("utf-8-sig"),feature_version=(3,10))
        if not any(isinstance(n,ast.FunctionDef) and n.name=="create_workspace" for n in tree.body):
            raise ValueError("Missing create_workspace(host)")
    elif m.get("kind","image_reader" if old else None)!="image_reader":
        raise ValueError("Expected kind image_reader")
    description=m.get("description","")
    if not isinstance(description,str) or len(description)>500 or not description.isprintable():
        raise ValueError("Invalid description")
    for field in (["name"] if old else ["name","author"]):
        value=m.get(field)
        if not isinstance(value,str) or not value.strip() or len(value)>60 or not value.isprintable():
            raise ValueError("Invalid "+field)
    if not isinstance(m.get("version"),str) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",m["version"]):
        raise ValueError("Expected version X.Y.Z")
    if not code.strip() or b"\0" in code:
        raise ValueError("Empty or invalid reader")
    return m,hashlib.sha256(data+b"\0"+code).hexdigest()

def check(folder):
    m,_=validate(folder)
    source=(Path(folder)/("workspace.py" if m.get("kind")=="workspace" else "reader.py")).read_text("utf-8-sig")
    ast.parse(source,feature_version=(3,10))
    return m


def validate_catalog(name,data,pid):
    match=re.fullmatch(r"languages/([a-z]{2,3}(?:-[a-zA-Z0-9]{2,8})?)/"+re.escape(pid)+r"\.json",name)
    if not match or match[1]=="en" or match[1] in ("con","prn","aux","nul"):
        raise ValueError("Invalid catalog path")
    doc=json.loads(data.decode("utf-8-sig"),object_pairs_hook=unique)
    if (len(data)>2000000 or not isinstance(doc,dict) or doc.get("component")!=pid
            or doc.get("language")!=match[1] or not isinstance(doc.get("translations"),dict)):
        raise ValueError("Invalid catalog: "+name)
    tokens=lambda text:sorted(re.findall(r"\{[^{}]*\}",text))
    for k,v in doc["translations"].items():
        if (not isinstance(v,str) or len(v)>4096 or "<" in v or "\0" in v
                or (v.strip() and tokens(k)!=tokens(v))):
            raise ValueError("Invalid translation: "+k[:100])
    return match[1]
