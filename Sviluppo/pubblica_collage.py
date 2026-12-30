from lingue import L
"""Esportazione del collage e della copia decorata, con allegati facoltativi."""
import json,subprocess,tempfile,random,re
from pathlib import Path
from PySide6.QtCore import Qt,QRectF
from PySide6.QtGui import QImage,QPainter,QColor,QPixmap
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QPlainTextEdit,QTabWidget
from motore import BASE,PYTHON
from pubblicazione import png_pixels,identical,deliver,optimize_png,write_png,image_options,write_frame
from elementi_pagina import author,identity

def convert(job,timeout=30):
    try:
        p=subprocess.run([str(PYTHON),"-I","-B",str(BASE/"formato238.py")],
            input=json.dumps(job).encode(),capture_output=True,timeout=timeout,
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except subprocess.TimeoutExpired as err:
        raise ValueError(L('Reading sources timed out.')) from err
    if p.returncode:raise ValueError(L('Check the original images, frame and publishing profile.'))
    return p.stdout

def frame_data(cache,path):
    if not isinstance(path,str) or Path(path).suffix.lower()!=".png":raise ValueError(L('Choose a PNG frame.'))
    im=cache.load(path)
    if im.width()*im.height()>64000000:raise ValueError(L('Frame too large.'))
    if not hasattr(cache,"openings"):cache.openings={}
    if path not in cache.openings:
        l,t,r,b=json.loads(convert(dict(opening=path)))
        cache.openings[path]=QRectF(l,t,r-l,b-t)
    return im,cache.openings[path]

def placement(base,frame,opening,fill):
    area=QRectF(frame.rect()) if fill else opening
    factor=(max if fill else min)(area.width()/base.width(),area.height()/base.height())
    rect=QRectF(0,0,base.width()*factor,base.height()*factor)
    rect.moveCenter(area.center())
    return rect

def render(grid):
    d=grid.d
    base=QImage(d['W'],d['H'],QImage.Format_RGB32)
    if base.isNull():raise MemoryError(L('Not enough memory.'))
    p=QPainter(base)
    try:grid.page.renderPage(p)
    finally:p.end()
    return base

def decorate(grid,base):
    d=grid.d
    frame,opening=frame_data(grid.cache,d["frame"])
    image=QImage(frame.size(),QImage.Format_RGB32)
    if image.isNull():raise MemoryError(L('Not enough memory.'))
    image.fill(QColor(d["color"]))
    p=QPainter(image)
    try:
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(placement(base,frame,opening,d["fill"]),base)
        p.drawImage(0,0,frame)
    finally:p.end()
    return image

def preview(parent,images,attachments=(),notices=()):
    dlg=QDialog(parent)
    dlg.setWindowTitle(L('Review collage'))
    dlg.resize(860,680 if attachments else 470)
    box=QVBoxLayout(dlg)
    row=QHBoxLayout();box.addLayout(row)
    for name,im in images:
        col=QVBoxLayout();row.addLayout(col)
        view=QLabel();view.setAlignment(Qt.AlignCenter)
        view.setPixmap(QPixmap.fromImage(im.scaled(380,310,Qt.KeepAspectRatio,Qt.SmoothTransformation)))
        col.addWidget(view)
        title=QLabel()
        title.setTextFormat(Qt.PlainText);title.setWordWrap(True);title.setAlignment(Qt.AlignCenter)
        title.setText(f"{name}   ·   {im.width()} × {im.height()} px")
        col.addWidget(title)
    if attachments:
        if notices:
            from anteprima_export import metadata_warnings
            lines=[]
            for number,issues in notices:
                messages=metadata_warnings(issues) or [L("No metadata found.")]
                lines.append(f"#{number}  "+" ".join(messages))
            warning=QPlainTextEdit()
            warning.setReadOnly(True)
            warning.setStyleSheet("color:#ffc673")
            warning.setPlainText("\n".join(lines))
            warning.setMaximumHeight(100)
            box.addWidget(warning)
        tabs=QTabWidget();box.addWidget(tabs,1)
        for path in attachments:
            text=QPlainTextEdit();text.setReadOnly(True)
            with path.open(encoding="utf8") as stream:body=stream.read(500001)
            text.setPlainText(body[:500000]+(L('\n… Partial preview') if len(body)>500000 else ""))
            tabs.addTab(text,path.name)
    bar=QHBoxLayout();box.addLayout(bar);bar.addStretch()
    options=[(L('Cancel'),dlg.reject),(L('Export'),dlg.accept)] if attachments else [(L('Close'),dlg.reject)]
    for title,fn in options:
        button=QPushButton(title);button.clicked.connect(fn);bar.addWidget(button)
    accepted=dlg.exec()
    dlg.deleteLater()
    return accepted

def suggested_name(grid,folder):
    # Reserve the same number for the image, report, frame and workflows.
    used=set()
    for entry in folder.iterdir():
        parts=entry.stem.split("_",2)
        if len(parts)>1 and parts[0].casefold()=="collage" and len(parts[1])<=4 and parts[1].isdecimal():
            used.add(int(parts[1]))
    free=[n for n in range(10000) if n not in used]
    if not free:raise OSError(L('No collage numbers left. Choose another output folder.'))
    return grid.marks.filename(f"Collage_{random.choice(free):04d}")

def publish(grid,target,report=False,profile=BASE/"profilo",confirm=None):
    target=Path(target)
    if target.suffix.lower()!=".png":raise ValueError(L('Choose a PNG filename.'))
    grid.marks.validate_export()
    sig=author(identity(grid.marks.items))
    sources=[f['layers'][0]['src'] for f in grid.d['panels']]
    if not sources:raise ValueError(L('Add at least one photo.'))
    base=render(grid)
    optimize,jpeg=image_options(profile)
    images=[(target.name,base)]
    if grid.d["frame"]:
        stem=target.stem
        suffix="_"+sig if sig and stem.endswith("_"+sig) else ""
        if suffix:stem=stem[:-len(suffix)]
        name=stem+"_"+Path(grid.d["frame"]).stem+suffix+(".jpg" if jpeg else ".png")
        images.append((name,decorate(grid,base)))
    with tempfile.TemporaryDirectory(prefix="ave-collage-") as tmp:
        stage=Path(tmp)
        if report:
            raw=convert(dict(parameters=getattr(grid.editor,'session_params',None),collage=sources,stage=tmp,signature=sig,profile=str(profile),stem=target.stem),max(30,len(sources)*5))
            attachments=[stage/(target.stem+".txt")]+sorted(stage.glob("*.json"),key=lambda p:tuple(map(int,re.findall(r"\d+",p.stem[len(target.stem):]))))
            notices=json.loads(raw)
            accepted=preview(grid,images,attachments,notices) if confirm is None else confirm(grid,images,attachments)
            if not accepted:return []
        png_pixels(base,stage/target.name,optimize,target)
        for name,im in images[1:]:write_frame(im,stage/name,optimize,target.parent/name)
        pending=[]
        for f in stage.iterdir():
            out=target.parent/f.name
            if out.is_symlink() or out.exists():
                if not out.is_symlink() and out.is_file() and identical(f,out):continue
                raise FileExistsError(out.name+L(' already exists with different content. Choose another name.'))
            pending.append(f.name)
        if not pending:raise FileExistsError(L('All files are already saved and unchanged.'))
        return deliver(stage,target.parent,pending)
