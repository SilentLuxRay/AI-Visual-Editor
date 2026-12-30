import argparse
import json
import shutil
from pathlib import Path
from contract import check, validate_id, validate_catalog

def create(dest,author,name,kind='image_reader'):
    validate_id(dest.name)
    if not all(s.strip() and s.isprintable() and len(s)<=60 for s in (author,name)):
        raise ValueError("Invalid author or name")
    dest.mkdir(exist_ok=False)
    m=dict(id=dest.name,api=1,kind=kind,version="0.1.0",author=author,name=name)
    (dest/"plugin.json").write_text(json.dumps(m,indent=2),"utf8")
    if kind=="workspace":
        (dest/"workspace.py").write_text(
            'from PySide6.QtWidgets import QLabel\n\ndef create_workspace(host):\n    return QLabel("Hello, Visual Editor")\n',"utf8")
    else:
        shutil.copyfile(Path(__file__).parent/"example"/"reader.py", dest/"reader.py")

def catalogs(folder):
    root=folder.parent.parent if folder.parent.name=="plugins" else folder
    directory=root/"languages"
    if not directory.exists():return {}
    result={}
    for path in sorted(directory.glob("*/"+folder.name+".json")):
        if path.resolve()!=path.absolute() or path.stat().st_size>2000000:
            raise ValueError("Invalid catalog: "+str(path))
        key=path.relative_to(root).as_posix()
        data=path.read_bytes()
        validate_catalog(key,data,folder.name)
        if key.lower() in {k.lower() for k in result}:raise ValueError("Duplicate locale")
        result[key]=data
        if len(result)>64 or sum(map(len,result.values()))>30000000:raise ValueError("Catalog limit exceeded")
    return result


def pack(folder, target, full=False):
    from zipfile import ZipFile, ZIP_DEFLATED
    info=check(folder)
    script="workspace.py" if info["kind"]=="workspace" else "reader.py"
    files={name:(folder/name).read_bytes() for name in ("plugin.json",script)}
    if full:files.update(catalogs(folder))
    Path(target).parent.mkdir(parents=True,exist_ok=True)
    with ZipFile(target,"x",ZIP_DEFLATED) as archive:
        for name,data in files.items():
            archive.writestr(name,data)
    return len(files)-2


if __name__=="__main__":
    cli=argparse.ArgumentParser(description="AI Visual Editor • plugin toolkit")
    commands=cli.add_subparsers(dest="action",required=True)
    new=commands.add_parser("new")
    new.add_argument("folder",type=Path)
    new.add_argument("--kind",choices=["image_reader","workspace"],default="image_reader")
    new.add_argument("--author",required=True)
    new.add_argument("--name",required=True)
    commands.add_parser("check").add_argument("folder",type=Path)
    trial=commands.add_parser("run",help="Execute trusted plugin code locally")
    trial.add_argument("folder",type=Path)
    trial.add_argument("--image",type=Path)
    trial.add_argument("--language",default="en")
    trial.add_argument("--headless",action="store_true")
    package=commands.add_parser("pack",help="Create a new release ZIP")
    package.add_argument("folder",type=Path)
    package.add_argument("target",type=Path)
    package.add_argument("--full",action="store_true",help="Include workspace language catalogs")
    args=cli.parse_args()
    try:
        if args.action=="new":
            create(args.folder,args.author,args.name,args.kind)
        info=check(args.folder)
        if args.action=="run":
            import preview,subprocess
            try:
                preview.run(args.folder,info,args.image,args.headless,args.language)
            except subprocess.TimeoutExpired:
                cli.error("Workspace did not respond within 15 seconds")
        elif args.action=="pack":
            count=pack(args.folder,args.target,args.full)
            print("Install via Settings > Plugins > Install plugin from ZIP. Catalogs included:",count)
            if not args.full:print("Code only. Use --full for a first installation with translations.")
        print("OK",info["id"],info["version"])
    except (ValueError,OSError,SyntaxError,RecursionError,ImportError) as e:
        cli.error(str(e))
