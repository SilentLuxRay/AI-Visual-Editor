from lingue import L
from percorsi import APP
from motore import PYTHON
from PySide6.QtCore import QProcess,QTimer,Qt
from PySide6.QtWidgets import QFileDialog,QListWidget,QListWidgetItem,QRadioButton
"""Preferenze locali di pubblicazione condivise dai progetti."""
import json
from pathlib import Path
from PySide6.QtCore import QSaveFile,QIODevice,QUrl
from PySide6.QtWidgets import (QLineEdit,QTableWidget,QTableWidgetItem,QHeaderView,
    QAbstractItemView,QFormLayout,QDialogButtonBox)
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QTabWidget,QLabel,
    QPushButton,QPlainTextEdit,QCheckBox,QMessageBox,QWidget)

BASE=APP/"profilo"

def link_key(name):
    key=name.strip().strip('"').lower()
    for ext in (".safetensors",".ckpt",".pt",".pth",".bin",".sft"):
        if key.endswith(ext):return key[:-len(ext)].strip()
    return key.strip()

def write_file(path,raw):
    out=QSaveFile(str(path))
    out.setDirectWriteFallback(False)
    if not out.open(QIODevice.WriteOnly) or out.write(raw)!=len(raw) or not out.commit():
        raise OSError(L('Could not save {}. ', path.name)+out.errorString())

class ParameterPicker(QDialog):
    def __init__(self,parent,source,keep):
        super().__init__(parent)
        self.setWindowTitle(L("Import parameters"))
        self.resize(490,430)
        layout=QVBoxLayout(self)
        file=QLabel()
        file.setTextFormat(Qt.PlainText)
        file.setText(Path(source).name)
        file.setToolTip(str(source))
        file.setWordWrap(True)
        layout.addWidget(file)
        self.status=QLabel(L("Reading image metadata…"))
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.items=QListWidget()
        layout.addWidget(self.items,1)
        row=QHBoxLayout()
        layout.addLayout(row)
        self.all=QCheckBox(L("Select all"))
        self.all.setEnabled(False)
        self.all.clicked.connect(self.toggle_all)
        row.addWidget(self.all)
        row.addStretch()
        cancel=QPushButton(L("Cancel"))
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.add=QPushButton(L("Add selected"))
        self.add.setObjectName("primary")
        self.add.setEnabled(False)
        self.add.clicked.connect(self.accept)
        row.addWidget(self.add)
        self.items.itemChanged.connect(self.update_buttons)
        self.timer=QTimer(self)
        self.timer.setSingleShot(True)
        self.process=QProcess(self)
        self.process.finished.connect(self.completed)
        self.process.errorOccurred.connect(self.failed)
        self.timer.timeout.connect(self.process.kill)
        self.process.start(str(PYTHON),["-I","-B",str(APP/"formato238.py")])
        self.process.write(json.dumps(dict(src=str(source),parameter_names=True,keep=keep)).encode()+b"\n")
        self.process.closeWriteChannel()
        self.timer.start(15000)

    def done(self,result):
        self.timer.stop()
        if self.process.state()!=QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(1000)
        super().done(result)

    def failed(self,*_):
        self.timer.stop()
        self.status.setText(L("Could not read the image or its metadata."))

    def completed(self,code,status):
        self.timer.stop()
        if code or status!=QProcess.NormalExit:return self.failed()
        try:
            result=json.loads(bytes(self.process.readAllStandardOutput()))
            names=result["keys"]
            if not isinstance(names,list) or not all(isinstance(n,str) for n in names):raise ValueError
        except (ValueError,TypeError,KeyError):return self.failed()
        if not names:
            self.status.setText(L("All parameters are already covered by your list.") if result.get("found")
                                else L("No Stable Diffusion parameters found. Choose an original image."))
            return
        self.status.setText(L("New parameters: {}. Only names are added. Choose whether to keep them in the profile.",len(names)))
        self.items.blockSignals(True)
        for name in names:
            item=QListWidgetItem(name,self.items)
            item.setCheckState(Qt.Checked)
        self.items.blockSignals(False)
        self.all.setEnabled(True)
        self.update_buttons()

    def selected(self):
        return [self.items.item(i).text() for i in range(self.items.count())
                if self.items.item(i).checkState()==Qt.Checked]

    def toggle_all(self,checked):
        self.items.blockSignals(True)
        for i in range(self.items.count()):
            self.items.item(i).setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.items.blockSignals(False)
        self.update_buttons()

    def update_buttons(self):
        count=len(self.selected())
        self.all.setChecked(count==self.items.count())
        self.add.setEnabled(count>0)

