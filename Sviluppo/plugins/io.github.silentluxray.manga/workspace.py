import maniglie as grips
from lingue import translator
L=translator("io.github.silentluxray.manga")
import sys, json, math, copy
from types import SimpleNamespace
from elementi_pagina import prepare
from testi import decode,encode,TextDialog,DEFAULT
from livelli import Layer
from pathlib import Path
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from percorsi import ROOT,encode_path,decode_path
from cartelle import locations
from interfaccia import Number,Combo
from livelli import Canvas
from elementi_pagina import Marks,write_marks,read_marks
from collage import Composition,Page as BasePage,layer,border_defaults

def create_workspace(host):
    return Comic(host)

def fresh():
    return dict(W=1600,H=2000,color='#ffffff',gap=0,panels=layout(1),bubbles=[],marks=[],numbered=True,number_position=4)

BLUE=QColor('#59dbcc')
def panel(poly,src=''):
    return dict(p=poly,layers=[layer(src)] if src else [])
def layout(n):
    cols=1 if n<=2 else math.ceil(math.sqrt(n*.8))
    rows=math.ceil(n/cols)
    result=[]
    for i in range(n):
        r,c=divmod(i,cols)
        k=min(cols,n-r*cols)
        x,X,y,Y=c/k,(c+1)/k,r/rows,(r+1)/rows
        result.append(panel([[x,y],[X,y],[X,Y],[x,Y]]))
    return result

def split(poly,a,b):
    def side(p): return (p[0]-a[0])*(b[1]-a[1])-(p[1]-a[1])*(b[0]-a[0])
    halves=[[],[]]
    for p,q in zip(poly,poly[1:]+poly[:1]):
        u,v=side(p),side(q)
        for j,s in enumerate([1,-1]):
            if s*u>=-1e-10: halves[j].append(p)
        if u*v<0 and min(abs(u),abs(v))>1e-10:
            pt=[x+(y-x)*u/(u-v) for x,y in zip(p,q)]
            for h in halves:h.append(pt)
    return halves if all(valid(h) for h in halves) else []

def valid(h):
    if len(h)<3:return False
    cross=lambda p,q:p[0]*q[1]-p[1]*q[0]
    return (sum(cross(p,q) for p,q in zip(h,h[1:]+h[:1]))>.006 and
        all(cross(p,q)+cross(q,r)+cross(r,p)>1e-6 for p,q,r in zip(h,h[1:]+h[:1],h[2:]+h[:2])))

def snap_target(panels,index,start,point,W,H,k,axis=None):
    """Measure proximity in screen pixels and project in page pixels."""
    def xy(v):return QPointF(v[0]*W,v[1]*H)
    def cross(a,b):return a.x()*b.y()-a.y()*b.x()
    def distance(v):return math.hypot(v.x(),v.y())
    origin=xy(start)
    radius=7/max(k,1e-6)
    best=None
    for i,f in enumerate(panels):
        if i==index:continue
        poly=f["p"]
        for v,w in zip(poly,poly[1:]+poly[:1]):
            a,b=xy(v),xy(w)
            if v!=start and (axis is None or abs(cross(a-origin,axis))<1e-7):
                dist=distance(a-point)
                if dist<radius and (best is None or (0,dist)<best[:2]):
                    best=(0,dist,v,(a,a,a))
            if start in (v,w) or (best and best[0]==0):continue
            edge=b-a
            if axis is None:
                length2=QPointF.dotProduct(edge,edge)
                if not length2:continue
                t=QPointF.dotProduct(point-a,edge)/length2
            else:
                divisor=cross(edge,axis)
                if abs(divisor)<1e-8:continue
                t=cross(origin-a,axis)/divisor
            if not 0<t<1:continue
            hit=a+edge*t
            dist=distance(hit-point)
            if dist<radius and (best is None or dist<best[1]):
                best=(1,dist,[hit.x()/W,hit.y()/H],(a,b,hit))
    if best:return best[2],best[3]
    return None,None

def move_corner(panels,index,corner,target):
    # A cut can leave other vertices partway along a shared side.
    poly=panels[index]["p"]
    start=poly[corner]
    delta=QPointF(*target)-QPointF(*start)
    sides=[]
    for panel in panels:
        points=panel["p"]
        if start not in points:continue
        i=points.index(start)
        for step in (-1,1):
            edge=QPointF(*points[(i+step)%len(points)])-QPointF(*start)
            sides.append((edge,QPointF.dotProduct(edge,edge)))
    # A T-junction belongs to the longest side even when dragging a short one.
    sides.sort(key=lambda pair:pair[1],reverse=True)
    def move(v):
        if v==start:return target[:]
        diff=QPointF(*v)-QPointF(*start)
        for edge,length2 in sides:
            t=QPointF.dotProduct(diff,edge)/length2
            if 0<t<1 and (diff-edge*t).manhattanLength()<1e-9:
                q=QPointF(*v)+delta*(1-t)
                return [q.x(),q.y()]
        return v
    result=[[move(v) for v in f['p']] for f in panels]
    return result if all(valid(poly) for poly in result) else None

def slide_corner(panels,index,corner,offset,W,H,k,axis=None):
    """Project a drag onto one adjacent edge, leaving its direction fixed."""
    polygon=panels[index]["p"]
    start=polygon[corner]
    def point(v):return QPointF(v[0]*W,v[1]*H)
    origin=point(start)
    if axis is None:
        axes=[]
        for step in (-1,1):
            vector=point(polygon[(corner+step)%len(polygon)])-origin
            length=math.hypot(vector.x(),vector.y())
            if length:axes.append(vector/length)
        if not axes:return None,None,None
        axis=max(axes,key=lambda v:abs(QPointF.dotProduct(offset,v)))
    distance=QPointF.dotProduct(offset,axis)
    delta=axis*distance
    if abs(distance)<1e-6:return [f["p"] for f in panels],axis,None
    # Clamp along the line, never clamp coordinates independently.
    factor=1.
    for pos,d,limit in ((origin.x(),delta.x(),W),(origin.y(),delta.y(),H)):
        if d>0:factor=min(factor,(limit-pos)/d)
        if d<0:factor=min(factor,-pos/d)
    delta*=factor
    point=origin+delta
    target,guide=snap_target(panels,index,start,point,W,H,k,axis)
    if target:
        polys=move_corner(panels,index,corner,target)
        if polys:return polys,axis,guide
    target=[max(0.,min(1.,point.x()/W)),max(0.,min(1.,point.y()/H))]
    return move_corner(panels,index,corner,target),axis,None

def panel_layout(d):
    # Only geometric data and background borders. Never serialize source paths.
    panels=[]
    for f in d["panels"]:
        style=f["layers"][0] if f["layers"] else f.get("layout_border",{})
        panels.append(dict(p=f["p"],border=style.get("border",0),ink=style.get("ink","#000000")))
    return dict(version=1,W=d["W"],H=d["H"],gap=d["gap"],panels=panels)

def scaled_layout(data,d):
    check(isinstance(data,dict) and data["version"]==1)
    for k in ("W","H"):check(type(data[k]) is int and 300<=data[k]<=8000)
    check(type(data["gap"]) is int and 0<=data["gap"]<=200)
    items=data["panels"]
    check(isinstance(items,list) and items)
    ratio=min(d["W"]/data["W"],d["H"]/data["H"])
    def scaled(n):
        v=max(1,round(n*ratio)) if n else 0
        if v>200:raise ValueError(L("Spacing or border would exceed 200 px. Reduce the page size."))
        return v
    if any(f["layers"] for f in d["panels"][len(items):]):
        raise ValueError(L("This layout has fewer panels. Move the extra images first."))
    result=[]
    for i,item in enumerate(items):
        points=item["p"]
        check(isinstance(points,list) and all(isinstance(v,list) and len(v)==2 and
            all(type(n) in (float,int) and 0<=n<=1 for n in v) for v in points) and valid(points))
        border_defaults(item)
        style=dict(border=scaled(item["border"]),ink=item["ink"])
        f=panel(points)
        if i<len(d["panels"]):f["layers"]=copy.deepcopy(d["panels"][i]["layers"])
        if f["layers"]:f["layers"][0].update(style)
        else:f["layout_border"]=style
        result.append(f)
    return result,scaled(data["gap"])

