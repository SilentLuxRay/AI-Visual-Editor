from lingue import L
import sys
from pathlib import Path
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QListWidget,
    QVBoxLayout,QHBoxLayout,QPlainTextEdit,QFileDialog,QMessageBox)
from motore import BASE,Catalog,Job
from finestra_progetto import Projects

from PySide6.QtCore import Signal,QSettings,Qt
from PySide6.QtWidgets import QComboBox

class Studio(QWidget):
    changed=Signal()
    def __init__(self, base=BASE, settings=None):
        super().__init__()
        self.base=base
        self.before_disable=lambda r:True
        self.settings=settings if settings is not None else QSettings(str(base/"preferenze.ini"),QSettings.IniFormat)
        self.setWindowTitle(L('AI Visual Editor 3   •   Development   /   Plugins'))
        self.resize(960,620)
        self.last_report=None
        self.job=Job(self)
        self.job.finished.connect(self.result)
        box=QVBoxLayout(self)
        box.setContentsMargins(26,24,26,24)
        box.setSpacing(14)
        def label(s,role=""):
            w=QLabel(s)
            w.setWordWrap(True)
            w.setObjectName(role)
            return w
        box.addWidget(label(L('AI VISUAL EDITOR    /    03       •       DEVELOPMENT'),"brand"))
        box.addWidget(label(L('Plugins and tools'),"heading"))
        row=QHBoxLayout()
        box.addLayout(row,1)
        left=QVBoxLayout()
        right=QVBoxLayout()
        row.addLayout(left,2)
        row.addSpacing(15)
        row.addLayout(right,3)
        left.addWidget(label(L('LOCAL PLUGINS'),"brand"))
        self.list=QListWidget()
        self.list.currentRowChanged.connect(self.selection)
        left.addWidget(self.list)
        self.toggle=QPushButton()
        self.toggle.clicked.connect(self.switch)
        left.addWidget(self.toggle)
        left.addWidget(label(L('Show plugin in')))
        self.placement=QComboBox()
        self.placement.addItem(L('More menu'),"menu")
        self.placement.addItem(L('New tab'),"tab")
        self.placement.activated.connect(self.place)
        left.addWidget(self.placement)
        self.install=QPushButton(L("Install plugin from ZIP"))
        self.install.clicked.connect(self.install_plugin)
        left.addWidget(self.install)
        self.refresh=QPushButton(L('Refresh list'))
        self.refresh.clicked.connect(self.reload)
        left.addWidget(self.refresh)
        self.projects=QPushButton(L('Projects…'))
        self.projects.clicked.connect(lambda: Projects(self).exec())
        left.addWidget(self.projects)
        self.open=QPushButton(L('Choose image…'))
        self.open.setObjectName("primary")
        self.open.clicked.connect(self.pick)
        right.addWidget(self.open)
        self.report=QPlainTextEdit()
        self.report.setReadOnly(True)
        right.addWidget(self.report)
        box.addWidget(label(L('Plugins can access your files. Check the author and source before enabling them.')))
        self.reload()
    def install_plugin(self):
        title=L("Install plugin from ZIP")
        path=QFileDialog.getOpenFileName(self,title,"","ZIP (*.zip)")[0]
        if not path:return
        def approve(info):
            dialog=QMessageBox(self)
            dialog.setWindowTitle(title)
            dialog.setTextFormat(Qt.PlainText)
            dialog.setText(L("Install {} {}?\nDeclared author: {}\nID: {}\n\nThe plugin will remain disabled.",
                             info["name"],info["version"],info["author"],info["id"]))
            if info["catalogs"]:
                dialog.setInformativeText(L("Included translations: {}",", ".join(info["catalogs"])))
            dialog.setStandardButtons(QMessageBox.Yes|QMessageBox.No)
            dialog.setDefaultButton(QMessageBox.No)
            return dialog.exec()==QMessageBox.Yes
        try:
            pid=self.cat.install_zip(Path(path),approve)
        except (ValueError,OSError,TypeError,SyntaxError,RecursionError) as exc:
            QMessageBox.warning(self,title,str(exc))
            return
        if pid:
            import lingue
            lingue.reload_component(pid)
            self.reload()
            for i,r in enumerate(self.cat.items):
                if r.folder.name==pid:
                    self.list.setCurrentRow(i)
                    self.report.setPlainText(L("Plugin installed. Enable it only if you trust the source.")+"\n\n"+self.report.toPlainText())
                    break

    def current(self):
        i=self.list.currentRow()
        return self.cat.items[i] if 0<=i<len(self.cat.items) else None
    def reload(self):
        self.list.clear()
        self.cat=Catalog(self.base)
        for r in self.cat.items:
            status=r.issue or (L('Enabled') if self.cat.active(r) else L('Disabled'))
            self.list.addItem(f"{r.label}   {r.version}\n{r.author}   •   {status}\n{r.folder.name}")
        self.list.setCurrentRow(0)
        self.selection()
        if self.cat.warning:
            self.report.setPlainText(self.cat.warning)
        self.changed.emit()
    def place(self,index):
        r=self.current()
        if r and self.cat.active(r):
            self.settings.setValue("plugin_ui/"+r.folder.name,self.placement.itemData(index))
            self.settings.sync()
            self.changed.emit()

    def selection(self):
        self.last_report=None
        r=self.current()
        active=bool(r and self.cat.active(r))
        self.toggle.setEnabled(bool(r and not r.issue))
        self.toggle.setText(L('Disable') if active else L('Enable plugin'))
        self.placement.setEnabled(active)
        workspace=bool(r and r.kind=="workspace")
        self.placement.setCurrentIndex(int(bool(r and self.settings.value("plugin_ui/"+r.folder.name,"tab" if workspace else "menu")=="tab")))
        self.open.setVisible(not workspace)
        if workspace:
            self.report.setPlainText((r.details or L('Tool with its own interface.'))+L('\n\nCode runs inside the app. Only enable trusted plugins.\n\n')+(L('Open it from its tab or the More menu.') if active else L('Enable this plugin to use it.')))
            return
        self.open.setEnabled(active)
        self.report.setPlainText(L('No plugins found.') if not r else r.issue or
            (r.details+"\n\n" if r.details else "")+
            (L('Choose a PNG, JPEG or WebP to read generation data.') if active else
            L('Enable the reader first. New or modified plugins require explicit activation.')))
    def switch(self):
        r=self.current()
        if self.cat.active(r) and not self.before_disable(r):return
        if not self.cat.active(r) and QMessageBox.question(self,L('Enable plugin'),
                L('{}  {}\nDeclared author: {}\n{}\n\nThe code will run with your account permissions. Enable it only if you trust the source.', r.label, r.version, r.author, r.folder),
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:
            return
        try:
            self.cat.toggle(r)
        except (ValueError,OSError) as exc:
            QMessageBox.warning(self,L('Plugin'),str(exc))
        i=self.list.currentRow()
        self.reload()
        self.list.setCurrentRow(i)
    def pick(self):
        path=QFileDialog.getOpenFileName(self,L('Read image'),"",L('Images (*.png *.jpg *.jpeg *.webp)'))[0]
        if path:
            self.report.setPlainText(L('Reading…'))
            for w in (self.list,self.open,self.install,self.refresh,self.toggle,self.projects,self.placement):
                w.setEnabled(False)
            self.job.run(self.cat,self.current(),Path(path))
    def result(self,ok,msg):
        self.projects.setEnabled(True)
        self.list.setEnabled(True)
        self.install.setEnabled(True)
        self.refresh.setEnabled(True)
        self.selection()
        if ok:self.last_report=(self.current(),msg)
        self.report.setPlainText(msg if ok else L('Could not read the file\n\n')+msg)
    def closeEvent(self,event):
        if self.job.proc:
            self.job.proc.kill()
            self.job.proc.waitForFinished(1500)

if __name__=="__main__":
    app=QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet("""
        QWidget{background:#121923;color:#edf2fa;font:14px 'Segoe UI'}
        #brand{color:#7aded1;font-weight:700;letter-spacing:1px}
        #heading{font:600 27px 'Segoe UI'}
        QPushButton,QListWidget,QPlainTextEdit{border:1px solid #344558;border-radius:8px;padding:12px;background:#1a2534}
        QPushButton:hover,QListWidget::item:selected{background:#2a4357;color:white}
        QListWidget::item{padding:10px}
        QPushButton#primary:enabled{background:#73e0c9;color:#10212c;font-weight:700}
        QPushButton:disabled{color:#8393a8}
    """)
    window=Studio()
    window.show()
    sys.exit(app.exec())



