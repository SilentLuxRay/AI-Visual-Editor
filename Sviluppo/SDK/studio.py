"""Standalone development window. Does not import or modify the editor."""
import sys
import re
from pathlib import Path
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QLineEdit,QComboBox,
    QPushButton,QFileDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QPlainTextEdit,
    QMessageBox,QGroupBox,QDialog,QTextBrowser)
from PySide6.QtCore import QLocale,QProcess,QUrl
from PySide6.QtGui import QDesktopServices
from ave import create,check,pack,catalogs

ROOT=Path(__file__).resolve().parent
italian=QLocale.system().name().startswith("it") or "--it" in sys.argv
def tr(en,it):
    return it if italian and "--en" not in sys.argv else en


class Studio(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Visual Editor   /   Plugin Studio")
        self.resize(820,620)
        self.setStyleSheet("""
            QWidget {background:#151b25;color:#eff4fa;font:10pt 'Segoe UI'}
            QGroupBox {border:1px solid #39475c;border-radius:8px;margin-top:12px;padding:14px}
            QGroupBox::title {subcontrol-origin:margin;left:12px;color:#75dfce}
            QPushButton,QLineEdit,QPlainTextEdit,QComboBox {background:#263244;border:1px solid #43536b;border-radius:5px;padding:7px}
            QPushButton:hover {border-color:#75dfce}
            QPushButton:disabled {color:#8491a4}
            QPushButton[primary="true"]:enabled {background:#71dfcd;color:#10242a;font-weight:bold}
        """)
        root=QVBoxLayout(self)
        root.setContentsMargins(22,18,22,18)
        title=QHBoxLayout()
        root.addLayout(title)
        title.addWidget(QLabel("<h2>Plugin Studio</h2>"),1)
        def button(layout,text,fn,primary=False):
            b=QPushButton(text)
            b.setProperty("primary",primary)
            b.clicked.connect(fn)
            layout.addWidget(b)
            return b
        button(title,tr("Guide","Guida"),self.guide)
        button(title,tr("Open plugin…","Apri plugin…"),self.choose)
        group=QGroupBox(tr("01   New plugin","01   Nuovo plugin"))
        root.addWidget(group)
        form=QFormLayout(group)
        self.kind=QComboBox()
        self.kind.addItems([tr("Image reader · report from a file","Lettore · ricava dati da un’immagine"),tr("Workspace · interactive tab","Scheda · interfaccia interattiva")])
        form.addRow(tr("Type","Tipo"),self.kind)
        self.author=QLineEdit()
        self.author.setPlaceholderText("Alice")
        self.name=QLineEdit()
        self.name.setPlaceholderText("Dimensions")
        self.key=QLineEdit()
        self.key.setPlaceholderText("io.github.alice.dimensions")
        form.addRow(tr("Author","Autore"),self.author)
        form.addRow(tr("Name","Nome"),self.name)
        form.addRow("ID",self.key)
        for field in (self.name,self.author):field.textChanged.connect(self.suggest)
        self.make=QPushButton(tr("Create in…","Crea in…"))
        form.addRow(tr("Use your own namespace","Usa il tuo dominio o account GitHub"),self.make)
        self.make.clicked.connect(self.new)
        group=QGroupBox(tr("02   Development","02   Sviluppo"))
        root.addWidget(group)
        layout=QVBoxLayout(group)
        self.path=QLineEdit()
        self.path.setReadOnly(True)
        self.path.setPlaceholderText(tr("Create a plugin or open an existing folder","Crea un plugin o apri una cartella esistente"))
        layout.addWidget(self.path)
        row=QHBoxLayout()
        layout.addLayout(row)
        self.actions=[
            button(row,tr("Folder","Cartella"),lambda:self.show_path(self.folder)),
            button(row,tr("Check","Controlla"),self.inspect),
            button(row,tr("Run","Prova"),lambda:self.run(False),True),
            button(row,tr("Choose image…","Prova con foto…"),lambda:self.run(True)),
            button(row,tr("Build ZIP…","Prepara ZIP…"),self.package)]
        self.source=None
        self.actions.append(button(row,tr("Code editor","Editor codice"),self.edit,True))
        self.log=QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        root.addWidget(self.log,1)
        self.proc=QProcess(self)
        self.proc.finished.connect(self.finished)
        self.proc.errorOccurred.connect(self.error)
        self.folder=None
        self.enable()
        self.log.setPlainText(tr("Check reads files only. Run executes code with your permissions.",
            "Controlla legge solo i file. Prova esegue il codice con i tuoi permessi."))

    def enable(self):
        for action in self.actions:action.setEnabled(bool(self.folder))
        self.actions[3].setVisible(bool(self.folder and (self.folder/"reader.py").is_file()))
        if self.proc.state()!=QProcess.NotRunning:
            self.actions[2].setEnabled(False)
            self.actions[3].setEnabled(False)

    def suggest(self):
        if not self.key.isModified():
            parts=[re.sub("[^a-z0-9_]","",f.text().lower()) for f in (self.author,self.name)]
            self.key.setText("io.github."+".".join(parts) if all(parts) else "")

    def guide(self):
        dlg=QDialog(self)
        dlg.setWindowTitle(tr("Developer guide","Guida per sviluppatori"))
        dlg.resize(760,640)
        view=QTextBrowser()
        QVBoxLayout(dlg).addWidget(view)
        def page(file):
            view.setMarkdown((ROOT/file).read_text("utf8"))
            view.verticalScrollBar().setValue(0)
        view.setOpenLinks(False)
        view.anchorClicked.connect(lambda url:page(url.toString()) if url.toString() in ("README.md","GUIDA.md","UPDATES.md") else None)
        page(tr("README.md","GUIDA.md"))
        dlg.exec()

    def show_path(self,path):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.log.setPlainText(str(path))

    def choose(self):
        path=QFileDialog.getExistingDirectory(self,tr("Select the folder containing plugin.json","Seleziona la cartella che contiene plugin.json"))
        if path:self.select(Path(path))

    def edit(self):
        from source_editor import Source
        try:
            if not self.source or not self.source.isVisible():
                if self.source:self.source.deleteLater()
                self.source=Source(self,tr)
            self.source.show()
            self.source.raise_()
            self.source.activateWindow()
        except (ValueError,OSError) as exc:self.problem(exc)

    def select(self,path):
        if self.source and self.source.isVisible() and not self.source.close():return
        self.folder=path
        self.path.setText(str(path))
        self.enable()
        self.inspect()

    def new(self):
        from contract import validate_id
        try:
            key=self.key.text().strip()
            validate_id(key)
            if not self.author.text().strip() or not self.name.text().strip():
                raise ValueError(tr("Enter author and name","Inserisci autore e nome"))
            parent=QFileDialog.getExistingDirectory(self,tr("Parent folder","Cartella in cui creare il plugin"))
            if not parent:return
            path=Path(parent)/key
            create(path,self.author.text().strip(),self.name.text().strip(),
                   "workspace" if self.kind.currentIndex() else "image_reader")
            self.select(path)
        except (OSError,ValueError) as exc:self.problem(exc)

    def problem(self,exc):
        hint=tr("Check the ID and files.","Verifica ID e file.")
        if isinstance(exc,FileExistsError):hint=tr("Choose a new name. Nothing overwritten.","Scegli un altro nome. Nessun file sovrascritto.")
        if isinstance(exc,SyntaxError):hint=tr("Correct the Python syntax.","Correggi la sintassi Python.")
        if isinstance(exc,ModuleNotFoundError):hint="python -m pip install PySide6-Essentials Pillow"
        self.log.setPlainText(hint+"\n"+str(exc))

    def inspect(self):
        if self.source and self.source.isVisible() and self.source.code.document().isModified():
            self.log.setPlainText(tr("Save the changes in the code editor first.","Salva prima le modifiche nell'editor codice."))
            return
        try:
            info=check(self.folder)
            script="reader.py" if info["kind"]=="image_reader" else "workspace.py"
            self.log.setPlainText(f"OK   {info['id']}   v{info['version']}\n"+
                tr("Edit ","Modifica ")+script+tr(" with Code editor, save and run again."," con Editor codice, salva e riprova."))
            return info
        except (ValueError,OSError,SyntaxError,RecursionError) as exc:self.problem(exc)

    def run(self,custom,language=None):
        if not self.inspect():return
        args=["-B","-X","utf8",str(ROOT/"ave.py"),"run",str(self.folder)]
        if language:args.extend(["--language",language])
        if custom:
            path=QFileDialog.getOpenFileName(self,"PNG / JPEG / WebP","","Images (*.png *.jpg *.jpeg *.webp)")[0]
            if not path:return
            args.extend(["--image",path])
        if QMessageBox.question(self.source if self.source and self.source.isVisible() else self,"Plugin Studio",tr("Run trusted code with your user permissions?","Eseguire il codice con i tuoi permessi? Procedi solo se conosci il codice.")+"\n"+str(self.folder),
            QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.log.setPlainText(tr("Running…","Prova in corso…"))
        self.proc.setProcessChannelMode(QProcess.MergedChannels)
        self.proc.start(sys.executable,args)
        self.enable()

    def finished(self,code,status):
        data=bytes(self.proc.readAllStandardOutput()).decode("utf8","replace")
        if "No module named 'PIL'" in data:
            data+=tr("\nInstall Pillow with ","\nInstalla Pillow con ")+f'"{sys.executable}" -m pip install Pillow'
        self.log.setPlainText(data[-12000:] or f"Exit {code}")
        self.enable()

    def error(self,*args):
        self.log.setPlainText(self.proc.errorString())
        self.enable()

    def package(self):
        info=self.inspect()
        if not info:return
        try:
            available=catalogs(self.folder)
            full=False
            if available:
                locale=", ".join(k.split("/")[1] for k in available)
                choice=QMessageBox.question(self,"ZIP",
                    tr("Include translations?","Includere le traduzioni?")+" "+locale+"\n"+
                    tr("Yes: full installation. No: code only for updates.",
                       "S\u00ec per l'installazione completa. No per il solo codice degli aggiornamenti."),
                    QMessageBox.Yes|QMessageBox.No|QMessageBox.Cancel,QMessageBox.Cancel)
                if choice==QMessageBox.Cancel:return
                full=choice==QMessageBox.Yes
            suffix="-full" if full else ""
            default=self.folder.parent/f"{info['id']}-{info['version']}{suffix}.zip"
            name=QFileDialog.getSaveFileName(self,"ZIP",str(default),"ZIP (*.zip)")[0]
            if not name:return
            count=pack(self.folder,Path(name),full)
            self.log.setPlainText(tr("Created ","Creato ")+name+"\n"+
                tr("Included catalogs: ","Cataloghi inclusi: ")+str(count)+"\n"+
                tr("Install via Settings > Plugins > Install plugin from ZIP.",
                   "Installa da Impostazioni > Plugin > Installa plugin da ZIP."))
        except (OSError,ValueError,SyntaxError,RecursionError) as exc:self.problem(exc)

    def closeEvent(self,event):
        if self.proc.state()!=QProcess.NotRunning:
            self.log.setPlainText(tr("Finish the trial or close the preview first.","Attendi la fine della prova o chiudi prima l’anteprima."))
            event.ignore()
        elif self.source and self.source.isVisible() and not self.source.close():
            event.ignore()


if __name__=="__main__":
    app=QApplication([])
    studio=Studio()
    studio.show()
    sys.exit(app.exec())
