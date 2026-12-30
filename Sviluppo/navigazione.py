from lingue import L
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QLabel,QPushButton,QPlainTextEdit,
    QFileDialog,QDialog,QHBoxLayout,QMenu,QTabBar,QStackedWidget)
from motore import Job,Catalog,load
from PySide6.QtWidgets import QMessageBox
from PySide6.QtGui import QAction,QKeySequence
from types import ModuleType
import hashlib

def shortcuts(page):
    for key,method in [("Ctrl+Z","undo"),("Ctrl+Y","redo"),("Ctrl+E","export"),("Ctrl+H","hide_page")]:
        fn=getattr(page,method,None)
        if not callable(fn):continue
        action=QAction(page)
        action.setShortcut(QKeySequence(key))
        action.setShortcutContext(Qt.WidgetWithChildrenShortcut)
        action.triggered.connect(lambda checked=False,f=fn:f())
        page.addAction(action)

class Workspace(QWidget):
    def __init__(self,owner,reader,base):
        super().__init__()
        self.owner=owner
        self.reader=reader
        self.base=base
        self.widget=None
        self.pinned=True
        self.approved=False
        QVBoxLayout(self).setContentsMargins(0,0,0,0)

    def start(self):
        if self.widget is not None:return True
        r=self.reader
        try:
            if not Catalog(self.base).active(r) or load(r.folder)!=r:raise ValueError(L('Plugin changed or disabled.'))
            path=r.folder/"workspace.py"
            code=path.read_bytes()
            if hashlib.sha256((r.folder/"plugin.json").read_bytes()+b"\0"+code).hexdigest()!=r.digest:
                raise ValueError(L('Plugin changed.'))
            module=ModuleType("ave_"+r.folder.name.replace(".","_"))
            module.__file__=str(path)
            module.__ave_source__=code
            exec(compile(code,str(path),"exec"),module.__dict__)
            widget=module.create_workspace(self.owner)
            if not isinstance(widget,QWidget) or widget is self.owner or widget.parent() is not None:
                raise ValueError(L('create_workspace must return a new QWidget without a parent.'))
            widget.setWindowFlags(Qt.Widget)
            self.layout().addWidget(widget)
            shortcuts(widget)
            self.module=module
            self.widget=widget
            widget.show()
            return True
        except (Exception,SystemExit) as exc:
            QMessageBox.warning(self.owner,L('Could not start plugin'),str(exc))
            return False

    def pending(self):
        fn=getattr(self.widget,"ok",None)
        if not callable(fn):return True
        try:return bool(fn())
        except Exception as exc:
            QMessageBox.warning(self.owner,L('Plugin'),str(exc))
            return False

    def stop(self):
        if self.widget:self.widget.hide()


class ReaderPage(QWidget):
    def __init__(self,reader,base):
        super().__init__()
        self.reader=reader
        self.base=base
        self.job=Job(self)
        self.job.finished.connect(self.result)
        box=QVBoxLayout(self)
        box.setContentsMargins(24,18,24,18)
        name=QLabel()
        name.setTextFormat(Qt.PlainText)
        name.setText(reader.label+"   ·   "+reader.version)
        name.setObjectName("heading")
        box.addWidget(name)
        self.pick=QPushButton(L('Choose image…'))
        self.pick.clicked.connect(self.choose)
        box.addWidget(self.pick,0,Qt.AlignLeft)
        self.report=QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setPlaceholderText(L('Reader output may contain private data.'))
        box.addWidget(self.report)
        clear=QPushButton(L('Clear result'))
        clear.clicked.connect(self.report.clear)
        box.addWidget(clear,0,Qt.AlignRight)

    def choose(self):
        path=QFileDialog.getOpenFileName(self,L('Read image'),"",L('Images (*.png *.jpg *.jpeg *.webp)'))[0]
        if path:
            self.pick.setEnabled(False)
            self.report.setPlainText(L('Reading…'))
            self.job.run(Catalog(self.base),self.reader,Path(path))

    def result(self,ok,msg):
        self.pick.setEnabled(True)
        self.report.setPlainText(msg if ok else L('Could not read the file\n\n')+msg)

    def stop(self):
        if self.job.proc:
            proc=self.job.proc
            proc.kill()
            proc.waitForFinished(1500)

