if __name__=="__main__" and "_ave_ready" not in globals():
    from avvia_update import start
    start()
    raise SystemExit

import maniglie as grips
from lingue import L
from PySide6.QtCore import QSize
from interfaccia import commit_number,MirrorControls,STYLE,Combo,Number,Slider,line,panel,heading,decorate,icon
from PySide6.QtWidgets import QSizePolicy,QScrollArea,QSplitter,QAbstractItemView
from testi import PresetManager,TextDialog,decode,encode,PRESETS,preset_values
import json
import sys
from pathlib import Path
from dataclasses import replace
from PySide6.QtCore import Qt,QPointF,QRectF,QSettings
from PySide6.QtWidgets import QMenu,QComboBox,QInputDialog
from pubblicazione import OVERLAYS,target,publish,BASE,AlreadySaved,has_visible_mosaic
from anteprima_export import CheckExport
from PySide6.QtGui import QDesktopServices,QIcon
from PySide6.QtCore import QUrl
from PySide6.QtGui import QPainter,QColor,QPen,QBrush,QKeySequence,QAction,QPolygonF
from PySide6.QtWidgets import (QApplication,QWidget,QMainWindow,QPushButton,QLabel,
    QVBoxLayout,QHBoxLayout,QListWidget,QSpinBox,QMessageBox,QFileDialog,QFrame,QFormLayout,QSlider)
from livelli import Canvas
from galleria import Gallery,roots
from navigazione import Navigation,Workspace,shortcuts
from percorsi import encode_path,decode_path,migrate,canvas_paths
from cartelle import Folders,frame_dirs
from profilo_pubblicazione import PublicationProfile
from identita import read_seed,copyright_default,stamp_info,stamped
from mosaico import Stroke
from progetti import Project
from avvio import Studio

TEAL=QColor("#63dfc7")

