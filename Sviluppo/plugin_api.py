"""Workspace host API 1. Methods run on the GUI thread only."""
from dataclasses import replace
from pathlib import Path
from PySide6.QtCore import QThread
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QFileDialog
from lingue import L


class WorkspaceHost:
    def _plugin_document(self, write=False):
        if QThread.currentThread()!=self.thread():
            raise RuntimeError("Call the host on the GUI thread")
        if write and (self.busy or self.sliding is not None or self.surface.drag or self.surface.mark):
            raise RuntimeError("Editor busy")
        return self.canvas.state

    def get_current_language(self):
        from lingue import get_current_language
        return get_current_language()

    def get_output_folder(self):
        from cartelle import locations
        self._plugin_document()
        return locations(self.settings)["Immagini"]

    def get_document_size(self):
        state=self._plugin_document()
        return (state.width,state.height) if state.width else None

    def get_current_image(self):
        """Independent RGBA composite of the visible Editor layers."""
        from PIL import Image
        state=self._plugin_document()
        if not state.width:return None
        image=QImage(state.width,state.height,QImage.Format_RGBA8888)
        if image.isNull():raise MemoryError("Cannot allocate the document snapshot")
        image.fill(0)
        painter=QPainter(image)
        try:self.canvas.paint(painter,state)
        finally:painter.end()
        return Image.frombytes("RGBA",(state.width,state.height),bytes(image.constBits()))

    def get_selected_layer(self):
        state=self._plugin_document()
        if state.index<0:return None
        layer=state.layers[state.index]
        fields=("role","x","y","scale","angle","opacity","visible","locked","flip_x","flip_y")
        return dict(index=state.index,**{key:getattr(layer,key) for key in fields})

    def edit_selected_layer(self,**changes):
        state=self._plugin_document(True)
        if state.index<0:raise ValueError("No selected layer")
        layer=state.layers[state.index]
        if layer.locked:raise ValueError("Layer locked")
        if not changes or changes.keys()-{"x","y","scale","opacity","angle","visible","flip_x","flip_y"}:
            raise ValueError("Unsupported layer property")
        if layer.role=="text" and "scale" in changes:
            raise ValueError("Use the text size control")
        self.canvas.edit(**changes)
        self.sync()
        return self.get_selected_layer()

    def resize_canvas(self,width,height):
        state=self._plugin_document(True)
        if not state.width:raise ValueError("No document")
        if (any(type(v)!=int or not 1<=v<=65535 for v in (width,height))
                or width*height>64000000):
            raise ValueError(L("Unsupported size"))
        self.canvas.commit(replace(state,width=width,height=height))
        self.surface.reset_view()
        self.sync()
        return self.get_document_size()

    def add_layer(self,image,*,save_to=None):
        """Attach an existing local file or persist newly created pixels as a new PNG."""
        from PIL import Image
        state=self._plugin_document(True)
        if isinstance(image,Image.Image):
            if min(image.size)<1 or max(image.size)>65535 or image.width*image.height>64000000:
                raise ValueError(L("Unsupported size"))
            if save_to is None:
                save_to=QFileDialog.getSaveFileName(self,L("Save layer image"),"","PNG (*.png)")[0]
                if not save_to:return None
            if self._plugin_document(True) is not state:raise RuntimeError("Document changed")
            path=Path(save_to)
            if (not path.is_absolute() or str(path).startswith("\\\\") or path.suffix.lower()!=".png"
                    or path in map(Path,self.canvas.images)):
                raise ValueError("Choose a new absolute local PNG path")
            rgba=image.convert("RGBA")
            rgba.info.clear()
            with path.open("xb") as file:
                try:rgba.save(file,format="PNG")
                except Exception:
                    file.close()
                    path.unlink(missing_ok=True)
                    raise
        else:
            if save_to is not None:raise ValueError("save_to requires a Pillow image")
            path=Path(image)
        self.import_paths([str(path)])
        return self.get_selected_layer()
