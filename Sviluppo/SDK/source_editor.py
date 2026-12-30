"""Editor and catalog tools for Plugin Studio."""
import ast
import io
import json
import keyword
import re
import tokenize
from pathlib import Path
from PySide6.QtCore import Qt,QSaveFile,QIODevice,QLocale
from PySide6.QtGui import (QColor,QSyntaxHighlighter,QTextCursor,
    QTextCharFormat,QShortcut,QKeySequence,QPainter)
from PySide6.QtWidgets import (QWidget,QPlainTextEdit,QVBoxLayout,QHBoxLayout,
    QPushButton,QLabel,QLineEdit,QMessageBox,QDialog,QTableWidget,QTableWidgetItem,
    QHeaderView,QComboBox,QTextEdit)
from contract import unique,validate_id


def catalog_path(folder,code):
    validate_id(folder.name)
    if code=="en" or not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})?",code):
        raise ValueError("Use it, fr, ja, pt-BR … (English is built in)")
    root=folder.parent.parent if folder.parent.name=="plugins" else folder
    return root/"languages"/code/(folder.name+".json")


def read(path):
    if path.is_symlink() or any(p.is_symlink() for p in path.parents[:2]):
        raise ValueError("Linked paths are not supported")
    return path.read_bytes() if path.exists() else None


def write(path,old,data):
    if read(path)!=old:
        raise ValueError("File changed on disk. Reload before saving: "+str(path))
    path.parent.mkdir(parents=True,exist_ok=True)
    file=QSaveFile(str(path))
    if not file.open(QIODevice.WriteOnly) or file.write(data)!=len(data) or not file.commit():
        raise OSError(file.errorString())


def catalog(path,raw):
    code=path.parent.name
    if raw is None:
        return dict(language=code,name=QLocale(code).nativeLanguageName() or code,
                    component=path.stem,translations={})
    doc=json.loads(raw,object_pairs_hook=unique)
    if (not isinstance(doc,dict) or doc.get("language")!=code or doc.get("component")!=path.stem
        or not isinstance(doc.get("translations"),dict)
        or not all(isinstance(v,str) for v in doc["translations"].values())):
        raise ValueError("Invalid catalog: "+str(path))
    return doc


def valid(key,value):
    tokens=lambda s:sorted(re.findall(r"\{[^{}]*\}",s))
    return not value or (value.strip() and len(value)<=4096 and "<" not in value and "\0" not in value
                         and tokens(key)==tokens(value))


def keys(source):
    tree=ast.parse(source)
    return list(dict.fromkeys(n.args[0].value for n in ast.walk(tree)
        if isinstance(n,ast.Call) and ((isinstance(n.func,ast.Name) and n.func.id=="L")
        or (isinstance(n.func,ast.Attribute) and n.func.attr=="L" and
            isinstance(n.func.value,ast.Name) and n.func.value.id=="self"))
        and n.args and isinstance(n.args[0],ast.Constant) and isinstance(n.args[0].value,str)
        and n.args[0].value))


def localized(source,offset,pid):
    """Wrap one literal and preserve module docstrings, future imports and comments."""
    tree=ast.parse(source)
    lines=source.splitlines(True)
    pos=lambda pair:sum(map(len,lines[:pair[0]-1]))+pair[1]
    for tok in tokenize.generate_tokens(io.StringIO(source).readline):
        if tok.type==tokenize.STRING and pos(tok.start)<=offset<=pos(tok.end):
            start,end=pos(tok.start),pos(tok.end)
            break
    else:raise ValueError("Select an English string literal")
    try:literal=ast.literal_eval(tok.string)
    except ValueError:raise ValueError("Use a plain string like L('Page {}', number)") from None
    if not any(isinstance(n,ast.Constant) and n.lineno==tok.start[0] and
               n.col_offset==len(lines[tok.start[0]-1][:tok.start[1]].encode()) and
               n.end_lineno==tok.end[0] and n.end_col_offset==len(lines[tok.end[0]-1][:tok.end[1]].encode())
               for n in ast.walk(tree)):
        raise ValueError("Select one complete string")
    if not isinstance(literal,str) or not literal.strip():raise ValueError("Expected text")
    if tok.start[0]==tree.body[0].lineno and ast.get_docstring(tree) is not None:
        raise ValueError("Module documentation")
    result=source[:start]+"L("+tok.string+")"+source[end:]
    if re.search(r"\bL\s*\(\s*$",source[:start]):return source
    bindings=[n for n in tree.body if isinstance(n,ast.Assign) and
              any(isinstance(t,ast.Name) and t.id=="L" for t in n.targets)]
    if not bindings:
        if any((isinstance(n,ast.alias) and (n.asname or n.name) in ("L","translator"))
               or (isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in ("L","translator"))
               or (isinstance(n,ast.arg) and n.arg=="L") for n in ast.walk(tree)):
            raise ValueError("L or translator already in use")
        if any(isinstance(n,ast.Name) and n.id=="L" and isinstance(n.ctx,ast.Store) for n in ast.walk(tree)):
            raise ValueError("L already in use")
        # Insert before the first executable statement, after the module preamble.
        first=next(n for i,n in enumerate(tree.body) if not (
            (i==0 and ast.get_docstring(tree) is not None) or
            (isinstance(n,ast.ImportFrom) and n.module=="__future__")))
        line=min([first.lineno]+[d.lineno for d in getattr(first,"decorator_list",[])])
        at=pos((line,0))
        result=result[:at]+f'from lingue import translator\nL = translator("{pid}")\n\n'+result[at:]
    elif not any(isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name)
                 and n.value.func.id=="translator" and n.value.args and
                 isinstance(n.value.args[0],ast.Constant) and n.value.args[0].value==pid for n in bindings):
        raise ValueError("L already in use")
    if literal not in keys(result):raise ValueError("Select a single literal")
    return result


