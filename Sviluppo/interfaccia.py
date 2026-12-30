from lingue import L
from PySide6.QtWidgets import QPushButton
"""Controlli e stile del pannello di lavoro di AVE."""
from functools import lru_cache
from PySide6.QtCore import Qt,QSize
from PySide6.QtGui import QIcon,QPainter,QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QComboBox,QSpinBox,QFrame,QVBoxLayout,QHBoxLayout,
    QLabel,QWidget,QSizePolicy,QSlider)

SHAPES={
"logo":"M3 19 11 4h3L6 19z M10 19l6-11 5 11h-4l-1-3h-1l-1.5 3z",
"open":"M2 19V5h7l3 3h9v3 M2 19l3-8h17l-3 8z",
"save":"M4 3h13l4 4v14H3V3z M7 3v6h9V3 M7 21v-8h10v8",
"undo":"M9 5 3 11l6 6 M3 11h11q7 0 7 8",
"refresh":"M20 5v6h-6 M20 11a8 8 0 1 0-2 7",
"redo":"M15 5l6 6-6 6 M21 11H10q-7 0-7 8",
"plugin":"M8 3v5H4v3q0 7 8 7t8-7V8h-4V3 M8 8h8 M12 18v4",
"upload":"M12 16V3 M6 9l6-6 6 6 M4 15v6h16v-6",
"hide":"M2 12Q12 -2 22 12Q12 26 2 12z M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0",
"image":"M3 4h18v16H3z M3 16l5-5 5 5 3-3 5 5 M16 8h.1",
"frame":"M3 3h18v18H3z M7 7h10v10H7z",
"signature":"M4 16 17 3l4 4L8 20l-5 1z M14 6l4 4 M13 21h8",
"rating":"M12 2l3 6 7 1-5 5 1 7-6-3-6 3 1-7-5-5 7-1z",
"extra":"M12 2v20 M2 12h20 M5 5l14 14 M5 19 19 5",
"text":"M4 8V4h16v4 M12 4v16 M8 20h8",
"layers":"M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5",
"move":"M2 12h20 M12 2v20 M5 9l-3 3 3 3 M19 9l3 3-3 3 M9 5l3-3 3 3 M9 19l3 3 3-3",
"mosaic":"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
"export":"M12 3v13 M6 10l6 6 6-6 M3 16v5h18v-5",
"up":"M5 15l7-7 7 7","down":"M5 9l7 7 7-7",
"delete":"M3 6h18 M6 6l1 15h10l1-15 M9 6V3h6v3 M10 10v7 M14 10v7",
"copy":"M8 8h13v13H8z M4 16H3V3h13v1",
"more":"M5 12h.2 M12 12h.2 M19 12h.2",
"plus":"M5 12h14 M12 5v14",
"edit":"M4 16 17 3l4 4L8 20l-5 1z M14 6l4 4"
}

@lru_cache(maxsize=128)
def icon(key,color="#c8d0df"):
    fill=color if key=="logo" else "none"
    width=3.5 if key=="more" else 1.8
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{SHAPES[key]}" fill="{fill}" stroke="{color}" stroke-width="{width}" stroke-linejoin="round" stroke-linecap="round"/></svg>'
    pix=QPixmap(48,48);pix.fill(Qt.transparent)
    p=QPainter(pix);QSvgRenderer(svg.encode()).render(p);p.end()
    return QIcon(pix)

def decorate(button,key,tip="",color="#c8d0df"):
    button.setIcon(icon(key,color))
    button.setIconSize(QSize(17,17))
    if tip:
        button.setToolTip(tip)
        button.setAccessibleName(tip)
    if not button.text():button.setFixedWidth(32)
    return button

class Combo(QComboBox):
    def __init__(self):
        super().__init__()
        self.setMinimumContentsLength(5)
        self.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
    def wheelEvent(self,e):e.ignore()

from PySide6.QtCore import QLocale,QEvent
from PySide6.QtGui import QValidator
from PySide6.QtWidgets import QDoubleSpinBox,QToolTip
import re

def commit_number(owner):
    """Apply keyboard input before actions that don't move focus, e.g. Ctrl+S."""
    field=owner.focusWidget()
    if isinstance(field,NumericEdit) and field.hasFocus():
        if not field.hasAcceptableInput():
            field.warn()
            return False
        field.interpretText()
        field.previous=field.value()
    return True

