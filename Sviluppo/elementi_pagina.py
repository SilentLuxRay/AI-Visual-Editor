import maniglie as grips
from lingue import L
"""Elementi sovrapposti all'intera pagina, indipendenti dalle celle."""
from pathlib import Path
from copy import deepcopy
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QMessageBox
from PySide6.QtCore import QPointF,QRectF,Qt
from PySide6.QtGui import QTransform,QPen,QColor
from interfaccia import Combo,Number,Slider
from PySide6.QtCore import QSignalBlocker
from livelli import Layer,State
from testi import TextDialog,encode,decode,DEFAULT,preset_values
from identita import stamped,author,copyright_default
from percorsi import encode_path,decode_path

def identity(items):
    return State(layers=tuple(Layer(m['path'],role='signature',opacity=m['opacity'])
                              for m in items if m['kind']=='signature'))

def source(m,items):
    if m['kind']!='copyright':return m['path']
    style=decode(m['path'])
    return stamped(style,'copyright',style['text'],identity(items))

def prepare(items,cache,grid):
    if not isinstance(items,list):raise ValueError(L('Invalid page elements'))
    for kind in ('copyright','signature'):
        if sum(m['kind']==kind for m in items)>1:raise ValueError(L('Duplicate element'))
    results=[]
    for m in items:
        kind=m['kind']
        if kind not in ('signature','copyright') and not (grid and kind=='text'):
            raise ValueError(L('Unsupported element'))
        for axis in ('x','y'):
            if type(m[axis]) not in (int,float) or not 0<=m[axis]<=1:raise ValueError(L('Invalid position'))
        key=source(m,items)
        Layer(key,angle=m['angle'],scale=m['scale'],opacity=m['opacity'])
        if kind=='signature':
            if Path(key).suffix.lower()!='.png':raise ValueError(L('Choose a PNG signature'))
            im=cache.load(key)
        else:im=cache.make_text(key)
        results.append(im)
    return results

def write_marks(data):
    for m in data['marks']:
        if m['kind']=='signature':m['path']=encode_path(m['path'])

def read_marks(data,cache,grid=False):
    for m in data.setdefault('marks',[]):
        if m['kind']=='signature':m['path']=decode_path(m['path'])
    prepare(data['marks'],cache,grid)