def units(text):
    return len(text.encode("utf-16-le"))//2


class Colors(QSyntaxHighlighter):
    pattern=re.compile(r"""(?P<comment>\#.*)|(?P<string>(?:[rfbuRFBU]{0,2})(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'))|(?P<number>\b\d+(?:\.\d+)?)|(?P<word>\b\w+\b)""")
    def highlightBlock(self,text):
        text=text[:6000]
        for m in self.pattern.finditer(text):
            color={"comment":"#91a7a5","string":"#b3df99","number":"#ffc184"}.get(m.lastgroup)
            if m.lastgroup=="word":
                if keyword.iskeyword(m[0]):color="#dba4ff"
                elif m[0]=="L":color="#61ead8"
                elif text[m.end():].lstrip().startswith("("):color="#84c9ff"
            if color:self.setFormat(units(text[:m.start()]),units(m[0]),QColor(color))


class Numbers(QWidget):
    def paintEvent(self,event):
        edit=self.parent()
        p=QPainter(self)
        p.setPen(QColor("#8197b5"))
        b=edit.firstVisibleBlock()
        while b.isValid():
            y=int(edit.blockBoundingGeometry(b).translated(edit.contentOffset()).top())
            if y>self.height():break
            p.drawText(0,y,48,edit.fontMetrics().height(),Qt.AlignRight|Qt.AlignVCenter,str(b.blockNumber()+1))
            b=b.next()
        p.end()


