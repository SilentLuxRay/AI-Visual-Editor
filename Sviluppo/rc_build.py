from pathlib import Path
import sys,shutil,hashlib,base64,csv,subprocess,os,zipfile
from verifica_pacchetto import stage,APP
project=APP.parent
release=project/"Release-private"
dest=release/"AI-Visual-Editor-3.0.0"
app=dest/"app"
runtime=dest/"runtime"
legacy=project/"classico/runtime"
py=Path(sys.base_prefix)
site=project/".venv/Lib/site-packages"

def copy(src,out):
    if src.resolve()!=src.absolute() or not src.is_file():raise ValueError(str(src))
    out.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(src,out)

def tree(src,output,excludes=()):
    for base,dirs,files in os.walk(src):
        dirs[:]=[d for d in dirs if d not in ("__pycache__",".git","test","tests",*excludes)]
        for name in files:
            path=Path(base)/name
            if name.endswith((".pyc",".pyo",".pdb",".log",".pth")) or name in ("sitecustomize.py","usercustomize.py"):continue
            copy(path,output/path.relative_to(src))

def build():
    release.mkdir(exist_ok=True)
    stage(dest)
    (dest/"Sviluppo").rename(app)
    p=app/"percorsi.py"
    p.write_text(p.read_text("utf8").replace('APP.name=="Sviluppo"','APP.name=="app"'),"utf8")
    for p in (app/"editor.py",app/"avvio.py",app/"languages/it/core.json"):
        s=p.read_text("utf8")
        for text in ("Development","DEVELOPMENT","Sviluppo","SVILUPPO"):s=s.replace(text,"3.0.0")
        p.write_text(s,"utf8")
    updater=app/"aggiornamenti.py"
    source=updater.read_text("utf8")
    feed=("https://raw.githubusercontent.com/SilentLuxRay/AI-Visual-Editor/main/updates.json",
          "QhgRxystC/znsSj1/ik/ceveJEicWbeXZ4Ck6Fq1Yw0=")
    assert 'FEED=("", "")' in source
    updater.write_text(source.replace('FEED=("", "")',"FEED="+repr(feed)),"utf8")
    (app/"core.version").write_text("3.0.0","utf8")
    for name in ("frames","signatures","shapes","masks","ratings","extras"):
        (app/"resources"/name).mkdir(parents=True)
    for name in ("Immagini","Video","Modelli 3D"):
        (dest/"Output"/name).mkdir(parents=True)
    for name in ("ffmpeg.exe","ffprobe.exe"):copy(project/"tools"/name,dest/"tools"/name)
    for name in ("python.exe","pythonw.exe","python3.dll","python313.dll","vcruntime140.dll","vcruntime140_1.dll","LICENSE.txt"):
        copy(py/name,runtime/name)
    tree(py/"DLLs",runtime/"DLLs")
    tree(py/"Lib",runtime/"Lib",("site-packages","ensurepip","idlelib","turtledemo","venv"))
    (runtime/"python313._pth").write_text(".\nDLLs\nLib\nLib/site-packages\n../app\n","ascii")
    for dep in ("pyside6_essentials","shiboken6","cffi","cryptography","pycparser","pillow"):
        record,=site.glob(dep+"-*.dist-info/RECORD")
        for name,digest,size in csv.reader(record.open(encoding="utf8")):
            rel=Path(name)
            if ".." in rel.parts or rel.is_absolute() or "__pycache__" in rel.parts or rel.suffix in (".pyc",".exe",".lib",".pdb"):continue
            source=site/rel
            if digest:
                key=base64.urlsafe_b64encode(hashlib.sha256(source.read_bytes()).digest()).decode().rstrip("=")
                if "sha256="+key!=digest:raise ValueError("Unexpected content: "+name)
            copy(source,runtime/"Lib/site-packages"/rel)
    tree(legacy,dest/"classico/runtime")
    for name in ("vcruntime140.dll","vcruntime140_1.dll"):
        copy(py/name,dest/"classico/runtime"/name)
    (dest/"classico/runtime/python310._pth").write_text(".\nDLLs\nLib\nLib/site-packages\n","ascii")
    copy(APP/"rc_notes.txt",dest/"LEGGIMI.txt")
    (dest/"Diagnostica.cmd").write_bytes(b'@echo off\r\ncd /d "%~dp0"\r\n"runtime\\python.exe" -I -B "app\\editor.py"\r\nif errorlevel 1 pause\r\n')
    subprocess.run([r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe","/nologo","/optimize+","/target:winexe","/platform:x64","/win32icon:"+str(app/"logo.ico"),"/out:"+str(dest/"AI Visual Editor 3.exe"),str(APP/"rc_launcher.cs")],check=True)
    print("Staged",dest)

def pack():
    package=release/(dest.name+"-Win64.zip")
    if any(p.name.casefold()=="profilo" for p in app.iterdir()):
        raise ValueError("User profile found in release directory")
    with zipfile.ZipFile(package,"x",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for p in sorted(dest.rglob("*")):
            if p.name=="mypy.ini":continue
            if p.is_file() and (p.suffix in (".pyc",".ini",".log",".aveproject",".avecomic") or p.name=="abilitati.json"):
                raise ValueError(p)
            if p.is_file() or not any(p.iterdir()):
                z.write(p,p.relative_to(release).as_posix())
    digest=hashlib.sha256(package.read_bytes()).hexdigest()
    package.with_suffix(".sha256").write_text(digest+"  "+package.name+"\n","ascii")
    print(package,package.stat().st_size,digest)

if __name__=="__main__":
    if sys.argv[1]=="build":build()
    elif sys.argv[1]=="pack":pack()