class Marks:
    def __init__(self,owner,box,grid=False,layer_view=None):
        self.layer_view=layer_view
        self.ui_text=owner.ui_text
        self.owner=owner
        self.grid=grid
        self.index=-1
        self.images=[]
        self.title=QPushButton(self.ui_text('Signature and copyright') if not grid else self.ui_text('Signature, copyright and text'))
        self.title.setCheckable(True)
        box.addWidget(self.title)
        self.body=QWidget()
        box.addWidget(self.body)
        self.body.setVisible(bool(layer_view))
        if layer_view:self.title.hide()
        self.title.toggled.connect(self.body.setVisible)
        layout=QVBoxLayout(self.body)
        layout.setContentsMargins(0,0,0,0)
        def row():
            r=QHBoxLayout();layout.addLayout(r);return r
        def button(r,title,fn):
            w=QPushButton(title)
            r.addWidget(w)
            w.clicked.connect(lambda:self.guard(fn))
            return w
        r=row()
        self.signatures=Combo()
        self.signatures.setPlaceholderText(self.ui_text('Choose signature…'))
        self.signatures.setModel(owner.editor.signatures.model())
        self.signatures.setCurrentIndex(-1)
        self.signatures.model().modelReset.connect(lambda:self.signatures.setCurrentIndex(-1))
        self.signatures.activated.connect(lambda _:self.guard(self.sign))
        r.addWidget(self.signatures,1)
        button(r,"+ Copyright",self.copyright)
        if grid:
            r=row()
            self.presets=Combo()
            self.presets.setModel(owner.editor.preset.model())
            self.presets.setCurrentIndex(-1)
            self.presets.setPlaceholderText(self.ui_text('Text preset…'))
            self.presets.activated.connect(lambda _:self.guard(self.preset))
            r.addWidget(self.presets,1)
            button(r,self.ui_text('+ Text'),lambda:self.edit(False))
        self.list=Combo()
        self.list.activated.connect(self.select)
        layout.addWidget(self.list)
        self.details=QWidget()
        layout.addWidget(self.details)
        layout=QVBoxLayout(self.details)
        layout.setContentsMargins(0,0,0,0)
        self.fields={}
        for key,label,lo,hi in [('scale',self.ui_text('Scale %'),1,2000),('opacity',self.ui_text('Opacity %'),0,100),('angle',self.ui_text('Rotation °'),-360,360)]:
            r=row();r.addWidget(QLabel(label))
            w=Number();w.setRange(lo,hi);w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda v,k=key:self.guard(lambda:self.change(k,v)))
            if grid and key=="opacity":
                w.setSuffix(" %")
                self.opacity_slider=Slider(Qt.Horizontal)
                self.opacity_slider.setRange(lo,hi)
                self.opacity_slider.setMinimumWidth(44)
                self.opacity_slider.valueChanged.connect(self.slide_opacity)
                self.opacity_slider.sliderReleased.connect(self.finish_opacity)
                self.drag_start=None
                r.addWidget(self.opacity_slider,1)
            self.fields[key]=w;r.addWidget(w)
        r=row()
        self.edit_btn=button(r,self.ui_text('Edit'),lambda:self.edit(True))
        button(r,self.ui_text('Center selection'),lambda:self.update(x=.5,y=.5))
        if not layer_view:button(r,self.ui_text('Remove'),self.remove)

    @property
    def items(self):return self.owner.d['marks']

    def guard(self,fn):
        try:fn()
        except (ValueError,TypeError,KeyError,OSError,MemoryError) as err:
            self.sync()
            QMessageBox.warning(self.owner,self.ui_text('Page elements'),str(err))

    def sync(self):
        self.images=prepare(self.items,self.owner.cache,self.grid)
        if self.index>=len(self.items):self.index=-1
        titles=[]
        self.list.clear()
        self.list.addItem(self.ui_text('Photos and panels') if "cols" not in self.owner.d else self.ui_text('Grid photos'))
        sig=-1
        for m in self.items:
            if m['kind']=='signature':
                title=self.ui_text('Signature · ')+Path(m['path']).stem
                sig=self.signatures.findData(m['path'])
            elif m['kind']=='copyright':title="Copyright"
            else:title=self.ui_text('Text · ')+decode(m['path'])['text'].replace('\n',' ')[:36]
            titles.append(title)
            if not self.layer_view:self.list.addItem(title)
        self.signatures.setCurrentIndex(sig)
        self.list.setCurrentIndex(self.index+1)
        self.list.setVisible(bool(self.items) and not self.layer_view)
        if self.layer_view:self.layer_view(titles)
        self.details.setVisible(self.index>=0)
        if self.index>=0:
            m=self.items[self.index]
            self.edit_btn.setVisible(m['kind']!='signature')
            for k,w in self.fields.items():
                w.blockSignals(True);w.setValue(m[k]);w.blockSignals(False)

            if self.grid:
                with QSignalBlocker(self.opacity_slider):
                    self.opacity_slider.setValue(m["opacity"])

    def slide_opacity(self,value):
        if self.index<0:return
        if not self.opacity_slider.isSliderDown():
            self.guard(lambda:self.change("opacity",value))
            return
        mark=self.items[self.index]
        if self.drag_start is None:self.drag_start=(mark,mark["opacity"])
        mark["opacity"]=value
        with QSignalBlocker(self.fields["opacity"]):
            self.fields["opacity"].setValue(value)
        self.owner.page.update()

    def finish_opacity(self):
        if self.drag_start is None:return
        mark,old=self.drag_start
        self.drag_start=None
        value=mark["opacity"]
        mark["opacity"]=old
        if self.index>=0 and mark is self.items[self.index]:
            self.guard(lambda:self.change("opacity",value))

    def select(self,row):
        self.index=row-1
        if row:
            self.owner.bi=None
            if self.layer_view:self.owner.tabs.setCurrentIndex(1)
            else:self.title.setChecked(True)
        self.sync();self.owner.page.update()

    def commit(self,items,index):
        prepare(items,self.owner.cache,self.grid)
        if self.items!=items:
            self.owner.remember()
            self.owner.d['marks']=items
        self.select(index+1)

    def update(self,**changes):
        if self.index<0:return
        items=deepcopy(self.items)
        if 'x' in changes:items[self.index].pop('anchor',None)
        items[self.index].update(changes)
        self.commit(items,self.index)

    def change(self,key,v):self.update(**{key:v})

    def remove(self):
        items=self.items.copy();items.pop(self.index)
        self.commit(items,-1)

    def add(self,kind,key,opacity=100,angle=0):
        items=deepcopy(self.items)
        for i,m in enumerate(items):
            if kind!='text' and m['kind']==kind:
                if kind=='signature':m['path']=key
                self.commit(items,i)
                return
        m=dict(kind=kind,path=key,x=.5,y=.5,scale=100,opacity=opacity,angle=angle)
        items.append(m)
        im=prepare(items,self.owner.cache,self.grid)[-1]
        w,h=self.owner.d['W'],self.owner.d['H']
        if kind=='signature':
            m['scale']=max(1,min(100,int(25*w/im.width()),int(18*h/im.height())))
        else:m['scale']=max(1,min(100,int(94*w/im.width()),int(94*h/im.height())))
        if kind!='text':
            dx=min(.47,im.width()*m['scale']/200/w)
            dy=min(.47,im.height()*m['scale']/200/h)
            m.update(x=.97-dx if kind=='signature' else .03+dx,y=.97-dy)
        if kind=='copyright':m.update(anchor='left',x=.03)
        self.commit(items,len(items)-1)

    def sign(self):
        path=self.signatures.currentData()
        if path:self.add('signature',path)

    def copyright(self):
        self.add('copyright',encode(dict(DEFAULT,size=30,text=copyright_default())),78)

    def preset(self):
        style,opacity,angle=preset_values(self.presets.currentData())
        self.add('text',encode(style),opacity,angle)

    def edit(self,existing):
        m=self.items[self.index] if existing else None
        if m and m['kind']=='signature':return
        l=Layer(m['path'],role='text',opacity=m['opacity'],angle=m['angle']) if m else None
        dlg=TextDialog(self.owner,l)
        if m and m['kind']=='copyright':
            dlg.setWindowTitle("Copyright · {NAME}   {YEAR}   {DATE}")
            dlg.presets.setEnabled(False)
            dlg.presets.hide()
            dlg.manage_btn.hide()
            for button in dlg.findChildren(QPushButton):
                if button.text().startswith(L('Save preset')):button.hide()
        ok=dlg.exec()
        self.owner.editor.reload_presets()
        if self.grid:self.presets.setCurrentIndex(-1)
        if ok:
            style,opacity,angle=dlg.values()
            if existing:self.update(path=encode(style),opacity=opacity,angle=angle)
            else:self.add('text',encode(style),opacity,angle)
        dlg.deleteLater()

    def transform(self,i):
        m=self.items[i];im=self.images[i];d=self.owner.d
        t=QTransform()
        x=m['x']*d['W']
        if m['kind']=='copyright' and m.get('anchor')=='left':
            x+=im.width()*m['scale']/200
        t.translate(x,m['y']*d['H'])
        t.rotate(m['angle']);t.scale(m['scale']/100,m['scale']/100)
        t.translate(-im.width()/2,-im.height()/2)
        return t

    def draw(self,p,k):
        for i,m in enumerate(self.items):
            p.save()
            p.setWorldTransform(self.transform(i),True)
            p.setOpacity(m['opacity']/100)
            p.drawImage(QPointF(),self.images[i])
            if k and i==self.index:
                pen=QPen(QColor('#59dbcc'),2,Qt.DashLine);pen.setCosmetic(True)
                p.setOpacity(1);p.setPen(pen);p.setBrush(Qt.NoBrush)
                p.drawRect(QRectF(self.images[i].rect()))
            p.restore()

    def handles(self):
        i=self.index
        if not 0<=i<len(self.items):return {}
        m=self.items[i]
        if m["kind"]!="signature" or not m["opacity"]:return {}
        return grips.handles(QRectF(self.images[i].rect()),self.transform(i))

    def resize_drag(self,delta):
        page=self.owner.page
        i=self.index
        prev=page.before["marks"][i]
        scale,shift=grips.proportional(page.vector,delta,prev["scale"])
        d=self.owner.d
        self.items[i].update(scale=scale,x=max(0,min(1,prev["x"]+shift.x()/d["W"])),
                             y=max(0,min(1,prev["y"]+shift.y()/d["H"])))
        grips.show_value(self.fields["scale"],scale)

    def press(self,pt):
        page=self.owner.page
        points=self.handles()
        key=grips.hit(points,pt,page.frame()[2])
        if key:
            page.drag="resize_mark"
            page.start=pt
            page.before=deepcopy(self.owner.d)
            page.vector=grips.diagonal(points,key)
            page.setCursor(grips.cursor(key))
            return True
        for i in reversed(range(len(self.items))):
            if self.items[i]['opacity'] and QRectF(self.images[i].rect()).contains(self.transform(i).inverted()[0].map(pt)):
                self.select(i+1)
                page=self.owner.page
                page.drag='mark';page.start=pt;page.before=deepcopy(self.owner.d)
                return True
        if self.index>=0:self.select(0)
        return False

    def filename(self,base):
        name=author(identity(self.items))
        return base+('_'+name if name else '')+'.png'

    def validate_export(self):
        self.sync()
        self.check_copyright()

    def check_copyright(self):
        for m in self.items:
            if m['kind']=='copyright' and m['opacity'] and '{NAME}' in decode(m['path'])['text'] and not author(identity(self.items)):
                raise ValueError(self.ui_text('Choose a visible signature or replace {NAME} in the copyright.'))
