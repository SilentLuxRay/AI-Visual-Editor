from PySide6.QtCore import QThread,Signal,Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QCheckBox,QTreeWidget,QTreeWidgetItem,QMessageBox)
from aggiornamenti import ROOT,inventory,permissions,discover,stage
from lingue import L

class Worker(QThread):
    result=Signal(object)
    def __init__(self,parent,job):
        super().__init__(parent)
        self.job=job
    def run(self):
        try:self.result.emit(self.job())
        except Exception:self.result.emit(None)

class Updates(QDialog):
    def __init__(self,editor):
        super().__init__(editor)
        self.settings=editor.settings
        import lingue
        self.language=lingue.current
        self.setWindowTitle(L("Updates"))
        self.resize(820,460)
        box=QVBoxLayout(self)
        self.tree=QTreeWidget()
        self.tree.setRootIsDecorated(False)
        self.tree.setHeaderLabels([L("Component"),L("Installed"),L("Status"),L("External source")])
        self.tree.setColumnWidth(0,240)
        self.tree.setColumnWidth(2,225)
        box.addWidget(self.tree)
        self.flags=[]
        for key,label in [("check",L("Check for updates at startup")),("official",L("Automatically install official updates on restart"))]:
            b=QCheckBox(label)
            b.setChecked(self.settings.value("updates/"+key,False,type=bool))
            b.toggled.connect(lambda on,k=key:self.settings.setValue("updates/"+k,on))
            self.flags.append(b)
            box.addWidget(b)
        self.flags[0].toggled.connect(self.flags[1].setEnabled)
        self.flags[1].setEnabled(self.flags[0].isChecked())
        self.note=QLabel(L("Updates are applied on restart. External sources require approval."))
        self.note.setWordWrap(True)
        box.addWidget(self.note)
        row=QHBoxLayout()
        box.addLayout(row)
        self.buttons=[]
        for title,fn in [(L("Check now"),self.scan),(L("Update selected"),self.selected),(L("Update all"),self.all)]:
            b=QPushButton(title)
            b.clicked.connect(fn)
            row.addWidget(b)
            self.buttons.append(b)
        self.worker=None
        self.available={}
        self.rows={}
        self.trust=[]
        self.items=inventory()
        for c in self.items:
            status=L("Not checked") if c.url and c.key else L("Feed not configured") if c.official else L("Manual updates")
            if self.pending(c):status=L("Restart required")
            item=QTreeWidgetItem(self.tree,[c.name,c.version,status])
            item.setToolTip(0,c.id)
            self.rows[c]=item
            if not c.official and c.url and c.key:
                b=QCheckBox(L("Allow checks"))
                b.setToolTip(c.url)
                b.setChecked(c.permission in permissions(self.settings))
                b.toggled.connect(lambda on,x=c,w=b:self.authorize(x,w,on))
                self.tree.setItemWidget(item,3,b)
                a=QCheckBox(L("Auto"))
                a.setChecked(self.settings.value(c.permission+"/auto",False,type=bool))
                a.setEnabled(b.isChecked())
                a.toggled.connect(lambda on,x=c:self.automatic(x,on))
                b.toggled.connect(lambda _,w=b,t=a:t.setEnabled(w.isChecked()))
                self.tree.setColumnCount(5)
                self.tree.setItemWidget(item,4,a)
                self.trust.extend([a,b])
        self.tree.currentItemChanged.connect(self.controls)
        self.controls()

    def pending(self,c):return (ROOT/".updates"/"pending"/(c.id+".json")).exists()

    def automatic(self,c,on):
        self.settings.setValue(c.permission+"/auto",on)

    def authorize(self,c,b,on):
        if on:
            text=L("Allow update checks for {}? Verify the publisher and key before trusting this source.",c.name)
            msg=QMessageBox(self)
            msg.setTextFormat(Qt.PlainText)
            msg.setText(text+"\n"+c.url+"\nEd25519: "+c.key)
            msg.setStandardButtons(QMessageBox.Yes|QMessageBox.No)
            msg.setDefaultButton(QMessageBox.No)
            if msg.exec()!=QMessageBox.Yes:
                b.setChecked(False)
                return
        self.settings.setValue(c.permission,on)
        self.available.pop(c,None)
        self.rows[c].setText(2,L("Not checked") if on else L("Manual updates"))
        if not on:
            self.tree.itemWidget(self.rows[c],4).setChecked(False)
            (ROOT/".updates"/"pending"/(c.id+".json")).unlink(missing_ok=True)
        self.controls()

    def controls(self):
        busy=self.worker is not None
        self.buttons[0].setEnabled(not busy)
        self.buttons[1].setEnabled(not busy and any(self.rows[c]==self.tree.currentItem() for c in self.available))
        self.buttons[2].setEnabled(not busy and bool(self.available))
        self.tree.setEnabled(not busy)

    def run_job(self,job):
        self.worker=Worker(self,job)
        self.controls()
        self.worker.result.connect(self.job_finished)
        self.worker.start()

    def scan(self,startup=False):
        if self.worker:return
        allowed=permissions(self.settings)
        auto={c for c in self.items if startup and self.settings.value("updates/official" if c.official else c.permission+"/auto",False,type=bool)}
        self.note.setText(L("Checking for updates…"))
        def run():
            results=list(discover(self.items,allowed))
            return results,self.prepare({c:e for c,e,err in results if e and c in auto and not self.pending(c)})
        self.run_job(run)

    def prepare(self,entries):
        saved={}
        for c,e in entries.items():
            try:
                stage(ROOT,c,e,self.items[0].version)
                saved[c]=True
            except Exception:saved[c]=False
        return saved

    def selected(self):
        self.download({c:e for c,e in self.available.items() if self.rows[c]==self.tree.currentItem()})

    def all(self):self.download(dict(self.available))

    def download(self,entries):
        self.note.setText(L("Downloading and verifying…"))
        self.run_job(lambda:([],self.prepare(entries)))

    def job_finished(self,result):
        self.worker.wait()
        self.worker.deleteLater()
        self.worker=None
        results,saved=result or ([],{})
        for c,e,err in results:
            self.available.pop(c,None)
            if self.pending(c):continue
            if e:self.available[c]=e
            self.rows[c].setText(2,L("Check failed or incompatible") if err else L("Available: {}",e["release"]["version"]) if e else L("Up to date"))
        for c,ok in saved.items():
            if ok:self.available.pop(c,None)
            self.rows[c].setText(2,L("Restart required") if ok else L("Download or verification failed"))
        text=L("Updates ready for restart: {} · Available: {}",sum(self.pending(c) for c in self.items),len(self.available))
        if not results and not saved:text=L("No active update sources.") if result else L("Update check failed.")
        self.note.setText(text)
        self.controls()
        if not self.isVisible():self.parent().statusBar().showMessage(text,10000)

def setup(editor,status):
    editor.updates=None
    if status:
        editor.statusBar().showMessage({"installed":L("Updates installed."),"failed":L("Update failed. Previous files retained."),"recovered":L("Previous files restored after interrupted update.")}[status],20000)
    if not status and editor.settings.value("updates/check",False,type=bool):
        editor.updates=Updates(editor)
        editor.updates.scan(True)

def show_updates(editor):
    import lingue
    dlg=getattr(editor,"updates",None)
    if dlg and not dlg.worker and dlg.language!=lingue.current:
        dlg.deleteLater()
        dlg=None
    if not dlg:editor.updates=Updates(editor)
    editor.updates.exec()
