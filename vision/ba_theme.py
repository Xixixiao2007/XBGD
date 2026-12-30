"""Qt Widgets adaptation of BA Frontend Style 3.4.0. See ba-notices.txt."""
import ctypes as C
from pathlib import Path
from time import monotonic
from PySide6.QtCore import Qt,QPointF,QEvent,QTimer,QSize
from PySide6.QtGui import QColor,QPainter,QPen,QPixmap,QPolygonF,QImage,QLinearGradient
from PySide6.QtWidgets import QApplication,QLabel,QPushButton,QWidget

ROOT=Path(__file__).resolve().parent
INK='#2D4664'
NAVY='#2D4C72'
CYAN='#72DAFF'
SKY='#EAF4FF'
GOLD='#FFD340'
WHITE='#FFFFFF'

def poly(p,color,*points):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in points]))

def paper(p,w,h):
    p.setRenderHint(QPainter.Antialiasing)
    grad=QLinearGradient(0,0,w,h)
    grad.setColorAt(0,QColor('#fbfdff'))
    grad.setColorAt(1,QColor('#d0eaff'))
    p.fillRect(0,0,w,h,grad)
    p.setPen(QPen(QColor(114,178,217,47),1))
    for x in range(0,w,32):p.drawLine(x,0,x,h)
    for y in range(0,h,32):p.drawLine(0,y,w,y)
    poly(p,'#52ffffff',(0,h-170),(w,h-420),(w,h-350),(0,h-115))
    poly(p,'#4672daff',(w,h-285),(w,h),(w-170,h))
    poly(p,'#66ffffff',(w-97,h),(w,h-165),(w,h))
    p.fillRect(0,0,w,81,QColor(255,255,255,238))
    poly(p,SKY,(w-305,0),(w,0),(w,81),(w-352,81))
    p.fillRect(0,81,w,2,QColor('#c0d9ed'))
    p.fillRect(0,81,192,3,QColor('#FFEE00'))

class Brand(QLabel):
    def __init__(self):
        super().__init__()
        self.setAccessibleName('星屿手记')
        self.setPixmap(QPixmap(str(ROOT/'xingyu.png')))
        self.setScaledContents(True)
        self.setFixedSize(146,80)

class Action(QPushButton):
    def sizeHint(self):
        m=self.fontMetrics()
        return QSize(m.horizontalAdvance(self.text())+36,max(40,m.height()+15))
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        main=self.property('primary')
        color=GOLD if main else CYAN if self.underMouse() else SKY
        w,h=self.width(),self.height()
        if self.isDown():
            p.translate(w*.025,h*.025);p.scale(.95,.95)
        poly(p,'#446185a3',(8,4),(w,4),(w-7,h),(1,h))
        poly(p,NAVY if self.hasFocus() else '#a1c5df',(7,0),(w,0),(w-7,h-3),(0,h-3))
        poly(p,color,(8,1),(w-2,1),(w-8,h-4),(2,h-4))
        poly(p,'#58ffffff',(8,1),(w-3,1),(w-16,10),(7,10))
        poly(p,'#35ffffff',(w-26,2),(w-12,2),(w-27,h-5),(w-41,h-5))
        if not self.isEnabled():p.setOpacity(.46)
        p.setPen(QColor(INK))
        p.drawText(self.rect().adjusted(0,0,0,-3),Qt.AlignCenter,self.text())
        p.end()