class Surface(QWidget):
    def __init__(self,editor):
        super().__init__()
        self.editor=editor
        self.setMinimumSize(320,340)
        self.drag=None
        self.preview=None
        self.zoom=1.0
        self.pan=QPointF()
        self.panning=None
        self.concealed=False
        self.mark=None
        self.hover=None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setAcceptDrops(True)
        self.setCursor(Qt.OpenHandCursor)

    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls():e.acceptProposedAction()

    def dropEvent(self,e):
        paths=[u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:self.editor.guard(lambda:self.editor.import_paths(paths))

    def fit_scale(self):
        s=self.editor.canvas.state
        return min((self.width()-56)/s.width,(self.height()-56)/s.height) if s.width else 1.

    def frame(self):
        s=self.editor.canvas.state
        k=self.fit_scale()*self.zoom
        return k,QPointF((self.width()-s.width*k)/2,(self.height()-s.height*k)/2)+self.pan

    def reset_view(self):
        self.mark=None
        self.zoom=1.
        self.pan=QPointF()
        restore=self.preview is not None
        self.drag=self.preview=self.panning=None
        if restore:self.editor.sync()
        self.setCursor(Qt.ArrowCursor if self.concealed else Qt.OpenHandCursor)
        self.update()

    def update_readout(self):
        if not hasattr(self.editor,"zoom_readout"):return
        scale=self.fit_scale()*self.zoom*100
        self.editor.zoom_readout.setText(f"{scale:.1f}%" if self.editor.canvas.state.width else "—")

    def resizeEvent(self,e):
        self.update_readout()
        super().resizeEvent(e)

    def magnify(self,factor,point=None):
        if self.concealed or self.drag or self.mark or self.panning or not self.editor.canvas.state.width:return
        old=self.zoom
        native=1/self.fit_scale()
        self.zoom=max(min(.1,native),min(max(32.,native),old*factor))
        center=QPointF(self.width()/2,self.height()/2)
        anchor=(point if point is not None else center)-center
        self.pan=anchor+(self.pan-anchor)*(self.zoom/old)
        self.update_readout()
        self.update()

    def wheelEvent(self,e):
        if e.modifiers() & Qt.ControlModifier:
            steps=e.angleDelta().y()/120 or e.pixelDelta().y()/120
            self.magnify(1.2**max(-8,min(8,steps)),e.position())
            e.accept()
        else:e.ignore()

    def conceal(self):
        self.mark=None
        self.concealed=not self.concealed
        restore=self.preview is not None
        self.drag=self.preview=self.panning=None
        if restore:self.editor.sync()
        self.setCursor(Qt.ArrowCursor if self.concealed else Qt.OpenHandCursor)
        self.update()

    def paintEvent(self,e):
        c=self.editor.canvas
        s=self.preview or c.state
        p=QPainter(self)
        try:
            p.fillRect(self.rect(),QColor("#0d121b"))
            if self.concealed:
                p.setPen(TEAL)
                p.drawText(self.rect(),Qt.AlignCenter,L('Preview hidden    •    Ctrl+H to show'))
                return
            if not s.width:
                p.setPen(QColor("#263141"))
                for i in range(12,self.width(),24):
                    for j in range(12,self.height(),24):p.drawPoint(i,j)
                box=QRectF(26,self.height()/2-102,self.width()-52,204)
                p.setPen(QPen(QColor("#42586a"),1,Qt.DashLine))
                p.setBrush(QColor("#151f2c"))
                p.drawRoundedRect(box,14,14)
                p.setPen(TEAL)
                f=p.font();f.setPixelSize(34);p.setFont(f)
                p.drawText(box.translated(0,-39),Qt.AlignCenter,"＋")
                f.setPixelSize(17);p.setFont(f)
                p.drawText(box,Qt.AlignCenter,L('Open or drop images here'))
                f.setPixelSize(13);p.setFont(f);p.setPen(QColor("#aec0d2"))
                p.drawText(box.translated(0,34),Qt.AlignCenter,"PNG   ·   JPEG   ·   WebP   ·   BMP")
                return
            k,o=self.frame()
            r=QRectF(o.x(),o.y(),k*s.width,k*s.height)
            p.fillRect(r,QColor("#cfd4db"))
            p.fillRect(r,QBrush(QColor("#aeb6c1"),Qt.Dense4Pattern))
            p.translate(o);p.scale(k,k)
            c.paint(p,s)
            if self.hover is not None and not self.mark and self.editor.tool.currentData()=="brush" and self.editor.can_mosaic():
                radius=self.editor.diameter.value()*s.layers[s.index].scale/200
                center=(self.hover-o)/k
                p.setPen(QPen(QColor("#16212d"),3/k))
                p.drawEllipse(center,radius,radius)
                p.setPen(QPen(TEAL,1.5/k))
                p.drawEllipse(center,radius,radius)
            if self.mark and self.mark[0] is s:
                l=s.layers[s.index]
                im=c.images[l.path]
                p.save()
                p.setTransform(l.matrix(im),True)
                p.setClipRect(im.rect())
                p.setPen(QPen(TEAL,1.5/k*100/l.scale))
                p.setBrush(QColor(84,222,204,90))
                p.drawPath(self.stroke().shape())
                p.restore()
            if s.index>=0:
                l=s.layers[s.index]
                if not l.visible:return
                im=c.images[l.path]
                p.setPen(QPen(TEAL,1.5/k,Qt.DashLine))
                p.drawPolygon(l.matrix(im).map(QPolygonF(QRectF(im.rect()))))
                grips.draw(p,self.handles(s),k)
        finally:p.end()

    def handles(self,s):
        if self.concealed or s.index<0 or self.editor.tool.currentIndex():return {}
        layer=s.layers[s.index]
        if layer.locked or not layer.visible or not layer.opacity or layer.role not in ("signature","extra","rating","frame"):return {}
        im=self.editor.canvas.images[layer.path]
        return grips.handles(QRectF(im.rect()),layer.matrix(im))

    def stroke(self):
        s,mode,tile,diameter,points=self.mark
        return Stroke(mode,tile,diameter,tuple(points))

    def mark_point(self,point):
        s=self.editor.canvas.state
        layer=s.layers[s.index]
        local=layer.matrix(self.editor.canvas.images[layer.path]).inverted()[0].map(point)
        return tuple(max(-1000000,min(1000000,round(v))) for v in (local.x(),local.y()))

    def mousePressEvent(self,e):
        if self.concealed or self.drag or self.panning or self.mark:return
        if e.button()==Qt.MiddleButton and self.editor.canvas.state.width:
            self.panning=(e.position(),self.pan)
            self.setCursor(Qt.ClosedHandCursor)
            return
        if e.button()!=Qt.LeftButton:return
        c=self.editor.canvas;s=c.state
        if not s.width:self.editor.guard(self.editor.add);return
        k,o=self.frame()
        point=(e.position()-o)/k
        points=self.handles(s)
        key=grips.hit(points,point,k)
        if key and not e.modifiers() & Qt.ControlModifier:
            self.drag=(e.position(),k,s,grips.diagonal(points,key))
            self.setCursor(grips.cursor(key))
            return
        if not QRectF(0,0,s.width,s.height).contains(point):return
        if self.editor.tool.currentIndex() and not e.modifiers() & Qt.ControlModifier:
            if not self.editor.can_mosaic():
                self.editor.statusBar().showMessage(L('Select a visible, unlocked image layer.'),5000)
                return
            layer=s.layers[s.index]
            local=self.mark_point(point)
            if not c.images[layer.path].rect().contains(*local):return
            mode=self.editor.tool.currentData()
            self.mark=(s,mode,self.editor.tile.value(),self.editor.diameter.value(),
                       [local,local] if mode=="rect" else [local])
            self.update()
            return
        if e.modifiers() & Qt.ControlModifier:
            for i in reversed(range(len(s.layers))):
                l=s.layers[i]
                if not l.visible or not l.opacity:continue
                im=c.images[l.path]
                q=l.matrix(im).inverted()[0].map(point).toPoint()
                if im.rect().contains(q) and im.pixelColor(q).alpha():
                    self.editor.select(len(s.layers)-1-i)
                    break
            else:return
            if self.editor.tool.currentIndex():return
        s=c.state
        if s.index<0:return
        layer=s.layers[s.index]
        if layer.locked or not layer.visible or not layer.opacity:
            self.editor.statusBar().showMessage(L('The selected layer is locked or hidden.'),3000)
            return
        self.drag=(e.position(),k,s,None)
        self.setCursor(Qt.ClosedHandCursor)

    def leaveEvent(self,e):
        self.hover=None
        self.update()

    def mouseMoveEvent(self,e):
        self.hover=e.position()
        if self.mark:
            if self.mark[0] is not self.editor.canvas.state:return
            k,o=self.frame()
            point=self.mark_point((e.position()-o)/k)
            pts=self.mark[-1]
            if self.mark[1]=="rect":pts[-1]=point
            elif pts[-1]!=point and len(pts)<50000:pts.append(point)
            self.update()
            return
        if self.panning:
            start,origin=self.panning
            self.pan=origin+(e.position()-start)
            self.update()
            return
        if self.drag is None:
            if self.editor.tool.currentData()=="brush":self.update()
            elif not self.concealed and self.editor.canvas.state.width:
                k,o=self.frame()
                key=grips.hit(self.handles(self.editor.canvas.state),(e.position()-o)/k,k)
                self.setCursor(grips.cursor(key) if key else Qt.OpenHandCursor)
            return
        start,k,s,vector=self.drag
        if s is not self.editor.canvas.state:return
        delta=(e.position()-start)/k
        layers=list(s.layers);l=layers[s.index]
        clamp=lambda x:max(-100000,min(100000,round(x)))
        if vector is not None:
            scale,delta=grips.proportional(vector,delta,l.scale)
            l=replace(l,scale=scale)
        layers[s.index]=replace(l,x=clamp(l.x+delta.x()),y=clamp(l.y+delta.y()))
        if vector is not None:
            for field in ("x","y","scale"):
                grips.show_value(self.editor.values[field],getattr(layers[s.index],field))
            grips.show_value(self.editor.sliders["scale"],scale)
        self.preview=replace(s,layers=tuple(layers))
        self.update()

    def mouseReleaseEvent(self,e):
        if self.mark and e.button()==Qt.LeftButton:
            self.mouseMoveEvent(e)
            stroke=self.stroke() if self.mark[0] is self.editor.canvas.state else None
            self.mark=None
            if stroke:self.editor.guard(lambda:self.editor.canvas.mosaic(stroke))
            self.update()
            return
        if self.panning and e.button()==Qt.MiddleButton:
            self.mouseMoveEvent(e)
            self.panning=None
            self.setCursor(Qt.OpenHandCursor)
            return
        if e.button()!=Qt.LeftButton or not self.drag:return
        self.mouseMoveEvent(e)
        if self.preview and self.drag[2] is self.editor.canvas.state:
            self.editor.canvas.commit(self.preview)
        self.drag=self.preview=None
        self.setCursor(Qt.OpenHandCursor)
        self.editor.sync()

class SignatureList(QComboBox):
    def __init__(self,editor):
        super().__init__()
        self.editor=editor
        self.setMinimumContentsLength(6)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setPlaceholderText(L('Choose signature…'))

    def showPopup(self):
        if self.editor.guard(self.editor.refresh_signatures):
            super().showPopup()

    def wheelEvent(self,event):
        event.ignore()

from plugin_api import WorkspaceHost

class Editor(QMainWindow,WorkspaceHost):
    def __init__(self,settings=None):
        super().__init__()
        self.settings=settings if settings is not None else QSettings(str(BASE/"preferenze.ini"),QSettings.IniFormat)
        import lingue
        lingue.configure(self.settings.value("ui/language","en"))
        from percorsi import initialize_profile
        try:initialize_profile(BASE/"profilo")
        except OSError as error:
            QMessageBox.warning(self,L("Publishing profile"),str(error))
        migrate(self.settings)
        self.resize(1320,850)
        self.canvas=Canvas()
        self.project=Project()
        self.clean=self.canvas.data()
        self.session_params=None
        self.plugins=None
        self.busy=False
        host=QWidget();self.setCentralWidget(host)
        outer=QVBoxLayout(host)
        outer.setContentsMargins(0,0,0,0)
        split=QSplitter(Qt.Horizontal)
        split.setHandleWidth(3)
        split.setChildrenCollapsible(False)
        self.nav=Navigation(self,outer,split,BASE)
        self.gallery=self.collage=None
        self.editor_actions=[]
        self.gallery_dirty=False
        left=QWidget();split.addWidget(left)
        workspace=QVBoxLayout(left)
        workspace.setContentsMargins(10,0,7,8)
        def label(box,text):
            w=QLabel(text);w.setObjectName("brand");box.addWidget(w);return w
        def button(box,text,fn,shortcut=None):
            w=QPushButton(text)
            w.clicked.connect(lambda:self.guard(fn))
            if shortcut:
                action=QAction(self);self.editor_actions.append(action);action.setShortcut(QKeySequence(shortcut))
                action.triggered.connect(lambda:self.guard(fn));self.addAction(action)
                w.setToolTip(shortcut)
            box.addWidget(w)
            return w
        header=self.nav.header
        brand=QIcon(str(Path(__file__).with_name("logo.ico")))
        if brand.isNull():brand=icon("logo","#76e1cc")
        self.setWindowIcon(brand)
        if __name__=="__main__":QApplication.instance().setWindowIcon(brand)
        logo=QLabel();logo.setPixmap(brand.pixmap(32,32));header.addWidget(logo)
        label(header,"Visual Editor").setObjectName("wordmark")
        header.addSpacing(10)
        menu=self.nav.menu(L('Project'))
        for title,fn,key in [(L('New'),self.new,"Ctrl+N"),(L('Open project…'),self.open_project,"Ctrl+O"),
                             (L('Save'),self.save,"Ctrl+S"),(L('Save as…'),lambda:self.save(True),"Ctrl+Shift+S")]:
            action=menu.addAction(title)
            action.triggered.connect(lambda checked=False,f=fn:self.project_action(f))
            action.setShortcut(QKeySequence(key))
            self.addAction(action)
        settings_menu=self.nav.menu(L('Settings'))
        settings_menu.addAction(L('Profiles…'),lambda:self.guard(lambda:PublicationProfile(self).exec()))
        settings_menu.addAction(L('Text presets…'),lambda:self.guard(self.manage_presets))
        settings_menu.addAction(L('Folders…'),lambda:self.guard(self.configure_folders))
        settings_menu.addAction(L('Plugins…'),self.manage)
        settings_menu.addAction(L('Import from 2.38…'),lambda:self.guard(self.import_settings))
        from centro_update import show_updates
        settings_menu.addAction(L('Updates\u2026'),lambda:self.guard(lambda:show_updates(self)))
        lingue.install_menu(self,settings_menu)
        self.nav.other=self.nav.menu(L('More'))
        header.addStretch()
        gallery_action=QAction(self)
        gallery_action.setShortcut(QKeySequence("Ctrl+G"))
        gallery_action.triggered.connect(lambda:self.nav.tabs.setCurrentIndex(2))
        self.addAction(gallery_action)
        self.nav.rebuild()
        self.nav.tabs.currentChanged.connect(self.change_page)
        self.undo=decorate(button(header,"",lambda:self.canvas.undo(),"Ctrl+Z"),"undo",L('Undo · Ctrl+Z'))
        self.redo=decorate(button(header,"",lambda:self.canvas.redo(),"Ctrl+Y"),"redo",L('Redo · Ctrl+Y'))
        self.surface=Surface(self);workspace.addWidget(self.surface,1)
        view=line(workspace)
        self.info=label(view,"")
        view.addStretch()
        button(view,"−",lambda:self.surface.magnify(1/1.2),"Ctrl+-").setFixedWidth(30)
        self.zoom_readout=label(view,"");self.zoom_readout.setMinimumWidth(48)
        self.zoom_readout.setAlignment(Qt.AlignCenter)
        button(view,"+",lambda:self.surface.magnify(1.2),"Ctrl++").setFixedWidth(30)
        button(view,L('Fit'),self.surface.reset_view,"Ctrl+0").setObjectName("flat")
        button(view,"1:1",lambda:self.surface.magnify(1/(self.surface.fit_scale()*self.surface.zoom))).setObjectName("flat")
        self.surface.setToolTip("")
        frame=QFrame();frame.setObjectName("sidebar")
        frame.setMinimumWidth(348);frame.setMaximumWidth(530)
        split.addWidget(frame);split.setStretchFactor(0,1);split.setStretchFactor(1,0)
        try:width=max(348,min(530,int(self.settings.value("ui/sidebar",380))))
        except (ValueError,TypeError):width=380
        split.setSizes([self.width()-width-3,width])
        split.splitterMoved.connect(lambda *_:self.settings.setValue("ui/sidebar",split.sizes()[1]))
        self.split=split
        dock=QVBoxLayout(frame);dock.setContentsMargins(12,12,12,12);dock.setSpacing(9)
        row=line(dock)
        self.import_btn=decorate(button(row,L('Load images'),self.add,"Ctrl+I"),"image",L('Load images · Ctrl+I'),"#a7f1df")
        self.import_btn.setObjectName("import")
        self.hide_preview=decorate(button(row,L('Hide'),self.surface.conceal,"Ctrl+H"),"hide",L('Show or hide · Ctrl+H'))
        self.hide_preview.setObjectName("hide")
        self.scroll=QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        dock.addWidget(self.scroll,1)
        inside=QWidget();self.scroll.setWidget(inside)
        side=QVBoxLayout(inside);side.setContentsMargins(1,0,7,2);side.setSpacing(7)
        self.publish_btn=decorate(button(dock,L('Export…'),self.export,"Ctrl+E"),"export",L('Review and export · Ctrl+E'),"#102624")
        self.publish_btn.setObjectName("primary")
        row=heading(side,L('Composition'),"image")
        decorate(button(row,"",self.reload_assets),"refresh",L('Refresh libraries')).setObjectName("flat")
        def field(title):
            row=line(side)
            caption=QLabel(title);caption.setFixedWidth(62);row.addWidget(caption)
            return row
        row=field(L('Signature'))
        self.signatures=SignatureList(self)
        self.signatures.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        row.addWidget(self.signatures,1)
        self.signatures.activated.connect(lambda i:self.guard(self.apply_signature))
        self.apply_sign=decorate(button(row,"",self.apply_signature),"plus",L('Apply signature'))
        self.sign_button=decorate(QPushButton(),"more",L('Signature options'))
        self.sign_button.setObjectName("dots")
        self.sign_button.setAccessibleName(L('Signature options'))
        row.addWidget(self.sign_button)
        menu=QMenu(self.sign_button)
        self.sign_button.setMenu(menu)
        menu.addAction(L('Open signatures folder'),lambda:self.guard(self.open_signatures))
        menu.addAction(L('Refresh list'),lambda:self.guard(self.refresh_signatures))
        menu.addSeparator()
        self.extra_sign=menu.addAction(L('Add as another signature'),lambda:self.guard(lambda:self.apply_signature(True)))
        self.external_sign=menu.addAction(L('Add external PNG…'),lambda:self.guard(self.choose_signature))
        self.replace_sign=menu.addAction(L('Replace with external PNG…'),lambda:self.guard(lambda:self.choose_signature(True)))
        self.positions=menu.addMenu(L('Position signature'))
        for caption,anchor in [(L('Top left'),(0,0)),(L('Top right'),(2,0)),
                               (L('Center on canvas'),(1,1)),(L('Bottom left'),(0,2)),
                               (L('Bottom right'),(2,2))]:
            self.positions.addAction(caption,lambda checked=False,a=anchor:
                self.guard(lambda:self.canvas.position_signature(anchor=a)))
        self.sign_button.setToolTip(L('Signature folder, placement and more options'))
        self.signatures.setToolTip(L('Choose a signature to insert or replace the active one'))
        self.pickers={}
        self.assetbuttons=[]
        for role,caption in [("frame",L('Frame')),("rating",L('Rating')),("extra",L('Extra'))]:
            row=field(caption)
            picker=Combo();picker.setPlaceholderText(L('Choose…'))
            self.pickers[role]=picker
            row.addWidget(picker,1)
            picker.activated.connect(lambda i,r=role:self.guard(lambda:self.quick_asset(r)))
            if role=="frame":
                self.assetbuttons.append(decorate(button(row,"",lambda:self.shaped()),"frame",L('Choose a custom mask')))
            else:
                self.assetbuttons.append(decorate(button(row,"",lambda r=role:self.quick_asset(r,True)),"plus",L('Add another layer')))
            self.assetbuttons.append(decorate(button(row,"",lambda r=role:self.browse_asset(r)),"open",L('Choose a PNG from disk')))
            if role=="frame":
                self.texture_group,texture_layout=panel(side)
                opts=line(texture_layout)
                caption_label=QLabel(L('Texture'));caption_label.setFixedWidth(62)
                opts.addWidget(caption_label)
                self.texture=Combo()
                opts.addWidget(self.texture,1)
                self.texture.activated.connect(lambda _:self.guard(self.choose_texture))
                self.texture_source=None
        row=field(L('Text'))
        self.preset=Combo()
        self.preset.setToolTip(L('Select a preset to add a text layer'))
        self.preset.activated.connect(lambda _:self.guard(self.insert_preset))
        row.addWidget(self.preset,1)
        self.assetbuttons.append(decorate(button(row,"",self.insert_preset),"plus",L('Add selected preset')))
        self.assetbuttons.append(decorate(button(row,"",lambda:self.asset("text")),"text",L('Write new text')))
        self.reload_presets()
        row=field("ID / ©")
        self.seed_btn=button(row,"Seed ID",self.add_seed)
        self.seed_btn.setToolTip(L('Read the original photo seed or enter an ID manually'))
        self.copy_btn=button(row,"Copyright",self.add_copyright)
        self.copy_btn.setToolTip(L('Insert text with dynamic signature, year and date'))
        row=field(L('Mode'))
        self.tool=Combo()
        for caption,mode in [(L('Move layer'),"move"),(L('Mosaic · Rectangle'),"rect"),(L('Mosaic · Brush'),"brush")]:
            self.tool.addItem(icon("move" if mode=="move" else "mosaic"),caption,mode)
        row.addWidget(self.tool,2)
        self.mosaic_group,details=panel(side)
        modes=details
        self.tile=Number();self.tile.setRange(4,256);self.tile.setValue(20)
        self.diameter=Number();self.diameter.setRange(1,2000);self.diameter.setValue(90)
        for field,title in [(self.tile,L('Tile')),(self.diameter,L('Brush'))]:
            field.setPrefix(title+"  ");field.setSuffix(" px");modes.addWidget(field)
        self.clear_mosaic=button(details,L('Remove mosaic'),lambda:self.canvas.mosaic())
        self.tool.currentIndexChanged.connect(self.change_tool)
        self.diameter.valueChanged.connect(lambda _:self.surface.update())
        row=heading(side,L('Layers'),"layers")
        self.actions=[]
        for key,mode,tip in [("up",1,L('Move up')),("down",-1,L('Move down')),("copy","duplicate",L('Duplicate')),("delete","delete",L('Delete'))]:
            self.actions.append(decorate(button(row,"",lambda m=mode:self.canvas.arrange(m)),key,tip))
        self.stack=QListWidget()
        self.stack.setMinimumHeight(110);self.stack.setMaximumHeight(270)
        self.stack.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.stack.setTextElideMode(Qt.ElideMiddle)
        self.stack.setIconSize(QSize(16,16))
        self.stack.currentRowChanged.connect(self.select)
        self.stack.itemDoubleClicked.connect(lambda item:self.guard(self.edit_text))
        side.addWidget(self.stack,1)
        row=line(side)
        self.eye=button(row,L('Hide'),lambda:self.flip("visible"))
        self.lock=button(row,L('Lock'),lambda:self.flip("locked"))
        self.edit_btn=decorate(button(row,"",self.edit_text),"edit",L('Edit text'))
        self.dest_group,destbox=panel(side)
        row=line(destbox);row.addWidget(QLabel(L('Print on')))
        self.destination=Combo()
        self.destination.addItems([L('Automatic'),L('Image'),L('Frame')])
        self.destination.activated.connect(lambda i:self.guard(lambda:self.canvas.edit(target=("auto","main","frame")[i])))
        row.addWidget(self.destination,1)
        self.properties,fields=panel(side)
        heading(fields,L('Transform'),"move")
        self.mirror=MirrorControls(fields,lambda key,v:self.guard(lambda:self.canvas.edit(**{key:v})))
        coords=line(fields)
        form=QFormLayout();form.setVerticalSpacing(5);fields.addLayout(form)
        self.values={};self.sliders={};self.sliding=None
        for key,title,lo,hi,suffix in [
            ("x",L('Move X'),-100000,100000," px"),("y",L('Move Y'),-100000,100000," px"),
            ("scale",L('Scale'),1,2000," %"),("angle",L('Rotation'),-360,360,"°"),("opacity",L('Opacity'),0,100," %")]:
            w=Number();w.setRange(lo,hi);w.setSuffix(suffix)
            w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda value,k=key:self.change(k,value))
            self.values[key]=w
            if key in ("x","y"):
                w.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
                w.setMinimumWidth(94)
                coords.addWidget(QLabel(key.upper()));coords.addWidget(w,1)
            else:
                slider=Slider(Qt.Horizontal)
                slider.setRange(lo,hi)
                slider.setMinimumWidth(44)
                slider.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
                slider.sliderPressed.connect(self.start_slide)
                slider.sliderReleased.connect(self.end_slide)
                slider.valueChanged.connect(lambda value,k=key:self.change(k,value))
                self.sliders[key]=slider
                pair=QHBoxLayout();pair.addWidget(slider,1);pair.addWidget(w)
                form.addRow(title,pair)
        try:
            self.refresh_signatures()
            self.fill_assets()
        except OSError:
            self.statusBar().showMessage(L('Signature library unavailable.'))
        self.sync()

    def guard(self,fn):
        try:
            if not commit_number(self):return False
            result=fn()
            self.sync()
            return result
        except (ValueError,TypeError,KeyError,MemoryError,OSError,RecursionError) as err:
            QMessageBox.warning(self,L('Operation failed'),str(err))
            return False

    def can_mosaic(self):
        s=self.canvas.state
        if s.index<0:return False
        l=s.layers[s.index]
        return l.role=="image" and l.visible and l.opacity>0 and not l.locked

    def change_tool(self):
        self.surface.mark=None
        if self.tool.currentIndex() and not self.can_mosaic():
            images=[i for i,l in enumerate(self.canvas.state.layers)
                    if l.role=="image" and l.visible and l.opacity and not l.locked]
            if len(images)==1:self.canvas.state=replace(self.canvas.state,index=images[0])
            else:self.statusBar().showMessage(L('Choose the image layer to edit.'),5000)
        self.sync()

    def open_any_project(self):
        from motore import Catalog
        import re
        catalog=Catalog(self.nav.base)
        formats=[(L('Editor'),(".aveproject",),0),(L('Collage'),(".avegrid",),1)]
        for reader,page in self.nav.pages.items():
            if reader.project_extensions and reader in catalog.items and catalog.active(reader):
                title=re.sub(r"[^\w .-]"," ",reader.label).strip() or reader.folder.name
                formats.append((title,reader.project_extensions,page))
        patterns=" ".join("*"+ext for _,extensions,_ in formats for ext in extensions)
        filters=[L('All projects (')+patterns+")"]
        for title,extensions,_ in formats:
            filters.append(title+" ("+" ".join("*"+ext for ext in extensions)+")")
        path,selected=QFileDialog.getOpenFileName(self,L('Open project'),"",";;".join(filters))
        if not path:return
        suffix=Path(path).suffix.lower()
        matches=[target for _,extensions,target in formats if suffix in extensions]
        if not matches:raise ValueError(L('No active tool supports this format.'))
        if len(matches)>1:raise ValueError(L('Multiple plugins support this format. Enable only one in Settings > Plugins.'))
        target=matches[0]
        if target==0:
            self.nav.tabs.setCurrentIndex(0)
            return self.open_project(path)
        if target==1:
            self.nav.tabs.setCurrentIndex(1)
            return self.collage.openProject(str(path))
        self.nav.launch(target)
        if target.widget is None:return
        opener=getattr(target.widget,"openProject",None)
        if not callable(opener):raise ValueError(L('This plugin cannot open projects.'))
        return opener(str(path))

    def project_action(self,fn):
        index=self.nav.tabs.currentIndex()
        active=self.nav.stack.currentWidget()
        if fn==self.open_project:
            if not (isinstance(active,Workspace) and not active.reader.project_extensions
                    and callable(getattr(active.widget,"openProject",None))):
                return self.guard(self.open_any_project)
        if index==1 or isinstance(active,Workspace):
            page=self.collage if index==1 else active.widget
            if not all(callable(getattr(page,m,None)) for m in ("new","openProject","save")):
                self.statusBar().showMessage(L('This plugin does not manage projects.'),4000)
                return
            if fn==self.new:page.new()
            elif fn==self.open_project:page.openProject()
            elif fn==self.save:page.save()
            else:page.save(True)
            return
        self.nav.tabs.setCurrentIndex(0)
        self.guard(fn)

    def change_page(self,index):
        for action in self.editor_actions:action.setEnabled(index==0)
        for control in (self.undo,self.redo):control.setVisible(index==0)
        if index not in (1,2):return
        host=self.nav.stack.widget(index)
        if not host.layout():
            layout=QVBoxLayout(host)
            layout.setContentsMargins(0,0,0,0)
            if index==1:
                from griglia import Grid
                page=self.collage=Grid(self)
            elif index==2:
                page=self.gallery=Gallery(self)
                page.edit_requested.connect(lambda path:self.guard(lambda:self.open_gallery_image(path)))
                self.gallery_dirty=False
            page.setWindowFlags(Qt.Widget)
            layout.addWidget(page)
            if index==1:shortcuts(page)
            page.show()
        elif index==2:
            if self.surface.concealed and not self.gallery.hidden:self.gallery.toggle()
            if self.gallery_dirty or self.gallery.paths!=roots(self.settings):
                self.gallery.paths=roots(self.settings)
                self.gallery.refresh()
                self.gallery_dirty=False

    def configure_folders(self):
        widgets=[page.widget for page in self.nav.pages.values()
                 if isinstance(page,Workspace) and page.widget is not None]
        for widget in widgets:
            check=getattr(widget,"can_change_folders",None)
            if callable(check) and not check():return
        dlg=Folders(self)
        if dlg.exec():
            for widget in widgets:
                refresh=getattr(widget,"folders_changed",None)
                if callable(refresh):refresh()
            self.media_updated()
            self.reload_assets()
        dlg.deleteLater()

    def media_updated(self):
        if self.nav.tabs.currentIndex()==2:
            self.gallery.paths=roots(self.settings)
            self.gallery.refresh()
        else:self.gallery_dirty=True

    def manage(self):
        if not self.plugins:
            self.plugins=Studio(BASE,self.settings)
            self.plugins.before_disable=self.nav.before_disable
            self.plugins.changed.connect(self.nav.rebuild)
        self.plugins.showNormal();self.plugins.raise_();self.plugins.activateWindow()

    def sync(self):
        self.busy=True
        s=self.canvas.state
        if self.surface.mark and self.surface.mark[0] is not s:self.surface.mark=None
        if self.tool.currentIndex() and (s.index<0 or s.layers[s.index].role!="image"):
            blocked=self.tool.blockSignals(True)
            self.tool.setCurrentIndex(0)
            self.tool.blockSignals(blocked)
        self.mosaic_group.setVisible(bool(self.tool.currentIndex()))
        self.diameter.setVisible(self.tool.currentIndex()==2)
        self.tool.setEnabled(bool(s.width) and not self.surface.concealed)
        self.tile.setEnabled(bool(self.tool.currentIndex()))
        self.diameter.setEnabled(self.tool.currentIndex()==2)
        self.clear_mosaic.setEnabled(self.can_mosaic() and bool(s.layers[s.index].strokes))
        if not self.surface.concealed and not self.surface.panning and not self.surface.drag:
            self.surface.setCursor(Qt.CrossCursor if self.tool.currentIndex() else Qt.OpenHandCursor)
        self.hide_preview.setText(L('Show') if self.surface.concealed else L('Hide'))
        self.surface.update_readout()
        self.zoom_readout.setToolTip(L('Zoom relative to actual image pixels'))
        dirty=self.clean!=self.canvas.data()
        self.setWindowTitle(("• " if dirty else "")+(L("New project") if self.project.data["title"]=="Nuovo progetto" and not self.project.path else self.project.data["title"])+L('   /   AI Visual Editor 3   •   Development'))
        self.info.setText(L('  {} × {} px    /    {} layers', s.width, s.height, len(s.layers)) if s.width else L('  IMAGE EDITOR'))
        self.undo.setEnabled(bool(self.canvas.past));self.redo.setEnabled(bool(self.canvas.future))
        idx=self.canvas.signature_index()
        sig=s.layers[idx] if idx is not None else None
        current=sig.path if sig else decode_path(self.settings.value("firme/ultima",""))
        self.signatures.setCurrentIndex(self.signatures.findData(current))
        can_apply=bool(s.width and (not sig or not sig.locked))
        self.signatures.setEnabled(can_apply)
        self.apply_sign.setEnabled(can_apply and bool(self.signatures.currentData()))
        self.extra_sign.setEnabled(bool(s.width and self.signatures.currentData()))
        self.external_sign.setEnabled(bool(s.width))
        self.replace_sign.setEnabled(bool(sig and not sig.locked))
        self.positions.setEnabled(bool(sig and sig.visible and not sig.locked))
        def display(l):
            name=decode(l.path)["text"].replace("\n"," ")[:32] if l.role=="text" else Path(l.path).name
            prefix={"image":"","frame":L('Frame · '),"signature":L('Signature · '),"rating":L('Rating · '),"extra":L('Extra · '),"text":""}
            return ("" if l.visible else L('Hidden · '))+(L('Locked · ') if l.locked else "")+(L('Mosaic · ') if l.strokes else "")+prefix[l.role]+name
        names=[display(l) for l in reversed(s.layers)]
        if names!=[self.stack.item(i).text() for i in range(self.stack.count())]:
            self.stack.clear();self.stack.addItems(names)
        self.stack.setCurrentRow(len(s.layers)-1-s.index if s.index>=0 else -1)
        l=s.layers[s.index] if s.index>=0 else None
        overlay=l and l.role in OVERLAYS
        self.properties.setVisible(bool(l))
        self.dest_group.setVisible(bool(overlay))
        self.edit_btn.setVisible(bool(l and l.role=="text"))
        self.edit_btn.setEnabled(bool(l and not l.locked))
        self.seed_btn.setEnabled(bool(s.source))
        self.copy_btn.setEnabled(bool(s.source))
        self.publish_btn.setEnabled(bool(s.layers))
        for control in self.assetbuttons:control.setEnabled(bool(s.width))
        self.preset.setEnabled(bool(s.width and self.preset.count()))
        frame_layer=next((x for x in s.layers if x.role=="frame"),None)
        self.sync_texture(frame_layer)
        for role,box in self.pickers.items():
            current=l if l and l.role==role else next((a for a in reversed(s.layers) if a.role==role),None)
            box.setEnabled(bool(s.width))
            box.setCurrentIndex(box.findData(current.path) if current else -1)
            box.setPlaceholderText(Path(current.path).stem if current else L('Choose…'))
        for i,layer in enumerate(reversed(s.layers)):
            item=self.stack.item(i)
            if item.icon().isNull() or item.data(Qt.UserRole)!=layer.role:
                item.setIcon(icon(layer.role))
                item.setData(Qt.UserRole,layer.role)
        self.destination.setEnabled(bool(overlay and not l.locked))
        auto=L('Automatic')
        if overlay and l.target=="auto":
            auto+=" → "+(L('Frame') if target(self.canvas,l)=="frame" else L('Image'))
        self.destination.setItemText(0,auto)
        self.destination.setCurrentIndex(("auto","main","frame").index(l.target) if overlay else 0)
        self.eye.setText(L('Show') if l and not l.visible else L('Hide'))
        self.lock.setText(L('Unlock') if l and l.locked else L('Lock'))
        photo=bool(l and l.role=="image")
        self.mirror.setVisible(photo)
        self.mirror.sync(photo and not l.locked,photo and l.flip_x,photo and l.flip_y)
        self.eye.setEnabled(bool(l));self.lock.setEnabled(bool(l))
        for w in self.actions:w.setEnabled(bool(l and not l.locked))
        for k,w in self.values.items():
            w.setEnabled(bool(l and not l.locked and not (k=="angle" and l.role=="frame")))
            v=getattr(l,k) if l else (100 if k in ("scale","opacity") else 0)
            w.setValue(v)
            if k in self.sliders:
                self.sliders[k].setEnabled(w.isEnabled())
                self.sliders[k].setValue(v)
        self.surface.update()
        self.busy=False

    def select(self,row):
        if not self.busy and row>=0:
            s=self.canvas.state
            self.canvas.state=replace(s,index=len(s.layers)-1-row)
            self.sync()

    def flip(self,key):
        s=self.canvas.state
        self.canvas.edit(**{key:not getattr(s.layers[s.index],key)})

    def start_slide(self):
        self.sliding=self.canvas.state

    def end_slide(self):
        if self.sliding is not None:
            current=self.canvas.state
            self.canvas.state=self.sliding
            self.sliding=None
            self.canvas.commit(current)
            self.sync()

    def change(self,key,value):
        if not self.busy:
            if self.sliding is not None:
                s=self.canvas.state
                layers=list(s.layers)
                layers[s.index]=replace(layers[s.index],**{key:value})
                self.canvas.state=replace(s,layers=tuple(layers))
            else:
                self.canvas.edit(**{key:value})
            self.sync()

    def signature_dir(self):
        custom=self.settings.value("firme/libreria","")
        return Path(decode_path(custom)) if custom else BASE/"resources"/"signatures"

    def refresh_signatures(self):
        folder=self.signature_dir()
        box=self.signatures
        box.clear()
        if not folder.is_dir():
            box.setPlaceholderText(L('Missing folder'))
            return False
        paths=sorted((p for p in folder.iterdir() if p.suffix.lower()==".png" and p.is_file()),
                     key=lambda p:p.name.casefold())
        box.setPlaceholderText(L('Choose signature…') if paths else L('No signature'))
        for path in paths:
            box.addItem(path.stem,str(path))
        idx=self.canvas.signature_index()
        current=self.canvas.state.layers[idx].path if idx is not None else decode_path(self.settings.value("firme/ultima",""))
        box.setCurrentIndex(box.findData(current))
        return bool(paths)

    def open_signatures(self):
        folder=self.signature_dir()
        if not self.settings.value("firme/libreria",""):
            folder.mkdir(parents=True,exist_ok=True)
        if not folder.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder))):
            raise OSError(L('Could not open the signatures folder.'))

    def apply_signature(self,extra=False):
        path=self.signatures.currentData()
        if not path:return
        if not Path(path).is_file():
            self.refresh_signatures()
            raise ValueError(L('Signature not found. List refreshed.'))
        try:
            self.canvas.sign(path,not extra and self.canvas.signature_index() is not None)
        except (ValueError,OSError,MemoryError):
            self.sync()
            raise
        self.settings.setValue("firme/ultima",encode_path(path))
        self.settings.sync()

    def choose_signature(self,substitute=False):
        settings=QSettings(str(BASE/"preferenze.ini"),QSettings.IniFormat)
        path=QFileDialog.getOpenFileName(self,L('Choose a PNG signature'),
            decode_path(settings.value("firme/cartella","")),L('Signatures (*.png)'))[0]
        if path:
            self.canvas.sign(path,substitute)
            settings.setValue("firme/cartella",encode_path(Path(path).parent))
            self.statusBar().showMessage(L('Signature added. Drag with the left mouse button.'),6000)

    def add(self):
        paths=QFileDialog.getOpenFileNames(self,L('Add layers'),"",L('Images (*.png *.jpg *.jpeg *.webp *.bmp)'))[0]
        if paths:self.import_paths(paths)

    def open_gallery_image(self,path):
        if self.surface.mark:
            self.statusBar().showMessage(L('Finish the stroke before saving.'),4000)
            return
        canvas=Canvas()
        clean=canvas.data()
        canvas.add([path])
        if not self.pending():return
        self.project=Project()
        self.canvas=canvas
        self.clean=clean
        self.surface.reset_view()
        self.nav.tabs.setCurrentIndex(0)

    def import_paths(self,paths):
        empty=not self.canvas.state.width
        self.canvas.add(paths)
        if empty:self.surface.reset_view()
        self.sync()

    def pending(self):
        if not commit_number(self):return False
        if self.clean==self.canvas.data():return True
        r=QMessageBox.question(self,L('Composition'),L('Save changes before continuing?'),
             QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)
        return r==QMessageBox.Discard or (r==QMessageBox.Save and self.guard(self.save))

    def new(self):
        if self.pending():
            self.project=Project();self.canvas=Canvas();self.clean=self.canvas.data()
            self.surface.reset_view()

    def save(self,another=False):
        if not commit_number(self):return False
        if self.surface.mark:
            self.statusBar().showMessage(L('Finish the stroke before saving.'),4000)
            return False
        if not self.canvas.state.width:raise ValueError(L('Load an image first.'))
        path=self.project.path
        if another or path is None:
            name=QFileDialog.getSaveFileName(self,L('Save project'),"Composizione.aveproject",L('Project (*.aveproject)'))[0]
            if not name:return False
            path=Path(name)
        self.project.data["canvas"]=canvas_paths(self.canvas.data(),encode_path)
        if self.project.path!=path:self.project.data["title"]=path.stem
        self.project.save(path)
        self.clean=self.canvas.data()
        self.statusBar().showMessage(L('Project saved with links to the original images.'),5000)
        return True

    def open_project(self,path=None):
        path=path or QFileDialog.getOpenFileName(self,L('Open local composition'),"",L('Project (*.aveproject)'))[0]
        if not path or not self.pending():return
        doc=Project.open(path)
        if "canvas" not in doc.data:raise ValueError(L('No composition in this project. Open it from Plugins → Projects.'))
        canvas=Canvas.restore(canvas_paths(doc.data["canvas"],decode_path))
        self.canvas=canvas;self.project=doc;self.clean=canvas.data()
        self.surface.reset_view()

    def reload_assets(self):
        self.refresh_signatures()
        self.fill_assets()
        if self.collage:self.collage.reload_frames()
        self.reload_presets()
        self.texture_source=None

    def manage_presets(self):
        dlg=PresetManager(self,PRESETS)
        if dlg.exec():self.reload_presets()
        dlg.deleteLater()

    def import_settings(self):
        from importazione import ImportDialog,ImportPlan
        source=QFileDialog.getExistingDirectory(self,L("Choose the 2.38 application folder"))
        if not source:return
        dialog=ImportDialog(self,ImportPlan(source))
        if dialog.exec():
            self.reload_presets()
            message=L("Settings imported. Backup folder: {}",dialog.backup)
            if self.session_params is not None:
                message+="\n"+L("Temporary parameters remain active for this session.")
            QMessageBox.information(self,dialog.windowTitle(),message)

    def reload_presets(self):
        chosen=self.preset.currentText()
        self.preset.clear()
        try:
            data=json.loads(PRESETS.read_text("utf-8-sig")) if PRESETS.exists() else []
            if not isinstance(data,list):raise ValueError
            for entry in data:
                if isinstance(entry,dict) and isinstance(entry.get("name"),str):
                    self.preset.addItem(entry["name"],entry)
            self.preset.setPlaceholderText(L('Preset…') if self.preset.count() else L('No presets'))
            self.preset.setCurrentIndex(self.preset.findText(chosen))
        except (ValueError,OSError,RecursionError):
            self.preset.setPlaceholderText(L('Unreadable presets'))

    def insert_preset(self):
        data=self.preset.currentData()
        if data is None:
            if self.preset.count():self.preset.showPopup()
            else:self.asset("text")
            return
        style,opacity,angle=preset_values(data)
        self.canvas.overlay("text",encode(style),opacity=opacity,angle=angle)

    def fill_assets(self):
        self.shape_masks={}
        dirs=frame_dirs(self.settings,BASE)
        for role,box in self.pickers.items():
            root=BASE/"resources"
            directory=dirs["frames"] if role=="frame" else root/{"extra":"extras","rating":"ratings"}[role]
            box.clear()
            if role=="frame":
                for f in sorted(dirs["shapes"].glob("*.png")):
                    mask=dirs["masks"]/f.name
                    if mask.is_file():
                        self.shape_masks[str(f)]=str(mask)
                        box.addItem(L('Shape · ')+f.stem,str(f))
                if box.count():box.insertSeparator(box.count())
            for f in sorted(directory.glob("*.png"),key=lambda p:p.name.casefold()):
                box.addItem(f.stem,str(f))
            box.setCurrentIndex(-1)

    def sync_texture(self,layer):
        enabled=bool(layer and layer.mask)
        self.texture_group.setVisible(enabled)
        if not enabled:return
        if self.texture_source!=layer.path:
            self.texture.clear()
            self.texture.addItem(L('None'),"")
            self.texture_source=layer.path
            if layer.path in self.shape_masks:
                path=Path(layer.path)
                for f in sorted(path.parent.glob(path.stem+"_*.png")):
                    self.texture.addItem(f.stem[len(path.stem)+1:],str(f))
        self.texture.setEnabled(not layer.locked)
        self.texture.setCurrentIndex(self.texture.findData(layer.texture))

    def choose_texture(self):
        layer=next(l for l in self.canvas.state.layers if l.role=="frame")
        try:self.canvas.overlay("frame",layer.path,mask=layer.mask,texture=self.texture.currentData() or "")
        finally:self.sync()

    def browse_asset(self,role):
        folder=frame_dirs(self.settings,BASE)["frames"] if role=="frame" else BASE/"resources"
        path=QFileDialog.getOpenFileName(self,L('Choose PNG'),str(folder),"PNG (*.png)")[0]
        if path:self.canvas.overlay(role,path)

    def quick_asset(self,role,extra=False):
        combo=self.pickers[role]
        path=combo.currentData()
        if not path:
            combo.showPopup()
            return
        s=self.canvas.state
        update=not extra and s.index>=0 and s.layers[s.index].role==role
        try:self.canvas.overlay(role,path,update=update,mask=self.shape_masks.get(path,"") if role=="frame" else "")
        except (ValueError,OSError,MemoryError):
            self.sync()
            raise

    def add_seed(self):
        seed=read_seed(self.canvas.source)
        if seed:
            self.canvas.insert_stamp("seed",seed)
            return
        value,ok=QInputDialog.getText(self,L('Seed missing'),
            L('Manual ID (also added to filenames)\nLetters, numbers, hyphens or underscores'))
        if ok:self.canvas.insert_stamp("manual",value)

    def add_copyright(self):
        value,ok=QInputDialog.getMultiLineText(self,"Copyright",
            L('{NAME} visible signature   ·   {YEAR} year   ·   {DATE} date'),copyright_default())
        if ok:self.canvas.insert_stamp("copyright",value)

    def edit_text(self):
        s=self.canvas.state
        if s.index>=0 and s.layers[s.index].role=="text":
            self.asset("text",True)

    def asset(self,role,update=False):
        s=self.canvas.state
        if not s.width:raise ValueError(L('Load an image first.'))
        if role=="text":
            if update and s.layers[s.index].locked:raise ValueError(L('Unlock the text to edit it.'))
            dlg=TextDialog(self,s.layers[s.index] if update else None)
            dynamic=stamp_info(s.layers[s.index]) if update else None
            if dynamic:
                kind=dynamic["stamp"]
                dlg.text.setPlainText(dynamic["template"])
                dlg.presets.setEnabled(False)
                dlg.manage_btn.hide()
                dlg.text.setReadOnly(kind=="seed")
                dlg.setWindowTitle({"seed":L('Original seed · Style'),"manual":L('Manual ID · Included in filenames'),
                                    "copyright":"Copyright · {NAME}   {YEAR}   {DATE}"}[kind])
            accepted=dlg.exec()
            self.reload_presets()
            if accepted:
                style,opacity,angle=dlg.values()
                key=stamped(style,kind,style["text"],s) if dynamic else encode(style)
                self.canvas.overlay("text",key,update,opacity=opacity,angle=angle)
            return

    def shaped(self):
        dirs=frame_dirs(self.settings,BASE)
        path=QFileDialog.getOpenFileName(self,L('PNG border with transparency'),str(dirs["shapes"]),"PNG (*.png)")[0]
        if not path:return
        mask=QFileDialog.getOpenFileName(self,L('Mask • black visible, white transparent'),str(dirs["masks"]),"PNG (*.png)")[0]
        if mask:self.canvas.overlay("frame",path,mask=mask)

    def export(self):
        if not commit_number(self):return False
        if self.surface.mark:
            self.statusBar().showMessage(L('Finish the stroke before exporting.'),4000)
            return
        if self.surface.concealed and QMessageBox.question(self,L('Preview hidden'),
                L('The review will show images and prompts. Continue?'),QMessageBox.Yes|QMessageBox.No,
                QMessageBox.No)!=QMessageBox.Yes:return
        folder=roots(self.settings)["Immagini"]
        if has_visible_mosaic(self.canvas) and folder.name.casefold()!="cens":
            folder=folder/"cens"
        def confirm(names,text,found,workflow=None,issues=()):
            dlg=CheckExport(self,folder,names,text,found,workflow,issues)
            return (dlg.folder,dlg.only_frame) if dlg.exec() else None
        try:
            saved=publish(self.canvas,folder,confirm=confirm,parameters=self.session_params,skip_existing=True)
        except AlreadySaved as msg:
            self.statusBar().showMessage(str(msg),9000)
            return
        if saved:
            self.gallery_dirty=True
            self.statusBar().showMessage(L('Saved    •    ')+", ".join(p.name for p in saved),9000)

    def closeEvent(self,event):
        if getattr(self,"updates",None) and self.updates.worker:
            self.statusBar().showMessage(L('Wait for the update operation to finish.'),5000)
            event.ignore()
            return
        for page in self.nav.pages.values():
            if isinstance(page,Workspace) and not page.pending():
                self.nav.launch(page)
                event.ignore();return
        if self.collage and self.collage.clean!=self.collage.d:
            self.nav.tabs.setCurrentIndex(1)
            if not self.collage.ok():event.ignore();return
        if not self.pending():event.ignore()
        else:
            if self.gallery:self.gallery.stop()
            for page in self.nav.pages.values():page.stop()
            if self.plugins:self.plugins.close()

if __name__=="__main__":
    app=QApplication(sys.argv);app.setStyle("Fusion");app.setStyleSheet(STYLE)
    editor=Editor();editor.show()
    from tag_locali import Archive
    try:Archive(BASE/"profilo"/"tag_locali.json").migrate()
    except (OSError,ValueError):
        editor.statusBar().showMessage(L('Could not update tag paths. Library unchanged.'))
    from centro_update import setup
    setup(editor,_ave_status)
    _ave_ready()
    sys.exit(app.exec())




