from lingue import L
from percorsi import APP
import json,os,subprocess,tempfile,struct,zlib,shutil,re
from pathlib import Path
from dataclasses import replace
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage,QImageWriter,QPainter,qGray
from PySide6.QtCore import Qt
from motore import PYTHON
from identita import stamp_info,author

BASE=APP
OVERLAYS={"text","rating","extra"}

def has_visible_mosaic(c):
    page=QRectF(0,0,c.state.width,c.state.height)
    for layer in c.state.layers:
        if layer.role!="image" or not visible(layer) or not layer.strokes:continue
        image=c.images[layer.path]
        matrix=layer.matrix(image)
        rect=QRectF(image.rect())
        for stroke in layer.strokes:
            path=stroke.shape()
            if not path.intersects(rect):continue
            if not rect.contains(path.boundingRect()):
                from PySide6.QtGui import QPainterPath
                clip=QPainterPath()
                clip.addRect(rect)
                path=path.intersected(clip)
            if matrix.map(path).intersects(page):return True
    return False

def visible(l):return l.visible and l.opacity>0

def bounds(c,l):
    im=c.images[l.path]
    return l.matrix(im).mapRect(QRectF(im.rect()))

def frame_of(c):
    return next((l for l in c.state.layers if l.role=="frame" and visible(l)),None)

def target(c,l):
    if l.role not in OVERLAYS:return "main"
    if l.target!="auto":return l.target
    frame=frame_of(c)
    center=bounds(c,l).center()
    if not frame:return "main"
    r=bounds(c,frame)
    if not r.contains(center):return "main"
    if frame.mask:
        mask=c.images[frame.mask]
        x=min(mask.width()-1,int((center.x()-r.x())*mask.width()/r.width()))
        y=min(mask.height()-1,int((center.y()-r.y())*mask.height()/r.height()))
        if qGray(mask.pixel(x,y))>=128:return "main"
    return "frame"

def plan(c):
    layers=[l for l in c.state.layers if visible(l)]
    if not any(l.role=="image" for l in layers):raise ValueError(L('A visible base image is required.'))
    src=Path(c.source or next(l.path for l in layers if l.role=="image"))
    if not src.is_file():raise ValueError(L('Original unavailable.'))
    sigs={l.path for l in layers if l.role=="signature"}
    if len(sigs)>1:raise ValueError(L('Keep only one signature visible to identify the account.'))
    sig=author(c.state)
    if sigs and not sig:raise ValueError(L('The signature needs a name before the first underscore.'))
    frame=frame_of(c)
    if not frame and any(target(c,l)=="frame" for l in layers):
        raise ValueError(L('A layer requires a visible frame.'))
    stamps=[d for l in layers if (d:=stamp_info(l))]
    if not sig and any(d["stamp"]=="copyright" and "{NAME}" in d["template"] for d in stamps):
        raise ValueError(L('Choose a visible signature or replace {NAME} in the copyright.'))
    ids={d["template"] for d in stamps if d["stamp"]=="manual"}
    if len(ids)>1:raise ValueError(L('Keep only one manual ID visible.'))
    suffix=("_"+next(iter(ids)) if ids else "")+("_"+sig if sig else "")
    base=src.stem
    if has_visible_mosaic(c) and not base.casefold().endswith("_censored"):
        base+="_censored"
    stem=base+suffix
    crop=None
    if frame:
        border=Path(frame.path).stem
        if frame.texture:
            pattern=Path(frame.texture).stem.removeprefix(border+"_")
            border+="_"+pattern
        crop=base+"_"+border+suffix
    return src,sig,stem,crop

def image_options(profile):
    path=Path(profile)/"settings.json"
    if not path.exists():return True,False
    data=json.loads(path.read_text("utf-8-sig"))
    if not isinstance(data,dict):raise ValueError(L("Invalid publishing profile."))
    return data.get("optimize_png",True) is True,data.get("jpeg_frames") is True

def optimize_png(profile=BASE/"profilo"):
    return image_options(profile)[0]

def jpeg_background(image):
    flat=QImage(image.size(),QImage.Format_RGB32)
    if flat.isNull():raise MemoryError(L("Not enough memory"))
    flat.fill(Qt.white)
    painter=QPainter(flat)
    try:painter.drawImage(0,0,image)
    finally:painter.end()
    return flat

def write_frame(image,path,optimize,existing):
    if path.suffix==".jpg":
        if not jpeg_background(image).save(str(path),"JPEG",95):
            raise OSError(L("Could not write JPEG."))
    else:png_pixels(image,path,optimize,existing)

