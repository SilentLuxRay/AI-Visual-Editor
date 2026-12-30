from lingue import L,translator
from SDK.contract import validate, Incompatible, FolderMismatch
import json
from dataclasses import dataclass
from pathlib import Path
from PySide6.QtCore import QObject, QProcess, QTimer, Signal, QSaveFile, QIODevice

from percorsi import APP as BASE,ROOT
PYTHON = ROOT / "classico/runtime/python.exe"

@dataclass(frozen=True)
class Reader:
    name: str
    folder: Path
    version: str = ""
    digest: str = ""
    issue: str = ""
    author: str = ""
    kind: str = "image_reader"
    project_extensions: tuple = ()
    description: str = ""

    @property
    def label(self):
        return translator(self.folder.name)(self.name)
    @property
    def details(self):
        return translator(self.folder.name)(self.description)

def load(folder):
    try:
        m,digest=validate(folder,legacy=True)
        return Reader(m["name"],folder,m["version"],digest,description=m.get("description",""),project_extensions=tuple(m.get("project_extensions",())),kind=m.get("kind","image_reader"),author=m.get("author","") if "." in folder.name else L('Legacy format'))
    except FolderMismatch as exc:
        return Reader(folder.name,folder,issue=L("Expected folder: plugins/{} (without version). Check the folder name and refresh the list.",exc.expected))
    except Incompatible:
        return Reader(folder.name,folder,issue=L('Incompatible API'))
    except (OSError,ValueError,TypeError,RecursionError,SyntaxError):
        return Reader(folder.name,folder,issue=L('Incomplete or invalid module'))

class Catalog:
    def __init__(self, base=BASE):
        self.base = base
        self.file = base/"abilitati.json"
        self.warning = ""
        self.enabled = {}
        if self.file.exists():
            try:
                data = json.loads(self.file.read_bytes())
                if not isinstance(data,dict):
                    raise ValueError
                self.enabled = data
            except (OSError,ValueError,RecursionError):
                self.warning = L('Unreadable preferences. Plugins disabled.')
        self.items = []
        root = base/"plugins"
        if root.is_dir():
            try:
                self.items = [load(p) for p in sorted(root.iterdir()) if p.is_dir() and not p.name.startswith((".", "_"))]
            except OSError:
                self.warning = L('Cannot access plugins folder.')
        missing = set(self.enabled) - {p.folder.name for p in self.items}
        if missing:
            self.warning = L('Missing plugins: ')+", ".join(sorted(missing))
    def active(self,r):
        return bool(r.digest and self.enabled.get(r.folder.name)==r.digest)
    def toggle(self,r):
        if r.issue or r!=load(r.folder):
            raise ValueError(L('Plugin changed. Refresh the list.'))
        updated = dict(self.enabled)
        if self.active(r):
            updated.pop(r.folder.name)
        else:
            updated[r.folder.name]=r.digest
        self._save_enabled(updated)

    def _save_enabled(self,updated):
        data=json.dumps(updated).encode()
        out=QSaveFile(str(self.file))
        if not out.open(QIODevice.WriteOnly) or out.write(data)!=len(data) or not out.commit():
            raise OSError(L('Preferences not saved.'))
        self.enabled=updated

    def install_zip(self, archive, approve):
        from SDK.contract import check, unique, validate_id, validate_catalog
        import stat, tempfile, zipfile, zlib
        root=self.base/"plugins"
        if root.is_symlink() or getattr(root,"is_junction",lambda: False)():
            raise ValueError(L("Invalid plugin directory."))
        try:
            if archive.stat().st_size>33554432:
                raise ValueError()
            with zipfile.ZipFile(archive) as z:
                entries=z.infolist()
                names={item.orig_filename for item in entries}
                if (not 2<=len(entries)<=66 or len({n.lower() for n in names})!=len(entries)
                    or "plugin.json" not in names or len(names & {"reader.py","workspace.py"})!=1
                    or sum(i.file_size for i in entries)>32008192):
                    raise ValueError()
                for item in entries:
                    limit=8192 if item.filename=="plugin.json" else 2000000 if item.filename.startswith("languages/") else 1000000
                    if (item.file_size>limit or item.orig_filename!=item.filename
                        or item.flag_bits & 1 or stat.S_ISLNK(item.external_attr>>16)
                        or item.compress_type not in (zipfile.ZIP_DEFLATED,zipfile.ZIP_STORED)):
                        raise ValueError()
                files={i.filename:z.read(i) for i in entries}
            manifest=json.loads(files["plugin.json"].decode("utf-8-sig"),object_pairs_hook=unique)
            pid=manifest["id"]
            if not isinstance(pid,str):raise ValueError()
            validate_id(pid)
            translations={}
            for name in list(files):
                if name in ("plugin.json","workspace.py","reader.py"):continue
                code=validate_catalog(name,files[name],pid)
                translations[code]=files.pop(name)
            names=set(files)
        except (ValueError,TypeError,KeyError,RecursionError,zipfile.BadZipFile,NotImplementedError,EOFError,zlib.error) as error:
            raise ValueError(L("Invalid plugin ZIP. Expected plugin.json and workspace.py or reader.py at the root.")) from error
        root.mkdir(exist_ok=True)
        dest=root/pid
        if dest.exists() or dest.is_symlink():
            raise ValueError(L("Plugin {} already exists. No files were replaced.",pid))
        with tempfile.TemporaryDirectory(prefix=".install-",dir=root) as tmp:
            stage=Path(tmp)/pid
            stage.mkdir()
            for name,data in files.items():
                (stage/name).write_bytes(data)
            try:
                info=check(stage)
                _,digest=validate(stage)
            except Incompatible as error:
                raise ValueError(L("Incompatible API")) from error
            except (TypeError,ValueError,RecursionError,SyntaxError) as error:
                raise ValueError(L("Incomplete or invalid module")+"\n"+str(error)) from error
            if not approve(dict(info,catalogs=sorted(translations))):return None
            if validate(stage)[1]!=digest or set(f.name for f in stage.iterdir())!=names:
                raise ValueError(L("Plugin changed. Refresh the list."))
            if dest.exists():raise FileExistsError(str(dest))
            # A previously deleted plugin may still have its old approval recorded.
            fresh=Catalog(self.base)
            if pid in fresh.enabled:
                updated=dict(fresh.enabled)
                del updated[pid]
                fresh._save_enabled(updated)
                self.enabled=updated
            created=[]
            try:
                for code,data in translations.items():
                    target=self.base/"languages"/code/(pid+".json")
                    if target.resolve()!=target.absolute() or target.is_symlink():
                        raise ValueError(L("Invalid plugin directory."))
                    if target.exists():
                        if target.stat().st_size!=len(data) or target.read_bytes()!=data:
                            raise ValueError(L("Existing translation differs: {}. Install the code-only ZIP to keep it.",code))
                        continue
                    target.parent.mkdir(parents=True,exist_ok=True)
                    with target.open("xb") as out:
                        created.append(target)
                        out.write(data)
                stage.rename(dest)
            except Exception:
                for target in reversed(created):target.unlink(missing_ok=True)
                raise
        return pid

