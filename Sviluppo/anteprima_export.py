from lingue import L
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QPlainTextEdit,QFileDialog,QTabWidget)
from pubblicazione import render,jpeg_background

def metadata_warnings(issues):
    warnings=[]
    if "exif" in issues:warnings.append(L("Unreadable EXIF data. The Forge prompt could not be recovered."))
    if "workflow" in issues:warnings.append(L("Invalid ComfyUI workflow. The original graph will not be exported."))
    if "api" in issues:warnings.append(L("Invalid ComfyUI API JSON. The API prompt will not be exported."))
    return warnings

class CheckExport(QDialog):
    def __init__(self,parent,folder,names,text,found,workflow=None,issues=()):
        super().__init__(parent)
        self.setWindowTitle(L('Review before exporting'))
        self.resize(880,650)
        box=QVBoxLayout(self)
        row=QHBoxLayout()
        box.addLayout(row)
        # Publication stages the main image last. Show it first, next to its crop.
        images=[n for n in reversed(names) if n.endswith((".png",".jpg"))]
        for i,name in enumerate(images):
            col=QVBoxLayout()
            row.addLayout(col)
            image=render(parent.canvas,i>0)
            if name.endswith(".jpg"):image=jpeg_background(image)
            pix=QPixmap.fromImage(image.scaled(400,270,Qt.KeepAspectRatio,Qt.SmoothTransformation))
            view=QLabel()
            view.setPixmap(pix)
            view.setAlignment(Qt.AlignCenter)
            col.addWidget(view)
            label=QLabel(name)
            label.setTextFormat(Qt.PlainText)
            label.setAlignment(Qt.AlignCenter)
            col.addWidget(label)
        notice=QLabel(L('Separate files    •    ')+"    ".join(n for n in names if n not in images))
        notice.setTextFormat(Qt.PlainText)
        box.addWidget(notice)
        warnings=metadata_warnings(issues)
        if not found and not workflow and not warnings:
            warnings.append(L('No Forge prompt detected. Check the TXT before continuing.'))
        if warnings:
            warn=QLabel("\n".join(warnings))
            warn.setWordWrap(True)
            warn.setStyleSheet("color:#ffc673")
            box.addWidget(warn)
        report=QPlainTextEdit()
        report.setReadOnly(True)
        report.setPlainText(text)
        if workflow:
            kind,*paths=workflow
            title=L('ComfyUI graph') if kind=="graph" else L('ComfyUI API prompt only')
            summary=QLabel(title+L(' · Check the remaining text in the JSON before sharing.'))
            summary.setWordWrap(True)
            box.addWidget(summary)
            tabs=QTabWidget()
            tabs.setStyleSheet("""
                QTabWidget::pane {border:0;}
                QTabBar::tab {background:#202b39;color:#bdcadd;padding:7px 16px;}
                QTabBar::tab:selected {color:#68dfcc;border-bottom:2px solid #68dfcc;}
            """)
            tabs.addTab(report,"TXT")
            for path in paths:
                graph=QPlainTextEdit()
                graph.setReadOnly(True)
                graph.setLineWrapMode(QPlainTextEdit.NoWrap)
                # Limit only the preview, never the published workflow.
                limit=1000000
                with path.open(encoding="utf8") as stream:
                    preview=stream.read(limit+1)
                if len(preview)>limit:
                    summary.setText(title+L(' · Partial preview. The exported file contains the full JSON.'))
                graph.setPlainText(preview[:limit])
                tabs.addTab(graph,path.name if len(paths)>1 else "JSON · "+title)
            tabs.setCurrentIndex(0 if found else 1)
            box.addWidget(tabs,1)
        else:
            box.addWidget(report,1)
        self.folder=Path(folder)
        self.only_frame=False
        self.names=names
        self.skipped=QLabel()
        self.skipped.setTextFormat(Qt.PlainText)
        self.skipped.setWordWrap(True)
        box.addWidget(self.skipped)
        self.update_skipped()
        self.where=QLabel(str(self.folder))
        self.where.setTextFormat(Qt.PlainText)
        self.where.setWordWrap(True)
        box.addWidget(self.where)
        bar=QHBoxLayout()
        box.addLayout(bar)
        if len(images)>1:
            single=QPushButton(L('Export frame only'))
            single.setAutoDefault(False)
            single.clicked.connect(self.frame_only)
            bar.addWidget(single)
        for label,method in [(L('This export only…'),self.change),(L('Cancel'),self.reject),(L('Export files'),self.accept)]:
            b=QPushButton(label)
            b.clicked.connect(method)
            bar.addWidget(b)
            if label==L('Export files'):b.setObjectName("primary")

    def update_skipped(self):
        existing=[n for n in self.names if (self.folder/n).is_file() and not (self.folder/n).is_symlink()]
        self.skipped.setText(L('Already present and skipped: {}',", ".join(existing)) if existing else
                             L('Only missing files will be created.'))

    def frame_only(self):
        self.only_frame=True
        self.accept()

    def change(self):
        path=QFileDialog.getExistingDirectory(self,L('Destination folder'),str(self.folder))
        if path:
            self.folder=Path(path)
            self.where.setText(path)
            self.update_skipped()