class Navigation:
    def __init__(self,owner,outer,editor,base):
        self.owner=owner
        self.base=base
        self.pages={}
        self.header=QHBoxLayout()
        self.header.setContentsMargins(10,4,10,0)
        self.header.setSpacing(4)
        outer.setSpacing(0)
        outer.addLayout(self.header)
        self.tabs=QTabBar()
        self.tabs.setExpanding(False)
        self.tabs.setDrawBase(False)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.setElideMode(Qt.ElideRight)
        self.tabs.setStyleSheet("""
            QTabBar::tab {padding:10px 14px;color:#acbdd2;border-bottom:2px solid transparent;}
            QTabBar::tab:hover {background:#1b2736;color:white;}
            QTabBar::tab:selected {background:#1c3038;color:#79e5d4;border-bottom:2px solid #65dcc9;}
        """)
        strip=QHBoxLayout()
        strip.setContentsMargins(10,3,7,0)
        strip.addWidget(self.tabs)
        outer.addLayout(strip)
        self.stack=QStackedWidget()
        outer.addWidget(self.stack,1)
        for title,w in [(L('Editor'),editor),(L('Collage'),QWidget()),(L('Gallery'),QWidget())]:
            self.stack.addWidget(w)
            self.tabs.addTab(title)
        self.tabs.currentChanged.connect(self.stack.setCurrentIndex)
        self.tabs.currentChanged.connect(self.activate)

    def menu(self,title):
        button=QPushButton(title)
        button.setObjectName("flat")
        menu=QMenu(button)
        button.setMenu(menu)
        self.header.addWidget(button)
        return menu

    def activate(self,index):
        page=self.stack.widget(index)
        if isinstance(page,Workspace) and not page.start():
            self.tabs.setCurrentIndex(0)
            return
        for other in self.pages.values():
            if isinstance(other,Workspace) and not other.pinned and other!=page:
                self.tabs.setTabVisible(self.stack.indexOf(other),False)

    def launch(self,page):
        index=self.stack.indexOf(page)
        self.tabs.setTabVisible(index,True)
        self.tabs.setCurrentIndex(index)

    def before_disable(self,r):
        page=self.pages.get(r)
        if not isinstance(page,Workspace):return True
        page.approved=page.pending()
        return page.approved

    def rebuild(self):
        cat=Catalog(self.base)
        active=[r for r in cat.items if cat.active(r)]
        pinned=[r for r in active if self.owner.settings.value("plugin_ui/"+r.folder.name,
                "tab" if r.kind=="workspace" else "menu")=="tab"]
        for r,page in list(self.pages.items()):
            if r in pinned or (r in active and isinstance(page,Workspace)):
                if isinstance(page,Workspace):page.approved=False
                continue
            if isinstance(page,Workspace) and not page.approved and not page.pending():
                page.pinned=True
                self.tabs.setTabVisible(self.stack.indexOf(page),True)
                self.tabs.setTabText(self.stack.indexOf(page),r.label+L(' · unsaved'))
                continue
            index=self.stack.indexOf(page)
            if self.tabs.currentIndex()==index:self.tabs.setCurrentIndex(0)
            self.tabs.blockSignals(True)
            self.tabs.removeTab(index)
            self.stack.removeWidget(page)
            self.tabs.blockSignals(False)
            page.stop()
            page.deleteLater()
            del self.pages[r]
        self.other.clear()
        for r in active:
            title=r.label.replace("&","&&")
            if r in pinned or r.kind=="workspace":
                if r not in self.pages:
                    page=Workspace(self.owner,r,self.base) if r.kind=="workspace" else ReaderPage(r,self.base)
                    self.pages[r]=page
                    self.stack.addWidget(page)
                    index=self.tabs.addTab(title)
                    self.tabs.setTabToolTip(index,r.folder.name)
                page=self.pages[r]
                if isinstance(page,Workspace):
                    page.pinned=r in pinned
                    index=self.stack.indexOf(page)
                    self.tabs.setTabText(index,title)
                    if not page.pinned and self.tabs.currentIndex()==index:self.tabs.setCurrentIndex(0)
                    self.tabs.setTabVisible(index,page.pinned)
            if r not in pinned:
                action=self.other.addAction(title)
                action.ave_reader=r
                if r.kind=="workspace":action.triggered.connect(lambda checked=False,p=page:self.launch(p))
                else:action.triggered.connect(lambda checked=False,reader=r:self.popup(reader))
        if self.other.isEmpty():self.other.addAction(L('No plugins in this menu')).setEnabled(False)

    def popup(self,reader):
        dialog=QDialog(self.owner)
        dialog.setWindowTitle(reader.label)
        dialog.resize(780,520)
        page=ReaderPage(reader,self.base)
        QVBoxLayout(dialog).addWidget(page)
        dialog.exec()
        page.stop()
        dialog.deleteLater()
