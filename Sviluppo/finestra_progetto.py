from lingue import L
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,
                              QListWidget,QPushButton,QFileDialog,QMessageBox)
from progetti import Project

class Projects(QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setWindowTitle(L('Projects   /   Experimental format'))
        self.resize(690,510)
        self.project=Project()
        self.dirty=False
        box=QVBoxLayout(self)
        self.caption=QLabel()
        self.caption.setTextFormat(Qt.PlainText)
        box.addWidget(self.caption)
        self.title=QLineEdit()
        self.title.setMaxLength(160)
        self.title.textEdited.connect(self.changed)
        box.addWidget(self.title)
        self.items=QListWidget()
        self.items.itemDoubleClicked.connect(lambda item:self.guard(lambda:self.inspect_item(self.items.row(item))))
        box.addWidget(self.items)
        note=QLabel(L('Double-click to extract a JSON page or read a result. Images remain linked. Reader results may contain private data. This project is intended for local use.'))
        note.setWordWrap(True)
        box.addWidget(note)
        for group in [[(L('Import JSON page'),self.add),(L('Attach reader result'),self.attach)],
                      [(L('New'),self.new),(L('Open'),self.open_file),(L('Save as'),lambda:self.save(True)),(L('Save'),self.save)]]:
            row=QHBoxLayout()
            box.addLayout(row)
            for name,fn in group:
                button=QPushButton(name)
                button.setAutoDefault(False)
                button.clicked.connect(lambda checked=False,f=fn:self.guard(f))
                row.addWidget(button)
                if fn==self.attach:self.report_button=button
        self.refresh()

    def guard(self,fn):
        try:return fn()
        except (OSError,ValueError,TypeError,RecursionError) as exc:
            QMessageBox.warning(self,L('Project'),str(exc))
            return False

    def changed(self):
        self.dirty=True
        self.setWindowModified(True)

    def refresh(self):
        p=self.project
        self.setWindowTitle(L('Projects [*]   /   Experimental format'))
        self.setWindowModified(self.dirty)
        self.caption.setText(p.path.name if p.path else L('Project title'))
        self.title.setText(p.data["title"])
        self.items.clear()
        for i,page in enumerate(p.data["pages"],1):
            self.items.addItem(L('Page {}    •    {}', i, page.get('name', 'JSON')))
        for key,state in p.status(self.parent().cat):
            status={"assente":"Missing","attivo":"Enabled","disattivato":"Disabled","incompatibile":"Incompatible","versione diversa":"Different version"}
            self.items.addItem(L('{}    •    {}    •    data retained', key, L(status.get(state,state))))
        if not self.items.count():self.items.addItem(L('No pages or results attached.'))
        self.report_button.setEnabled(bool(self.parent().last_report))

    def pending(self):
        if not self.dirty:return True
        answer=QMessageBox.question(self,L('Changes'),L('Save project before continuing?'),
                                     QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)
        return answer==QMessageBox.Discard or (answer==QMessageBox.Save and self.guard(self.save))

    def new(self):
        if self.pending():
            self.project=Project()
            self.dirty=False
            self.refresh()

    def open_file(self):
        path=QFileDialog.getOpenFileName(self,L('Open project'),"",L('Project (*.aveproject)'))[0]
        if not path:return
        if not self.pending():return
        loaded=Project.open(path)
        self.project=loaded
        self.dirty=False
        self.refresh()

    def inspect_item(self,index):
        pages=self.project.data["pages"]
        if index<len(pages):
            path=QFileDialog.getSaveFileName(self,L('Extract copy'),"Tavola.json",L('Page (*.json)'))[0]
            if path:
                self.project.extract_page(index,path)
                self.caption.setText(L('Page extracted   •   ')+Path(path).name)
            return
        import json
        from PySide6.QtWidgets import QPlainTextEdit
        key=list(self.project.data["plugins"])[index-len(pages)]
        text=self.project.data["plugins"][key]["payload"]
        try:
            value=json.loads(text)
            if isinstance(value,dict) and set(value)=={"report"} and isinstance(value["report"],str):
                text=value["report"]
        except (ValueError,RecursionError):
            pass
        preview=QDialog(self)
        preview.setWindowTitle(key)
        preview.resize(660,440)
        layout=QVBoxLayout(preview)
        output=QPlainTextEdit()
        output.setReadOnly(True)
        output.setPlainText(text)
        layout.addWidget(output)
        preview.exec()

    def add(self):
        path=QFileDialog.getOpenFileName(self,L('Import a copy of the page'),"",L('Page (*.json)'))[0]
        if path:
            self.project.add_page(path)
            self.after_change()

    def attach(self):
        self.project.attach(*self.parent().last_report)
        self.after_change()

    def after_change(self):
        self.project.data["title"]=self.title.text()
        self.changed()
        self.refresh()

    def save(self,another=False):
        self.project.data["title"]=self.title.text()
        path=self.project.path
        if another or path is None:
            path=QFileDialog.getSaveFileName(self,L('Choose a new name'),"Progetto.aveproject",L('Project (*.aveproject)'))[0]
            if not path:return False
        self.project.save(path)
        self.dirty=False
        self.refresh()
        self.caption.setText(L('Saved   •   ')+self.project.path.name)
        return True

    def reject(self):
        if self.pending():
            self.dirty=False
            self.project=Project()
            self.refresh()
            super().reject()


