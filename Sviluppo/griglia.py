from lingue import L
from interfaccia import commit_number
"""Collage a griglia. Una sorgente per cella, in ordine di lettura."""
import celle_libere as free
import pubblica_collage as output
from cartelle import frame_dirs,locations
from elementi_pagina import Marks,write_marks,read_marks,source as mark_source
from collage import border_defaults,Composition,Page,layer,Canvas,Number,Combo,copy,encode_path,decode_path,json,Path
from PySide6.QtCore import Qt,QPointF,QRectF,QSaveFile,QIODevice
from PySide6.QtGui import QPainter,QColor,QPainterPath
from PySide6.QtWidgets import (QMainWindow,QWidget,QHBoxLayout,QVBoxLayout,QLabel,QPushButton,
    QSizePolicy,QTabWidget,QScrollArea,QListWidget,QFileDialog,QMessageBox,QCheckBox,QColorDialog,QFormLayout,QInputDialog)

def blank():
    return dict(W=1800,H=1800,cols=2,rows=2,gap=12,mode=0,free=[],auto=False,cover=False,
                color='#ffffff',panels=[],bubbles=[],marks=[],frame='',fill=False)

def geometry(d,images):
    n=max(1,len(d['panels']))
    if d['mode']==3:return 1,1,d['gap'],d['H']
    cols,rows=[(d['cols'],max(d['rows'],(n+d['cols']-1)//d['cols'])),(n,1),(1,n)][d['mode']]
    w=d['W']
    g=min(d['gap'],(w-cols)//(cols+1),(d['H']-rows)//(rows+1))
    cw=(w-(cols+1)*g)/cols
    h=d['H']
    if d['auto'] and d['panels']:
        im=images[d['panels'][0]['layers'][0]['src']]
        h=max(300,min(8000,round(rows*cw*im.height()/im.width()+(rows+1)*g)))
    return cols,rows,g,h

class Board(Page):
    def path(self,f):
        if self.app.d['mode']==3:return free.shape(self.app.d,f['rect'])
        path=QPainterPath()
        path.addRect(QRectF(*f['rect']))
        return path

    def renderPage(self,p,k=None):
        d=self.app.d
        p.fillRect(QRectF(0,0,d['W'],d['H']),QColor(d['color']))
        if d['panels']:
            super().renderPage(p,k)
        else:self.app.marks.draw(p,k)
        if d['mode']==3:
            if k and d['panels'] and self.app.marks.index<0:
                from PySide6.QtGui import QPen,QPolygonF
                p.save()
                p.setPen(QPen(QColor('#60e5cf'),1.5/k,Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                poly=free.points(d,self.app.i)
                p.drawPolygon(QPolygonF(poly))
                p.setBrush(QColor('#60e5cf'))
                for pt in poly:p.drawEllipse(pt,6/k,6/k)
                p.restore()
            return
        if k:
            p.save()
            from PySide6.QtGui import QPen
            p.setPen(QPen(QColor('#8699ab'),1/k,Qt.DashLine))
            for i in range(len(d['panels']),len(self.app.boxes)):
                rect=QRectF(*self.app.boxes[i])
                p.drawRect(rect)
            p.restore()

    def mousePressEvent(self,e):
        if self.hidden or e.button()!=Qt.LeftButton:return
        W,H,k,o=self.frame()
        if self.app.marks.press((e.position()-o)/k):return
        d=self.app.d
        if d['mode']==3 and d['panels']:
            self.start=(e.position()-o)/k
            for j,pt in enumerate(free.points(d,self.app.i)):
                if (pt-self.start).manhattanLength()*k<15:
                    self.before=copy.deepcopy(d)
                    self.vertex=j;self.drag='cell';return
        for i in reversed(range(len(d['panels']))):
            f=d['panels'][i]
            if self.path(f).contains((e.position()-o)/k):
                self.start=(e.position()-o)/k
                self.before=copy.deepcopy(self.app.d)
                self.app.i=i
                self.vertex=None
                self.drag='cell' if d['mode']==3 and self.app.move_cell.isChecked() else 'image'
                self.app.sync()
                return

    def mouseMoveEvent(self,e):
        if self.drag!='cell':return super().mouseMoveEvent(e)
        W,H,k,o=self.frame()
        delta=(e.position()-o)/k-self.start
        a=self.app
        poly=free.moved(self.before,a.i,self.vertex,delta.x(),delta.y(),k,a.snap.isChecked())
        if free.valid(poly):
            old=a.d['free'][a.i]
            a.d['free'][a.i]=poly
            if free.shape(a.d,a.i).isEmpty():a.d['free'][a.i]=old
            self.update()

    def mouseDoubleClickEvent(self,e):
        self.drag=None
        if self.hidden:return
        if self.app.marks.index>=0:self.app.marks.guard(lambda:self.app.marks.edit(True))
        else:self.app.add()

class Grid(Composition):
    def __init__(self,editor):
        QMainWindow.__init__(self)
        self.editor=editor
        self.setAcceptDrops(True)
        self.document=None
        self.cache=Canvas();self.images=self.cache.images
        self.hist=[];self.future=[];self.i=self.li=0;self.bi=None;self.busy=False
        self.d=blank()
        self.page=Board(self)
        host=QWidget()
        self.setCentralWidget(host)
        outer=QHBoxLayout(host)
        outer.setContentsMargins(10,0,10,8)
        outer.addWidget(self.page,1)
        dock=QVBoxLayout();outer.addLayout(dock)
        def button(box,title,fn):
            w=QPushButton(title)
            w.clicked.connect(lambda:fn())
            box.addWidget(w)
            return w
        button(dock,L('Add images…'),self.add).setObjectName("primary")
        r=QHBoxLayout();dock.addLayout(r)
        self.hide_btn=button(r,L('Hide'),self.hide_page)
        button(r,L('Undo'),self.undo);button(r,L('Redo'),self.redo)
        self.tabs=QTabWidget()
        self.tabs.setFixedWidth(360)
        self.tabs.tabBar().setExpanding(True)
        self.tabs.tabBar().setStyleSheet("""
            QTabBar::tab {padding: 7px 16px; border-bottom: 2px solid transparent;}
            QTabBar::tab:selected {color: #70dfcf; background: #1c3038; border-bottom-color: #70dfcf;}
            QTabBar::tab:!selected:hover {background: #263445;}
        """)
        dock.addWidget(self.tabs,1)
        def section(title):
            scroll=QScrollArea();scroll.setWidgetResizable(True)
            inside=QWidget();scroll.setWidget(inside)
            self.tabs.addTab(scroll,title)
            return QVBoxLayout(inside)
        side=section(L('Layout'))
        layers=section(L('Layers'))
        def row():
            r=QHBoxLayout();side.addLayout(r);return r
        self.summary=QLabel();self.summary.setObjectName("brand");side.addWidget(self.summary)
        self.mode=Combo()
        self.mode.addItems([L('Grid'),L('One row'),L('One column'),L('Free layout')])
        self.mode.activated.connect(lambda i:self.change("mode",i))
        side.addWidget(self.mode)
        self.free_controls=QWidget()
        side.addWidget(self.free_controls)
        tools=QVBoxLayout(self.free_controls);tools.setContentsMargins(0,0,0,0)
        self.snap=QCheckBox(L('Snap corners and edges'))
        self.snap.setChecked(True);tools.addWidget(self.snap)
        self.move_cell=QCheckBox(L('Drag cell with photo'))
        tools.addWidget(self.move_cell)
        self.slant=Number();self.slant.setRange(-100,100);self.slant.setValue(30)
        self.slant.setSuffix(" %")
        r=QHBoxLayout();tools.addLayout(r);r.addWidget(QLabel(L('Slant')));r.addWidget(self.slant,1)
        r=QHBoxLayout();tools.addLayout(r)
        button(r,L('Slanted columns'),lambda:self.diagonal(False))
        button(r,L('Slanted rows'),lambda:self.diagonal(True))
        r=QHBoxLayout();tools.addLayout(r)
        self.step=Number();self.step.setRange(1,180);self.step.setValue(5);self.step.setSuffix("°")
        r.addWidget(QLabel(L('Rotate cell')));r.addWidget(self.step,1)
        button(r,"↶",lambda:self.turn(-1))
        button(r,"↷",lambda:self.turn(1))
        r=QHBoxLayout();tools.addLayout(r)
        button(r,L('Straighten'),lambda:self.turn(0))
        button(r,L('Reset grid'),self.reset_cells)
        hint=QLabel(L("Drag the selected cell's corners. Spacing is measured in pixels."))
        hint.setWordWrap(True);tools.addWidget(hint)
        r=row()
        self.presets=Combo()
        self.presets.setPlaceholderText(L('Saved layouts'))
        self.presets.setMinimumContentsLength(8)
        self.presets.setSizeAdjustPolicy(Combo.AdjustToMinimumContentsLengthWithIcon)
        self.presets.activated.connect(self.use_layout)
        r.addWidget(self.presets,1)
        button(r,L('Save…'),self.save_layout).setToolTip(L('Save layout without images'))
        button(r,"×",self.delete_layout).setToolTip(L('Delete layout'))
        self.load_layouts()
        self.fields={}
        form=QFormLayout();side.addLayout(form)
        for key,title,lo,hi in [('cols',L('Columns'),1,100),('rows',L('Minimum rows'),1,100),
            ('W',L('Width px'),300,8000),('H',L('Height px'),300,8000),('gap',L('Spacing and border px'),0,200)]:
            w=Number();w.setRange(lo,hi);w.setKeyboardTracking(False)
            form.addRow(title,w);self.fields[key]=w
            w.valueChanged.connect(lambda v,k=key:self.change(k,v))
        self.auto=QCheckBox(L('Height from first image'))
        self.auto.clicked.connect(lambda v:self.change("auto",v))
        side.addWidget(self.auto)
        self.paper_btn=button(side,L('Page color'),self.background)
        r=row()
        button(r,L('Fit all'),lambda:self.fit_all(False)).setObjectName("primary")
        button(r,L('Fill all'),lambda:self.fit_all(True))
        self.frames=Combo()
        self.frames.setToolTip(L('Frame for the additional copy'))
        self.frames.activated.connect(self.choose_frame)
        side.addWidget(self.frames)
        self.frame_options=QWidget()
        side.addWidget(self.frame_options)
        r=QHBoxLayout(self.frame_options);r.setContentsMargins(0,0,0,0)
        self.fit_mode=Combo()
        self.fit_mode.addItems([L('Fit inside opening'),L('Fill')])
        self.fit_mode.activated.connect(lambda i:self.change("fill",bool(i)))
        r.addWidget(self.fit_mode,1)
        button(r,L('Preview'),self.preview_frame)
        self.reload_frames()
        side.addStretch()
        self.list=QListWidget()
        self.list.setMinimumHeight(140)
        self.list.setTextElideMode(Qt.ElideMiddle)
        self.list.currentRowChanged.connect(self.select)
        layers.addWidget(self.list,1)
        actions=QHBoxLayout();layers.addLayout(actions)
        self.raise_btn=button(actions,"\u2191",lambda:self.move_layer(-1))
        self.lower_btn=button(actions,"\u2193",lambda:self.move_layer(1))
        self.replace_btn=button(actions,L('Replace'),lambda:self.add(True))
        self.remove_btn=button(actions,L('Remove'),lambda:self.move_layer(0))
        self.photo_controls=QWidget()
        self.marks=Marks(self,layers,True,layer_view=self.sync_layers)
        self.marks.body.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Fixed)
        self.photo_controls.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Fixed)
        layers.addWidget(self.photo_controls)
        side=QVBoxLayout(self.photo_controls)
        side.setContentsMargins(0,0,0,0)
        for key,title,lo,hi in [('z',L('Scale %'),10,500),('angle',L('Rotation °'),-360,360)]:
            r=row();r.addWidget(QLabel(title))
            w=Number();w.setRange(lo,hi);w.setKeyboardTracking(False)
            r.addWidget(w);self.fields[key]=w
            w.valueChanged.connect(lambda v,k=key:self.change(k,v))
        self.border_controls(side)
        button(side,L('Recenter selection'),self.center)
        r=QHBoxLayout();dock.addLayout(r)
        button(r,L('Export PNG'),self.export)
        button(r,L('Publish…'),lambda:self.export(True)).setObjectName("primary")
        self.sync();self.clean=copy.deepcopy(self.d)

    def reload_frames(self):
        self.frames.clear()
        self.frames.addItem(L('No frame'),"")
        root=frame_dirs(self.editor.settings)["frames"]
        for path in sorted(root.glob("*.png")):
            if path.is_file():self.frames.addItem(path.stem,str(path))
        self.match_frame()

    def match_frame(self):
        path=self.d['frame']
        if path and self.frames.findData(path)<0:self.frames.addItem(Path(path).stem,path)
        self.frames.setCurrentIndex(self.frames.findData(path))
        self.frame_options.setVisible(bool(path))
        self.fit_mode.setCurrentIndex(int(self.d['fill']))

    def choose_frame(self,index):
        path=self.frames.itemData(index)
        try:
            if path:output.frame_data(self.cache,path)
            self.change("frame",path)
        except (ValueError,OSError,MemoryError) as err:
            self.prune_cache()
            self.match_frame()
            QMessageBox.warning(self,L('Frame'),str(err))

    def preview_frame(self):
        if not commit_number(self):return False
        if self.page.hidden:
            self.statusBar().showMessage(L('Show the collage first.'),4000);return
        try:
            base=output.render(self)
            output.preview(self,[(L('Collage'),base),(Path(self.d["frame"]).stem,output.decorate(self,base))])
        except (ValueError,OSError,MemoryError) as err:QMessageBox.warning(self,L('Preview'),str(err))

    def turn(self,direction):
        if not self.d['panels']:return
        if direction:
            poly=free.rotated(self.d,self.i,direction*self.step.value())
        else:
            x,y=zip(*self.d['free'][self.i])
            poly=free.rectangle(min(x),min(y),max(x),max(y))
        if not free.valid(poly):return
        self.remember()
        self.d['free'][self.i]=poly
        self.fit_gap();self.sync()

    def diagonal(self,horizontal):
        if not self.d['panels']:return
        cells=free.diagonal(len(self.d['panels']),self.slant.value(),horizontal)
        self.remember();self.d['free']=cells
        self.fit_gap();self.sync()

    def reset_cells(self):
        self.remember()
        self.d['free']=free.initial(dict(self.d,mode=0))
        self.fit_gap();self.sync()

    def fit_gap(self):
        d=self.d
        if d['mode']!=3:return
        while d['gap'] and any(free.shape(d,i).isEmpty() for i in range(len(d['panels']))):
            d['gap']//=2
            self.statusBar().showMessage(L('Spacing reduced to keep all cells visible.'),4000)

    def load_layouts(self,selected=""):
        self.presets.clear()
        settings=self.editor.settings
        settings.beginGroup("collage/layouts")
        try:names=settings.childKeys()
        finally:settings.endGroup()
        self.presets.addItems(sorted(names,key=str.casefold))
        self.presets.setCurrentIndex(self.presets.findText(selected))

    def save_layout(self):
        if not commit_number(self):return False
        name,ok=QInputDialog.getText(self,L('Save layout'),L('Layout name'))
        name=name.strip()
        if not ok or not name:return
        if not all(c.isalnum() or c in " _-" for c in name):
            QMessageBox.warning(self,L('Layout'),L('Use letters, numbers, spaces, hyphens or underscores.'));return
        settings=self.editor.settings
        key="collage/layouts/"+name
        if settings.contains(key) and QMessageBox.question(self,L('Layout'),L('Replace existing layout?'))!=QMessageBox.Yes:return
        item={k:v for k,v in self.d.items() if k not in ("panels","bubbles","marks","frame","fill")}
        settings.setValue(key,json.dumps(item))
        settings.sync()
        self.load_layouts(name)

    def use_layout(self,index):
        try:
            item=json.loads(self.editor.settings.value("collage/layouts/"+self.presets.itemText(index)))
            item.setdefault('free',[])
            if set(item)!=set(blank())-{"panels","bubbles","marks","frame","fill"}:raise ValueError()
            validate_layout(item)
        except (TypeError,ValueError,KeyError):
            QMessageBox.warning(self,L('Layout'),L('Invalid layout.'));return
        self.remember()
        self.d.update(item)
        self.ensure_cells()
        for f in self.d["panels"]:f["layers"][0]["cover"]=item["cover"]
        self.sync()

    def delete_layout(self):
        name=self.presets.currentText()
        if name and QMessageBox.question(self,L('Layout'),L('Delete ')+name+"?") == QMessageBox.Yes:
            self.editor.settings.remove("collage/layouts/"+name)
            self.load_layouts()

    def ensure_cells(self):
        d=self.d
        if d['mode']!=3:return
        while len(d['free'])<len(d['panels']):
            i=len(d['free'])
            offset=.05*(i%6)
            d['free'].append(free.rectangle(.15+offset,.15+offset,.65+offset,.65+offset))
        self.fit_gap()

    def prune_cache(self):
        # Keep the dictionary shared with Canvas and all undo/redo snapshots.
        keep=set()
        for state in [self.d,*self.hist,*self.future]:
            keep.add(state.get("frame"))
            keep.update(layer["src"] for panel in state["panels"] for layer in panel["layers"])
            marks=state.get("marks",[])
            keep.update(mark_source(m,marks) for m in marks)
        for key in self.images.keys()-keep:
            del self.images[key]
            if hasattr(self.cache,"openings"):self.cache.openings.pop(key,None)

    def sync(self):
        self.prune_cache()
        self.busy=True
        d=self.d;items=d['panels']
        self.i=max(0,min(self.i,len(items)-1));self.li=0
        cols,rows,g,h=geometry(d,self.images)
        d['H']=h;d['gap']=g
        loose=d['mode']==3
        self.free_controls.setVisible(loose)
        self.auto.setEnabled(not loose)
        self.summary.setText(L('{} images    ·    {} columns × {} rows', len(items), cols, rows))
        if loose:self.summary.setText(L('{} images · Free layout', len(items)))
        self.boxes=[]
        cw=(d['W']-(cols+1)*g)/cols
        ch=(h-(rows+1)*g)/rows
        for i in range(cols*rows):
            y,x=divmod(i,cols)
            x=g+x*(cw+g);y=g+y*(ch+g)
            self.boxes.append((round(x),round(y),round(x+cw)-round(x),round(y+ch)-round(y)))
        for i,item in enumerate(items):
            item['rect']=i if loose else self.boxes[i]
        self.mode.setCurrentIndex(d['mode'])
        self.auto.setChecked(d['auto'])
        for key,w in self.fields.items():
            src=d if key in d else self.current()
            w.setEnabled(bool(src) and not (key=='H' and d['auto'] and not loose) and not (key in ('rows','cols') and d['mode']))
            if src:w.setValue(src[key])
        self.match_frame()
        self.marks.sync()
        self.sync_colors()
        self.busy=False;self.page.update()

    def sync_layers(self,titles):
        panels=self.d["panels"]
        names=list(reversed(titles))
        names.extend(f"{i+1:02}   "+Path(item["layers"][0]["src"]).name for i,item in enumerate(panels))
        mark=self.marks.index
        photo=mark<0 and bool(panels)
        local=len(titles)-1-mark if mark>=0 else self.i
        count=len(titles) if mark>=0 else len(panels)
        from PySide6.QtCore import QSignalBlocker
        with QSignalBlocker(self.list):
            if names!=[self.list.item(i).text() for i in range(self.list.count())]:
                self.list.clear()
                self.list.addItems(names)
                for i,name in enumerate(names):self.list.item(i).setToolTip(name)
            self.list.setCurrentRow(local if mark>=0 else len(titles)+local if photo else -1)
        self.photo_controls.setVisible(photo)
        self.replace_btn.setVisible(photo)
        self.remove_btn.setEnabled(bool(count))
        self.raise_btn.setEnabled(local>0)
        self.lower_btn.setEnabled(local+1<count)

    def select(self,row):
        if self.busy or row<0:return
        n=len(self.marks.items)
        if row<n:
            self.marks.select(n-row)
        else:
            self.marks.index=-1
            self.i=row-n
            self.sync()

    def move_layer(self,delta):
        i=self.marks.index
        if i<0:return self.move_item(delta)
        if not delta:return self.marks.guard(self.marks.remove)
        items=self.marks.items.copy()
        j=i-delta
        if 0<=j<len(items):
            items.insert(j,items.pop(i))
            self.marks.guard(lambda:self.marks.commit(items,j))

    def current(self):
        return super().current() if self.d['panels'] else None

    def change(self,key,value):
        if self.busy:return
        target=self.d if key in self.d else self.current()
        if target and target[key]!=value:
            self.remember()
            if key=='mode' and value==3 and not self.d['free']:
                self.d['free']=free.initial(self.d)
            target[key]=value
            if key in ('mode','W','H','gap'):self.ensure_cells()
            self.sync()

    def fit_all(self,cover):
        self.remember()
        self.d['cover']=cover
        for f in self.d['panels']:f['layers'][0].update(x=0,y=0,z=100,cover=cover,angle=0)
        self.sync()

    def move_item(self,delta):
        items=self.d['panels']
        j=self.i+delta
        if not 0<=j<len(items):return
        self.remember()
        item=items.pop(self.i)
        if delta:items.insert(j,item)
        elif self.i<len(self.d['free']):self.d['free'].pop(self.i)
        self.i=j;self.sync()

    def add(self,replace=False):
        if replace and not self.current():return
        fn=QFileDialog.getOpenFileName if replace else QFileDialog.getOpenFileNames
        value=fn(self,L('Images'),"",L('Images (*.png *.jpg *.jpeg *.webp *.bmp)'))[0]
        if value:self.insert([value] if replace else value,replace)

    def insert(self,files,replace=False):
        if not files:return
        items=self.d['panels']
        if not replace and len(files)+len(items)>100:
            QMessageBox.warning(self,L('Collage'),L('Up to 100 images per composition.'));return
        try:
            for path in files:self.cache.load(path)
        except (ValueError,OSError,MemoryError) as err:
            self.prune_cache()
            QMessageBox.warning(self,L('Image'),str(err));return
        self.remember()
        self.marks.index=-1
        if replace:self.current()['src']=files[0]
        else:
            empty=not items
            for path in files:items.append(dict(layers=[layer(path,self.d['cover'])]))
            if self.d['mode']==3:
                if empty and not self.d['free']:self.d['free']=free.initial(dict(self.d,mode=0))
                self.i=len(items)-1
                self.ensure_cells()
        self.sync()

    def dropEvent(self,e):
        self.insert([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
        e.setDropAction(Qt.CopyAction);e.accept()

    def history(self,src,dst):
        if src and not self.page.drag:
            dst.append(self.d);self.d=src.pop();self.sync()

    def reset_grid(self,d,cache,name=None):
        self.marks.index=-1
        self.cache=cache;self.images=cache.images;self.document=name;self.d=d
        self.i=0;self.hist=[];self.future=[];self.sync();self.clean=copy.deepcopy(d)

    def new(self):
        if self.ok():self.reset_grid(blank(),Canvas())

    def save(self,another=False):
        if not commit_number(self):return False
        name=None if another else self.document
        if not name:name=QFileDialog.getSaveFileName(self,L('Save collage'),"Collage.avegrid","Collage (*.avegrid)")[0]
        if not name:return False
        d=copy.deepcopy(self.d)
        write_marks(d)
        d["frame"]=encode_path(d["frame"])
        for f in d['panels']:
            del f['rect']
            l=f['layers'][0];l['src']=encode_path(l['src'])
        raw=json.dumps(dict(version=1,grid=d),ensure_ascii=False).encode()
        out=QSaveFile(name)
        if not out.open(QIODevice.WriteOnly) or out.write(raw)!=len(raw) or not out.commit():
            QMessageBox.warning(self,L('Collage'),L('Write failed.'));return False
        self.document=name;self.clean=copy.deepcopy(self.d)
        self.statusBar().showMessage(L('Collage saved'),3000)
        return True

    def openProject(self,name=None):
        name=name or QFileDialog.getOpenFileName(self,L('Open collage'),"","Collage (*.avegrid)")[0]
        if not name:return
        try:
            if Path(name).stat().st_size>2000000:raise ValueError()
            doc=json.loads(Path(name).read_bytes());d=doc['grid']
            d.setdefault('marks',[])
            d.setdefault("fill",False)
            d["frame"]=decode_path(d.get("frame",""))
            if not isinstance(d["frame"],str) or type(d["fill"])!=bool:raise ValueError()
            d.setdefault('free',[])
            if doc['version']!=1 or set(d)!=set(blank()) or d['bubbles']!=[]:raise ValueError()
            validate_layout(d)
            if not isinstance(d['panels'],list) or len(d['panels'])>100:raise ValueError()
            if d['mode']==3 and (len(d['free'])<len(d['panels']) or
                    any(free.shape(d,i).isEmpty() for i in range(len(d['panels'])))):raise ValueError()
            cache=Canvas()
            for f in d['panels']:
                l,=f['layers']
                border_defaults(l)
                if set(l)!=set(layer('')) or type(l['cover'])!=bool:raise ValueError()
                for key,lo,hi in [('x',-10000,10000),('y',-10000,10000),('angle',-360,360),('z',10,500)]:
                    if type(l[key]) not in ((int,float) if key in ('x','y') else (int,)) or not lo<=l[key]<=hi:raise ValueError()
                if l['opacity']!=100 or l['locked'] is not False or l['visible'] is not True:raise ValueError()
                l['src']=decode_path(l['src']);cache.load(l['src'])
            if d["frame"]:output.frame_data(cache,d["frame"])
            read_marks(d,cache,True)
            if self.ok():self.reset_grid(d,cache,name)
        except Exception as err:QMessageBox.warning(self,L('Collage'),L('Could not read project. ')+str(err))

    def save_page_png(self,image,out):
        try:output.write_png(image,out,output.optimize_png())
        except ValueError as err:raise OSError(str(err)) from err
        return True

    def suggested_png(self,folder):
        return output.suggested_name(self,folder)

    def export(self,report=False):
        if not commit_number(self):return False
        if not self.d['panels']:
            self.statusBar().showMessage(L('Add at least one photo.'),4000);return
        if not report and not self.d["frame"]:return super().export()
        if report and self.page.hidden:
            self.statusBar().showMessage(L('Show the collage first to review attachments.'),4000);return
        try:
            folder=locations(self.editor.settings)["Immagini"]
            folder.mkdir(parents=True,exist_ok=True)
            title=L('Publish collage') if report else L('Export collage and frame')
            name=QFileDialog.getSaveFileName(self,title,
                str(folder/self.suggested_png(folder)),"PNG (*.png)",options=QFileDialog.DontConfirmOverwrite)[0]
            if not name:return
            saved=output.publish(self,name,report)
            if saved:
                self.editor.gallery_dirty=True
                self.statusBar().showMessage(L('Saved {} files to {}', len(saved), Path(name).parent),7000)
        except (OSError,ValueError,MemoryError) as err:QMessageBox.warning(self,L('Collage'),str(err))


def validate_layout(d):
    if not isinstance(d['free'],list) or len(d['free'])>100 or not all(free.valid(p) for p in d['free']):raise ValueError()
    for key,lo,hi in [('cols',1,100),('rows',1,100),('gap',0,200),('W',300,8000),('H',300,8000),('mode',0,3)]:
        if type(d[key])!=int or not lo<=d[key]<=hi:raise ValueError()
    if type(d['auto'])!=bool or type(d['cover'])!=bool or not isinstance(d['color'],str) or not QColor(d['color']).isValid():raise ValueError()
