from lingue import L
from testi import draw_text,decode,DEFAULT
from identita import stamp_info,stamped
"""Motore condiviso. Coordinate in pixel del documento, origine in alto a sinistra."""
from dataclasses import dataclass, replace, asdict
from mosaico import Stroke,pixelate
from pathlib import Path
from PySide6.QtCore import QPointF,QRectF,QSaveFile,QIODevice
from PySide6.QtGui import QImage,QImageReader,QPainter,QTransform
from PySide6.QtGui import QFont,QFontMetrics,QColor,QPainterPath,QPen

# Bound decoded source images per document, including undo/redo references.
IMAGE_BUDGET=2*1024**3

@dataclass(frozen=True)
class Layer:
    path: str
    x: int = 0
    y: int = 0
    scale: int = 100
    angle: int = 0
    opacity: int = 100
    visible: bool = True
    locked: bool = False
    role: str = "image"
    target: str = "auto"
    mask: str = ""
    texture: str = ""
    frame_width: int = 0
    frame_height: int = 0
    strokes: tuple = ()
    flip_x: bool = False
    flip_y: bool = False

    def __post_init__(self):
        if type(self.flip_x)!=bool or type(self.flip_y)!=bool or ((self.flip_x or self.flip_y) and self.role!="image"):
            raise ValueError(L('Invalid image flip'))
        if not isinstance(self.strokes,(list,tuple)) or (self.strokes and self.role!="image"):
            raise ValueError(L('Mosaic requires an image layer'))
        object.__setattr__(self,"strokes",tuple(st if isinstance(st,Stroke) else Stroke(**st) for st in self.strokes))
        if (any(type(n)!=int or not 0<=n<=65535 for n in (self.frame_width,self.frame_height))
                or bool(self.frame_width)!=bool(self.frame_height)
                or (self.frame_width and self.role!="frame")):
            raise ValueError(L('Invalid frame reference size'))
        if not isinstance(self.mask,str) or not isinstance(self.texture,str) or ((self.mask or self.texture) and self.role!="frame"):
            raise ValueError(L('Invalid mask'))
        if self.role not in ("image","signature","frame","rating","extra","text"):
            raise ValueError(L('Unsupported layer type'))
        if self.target not in ("auto","main","frame") or (self.role=="frame" and self.angle):
            raise ValueError(L('Invalid destination or rotation'))
        if not isinstance(self.path,str) or not self.path:
            raise ValueError(L('Invalid image path'))
        for value,lo,hi in [(self.x,-100000,100000),(self.y,-100000,100000),
                            (self.scale,1,2000),(self.angle,-360,360),(self.opacity,0,100)]:
            if type(value)!=int or not lo<=value<=hi:
                raise ValueError(L('Layer value out of range'))
        if type(self.visible)!=bool or type(self.locked)!=bool:
            raise ValueError(L('Invalid layer state'))

    def matrix(self,image):
        w,h=image.width()/2,image.height()/2
        t=QTransform()
        # The reference dimensions anchor the center only. Scale the current artwork.
        t.translate(self.x+(self.frame_width or image.width())/2,
                    self.y+(self.frame_height or image.height())/2)
        t.rotate(self.angle)
        t.scale(self.scale/(-100 if self.flip_x else 100),self.scale/(-100 if self.flip_y else 100))
        t.translate(-w,-h)
        return t

@dataclass(frozen=True)
class State:
    width: int = 0
    height: int = 0
    layers: tuple = ()
    index: int = -1
    source: str = ""

