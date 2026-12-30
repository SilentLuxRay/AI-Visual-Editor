from lingue import L
from percorsi import APP
"""Dati pubblici dei livelli ID e copyright."""
import json,re,subprocess
from datetime import date
from pathlib import Path
from motore import PYTHON
from testi import decode,encode

BASE=APP

def read_seed(source):
    try:
        p=subprocess.run([str(PYTHON),"-I","-B",str(BASE/"formato238.py")],
            input=json.dumps(dict(src=source,seed_only=True)).encode(),
            capture_output=True,timeout=10,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except subprocess.TimeoutExpired as e:
        raise ValueError(L('Reading seed timed out.')) from e
    if p.returncode:raise ValueError(L('Could not read seed.'))
    return json.loads(p.stdout)["seed"]

def copyright_default():
    try:
        value=json.loads((BASE/"profilo"/"settings.json").read_text("utf-8-sig"))["texts"]["copyright"]
        if isinstance(value,str) and value.strip():return value.strip()
    except (OSError,ValueError,TypeError,KeyError):pass
    return "© {YEAR} {NAME}"

def signature_name(path):
    """Nome pubblico condiviso da copyright, formatter ed esportazioni."""
    return Path(path).stem.partition("_")[0].strip()

def author(state):
    names={l.path for l in state.layers if l.role=="signature" and l.visible and l.opacity}
    return signature_name(next(iter(names))) if len(names)==1 else ""

def stamped(style,kind,value,state):
    if not isinstance(value,str) or not value.strip():raise ValueError(L('Enter a value.'))
    value=value.strip()
    if kind=="copyright":
        today=date.today()
        fields={"NAME":author(state) or "[firma mancante]","YEAR":str(today.year),"DATE":today.strftime("%d/%m/%Y")}
        text=re.sub(r"\{(NAME|YEAR|DATE)\}",lambda m:fields[m[1]],value)
    elif kind in ("seed","manual"):
        if not re.fullmatch(r"[\w-]{1,64}",value) or (kind=="seed" and not value.isdecimal()):
            raise ValueError(L('Invalid ID. Use 1 to 64 letters, numbers, hyphens or underscores.'))
        text="ID: "+value
    else:raise ValueError(L('Unknown dynamic text type.'))
    return encode(dict(style,stamp=kind,template=value,text=text))

def stamp_info(layer):
    if layer.role=="text":
        style=decode(layer.path)
        if "stamp" in style:return style
    return None
