from lingue import L
"""Mosaico in coordinate del livello. Ogni tratto è immutabile e serializzabile."""
from PySide6.QtCore import Qt,QPointF,QRectF
from PySide6.QtGui import QPainter,QPainterPath,QPainterPathStroker,QImage
from dataclasses import dataclass

@dataclass(frozen=True)
class Stroke:
    mode:str
    tile:int
    diameter:int
    points:tuple

    def __post_init__(self):
        if self.mode not in ("rect","brush") or type(self.tile)!=int or not 4<=self.tile<=256:
            raise ValueError(L('Invalid mosaic type or tile size'))
        if type(self.diameter)!=int or not 1<=self.diameter<=2000:
            raise ValueError(L('Invalid brush diameter'))
        if not 1<=len(self.points)<=50000 or (self.mode=="rect" and len(self.points)!=2):
            raise ValueError(L('Invalid stroke'))
        if any(len(p)!=2 or any(type(n)!=int or abs(n)>1000000 for n in p) for p in self.points):
            raise ValueError(L('Invalid mosaic coordinates'))
        object.__setattr__(self,"points",tuple(tuple(p) for p in self.points))

    def shape(self):
        points=self.points
        start=QPointF(*points[0])
        path=QPainterPath()
        if self.mode=="rect":
            path.addRect(QRectF(start,QPointF(*points[-1])).normalized())
        elif len(points)==1 or all(p==points[0] for p in points):
            path.addEllipse(start,self.diameter/2,self.diameter/2)
        else:
            path.moveTo(start)
            for point in points[1:]:path.lineTo(*point)
            pen=QPainterPathStroker()
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            pen.setWidth(self.diameter)
            path=pen.createStroke(path)
        return path

def pixelate(image,strokes):
    if not strokes:return image
    result=image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    if result.isNull():raise MemoryError(L('Could not create mosaic'))
    painter=QPainter(result)
    if not painter.isActive():raise MemoryError(L('Mosaic unavailable'))
    try:
        painter.setCompositionMode(QPainter.CompositionMode_Source)
        painter.setRenderHint(QPainter.SmoothPixmapTransform,False)
        last=None
        for stroke in strokes:
            if stroke.tile!=last:
                last=stroke.tile
                small=image.scaled(max(1,image.width()//last),max(1,image.height()//last),
                                   Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
                if small.isNull():raise MemoryError(L('Could not resize mosaic'))
            painter.setClipPath(stroke.shape(),Qt.ReplaceClip)
            painter.drawImage(result.rect(),small)
    finally:painter.end()
    return result