def bubble(b,W,H):
    x,y=b['x']*W,b['y']*H
    w,h=b['w'],b['h']
    r=QRectF(x-w/2,y-h/2,w,h)
    t=QPointF(b['tx']*W,b['ty']*H)
    shape=QPainterPath()
    kind=b['kind']
    if kind=='Didascalia':shape.addRoundedRect(r,12,12)
    elif kind=='Urlo':
        for i in range(32):
            a=i*math.pi/16
            k=0.5 if i%2 else .39
            (shape.lineTo if i else shape.moveTo)(x+w*k*math.cos(a),y+h*k*math.sin(a))
        shape.closeSubpath()
    else:shape.addEllipse(r)
    if kind=='Pensiero':
        shape.setFillRule(Qt.WindingFill)
        for i in range(3):
            s=8+i*5
            shape.addEllipse(t+(r.center()-t)*(i*.19),s,s)
    elif kind!='Didascalia':
        a=math.atan2(t.y()-y,t.x()-x)
        d=QPointF(-math.sin(a),math.cos(a))*min(w,h)*.15
        tail=QPainterPath()
        tail.addPolygon(QPolygonF([r.center()+d,t,r.center()-d]))
        tail.closeSubpath()
        shape=shape.united(tail)
    return shape,r,t

def panel_at(d,b,fallback=0):
    pt=QPointF(b['x'],b['y'])
    for i,f in enumerate(d['panels']):
        if QPolygonF([QPointF(x,y) for x,y in f['p']]).containsPoint(pt,Qt.OddEvenFill):
            return i
    return fallback

def bubble_mask(page,d,b):
    if 'clip_panel' not in b:return None
    path=page.path(d['panels'][b['clip_panel']])
    if d['gap']:
        stroke=QPainterPathStroker()
        stroke.setWidth(d['gap'])
        stroke.setJoinStyle(Qt.MiterJoin)
        path=path.subtracted(stroke.createStroke(path))
    return path

def lettering(b,r,painter=None):
    """Use page units for both the overflow check and the vector output."""
    style=b.get("style")
    font=QFont(style["font"] if style else "Segoe UI")
    font.setPixelSize(b["size"])
    font.setBold(style["bold"] if style else True)
    margin=.23 if style and b["kind"]=="Urlo" else .15
    box=r.adjusted(margin*r.width(),(margin+.01)*r.height(),-margin*r.width(),-(margin+.01)*r.height())
    if not style:
        flags=Qt.AlignCenter|Qt.TextWordWrap
        metrics=QFontMetricsF(font)
        bounds=metrics.boundingRect(box,flags,b["text"])
        if bounds.width()>box.width():
            flags=Qt.AlignCenter|Qt.TextWrapAnywhere
            bounds=metrics.boundingRect(box,flags,b["text"])
        if painter:
            painter.setFont(font)
            painter.setClipRect(r,Qt.IntersectClip)
            painter.drawText(box,flags,b["text"])
        return bounds.height()>box.height()+.5 or bounds.width()>box.width()+.5
    doc=QTextDocument()
    doc.setDocumentMargin(0)
    doc.setDefaultFont(font)
    option=QTextOption()
    option.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    option.setAlignment({"left":Qt.AlignLeft,"center":Qt.AlignHCenter,"right":Qt.AlignRight}[style["align"]])
    doc.setDefaultTextOption(option)
    doc.setPlainText(b["text"])
    cursor=QTextCursor(doc)
    cursor.select(QTextCursor.Document)
    fmt=QTextCharFormat()
    fmt.setForeground(QColor(style["color"]))
    pad=style["outline"]
    if pad:
        pen=QPen(QColor(style["stroke"]),2*pad)
        pen.setJoinStyle(Qt.RoundJoin)
        fmt.setTextOutline(pen)
    cursor.mergeCharFormat(fmt)
    doc.setTextWidth(max(1,box.width()-2*pad))
    width,height=doc.size().width(),doc.size().height()
    if painter:
        painter.setClipRect(box,Qt.IntersectClip)
        painter.translate(r.center())
        painter.rotate(style["angle"])
        painter.translate(-width/2,-height/2)
        painter.setOpacity(style["opacity"]/100)
        doc.drawContents(painter)
    bounds=QTransform().rotate(style["angle"]).mapRect(QRectF(0,0,doc.idealWidth()+2*pad,height+2*pad))
    return bounds.height()>box.height()+.5 or bounds.width()>box.width()+.5