class PublicationProfile(QDialog):
    def __init__(self,parent=None,folder=BASE):
        super().__init__(parent)
        self.path=folder/"settings.json"
        self.original=self.path.read_bytes()
        data=json.loads(self.original.decode("utf-8-sig"))
        if not isinstance(data,dict) or not isinstance(data.get("texts"),dict):
            raise ValueError(L('Invalid publishing profile.'))
        params=data.get("publication_params")
        if params is None:
            params=json.loads((folder/"params_keep.json").read_text("utf-8-sig"))
        if (not isinstance(params,dict) or not isinstance(params.get("keep"),list)
                or not all(isinstance(v,str) for v in params["keep"])):
            raise ValueError(L('Invalid parameter list.'))
        self.host=parent
        self.saved_params=params
        session=getattr(parent,"session_params",None)
        if session is not None:params=session
        self.data=data
        self.links_path=folder/"model_links.json"
        self.links_original=self.links_path.read_bytes()
        links=json.loads(self.links_original.decode("utf-8-sig"))
        if isinstance(links,dict):links=[dict(name=k,url=v) for k,v in links.items()]
        if not isinstance(links,list) or not all(isinstance(d,dict) and
                all(isinstance(d.get(k),str) for k in ("name","url")) for d in links):
            raise ValueError(L('Invalid custom link list.'))
        self.links=links
        self.links_dirty=False
        self.setWindowTitle(L('Publishing profile'))
        self.resize(680,610)
        box=QVBoxLayout(self)
        box.setContentsMargins(20,18,20,18)
        box.setSpacing(14)
        info=QLabel(L('The parameter set applies to Editor and Collage. Temporary sets expire when you close the app.'))
        info.setWordWrap(True)
        box.addWidget(info)
        tabs=QTabWidget()
        tabs.setStyleSheet("""
            QTabWidget::pane {border:1px solid #354354;background:#161e29;}
            QTabBar::tab {background:#202b39;color:#bdcadd;padding:9px 16px;}
            QTabBar::tab:selected {color:#68dfcc;border-bottom:2px solid #68dfcc;}
        """)
        box.addWidget(tabs,1)
        def page(title):
            w=QWidget()
            tabs.addTab(w,title)
            layout=QVBoxLayout(w)
            layout.setContentsMargins(16,16,16,16)
            return layout
        self.fields={}
        def field(layout,key,title):
            value=data["texts"][key]
            if not isinstance(value,str):raise ValueError(L('Invalid profile field.'))
            layout.addWidget(QLabel(title))
            edit=QPlainTextEdit()
            edit.setPlainText(value)
            edit.setTabChangesFocus(True)
            layout.addWidget(edit)
            self.fields[key]=edit
        filters=page(L('TXT filters'))
        field(filters,"ignore_tags",L('Tags to exclude · one per line'))
        field(filters,"ignore_loras",L('LoRAs to exclude · one name per line'))
        filters.addWidget(QLabel(L('Lines starting with # are comments.')))
        options=page(L('Parameters'))
        self.temporary=QRadioButton(L("Use for this session only"))
        self.permanent=QRadioButton(L("Always use this parameter set"))
        self.temporary.setChecked(session is not None)
        self.permanent.setChecked(session is None)
        options.addWidget(self.temporary)
        options.addWidget(self.permanent)
        self.enabled_filter=QCheckBox(L('Include only the listed parameters in the TXT'))
        self.enabled_filter.setChecked(params.get("enabled",True))
        options.addWidget(self.enabled_filter)
        options.addWidget(QLabel(L('One name per line, e.g. Steps, Seed or CFG scale. You can use * and ?')))
        self.keep=QPlainTextEdit()
        self.keep.setPlainText("\n".join(params["keep"]))
        self.filter_hint=QLabel(L("Filter off. You can edit the list, but all parameters will be included in the TXT."))
        self.filter_hint.setWordWrap(True)
        self.filter_hint.setVisible(not self.enabled_filter.isChecked())
        self.enabled_filter.toggled.connect(self.filter_hint.setHidden)
        options.addWidget(self.filter_hint)
        options.addWidget(self.keep)
        row=QHBoxLayout()
        options.addLayout(row)
        self.source=getattr(getattr(parent,"canvas",None),"source",None)
        self.from_editor=QPushButton(L("From editor image…"))
        self.from_editor.setEnabled(bool(self.source))
        self.from_editor.setToolTip(str(self.source) if self.source else L("Open an image in the editor first."))
        self.from_editor.clicked.connect(lambda:self.import_parameters(self.source))
        row.addWidget(self.from_editor)
        self.from_file=QPushButton(L("Choose image…"))
        self.from_file.clicked.connect(lambda:self.import_parameters())
        row.addWidget(self.from_file)
        restore=QPushButton(L("Restore saved set"))
        restore.clicked.connect(self.restore_parameters)
        row.addWidget(restore)
        links_page=page(L('Links'))
        self.flags={}
        for key,title in [("sdnext_mode",L('SD.Next · use sv_prompt when available')),
                          ("custom_links",L('Use custom model links')),
                          ("civitai_links",L('Include Civitai links'))]:
            check=QCheckBox(title)
            check.setChecked(data.get(key,key!="sdnext_mode"))
            (options if key=="sdnext_mode" else links_page).addWidget(check)
            self.flags[key]=check
        help_text=QLabel(L('Listed names use custom links only. If disabled, the TXT contains no links for those names. Use * and ? for variants.'))
        help_text.setWordWrap(True)
        links_page.addWidget(help_text)
        self.search=QLineEdit()
        self.search.setPlaceholderText(L('Search by model, LoRA or URL…'))
        links_page.addWidget(self.search)
        self.table=QTableWidget(0,2)
        self.table.setHorizontalHeaderLabels([L('Model or LoRA'),"URL"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        links_page.addWidget(self.table,1)
        actions=QHBoxLayout()
        links_page.addLayout(actions)
        self.count=QLabel()
        actions.addWidget(self.count,1)
        for label,fn in [(L('Add…'),lambda:self.edit_link(True)),(L('Edit…'),self.edit_link),
                         (L('Delete'),self.remove_link)]:
            button=QPushButton(label)
            button.setAutoDefault(False)
            button.clicked.connect(lambda checked=False,f=fn:f())
            actions.addWidget(button)
        self.search.textChanged.connect(self.filter_links)
        self.table.cellDoubleClicked.connect(lambda *_:self.edit_link())
        self.refresh_links()
        export_page=page(L("Export"))
        optimize=QCheckBox(L("Optimize PNG files"))
        optimize.setChecked(data.get("optimize_png",True))
        self.flags["optimize_png"]=optimize
        export_page.addWidget(optimize)
        hint=QLabel(L("Use stronger lossless compression for Editor and Collage, including frames. Saving can take longer. Turning this off uses standard PNG compression."))
        hint.setWordWrap(True)
        export_page.addWidget(hint)
        jpeg=QCheckBox(L("Export classic frames as JPEG (quality 95)"))
        jpeg.setChecked(data.get("jpeg_frames",False))
        self.flags["jpeg_frames"]=jpeg
        export_page.addWidget(jpeg)
        note=QLabel(L("Applies to Editor and Collage. JPEG uses a white background for transparency. Main images and shaped frames stay in PNG."))
        note.setWordWrap(True)
        export_page.addWidget(note)
        export_page.addStretch()
        notes=page(L('Texts'))
        field(notes,"footer_note",L('TXT footer'))
        field(notes,"copyright",L('Default copyright for new layers'))
        notes.addWidget(QLabel(L('{NAME} signature    ·    {YEAR} year    ·    {DATE} date')))
        row=QHBoxLayout()
        box.addLayout(row)
        row.addStretch()
        cancel=QPushButton(L('Cancel'))
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        save=QPushButton(L('Save profile'))
        save.setDefault(True)
        save.clicked.connect(self.accept)
        row.addWidget(save)
        self.initial_fields=self.profile_fields()
        self.temporary.toggled.connect(self.update_scope)
        self.keep.textChanged.connect(self.update_scope)
        for field in self.fields.values():field.textChanged.connect(self.update_scope)
        for flag in self.flags.values():flag.toggled.connect(self.update_scope)
        self.save_button=save
        self.update_scope()

    def profile_fields(self):
        return ({k:w.toPlainText() for k,w in self.fields.items()},
                {k:w.isChecked() for k,w in self.flags.items()})

    def update_scope(self):
        if not self.temporary.isChecked():title=L("Save profile")
        elif self.links_dirty or self.profile_fields()!=self.initial_fields:
            title=L("Apply set and save other changes")
        else:title=L("Use without saving")
        self.save_button.setText(title)

    def restore_parameters(self):
        self.keep.setPlainText("\n".join(self.saved_params["keep"]))
        self.enabled_filter.setChecked(self.saved_params.get("enabled",True))
        self.permanent.setChecked(True)

    def import_parameters(self,source=None):
        if not source:
            source=QFileDialog.getOpenFileName(self,L("Import parameters"),"",L("Images (*.png *.jpg *.jpeg *.webp)"))[0]
        if not source:return
        keep=[v.strip() for v in self.keep.toPlainText().splitlines() if v.strip()]
        picker=ParameterPicker(self,source,keep)
        if picker.exec():
            selected=picker.selected()
            if selected:
                self.keep.appendPlainText("\n".join(selected))
                self.temporary.setChecked(True)
        picker.deleteLater()

    def refresh_links(self):
        self.table.setRowCount(len(self.links))
        for row,entry in enumerate(self.links):
            for col,key in enumerate(("name","url")):
                item=QTableWidgetItem(entry[key])
                item.setToolTip(entry[key])
                self.table.setItem(row,col,item)
        self.filter_links()

    def filter_links(self):
        term=self.search.text().strip().casefold()
        shown=0
        for row,entry in enumerate(self.links):
            match=any(term in entry[k].casefold() for k in ("name","url"))
            self.table.setRowHidden(row,not match)
            shown+=int(match)
        self.count.setText(L('{} / {} links', shown, len(self.links)))

    def change_link(self,row,name,url):
        name,url=name.strip(),url.strip()
        key=link_key(name)
        if not key:raise ValueError(L('Enter a model or LoRA name.'))
        if any(i!=row and link_key(d["name"])==key for i,d in enumerate(self.links)):
            raise ValueError(L('Name already exists. Edit the existing link.'))
        address=QUrl(url,QUrl.StrictMode)
        if not address.isValid() or address.scheme() not in ("https","http") or not address.host():
            raise ValueError(L('Enter a full address with https:// or http://.'))
        if row<0:
            row=len(self.links)
            self.links.append({})
        self.links[row].update(name=name,url=url)
        self.links_dirty=True
        self.update_scope()
        self.search.clear()
        self.refresh_links()
        self.table.selectRow(row)
        self.table.scrollToItem(self.table.item(row,0))

    def edit_link(self,add=False):
        row=-1 if add else self.table.currentRow()
        if not add and (row<0 or self.table.isRowHidden(row)):return
        entry={} if add else self.links[row]
        dlg=QDialog(self)
        dlg.setWindowTitle(L('Add link') if add else L('Edit link'))
        dlg.resize(510,160)
        form=QFormLayout(dlg)
        name=QLineEdit(entry.get("name",""))
        name.setPlaceholderText(L('Exact name or model_v*'))
        url=QLineEdit(entry.get("url",""))
        url.setPlaceholderText("https://…")
        form.addRow(L('Model or LoRA'),name)
        form.addRow("URL",url)
        buttons=QDialogButtonBox()
        buttons.addButton(L('Cancel'),QDialogButtonBox.RejectRole)
        buttons.addButton(L('Apply'),QDialogButtonBox.AcceptRole)
        buttons.rejected.connect(dlg.reject)
        buttons.accepted.connect(dlg.accept)
        form.addRow(buttons)
        while dlg.exec():
            try:
                self.change_link(row,name.text(),url.text())
                break
            except ValueError as err:QMessageBox.warning(dlg,L('Links'),str(err))

    def remove_link(self):
        row=self.table.currentRow()
        if row<0 or self.table.isRowHidden(row):return
        if QMessageBox.question(self,L('Links'),L('Delete link for ')+self.links[row]["name"]+"?",
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.links.pop(row)
        self.links_dirty=True
        self.update_scope()
        self.refresh_links()

    def store(self):
        data=dict(self.data)
        data["texts"]=dict(data["texts"],**{k:w.toPlainText() for k,w in self.fields.items()})
        data.update({k:w.isChecked() for k,w in self.flags.items()})
        keep=[v.strip() for v in self.keep.toPlainText().splitlines() if v.strip()]
        params=dict(enabled=self.enabled_filter.isChecked(),keep=keep)
        temporary=self.temporary.isChecked()
        if temporary and self.host is None:
            raise ValueError(L("Open the profile from the editor to use a temporary set."))
        if temporary and not self.links_dirty and self.profile_fields()==self.initial_fields:
            self.host.session_params=params
            return
        unchanged=(params["enabled"]==self.saved_params.get("enabled",True)
                   and params["keep"]==self.saved_params["keep"])
        if not temporary and not unchanged:data["publication_params"]=params
        if not temporary and unchanged and self.host is not None and not self.links_dirty and self.profile_fields()==self.initial_fields:
            self.host.session_params=None
            return
        raw=json.dumps(data,ensure_ascii=False,indent=2).encode("utf8")
        if self.path.read_bytes()!=self.original:
            raise ValueError(L('Profile changed on disk. Reopen it before saving.'))
        if self.links_dirty:
            if self.links_path.read_bytes()!=self.links_original:
                raise ValueError(L('Links changed on disk. Reopen the profile.'))
            updated=json.dumps(self.links,ensure_ascii=False,indent=2).encode("utf8")
            write_file(self.links_path,updated)
        try:write_file(self.path,raw)
        except OSError:
            if self.links_dirty and self.links_path.read_bytes()==updated:
                write_file(self.links_path,self.links_original)
            raise
        if self.links_dirty:
            self.links_original=updated
            self.links_dirty=False
        self.original=raw
        self.data=data
        self.initial_fields=self.profile_fields()
        if not temporary:self.saved_params=params
        if self.host is not None:self.host.session_params=params if temporary else None

    def accept(self):
        try:self.store()
        except (OSError,ValueError) as err:
            QMessageBox.warning(self,L('Profile not saved'),str(err))
            return
        super().accept()