class NumericEdit:
    decimal=False
    def __init__(self,*args):
        super().__init__(*args)
        self.previous=self.value()
        self.editingFinished.connect(self.accepted_value)
        self.lineEdit().textEdited.connect(self.feedback)

    def accepted_value(self):
        self.previous=self.value()

    def focusInEvent(self,event):
        super().focusInEvent(event)
        self.previous=self.value()

    def feedback(self,*args):
        self.lineEdit().setStyleSheet("" if self.hasAcceptableInput() else "color:#ffc673;")

    def warn(self):
        QToolTip.showText(self.mapToGlobal(self.rect().bottomLeft()),
            L("Enter a value between {} and {}. Esc restores the previous value.",self.minimum(),self.maximum()),self)

    def reset_edit(self):
        self.setValue(self.previous)
        label=self.specialValueText() if self.value()==self.minimum() else ""
        self.lineEdit().setText(label or self.prefix()+self.textFromValue(self.value())+self.suffix())
        self.selectAll()
        self.feedback()
        QToolTip.hideText()

    def focusOutEvent(self,event):
        if not self.hasAcceptableInput():
            self.reset_edit()
            self.warn()
        super().focusOutEvent(event)
        self.feedback()

    def event(self,event):
        if event.type()==QEvent.KeyPress and event.key() in (Qt.Key_Tab,Qt.Key_Backtab) and not self.hasAcceptableInput():
            self.warn()
            event.accept()
            return True
        return super().event(event)

    def keyPressEvent(self,event):
        if event.key()==Qt.Key_Escape:
            self.reset_edit()
            event.accept()
            return
        if event.key() in (Qt.Key_Return,Qt.Key_Enter):
            if self.hasAcceptableInput():
                self.interpretText()
                self.selectAll()
                self.editingFinished.emit()
            else:self.warn()
            event.accept()
            return
        super().keyPressEvent(event)

    def validate(self,text,pos):
        if self.specialValueText() and text==self.specialValueText():
            return QValidator.Acceptable,text,pos
        raw=text.removeprefix(self.prefix()).removesuffix(self.suffix()).strip()
        pattern=r"-?[0-9]+(?:[.,][0-9]{1,2})?" if self.decimal else r"-?[0-9]+"
        if len(raw)<=20 and re.fullmatch(pattern,raw):
            value=float(raw.replace(",",".")) if self.decimal else int(raw)
            if self.minimum()<=value<=self.maximum():
                return QValidator.Acceptable,text,pos
        return QValidator.Intermediate,text,pos

    def wheelEvent(self,e):e.ignore()

class Number(NumericEdit,QSpinBox):
    pass

class DecimalNumber(NumericEdit,QDoubleSpinBox):
    decimal=True
    def __init__(self,*args):
        super().__init__(*args)
        self.setLocale(QLocale.c())
        self.setDecimals(2)
        self.setSingleStep(.1)

    def valueFromText(self,text):
        return super().valueFromText(text.replace(",","."))
    
class Slider(QSlider):
    def wheelEvent(self,e):e.ignore()

def line(box):
    row=QHBoxLayout();row.setSpacing(6);box.addLayout(row)
    return row

def panel(box):
    host=QWidget()
    inside=QVBoxLayout(host)
    inside.setContentsMargins(0,0,0,0);inside.setSpacing(6)
    box.addWidget(host)
    return host,inside

def heading(box,text,key):
    rule=QFrame();rule.setObjectName("rule");rule.setFixedHeight(1);box.addWidget(rule)
    row=line(box)
    pic=QLabel();pic.setPixmap(icon(key,"#74dac7").pixmap(17,17))
    row.addWidget(pic)
    title=QLabel(text);title.setObjectName("section");row.addWidget(title)
    row.addStretch()
    return row