class Page(BasePage):
    def draw_content(self,p,D,W,H):
        for i,b in enumerate(D['bubbles']):
            shape,r,t=bubble(b,W,H)
            p.save()
            mask=bubble_mask(self,D,b)
            if mask is not None:p.setClipPath(mask,Qt.IntersectClip)
            p.setPen(QPen(Qt.black,4));p.setBrush(Qt.white);p.drawPath(shape)
            lettering(b,r,p)
            p.restore()

        if D['numbered'] and not D.get('is_cover'):
            p.save()
            size=max(12,round(min(W,H)*.026))
            font=QFont("Segoe UI")
            font.setPixelSize(size)
            font.setBold(True)
            glyph=QPainterPath()
            glyph.addText(QPointF(),font,str(self.app.active+1-int(self.app.pages[0].get('is_cover',False))))
            rect=glyph.boundingRect()
            row,col=divmod(D['number_position'],3)
            margin=size*.85
            x=(margin-rect.left(),W/2-rect.center().x(),W-margin-rect.right())[col]
            y=H-margin-rect.bottom() if row else margin-rect.top()
            p.translate(x,y)
            p.strokePath(glyph,QPen(Qt.white,max(2,size*.14),Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            p.fillPath(glyph,Qt.black)
            p.restore()

    def bubble_handles(self):
        a=self.app
        if a.bi is None or a.marks.index>=0 or a.cut.isChecked():return {}
        b=a.d['bubbles'][a.bi]
        _,rect,_=bubble(b,a.d["W"],a.d["H"])
        return grips.handles(rect,sides=True)

    def resize_bubble(self,delta):
        a=self.app
        b=a.d["bubbles"][a.bi]
        original=self.before["bubbles"][a.bi]
        for sign,axis,size,amount,dim,minimum in (
                (self.handle[0],"x","w",delta.x(),a.d["W"],50),
                (self.handle[1],"y","h",delta.y(),a.d["H"],40)):
            if not sign:continue
            value=min(6000,max(minimum,round(original[size]+sign*amount)))
            b[size]=value
            b[axis]=max(0,min(1,original[axis]+sign*(value-original[size])/(2*dim)))
            grips.show_value(a.fields[size],value)

    def guides(self,p,D,A,W,H,k):
        if A.bi is None:
            path=self.path(D['panels'][A.i]);p.drawPath(path)
            points=list(path.toFillPolygon())
        else:
            shape,r,t=bubble(D['bubbles'][A.bi],W,H)
            p.drawRect(r);points=[t] if D['bubbles'][A.bi]['kind']!='Didascalia' else []
            grips.draw(p,self.bubble_handles(),k)
        p.setBrush(BLUE);p.setPen(QPen(QColor('#12343d'),1/k))
        for pt in points:p.drawEllipse(pt,6/k,6/k)
        if self.drag in ("vertex","tilt") and self.snap_guide:
            a,b,hit=self.snap_guide
            p.setPen(QPen(QColor("#ffcc68"),2/k,Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawLine(a,b)
            p.drawEllipse(hit,10/k,10/k)
        if self.drag=='cut':
            p.setPen(QPen(QColor('#ff614e'),3/k));p.drawLine(self.start,self.end)
    def path(self,f):
        D=self.app.d
        path=QPainterPath()
        path.addPolygon(QPolygonF([QPointF(x*D['W'],y*D['H']) for x,y in f['p']]))
        path.closeSubpath()
        return path
    def mousePressEvent(self,e):
        if self.hidden or e.button()!=Qt.LeftButton:return
        W,H,k,o=self.frame()
        a=self.app;D=a.d;fs=D['panels']
        pt=self.start=self.end=(e.position()-o)/k
        self.before=copy.deepcopy(D)
        self.snap_guide=None
        if a.tilt.isChecked():
            for j,v in enumerate(fs[a.i]["p"]):
                if (pt-QPointF(v[0]*W,v[1]*H)).manhattanLength()<18/k:
                    self.drag="tilt";self.corner=j;self.tilt_axis=None
                    return
            for i,f in enumerate(fs):
                if self.path(f).contains(pt):
                    a.i=i;a.li=len(f["layers"])-1;a.sync()
                    break
            return
        if a.cut.isChecked():
            self.drag='cut';return
        key=grips.hit(self.bubble_handles(),pt,k)
        if key:
            b=D['bubbles'][a.bi]
            tip=QPointF(b['tx']*W,b['ty']*H)
            if b['kind']=='Didascalia' or (tip-pt).manhattanLength()*k>6:
                self.handle=key
                self.drag='resize_bubble'
                self.setCursor(grips.cursor(key))
                return
        if a.marks.press(pt):return
        for i in reversed(range(len(D['bubbles']))):
            shape,r,t=bubble(D['bubbles'][i],W,H)
            tip=(t-pt).manhattanLength()<18/k and D['bubbles'][i]['kind']!='Didascalia'
            mask=bubble_mask(self,D,D['bubbles'][i])
            if mask is not None and not mask.contains(pt) and not (tip and a.bi==i):continue
            if tip or shape.contains(pt):
                a.bi=i;self.drag='tip' if tip else 'bubble';a.sync();return
        if a.bi is None:
            for j,v in enumerate(fs[a.i]['p']):
                if (pt-QPointF(v[0]*W,v[1]*H)).manhattanLength()<18/k:
                    self.drag='vertex';self.corner=j;self.vertex=v[:];return
        for i,f in enumerate(fs):
            if self.path(f).contains(pt):
                if a.i!=i:a.li=len(f['layers'])-1
                a.i=i;a.bi=None
                if a.current() and not a.current()['locked']:self.drag='image'
                a.sync();return
    def mouseMoveEvent(self,e):
        if not self.drag:return self.hover_grips(e,self.bubble_handles() or self.app.marks.handles())
        if self.drag in ('mark','resize_mark'):return super().mouseMoveEvent(e)
        W,H,k,o=self.frame()
        a=self.app;D=a.d
        pt=self.end=(e.position()-o)/k
        dx,dy=(pt.x()-self.start.x())/W,(pt.y()-self.start.y())/H
        if self.drag=='resize_bubble':
            self.resize_bubble(pt-self.start)
        elif self.drag=="tilt":
            if self.tilt_axis is None and (pt-self.start).manhattanLength()*k<3:return
            polys,self.tilt_axis,self.snap_guide=slide_corner(self.before["panels"],a.i,self.corner,pt-self.start,W,H,k,self.tilt_axis)
            if polys:
                for f,h in zip(D["panels"],polys):f["p"]=h
        elif self.drag=='vertex':
            x,y=self.vertex
            panels=self.before["panels"]
            fixed_x,fixed_y=x in (0,1),y in (0,1)
            if fixed_x and fixed_y:return
            axis=QPointF(0,1) if fixed_x else QPointF(1,0) if fixed_y else None
            raw=[x if fixed_x else max(0,min(1,x+dx)),y if fixed_y else max(0,min(1,y+dy))]
            point=QPointF(raw[0]*W,raw[1]*H)
            target,self.snap_guide=snap_target(panels,a.i,self.vertex,point,W,H,k,axis)
            polys=move_corner(panels,a.i,self.corner,target) if target else None
            if not polys:
                self.snap_guide=None
                # Preserve horizontal and vertical alignment with other vertices.
                for dim,limit in enumerate((W,H)):
                    if (fixed_x,fixed_y)[dim]:continue
                    options=[0,1]+[v[dim] for f in panels for v in f["p"]]
                    near=min(options,key=lambda t:abs(t-raw[dim]))
                    if abs(near-raw[dim])*limit*k<7:raw[dim]=near
                polys=move_corner(panels,a.i,self.corner,raw)
            if polys:
                for f,h in zip(D["panels"],polys):f["p"]=h
        elif self.drag=='image':
            original=self.before['panels'][a.i]['layers'][a.li]
            a.current().update(x=original['x']+dx,y=original['y']+dy)
        elif self.drag!='cut':
            items,i=('bubbles',a.bi) if a.bi is not None else ('panels',a.i)
            key='t' if self.drag=='tip' else ''
            for axis,delta in zip('xy',[dx,dy]):
                val=self.before[items][i][key+axis]+delta
                D[items][i][key+axis]=max(0,min(1,val)) if key or items=='bubbles' else val
        self.update()
    def mouseReleaseEvent(self,e):
        if not self.drag:return
        self.mouseMoveEvent(e)
        a=self.app
        if self.drag=='cut':
            W,H,k,o=self.frame()
            f=a.d['panels'][a.i]
            h=split(f['p'],[self.start.x()/W,self.start.y()/H],[self.end.x()/W,self.end.y()/H])
            if h and (self.start-self.end).manhattanLength()*k>8:
                f['p']=h[0];a.d['panels'].insert(a.i+1,panel(h[1]))
                for b in a.d['bubbles']:
                    index=b.get('clip_panel',-1)
                    if index>a.i or (index==a.i and panel_at(a.d,b,a.i)==a.i+1):
                        b['clip_panel']=index+1
                a.i+=1;a.li=-1
            else:a.statusBar().showMessage(L('The cut must cross the selected panel.'),5000)
            a.cut.setChecked(False)
        if a.d!=self.before:a.remember(self.before)
        self.drag=None;self.snap_guide=None;self.unsetCursor();a.sync()
    def mouseDoubleClickEvent(self,e):
        if self.hidden:return
        self.drag=None
        if self.app.marks.index>=0:self.app.marks.guard(lambda:self.app.marks.edit(True));return
        if self.app.bi is None:self.app.add()
        else:self.app.text.setFocus()
class Thumbnail:
    path=Page.path
    draw_content=Page.draw_content
    def __init__(self,comic,index):
        data=comic.pages[index]
        art=copy.copy(comic.marks)
        self.app=SimpleNamespace(d=data,ui_text=L,active=index,pages=comic.pages,images=comic.images,marks=art)
        art.owner=self.app
        art.images=prepare(data['marks'],comic.cache,True)

    def pixmap(self):
        d=self.app.d
        scale=min(144/d['W'],112/d['H'])
        pix=QPixmap(max(1,round(scale*d['W'])),max(1,round(scale*d['H'])))
        pix.fill(Qt.transparent)
        p=QPainter(pix)
        try:
            p.scale(scale,scale)
            BasePage.renderPage(self,p)
        finally:p.end()
        pix.setDevicePixelRatio(2)
        return pix

class Timeline(QListWidget):
    def __init__(self,comic):
        super().__init__()
        self.comic=comic
        self.setViewMode(QListView.IconMode)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(False)
        self.setMovement(QListView.Static)
        self.origin=None
        self.moving=False
        self.scroll_timer=QTimer(self)
        self.scroll_timer.timeout.connect(self.scroll_drag)
        self.setToolTip(L('Drag a page to the desired position'))
        self.setDefaultDropAction(Qt.MoveAction)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setIconSize(QSize(72,56))
        self.setGridSize(QSize(90,84))
        self.setFixedHeight(110)
        self.setStyleSheet("QListWidget::item {border-radius:6px;padding:3px;} QListWidget::item:selected {background:#214743;border:1px solid #65dcc9;color:#99f4e3;}")
        self.currentRowChanged.connect(comic.goto)

    def mousePressEvent(self,event):
        super().mousePressEvent(event)
        pos=event.position().toPoint()
        row=self.indexAt(pos).row()
        if event.button()==Qt.LeftButton and row==self.comic.active and not self.comic.d.get('is_cover'):
            self.origin=pos

    def scroll_drag(self):
        bar=self.horizontalScrollBar()
        if self.pointer.x()<24:bar.setValue(bar.value()-18)
        elif self.pointer.x()>self.viewport().width()-24:bar.setValue(bar.value()+18)

    def mouseMoveEvent(self,event):
        if self.origin is None:return
        self.pointer=event.position().toPoint()
        if not self.moving and (self.pointer-self.origin).manhattanLength()>=QApplication.startDragDistance():
            self.moving=True
            self.viewport().setCursor(Qt.ClosedHandCursor)
            self.scroll_timer.start(45)
        if self.moving:self.viewport().update()

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.moving:
            index=self.indexAt(self.pointer)
            if index.isValid() and index.row()>=self.comic.offset():
                painter=QPainter(self.viewport())
                painter.setPen(QPen(BLUE,2))
                painter.drawRoundedRect(self.visualRect(index).adjusted(2,2,-2,-2),5,5)
                painter.end()

    def mouseReleaseEvent(self,event):
        pos=event.position().toPoint()
        moving=self.moving
        self.origin=None
        self.moving=False
        self.scroll_timer.stop()
        self.viewport().unsetCursor()
        self.viewport().update()
        super().mouseReleaseEvent(event)
        if moving and event.button()==Qt.LeftButton and self.viewport().rect().contains(pos):
            target=self.indexAt(pos).row()
            if target<0 and pos.x()>self.visualItemRect(self.item(self.count()-1)).right():target=self.count()-1
            self.comic.reorder(target)

class Comic(Composition):
    ui_text=staticmethod(L)
    title="Manga"
    basename="Tavola"
    def __init__(self,editor):
        super().__init__()
        self.editor=editor
        self.setAcceptDrops(True)
        self.d=fresh()
        self.document=None
        self.cache=Canvas()
        self.images=self.cache.images
        self.hist=[];self.future=[];self.i=0;self.li=-1;self.bi=None;self.busy=False
        host=QWidget();self.setCentralWidget(host);line=QHBoxLayout(host)
        line.setContentsMargins(10,0,10,8)
        self.page=Page(self)
        center=QVBoxLayout()
        line.addLayout(center,1)
        center.addWidget(self.page,1)
        self.pages=[self.d];self.active=0;self.previous=None
        self.thumb_timer=QTimer(self)
        self.thumb_timer.setSingleShot(True)
        self.thumb_timer.timeout.connect(self.refresh_thumbnail)
        bar=QHBoxLayout();center.addLayout(bar)
        def control(text,tip,fn):
            w=QPushButton(text)
            w.setToolTip(tip)
            w.clicked.connect(lambda:fn())
            bar.addWidget(w)
            return w
        self.first_btn=control("«",L('First page'),lambda:self.goto(0))
        self.back_btn=control("‹",L('Previous page'),lambda:self.goto(self.active-1))
        self.counter=QLabel();bar.addWidget(self.counter)
        self.next_btn=control("›",L('Next page'),lambda:self.goto(self.active+1))
        self.return_btn=control(L('Return'),L('Last visited page'),lambda:self.goto(self.previous))
        bar.addStretch()
        self.add_btn=control(L('+ Page'),L('Insert after current page'),self.add_page)
        self.add_btn.setObjectName("primary")
        self.move_left=control("←",L('Move page left'),lambda:self.reorder(self.active-1))
        self.move_right=control("→",L('Move page right'),lambda:self.reorder(self.active+1))
        self.more=control("•••",L('Page actions'),lambda:None)
        menu=QMenu(self.more);self.more.setMenu(menu)
        self.cover_add=menu.addAction(L('Add cover'),self.add_cover)
        self.cover_toggle=menu.addAction(L('Use as cover'),self.toggle_cover)
        menu.addSeparator()
        menu.addAction(L('Duplicate page'),lambda:self.add_page(True))
        self.left_action=menu.addAction(L('Move left'),lambda:self.reorder(self.active-1))
        self.right_action=menu.addAction(L('Move right'),lambda:self.reorder(self.active+1))
        self.delete_action=menu.addAction(L('Delete page'),self.delete_page)
        self.timeline=Timeline(self);center.addWidget(self.timeline)
        dock=QVBoxLayout()
        line.addLayout(dock)
        scroll=QScrollArea()
        scroll.setFixedWidth(336)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inside=QWidget()
        scroll.setWidget(inside)
        dock.addWidget(scroll,1)
        left=right=QVBoxLayout(inside)
        left.setSpacing(7)
        def btn(col,title,fn):
            w=QPushButton(title);w.clicked.connect(lambda:fn());col.addWidget(w);return w
        def label(col,title):
            w=QLabel(title);w.setStyleSheet('color:#74dfcf;font-weight:700;padding-top:10px');col.addWidget(w)
        self.fields={}
        def num(col,name,key,lo,hi):
            row=QHBoxLayout();col.addLayout(row);row.addWidget(QLabel(name))
            s=Number();s.setKeyboardTracking(False);s.setRange(lo,hi);row.addWidget(s);self.fields[key]=s
            s.valueChanged.connect(lambda val:self.setval(key,val))
        def row():
            r=QHBoxLayout();left.addLayout(r);return r
        r=row()
        self.hide_btn=btn(r,L('Hide'),self.hide_page)
        btn(r,L('Undo'),self.undo)
        btn(r,L('Redo'),self.redo)
        self.marks=Marks(self,left,True)
        label(left,L('PAGE'))
        self.numbered=QCheckBox(L('Number this page'))
        self.numbered.setToolTip(L('Numbers follow the timeline. Pages with hidden numbers still count.'))
        self.numbered.clicked.connect(self.number_page)
        left.addWidget(self.numbered)
        self.number_position=Combo()
        self.number_position.setAccessibleName(L('Page number position'))
        self.number_position.addItems([L('Top left corner'),L('Top center'),L('Top right corner'),
                                       L('Bottom left corner'),L('Bottom center'),L('Bottom right corner')])
        self.number_position.currentIndexChanged.connect(self.place_number)
        self.numbered.toggled.connect(self.number_position.setEnabled)
        left.addWidget(self.number_position)
        btn(left,L('Number all pages'),self.number_all)
        r=row()
        btn(r,L('Single page'),self.single)
        btn(r,L('Import grid'),lambda:self.add(True))
        for args in [(L('Width'),'W',300,8000),(L('Height'),'H',300,8000),(L('Gap px'),'gap',0,200)]:num(left,*args)
        self.paper_btn=btn(left,L('Page color'),self.background)
        btn(left,L('Fit page to background'),self.fit)
        self.panel_label=QLabel()
        left.addWidget(self.panel_label)
        self.cut=btn(left,L('✂   Split selection'),lambda:None);self.cut.setCheckable(True)
        self.cut.toggled.connect(lambda on:self.page.setCursor(Qt.CrossCursor if on else Qt.ArrowCursor))
        self.tilt=btn(left,L("Tilt panel sides"),lambda:None)
        self.tilt.setCheckable(True)
        self.tilt.toggled.connect(self.tilt_mode)
        self.cut.toggled.connect(lambda on:self.tilt.setChecked(False) if on else None)
        self.tilt_hint=QLabel(L("Drag a corner along one side to tilt the other. Click inside a panel to select it."))
        self.tilt_hint.setWordWrap(True)
        self.tilt_hint.hide()
        left.addWidget(self.tilt_hint)
        r=row()
        btn(r,L("Save layout"),self.save_layout)
        btn(r,L("Apply layout"),self.apply_layout)
        r=row()
        btn(r,L('Add layers'),lambda:self.add(False,True))
        btn(r,L('Replace'),self.add)
        self.layers=QListWidget()
        self.layers.setFixedHeight(100)
        self.layers.currentRowChanged.connect(self.select_layer)
        left.addWidget(self.layers)
        r=row()
        btn(r,'↑',lambda:self.arrange(1))
        btn(r,'↓',lambda:self.arrange(-1))
        btn(r,L('Delete'),lambda:self.arrange(0))
        btn(r,L('Center selection'),self.center)
        btn(left,L('Fill panel with layer'),self.fill_panel).setToolTip(
            L('Center and scale the selected layer, preserving aspect ratio and rotation. Edges are cropped.'))
        r=row()
        self.duplicate_btn=btn(left,L("Duplicate layer..."),self.duplicate_layer)
        self.spill=QCheckBox(L("Allow outside panel"))
        left.addWidget(self.spill)
        self.spill.clicked.connect(self.set_spill)
        self.eye=btn(r,L('Hide'),lambda:self.flip('visible'))
        self.lock=btn(r,L('Lock'),lambda:self.flip('locked'))
        for args in [(L('Scale %'),'z',10,500),(L('Rotation °'),'angle',-360,360),(L('Opacity %'),'opacity',0,100)]:num(left,*args)
        self.border_controls(left)
        label(right,L('DIALOGUE'))
        self.kind=Combo();self.kind.addItems([L('Dialogue'),L('Thought'),L('Shout'),L('Caption')])
        right.addWidget(self.kind)
        self.convert_btn=btn(right,L("Turn selected text into a bubble"),self.convert_text)
        self.marks.list.currentIndexChanged.connect(self.conversion_available)
        self.convert_btn.hide()
        btn(right,L('＋  Add bubble'),self.newBubble)
        self.dialogs=Combo()
        self.dialogs.setPlaceholderText(L('Select bubble'))
        self.dialogs.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.dialogs.activated.connect(self.select_dialog)
        right.addWidget(self.dialogs)
        self.clip_dialog=QCheckBox(L('Clip to panel'))
        self.clip_dialog.setToolTip(L('Only hides parts outside the panel. Turn off to show the entire bubble.'))
        self.clip_dialog.clicked.connect(self.toggle_clip)
        right.addWidget(self.clip_dialog)
        self.clip_target=Combo()
        self.clip_target.activated.connect(self.bind_dialog)
        right.addWidget(self.clip_target)
        r=row()
        self.forward=btn(r,L('Bring forward'),lambda:self.move_dialog(1))
        self.backward=btn(r,L('Send backward'),lambda:self.move_dialog(-1))
        self.text=QPlainTextEdit();self.text.setFixedHeight(88);right.addWidget(self.text)
        self.text.textChanged.connect(lambda:self.setval('text',self.text.toPlainText()))
        for args in [(L('Text px'),'size',8,300),(L('Width'),'w',50,6000),(L('Height'),'h',40,6000)]:num(right,*args)
        self.style_btn=btn(right,L("Edit bubble text style"),self.edit_lettering)
        self.overflow=QLabel(L("Text does not fit. Enlarge the bubble or reduce the text size."))
        self.overflow.setStyleSheet("color:#ffc673")
        self.overflow.setWordWrap(True)
        right.addWidget(self.overflow)
        btn(right,L('Remove bubble'),self.remove)
        right.addStretch()
        help=QLabel(L('Drag a photo to move it. Drag points to adjust cuts. Select a panel and draw a line to split it. The cut extends to the edges.'))
        help.setWordWrap(True);right.addWidget(help)
        btn(dock,L('Export page as PNG'),self.export)
        batch=QPushButton(L('Export all images'))
        dock.addWidget(batch)
        formats=QMenu(batch)
        formats.addAction(L('PNG · lossless'),lambda:self.export_images("PNG"))
        formats.addAction(L('JPEG · 95% quality'),lambda:self.export_images("JPEG"))
        batch.setMenu(formats)
        btn(dock,L('Export comic as one PDF'),self.export_pdf).setObjectName('primary')
        self.mark_clean();self.sync();self.rebuild_timeline()

    def language_changed(self):
        self.tilt.setText(L("Tilt panel sides"))
        with QSignalBlocker(self.kind):
            for i,key in enumerate(("Dialogue","Thought","Shout","Caption")):self.kind.setItemText(i,L(key))
        with QSignalBlocker(self.number_position):
            for i,key in enumerate(("Top left corner","Top center","Top right corner","Bottom left corner","Bottom center","Bottom right corner")):
                self.number_position.setItemText(i,L(key))
        self.sync()
        self.navigation()
        if self.offset():self.timeline.item(0).setText(L("Cover"))

    def mark_clean(self):
        self.clean=copy.deepcopy(self.pages[0] if len(self.pages)==1 else self.pages)
        self.saved_active=self.active

    def ok(self):
        current=self.pages[0] if len(self.pages)==1 else self.pages
        if self.clean==current and self.saved_active==self.active:return True
        choice=QMessageBox.question(self,L('Manga'),L('Save comic before continuing?'),
                QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel,QMessageBox.Cancel)
        return choice==QMessageBox.Discard or (choice==QMessageBox.Save and self.save())

    def flush(self):
        for field in [*self.fields.values(),self.thickness,*self.marks.fields.values()]:
            if field.hasFocus():field.interpretText()

    def refresh_thumbnail(self,index=None):
        if index is None:index=self.active
        item=self.timeline.item(index)
        if item is None:return
        if self.page.hidden:item.setIcon(QIcon());return
        item.setIcon(QIcon(Thumbnail(self,index).pixmap()))

    def rebuild_timeline(self):
        self.thumb_timer.stop()
        with QSignalBlocker(self.timeline):
            self.timeline.clear()
            for i in range(len(self.pages)):
                item=QListWidgetItem(L('Cover') if i<self.offset() else f"{i+1-self.offset():02}")
                item.setTextAlignment(Qt.AlignCenter)
                self.timeline.addItem(item)
                self.refresh_thumbnail(i)
        self.navigation()

    def offset(self):
        return int(self.pages[0].get('is_cover',False))

    def add_cover(self):
        if self.page.drag or self.offset():return
        self.flush();self.remember(structure=True)
        page=fresh()
        page.update(W=self.d['W'],H=self.d['H'],color=self.d['color'],is_cover=True)
        self.previous=self.active+1
        self.pages.insert(0,page)
        self.activate(0,True)

    def toggle_cover(self):
        if self.page.drag or self.active:return
        self.flush();self.remember(structure=True)
        if self.offset():self.d.pop('is_cover')
        else:self.d['is_cover']=True
        self.activate(0,True)

    def navigation(self):
        n=len(self.pages);i=self.active
        start=self.offset()
        self.counter.setText(L('Cover') if i<start else f"{i+1-start} / {n-start}")
        self.cover_add.setEnabled(not start)
        self.cover_toggle.setEnabled(i==0)
        self.cover_toggle.setText(L('Convert to page 1') if start else L('Use first page as cover'))
        self.first_btn.setEnabled(i>0);self.back_btn.setEnabled(i>0)
        self.next_btn.setEnabled(i<n-1)
        for w in (self.left_action,self.move_left):w.setEnabled(i>start)
        for w in (self.right_action,self.move_right):w.setEnabled(start<=i<n-1)
        self.delete_action.setEnabled(n>1)
        self.return_btn.setEnabled(self.previous is not None and self.previous!=i)
        with QSignalBlocker(self.timeline):
            self.timeline.setCurrentRow(i)
            self.timeline.scrollToItem(self.timeline.item(i))

    def hide_page(self):
        super().hide_page()
        self.rebuild_timeline()

    def activate(self,i,rebuild=False):
        self.active=i;self.d=self.pages[i]
        self.i=0;self.bi=None;self.li=len(self.d['panels'][0]['layers'])-1
        self.marks.index=-1
        self.tilt.setChecked(False);self.cut.setChecked(False);self.page.drag=None
        self.sync()
        if rebuild:self.rebuild_timeline()
        else:self.navigation()

    def goto(self,i):
        if i is None or i==self.active or not 0<=i<len(self.pages):return
        if self.page.drag:self.navigation();return
        self.flush();self.refresh_thumbnail()
        self.previous=self.active
        self.activate(i)

    def add_page(self,duplicate=False):
        if self.page.drag:return
        self.flush();self.remember(structure=True)
        page=copy.deepcopy(self.d) if duplicate else fresh()
        page.pop('is_cover',None)
        if not duplicate:
            for key in ('W','H','color','number_position'):page[key]=self.d[key]
        self.previous=self.active
        self.pages.insert(self.active+1,page)
        self.activate(self.active+1,True)

    def delete_page(self):
        if self.page.drag or len(self.pages)==1:return
        if QMessageBox.question(self,L('Manga'),L('Delete cover?') if self.active<self.offset() else L('Delete page {}?', self.active + 1 - self.offset()),
                QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return
        self.remember(structure=True)
        self.pages.pop(self.active);self.previous=None
        self.activate(min(self.active,len(self.pages)-1),True)

    def reorder(self,target):
        if self.page.drag or self.active<self.offset() or target==self.active or not self.offset()<=target<len(self.pages):return
        self.flush();self.remember(structure=True)
        other=self.pages[self.previous] if self.previous is not None else None
        self.pages.insert(target,self.pages.pop(self.active))
        self.previous=next((i for i,p in enumerate(self.pages) if p is other),None)
        self.activate(target,True)

    def snapshot(self,structure,d=None):
        data=self.pages if structure else (self.d if d is None else d)
        return structure,self.active,self.previous,copy.deepcopy(data)

    def remember(self,d=None,structure=False):
        self.hist.append(self.snapshot(structure,d));self.hist=self.hist[-80:]
        self.future.clear()
        self.thumb_timer.start(160)

    def history(self,src,dst):
        if not src or self.page.drag:return
        structure,i,prev,data=src.pop()
        if structure:
            dst.append(self.snapshot(True))
            self.pages=data
        else:
            dst.append((False,i,prev,self.pages[i]))
            self.pages[i]=data
        self.previous=prev
        self.activate(i,True)

    def select_layer(self,index):
        if self.busy or index<0:return
        self.li=self.layers.count()-1-index
        self.bi=None;self.sync()

    def place_number(self,index):
        if self.page.drag or index<0:
            with QSignalBlocker(self.number_position):
                self.number_position.setCurrentIndex(self.d['number_position'])
            return
        if index==self.d['number_position']:return
        self.remember()
        self.d['number_position']=index
        self.page.update()

    def number_page(self,checked):
        if self.page.drag:
            self.numbered.setChecked(self.d['numbered'])
            return
        self.remember()
        self.d['numbered']=checked
        self.page.update()

    def number_all(self):
        pages=self.pages[self.offset():]
        if self.page.drag or all(d['numbered'] for d in pages):return
        self.remember(structure=True)
        for d in pages:d['numbered']=True
        self.numbered.setChecked(self.active>=self.offset())
        self.rebuild_timeline()
        self.page.update()

    def sync(self):
        self.busy=True
        with QSignalBlocker(self.number_position):
            self.number_position.setCurrentIndex(self.d['number_position'])
        cover=bool(self.d.get('is_cover'))
        self.numbered.setEnabled(not cover)
        self.numbered.setChecked(self.d['numbered'] and not cover)
        self.number_position.setEnabled(self.numbered.isChecked())
        items=self.d['panels'][self.i]['layers']
        self.panel_label.setText(L('Panel {} of {}   ·   {} layers', self.i + 1, len(self.d['panels']), len(items)))
        self.layers.clear()
        for item in reversed(items):
            self.layers.addItem(('' if item['visible'] else L('Hidden · '))+(L('Locked · ') if item['locked'] else '')+Path(item['src']).name)
        self.layers.setCurrentRow(len(items)-1-self.li if self.current() else -1)
        l=self.current() or {}
        self.duplicate_btn.setEnabled(bool(l))
        self.spill.setEnabled(bool(l) and not l.get('locked'))
        self.spill.setChecked(l.get('overflow',False))
        self.eye.setText(L('Show') if l and not l['visible'] else L('Hide'))
        self.lock.setText(L('Unlock') if l.get('locked') else L('Lock'))
        b=self.d['bubbles'][self.bi] if self.bi is not None else {}
        for key,w in self.fields.items():
            src=self.d if key in self.d else l if key in ('z','angle','opacity') else b
            w.setEnabled(key in src and not src.get('locked'))
            if key in src:w.setValue(src[key])
        self.dialogs.clear()
        for i in reversed(range(len(self.d['bubbles']))):
            self.dialogs.addItem(self.dialog_title(i),i)
        self.dialogs.setCurrentIndex(self.dialogs.findData(self.bi) if b else -1)
        self.style_btn.setEnabled(bool(b))
        self.clip_dialog.setEnabled(bool(b))
        self.clip_dialog.setChecked('clip_panel' in b)
        self.clip_target.clear()
        if 'clip_panel' in b:
            self.clip_target.addItems([L('Panel {}', j + 1) for j in range(len(self.d['panels']))])
            self.clip_target.setCurrentIndex(b['clip_panel'])
        self.clip_target.setVisible('clip_panel' in b)
        self.forward.setEnabled(bool(b) and self.bi<len(self.d['bubbles'])-1)
        self.backward.setEnabled(bool(b) and self.bi>0)
        self.text.setEnabled(bool(b))
        # Refreshing labels must not reset selection or local undo history.
        if getattr(self,"_edited_bubble",None) is not b or self.text.toPlainText()!=b.get("text",""):
            self.text.setPlainText(b.get("text",""))
            self._edited_bubble=b
        self.marks.sync()
        self.conversion_available()
        self.check_text()
        self.sync_colors()
        self.busy=False;self.page.update()

    def setval(self,k,v):
        if self.busy:return
        src=self.d if k in self.d else self.current() if k in ('z','angle','opacity') else self.d['bubbles'][self.bi]
        if src and not src.get('locked') and src[k]!=v:
            self.remember();src[k]=v;self.page.update()
            if k in ('text','w','h','size'):self.check_text()
            if k=='text':self.dialogs.setItemText(self.dialogs.currentIndex(),self.dialog_title(self.bi))

    def flip(self,key):
        l=self.current()
        if l:
            self.remember();l[key]=not l[key];self.sync()

    def set_spill(self,on):
        item=self.current()
        if item and not item['locked'] and on!=item.get('overflow',False):
            self.remember()
            item['overflow']=on
            self.sync()

    def duplicate_layer(self):
        item=self.current()
        if not item:return
        labels=[L("Panel {}",i+1) for i in range(len(self.d['panels']))]
        choice,ok=QInputDialog.getItem(self,L("Duplicate layer..."),L("Destination panel"),labels,self.i,False)
        if not ok:return
        target=labels.index(choice)
        layers=self.d['panels'][target]['layers']
        self.remember()
        index=self.li+1 if target==self.i else len(layers)
        layers.insert(index,copy.deepcopy(item))
        self.i,self.li,self.bi=target,index,None
        self.sync()

    def arrange(self,direction):
        items=self.d['panels'][self.i]['layers']
        if not self.current() or self.current()['locked']:return
        j=self.li+direction
        if not 0<=j<len(items):return
        self.remember()
        item=items.pop(self.li)
        if direction:items.insert(j,item)
        self.li=min(j,len(items)-1);self.sync()

    def tilt_mode(self,on):
        self.tilt_hint.setVisible(on)
        if on:
            self.cut.setChecked(False)
            self.bi=None
            self.marks.index=-1
            self.sync()

    def save_layout(self):
        if self.page.drag:return False
        self.flush()
        name=QFileDialog.getSaveFileName(self,L("Save layout"),"Manga.avelayout","Manga (*.avelayout)")[0]
        if not name:return False
        if not name.lower().endswith(".avelayout"):name+=".avelayout"
        raw=json.dumps(panel_layout(self.d),allow_nan=False).encode()
        out=QSaveFile(name)
        if len(raw)>LIMIT or not out.open(QIODevice.WriteOnly) or out.write(raw)!=len(raw) or not out.commit():
            QMessageBox.warning(self,L("Save layout"),L("Could not save layout."))
            return False
        return True

    def apply_layout(self):
        if self.page.drag:return False
        self.flush()
        name=QFileDialog.getOpenFileName(self,L("Apply layout"),"","Manga (*.avelayout)")[0]
        if not name:return False
        try:
            path=Path(name)
            check(path.stat().st_size<=LIMIT)
            data=json.loads(path.read_bytes())
            panels,gap=scaled_layout(data,self.d)
        except (ValueError,TypeError,KeyError,IndexError,AttributeError,OSError,RecursionError) as err:
            QMessageBox.warning(self,L("Apply layout"),str(err) if type(err) is ValueError else L("Invalid layout."))
            return False
        if panels==self.d["panels"] and gap==self.d["gap"]:return True
        self.remember()
        self.d.update(panels=panels,gap=gap)
        for b in self.d["bubbles"]:
            if "clip_panel" in b and b["clip_panel"]>=len(panels):b["clip_panel"]=panel_at(self.d,b)
        self.i=0;self.li=len(panels[0]["layers"])-1
        self.bi=None;self.marks.index=-1
        self.tilt.setChecked(False);self.cut.setChecked(False)
        self.sync()
        return True

    def single(self):
        if len(self.d['panels'])==1:return
        self.remember()
        items=[l for f in self.d['panels'] for l in f['layers']]
        for b in self.d['bubbles']:
            if 'clip_panel' in b:b['clip_panel']=0
        self.d.update(panels=[dict(p=layout(1)[0]['p'],layers=items)],gap=0)
        self.i=0;self.li=len(items)-1;self.bi=None;self.sync()

    def fit(self):
        items=self.d['panels'][0]['layers']
        if len(self.d['panels'])!=1 or not items or items[0]['locked']:
            self.statusBar().showMessage(L('An undivided page with an unlocked background is required.'),4000);return
        im=self.images[items[0]['src']]
        k=max(1,300/min(im.width(),im.height()))
        k=min(k,8000/max(im.width(),im.height()))
        if min(im.width(),im.height())*k<299.5:return
        self.remember()
        self.d.update(W=round(im.width()*k),H=round(im.height()*k),gap=0)
        items[0].update(x=0,y=0,z=100,angle=0)
        self.sync()

    def toggle_clip(self,enabled):
        if self.bi is None:return
        b=self.d['bubbles'][self.bi]
        if enabled:self.bind_dialog(panel_at(self.d,b,self.i))
        elif 'clip_panel' in b:
            self.remember()
            del b['clip_panel']
            self.sync()

    def bind_dialog(self,index):
        if self.bi is None or not 0<=index<len(self.d['panels']):return
        b=self.d['bubbles'][self.bi]
        if b.get('clip_panel')==index:return
        self.remember()
        b['clip_panel']=index
        self.sync()

    def dialog_title(self,i):
        b=self.d['bubbles'][i]
        kind={'Dialogo':'Dialogue','Pensiero':'Thought','Urlo':'Shout','Didascalia':'Caption'}[b['kind']]
        return f"{i+1} · {b['text'][:36].replace(chr(10),' ') or L(kind)}"

    def select_dialog(self,row):
        if row<0:return
        self.tilt.setChecked(False)
        self.bi=self.dialogs.itemData(row)
        self.marks.index=-1
        self.sync()

    def move_dialog(self,step):
        if self.bi is None or self.page.drag:return
        items=self.d['bubbles']
        target=self.bi+step
        if not 0<=target<len(items):return
        self.remember()
        items.insert(target,items.pop(self.bi))
        self.bi=target
        self.sync()

    def fill_panel(self):
        item=self.current()
        if not item or item['locked'] or self.page.drag:return
        panel=self.d['panels'][self.i]
        box=self.page.path(panel).boundingRect()
        im=self.images[item['src']]
        w,h=self.d['W'],self.d['H']
        # Project the polygon into the rotated image axes before fitting.
        rotation=QTransform().rotate(-item['angle'])
        corners=QPolygonF([QPointF(x*w,y*h) for x,y in panel['p']])
        bounds=rotation.map(corners).boundingRect()
        delta=QTransform().rotate(item['angle']).map(bounds.center())-box.center()
        scale=max(bounds.width()/im.width(),bounds.height()/im.height())
        base=max(box.width()/im.width(),box.height()/im.height())
        zoom=math.ceil(100*scale/base-1e-8)
        if not 10<=zoom<=500:
            self.statusBar().showMessage(L('Scale out of range. Reduce the layer rotation.'),4000)
            return
        self.remember()
        item.update(cover=True,x=delta.x()/w,y=delta.y()/h,z=zoom)
        self.sync()

    def conversion_available(self):
        i=self.marks.index
        self.convert_btn.setVisible(0<=i<len(self.marks.items) and self.marks.items[i]["kind"]=="text")

    def check_text(self):
        b=self.d["bubbles"][self.bi] if self.bi is not None else None
        self.overflow.setVisible(bool(b and b["text"] and lettering(b,QRectF(0,0,b["w"],b["h"]))))

    def edit_lettering(self):
        if self.bi is None or self.page.drag:return
        b=self.d["bubbles"][self.bi]
        style=dict(DEFAULT,color="#000000",outline=0,align="center")
        style.update(b.get("style",{}))
        opacity=style.pop("opacity",100)
        angle=style.pop("angle",0)
        style.update(text=b["text"],size=b["size"])
        dlg=TextDialog(self,Layer(encode(style),role="text",opacity=opacity,angle=angle))
        dlg.spins["size"].setMaximum(300)
        dlg.sliders["size"].setMaximum(300)
        accepted=dlg.exec()
        self.editor.reload_presets()
        if accepted:
            style,opacity,angle=dlg.values()
            text=style.pop("text")
            size=style.pop("size")
            style.update(opacity=opacity,angle=angle)
            self.remember()
            b.update(style=style,text=text,size=size)
            self.sync()
        dlg.deleteLater()

    def convert_text(self):
        self.tilt.setChecked(False)
        i=self.marks.index
        if self.page.drag or not 0<=i<len(self.marks.items):return
        mark=self.marks.items[i]
        if mark["kind"]!="text":return
        style=decode(mark["path"])
        factor=mark["scale"]/100
        x,y=mark["x"],mark["y"]
        W,H=self.d["W"],self.d["H"]
        kind=("Dialogo","Pensiero","Urlo","Didascalia")[self.kind.currentIndex()]
        size=max(8,min(300,round(style["size"]*factor)))
        retained={k:style[k] for k in ("font","bold","color","stroke","align")}
        retained.update(outline=min(50,style["outline"]*factor),opacity=mark["opacity"],angle=mark["angle"])
        w=max(100,min(round(W*.8),6000,round(self.marks.images[i].width()*factor*1.6)+30))
        b=dict(x=x,y=y,w=w,h=max(60,min(6000,round(w*.5))),kind=kind,
               tx=x+(.16 if x<=.5 else -.16),ty=y+(.16 if y<=.5 else -.16),
               size=size,text=style["text"],style=retained)
        limit=min(6000,round(H*.9))
        while b["h"]<limit and lettering(b,QRectF(0,0,w,b["h"])):
            b["h"]=min(limit,round(b["h"]*1.4))
        # Aim toward available page space even for a wide, tall bubble.
        reach=max(.16,b["h"]/(2*H)+.06)
        b["ty"]=min(.99,y+reach) if y<=.5 else max(.01,y-reach)
        self.remember()
        self.marks.items.pop(i)
        self.marks.index=-1
        self.d["bubbles"].append(b)
        self.bi=len(self.d["bubbles"])-1
        self.sync()
        self.text.setFocus()

    def newBubble(self):
        self.tilt.setChecked(False)
        self.marks.index=-1
        self.remember();D=self.d
        r=self.page.path(D['panels'][self.i]).boundingRect().center()
        x,y=r.x()/D['W'],r.y()/D['H']
        D['bubbles'].append(dict(x=x,y=y,w=int(D['W']*.42),h=int(D['W']*.21),tx=min(.97,x+.16),ty=min(.97,y+.14),kind=('Dialogo','Pensiero','Urlo','Didascalia')[self.kind.currentIndex()],size=max(12,D['W']//40),text=L('Hello!')))
        self.bi=len(D['bubbles'])-1;self.sync();self.text.setFocus();self.text.selectAll()
    def remove(self):
        if self.bi is not None:self.remember();self.d['bubbles'].pop(self.bi);self.bi=None;self.sync()
    def add(self,grid=False,append=False):
        fn=QFileDialog.getOpenFileNames if grid or append else QFileDialog.getOpenFileName
        files=fn(self,L('Choose images'),'',L('Images (*.png *.jpg *.jpeg *.webp *.bmp)'))[0]
        if files:self.insert(files if isinstance(files,list) else [files],grid,append)

    def insert(self,files,grid=False,append=True):
        if not files:return
        if grid and len(files)>100:
            QMessageBox.warning(self,L('Grid'),L('Select up to 100 images.'));return
        if not grid and not append and self.current() and self.current()['locked']:return
        try:
            for path in files:self.cache.load(path)
        except (ValueError,OSError,MemoryError) as err:
            QMessageBox.warning(self,L('Image'),str(err));return
        self.remember();self.bi=None
        if grid:
            if len(self.d['panels'])==1 and not self.d['panels'][0]['layers'] and len(files)>1:self.d['gap']=20
            self.d['panels']=layout(len(files));self.i=self.li=0
            for b in self.d['bubbles']:
                if 'clip_panel' in b:b['clip_panel']=panel_at(self.d,b)
            for f,path in zip(self.d['panels'],files):f['layers']=[layer(path)]
        else:
            items=self.d['panels'][self.i]['layers']
            if not append and self.current():items[self.li]['src']=files[0]
            else:
                for path in files:
                    item=layer(path,not items)
                    if not items:item.update(self.d["panels"][self.i].pop("layout_border",{}))
                    items.append(item)
                self.li=len(items)-1
        self.sync()

    def dropEvent(self,e):
        W,H,k,o=self.page.frame()
        pt=(e.position()-QPointF(self.page.mapTo(self,QPoint()))-o)/k
        for i,f in enumerate(self.d['panels']):
            if self.page.path(f).contains(pt):
                self.i=i;self.li=len(f['layers'])-1;self.sync();break
        self.insert([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
        e.setDropAction(Qt.CopyAction);e.accept()

    def render_image(self,index):
        view=Thumbnail(self,index)
        view.app.marks.check_copyright()
        data=self.pages[index]
        image=QImage(data['W'],data['H'],QImage.Format_RGB32)
        if image.isNull():raise MemoryError(L('Not enough memory.'))
        art=QPainter(image)
        try:BasePage.renderPage(view,art)
        finally:art.end()
        return image

    def export_images(self,fmt):
        if self.page.drag:return False
        self.flush()
        try:
            folder=locations(self.editor.settings)['Immagini']
            folder.mkdir(parents=True,exist_ok=True)
            selected=QFileDialog.getExistingDirectory(self,L('Choose folder for {} series', fmt),str(folder))
            if not selected:return False
            progress=QProgressDialog(L('Preparing images'),L('Cancel'),0,len(self.pages),self)
            progress.setWindowModality(Qt.ApplicationModal)
            progress.setMinimumDuration(0)
            progress.setAutoClose(False)
            progress.setAutoReset(False)
            try:result=self.write_images(Path(selected),fmt,progress)
            finally:
                progress.close()
                progress.deleteLater()
            if not result:return False
            self.editor.gallery_dirty=True
            self.statusBar().showMessage(L('{} images saved to {}', len(self.pages), result),10000)
            return True
        except Exception as err:
            QMessageBox.warning(self,L('Export images'),str(err) or L('Not enough memory.'))
            return False

    def write_images(self,folder,fmt,progress):
        ext,quality={"PNG":(".png",-1),"JPEG":(".jpg",95)}[fmt]
        base=Path(self.document).stem if self.document else "Fumetto"
        series=f"{base}_{fmt}"
        count=len(self.pages)
        digits=max(3,len(str(count-self.offset())))
        staging=QTemporaryDir(str(folder/".ave-XXXXXX"))
        if not staging.isValid():raise OSError(staging.errorString())
        try:
            for i,data in enumerate(self.pages):
                number=i+1-self.offset()
                label=f"{number:0{digits}d}"+("_Copertina" if not number else "")
                progress.setLabelText(f"{label}  ·  {i+1} / {count}")
                progress.setValue(i)
                if progress.wasCanceled():return None
                try:
                    image=self.render_image(i)
                    marks=copy.copy(self.marks)
                    marks.owner=SimpleNamespace(d=data)
                    name=Path(marks.filename(f"{base}_{label}")).with_suffix(ext)
                    if name.name!=str(name):raise ValueError(L('Invalid signature name.'))
                    writer=QImageWriter(staging.filePath(str(name)),fmt.encode("ascii"))
                    try:
                        writer.setQuality(quality)
                        if not writer.write(image):raise OSError(writer.errorString())
                    finally:del writer,image
                except Exception as err:
                    raise ValueError(L('Page {} · {}', label, err or L('Write failed.'))) from err
            progress.setValue(count)
            if progress.wasCanceled():return None
            target=folder/series
            suffix=2
            while target.exists():
                target=folder/f"{series} ({suffix})"
                suffix+=1
            if not QDir().rename(staging.path(),str(target)):
                raise OSError(L('Could not create folder ')+str(target))
            staging.setAutoRemove(False)
            return target
        finally:
            if staging.autoRemove():staging.remove()

    def export_pdf(self):
        if self.page.drag:return False
        self.flush()
        try:
            folder=locations(self.editor.settings)['Immagini']
            folder.mkdir(parents=True,exist_ok=True)
            base=Path(self.document).stem if self.document else "Fumetto"
            filename=Path(self.marks.filename(base)).with_suffix(".pdf")
            name=QFileDialog.getSaveFileName(self,L('Export complete comic'),str(folder/filename),"PDF (*.pdf)")[0]
            if not name:return False
            if Path(name).suffix.lower()!=".pdf":
                name+=".pdf"
                if Path(name).exists() and QMessageBox.question(self,"PDF",L('Replace existing PDF?'),
                        QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:return False
            progress=QProgressDialog(L('Preparing PDF'),L('Cancel'),0,len(self.pages),self)
            progress.setWindowModality(Qt.ApplicationModal)
            progress.setMinimumDuration(0)
            progress.setAutoClose(False)
            progress.setAutoReset(False)
            try:
                if not self.write_pdf(name,progress):return False
            finally:
                progress.close()
                progress.deleteLater()
            self.statusBar().showMessage(L('PDF saved · ')+Path(name).name,6000)
            return True
        except Exception as err:
            QMessageBox.warning(self,L('Export PDF'),str(err) or L('Not enough memory.'))
            return False

    def write_pdf(self,name,progress):
        out=QSaveFile(str(name))
        if not out.open(QIODevice.WriteOnly):raise OSError(out.errorString())
        writer=QPdfWriter(out)
        writer.setResolution(144)
        writer.setCreator("AI Visual Editor")
        painter=QPainter()
        try:
            try:
                for i,data in enumerate(self.pages):
                    label=L('Cover') if i<self.offset() else L('Page {}', i + 1 - self.offset())
                    progress.setLabelText(f"{label}  ·  {i+1} / {len(self.pages)}")
                    progress.setValue(i)
                    if progress.wasCanceled():return False
                    image=self.render_image(i)
                    w,h=image.width(),image.height()
                    size=QPageSize(QSizeF(w/2,h/2),QPageSize.Point,"Tavola",QPageSize.ExactMatch)
                    layout=QPageLayout(size,QPageLayout.Portrait,QMarginsF(),QPageLayout.Point)
                    layout.setMode(QPageLayout.FullPageMode)
                    if not writer.setPageLayout(layout):raise ValueError(L('Unsupported page format.'))
                    if not (writer.newPage() if i else painter.begin(writer)):
                        raise OSError(L('Could not create PDF page.'))
                    painter.setRenderHint(QPainter.LosslessImageRendering)
                    painter.drawImage(QRectF(0,0,writer.width(),writer.height()),image)
                    del image
                    if out.error()!=QFileDevice.NoError:raise OSError(out.errorString())
                if not painter.end():raise OSError(L('Incomplete PDF.'))
                progress.setValue(len(self.pages))
                if progress.wasCanceled():return False
            except Exception as err:
                raise ValueError(f"{label} · {err or L('Export failed.')}") from err
            finally:
                if painter.isActive():painter.end()
                del writer
            if not out.commit():raise OSError(out.errorString())
            return True
        finally:
            if out.isOpen():out.cancelWriting()

    def save(self,another=False):
        if self.page.drag:return False
        self.flush()
        name=self.document
        if not name or another or (len(self.pages)>1 and Path(name).suffix.lower()!='.avecomic'):
            suggested=str(Path(name).with_suffix('.avecomic')) if name else 'Fumetto.avecomic'
            name=QFileDialog.getSaveFileName(self,L('Save comic'),suggested,L('Comic (*.avecomic)'))[0]
        if not name:return False
        if len(self.pages)>1 and Path(name).suffix.lower()!='.avecomic':
            QMessageBox.warning(self,L('Manga'),L('Use .avecomic for multiple pages.'));return False
        pages=copy.deepcopy(self.pages)
        for data in pages:
            write_marks(data)
            for f in data['panels']:
                for l in f['layers']:l['src']=encode_path(l['src'])
        if Path(name).suffix.lower()=='.avecollage':
            doc=dict(version=1,page=pages[0])
        else:doc=dict(format='ave.comic',version=1,active=self.active,pages=pages)
        raw=json.dumps(doc,ensure_ascii=False,allow_nan=False).encode()
        if len(raw)>LIMIT:
            QMessageBox.warning(self,L('Manga'),L('Project exceeds the 16 MiB limit.'));return False
        out=QSaveFile(str(name))
        out.setDirectWriteFallback(False)
        if not out.open(QIODevice.WriteOnly) or out.write(raw)!=len(raw) or not out.commit():
            QMessageBox.warning(self,L('Save'),L('Write failed'));return False
        self.document=name;self.mark_clean()
        self.statusBar().showMessage(L('Saved {} pages · {}', len(pages), Path(name).name),4000)
        return True

    def reset(self,d,cache,name=None,active=0):
        self.cache=cache;self.images=cache.images;self.document=name
        self.pages=d if isinstance(d,list) else [d]
        self.hist=[];self.future=[];self.previous=None
        self.activate(active,True);self.mark_clean()

    def new(self):
        if self.ok():self.reset(fresh(),Canvas())

    def openProject(self,name=None):
        name=name or QFileDialog.getOpenFileName(self,L('Open comic'),'','Manga (*.avecomic *.avecollage)')[0]
        if not name:return
        try:
            pages,active,cache=read_book(name)
            if self.ok():self.reset(pages,cache,name,active)
        except Exception as err:QMessageBox.warning(self,L('Cannot read Manga project'),str(err))

LIMIT=16*1024*1024

def check(v):
    if not v:raise ValueError(L('Invalid Manga project.'))

def read_book(name):
    with open(name,'rb') as stream:raw=stream.read(LIMIT+1)
    check(len(raw)<=LIMIT)
    doc=json.loads(raw)
    check(type(doc['version'])==int and doc['version']==1)
    if 'page' in doc and 'pages' not in doc:pages,active=[doc['page']],0
    else:
        check(doc.get('format')=='ave.comic')
        pages,active=doc['pages'],doc['active']
    check(isinstance(pages,list) and type(active)==int and 0<=active<len(pages))
    cache=Canvas()
    for index,data in enumerate(pages):
        validate_page(data,cache)
        check(index==0 or not data.get('is_cover'))
    return pages,active,cache

def read_page(name):
    pages,active,cache=read_book(name)
    return pages[active],cache

def validate_page(d,cache):
    def number(v,lo,hi,integer=False):
        check(type(v) in ((int,) if integer else (int,float)) and lo<=v<=hi)
    d.setdefault('color','#ffffff')
    check(isinstance(d['color'],str) and QColor(d['color']).isValid())
    d.setdefault('marks',[])
    d.setdefault('numbered',False)
    check(type(d['numbered']) is bool)
    number(d.setdefault('number_position',4),0,5,True)
    check(type(d.get('is_cover',False)) is bool)
    check(set(d)-{'is_cover'}=={'number_position','numbered','W','H','gap','panels','bubbles','color','marks'})
    for k in ('W','H'):number(d[k],300,8000,True)
    number(d['gap'],0,200,True)
    check(isinstance(d['panels'],list) and d['panels'] and isinstance(d['bubbles'],list))
    for f in d['panels']:
        check(isinstance(f['layers'],list) and isinstance(f['p'],list))
        for x,y in f['p']:number(x,0,1);number(y,0,1)
        check(valid(f['p']))
        if "layout_border" in f:
            style=f["layout_border"]
            check(isinstance(style,dict) and set(style)=={"border","ink"})
            border_defaults(style.copy())
        for l in f['layers']:
            border_defaults(l)
            l['src']=decode_path(l['src'])
            check(isinstance(l['src'],str) and type(l['locked'])==type(l['visible'])==bool)
            for k in ('x','y'):number(l[k],-10000,10000)
            number(l['angle'],-360,360,True);number(l['opacity'],0,100,True);number(l['z'],10,500,True)
            check(type(l.get('overflow',False)) is bool)
            check(type(l['cover'])==bool)
            cache.load(l['src'])
    for b in d['bubbles']:
        if "style" in b:
            style=b["style"]
            check(isinstance(style,dict) and isinstance(style["font"],str) and type(style["bold"]) is bool)
            check(style["align"] in ("left","center","right"))
            check(all(isinstance(style[k],str) and QColor.isValidColorName(style[k]) for k in ("color","stroke")))
            number(style["outline"],0,50)
            number(style["angle"],-360,360,True)
            number(style["opacity"],0,100,True)
        if 'clip_panel' in b:number(b['clip_panel'],0,len(d['panels'])-1,True)
        check(isinstance(b['text'],str) and b['kind'] in ('Pensiero','Dialogo','Urlo','Didascalia'))
        for k in ('x','y','tx','ty'):number(b[k],0,1)
        number(b['w'],50,6000,True);number(b['h'],40,6000,True);number(b['size'],8,300,True)
    read_marks(d,cache,True)
    return d,cache