class PanelFX(QWidget):
    """Only observe real presses inside the assistant. No input injection or OS hooks."""
    def __init__(self,parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.hide()
        self.timer=QTimer(self,interval=24)
        self.timer.timeout.connect(self.animate)
        self.handle=C.c_void_p()
        self.dll=C.CDLL(str(ROOT/'ba_clickfx_c.dll'))
        dll=self.dll
        ptr,ii,dd,sz=C.c_void_p,C.c_int32,C.c_double,C.c_size_t
        dll.bafx_create.argtypes=[ptr,C.POINTER(ptr)]
        dll.bafx_destroy.argtypes=[ptr];dll.bafx_destroy.restype=None
        dll.bafx_resize.argtypes=[ptr,ii,ii,dd]
        dll.bafx_pointer.argtypes=[ptr,ii,ii,dd,dd,dd]
        dll.bafx_render_rgba8.argtypes=[ptr,dd,ptr,sz,sz]
        dll.bafx_active.argtypes=[ptr]
        dll.bafx_clear.argtypes=[ptr]
        if dll.bafx_abi_version()!=1 or dll.bafx_create(None,C.byref(self.handle))!=0:return
        self.setFixedSize(328,328)
        self.img=QImage(self.size(),QImage.Format_RGBA8888_Premultiplied)
        self.buf=(C.c_ubyte*self.img.sizeInBytes()).from_buffer(self.img.bits())
        dll.bafx_resize(self.handle,self.width(),self.height(),1.)
        self.destroyed.connect(lambda *_,h=self.handle,lib=dll:lib.bafx_destroy(h))
        QApplication.instance().installEventFilter(self)

    def eventFilter(self,obj,event):
        if (event.type() in (QEvent.MouseButtonPress,QEvent.MouseButtonDblClick)
            and isinstance(obj,QWidget) and obj.window() is self.parentWidget()
            and event.button()==Qt.LeftButton and self.parentWidget().fx_toggle.isChecked()):
            pt=obj.mapTo(self.parentWidget(),event.position().toPoint())
            now=monotonic()*1000
            if now-getattr(self,'last',-100)>20:
                self.last=now
                self.move(pt.x()-164,pt.y()-164)
                self.dll.bafx_clear(self.handle)
                for action in (0,2):
                    self.dll.bafx_pointer(self.handle,action,1,164,164,now)
                self.animate()
                self.raise_();self.show();self.timer.start()
        return False

    def animate(self):
        if (not self.parentWidget().isVisible() or not self.parentWidget().fx_toggle.isChecked()
            or not self.dll.bafx_active(self.handle) or monotonic()*1000-self.last>1800):
            self.timer.stop();self.hide();return
        self.dll.bafx_render_rgba8(self.handle,monotonic()*1000,self.buf,len(self.buf),self.img.bytesPerLine())
        self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Screen)
        p.drawImage(0,0,self.img)
        p.end()

style="""
QWidget{font:15px 'Microsoft YaHei UI';color:#2D4664}
QDialog,QMessageBox{background:#F8F8F8}
QLabel,QCheckBox,QTabWidget,QTabBar{background:transparent}
QLabel#badge{font-weight:700;color:#2D4C72;padding:0 10px}
QLabel#hint{color:#466397;font-size:14px}
QLabel#guide{background:white;border-left:6px solid #72DAFF;padding:7px 12px;font:bold 16px 'Microsoft YaHei UI'}
QLabel#scene{font-size:20px;font-weight:bold;color:#2D4C72}
QLabel#status{font-size:14px;color:#2D4C72;background:#ccffffff;border-left:4px solid #FFD340;padding:4px 9px}
QPushButton{font-weight:bold;color:#2D4664;padding:6px 10px;background:#72DAFF;border:1px solid #acd2ed;border-radius:4px}
QCheckBox{spacing:5px}
QCheckBox::indicator{width:17px;height:17px;border:2px solid #8eb4d6;border-radius:4px;background:white}
QCheckBox::indicator:checked{background:#72DAFF;border:3px solid #2D4C72;width:15px;height:15px}
QCheckBox::indicator:hover{border-color:#269ede}
QLineEdit,QSpinBox,QComboBox,QListWidget,QTableWidget{background:white;border:1px solid #bad6ea;border-radius:6px;padding:6px;selection-background-color:#b6efff;selection-color:#2D4664}
QComboBox{font-weight:600;padding:6px 10px}
QLineEdit:focus,QSpinBox:focus,QComboBox:focus{border-color:#1b9de2}
QListWidget{background:#edf6fe;border:none;padding:4px;outline:none}
QListWidget::item{background:white;padding:7px 10px;border-left:4px solid #a0def6;border-bottom:3px solid #edf6fe}
QListWidget::item:hover{background:#f7fcff;border-left-color:#FFD340}
QListWidget::item:selected{background:#c0f1ff;color:#2D4664;border-left-color:#2D4C72}
QTabWidget::pane{border:1px solid #cce1f3;background:#faffffff;border-radius:7px}
QTabBar::tab{font:bold 16px 'Microsoft YaHei UI';border:0;margin-right:4px;padding:7px 19px;background:#EAF4FF;color:#466397;border-bottom:3px solid transparent;border-top-left-radius:5px;border-top-right-radius:5px}
QTabBar::tab:hover{background:white}
QTabBar::tab:selected{background:#72DAFF;color:#2D4664;border-bottom:3px solid #FFEE00}
QScrollBar:vertical{width:10px;background:#EAF4FF}
QScrollBar::handle:vertical{min-height:30px;background:#94bfdc;border-radius:4px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}
QToolTip{color:#2D4664;background:white;border:1px solid #72DAFF;padding:4px}
"""

