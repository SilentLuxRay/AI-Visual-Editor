import maniglie as grips
from lingue import L
import sys, json, math, copy
from pathlib import Path
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWidgets import *

from percorsi import ROOT,encode_path,decode_path
from cartelle import locations
from interfaccia import Number,Combo,MirrorControls
from livelli import Canvas
from elementi_pagina import Marks,write_marks,read_marks

def layer(src,cover=True):
    return dict(src=src,flip_x=False,flip_y=False,border=0,ink='#000000',cover=cover,x=0,y=0,z=100,angle=0,opacity=100,visible=True,locked=False)

def border_defaults(item):
    for key in ('flip_x','flip_y'):
        if type(item.setdefault(key,False))!=bool:raise ValueError(L('Invalid mirroring setting.'))
    item.setdefault('border',0)
    item.setdefault('ink','#000000')
    if (type(item['border'])!=int or not 0<=item['border']<=200 or
            not isinstance(item['ink'],str) or not QColor(item['ink']).isValid()):
        raise ValueError(L('Invalid image border.'))

BLUE=QColor('#59dbcc')
class Page(QWidget):
    def __init__(self,app):
        super().__init__()
        self.app=app
        self.setMinimumSize(360,360)
        self.drag=None
        self.hidden=False
        self.setMouseTracking(True)
    def frame(self):
        D=self.app.d
        W,H=D['W'],D['H']
        k=min((self.width()-52)/W,(self.height()-52)/H)
        return W,H,k,QPointF((self.width()-W*k)/2,(self.height()-H*k)/2)
    def paintEvent(self,e):
        if self.hidden:return
        W,H,k,o=self.frame()
        p=QPainter(self)
        try:
            p.translate(o); p.scale(k,k)
            self.renderPage(p,k)
        finally:p.end()
    def renderPage(self,p,k=None):
        A=self.app; D=A.d
        W,H=D['W'],D['H']
        rect=QRectF(0,0,W,H)
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        p.fillRect(rect,QColor(D.get('color','#ffffff')))
        p.save();p.setClipRect(rect)
        stroke=QPainterPathStroker()
        stroke.setWidth(D['gap']);stroke.setJoinStyle(Qt.MiterJoin)
        def paint_layer(item,box,path,trim=True):
            im=A.images[item['src']]
            fit=max if item['cover'] else min
            scale=fit(box.width()/im.width(),box.height()/im.height())*item['z']/100
            p.save()
            center=box.center()+QPointF(item['x']*W,item['y']*H)
            p.translate(center)
            p.rotate(item['angle'])
            p.scale(-scale if item['flip_x'] else scale,-scale if item['flip_y'] else scale)
            p.setOpacity(item['opacity']/100)
            p.drawImage(QPointF(-im.width()/2,-im.height()/2),im)
            p.restore()
            if item['border']:
                # Draw inside the visible image after rotation, clipping and gutters.
                transform=QTransform()
                transform.translate(center.x(),center.y())
                transform.rotate(item['angle'])
                transform.scale(scale,scale)
                bounds=QPainterPath()
                bounds.addRect(QRectF(-im.width()/2,-im.height()/2,im.width(),im.height()))
                visible=path.intersected(transform.map(bounds))
                if trim and D['gap'] and 'cols' not in D:
                    visible=visible.subtracted(stroke.createStroke(path))
                p.save()
                p.setClipPath(visible,Qt.IntersectClip)
                p.setOpacity(item['opacity']/100)
                pen=QPen(QColor(item['ink']),2*item['border'])
                pen.setJoinStyle(Qt.MiterJoin)
                p.strokePath(visible,pen)
                p.restore()

        foreground=[]
        for i,f in enumerate(D['panels']):
            path=self.path(f)
            box=path.boundingRect()
            p.save();p.setClipPath(path)
            for j,item in enumerate(f['layers']):
                if not item['visible']:continue
                if 'cols' not in D and item.get('overflow'):
                    foreground.append((box,path,f['layers'][j:]))
                    break
                paint_layer(item,box,path)
            if not f['layers'] and k:
                paper=QColor(D['color'])
                p.setPen(QColor('#566780' if paper.lightness()>145 else '#ffffff'));p.setFont(QFont('Segoe UI',max(10,int(11/k))))
                p.drawText(box,Qt.AlignCenter,A.ui_text('{}   +   Image', format(i + 1,'02')))
            p.restore()
        if D['gap'] and 'cols' not in D:
            # Merge shared strokes before antialiasing. Reuse while only artwork changes.
            key=(W,H,D['gap'],tuple(tuple(map(tuple,f['p'])) for f in D['panels']))
            if getattr(self,'_gutter_key',None)!=key:
                gutters=QPainterPath()
                gutters.setFillRule(Qt.WindingFill)
                for f in D['panels']:gutters.addPath(stroke.createStroke(self.path(f)))
                self._gutters=gutters.simplified()
                self._gutter_key=key
            p.fillPath(self._gutters,QColor(D['color']))
        # Paint each foreground stack once, above adjacent backgrounds and gutters.
        if foreground:
            sheet=QPainterPath()
            sheet.addRect(rect)
            for box,path,items in foreground:
                inside=path.subtracted(stroke.createStroke(path)) if D['gap'] else path
                for item in items:
                    if not item['visible']:continue
                    clip=sheet if item.get('overflow') else inside
                    p.save()
                    p.setClipPath(clip,Qt.IntersectClip)
                    paint_layer(item,box,clip,False)
                    p.restore()
        self.draw_content(p,D,W,H)
        A.marks.draw(p,k)
        p.restore()
        if not k:return
        if A.marks.index>=0:
            grips.draw(p,A.marks.handles(),k)
            return
        p.setBrush(Qt.NoBrush);p.setPen(QPen(BLUE,2/k,Qt.DashLine))
        self.guides(p,D,A,W,H,k)

    def draw_content(self,p,D,W,H):pass

    def guides(self,p,D,A,W,H,k):
        p.drawPath(self.path(D['panels'][A.i]))

    def hover_grips(self,e,points):
        _,_,k,o=self.frame()
        key=grips.hit(points,(e.position()-o)/k,k)
        if key and not self.hidden:self.setCursor(grips.cursor(key))
        else:self.unsetCursor()

    def mouseMoveEvent(self,e):
        if not self.drag:return self.hover_grips(e,self.app.marks.handles())
        W,H,k,o=self.frame()
        a=self.app;D=a.d
        pt=self.end=(e.position()-o)/k
        dx,dy=(pt.x()-self.start.x())/W,(pt.y()-self.start.y())/H
        if self.drag=='resize_mark':
            a.marks.resize_drag(pt-self.start)
        elif self.drag=='mark':
            i=a.marks.index
            if 0<=i<len(D['marks']):
                for key,delta in [('x',dx),('y',dy)]:
                    D['marks'][i][key]=max(0,min(1,self.before['marks'][i][key]+delta))
        elif self.drag=='image':
            original=self.before['panels'][a.i]['layers'][a.li]
            a.current().update(x=original['x']+dx,y=original['y']+dy)
        self.update()
    def mouseReleaseEvent(self,e):
        if not self.drag:return
        self.mouseMoveEvent(e)
        a=self.app
        if a.d!=self.before:a.remember(self.before)
        self.drag=None;self.unsetCursor();a.sync()

