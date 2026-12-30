from rc_build import release,dest
import tempfile,sys,os,zipfile,hashlib,subprocess
from pathlib import Path
sys.stdout.reconfigure(errors="replace")
archive=release/(dest.name+"-Win64.zip")
assert archive.with_suffix(".sha256").read_text().split()[0]==hashlib.sha256(archive.read_bytes()).hexdigest()
test=r"""
import sys,os,runpy,subprocess
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from PySide6.QtCore import QTimer
from editor import Editor
from percorsi import ROOT,APP
from motore import Catalog
import pubblicazione,lingue
from aggiornamenti import inventory
assert all(Path(d).is_relative_to(ROOT) for d in sys.path)
assert ROOT==Path.cwd()
assert len(inventory())==4
catalog=Catalog()
assert len(catalog.items)==2 and not catalog.enabled
for r in catalog.items:
    assert not r.issue
    catalog.toggle(r)
app=QApplication([])
w=Editor()
w.show()
app.processEvents()
assert not w.windowIcon().isNull()
assert '3.0.0' in w.windowTitle()
lingue.change(w,'it')
assert lingue.current=='it'
for i in [1,2,3,4,0]:
    w.nav.tabs.setCurrentIndex(i)
    app.processEvents()
    if i>=3:assert w.nav.stack.currentWidget().widget is not None
print('Tabs',w.nav.tabs.count(),w.windowTitle())
im=QImage(160,160,QImage.Format_RGB32)
im.fill(0)
im.setText("parameters","sky\nSteps: 30, Seed: 57")
path=ROOT/"sample.png"
assert im.save(str(path))
w.import_paths([str(path)])
out=pubblicazione.publish(w.canvas,ROOT/"Output"/"Immagini")
assert 'Seed: 57' in out[0].read_text('utf8')
assert not QImage(str(out[1])).text('parameters')
assert w.get_current_image().size==(160,160)
w.clean=w.canvas.data()
w.close()
for tool in ['ffmpeg','ffprobe']:
    subprocess.run([str(ROOT/'tools'/(tool+'.exe')),'-version'],capture_output=True,check=True)
print('Export, plugins, language, image API, tools OK')
"""
with tempfile.TemporaryDirectory(prefix="AVE 3.0.0 ") as tmp:
    root=Path(tmp)/dest.name
    with zipfile.ZipFile(archive) as z:
        assert not any("localuser" in n.lower() or "avedev" in n.lower() for n in z.namelist())
        z.extractall(tmp)
    env=dict(os.environ,PATH=os.environ['SystemRoot']+'\\System32;'+os.environ['SystemRoot'],QT_QPA_PLATFORM='offscreen')
    py=root/'runtime/python.exe'
    r=subprocess.run([str(py),'-I','-B','-c',test],cwd=root,env=env,capture_output=True,timeout=60)
    print(r.stdout.decode("mbcs","replace"),r.stderr[-1200:].decode("utf8","replace"),flush=True)
    assert r.returncode==0
    # In the disposable copy only, exit after startup rather than waiting for a manual close.
    editor=root/'app/editor.py'
    s=editor.read_text('utf8')
    assert "    sys.exit(app.exec())" in s
    editor.write_text(s.replace("    sys.exit(app.exec())","    from PySide6.QtCore import QTimer\n    QTimer.singleShot(400,app.quit)\n    Path('started.ok').write_text('ok')\n    sys.exit(app.exec())"),'utf8')
    r=subprocess.run([str(root/"AI Visual Editor 3.exe")],cwd=tmp,env=env,timeout=30)
    assert r.returncode==0 and (root/"started.ok").is_file()
    print("Launcher OK")