class Code(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setStyleSheet("background:#101722;color:#e5eaf2;font:11pt Consolas;padding:0;border:0")
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ")*4)
        self.setViewportMargins(62,0,0,0)
        self.colors=Colors(self.document())
        self.numbers=Numbers(self)
        self.updateRequest.connect(lambda *_:self.numbers.update())
        self.cursorPositionChanged.connect(self.mark)
    def mark(self):
        sel=QTextEdit.ExtraSelection()
        sel.cursor=self.textCursor()
        sel.cursor.clearSelection()
        sel.format.setBackground(QColor("#213047"))
        sel.format.setProperty(QTextCharFormat.FullWidthSelection,True)
        self.setExtraSelections([sel])
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.numbers.setGeometry(0,0,58,self.height())
    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Tab and not self.textCursor().hasSelection():
            self.insertPlainText(" "*(4-self.textCursor().positionInBlock()%4))
            return
        if event.key() in (Qt.Key_Return,Qt.Key_Enter):
            line=self.textCursor().block().text()
            prefix=re.match(r"\s*",line)[0]
            super().keyPressEvent(event)
            self.insertPlainText(prefix+("    " if line.rstrip().endswith(":") else ""))
            return
        super().keyPressEvent(event)

class Translations(QDialog):
    def __init__(self,parent,path,strings,tr):
        super().__init__(parent)
        self.trx=tr
        self.setWindowTitle(tr("Translations","Traduzioni")+" · "+path.parent.name)
        self.resize(880,560)
        self.path=path
        self.raw=read(path)
        self.doc=catalog(path,self.raw)
        existing=self.doc["translations"]
        self.allkeys=list(dict.fromkeys([*strings,*existing]))
        layout=QVBoxLayout(self)
        label=QLabel(str(path))
        label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(label)
        self.status=QLabel()
        layout.addWidget(self.status)
        self.table=QTableWidget(len(self.allkeys),2)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setHorizontalHeaderLabels(["English",tr("Translation","Traduzione")])
        self.table.setStyleSheet("QHeaderView::section{background:#263244;padding:6px} QTableWidget{gridline-color:#374659}")
        layout.addWidget(self.table)
        for i,k in enumerate(self.allkeys):
            key=QTableWidgetItem(k)
            key.setFlags(key.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(i,0,key)
            self.table.setItem(i,1,QTableWidgetItem(existing.get(k,"")))
        self.table.itemChanged.connect(self.count)
        row=QHBoxLayout()
        layout.addLayout(row)
        for text,action in [(tr("Cancel","Annulla"),self.reject),(tr("Save catalog","Salva catalogo"),self.save)]:
            btn=QPushButton(text)
            btn.clicked.connect(action)
            row.addWidget(btn)
        self.count()

    def count(self):
        missing=sum(not self.table.item(i,1).text().strip() for i in range(len(self.allkeys)))
        self.status.setText(f"{missing} / {len(self.allkeys)} "+self.trx("missing · Empty uses English","da tradurre · Se vuoto usa l’inglese"))

    def save(self):
        result={}
        for i,key in enumerate(self.allkeys):
            val=self.table.item(i,1).text()
            if not valid(key,val):
                self.table.setCurrentCell(i,1)
                self.status.setText(self.trx("Check placeholders and text at row ","Verifica segnaposto e testo alla riga ")+str(i+1))
                return
            result[key]=val
        try:
            data=(json.dumps(dict(self.doc,translations=result),indent=2,ensure_ascii=False)+"\n").encode()
            if len(data)>2000000:raise ValueError("Catalog > 2 MB")
            write(self.path,self.raw,data)
            self.accept()
        except (ValueError,OSError) as exc:self.status.setText(str(exc))


class Source(QWidget):
    def __init__(self,studio,tr):
        super().__init__(studio,Qt.Window)
        self.studio=studio
        self.trx=tr
        self.folder=studio.folder
        self.resize(1080,720)
        self.setWindowTitle("Plugin Studio  /  "+self.folder.name+" [*]")
        layout=QVBoxLayout(self)
        top=QHBoxLayout()
        layout.addLayout(top)
        self.files=QComboBox()
        self.workspace=(self.folder/"workspace.py").exists()
        self.files.addItems(["workspace.py" if self.workspace else "reader.py","plugin.json"])
        top.addWidget(self.files)
        def button(row,text,fn,shortcut=None):
            b=QPushButton(text)
            row.addWidget(b)
            b.clicked.connect(fn)
            if shortcut:
                s=QShortcut(QKeySequence(shortcut),self)
                s.activated.connect(fn)
                b.setToolTip(shortcut)
            return b
        button(top,tr("Save","Salva"),self.save,"Ctrl+S")
        button(top,tr("Check","Controlla"),self.verify,"F4")
        button(top,tr("Run","Prova"),self.run,"F5")
        top.addStretch()
        self.search=QLineEdit()
        self.search.setPlaceholderText(tr("Find · Ctrl+F","Trova · Ctrl+F"))
        top.addWidget(self.search)
        self.search.returnPressed.connect(self.find)
        QShortcut(QKeySequence("Ctrl+F"),self,activated=self.search.setFocus)
        self.tools=QWidget()
        row=QHBoxLayout(self.tools)
        row.setContentsMargins(0,0,0,0)
        layout.addWidget(self.tools)
        self.lang=QComboBox()
        self.lang.setEditable(True)
        self.lang.addItems(["it","fr","ja","de","es","pt-BR","en"])
        row.addWidget(QLabel(tr("Language","Lingua")))
        row.addWidget(self.lang)
        button(row,tr("Mark string","Segna frase"),self.wrap,"Ctrl+L")
        button(row,tr("Sync translations","Sincronizza traduzioni"),self.sync)
        row.addWidget(QLabel(tr("Place the cursor inside an English string","Posiziona il cursore in una frase inglese")))
        row.addStretch()
        self.code=Code()
        layout.addWidget(self.code,1)
        self.status=QLabel()
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(self.status)
        self.output=QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumHeight(116)
        self.output.hide()
        layout.addWidget(self.output)
        self.studio.proc.finished.connect(self.report)
        self.code.modificationChanged.connect(self.setWindowModified)
        self.load(0)
        self.files.activated.connect(self.change)

    def load(self,index):
        path=self.folder/self.files.itemText(index)
        raw=read(path)
        if raw is None or len(raw)>1000000:raise ValueError(str(path))
        self.code.setPlainText(raw.decode("utf-8-sig"))
        self.index,self.path,self.raw=index,path,raw
        self.tools.setVisible(self.workspace and index==0)
        self.status.setText(str(path))
        self.code.document().setModified(False)

    def change(self,index):
        try:
            if index!=self.index and self.leave():self.load(index)
        except (ValueError,OSError) as e:self.status.setText(str(e))
        self.files.setCurrentIndex(self.index)

    def leave(self):
        if not self.code.document().isModified():return True
        action=QMessageBox.question(self,"Plugin Studio",self.trx("Save changes?","Salvare le modifiche?"),
            QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)
        return action==QMessageBox.Discard or (action==QMessageBox.Save and self.save())

    def closeEvent(self,event):
        if not self.leave():event.ignore()

    def find(self):
        if not self.code.find(self.search.text()):
            self.code.moveCursor(QTextCursor.Start)
            self.code.find(self.search.text())

    def save(self):
        try:
            if read(self.path)!=self.raw:raise ValueError(self.trx("Changed on disk. Reopen the file.","File cambiato sul disco. Riaprilo prima di salvare."))
            if self.code.document().isModified():
                text=self.code.toPlainText()
                if b"\r\n" in self.raw:text=text.replace("\n","\r\n")
                data=text.encode("utf-8-sig" if self.raw.startswith(b"\xef\xbb\xbf") else "utf8")
                write(self.path,self.raw,data)
                self.raw=data
                self.code.document().setModified(False)
            self.status.setText(str(self.path))
            return True
        except (ValueError,OSError) as e:self.status.setText(str(e))
        return False

    def report(self,*args):
        if self.isVisible() and self.folder==self.studio.folder:
            self.output.setPlainText(self.studio.log.toPlainText())
            self.output.show()

    def verify(self):
        self.output.hide()
        try:
            if self.index:json.loads(self.code.toPlainText(),object_pairs_hook=unique)
            else:ast.parse(self.code.toPlainText(),feature_version=(3,10))
        except (ValueError,SyntaxError,RecursionError) as e:
            line=getattr(e,"lineno",None)
            if line:
                block=self.code.document().findBlockByNumber(line-1)
                if block.isValid():
                    self.code.setTextCursor(QTextCursor(block))
                    self.code.centerCursor()
            self.status.setText(str(e))
            return False
        if self.save():
            info=self.studio.inspect()
            self.status.setText(self.studio.log.toPlainText().splitlines()[0] if info else self.studio.log.toPlainText())
            return bool(info)

    def run(self):
        if self.verify() and self.studio.actions[2].isEnabled():
            self.studio.run(False,self.lang.currentText().strip() if self.workspace else None)

    def wrap(self):
        if self.index or not self.workspace:return
        try:
            catalog_path(self.folder,self.lang.currentText().strip())
            text=self.code.toPlainText()
            cur=self.code.textCursor()
            off=len(text.encode("utf-16-le")[:2*cur.selectionStart()].decode("utf-16-le"))
            result=localized(text,off,self.folder.name)
            if result!=text:
                cur.select(QTextCursor.Document)
                cur.insertText(result)
                cur.setPosition(min(units(result),units(text[:off])+units(result)-units(text)-1))
                self.code.setTextCursor(cur)
            self.sync()
        except (ValueError,SyntaxError,tokenize.TokenError,RecursionError) as e:self.status.setText(str(e))

    def sync(self):
        try:
            path=catalog_path(self.folder,self.lang.currentText().strip())
            strings=keys(self.code.toPlainText())
            info=json.loads(read(self.folder/"plugin.json"))
            strings.extend(info[k] for k in ("name","description") if isinstance(info.get(k),str) and info[k])
            dlg=Translations(self,path,strings,self.trx)
            if dlg.exec():self.status.setText(self.trx("Catalog saved. Save the code with Ctrl+S. ","Catalogo salvato. Salva il codice con Ctrl+S. ")+str(path))
            dlg.deleteLater()
        except (OSError,SyntaxError,ValueError,TypeError,AttributeError,RecursionError) as e:self.status.setText(str(e))
