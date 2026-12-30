"""Build and check a clean source staging directory. Never copy a user profile."""
from percorsi import CLEAN
import tempfile
from pathlib import Path

APP=Path(__file__).resolve().parent
MODULES="""aggiornamenti anteprima_export avvia_update avvio cartelle celle_libere
centro_update collage editor elementi_pagina finestra_progetto formato238 galleria
griglia identita importazione interfaccia lingue livelli maniglie mosaico motore
navigazione percorsi profilo_pubblicazione progetti pubblica_collage pubblicazione
tag_locali testi plugin_api SDK/contract""".split()
PLUGINS=("io.github.silentluxray.manga","io.github.silentluxray.media")
def files():
    yield "pulizia.py"
    yield "classico/processore_immagini.py"
    for module in MODULES:yield "Sviluppo/"+module+".py"
    yield "Sviluppo/requirements-core.txt"
    yield "Sviluppo/logo.ico"
    yield "Sviluppo/languages/it/core.json"
    for component in PLUGINS:
        yield "Sviluppo/languages/it/"+component+".json"
        for name in ("plugin.json","workspace.py"):
            yield "Sviluppo/plugins/"+component+"/"+name

def manifest():
    for name in files():
        path=APP.parent/name
        if path.resolve()!=path.absolute() or not path.is_file():raise ValueError(name)
        yield name,path.read_bytes()

def stage(dest):
    dest.mkdir()
    for name,data in manifest():
        path=dest/name
        path.parent.mkdir(parents=True,exist_ok=True)
        with path.open("xb") as f:f.write(data)
    verify(dest)

def verify(dest):
    expected=dict(manifest())
    dirs={p for n in expected for p in Path(n).parents}
    for path in dest.rglob("*"):
        rel=path.relative_to(dest)
        if path.resolve()!=path.absolute():raise ValueError(str(rel))
        if path.is_dir() and rel in dirs:continue
        if not path.is_file() or expected.pop(rel.as_posix(),None)!=path.read_bytes():
            raise ValueError(str(rel))
    if expected:raise ValueError(sorted(expected))

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as tmp:
        stage(Path(tmp)/"candidate")
        print("Clean source files:",len(dict(manifest())))
