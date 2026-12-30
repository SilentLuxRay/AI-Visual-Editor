"""Canvas handles in document coordinates, with hit targets measured in screen pixels."""
from PySide6.QtCore import QPointF,QRectF,Qt,QSignalBlocker
from PySide6.QtGui import QPen,QColor

CORNERS=((-1,-1),(1,-1),(1,1),(-1,1))
SIDES=((0,-1),(1,0),(0,1),(-1,0))

def handles(rect,matrix=None,sides=False):
    points={}
    for x,y in CORNERS+(SIDES if sides else ()):
        pos=rect.center()+QPointF(x*rect.width()/2,y*rect.height()/2)
        points[x,y]=matrix.map(pos) if matrix is not None else pos
    return points

def draw(p,points,k):
    p.save()
    p.setBrush(QColor("#62e2d2"))
    p.setPen(QPen(QColor("#142432"),1.4/k))
    for pos in points.values():
        p.drawRect(QRectF(pos.x()-4.5/k,pos.y()-4.5/k,9/k,9/k))
    p.restore()

def hit(points,pt,k):
    if not points:return None
    def distance(key):
        d=points[key]-pt
        return max(abs(d.x()),abs(d.y()))*k
    key=min(points,key=distance)
    # Keep a move target at the centre, even for small signatures at low zoom.
    centre=(points[-1,-1]+points[1,1])/2
    if (pt-centre).manhattanLength()*k<min(5,(points[key]-centre).manhattanLength()*k*.45):
        return None
    return key if distance(key)<=8 else None

def cursor(key):
    x,y=key
    if not x:return Qt.SizeVerCursor
    if not y:return Qt.SizeHorCursor
    return Qt.SizeFDiagCursor if x==y else Qt.SizeBDiagCursor

def diagonal(points,key):
    x,y=key
    return points[key]-points[-x,-y]

def proportional(vector,delta,scale):
    # Project onto the original diagonal, even for rotated artwork.
    ratio=QPointF.dotProduct(delta,vector)/max(1e-12,QPointF.dotProduct(vector,vector))
    value=max(1,min(2000,round(scale*(1+ratio))))
    return value,vector*((value/scale-1)/2)

def show_value(widget,value):
    with QSignalBlocker(widget):widget.setValue(value)
