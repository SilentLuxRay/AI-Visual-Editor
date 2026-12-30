"""Stable recovery entry point. Not part of downloadable code packages."""
import json,os,re,tempfile
from pathlib import Path

def require(ok):
    if not ok: raise ValueError("Invalid or incompatible update")

def atomic(path,data):
    path.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)

def safe(root,name):
    require(re.fullmatch(r"(?:[a-z][a-z0-9_]*\.py|core\.version|abilitati\.json|plugins/[a-z0-9_.]+/(?:plugin\.json|workspace\.py|reader\.py)|languages/[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+\.json)",name))
    p=root/name
    require(".." not in p.parts and p.resolve()==p.absolute())
    return p

def recover(root):
    base=root/".updates"
    marker=base/"transaction.json"
    require(base.resolve()==base.absolute())
    if not marker.exists():return False
    journal=json.loads(marker.read_bytes())
    require(re.fullmatch("backup-[a-zA-Z0-9_-]+",journal["folder"]))
    folder=base/journal["folder"]
    require(folder.resolve()==folder.absolute())
    for name,present in journal["files"].items():
        target=safe(root,name)
        if present:atomic(target,safe(folder,name).read_bytes())
        else:target.unlink(missing_ok=True)
    marker.unlink()
    return True

def start():
    import runpy
    from PySide6.QtCore import QLockFile,QSettings
    ROOT=Path(__file__).resolve().parent
    lock=QLockFile(str(ROOT/".ave-update.lock"))
    lock.setStaleLockTime(0)
    owner=lock.tryLock(0)
    status=""
    if owner:
        settings=QSettings(str(ROOT/"preferenze.ini"),QSettings.IniFormat)
        if recover(ROOT):
            status="recovered"
        else:
            from aggiornamenti import install,commit,permissions
            status=install(ROOT,permissions(settings))
            if status=="installed":
                import sys
                sys.modules.pop("aggiornamenti",None)
    def ready():
        if status=="installed":commit(ROOT)
    try:
        runpy.run_path(str(ROOT/"editor.py"),run_name="__main__",
                       init_globals={"_ave_ready":ready,"_ave_status":status})
    finally:
        if owner:lock.unlock()
