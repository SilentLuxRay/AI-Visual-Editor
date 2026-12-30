"""Data-only language packs. English message IDs are the built-in fallback."""
import json,re
from pathlib import Path
from PySide6.QtCore import QSettings,QTranslator,QLibraryInfo,QSignalBlocker
from PySide6.QtGui import QAction,QActionGroup
from PySide6.QtWidgets import QSpinBox,QApplication,QAbstractButton,QLabel,QLineEdit,QComboBox,QWidget
from percorsi import APP

ROOT=APP/"languages"
current="en"
_catalogs={}
_seen={}
_qt=None

def _read(path):
    if path.is_symlink() or path.parent.is_symlink() or path.stat().st_size>2_000_000:return {}
    doc=json.loads(path.read_bytes())
    if not isinstance(doc,dict) or doc.get("language")!=path.parent.name or doc.get("component")!=path.stem:return {}
    if not isinstance(doc.get("translations"),dict):return {}
    return doc

def available():
    found={"en":"English"}
    if not ROOT.is_dir():return found
    for path in sorted(ROOT.glob("*/core.json")):
        code=path.parent.name
        if code=="en" or not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})?",code):continue
        try:name=_read(path).get("name")
        except (ValueError,OSError,RecursionError):continue
        if isinstance(name,str) and name.strip() and name.isprintable() and len(name)<=60:found[code]=name
    return found

def _valid_entries(entries):
    return {k:v for k,v in entries.items() if isinstance(v,str) and v.strip()
                and len(v)<=4096 and sorted(re.findall(r"\{[^{}]*\}",k))==sorted(re.findall(r"\{[^{}]*\}",v))
                and "<" not in v and "\x00" not in v}

def reload_component(pid):
    if current=="en":return
    try:doc=_read(ROOT/current/(pid+".json"))
    except (ValueError,OSError,RecursionError):return
    _catalogs[pid]=_valid_entries(doc.get("translations",{}))

def configure(code):
    global current,_catalogs,_qt
    catalogs={}
    if code!="en" and code in available():
        for path in (ROOT/code).glob("*.json"):
            try:entries=_read(path).get("translations",{})
            except (ValueError,OSError,RecursionError):continue
            catalogs[path.stem]=_valid_entries(entries)
    current=code if "core" in catalogs else "en"
    _catalogs=catalogs
    app=QApplication.instance()
    if not app:return
    if _qt is not None:app.removeTranslator(_qt);_qt.deleteLater()
    _qt=QTranslator(app)
    if current!="en" and _qt.load("qtbase_"+current.replace("-","_"),QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(_qt)

def get_current_language():
    return current

def translator(component):
    def translate(key,*args):
        text=_catalogs.get(component,{}).get(key,key)
        if args:
            parts=text.split("{}")
            if len(parts)!=len(args)+1:parts=key.split("{}")
            return parts[0]+"".join(str(value)+suffix for value,suffix in zip(args,parts[1:]))
        if key:_seen.setdefault(component,set()).add(key)
        return text
    return translate

L=translator("core")

def install_menu(editor,menu):
    sub=menu.addMenu(L("Language"))
    editor.language_menu=sub
    group=QActionGroup(sub)
    for code,name in available().items():
        action=sub.addAction(name)
        action.setData(code)
        action.setCheckable(True)
        action.setChecked(code==current)
        group.addAction(action)
    group.triggered.connect(lambda action:editor.guard(lambda:change(editor,action.data())))

def _refresh(root,lookup):
    # Only chrome. User content in editors, lists and resource models is never translated.
    for obj in [root,*root.findChildren(QWidget),*root.findChildren(QAction)]:
        parent=obj
        while parent is not None and parent!=root and not parent.property("aveLanguageRoot"):
            parent=parent.parent()
        if parent is not None and parent!=root:continue
        def update(getter,setter):
            value=getter()
            if value in lookup:setter(lookup[value])
        if isinstance(obj,(QAbstractButton,QLabel,QAction)):
            if not isinstance(obj,QAction) or not obj.isCheckable():
                update(obj.text,obj.setText)
        if isinstance(obj,QSpinBox):update(obj.specialValueText,obj.setSpecialValueText)
        if isinstance(obj,(QLineEdit,QComboBox)):
            update(obj.placeholderText,obj.setPlaceholderText)
        update(obj.toolTip,obj.setToolTip)
        if isinstance(obj,QWidget):
            update(obj.accessibleName,obj.setAccessibleName)
            if obj.isWindow():update(obj.windowTitle,obj.setWindowTitle)

def _combo(box,lookup,limit=None):
    if box is None:return
    with QSignalBlocker(box):
        for i in range(box.count() if limit is None else min(limit,box.count())):
            text=box.itemText(i)
            if text in lookup:box.setItemText(i,lookup[text])

def change(editor,code):
    old=_catalogs
    editor.settings.setValue("ui/language",code)
    editor.settings.sync()
    if editor.settings.status()!=QSettings.Status.NoError:
        raise OSError(L("Could not save language preference."))
    configure(code)
    def mapping(component):
        prev=old.get(component,{})
        now=_catalogs.get(component,{})
        return {prev.get(key,key):now.get(key,key) for key in _seen.get(component,())}
    core=mapping("core")
    nav=editor.nav
    # Keep independent component vocabularies, including partially translated plugins.
    subtrees=[]
    for reader,page in nav.pages.items():
        widget=getattr(page,"widget",None)
        if widget is not None:
            widget.setProperty("aveLanguageRoot",True)
            subtrees.append((reader,widget))
    _refresh(editor,core)
    editor.language_menu.setTitle(L("Language"))
    for action in editor.language_menu.actions():action.setChecked(action.data()==current)
    for i,title in enumerate(["Editor","Collage","Gallery"]):nav.tabs.setTabText(i,L(title))
    for reader,page in nav.pages.items():
        nav.tabs.setTabText(nav.stack.indexOf(page),reader.label.replace("&","&&"))
    for action in nav.other.actions():
        reader=getattr(action,"ave_reader",None)
        if reader:action.setText(reader.label.replace("&","&&"))
    for box in (editor.tool,editor.destination):_combo(box,core)
    _combo(editor.texture,core,1)
    box=editor.pickers["frame"]
    with QSignalBlocker(box):
        for i in range(box.count()):
            path=box.itemData(i)
            if path in editor.shape_masks:box.setItemText(i,L("Shape · ")+Path(path).stem)
    if editor.collage:
        c=editor.collage
        for box in (c.fit_mode,c.mode):_combo(box,core)
        _combo(c.frames,core,1)
        c.sync()
    if editor.gallery:
        g=editor.gallery
        for box in (g.kind,g.period,g.crops):_combo(box,core)
        if hasattr(g,'matches'):
            row=g.grid.currentRow()
            attachment=g.links.currentIndex()
            g.show_page(g.page)
            if row>=0:
                g.grid.setCurrentRow(row)
                g.links.setCurrentIndex(attachment)
    if editor.plugins:
        ui=editor.plugins
        _refresh(ui,core)
        _combo(ui.placement,core)
        report=ui.last_report
        index=ui.list.currentRow()
        ui.reload()
        if 0<=index<ui.list.count():ui.list.setCurrentRow(index)
        if report and ui.current()==report[0]:
            ui.last_report=report
            ui.report.setPlainText(report[1])
    for reader,widget in subtrees:
        _refresh(widget,mapping(reader.folder.name))
        hook=getattr(widget,"language_changed",None)
        if callable(hook):hook()
    editor.sync()
