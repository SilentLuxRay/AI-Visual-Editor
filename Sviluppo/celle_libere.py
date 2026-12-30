"""Geometria normalizzata delle celle libere del collage."""
from PySide6.QtCore import QPointF,Qt
from PySide6.QtGui import QPainterPath,QPolygonF,QPainterPathStroker,QTransform

def rectangle(x,y,X,Y):
    return [[x,y],[X,y],[X,Y],[x,Y]]

def initial(d):
    n=len(d['panels'])
    cols,rows=[(d['cols'],max(d['rows'],(n+d['cols']-1)//d['cols'])),(max(n,1),1),(1,max(1,n))][d['mode']]
    return [rectangle(i%cols/cols,i//cols/rows,(i%cols+1)/cols,(i//cols+1)/rows) for i in range(n)]

def diagonal(n,slant,horizontal):
    def pt(i,end):
        t=i/n if i in (0,n) else (i+slant*(1-2*end)/100)/n
        return [end,t] if horizontal else [t,end]
    result=[]
    for i in range(n):
        points=[pt(i,0),pt(i+1,0),pt(i+1,1),pt(i,1)]
        if horizontal:points.reverse()
        unique=[]
        for p in points:
            if p not in unique:unique.append(p)
        result.append(unique)
    return result

def valid(poly):
    if not isinstance(poly,list) or len(poly) not in (3,4):return False
    if not all(isinstance(p,list) and len(p)==2 and all(type(v) in (float,int) and -20<=v<=21 for v in p) for p in poly):return False
    return all((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])>1e-8
        for a,b,c in zip(poly,poly[1:]+poly[:1],poly[2:]+poly[:2]))

def points(d,i):
    g=d['gap']
    return [QPointF(g/2+x*(d['W']-g),g/2+y*(d['H']-g)) for x,y in d['free'][i]]

def shape(d,i):
    path=QPainterPath()
    path.addPolygon(QPolygonF(points(d,i)))
    path.closeSubpath()
    if d['gap']:
        stroke=QPainterPathStroker()
        stroke.setWidth(d['gap'])
        stroke.setJoinStyle(Qt.MiterJoin)
        path=path.subtracted(stroke.createStroke(path))
    return path

def moved(d,i,j,dx,dy,k,snap):
    original=d['free'][i]
    new=[]
    for idx,pt in enumerate(original):
        if j is not None and j!=idx:
            new.append(pt[:]);continue
        point=[]
        for axis,delta,key in [(0,dx,'W'),(1,dy,'H')]:
            span=d[key]-d['gap']
            if j is None:
                center=sum(q[axis] for q in original)/len(original)
                value=pt[axis]+min(1-center,max(-center,delta/span))
            else:
                value=min(1,max(0,pt[axis]+delta/span))
                if snap:
                    guides=[0,1]+[q[axis] for n,cell in enumerate(d['free']) if n!=i for q in cell]
                    near=min(guides,key=lambda v:abs(v-value))
                    if abs(near-value)*span*k<9:value=near
            point.append(value)
        new.append(point)
    return new

def rotated(d,i,degrees):
    pts=points(d,i)
    center=sum(pts,QPointF())/len(pts)
    transform=QTransform().rotate(degrees)
    g=d['gap']
    result=[]
    for pt in pts:
        p=center+transform.map(pt-center)
        result.append([(p.x()-g/2)/(d['W']-g),(p.y()-g/2)/(d['H']-g)])
    return result