STYLE="""
QWidget{background:#171a22;color:#e5e9f2;font:13px 'Segoe UI';selection-background-color:#336059}
QLabel{background:transparent}
QWidget#sidebar,QWidget#sidebar QWidget{background:#1d212b}
QWidget#sidebar QLabel{background:transparent}
QFrame#rule{background:#333a48}
QWidget#sidebar QFrame#rule{background:#353b48}
QLabel#section{font:600 14px 'Segoe UI';color:#f3f5fa}
QLabel#wordmark{font:700 15px 'Segoe UI';color:#f5f6fa}
QLabel#brand{color:#a7b3c8;font-size:12px}
QPushButton,QComboBox,QLineEdit,QSpinBox,QDoubleSpinBox,QPlainTextEdit,QListWidget,
QWidget#sidebar QPushButton,QWidget#sidebar QComboBox,QWidget#sidebar QSpinBox,QWidget#sidebar QListWidget{
background:#292f3c;border:1px solid #3a4150;border-radius:6px;padding:5px 8px;min-height:17px}
QPushButton,QWidget#sidebar QPushButton{font-weight:500}
QPushButton:hover,QWidget#sidebar QPushButton:hover,QComboBox:hover,QWidget#sidebar QComboBox:hover{background:#363e4e;border-color:#536076}
QPushButton:pressed,QWidget#sidebar QPushButton:pressed{background:#202631}
QPushButton#flat{background:transparent;border:1px solid transparent;color:#ccd4e3}
QPushButton#flat:hover{background:#2c3240}
QPushButton#primary,QWidget#sidebar QPushButton#primary{background:#76e1cc;color:#102624;font-weight:700;border:0;padding:11px}
QWidget#sidebar QPushButton#primary:hover{background:#90efdb}
QWidget#sidebar QPushButton#import{background:#344e50;border:1px solid #47716e;color:#b1f5e5;font-weight:600;padding:8px}
QWidget#sidebar QPushButton#import:hover{background:#406160}
QWidget#sidebar QPushButton#hide{padding:8px}
QWidget#sidebar QPushButton#dots::menu-indicator{width:0}
QWidget#sidebar QListWidget{min-height:110px;background:#161b24;padding:3px}
QListWidget::item{border-radius:4px;padding:5px 6px}
QListWidget::item:selected{background:#274844;color:#a6f4e3}
QWidget#sidebar QSpinBox{padding:5px}
QWidget#sidebar QSlider::groove:horizontal{height:4px;border-radius:2px;background:#41495a}
QWidget#sidebar QSlider::sub-page:horizontal{background:#60bcaf;border-radius:2px}
QWidget#sidebar QSlider::handle:horizontal{background:#8ee6d7;width:12px;margin:-4px 0;border-radius:6px}
QWidget#sidebar QSlider::handle:horizontal:disabled{background:#525b6a}
QScrollBar:vertical,QWidget#sidebar QScrollBar:vertical{background:transparent;width:9px}
QScrollBar::handle:vertical{background:#485164;min-height:36px;border-radius:4px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
QMenu{background:#232935;border:1px solid #384153;padding:6px}
QMenu::item{padding:7px 18px}
QMenu::item:selected{background:#32534f}
QToolTip{background:#293344;color:white;border:1px solid #506076;padding:5px}
QWidget:disabled,QWidget#sidebar QWidget:disabled{color:#8992a4}
QStatusBar{color:#abc6c5;font-size:12px}
"""


class MirrorControls(QWidget):
    def __init__(self,box,callback,L=L):
        super().__init__()
        box.addWidget(self)
        row=QHBoxLayout(self)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(5)
        row.addWidget(QLabel(L('Flip')))
        self.buttons={}
        for key,title,hint in [("flip_x",L('↔  Horiz.'),L('Swap left and right')),
                               ("flip_y",L('↕  Vert.'),L('Swap top and bottom'))]:
            btn=QPushButton(title)
            btn.setCheckable(True)
            btn.setToolTip(hint)
            btn.setAccessibleName(hint)
            btn.setStyleSheet("QPushButton:checked {background:#23544e;color:#a6fff1;border:1px solid #65dcc9;}")
            btn.clicked.connect(lambda checked,k=key:callback(k,checked))
            row.addWidget(btn,1)
            self.buttons[key]=btn

    def sync(self,active,x=False,y=False):
        self.setEnabled(active)
        self.buttons["flip_x"].setChecked(x)
        self.buttons["flip_y"].setChecked(y)