class Job(QObject):
    finished=Signal(bool,str)
    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc=None
    def run(self,cat,r,path,timeout=10000):
        if self.proc is not None:
            return
        if r.kind!="image_reader" or not cat.active(r) or load(r.folder)!=r:
            self.finished.emit(False,L('Plugin missing, disabled or changed. Refresh the list.'))
            return
        proc=self.proc=QProcess(self)
        timer=QTimer(proc)
        timer.setSingleShot(True)
        buf=bytearray()
        def finish(ok,msg):
            if self.proc is not proc:
                return
            timer.stop()
            self.proc=None
            proc.setParent(None)
            proc.deleteLater()
            self.finished.emit(ok,msg)
        def read():
            buf.extend(bytes(proc.readAllStandardOutput()))
            proc.readAllStandardError()
            if len(buf)>512000:
                proc.kill()
        def stopped(code,status):
            read()
            if not timer.isActive():
                return finish(False,L('Read timed out.'))
            if code or status!=QProcess.NormalExit or len(buf)>512000:
                return finish(False,L('Plugin interrupted or response too large.'))
            try:
                data=json.loads(buf)
                if not isinstance(data,dict) or len(data)!=1:
                    raise ValueError
                key,value=next(iter(data.items()))
                if key not in ("text","error") or not isinstance(value,str):
                    raise ValueError
                finish(key=="text",value)
            except (ValueError,RecursionError):
                finish(False,L('Invalid plugin response.'))
        proc.readyReadStandardOutput.connect(read)
        proc.readyReadStandardError.connect(read)
        proc.finished.connect(stopped)
        proc.errorOccurred.connect(lambda err: finish(False,L('Runtime unavailable.')) if err==QProcess.FailedToStart else None)
        timer.timeout.connect(proc.kill)
        timer.start(timeout)
        proc.start(str(PYTHON),["-I","-B",str(r.folder/"reader.py")])
        proc.write(json.dumps({"path":str(path)}).encode()+b"\n")
        proc.closeWriteChannel()