def write_png(image,destination,optimize):
    writer=QImageWriter(destination,b"png")
    if optimize:writer.setCompression(100)
    if image.isNull() or not writer.write(image):raise OSError(L("Could not write PNG."))

def png_pixels(image,path,optimize=True,existing=None):
    write_png(image,str(path),optimize)
    # Keep only mandatory pixel chunks. Never pass through EXIF, text, profiles or private chunks.
    with path.open("rb") as f, path.with_suffix(".pixels").open("xb") as out:
        header=f.read(8)
        if header!=b"\x89PNG\r\n\x1a\n":raise ValueError(L('Invalid PNG.'))
        out.write(header)
        while True:
            prefix=f.read(8)
            if len(prefix)!=8:raise ValueError(L('Incomplete PNG.'))
            n,kind=struct.unpack(">I4s",prefix)
            data=f.read(n+4)
            if len(data)!=n+4 or zlib.crc32(kind+data[:-4])!=int.from_bytes(data[-4:],"big"):
                raise ValueError(L('PNG verification failed.'))
            if kind in (b"IHDR",b"IDAT",b"IEND"):
                out.write(prefix);out.write(data)
            if kind==b"IEND":break
    path.with_suffix(".pixels").replace(path)
    # Accept a previous export only if our other lossless encoding matches it byte for byte.
    if existing is not None and not existing.is_symlink() and existing.is_file() and not identical(path,existing):
        alt=path.with_suffix(".alternate")
        try:
            png_pixels(image,alt,not optimize)
            if identical(alt,existing):alt.replace(path)
        finally:alt.unlink(missing_ok=True)

def render(c,crop=False):
    s=c.state
    frame=frame_of(c)
    if crop:
        r=bounds(c,frame)
        if not QRectF(0,0,s.width,s.height).contains(r):
            raise ValueError(L('Frame extends beyond the canvas. Move it or scale it down.'))
        items=[l for l in s.layers if l.role=="image"]
        extras=[l for l in s.layers if l.role in OVERLAYS and visible(l) and target(c,l)=="frame"]
        if any(not bounds(c,l).intersects(r) for l in extras):
            raise ValueError(L('A layer assigned to the frame is entirely outside the crop.'))
        items.extend(l for l in extras if l.role=="extra")
        items.append(frame)
        items.extend(l for l in extras if l.role!="extra")
        size=c.images[frame.path].size()
    else:
        r=QRectF(0,0,s.width,s.height).toRect()
        items=[l for l in s.layers if l.role!="frame" and target(c,l)=="main"]
        size=r.size()
    im=QImage(size,QImage.Format_ARGB32_Premultiplied)
    if im.isNull():raise MemoryError(L('Not enough memory'))
    im.fill(0)
    p=QPainter(im)
    try:
        p.scale(size.width()/r.width(),size.height()/r.height())
        p.translate(-r.x(),-r.y())
        if crop and frame.mask:
            cut=items.index(frame)
            c.paint(p,replace(s,layers=tuple(items[:cut])))
            mask=c.images[frame.mask].convertToFormat(QImage.Format_Grayscale8)
            mask=mask.scaled(size,Qt.IgnoreAspectRatio,Qt.SmoothTransformation)
            mask.invertPixels()
            if not mask.reinterpretAsFormat(QImage.Format_Alpha8):
                raise ValueError(L('Cannot read mask'))
            p.save()
            p.resetTransform()
            p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            p.drawImage(0,0,mask)
            p.restore()
            items=items[cut:]
        c.paint(p,replace(s,layers=tuple(items)))
    finally:p.end()
    return im

class AlreadySaved(FileExistsError):
    """All requested files already match. No publication needed."""

def identical(src,dest):
    if src.stat().st_size!=dest.stat().st_size:return False
    with src.open("rb") as a,dest.open("rb") as b:
        while True:
            block=a.read(1024*1024)
            if block!=b.read(1024*1024):return False
            if not block:return True