class Canvas:
    def __init__(self):
        self.state=State()
        self.images={}
        self.mosaics={}
        self.past=[]
        self.future=[]

    @property
    def source(self):
        return self.state.source

    def load(self,path):
        if path in self.images:return self.images[path]
        f=Path(path)
        if not f.is_absolute() or path.startswith(("\\\\","//")) or f.suffix.lower() not in (".png",".jpg",".jpeg",".webp",".bmp"):
            raise ValueError(L('Choose a local PNG, JPEG, BMP or WebP photo.'))
        reader=QImageReader(path)
        reader.setAutoTransform(True)
        if bytes(reader.format()).lower() not in (b"png",b"jpeg",b"webp",b"bmp"):
            raise ValueError(L('Cannot read image: ')+f.name)
        size=reader.size()
        if not size.isValid() or size.isEmpty() or max(size.width(),size.height())>65535 or size.width()*size.height()>64000000:
            raise ValueError(L('Unsupported size')+" - "+f.name)
        available=IMAGE_BUDGET-sum(image.sizeInBytes() for image in self.images.values())
        if size.width()*size.height()*4>available:
            raise MemoryError(L("Image cache limit reached. Try smaller images."))
        im=reader.read()
        if im.isNull():raise ValueError(f.name+" • "+reader.errorString())
        if im.sizeInBytes()>available:
            raise MemoryError(L("Image cache limit reached. Try smaller images."))
        self.images[path]=im
        return im

    def prune(self):
        keep={k for s in self.past+self.future+[self.state] for l in s.layers for k in (l.path,l.mask,l.texture)}
        self.images={k:v for k,v in self.images.items() if k in keep}
        self.mosaics={k:v for k,v in self.mosaics.items() if k[0] in keep}

    def dynamic(self,state):
        items=list(state.layers)
        for i,l in enumerate(items):
            style=stamp_info(l)
            if not style:continue
            key=stamped(style,style["stamp"],style.get("template"),state)
            if key!=l.path:
                self.make_text(key)
                items[i]=replace(l,path=key)
        return state if tuple(items)==state.layers else replace(state,layers=tuple(items))

    def insert_stamp(self,kind,value):
        s=self.state
        if not s.source:raise ValueError(L('Load a photo first.'))
        copy=kind=="copyright"
        key=stamped(dict(DEFAULT,size=30 if copy else 28),kind,value,s)
        im=self.make_text(key)
        w,h=im.width(),im.height()
        scale=max(1,min(100,int(94*min(s.width/w,s.height/h))))
        cx=.03*s.width+w*scale/200 if copy else s.width/2
        cy=.97*s.height-h*scale/200 if copy else .03*s.height+h*scale/200
        layer=Layer(key,round(cx-w/2),round(cy-h/2),scale,role="text",
                    opacity=78 if copy else 100,target="main" if copy else "auto")
        self.commit(replace(s,layers=s.layers+(layer,),index=len(s.layers)))

    def commit(self,state):
        state=self.dynamic(state)
        if state==self.state:return
        self.past=(self.past+[self.state])[-100:]
        self.future.clear()
        self.state=state
        self.prune()

    def undo(self):
        if self.past:
            self.future.append(self.state)
            self.state=self.past.pop()

    def redo(self):
        if self.future:
            self.past.append(self.state)
            self.state=self.future.pop()

    def add(self,paths):
        s=self.state
        try:
            for path in paths:
                im=self.load(path)
                w,h=s.width or im.width(),s.height or im.height()
                if w*h>64000000 or max(w,h)>65535:raise ValueError(L('Unsupported size'))
                layer=Layer(path,round((w-im.width())/2),round((h-im.height())/2))
                s=State(w,h,s.layers+(layer,),len(s.layers),s.source or path)
            self.commit(s)
        finally:self.prune()

    def make_text(self,key):
        if key in self.images:return self.images[key]
        im=draw_text(decode(key))
        self.images[key]=im
        return im

    def overlay(self,role,path,update=False,*,mask="",texture="",opacity=None,angle=None):
        s=self.state
        if not s.width:raise ValueError(L('Load an image first.'))
        if role=="frame":
            i=next((i for i,l in enumerate(s.layers) if l.role=="frame"),None)
        else:i=s.index if update else None
        if i is not None and (s.layers[i].locked or s.layers[i].role!=role):
            raise ValueError(L('Layer locked or incompatible.'))
        try:
            for aux in (mask,texture):
                if aux:self.load(aux)
            im=self.make_text(path) if role=="text" else self.load(path)
        except (ValueError,OSError,MemoryError):
            self.prune()
            raise
        w,h=im.width(),im.height()
        fraction={"frame":.65,"text":.45,"extra":.25,"rating":.15}[role]
        scale=max(1,min(100,int(100*fraction*min(s.width/w,s.height/h))))
        items=list(s.layers)
        if i is None:
            i=len(items)
            items.append(Layer(path,round((s.width-w)/2),round((s.height-h)/2),scale,role=role))
        else:
            old=items[i]
            src=self.images[old.path]
            if role=="frame":
                items[i]=replace(old,path=path,frame_width=old.frame_width or src.width(),
                                 frame_height=old.frame_height or src.height())
            else:
                items[i]=replace(old,path=path,x=old.x+round((src.width()-w)/2),
                                 y=old.y+round((src.height()-h)/2))
        if role=="frame":
            items[i]=replace(items[i],mask=mask,texture=texture)
        if role=="text" and path.startswith("styled:"):
            items[i]=replace(items[i],scale=items[i].scale if update else 100,
                             opacity=opacity if opacity is not None else items[i].opacity,
                             angle=angle if angle is not None else items[i].angle)
        self.commit(replace(s,layers=tuple(items),index=i))

    def signature_index(self):
        s=self.state
        if s.index>=0 and s.layers[s.index].role=="signature":
            return s.index
        return next((i for i in reversed(range(len(s.layers)))
                     if s.layers[i].role=="signature"),None)

    def sign(self,path,substitute=False):
        s=self.state
        if not s.width:
            raise ValueError(L('Open the image to sign first.'))
        if Path(path).suffix.lower()!=".png":
            raise ValueError(L('Select a PNG signature.'))
        i=self.signature_index() if substitute else None
        if substitute and (i is None or s.layers[i].locked):
            raise ValueError(L('Select an unlocked signature.'))
        try:
            im=self.load(path)
            w,h=im.width(),im.height()
            items=list(s.layers)
            if i is None:
                # Non ingrandire firme piccole. Margine iniziale del 3%.
                scale=max(1,min(100,int(25*s.width/w),int(18*s.height/h)))
                x=round(.97*s.width-w*(100+scale)/200)
                y=round(.97*s.height-h*(100+scale)/200)
                items.append(Layer(path,x=x,y=y,scale=scale,role="signature"))
                i=len(items)-1
            else:
                old=items[i]
                src=self.images[old.path]
                scale=max(1,min(2000,round(old.scale*src.width()/w)))
                items[i]=replace(old,path=path,scale=scale,
                    x=old.x+round((src.width()-w)/2),
                    y=old.y+round((src.height()-h)/2))
            self.commit(replace(s,layers=tuple(items),index=i))
        finally:
            self.prune()

    def position_signature(self,anchor):
        s=self.state
        i=self.signature_index()
        if i is None:return
        layer=s.layers[i]
        if layer.locked or not layer.visible:return
        im=self.images[layer.path]
        rect=layer.matrix(im).mapRect(QRectF(im.rect()))
        def center(size,span,a):
            margin=.03*size+span/2
            return (margin,size/2,size-margin)[a]
        point=QPointF(center(s.width,rect.width(),anchor[0]),
                      center(s.height,rect.height(),anchor[1]))
        items=list(s.layers)
        items[i]=replace(layer,x=round(point.x()-im.width()/2),
                         y=round(point.y()-im.height()/2))
        self.commit(replace(s,layers=tuple(items),index=i))

    def edit(self,**changes):
        s=self.state
        if s.index<0:return
        layer=s.layers[s.index]
        if layer.locked and set(changes)-{"locked","visible"}:return
        items=list(s.layers)
        items[s.index]=replace(layer,**changes)
        self.commit(replace(s,layers=tuple(items)))

    def arrange(self,mode):
        s=self.state
        i=s.index
        if i<0 or s.layers[i].locked:return
        items=list(s.layers)
        if mode=="delete":
            items.pop(i)
            i=min(i,len(items)-1)
        elif mode=="duplicate":
            if items[i].role=="frame":raise ValueError(L('Only one frame per composition.'))
            items.insert(i+1,items[i])
            i+=1
        else:
            j=i+mode
            if not 0<=j<len(items):return
            items.insert(j,items.pop(i))
            i=j
        photos=[a.path for a in items if a.role=="image"]
        source=s.source if s.source in photos else next(iter(photos),"")
        if source!=s.source:
            items=[l for l in items if (stamp_info(l) or {}).get("stamp")!="seed"]
            i=min(i,len(items)-1)
        self.commit(replace(s,index=i,layers=tuple(items),source=source))

    def layer_image(self,l):
        source=self.images[l.path]
        if not l.strokes:return source
        key=(l.path,l.strokes)
        if key not in self.mosaics:
            if len(self.mosaics)>=2:self.mosaics.pop(next(iter(self.mosaics)))
            self.mosaics[key]=pixelate(source,l.strokes)
        return self.mosaics[key]

    def mosaic(self,stroke=None):
        s=self.state
        if s.index<0:return
        l=s.layers[s.index]
        if l.role!="image" or l.locked or not l.visible or not l.opacity:
            raise ValueError(L('Select a visible, unlocked image layer.'))
        if stroke is not None:
            im=self.images[l.path]
            if not stroke.shape().intersects(QRectF(im.rect())):return
        strokes=l.strokes+(stroke,) if stroke is not None else ()
        self.layer_image(replace(l,strokes=strokes))
        self.edit(strokes=strokes)

    def paint(self,painter,state=None):
        s=state or self.state
        painter.save()
        painter.setClipRect(QRectF(0,0,s.width,s.height))
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        for l in s.layers:
            if not l.visible or not l.opacity:continue
            im=self.layer_image(l)
            painter.save()
            painter.setOpacity(l.opacity/100)
            painter.setTransform(l.matrix(im),True)
            painter.drawImage(0,0,im)
            if l.texture:painter.drawImage(im.rect(),self.images[l.texture])
            painter.restore()
        painter.restore()

    def export(self,path):
        s=self.state
        if not s.width or not any(l.visible and l.opacity for l in s.layers):
            raise ValueError(L('No visible layers.'))
        if path.exists() or path.suffix.lower()!=".png":
            raise ValueError(L('Choose an unused PNG filename.'))
        image=QImage(s.width,s.height,QImage.Format_ARGB32_Premultiplied)
        if image.isNull():raise MemoryError(L('Not enough memory to export.'))
        image.fill(0)
        painter=QPainter(image)
        try:self.paint(painter)
        finally:painter.end()
        out=QSaveFile(str(path))
        out.setDirectWriteFallback(False)
        if not out.open(QIODevice.WriteOnly) or not image.save(out,"PNG") or not out.commit():
            raise OSError(L('Export failed'))

    def data(self):
        s=self.state
        layers=[]
        for layer in s.layers:
            row=asdict(layer)
            row.pop("strokes")
            if layer.strokes:
                row["strokes"]=[dict(mode=t.mode,tile=t.tile,diameter=t.diameter,
                                     points=[list(pt) for pt in t.points]) for t in layer.strokes]
            layers.append(row)
        return dict(version=1,width=s.width,height=s.height,source=s.source,layers=layers)

    @classmethod
    def restore(cls,data):
        if not isinstance(data,dict) or data.get("version")!=1 or set(data)-{"source"}!={"version","width","height","layers"}:
            raise ValueError(L('Unsupported composition version'))
        w,h=data["width"],data["height"]
        if any(type(n)!=int or not 1<=n<=65535 for n in (w,h)) or w*h>64000000:
            raise ValueError(L('Unsupported size'))
        if not isinstance(data["layers"],list):raise ValueError(L('Invalid layers'))
        items=tuple(Layer(**item) for item in data["layers"])
        obj=cls()
        if sum(l.role=="frame" for l in items)>1:raise ValueError(L('Too many frames'))
        for layer in items:
            if layer.role=="text":obj.make_text(layer.path)
            else:obj.load(layer.path)
            for aux in (layer.mask,layer.texture):
                if aux:obj.load(aux)
        photos=[l.path for l in items if l.role=="image"]
        source=data.get("source",next(iter(photos),""))
        if source and source not in photos:raise ValueError(L('Original missing from layers'))
        obj.state=obj.dynamic(State(w,h,items,len(items)-1,source))
        return obj


