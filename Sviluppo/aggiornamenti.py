"""Signed component feeds. No code from a package runs during verification."""
import base64, hashlib, io, json, os, re, tempfile, urllib.request, zipfile
from pathlib import Path
from urllib.parse import urlsplit
from SDK.contract import check, validate, unique
from dataclasses import dataclass

ROOT=Path(__file__).resolve().parent
OFFICIAL={'core','io.github.silentluxray.manga','io.github.silentluxray.media','lang.it'}
# Configure only for release builds. Never fetch the trust key from the feed.
FEED=("", "")
LIMIT=32*1024*1024

from avvia_update import require,atomic,safe,recover

def version(s):
    require(isinstance(s,str) and re.fullmatch(r"[0-9]{1,8}\.[0-9]{1,8}\.[0-9]{1,8}",s))
    return tuple(map(int,s.split(".")))

def https(url):
    u=urlsplit(url)
    require(u.scheme=="https" and u.hostname and not u.username and not u.password)
    return url

class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return super().redirect_request(req,fp,code,msg,headers,https(newurl))

def fetch(url,limit):
    with urllib.request.build_opener(Redirect()).open(https(url),timeout=12) as res:
        data=res.read(limit+1)
        require(len(data)<=limit)
        return data

def encode(data):
    return json.dumps(data,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

@dataclass(frozen=True)
class Component:
    id:str
    name:str
    version:str
    url:str
    key:str
    digest:str=""
    @property
    def official(self):return self.id in OFFICIAL
    @property
    def permission(self):
        return "updates/trust/"+hashlib.sha256(encode([self.id,self.url,self.key])).hexdigest()

def inventory(root=ROOT):
    v=root/"core.version"
    result=[Component("core","AI Visual Editor",v.read_text().strip() if v.exists() else "3.0.0",*FEED)]
    for p in sorted((root/"plugins").glob("*/plugin.json")):
        try:
            m,digest=validate(p.parent)
            source=FEED if m["id"] in OFFICIAL else (m.get("update_url",""),m.get("update_key",""))
            require(all(isinstance(x,str) for x in source))
            result.append(Component(m["id"],m["name"],m["version"],*source,digest))
        except Exception:continue
    for p in sorted((root/"languages").glob("*/core.json")):
        try:
            m=json.loads(p.read_bytes())
            code=p.parent.name
            require(re.fullmatch("[a-zA-Z0-9_-]+",code) and m["language"]==code)
            key="lang."+code
            source=FEED if key in OFFICIAL else (m.get("update_url",""),m.get("update_key",""))
            require(all(isinstance(x,str) for x in (*source,m["name"])))
            ver=m.get("version","0.1.0")
            version(ver)
            result.append(Component(key,m["name"],ver,*source))
        except Exception:continue
    return result

def verify(c,entry,core):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    payload=entry["release"]
    key=Ed25519PublicKey.from_public_bytes(base64.b64decode(c.key,validate=True))
    key.verify(base64.b64decode(entry["signature"],validate=True),encode(payload))
    require(payload["id"]==c.id and payload["api"]==1)
    require(version(payload["min_core"])<=version(core)<version(payload["max_core"]))
    https(payload["url"])
    require(re.fullmatch("[a-f0-9]{64}",payload["sha256"]))
    return version(payload["version"])>version(c.version)

def discover(items,allowed,get=fetch):
    cache={}
    for c in items:
        if not c.url or not c.key or not (c.official or c.permission in allowed):continue
        try:
            if c.url not in cache:
                cache[c.url]={}
                cache[c.url]=json.loads(get(c.url,512000),object_pairs_hook=unique)
            entry=cache[c.url][c.id]
            yield c,entry if verify(c,entry,items[0].version) else None,False
        except Exception:
            yield c,None,True

def package(root,c,entry,data,core):
    require(verify(c,entry,core))
    r=entry["release"]
    require(len(data)<=LIMIT and hashlib.sha256(data).hexdigest()==r["sha256"])
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names=z.namelist()
        require(0<len(names)<=200 and len(set(n.lower() for n in names))==len(names))
        require(sum(i.file_size for i in z.infolist())<=LIMIT)
        require(all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.(py|json)",n) for n in names))
        files={n:z.read(n) for n in names}
    if c.id=="core":
        require("editor.py" in files and "avvia_update.py" not in files)
        require(b"from avvia_update import start" in files["editor.py"] and b"_ave_ready()" in files["editor.py"])
        for n,b in files.items():
            require(re.fullmatch("[a-z][a-z0-9_]*[.]py",n) and not n.startswith("test_"))
            compile(b,n,"exec")
        files["core.version"]=r["version"].encode()
        return files
    if not c.digest:
        code=c.id[5:]
        require("core.json" in files)
        for n,b in files.items():
            require(n.endswith(".json") and len(b)<=2000000)
            m=json.loads(b,object_pairs_hook=unique)
            require(m["language"]==code and m["component"]==n[:-5] and isinstance(m["translations"],dict))
            require(all(isinstance(k,str) and isinstance(v,str) for k,v in m["translations"].items()))
        m=json.loads(files["core.json"])
        require(m["version"]==r["version"] and isinstance(m["name"],str))
        prefix="languages/"+code+"/"
    else:
        folder=root/"plugins"/c.id
        old,digest=validate(folder)
        require(c.digest==digest)
        script="workspace.py" if old["kind"]=="workspace" else "reader.py"
        require(set(files)=={"plugin.json",script})
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/c.id
            d.mkdir()
            for n,b in files.items():(d/n).write_bytes(b)
            m=check(d)
            _,new_digest=validate(d)
            require(m["version"]==r["version"])
        prefix="plugins/"+c.id+"/"
    if not c.official:
        require((m.get("update_url"),m.get("update_key"))==(c.url,c.key))
    result={prefix+n:b for n,b in files.items()}
    enabled=root/"abilitati.json"
    if c.digest and enabled.exists():
        state=json.loads(enabled.read_bytes())
        if state.get(c.id)==c.digest:
            state[c.id]=new_digest
            result["abilitati.json"]=encode(state)
    return result

def stage(root,c,entry,core,get=fetch):
    require(verify(c,entry,core))
    data=get(entry["release"]["url"],LIMIT)
    package(root,c,entry,data,core)
    pending=root/".updates"/"pending"
    require(pending.resolve()==pending.absolute())
    atomic(pending/(c.id+".json"),encode(dict(entry=entry,digest=c.digest,permission=c.permission,
        data=base64.b64encode(data).decode())))

def install(root,allowed):
    base=root/".updates"
    if recover(root):return "recovered"
    pending=base/"pending"
    require(pending.resolve()==pending.absolute())
    queued=sorted(pending.glob("*.json"))
    if not queued:return ""
    items=inventory(root)
    changes={}
    try:
        for path in queued:
            require(path.stat().st_size<=2*LIMIT)
            c=next(x for x in items if x.id==path.stem)
            doc=json.loads(path.read_bytes(),object_pairs_hook=unique)
            require((c.official or c.permission in allowed) and doc["permission"]==c.permission and doc["digest"]==c.digest)
            files=package(root,c,doc["entry"],base64.b64decode(doc["data"],validate=True),items[0].version)
            if "abilitati.json" in files and "abilitati.json" in changes:
                state=json.loads(changes["abilitati.json"])
                state[c.id]=json.loads(files["abilitati.json"])[c.id]
                files["abilitati.json"]=encode(state)
            changes.update(files)
        future=changes.get("core.version",items[0].version.encode()).decode()
        for path in queued:
            r=json.loads(path.read_bytes())["entry"]["release"]
            if r["id"]!="core":require(version(r["min_core"])<=version(future)<version(r["max_core"]))
        backup=Path(tempfile.mkdtemp(dir=base,prefix="backup-"))
        originals={}
        for name in changes:
            target=safe(root,name)
            originals[name]=target.exists()
            if target.exists():atomic(backup/name,target.read_bytes())
        atomic(base/"transaction.json",encode(dict(folder=backup.name,files=originals)))
        for name,data in changes.items():
            dest=safe(root,name)
            atomic(dest,data)
            if dest.suffix==".py":
                from importlib.util import cache_from_source
                Path(cache_from_source(str(dest))).unlink(missing_ok=True)
        for path in queued:path.unlink()
        return "installed"
    except Exception:
        recover(root)
        for path in queued:
            if path.exists():path.replace(path.with_suffix(".failed"))
        return "failed"

def commit(root):
    (root/".updates"/"transaction.json").unlink(missing_ok=True)

def permissions(settings):
    return {k for k in settings.allKeys() if k.startswith("updates/trust/") and settings.value(k,False,type=bool)}