class Composition(QMainWindow):
    ui_text=staticmethod(L)
    title="Collage"
    basename="Collage"
    def mirror_image(self,key,value):
        item=self.current()
        if item and not item['locked'] and self.bi is None and item[key]!=value:
            self.remember()
            item[key]=value
        self.sync()

    def border_controls(self,box):
        self.mirror=MirrorControls(box,self.mirror_image,self.ui_text)
        row=QHBoxLayout();box.addLayout(row)
        row.addWidget(QLabel(self.ui_text('Border px')))
        self.thickness=Number()
        self.thickness.setRange(0,200)
        self.thickness.setSpecialValueText(self.ui_text('No border'))
        self.thickness.setKeyboardTracking(False)
        self.thickness.valueChanged.connect(lambda n:self.set_border("border",n))
        row.addWidget(self.thickness,1)
        self.ink_btn=QPushButton(self.ui_text('Border color'))
        self.ink_btn.clicked.connect(self.pick_ink)
        row.addWidget(self.ink_btn)
        self.all_btn=QPushButton(self.ui_text('Apply border to all'))
        self.all_btn.clicked.connect(self.copy_border)
        self.all_btn.setToolTip(self.ui_text('Copy color and thickness to all unlocked images.'))
        box.addWidget(self.all_btn)

    def sync_colors(self):
        def swatch(button,value):
            pix=QPixmap(18,18);pix.fill(QColor(value))
            button.setIcon(QIcon(pix));button.setToolTip(value)
        swatch(self.paper_btn,self.d['color'])
        item=self.current()
        self.mirror.sync(bool(item and not item['locked'] and self.bi is None),
                         bool(item and item['flip_x']),bool(item and item['flip_y']))
        for w in (self.thickness,self.ink_btn,self.all_btn):
            w.setEnabled(bool(item and not item['locked'] and self.bi is None))
        self.thickness.setValue(item['border'] if item else 0)
        swatch(self.ink_btn,item['ink'] if item else '#000000')

    def background(self):
        color=QColorDialog.getColor(QColor(self.d['color']),self,self.ui_text('Page color'))
        if color.isValid() and color.name()!=self.d['color']:
            self.remember();self.d['color']=color.name();self.sync()

    def pick_ink(self):
        item=self.current()
        if not item:return
        color=QColorDialog.getColor(QColor(item['ink']),self,self.ui_text('Border color'))
        if color.isValid():self.set_border('ink',color.name())

    def set_border(self,key,value):
        if self.busy:return
        item=self.current()
        if item and not item['locked'] and item[key]!=value:
            self.remember();item[key]=value;self.sync()

    def copy_border(self):
        item=self.current()
        if not item:return
        self.remember()
        for f in self.d['panels']:
            for other in f['layers']:
                if not other['locked']:other.update(border=item['border'],ink=item['ink'])
        self.sync()

    def hide_page(self):
        if self.page.drag:return
        self.page.hidden=not self.page.hidden
        self.hide_btn.setText(self.ui_text('Show') if self.page.hidden else self.ui_text('Hide'))
        self.page.update()

    def current(self):
        items=self.d['panels'][self.i]['layers']
        return items[self.li] if 0<=self.li<len(items) else None

    def remember(self,d=None):
        self.hist.append(copy.deepcopy(self.d if d is None else d));self.hist=self.hist[-80:]
        self.future.clear()

    def undo(self):self.history(self.hist,self.future)
    def redo(self):self.history(self.future,self.hist)

    def center(self):
        if self.current() and not self.current()['locked']:
            self.remember();self.current().update(x=0,y=0,z=100);self.sync()

    def dragEnterEvent(self,e):
        if any(u.isLocalFile() and Path(u.toLocalFile()).suffix.lower() in ('.png','.jpg','.jpeg','.webp','.bmp') for u in e.mimeData().urls()):
            e.setDropAction(Qt.CopyAction);e.accept()

    def ok(self):
        if self.clean==self.d:return True
        r=QMessageBox.question(self,self.title,self.ui_text('Save changes before continuing?'),QMessageBox.Save|QMessageBox.Discard|QMessageBox.Cancel)
        return r==QMessageBox.Discard or (r==QMessageBox.Save and self.save())

    def save_page_png(self,image,out):
        return image.save(out,'PNG')

    def suggested_png(self,folder):
        return self.marks.filename(self.basename)

    def export(self):
        try:self.marks.validate_export()
        except (ValueError,TypeError,KeyError,OSError) as err:
            QMessageBox.warning(self,self.ui_text('Export options'),str(err));return
        folder=locations(self.editor.settings)['Immagini']
        try:
            folder.mkdir(parents=True,exist_ok=True)
            name=QFileDialog.getSaveFileName(self,self.ui_text('Export PNG'),str(folder/self.suggested_png(folder)),'PNG (*.png)')[0]
            if not name:return
            im=QImage(self.d['W'],self.d['H'],QImage.Format_RGB32)
            if im.isNull():raise MemoryError(self.ui_text('Not enough memory.'))
            p=QPainter(im)
            try:self.page.renderPage(p)
            finally:p.end()
            out=QSaveFile(name)
            if not out.open(QIODevice.WriteOnly) or not self.save_page_png(im,out) or not out.commit():raise OSError(self.ui_text('Could not write PNG.'))
            self.editor.gallery_dirty=True
            self.statusBar().showMessage(self.ui_text('Saved · ')+Path(name).name,5000)
        except (OSError,MemoryError) as err:QMessageBox.warning(self,self.ui_text('Export options'),str(err))