def same_report(src,dest,profile,signature):
    # Only the formatter's time placeholders may vary, never dates in the prompt.
    if src.stat().st_size!=dest.stat().st_size:return False
    template=json.loads((Path(profile)/"settings.json").read_text("utf-8-sig"))["texts"]["footer_note"].strip()
    if not template:return False
    try:
        current=src.read_text("utf8")
        previous=dest.read_text("utf8")
    except UnicodeError:return False
    tokens={"{YEAR}":r"[0-9]{4}","{DATE}":r"[0-9]{2}/[0-9]{2}/[0-9]{4}",
            "{HOURS}":r"[0-9]{2}:[0-9]{2}","{NAME}":re.escape(signature)}
    pattern="".join(tokens[x] if x in tokens else re.escape(x)
                    for x in re.split(r"(\{(?:YEAR|DATE|HOURS|NAME)\})",template))
    match=re.search(r"\n\n---\n"+pattern+r"\Z",current)
    if not match:return False
    pos=match.start()
    return current[:pos]==previous[:pos] and bool(re.fullmatch(r"\n\n---\n"+pattern,previous[pos:]))

def publish(c,folder,profile=BASE/"profilo",confirm=None,parameters=None,*,skip_existing=False):
    c.state=c.dynamic(c.state)
    src,sig,stem,crop=plan(c)
    folder=Path(folder)
    with tempfile.TemporaryDirectory(prefix="ave-") as tmp:
        stage=Path(tmp)
        workflow=stage/(stem+".json")
        payload=dict(parameters=parameters,profile=str(profile),src=str(src),signature=sig,workflow=str(workflow))
        try:
            proc=subprocess.run([str(PYTHON),"-I","-B",str(BASE/"formato238.py")],
                input=json.dumps(payload).encode(),capture_output=True,timeout=25,
                creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        except subprocess.TimeoutExpired:
            raise ValueError(L('Reading prompt timed out.'))
        if proc.returncode:
            raise ValueError(L('Could not read the original or the 2.38 profile. No files published.'))
        result=json.loads(proc.stdout)
        text=result["text"]
        docs=[stage/name for name in result["documents"]]
        if any(path.parent!=stage or not path.is_file() for path in docs):
            raise ValueError(L('Workflow not saved.'))
        if not text or len(docs)>1:
            label="Prompt API ComfyUI: " if result["workflow"]=="api" else "Workflow ComfyUI: "
            refs="\n".join(label+path.name for path in docs)
            text="\n\n".join(filter(None,[text,refs])) or "No metadata found."
        (stage/(stem+".txt")).write_text(text,encoding="utf-8")
        optimize,jpeg=image_options(profile)
        if crop:crop+=".jpg" if jpeg and not frame_of(c).mask else ".png"
        names=[stem+".txt"]+[path.name for path in docs]+([crop] if crop else [])+[stem+".png"]
        only_frame=False
        if confirm:
            args=(names,text,bool(result["text"]))
            if result["workflow"]:
                args+=((result["workflow"],*docs),)
            issues=result.get("issues")
            selected=confirm(*args,issues=issues) if issues else confirm(*args)
            if not selected:return []
            if isinstance(selected,tuple):
                selected,only_frame=selected
            if only_frame:
                if not crop:raise ValueError(L('No frame to export.'))
                names=[crop]
            folder=Path(selected)
        folder.mkdir(exist_ok=True,parents=True)
        if skip_existing:
            # Decide after confirmation because the destination can change in the dialog.
            names=[name for name in names if not ((folder/name).is_file() and not (folder/name).is_symlink())]
            if not names:raise AlreadySaved(L('All files already exist. Nothing was written.'))
        if stem+".png" in names:png_pixels(render(c),stage/(stem+".png"),optimize,folder/(stem+".png"))
        if crop in names:write_frame(render(c,True),stage/crop,optimize,folder/crop)
        pending=[]
        for name in names:
            dest=folder/name
            if not dest.exists():
                pending.append(name)
                continue
            if dest.is_file() and not dest.is_symlink():
                if identical(stage/name,dest):continue
                if name==stem+".txt" and same_report(stage/name,dest,profile,sig):continue
            raise FileExistsError(L('{} already exists with different content. No files overwritten. Choose another folder.', name))
        if not pending:raise AlreadySaved(L('All files are already saved and unchanged.'))
        return deliver(stage,folder,pending)

def deliver(stage,folder,names):
    with tempfile.TemporaryDirectory(dir=folder,prefix=".ave-") as tmp:
        for name in names:shutil.copyfile(stage/name,Path(tmp)/name)
        stage=Path(tmp)
        written=[]
        try:
            for name in names:
                dest=folder/name
                if os.name=="nt":os.rename(stage/name,dest)
                else:os.link(stage/name,dest)
                written.append(dest)
        except OSError:
            for dest in written:dest.unlink(missing_ok=True)
            raise
        return written

