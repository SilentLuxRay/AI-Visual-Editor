"""Local developer runner. Only execute trusted code."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import Thread


def reader(script, image):
    request = json.dumps({"path": str(image.resolve())}).encode() + b"\n"
    with subprocess.Popen([sys.executable, "-I", "-B", str(script)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        output = bytearray()

        def collect():
            output.extend(proc.stdout.read(512001))
            if len(output) > 512000:
                proc.kill()

        worker = Thread(target=collect, daemon=True)
        worker.start()
        try:
            proc.stdin.write(request)
            proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            code = proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            raise ValueError("Reader timed out after 10 seconds")
        worker.join(timeout=1)
        if worker.is_alive() or len(output) > 512000:
            raise ValueError("Reader output exceeded 512000 bytes or stayed open")
        if code:
            raise ValueError(f"Reader exited with status {code}")
    result = json.loads(output.decode("utf8"))
    if not isinstance(result, dict) or len(result) != 1:
        raise ValueError("Expected one text or error field")
    key, value = next(iter(result.items()))
    if key not in ("text", "error") or not isinstance(value, str):
        raise ValueError("Expected a text or error string")
    if key == "error":
        raise ValueError(value)
    print(value)


def run(folder, info, image, headless, language="en"):
    if info["kind"] == "workspace":
        if image:
            raise ValueError("--image is for readers only")
        env = os.environ.copy()
        if headless:
            env["QT_QPA_PLATFORM"] = "offscreen"
        command = [sys.executable, "-I", "-B", str(Path(__file__).resolve()),
                   str(folder.resolve()), "test" if headless else "preview"]
        if language!="en":
            from source_editor import catalog_path
            command.append(str(catalog_path(folder.resolve(),language)))
        if subprocess.run(command, env=env, timeout=15 if headless else None).returncode:
            raise ValueError("Workspace preview failed")
    else:
        if headless:
            raise ValueError("Readers already run without a window")
        if image:
            if not image.is_file():
                raise ValueError("Image not found")
            reader(folder/"reader.py", image)
        else:
            from PIL import Image
            with tempfile.TemporaryDirectory() as tmp:
                sample = Path(tmp)/"sample.png"
                Image.new("RGB", (640, 480), "#247889").save(sample)
                reader(folder/"reader.py", sample)


if __name__ == "__main__":
    import runpy
    from PySide6.QtWidgets import QApplication, QMainWindow, QWidget
    app = QApplication([])
    class Preview(QMainWindow):
        """Temporary sample document, independent of the installed editor."""
        def __init__(self):
            super().__init__()
            from PIL import Image
            self.tmp=tempfile.TemporaryDirectory()
            self.size_px=(640,480)
            self.stack=[]
            self.add_layer(Image.new("RGBA",self.size_px,"#247889"),save_to=self.get_output_folder()/"sample.png")

        def get_current_language(self):
            return language

        def get_output_folder(self):
            return Path(self.tmp.name)

        def get_document_size(self):
            return self.size_px

        def get_current_image(self):
            from PIL import Image,ImageOps
            result=Image.new("RGBA",self.size_px)
            for original,d in self.stack:
                if not d["visible"]:continue
                size=tuple(max(1,round(n*d["scale"]/100)) for n in original.size)
                if size[0]*size[1]>64000000:raise ValueError("Preview too large")
                layer=original.resize(size)
                if d["flip_x"]:layer=ImageOps.mirror(layer)
                if d["flip_y"]:layer=ImageOps.flip(layer)
                if d["angle"]:layer=layer.rotate(-d["angle"],expand=True)
                layer.putalpha(layer.getchannel("A").point(lambda a:round(a*d["opacity"]/100)))
                result.alpha_composite(layer,(d["x"]+(original.width-layer.width)//2,
                                              d["y"]+(original.height-layer.height)//2))
            return result

        def get_selected_layer(self):
            return dict(self.stack[-1][1]) if self.stack else None

        def edit_selected_layer(self,**changes):
            bounds={"x":(-100000,100000),"y":(-100000,100000),"angle":(-360,360),
                    "scale":(1,2000),"opacity":(0,100)}
            if not changes:raise ValueError("No changes")
            for key,v in changes.items():
                if key in bounds:
                    lo,hi=bounds[key]
                    if type(v)!=int or not lo<=v<=hi:raise ValueError(key)
                elif key not in ("visible","flip_x","flip_y") or type(v)!=bool:
                    raise ValueError(key)
            self.stack[-1][1].update(changes)
            return self.get_selected_layer()

        def resize_canvas(self,width,height):
            if any(type(n)!=int or not 1<=n<=65535 for n in (width,height)) or width*height>64000000:
                raise ValueError("Invalid size")
            self.size_px=(width,height)
            return self.size_px

        def add_layer(self,image,*,save_to=None):
            from PIL import Image,ImageOps
            from PySide6.QtWidgets import QFileDialog
            if isinstance(image,Image.Image):
                if save_to is None:
                    if sys.argv[2]=="test":raise ValueError("Supply save_to for headless mode")
                    save_to=QFileDialog.getSaveFileName(self,"Save layer image","","PNG (*.png)")[0]
                    if not save_to:return None
                path=Path(save_to)
                if not path.is_absolute() or path.suffix.lower()!=".png":raise ValueError("Expected new PNG")
                pixels=image.convert("RGBA")
                pixels.info.clear()
                with path.open("xb") as out:pixels.save(out,"PNG")
            else:
                if save_to is not None or not Path(image).is_absolute():raise ValueError("Expected absolute path")
                with Image.open(image) as src:pixels=ImageOps.exif_transpose(src).convert("RGBA")
            x,y=[round((a-b)/2) for a,b in zip(self.size_px,pixels.size)]
            self.stack.append((pixels,dict(index=len(self.stack),role="image",x=x,y=y,
                scale=100,angle=0,opacity=100,visible=True,locked=False,flip_x=False,flip_y=False)))
            return self.get_selected_layer()

    language=Path(sys.argv[3]).parent.name if len(sys.argv)>3 else "en"
    host=Preview()
    host.setWindowTitle("Visual Editor SDK | " + Path(sys.argv[1]).name)
    import types,re
    component=Path(sys.argv[1]).name
    translations={}
    if len(sys.argv)>3 and Path(sys.argv[3]).exists():
        path=Path(sys.argv[3])
        doc=json.loads(path.read_bytes())
        if doc["component"]!=component or doc["language"]!=path.parent.name:
            raise ValueError("Wrong language catalog")
        translations=doc["translations"]

    def translator(pid):
        def translate(key,*args):
            text=translations.get(key) if pid==component else None
            tokens=lambda s:sorted(re.findall(r"\{[^{}]*\}",s))
            if not isinstance(text,str) or not text.strip() or tokens(key)!=tokens(text) or "<" in text or len(text)>4096 or "\0" in text:
                text=key
            if not args:return text
            parts=text.split("{}")
            if len(parts)!=len(args)+1:parts=key.split("{}")
            return parts[0]+"".join(str(v)+suffix for v,suffix in zip(args,parts[1:]))
        return translate

    sys.modules["lingue"]=types.ModuleType("lingue")
    sys.modules["lingue"].translator=translator
    sys.modules["lingue"].get_current_language=host.get_current_language
    entry = runpy.run_path(str(Path(sys.argv[1])/"workspace.py"))
    widget = entry["create_workspace"](host)
    if not isinstance(widget, QWidget) or widget is host or widget.parent() is not None:
        raise TypeError("create_workspace must return a new parentless QWidget")
    host.setCentralWidget(widget)
    host.resize(960, 640)
    host.show()
    if sys.argv[2] == "test":
        app.processEvents()
        host.close()
    else:
        sys.exit(app.exec())
