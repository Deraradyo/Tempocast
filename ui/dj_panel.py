
import datetime
import os
import random as _random
import threading
import time

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QCheckBox, QGroupBox, QListWidget, QListWidgetItem, QFileDialog,
    QSplitter, QMessageBox, QFrame, QSlider, QAbstractItemView, QApplication,
    QComboBox, QScrollArea, QProgressBar, QStackedWidget, QDialog, QGridLayout
)
from PyQt5.QtCore import (Qt, QTimer, QThread, pyqtSignal, QEvent, QMimeData,
                          QPoint, QRectF)
from PyQt5.QtGui import (QFont, QColor, QPalette, QPainter, QLinearGradient,
                         QBrush, QPen, QDrag, QPixmap)

from core.broadcast_connection import BroadcastConnection
from core.broadcast_connection import fetch_listener_count
from core.dj_engine import DJEngine
from core.tom_bot import TomBot
from core import dj_kutusu as _dj_kutusu
from core.app_paths import data_dir, resource_path, SURUM_ADI
from ui.dj_settings import _load_dj_config, _save_dj_config, DjSettingsDialog, IrcSettingsDialog
from ui.dj_theme import (
    theme_qss, palette, save_theme, load_theme, metin_rengi, aktif_tema,
    tema_cevir, BgPane, DragBar, gold_pixmap, TEMA_SECENEKLERI, _tik_qss,
)

CONFIG_PATH = None

_TOM_KADIN_ISIMLERI = (
    "ayse", "fatma", "zeynep", "elif", "emine", "hatice", "merve", "selin",
    "didem", "esra", "busra", "tugba", "hulya", "nur", "aleyna", "nazmin",
    "gulay", "sevilay", "sultan", "zehra", "melis", "melisa", "irem", "ebru",
    "ozge", "aysun", "gulsum", "sevgi", "canan", "dilek", "yasemin", "yesim",
    "sibel", "gulsah", "sevda", "ozlem", "nalan", "nevin", "necla", "meryem",
    "asli", "selma", "sude", "ecrin", "beyza", "ece", "ilayda", "sena",
    "ahsen", "ravza", "neslihan", "hande", "gizem", "funda", "ceren",
    "gulden", "leyla", "melek", "beren", "derya", "deniz", "pinar",
    "burcu", "cagla", "damla", "elvan", "gonca", "hilal", "isil", "ipek",
    "kubra", "mine", "nazan", "selda", "serap", "sema", "tugce", "yaprak",
    "zelis", "begum", "eslem", "nazli", "kadriye",
)
_TOM_KADIN_TERIMLERI = ("kiz", "bayan", "lady", "miss", "hanim")


def _tom_hitap(nick):
    n = (nick or "").lower()
    if any(k in n for k in _TOM_KADIN_TERIMLERI):
        return "hanimefendi"
    if any(k in n for k in _TOM_KADIN_ISIMLERI):
        return "hanimefendi"
    return "beyefendi"


def _save_qss():
    t = palette()
    return (
        "QMessageBox {"
        " background-color: %s;"
        " border: 1px solid %s;"
        " border-radius: 12px;"
        "}"
        "QMessageBox QLabel {"
        " color: %s;"
        " font-size: 15px;"
        " background: transparent;"
        "}" % (t["card"], t["border"], t["text"]))


def _save_btn_qss(renk, hover, kenar):
    return (
        "QPushButton {"
        " background-color: %s;"
        " color: %s;"
        " border: 1px solid %s;"
        " border-radius: 9px;"
        " padding: 9px 22px;"
        " font-size: 15px;"
        " font-weight: 600;"
        " min-width: 120px;"
        "}"
        "QPushButton:hover { background-color: %s; color: %s; }"
        "QPushButton:pressed { background-color: %s; color: %s; }"
        % (renk, metin_rengi(renk), kenar, hover, metin_rengi(hover),
           kenar, metin_rengi(kenar)))


def _fmt_time(seconds):
    s = max(0, int(round(seconds)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h > 0:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m}:{sec:02d}"


def _hr_btn(text, obj="accentBtn"):
    b = QPushButton(text)
    b.setObjectName(obj)
    b.setCursor(Qt.PointingHandCursor)
    return b


_ISTEK_INDIRILDI = [
    ("\x02\u2b50 \x0306{n} \x0303istek indi, listeye eklendi "
     "\x0305s\u0131ra: {s}\x0f \U0001F3B5"),
]


class ReorderList(QListWidget):

    def __init__(self, reorder_cb, parent=None,
                 drag_mark=None, drop_handler=None):
        super().__init__(parent)
        self._reorder_cb = reorder_cb
        self._drag_mark = drag_mark
        self._drop_handler = drop_handler
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setAcceptDrops(True)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setDragEnabled(True)

    def startDrag(self, actions):
        if self._drag_mark:
            item = self.currentItem()
            if item is None and self.selectedItems():
                item = self.selectedItems()[0]
            if item is not None:
                drag = QDrag(self)
                mime = QMimeData()
                mime.setData("x-djpanel/source", self._drag_mark.encode("utf-8"))
                path = item.data(Qt.UserRole)
                if path:
                    mime.setData("x-djpanel/path",
                                 str(path).encode("utf-8"))
                drag.setMimeData(mime)
                drag.exec_(Qt.CopyAction | Qt.MoveAction)
                return
        super().startDrag(actions)

    def _external_allowed(self, event):
        if not self._drop_handler or event.source() is self:
            return False
        md = event.mimeData()
        return md.hasUrls() or md.hasFormat("x-djpanel/source")

    def dragEnterEvent(self, event):
        if self._external_allowed(event):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if self._external_allowed(event):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event):
        md = event.mimeData()
        if (self._drop_handler and event.source() is not self
                and md.hasFormat("x-djpanel/source")):
            path = None
            if md.hasFormat("x-djpanel/path"):
                try:
                    path = bytes(md.data("x-djpanel/path")).decode("utf-8")
                except Exception:
                    path = None
            event.accept()
            self._drop_handler(source=path)
            return
        if (self._drop_handler and event.source() is None
                and md.hasUrls()):
            urls = [u.toLocalFile() for u in md.urls()]
            event.accept()
            self._drop_handler(urls=urls)
            return
        if event.source() is self:
            pos = event.pos()
            item = self.itemAt(QPoint(int(pos.x()), int(pos.y())))
            old_row = self.currentRow()
            if item is not None:
                new_row = self.indexFromItem(item).row()
            else:
                new_row = self.count() - 1
            event.accept()
            if old_row >= 0 and old_row != new_row:
                self._reorder_cb(old_row, new_row)
            return
        super().dropEvent(event)
        event.accept()


LIST_TEXT = "#FFF4D6"
LIST_ALT = "#B8860B"


class CardDragBar(QFrame):

    def __init__(self, title, card):
        super().__init__(card)
        self._card = card
        self._drag_pos = None
        self.setObjectName("barCard")
        self.setFixedHeight(36)
        self.setCursor(Qt.OpenHandCursor)
        t = palette()
        self.setStyleSheet(
            f"QFrame#barCard {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            f" stop:0 {t['accent']}, stop:1 {t['accent2']}); border:none;"
            f" border-top-left-radius:11px; border-top-right-radius:11px; }}")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 5, 0)
        lay.setSpacing(6)
        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet(
            "font-size:14px;font-weight:bold;color:white;background:transparent;"
            "border:none;")
        lay.addWidget(self.title_lbl)
        lay.addStretch(1)

    def add_buttons(self, buttons):
        for b in buttons:
            self.layout().addWidget(b, 0, Qt.AlignRight)

    def repaint_gradient(self):
        t = palette()
        self.setStyleSheet(
            f"QFrame#barCard {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            f" stop:0 {t['accent']}, stop:1 {t['accent2']}); border:none;"
            f" border-top-left-radius:11px; border-top-right-radius:11px; }}")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            card = self._card
            desk = card.parentWidget()
            if desk is not None:
                self._drag_pos = e.globalPos() - desk.mapToGlobal(card.pos())
            else:
                self._drag_pos = e.globalPos() - card.pos()
            self.setCursor(Qt.ClosedHandCursor)
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            card = self._card
            desk = card.parentWidget()
            if desk is not None:
                np = desk.mapFromGlobal(e.globalPos() - self._drag_pos)
                if isinstance(desk, DeskWidget):
                    np.setX(max(0, min(np.x(), desk.width() - card.width())))
                    np.setY(max(0, min(np.y(), desk.height() - card.height())))
                card.raise_()
                card.move(np)
            else:
                card.move(e.globalPos() - self._drag_pos)
            e.accept()

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
        self.setCursor(Qt.OpenHandCursor)
        save = getattr(getattr(self._card, "_panel", None), "_save_card_layout", None)
        if save:
            save()


class DeskWidget(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        for c in self.findChildren(PanelCard):
            if c.isVisible():
                x = max(0, min(c.x(), self.width() - c.width()))
                y = max(0, min(c.y(), self.height() - c.height()))
                if (x, y) != (c.x(), c.y()):
                    c.move(x, y)
                maxh = self.height() - y
                if maxh < c.minimumHeight():
                    c.move(x, max(0, self.height() - c.minimumHeight()))
                    maxh = c.minimumHeight()
                if c.height() > maxh:
                    c.resize(c.width(), maxh)


class PanelCard(QFrame):

    def __init__(self, desk, title, size, minsize):
        super().__init__(desk)
        self.setObjectName("panelCard")
        self.setFrameShape(QFrame.NoFrame)
        self.setMinimumSize(*minsize)
        self.resize(*size)
        self._bar = CardDragBar(title, self)
        body = QWidget()
        body.setAttribute(Qt.WA_StyledBackground, True)
        self.body_layout = QVBoxLayout(body)
        self.body_layout.setContentsMargins(10, 6, 10, 8)
        self.body_layout.setSpacing(5)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._bar)
        root.addWidget(body, 1)
        self._bar.add_buttons(self.header_buttons())
        self._add_resize_handles()

    def header_buttons(self):
        close_btn = _dot_btn("X", "Kart\u0131 gizle")
        close_btn.clicked.connect(self.hide)
        return [close_btn]

    def repaint_bar(self):
        self._bar.repaint_gradient()

    def _add_resize_handles(self):
        self._rs_l = CardResizeHandle(self, "l")
        self._rs_r = CardResizeHandle(self, "r")
        self._rs_t = CardResizeHandle(self, "t")
        self._rs_b = CardResizeHandle(self, "b")
        self._rs_tl = CardResizeHandle(self, "tl")
        self._rs_tr = CardResizeHandle(self, "tr")
        self._rs_bl = CardResizeHandle(self, "bl")
        self._rs_br = CardResizeHandle(self, "br")
        self._update_resize_handles()
        for h in (self._rs_l, self._rs_r, self._rs_t, self._rs_b,
                  self._rs_tl, self._rs_tr, self._rs_bl, self._rs_br):
            h.raise_()

    def _update_resize_handles(self):
        w, h = self.width(), self.height()
        eh = 5
        ch = 14
        if hasattr(self, "_rs_l"):
            self._rs_l.setGeometry(0, ch, eh, max(1, h - 2 * ch))
        if hasattr(self, "_rs_r"):
            self._rs_r.setGeometry(max(0, w - eh), ch, eh, max(1, h - 2 * ch))
        if hasattr(self, "_rs_t"):
            self._rs_t.setGeometry(ch, 0, max(1, w - 2 * ch), eh)
        if hasattr(self, "_rs_b"):
            self._rs_b.setGeometry(ch, max(0, h - eh), max(1, w - 2 * ch), eh)
        if hasattr(self, "_rs_tl"):
            self._rs_tl.setGeometry(0, 0, ch, ch)
        if hasattr(self, "_rs_tr"):
            self._rs_tr.setGeometry(max(0, w - ch), 0, ch, ch)
        if hasattr(self, "_rs_bl"):
            self._rs_bl.setGeometry(0, max(0, h - ch), ch, ch)
        if hasattr(self, "_rs_br"):
            self._rs_br.setGeometry(max(0, w - ch), max(0, h - ch), ch, ch)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._update_resize_handles()


class CardResizeHandle(QWidget):

    _CURSORS = {
        "l": Qt.SizeHorCursor, "r": Qt.SizeHorCursor,
        "t": Qt.SizeVerCursor, "b": Qt.SizeVerCursor,
        "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
        "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
    }

    def __init__(self, card, mode):
        super().__init__(card)
        self._card = card
        self._mode = mode
        self._g0 = None
        self._s0 = None
        self._p0 = None
        self.setCursor(self._CURSORS.get(mode, Qt.ArrowCursor))
        self.setToolTip("Kenari surukleyerek boyutlandir")
        self.setStyleSheet(
            "CardResizeHandle { background:rgba(184, 134, 11, 0);"
            " border:none; }")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._g0 = e.globalPos()
            self._s0 = (self._card.width(), self._card.height())
            self._p0 = (self._card.x(), self._card.y())
            e.accept()

    def mouseMoveEvent(self, e):
        if self._g0 is None or not (e.buttons() & Qt.LeftButton):
            return
        dx = e.globalPos().x() - self._g0.x()
        dy = e.globalPos().y() - self._g0.y()
        c = self._card
        desk = c.parentWidget()
        ox, oy = self._p0
        ow, oh = self._s0
        nw, nh = ow, oh
        nx, ny = ox, oy
        m = self._mode
        if "r" in m:
            nw = ow + dx
        if "l" in m:
            nw = ow - dx
        if "b" in m:
            nh = oh + dy
        if "t" in m:
            nh = oh - dy
        nw = max(c.minimumWidth(), int(nw))
        nh = max(c.minimumHeight(), int(nh))
        if "l" in m:
            nx = ox + (ow - nw)
        if "t" in m:
            ny = oy + (oh - nh)
        if desk is not None:
            dw, dh = desk.width(), desk.height()
            if nx < 0:
                nw = max(c.minimumWidth(), nw + nx)
                nx = 0
            if ny < 0:
                nh = max(c.minimumHeight(), nh + ny)
                ny = 0
            if nx + nw > dw:
                nw = max(c.minimumWidth(), dw - nx)
            if ny + nh > dh:
                nh = max(c.minimumHeight(), dh - ny)
        c.setGeometry(int(nx), int(ny), int(nw), int(nh))
        e.accept()

    def mouseReleaseEvent(self, e):
        self._g0 = None
        self._s0 = None
        self._p0 = None
        save = getattr(getattr(self._card, "_panel", None), "_save_card_layout", None)
        if save:
            save()


class NowPlayingLabel(QLabel):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setText("Henuz sarki calmiyor")
        self.setStyleSheet(
            "color:#F3D27A; font-size:20px; font-weight:bold; "
            "background:transparent;")

    def set_song(self, title):
        t = palette()
        if title:
            self.setText("\u266a " + title)
            self.setStyleSheet(
                "color:%s; font-size:20px; font-weight:bold; "
                "background:transparent;" % t["text"])
        else:
            self.setText("Henuz sarki calmiyor")
            self.setStyleSheet(
                "color:%s; font-size:20px; font-weight:bold; "
                "background:transparent;" % t["sub"])


class LevelMeter(QWidget):

    SEG = 12
    GREEN_TOP = 0.6
    YELLOW_TOP = 0.82

    def __init__(self, label, color="#E8892B", parent=None):
        super().__init__(parent)
        self._label = label
        self._color = color
        self._value = 0.0
        self._peak = 0.0
        self._effect = 0.0
        self.setMinimumWidth(42)
        self.setMinimumHeight(96)

    def set_base_color(self, color):
        if color and color != self._color:
            self._color = color
            self.update()

    def set_effect(self, v):
        v = max(0.0, min(1.0, float(v)))
        if v != self._effect:
            self._effect = v
            self.update()

    def setValue(self, v):
        v = max(0.0, min(1.0, float(v)))
        self._value = v
        if v >= self._peak:
            self._peak = v
        else:
            self._peak = max(v, self._peak - 0.02)
        self.update()

    def _seg_color(self, i, frac):
        t = palette()
        base = i / float(self.SEG)
        if self._effect > 0.02:
            pal = [t["danger"], t["list_sel"], t["accent"], t["accent"],
                   t["green"], t["green"], t["list_sel"], t["accent"]]
            c = QColor(pal[(i + int(self._effect * 40)) % len(pal)])
            if frac >= 1.0:
                return c.lighter(180)
            if frac <= 0.0:
                return QColor(t["card"])
            dim = int(255 * (0.55 + 0.45 * max(frac, self._effect)))
        else:
            if base > self.YELLOW_TOP:
                c = QColor(t["danger"])
            elif base > self.GREEN_TOP:
                c = QColor(t["list_hover"])
            elif base > 0.32:
                c = QColor(t["card2"])
            elif base > 0.16:
                c = QColor(t["list_hover"])
            else:
                rol = {
                    "#E8892B": t["danger"],
                    "#D4AF37": t["accent"],
                    "#5BD6A0": t["green"],
                    "#B8860B": t["muted"],
                    "#F3D27A": t["sub"],
                }.get(str(self._color).upper(), self._color)
                c = QColor(rol)
            if frac >= 1.0:
                return c.lighter(160)
            if frac <= 0.0:
                return QColor(t["list_hover"])
            dim = int(255 * (0.60 + 0.40 * frac))
        return QColor(
            max(30, c.red() * dim // 255),
            max(30, c.green() * dim // 255),
            max(30, c.blue() * dim // 255))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        h = self.height()
        bar_w = max(8, int(w * 0.45))
        x = (w - bar_w) // 2
        gap = 3
        seg_h = (h - (self.SEG * gap) - 24) / self.SEG
        if seg_h < 4:
            seg_h = 4
        top_y = 24
        lit = self._value * self.SEG
        for i in range(self.SEG):
            y = top_y + i * (seg_h + gap)
            frac = min(1.0, max(0.0, lit - i))
            p.setPen(Qt.NoPen)
            p.setBrush(self._seg_color(i, frac))
            p.drawRoundedRect(x, int(y), bar_w, int(seg_h), 2, 2)
        pk_y = top_y + int(min(1.0, self._peak) * (self.SEG - 1) * (seg_h + gap))
        _t = palette()
        p.setBrush(QColor(_t["text"]))
        p.setPen(QPen(QColor(_t["accent"]), 1))
        p.drawRoundedRect(x - 2, pk_y - 2, bar_w + 4, int(seg_h) + 4, 2, 2)
        p.setPen(QColor(_t["text"]))
        font = p.font()
        font.setBold(True)
        font.setPointSize(10)
        p.setFont(font)
        p.drawText(self.rect().adjusted(0, h - 22, 0, 0), Qt.AlignCenter, self._label)
        p.end()


class VoiceScope(QWidget):

    BARS = 30

    def __init__(self, parent=None):
        super().__init__(parent)
        self._talking = False
        self._music_level = 0.0
        self._mic_level = 0.0
        self._phase = 0
        self._sm = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(50)
        self.setMinimumHeight(52)
        self.setMinimumWidth(150)
        self.setSizePolicy(self.sizePolicy().Expanding,
                           self.sizePolicy().Preferred)

    def _tick(self):
        active = self._talking or self._music_level > 0.003 or self._mic_level > 0.003
        if active:
            self._phase = (self._phase + 1) % 360
        self.update()

    def set_talking(self, talking):
        self._talking = bool(talking)

    def set_level(self, level):
        self._sm = max(level, self._sm * 0.75)
        self._music_level = level

    def set_mic_level(self, level):
        self._mic_level = max(0.0, min(1.0, float(level)))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        h = self.height()
        import math
        _p = palette()
        altin = aktif_tema() == "Altin Kral"
        konus = QColor(_p["accent"])
        parlak = QColor(_p["accent2"])
        renkler = (
            QColor(_p["accent2"]),
            QColor(_p["green"]),
            QColor(_p["yellow"]),
            QColor(_p["danger"]),
            QColor(_p["muted"]),
        )
        eski_renkler = ((34, 211, 238), (74, 222, 128), (253, 224, 71),
                        (251, 146, 60), (248, 113, 113))
        bw = max(3, w // self.BARS - 2)
        gap = 3
        base_h = 10 + self._sm * (h - 26)
        for i in range(self.BARS):
            x = int(i * (bw + gap))
            wave = 0.5 + 0.5 * math.sin((self._phase * 2 + i * (360 / self.BARS)) / 57.3)
            mh = base_h * (0.55 + 0.45 * wave)
            taper = 0.35 + 0.65 * math.sin(math.pi * i / (self.BARS - 1))
            mh *= taper
            mh = max(mh, self._mic_level * (h - 26) * (0.5 + 0.5 * wave) * taper)

            lvl = mh / max(1, (h - 26))
            frac = min(1.0, lvl)
            if self._talking or self._mic_level > 0.02:
                if altin:
                    c = QColor(
                        int(254 - 15 * lvl),
                        int(202 - 134 * lvl),
                        int(33 + 35 * lvl))
                else:
                    c = QColor(
                        int(konus.red() + (parlak.red() - konus.red()) * lvl),
                        int(konus.green() + (parlak.green() - konus.green()) * lvl),
                        int(konus.blue() + (parlak.blue() - konus.blue()) * lvl))
            else:
                if altin:
                    r, g, b = eski_renkler[i % len(eski_renkler)]
                    c = QColor(r, g, b)
                else:
                    c = renkler[i % len(renkler)]
                k = 0.55 + 0.45 * frac
                c = QColor(int(c.red() * k), int(c.green() * k), int(c.blue() * k))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(c))
            rect_h = max(3, int(mh))
            y = h - 4 - rect_h
            p.drawRoundedRect(int(x), int(y), bw, rect_h, 2, 2)
        p.end()


class SpeakingIndicator(QWidget):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(72)
        self._talking = False
        self._phase = 0
        self._talking_set_log = False
        self._label = QLabel("", self)
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setStyleSheet(
            "color:#FFF4D6;font-size:18px;font-weight:bold;")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.addWidget(self._label)
        self._apply_style()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(160)

    def _apply_style(self):
        t = palette()
        if self._talking:
            zemin = t["green"]
            self.setStyleSheet(
                "QWidget { background-color:%s; border:1px solid %s;"
                " border-radius:9px; }" % (zemin, t["list_sel"]))
        else:
            zemin = t["card"]
            self.setStyleSheet(
                "QWidget { background-color:%s; border:1px solid %s;"
                " border-radius:9px; }" % (zemin, t["list_hover"]))
        self._label.setStyleSheet(
            "color:%s;font-size:18px;font-weight:bold;"
            % metin_rengi(zemin, t["card2"], t["text"]))

    def set_talking(self, talking):
        if talking != self._talking:
            self._talking = talking
            self._phase = 0
            self._apply_style()

    def _tick(self):
        if self._talking:
            p = self._phase % 6
            self._phase += 1
            if p == 0:
                self._label.setText("DJ KONUSUYOR \u25cf")
            elif p == 3:
                self._label.setText("DJ KONUSUYOR...")
        else:
            self._label.setText("")


class MixerCard(PanelCard):

    def __init__(self, desk, panel):
        super().__init__(desk, "DJ M\u0130KSER", (420, 460), (380, 260))
        self._panel = panel

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            "QScrollArea { border:none; background:transparent; }")
        inner = QWidget()
        inner.setAttribute(Qt.WA_StyledBackground, True)
        bl = QVBoxLayout(inner)
        bl.setContentsMargins(12, 4, 12, 6)
        bl.setSpacing(8)

        head = QHBoxLayout()
        head.addStretch(1)
        self.live_dot = QLabel("\u25cf YAYIN")
        self.live_dot.setStyleSheet(
            "color:#E8892B;font-size:15px;font-weight:bold;background:transparent;")
        head.addWidget(self.live_dot)
        bl.addLayout(head)

        self.scope = VoiceScope()
        self.scope.setMinimumHeight(52)
        self.scope.setMaximumHeight(100)
        bl.addWidget(self.scope)

        met = QHBoxLayout()
        met.setSpacing(8)
        self.mic_meter = LevelMeter("M\u0130K", color="#E8892B")
        self.music_meter = LevelMeter("MUZ\u0130K", color="#D4AF37")
        self.out_meter = LevelMeter("YAYIN", color="#D4AF37")
        met.addWidget(self.mic_meter, 1)
        met.addWidget(self.music_meter, 1)
        met.addWidget(self.out_meter, 1)
        self.speak_ind = SpeakingIndicator()
        self.speak_ind.setMinimumHeight(56)
        self.speak_ind.setMaximumHeight(84)
        self.speak_ind.setMinimumWidth(150)
        met.addWidget(self.speak_ind)
        bl.addLayout(met)

        self.mic_area = QFrame()
        self.mic_area.setStyleSheet(
            "QFrame { background-color: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 rgba(74, 53, 7, 235), stop:1 rgba(33, 23, 3, 235));"
            " border: 1px solid #E8892B; border-radius: 12px; }")
        ml = QVBoxLayout(self.mic_area)
        ml.setContentsMargins(12, 9, 12, 9)
        ml.setSpacing(7)

        self.ptt_btn = QPushButton("M\u0130KROFON  \U0001f3a4\nbas\u0131l\u0131 tut")
        self.ptt_btn.setObjectName("pttBtn")
        self.ptt_btn.setCheckable(True)
        self.ptt_btn.setMinimumHeight(46)
        self.ptt_btn.setMaximumHeight(56)
        self.ptt_btn.setStyleSheet(
            "QPushButton#pttBtn { background-color:#E8892B; border:3px solid #E8892B;"
            " border-radius:14px; color:white; font-size:16px; font-weight:bold; }"
            "QPushButton#pttBtn:hover { background-color:#E8892B; }"
            "QPushButton#pttBtn:checked { background-color:#5BD6A0;"
            " border-color:#2E7D5B; color:white; }"
            "QPushButton#pttBtn:checked:hover { background-color:#5BD6A0; }")
        self.ptt_btn.toggled.connect(self._ptt_cb)
        ml.addWidget(self.ptt_btn)

        ctrl = QHBoxLayout()
        ctrl.setSpacing(8)
        self.auto_mic_check = QCheckBox("Oto Mik")
        self.auto_mic_check.setToolTip("Konustukca muzik seviyesini otomatik alcaltir,"
                                       " DJ sesi one cikar")
        self.auto_mic_check.toggled.connect(self._auto_mic_cb)
        ctrl.addWidget(self.auto_mic_check)
        mik_lbl = QLabel("Mik:")
        mik_lbl.setStyleSheet("color:#FFF4D6;font-weight:bold;")
        ctrl.addWidget(mik_lbl)
        self.mic_vol_slider = QSlider(Qt.Horizontal)
        self.mic_vol_slider.setRange(0, 100)
        self.mic_vol_slider.setValue(100)
        self.mic_vol_slider.setMinimumWidth(80)
        self.mic_vol_slider.setMinimumHeight(24)
        self.mic_vol_slider.valueChanged.connect(self._mic_vol_cb)
        ctrl.addWidget(self.mic_vol_slider, 1)
        self.mic_vol_value = QLabel("100%")
        self.mic_vol_value.setMinimumWidth(42)
        self.mic_vol_value.setStyleSheet("color:#5BD6A0;font-weight:bold;"
                                         "background:transparent;")
        ctrl.addWidget(self.mic_vol_value)
        ml.addLayout(ctrl)

        boost = QHBoxLayout()
        boost.setSpacing(8)
        boost_lbl = QLabel("Ses Boost:")
        boost_lbl.setStyleSheet("color:#FFF4D6;font-weight:bold;")
        boost.addWidget(boost_lbl)
        self.boost_slider = QSlider(Qt.Horizontal)
        self.boost_slider.setRange(0, 30)
        self.boost_slider.setValue(18)
        self.boost_slider.setMinimumWidth(80)
        self.boost_slider.setToolTip("DJ sesine yayina giderken ek dB kazanci")
        self.boost_slider.valueChanged.connect(self._boost_cb)
        boost.addWidget(self.boost_slider, 1)
        self.boost_value = QLabel("18 dB")
        self.boost_value.setMinimumWidth(42)
        self.boost_value.setStyleSheet("color:#D4AF37;font-weight:bold;"
                                       "background:transparent;")
        boost.addWidget(self.boost_value)
        ml.addLayout(boost)

        self.cihaz_lbl = QLabel("Ses cihazı algılanıyor...")
        self.cihaz_lbl.setStyleSheet(
            f"color:{palette()['sub']};font-size:13px;font-weight:bold;"
            "background:transparent;")
        self.cihaz_lbl.setToolTip(
            "Kulaklık takılırsa lokal dinleme açılır, hoparlörde yankı önleme "
            "için kapanır.")
        ml.addWidget(self.cihaz_lbl)

        temiz_satir = QHBoxLayout()
        temiz_satir.setSpacing(8)
        self.temiz_ses_check = QCheckBox("Temiz ses (gürültü engelleme)")
        self.temiz_ses_check.setChecked(True)
        self.temiz_ses_check.setStyleSheet(
            f"QCheckBox {{ color:{palette()['sub']}; font-size:13px;"
            " font-weight:bold; spacing:6px; }")
        self.temiz_ses_check.setToolTip(
            "Spektral gürültü engelleme + otomatik seviye + yumuşak limiter.")
        self.temiz_ses_check.toggled.connect(self._temiz_ses_cb)
        temiz_satir.addWidget(self.temiz_ses_check)
        self.cihaz_auto_check = QCheckBox("Cihazı otomatik algıla")
        self.cihaz_auto_check.setChecked(True)
        self.cihaz_auto_check.setStyleSheet(
            f"QCheckBox {{ color:{palette()['sub']}; font-size:13px;"
            " font-weight:bold; spacing:6px; }")
        self.cihaz_auto_check.setToolTip(
            "Kulaklık tak-çıkar ve hoparlör algılamasını etkinleştirir.")
        self.cihaz_auto_check.toggled.connect(self._cihaz_auto_cb)
        temiz_satir.addWidget(self.cihaz_auto_check)
        ml.addLayout(temiz_satir)
        bl.addWidget(self.mic_area)
        bl.addStretch(1)

        scroll.setWidget(inner)
        self.body_layout.addWidget(scroll)

    def _ptt_cb(self, checked):
        if hasattr(self, "_ptt_handler"):
            self._ptt_handler(checked)

    def _auto_mic_cb(self, v):
        if hasattr(self, "_auto_mic_handler"):
            self._auto_mic_handler(v)

    def _mic_vol_cb(self, v):
        if hasattr(self, "_mic_vol_handler"):
            self._mic_vol_handler(v)

    def _boost_cb(self, v):
        if hasattr(self, "_boost_handler"):
            self._boost_handler(v)

    def _temiz_ses_cb(self, v):
        if hasattr(self, "_temiz_ses_handler"):
            self._temiz_ses_handler(v)

    def _cihaz_auto_cb(self, v):
        if hasattr(self, "_cihaz_auto_handler"):
            self._cihaz_auto_handler(v)

    def bind(self, ptt, auto_mic, mic_vol, boost):
        self._ptt_handler = ptt
        self._auto_mic_handler = auto_mic
        self._mic_vol_handler = mic_vol
        self._boost_handler = boost


class FonMuzikCard(PanelCard):

    def __init__(self, desk, panel):
        super().__init__(desk, "FON M\u00dcZ\u0130K", (590, 232), (330, 215))
        self._panel = panel
        bl = self.body_layout
        bl.setContentsMargins(10, 4, 8, 6)
        bl.setSpacing(6)

        rowA = QHBoxLayout()
        rowA.setSpacing(10)
        self.fon_toggle = QCheckBox("A\u00e7 / Kapat")
        self.fon_toggle.setChecked(True)
        self.fon_toggle.setFont(QFont("Segoe UI", 13, QFont.Bold))
        self.fon_toggle.toggled.connect(panel._on_fon_toggle)
        rowA.addWidget(self.fon_toggle)
        self.auto_dj_check = QCheckBox("Oto DJ")
        self.auto_dj_check.setFont(QFont("Segoe UI", 13, QFont.Bold))
        self.auto_dj_check.toggled.connect(
            lambda v: setattr(panel.engine, "auto_dj", v))
        rowA.addWidget(self.auto_dj_check)
        self.ai_anons_check = QCheckBox("AI Anons Etsin Mi")
        self.ai_anons_check.setFont(QFont("Segoe UI", 13, QFont.Bold))
        self.ai_anons_check.setToolTip(
            "Isaretliyse: yapay zeka istek anonslarini ve yayin ici sesli "
            "duyurulari okur.\nIsaretli degilse: hic anonsa girmez, yayinda "
            "hic konusmaz.")
        self.ai_anons_check.toggled.connect(panel._on_ai_anons_toggle)
        rowA.addWidget(self.ai_anons_check)
        rowA.addStretch(1)
        bl.addLayout(rowA)

        play_row = QHBoxLayout()
        self.play_btn = QPushButton("\u25b6 Cal")
        self.play_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        self.play_btn.setMinimumHeight(44)
        self.play_btn.setToolTip("Listeden secili sarkiyi cal")
        self.play_btn.clicked.connect(panel._play_selected)
        self.pause_btn = QPushButton("\u23f8 Durdur")
        self.pause_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        self.pause_btn.setMinimumHeight(44)
        self.pause_btn.setToolTip("Calan sarkiyi durdur/devam ettir")
        self.pause_btn.clicked.connect(panel._toggle_pause)
        self.next_btn = QPushButton("\u23ed Sonraki")
        self.next_btn.setFont(QFont("Segoe UI", 18, QFont.Bold))
        self.next_btn.setMinimumHeight(44)
        self.next_btn.setToolTip("Oto DJ siradaki sarkiyi cal")
        self.next_btn.clicked.connect(panel._v12_next)
        play_row.addWidget(self.play_btn, 1)
        play_row.addWidget(self.pause_btn, 1)
        play_row.addWidget(self.next_btn, 1)
        bl.addLayout(play_row)

        rowB = QHBoxLayout()
        rowB.setSpacing(14)
        self.booth_check = QCheckBox("Lokal Dinleme")
        self.booth_check.setChecked(True)
        self.booth_check.setFont(QFont("Segoe UI", 16, QFont.Bold))
        def _booth_degisti(v, panel=panel):
            if not getattr(panel, "_ui_hazir", False):
                panel.engine._booth_enabled = bool(v)
                return
            panel.engine.set_booth_enabled(v, manual=True)
            chk = getattr(getattr(panel, "mixer", None), "cihaz_auto_check", None)
            if chk is not None and chk.isChecked():
                chk.blockSignals(True)
                chk.setChecked(False)
                chk.blockSignals(False)

        self.booth_check.toggled.connect(_booth_degisti)
        rowB.addWidget(self.booth_check)
        self.mute_check = QCheckBox("Mute")
        self.mute_check.setChecked(True)
        self.mute_check.setFont(QFont("Segoe UI", 16, QFont.Bold))
        self.mute_check.toggled.connect(
            lambda v: panel.engine.set_booth_mute(v))
        rowB.addWidget(self.mute_check)
        rowB.addStretch(1)
        bl.addLayout(rowB)

        rowC = QHBoxLayout()
        rowC.setSpacing(14)
        self.high_prio_check = QCheckBox("Yuksek Oncelik")
        self.high_prio_check.setFont(QFont("Segoe UI", 13, QFont.Bold))
        self.high_prio_check.setToolTip(
            "Seciliyse uygulama 'Yukari' (Above Normal) oncelikle calisir; "
            "dusuk RAM'li makinelerde ses kesilmesini azaltir.")
        self.high_prio_check.toggled.connect(panel._on_high_prio_toggle)
        rowC.addWidget(self.high_prio_check)
        rowC.addStretch(1)
        bl.addLayout(rowC)

        vol_row = QHBoxLayout()
        vol_lbl = QLabel("\U0001f3b5 M\u00fczik")
        vol_lbl.setStyleSheet("font-weight:bold;")
        vol_row.addWidget(vol_lbl)
        self.vol_slider = QSlider(Qt.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(100)
        self.vol_slider.setMinimumHeight(28)
        self.vol_slider.valueChanged.connect(lambda v: panel._on_volume(v))
        vol_row.addWidget(self.vol_slider, 1)
        self.vol_value = QLabel("100%")
        self.vol_value.setMinimumWidth(46)
        self.vol_value.setStyleSheet("color:#5BD6A0;font-weight:bold;"
                                     "background:transparent;")
        vol_row.addWidget(self.vol_value)
        bl.addLayout(vol_row)

        duck_row = QHBoxLayout()
        duck_row.setSpacing(6)
        duck_lbl = QLabel("\U0001f3a4 Ducking")
        duck_lbl.setStyleSheet("color:#F3D27A;font-size:13px;font-weight:bold;"
                               "background:transparent;")
        duck_row.addWidget(duck_lbl)
        self.duck_bar = QFrame()
        self.duck_bar.setFixedHeight(10)
        self.duck_bar.setStyleSheet(
            "QFrame { background:#211703; border:1px solid #4A3507;"
            " border-radius:5px; }")
        duck_row.addWidget(self.duck_bar, 1)
        self.duck_fill = QFrame(self.duck_bar)
        self.duck_fill.setStyleSheet(
            "QFrame { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #B8860B, stop:1 #D4AF37); border-radius:4px; }")
        self.duck_row = duck_row
        bl.addLayout(duck_row)


class _AcilisAdimThread(QThread):

    ilerleme = pyqtSignal(object)

    def run(self):
        import time as _t
        for pct, adim in ((35, "Bilesenler hazırlanıyor..."),
                          (70, "Arayüz hazırlanıyor...")):
            try:
                _t.sleep(0.12)
                self.ilerleme.emit((pct, adim))
            except Exception:
                pass


class AcilisEkrani(QWidget):

    bitti = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setFixedSize(1200, 620)
        self._ortala()

        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        kok.setSpacing(0)

        kok.addStretch(5)
        self._pct_lbl = QLabel("0%")
        self._pct_lbl.setAlignment(Qt.AlignCenter)
        self._pct_lbl.setStyleSheet(
            "color:#FFF4D6;font-size:54px;font-weight:900;"
            "background:rgba(13, 9, 1, 120);border-radius:12px;"
            "padding:4px 26px;letter-spacing:1px;")
        kok.addWidget(self._pct_lbl, alignment=Qt.AlignCenter)

        kok.addSpacing(10)
        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setValue(0)
        self._bar.setTextVisible(False)
        self._bar.setFixedSize(520, 14)
        self._bar.setStyleSheet(
            "QProgressBar { border:1px solid #F3D27A;"
            " background:rgba(13, 9, 1, 170); border-radius:7px; }"
            "QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #D4AF37, stop:1 #B8860B); border-radius:7px; }")
        kok.addWidget(self._bar, alignment=Qt.AlignCenter)

        kok.addSpacing(8)
        self._adim_lbl = QLabel("Hazırlanıyor...")
        self._adim_lbl.setAlignment(Qt.AlignCenter)
        self._adim_lbl.setStyleSheet(
            "color:#FFF4D6;font-size:22px;font-weight:700;"
            "background:rgba(13, 9, 1, 110);border-radius:8px;padding:4px 18px;")
        kok.addWidget(self._adim_lbl, alignment=Qt.AlignCenter)

        kok.addStretch(4)

        self._durum_lbl = QLabel("KURULUM YAPILIYOR... LÜTFEN BEKLEYİNİZ")
        self._durum_lbl.setAlignment(Qt.AlignCenter)
        self._durum_lbl.setStyleSheet(
            "color:#FFF4D6;font-size:20px;font-weight:800;letter-spacing:2px;"
            "background:rgba(13, 9, 1, 160);border-radius:10px;padding:10px 26px;")
        kok.addWidget(
            self._durum_lbl,
            alignment=Qt.AlignHCenter | Qt.AlignBottom)
        kok.addSpacing(34)

        self._adim_t = _AcilisAdimThread(self)
        self._adim_t.ilerleme.connect(self._adarim)
        self._adim_t.start()

    def _ortala(self):
        ekran = QApplication.primaryScreen().availableGeometry()
        self.move(ekran.center().x() - self.width() // 2,
                  ekran.center().y() - self.height() // 2)

    def paintEvent(self, _):
        _t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        gr = QLinearGradient(0, 0, 0, h)
        gr.setColorAt(0.0, QColor(_t["card"]))
        gr.setColorAt(1.0, QColor(_t["list_bg"]))
        p.setBrush(QBrush(gr))
        p.setPen(Qt.NoPen)
        p.drawRect(0, 0, w, h)
        p.end()

    def _adarim(self, veri):
        pct, adim = veri
        self._bar.setValue(pct)
        self._pct_lbl.setText("%d%%" % pct)
        self._adim_lbl.setText(adim)
        QApplication.processEvents()

    def tamamlandi(self):
        try:
            self._adim_t.wait(200)
        except Exception:
            pass
        self._bar.setValue(100)
        self._pct_lbl.setText("100%")
        self._durum_lbl.setText("KURULUM TAMAMLANDI")
        _t = palette()
        self._durum_lbl.setStyleSheet(
            "color:%s;font-size:20px;font-weight:800;letter-spacing:2px;"
            "background:%s;border-radius:10px;padding:10px 26px;"
            % (_t["green"], _t["card"]))
        QApplication.processEvents()
        self._durum_lbl.setText("Kurulum tamamlandi bitti")
        if hasattr(self, "_sn_lbl"):
            self._sn_lbl.setText("Aciliyor...")
        self.update()


class _V12Dalga(QWidget):

    def __init__(self, anne):
        super().__init__(anne)
        self._s = 0.0
        self.setFixedHeight(62)
        self.setMinimumWidth(140)

    def ayarla(self, s):
        self._s = max(0.0, min(1.0, float(s)))
        self.update()

    def paintEvent(self, ev):
        import math
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        adet = 26
        ara = w / adet
        bgen = max(2.0, ara * 0.34)
        t = time.time()
        _p = palette()
        alt = QColor(_p["accent"])
        ust = QColor(_p["accent2"])
        for i in range(adet):
            dalga = 0.25 + 0.75 * abs(math.sin(t * 3.2 + i * 0.62))
            f = self._s * (0.18 + 0.82 * dalga)
            hh = max(4.0, h * f)
            r = int(alt.red() + (ust.red() - alt.red()) * f)
            g = int(alt.green() + (ust.green() - alt.green()) * f)
            b = int(alt.blue() + (ust.blue() - alt.blue()) * f)
            p.setBrush(QColor(r, g, b))
            x = i * ara + (ara - bgen) / 2
            p.drawRoundedRect(int(x), int(h - hh), int(bgen), int(hh), 2, 2)
        p.end()


class _MiniVu(QWidget):

    def __init__(self, anne, en=9, boy=92):
        super().__init__(anne)
        self._s = 0.0
        self.setFixedSize(en, boy)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def ayarla(self, s):
        self._s = max(0.0, min(1.0, float(s)))
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        _p = palette()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(_p["list_bg"]))
        p.drawRoundedRect(0, 0, w, h, 3, 3)
        y = int(h * self._s)
        if y >= 1:
            gr = QLinearGradient(0, h, 0, h - y)
            gr.setColorAt(0.0, QColor(_p["danger"]))
            gr.setColorAt(0.5, QColor(_p["accent2"]))
            gr.setColorAt(1.0, QColor(_p["green"]))
            p.setBrush(gr)
            p.drawRoundedRect(0, h - y, w, y, 3, 3)
        p.end()


class MiniDjWidget(QWidget):

    _station_fetched = pyqtSignal(str)

    def __init__(self, panel):
        super().__init__(None)
        self._panel = panel
        self._drag_pos = None
        self.setWindowTitle("DJ Mini")
        self.setWindowFlags(Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setFixedSize(340, 238)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setStyleSheet(
            "QWidget { background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 #4A3507, stop:0.5 #211703, stop:1 #0D0901);"
            " border:2px solid #D4AF37; border-radius:18px; }")

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 10, 16, 12)
        root.setSpacing(7)

        head = QHBoxLayout()
        mic_lbl = QLabel("\U0001f399\ufe0f")
        mic_lbl.setStyleSheet("background:transparent;color:#F3D27A;"
                              "font-size:18px;border:none;padding:0;")
        head.addWidget(mic_lbl)
        self.station_lbl = QLabel("RADYO")
        self.station_lbl.setStyleSheet(
            "background:transparent;color:#FFF4D6;font-size:16px;"
            "font-weight:bold;border:none;padding:0;")
        self.station_lbl.setWordWrap(True)
        head.addWidget(self.station_lbl, 1)
        self.onair_rozet = QLabel("\u25cf CANLI")
        self.onair_rozet.setStyleSheet(
            "background:#5BD6A0;color:#FFF4D6;border-radius:9px;"
            "padding:3px 10px;font-size:13px;font-weight:bold;")
        head.addWidget(self.onair_rozet)
        close_btn = QPushButton("\u2715")
        close_btn.setFixedSize(24, 24)
        close_btn.setStyleSheet(
            "QPushButton { background:#E8892B; color:white; border:none;"
            " border-radius:12px; font-weight:bold; font-size:13px; }"
            "QPushButton:hover { background:#E8892B; }")
        close_btn.setToolTip("Mini pencereyi kapat")
        close_btn.clicked.connect(self.hide)
        head.addWidget(close_btn)
        root.addLayout(head)

        self.song_lbl = QLabel("\u266a \u2014")
        self.song_lbl.setStyleSheet(
            "background:rgba(13, 9, 1, 150);color:#F3D27A;font-size:13px;"
            "font-weight:600;border:1px solid rgba(212, 175, 55, 90);"
            "border-radius:8px;padding:4px 10px;")
        self.song_lbl.setMaximumHeight(30)
        root.addWidget(self.song_lbl)

        mik = QHBoxLayout()
        mik.setSpacing(8)
        self.vu_l = _MiniVu(self, 9, 96)
        mik.addWidget(self.vu_l)

        orta = QVBoxLayout()
        orta.setSpacing(3)
        etk_lbl = QLabel("DJ \u0394 M\u0130KSER")
        etk_lbl.setAlignment(Qt.AlignCenter)
        etk_lbl.setStyleSheet(
            "background:transparent;color:#F3D27A;font-size:13px;"
            "font-weight:bold;letter-spacing:1px;border:none;padding:0;")
        orta.addWidget(etk_lbl)
        eq_row = QHBoxLayout()
        eq_row.setSpacing(5)
        self.eq_bands = [_MiniVu(self, 7, 82) for _ in range(6)]
        for b in self.eq_bands:
            eq_row.addWidget(b)
        orta.addLayout(eq_row)
        orta.addStretch(1)
        mik.addLayout(orta, 1)

        self.vu_r = _MiniVu(self, 9, 96)
        mik.addWidget(self.vu_r)
        root.addLayout(mik)

        alt = QHBoxLayout()
        self.state_lbl = QLabel("\u25cf YAYINDA")
        self.state_lbl.setStyleSheet(
            "background:transparent;color:#5BD6A0;font-size:13px;"
            "font-weight:bold;border:none;padding:0;")
        alt.addWidget(self.state_lbl)
        alt.addStretch(1)
        sure_lbl = QLabel("\u23f1")
        sure_lbl.setStyleSheet("background:transparent;color:#F3D27A;"
                               "font-size:13px;border:none;padding:0;")
        alt.addWidget(sure_lbl)
        self.time_lbl = QLabel("--:--:--")
        self.time_lbl.setStyleSheet(
            "background:transparent;color:#5BD6A0;font-size:15px;"
            "font-weight:bold;border:none;padding:0;")
        alt.addWidget(self.time_lbl)
        root.addLayout(alt)

        show_btn = QPushButton("\U0001f4fa  PANEL\u0130 G\u00d6STER")
        show_btn.setStyleSheet(
            "QPushButton { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #D4AF37, stop:1 #D4AF37); color:white; border:none;"
            " border-radius:10px; padding:9px 12px; font-weight:bold;"
            " font-size:13px; }"
            "QPushButton:hover { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #D4AF37, stop:1 #D4AF37); }")
        show_btn.clicked.connect(self._show_panel)
        root.addWidget(show_btn)

        self._station_fetched.connect(self._on_station_fetched)

        self._anim_timer = QTimer(self)
        self._anim_timer.timeout.connect(self._anim)
        self._anim_timer.start(170)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(1000)
        self._tick()

    def _anim(self):
        p = self._panel
        canli = bool(getattr(p, "_broadcast_connected", False))

        def _titr():
            if not canli:
                return 0.0
            import math
            t = _random.random()
            return max(0.08, min(1.0, 0.3 + 0.7 * abs(math.sin(t * 289.0
                                                              + _random.random()))))

        self.vu_l.ayarla(_titr())
        self.vu_r.ayarla(_titr())
        for b in self.eq_bands:
            b.ayarla(_titr() * (0.45 + 0.55 * _random.random()))

        _pal = palette()
        if canli:
            renk = (_pal["green"] if int(time.time()) % 2 == 0
                    else _pal["list_sel"])
            if getattr(self, "_rozet_renk", None) != renk:
                self._rozet_renk = renk
                self.onair_rozet.setStyleSheet(
                    "background:%s;color:%s;border-radius:9px;"
                    "padding:3px 10px;font-size:13px;font-weight:bold;"
                    % (renk, metin_rengi(renk)))
        else:
            self._rozet_renk = None
            self.onair_rozet.setText("\u25cb BEKLEME")
            self.onair_rozet.setStyleSheet(
                "background:%s;color:%s;border-radius:9px;"
                "padding:3px 10px;font-size:13px;font-weight:bold;"
                % (_pal["list_hover"], _pal["sub"]))

    def set_dj(self, name):
        self.station_lbl.setText(name or "RADYO")

    def apply_station(self, name):
        self.station_lbl.setText(name or "RADYO")
        self._load_radio_name()

    def _load_radio_name(self):
        cfg = self._panel._pool_config()
        host = cfg.get("host", "")
        port = cfg.get("port", 8965)
        stype = cfg.get("server_type", "shoutcast")
        if not host:
            return
        import threading as _t
        _t.Thread(
            target=self._fetch_station, args=(host, port, stype),
            daemon=True).start()

    def _fetch_station(self, host, port, stype):
        try:
            from core.broadcast_connection import fetch_station_name
            name = fetch_station_name(host, port, stype)
        except Exception:
            name = ""
        if name:
            self._station_fetched.emit(name)

    def _on_station_fetched(self, name):
        try:
            self.station_lbl.setText(name)
        except Exception:
            pass

    def _tick(self):
        p = self._panel
        try:
            np = getattr(p, "now_playing", None)
            txt = getattr(np, "text", lambda: "")()
            if txt and txt.strip():
                self.song_lbl.setText("\u266a " + txt.strip())
        except Exception:
            pass
        if getattr(p, "_broadcast_connected", False) and p._broadcast_start:
            s = int(time.time() - p._broadcast_start)
            h, rem = divmod(s, 3600)
            m, sec = divmod(rem, 60)
            self.time_lbl.setText(f"{h:02d}:{m:02d}:{sec:02d}")
            _pal = palette()
            renk = _pal["text"] if int(time.time()) % 2 == 0 else _pal["green"]
            self.state_lbl.setText("\u25cf YAYINDA")
            self.state_lbl.setStyleSheet(
                "background:transparent;color:%s;font-size:13px;"
                "font-weight:bold;border:none;padding:0;" % renk)
        else:
            self.time_lbl.setText("--:--:--")
            self.state_lbl.setText("\u25cb YAYINDA DE\u011e\u0130L")
            self.state_lbl.setStyleSheet(
                "background:transparent;color:%s;font-size:13px;"
                "font-weight:bold;border:none;padding:0;" % palette()["danger"])

    def _show_panel(self):
        p = self._panel
        p.showNormal()
        p.raise_()
        p.activateWindow()
        p._hide_mini()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPos() - self.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            self.move(e.globalPos() - self._drag_pos)
            e.accept()

    def mouseReleaseEvent(self, e):
        self._drag_pos = None


def _dot_btn(char, tip, close=False):
    b = QPushButton(char)
    b.setFixedSize(40, 28)
    b.setToolTip(tip)
    hover = ("background-color:#E8892B; color:#FFF4D6;"
             if close else
             "background-color:rgba(255, 244, 214, 0.12); color:#FFF4D6;")
    b.setStyleSheet(
        "QPushButton { background-color:transparent; color:#F3D27A;"
        " border:none; font-weight:bold; font-size:17px; }"
        f"QPushButton:hover {{ {hover} }}"
        "QPushButton:pressed { background-color:rgba(255, 244, 214, 0.2);"
        " color:#FFF4D6; }")
    b.setCursor(Qt.PointingHandCursor)
    return b


def _list_qss(text_color=None, alt_bg=None, sel_bg=None, base_bg=None):
    t = palette()
    tc = text_color or t["text"]
    bg = base_bg or t["list_bg"]
    alt = alt_bg or bg
    sel = sel_bg or "transparent"
    sec_tc = tc if sel == "transparent" else metin_rengi(
        sel, t["card2"], tc)
    return (
        f"QListWidget {{ background-color:{bg};"
        f" alternate-background-color:{alt};"
        f" border:1px solid {t['border']}; border-radius:10px;"
        f" outline:0; color:{tc}; font-weight:bold; }}"
        f"QListWidget::item {{ padding:6px 8px; border-radius:6px;"
        f" background-color:transparent; }}"
        f"QListWidget::item:alternate {{ background-color:{alt}; }}"
        f"QListWidget::item:hover {{ background-color:{sel};"
        f" color:{sec_tc}; }}"
        f"QListWidget::item:selected {{ background-color:{sel};"
        f" color:{sec_tc}; }}"
    )


class SongListCard(PanelCard):

    def __init__(self, desk, panel):
        super().__init__(desk, "A - \u015eARKI L\u0130STES\u0130 \U0001f3b5",
                        size=(400, 300), minsize=(350, 200))
        self._panel = panel

        search_row = QHBoxLayout()
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("\U0001f50d Ara... (baslangic harfiyle)")
        self.search_edit.setMinimumHeight(42)
        _sp = palette()
        self.search_edit.setStyleSheet(
            "QLineEdit { font-size:18px; font-weight:bold; color:%s;"
            " background-color:%s; border:2px solid %s;"
            " border-radius:8px; padding:6px 10px; }"
            "QLineEdit:focus { border:2px solid %s; }"
            "QLineEdit::placeholder { font-weight:bold; color:%s; }"
            % (_sp["text"], _sp["list_bg"], _sp["list_hover"],
               _sp["accent"], _sp["sub"]))
        try:
            _php = self.search_edit.palette()
            _php.setColor(QPalette.PlaceholderText, QColor(_sp["sub"]))
            self.search_edit.setPalette(_php)
        except Exception:
            pass
        self.search_edit.textChanged.connect(self._filter_songs)
        search_row.addWidget(self.search_edit, 1)
        self.song_count_label = QLabel("0")
        self.song_count_label.setStyleSheet(
            f"font-weight:bold;font-size:13px;color:{palette()['accent']};"
            f"background:transparent;")
        search_row.addWidget(self.song_count_label)
        self.body_layout.addLayout(search_row)

        self.queue_list = ReorderList(
            self._panel._on_queue_reordered,
            drop_handler=self._handle_drop)
        self.queue_list.setAlternatingRowColors(True)
        self._song_font = QFont("Segoe UI", 12)
        self._song_font.setBold(True)
        self.queue_list.setFont(self._song_font)
        self.queue_list.itemClicked.connect(lambda it: self._panel._play_selected())
        self.body_layout.addWidget(self.queue_list, 1)

        _p0 = palette()
        self.queue_list.setStyleSheet(
            _list_qss(_p0["text"], sel_bg=_p0["accent"]))

        ab = QHBoxLayout()
        ab.setSpacing(4)
        _p = palette()
        for text, obj, fn in [
            ("\U0001f4c1", "accentBtn", self._pick_folder),
            ("\U0001f4c4", "accentBtn", self._pick_file),
            ("LİSTE KAYDET", "accentBtn", self._save_list),
            ("SIRA SIL", "dangerBtn", self._remove_selected),
            ("LİSTE TEMIZLE", "dangerBtn", self._clear_queue),
            ("LİSTE YENILE ", "accentBtn", self._refresh_list),
        ]:
            b = _hr_btn(text, obj)
            _bg = _p["accent"] if obj == "accentBtn" else _p["danger"]
            _hv = _p["accent2"] if obj == "accentBtn" else _p["danger"]
            b.setStyleSheet(
                f"QPushButton {{ background-color:{_bg}; border:none;"
                f" color:#FFF4D6; padding:3px 4px; border-radius:7px;"
                f" font-size:13px; font-weight:bold; min-width:0; }}"
                f"QPushButton:hover {{ background-color:{_hv}; }}")
            b.clicked.connect(fn)
            ab.addWidget(b)
        self.body_layout.addLayout(ab)

    def _pick_folder(self): self._panel._pick_folder()
    def _pick_file(self): self._panel._pick_file()
    def _save_list(self): self._panel._save_list()
    def _remove_selected(self): self._panel._remove_selected()
    def _clear_queue(self): self._panel._on_clear_queue_clicked()
    def _refresh_list(self): self._panel._refresh_from_folder()

    def reload(self):
        self.queue_list.clear()
        cur = self._panel.engine.current_index
        for idx, item in enumerate(self._panel.engine.queue):
            path, title = item
            mark = "\u25b6 " if idx == cur else ""
            istek = self._panel.engine.is_istek(idx)
            icon = "\u2726 " if istek else ""
            it = QListWidgetItem(f"{mark}{icon}{title}")
            it.setToolTip(path)
            it.setFont(self._song_font)
            _pal = palette()
            if idx == cur:
                it.setForeground(QColor(_pal["danger"]))
            elif istek:
                it.setForeground(QColor(_pal["accent"]))
            else:
                it.setForeground(QColor(_pal["text"]))
            self.queue_list.addItem(it)
        n = len(self._panel.engine.queue)
        self.song_count_label.setText(f"{n}")
        self.song_count_label.setStyleSheet(
            f"font-weight:bold;font-size:13px;color:{palette()['accent']};"
            f"background:transparent;")

    def _filter_songs(self, text):
        t = text.strip().lower()
        for i in range(self.queue_list.count()):
            item = self.queue_list.item(i)
            item.setHidden(bool(t) and t not in item.text().lower())

    _DROP_EXT = (".mp3", ".mp4", ".ogg", ".wav", ".flac",
                 ".m4a", ".aac", ".wma", ".opus")

    def _handle_drop(self, source=None, urls=None):
        if source:
            for i, (p, _t) in enumerate(self._panel.engine.played):
                if p == source:
                    if self._panel.engine.move_played_to_queue(i, 0):
                        self._panel._reload_everything()
                        self._panel._log("Sarki B'den A listesine tasindi.")
                    return
            self._panel._log("Tasinacak sarki B listesinde bulunamadi.")
            return
        if urls:
            ok = 0
            for u in urls:
                if u.lower().endswith(self._DROP_EXT):
                    self._panel.engine.add_song(u)
                    ok += 1
            if ok:
                self._panel._reload_everything()
                self._panel._log(f"{ok} dosya A listesine eklendi.")
            else:
                self._panel._log("Desteklenmeyen dosya (mp3/mp4 gerekli).")

    def _apply_palette(self):
        _p = palette()
        self.queue_list.setStyleSheet(
            _list_qss(_p["text"], sel_bg=_p["accent"]))
        self.song_count_label.setStyleSheet(
            f"font-weight:bold;font-size:13px;color:{palette()['accent']};"
            f"background:transparent;")
        self.search_edit.setStyleSheet(
            "QLineEdit { font-size:18px; font-weight:bold; color:%s;"
            " background-color:%s; border:2px solid %s;"
            " border-radius:8px; padding:6px 10px; }"
            "QLineEdit:focus { border:2px solid %s; }"
            "QLineEdit::placeholder { font-weight:bold; color:%s; }"
            % (_p["text"], _p["list_bg"], _p["list_hover"],
               _p["accent"], _p["sub"]))
        try:
            php = self.search_edit.palette()
            php.setColor(QPalette.PlaceholderText, QColor(_p["sub"]))
            self.search_edit.setPalette(php)
        except Exception:
            pass

    def selected_row(self):
        return self.queue_list.currentRow()


class PlayedCard(PanelCard):

    def __init__(self, desk, panel):
        super().__init__(desk, "B - B\u0130TEN \u015eARKILAR \U0001f3bc",
                        size=(350, 260), minsize=(320, 180))
        self._panel = panel
        self.played_list = ReorderList(
            self._panel._on_played_reordered,
            drag_mark="PLAYED")
        self.played_list.setAlternatingRowColors(True)
        self._played_font = QFont("Segoe UI", 10)
        self.played_list.setFont(self._played_font)
        self.played_list.setStyleSheet(_list_qss(LIST_TEXT))
        self.body_layout.addWidget(self.played_list, 1)

        bb = QHBoxLayout()
        b1 = _hr_btn("\u25b6 A'YA TA\u015eI", "accentBtn")
        b1.setToolTip("Secili biten sarkiyi A listesine tasir")
        b1.clicked.connect(self._move_to_a)
        b2 = _hr_btn("TEMIZLE", "dangerBtn")
        b2.clicked.connect(self._clear_played)
        bb.addWidget(b1)
        bb.addWidget(b2)
        self.body_layout.addLayout(bb)

    def reload(self):
        self.played_list.clear()
        for idx, (path, title) in enumerate(self._panel.engine.played):
            it = QListWidgetItem(title, self.played_list)
            it.setToolTip(path)
            it.setData(Qt.UserRole, path)
            it.setFont(self._played_font)
            _pal = palette()
            it.setForeground(QColor(_pal["muted"] if idx % 2
                                    else _pal["text"]))

    def _move_to_a(self):
        row = self.played_list.currentRow()
        if row < 0:
            self._panel._log("B listesinden tasinacak sarki secin.")
            return
        if self._panel.engine.move_played_to_queue(row, 0):
            self._panel._reload_everything()
            self._panel._log("Sarki B'den A listesine tasindi.")
        else:
            self._panel._log("Tasima yapilamadi.")

    def _clear_played(self):
        self._panel.engine.played.clear()
        self.reload()
        self._panel._log("B listesi temizlendi.")

    def _apply_palette(self):
        self.played_list.setStyleSheet(_list_qss(palette()["text"]))


class SingleCard(PanelCard):

    def __init__(self, desk, panel):
        super().__init__(desk, "C - RADYO SINGLE \U0001f4e2 \u00d6MR\u00dc D\u0130NLEN\u0130R",
                        size=(400, 300), minsize=(350, 200))
        self._panel = panel

        srow = QHBoxLayout()
        srow.addWidget(QLabel("OTO-REKLAM:"))
        self.single_check = QCheckBox("Her")
        self.single_check.setToolTip("Araliklarla siradaki single otomatik calar,\n"
                                     "muzik %5'e duser, single bitince tekrar acilir")
        self.single_check.toggled.connect(self._panel._single_toggled)
        srow.addWidget(self.single_check)
        self.single_combo = QComboBox()
        self.single_combo.addItems(["2 dk", "3 dk", "4 dk", "5 dk", "10 dk"])
        self.single_combo.currentIndexChanged.connect(self._panel._single_minute_cfg)
        srow.addWidget(self.single_combo)
        srow.addStretch(1)
        self.single_status_lbl = QLabel("Oto-reklam KAPALI")
        self.single_status_lbl.setStyleSheet(
            "font-weight:bold;font-size:13px;color:#F3D27A;background:transparent;")
        srow.addWidget(self.single_status_lbl)
        self.body_layout.addLayout(srow)

        head = QHBoxLayout()
        head.addWidget(QLabel("SINGLELER:"))
        head.addStretch(1)
        self.single_count_lbl = QLabel("0")
        self.single_count_lbl.setStyleSheet(
            f"font-weight:bold;font-size:13px;color:{palette()['accent']};"
            f"background:transparent;")
        head.addWidget(self.single_count_lbl)
        self.body_layout.addLayout(head)

        self.single_list = ReorderList(self._on_reordered)
        self.single_list.setAlternatingRowColors(True)
        self._single_font = QFont("Segoe UI", 12)
        self._single_font.setBold(True)
        self.single_list.setFont(self._single_font)
        self.single_list.setStyleSheet(_list_qss(LIST_TEXT))
        self.single_list.itemDoubleClicked.connect(self._play)
        self.single_list.itemClicked.connect(self._play)
        self.body_layout.addWidget(self.single_list, 1)

        self.reklam_cur_lbl = QLabel("Single bekleniyor - muzik normal seviyede")
        self.reklam_cur_lbl.setWordWrap(True)
        self.reklam_cur_lbl.setStyleSheet(
            "font-size:13px;color:#FFF4D6;background:transparent;")
        self.body_layout.addWidget(self.reklam_cur_lbl)

        ab = QHBoxLayout()
        for text, obj, fn in [
            ("\U0001f4c1 Klas\u00f6r", "accentBtn", self._pick_folder),
            ("\U0001f4c4 Dosyalar", "accentBtn", self._pick_files),
            ("\u25b6 OYNAT", "greenBtn", self._play),
            ("\u23f9 DUR", "dangerBtn", self._stop),
            ("TEMIZLE", "dangerBtn", self._clear),
            ("KAYDET", "accentBtn", self._save),
        ]:
            b = _hr_btn(text, obj)
            b.clicked.connect(fn)
            ab.addWidget(b)
        self.body_layout.addLayout(ab)

    def _on_reordered(self, old_row, new_row):
        if old_row < 0 or old_row == new_row:
            self.reload()
            return
        if self._panel.engine.reorder_singles(old_row, new_row):
            self.reload()
            self._panel._log("C listesinde sira degistirildi.")
            self._panel._save_full()
        else:
            self.reload()

    def _pick_folder(self):
        self._panel._pick_single_folder()

    def _pick_files(self):
        self._panel._pick_single_files()

    def _save(self):
        self._panel._save_full()
        self._panel._reload_single_list()
        self._panel._log("Radyo single listesi kalici kaydedildi.")

    def _play(self):
        row = self.single_list.currentRow()
        if row < 0:
            self._panel._log("Calinacak singleyi secin (C listesi).")
            return
        if self._panel.engine.play_ad_index(row):
            if not self._panel.engine._running:
                self._panel.engine.start()
            self._panel._log("Single caliyor - muzik sesi %5'e dustu.")
        else:
            self._panel._log("Single yuklenemedi/calinamadi.")

    def _stop(self):
        self._panel._stop_single()

    def _clear(self):
        self._panel._clear_singles()

    def reload(self):
        eng = self._panel.engine
        self.single_list.clear()
        for i, (path, title, dur, _) in enumerate(eng.singles):
            tim = _fmt_time(dur) if dur else "?"
            it = QListWidgetItem(f"{i + 1}. {title}  [{tim}]")
            it.setToolTip(path)
            it.setFont(self._single_font)
            _pal = palette()
            it.setForeground(QColor(_pal["muted"] if i % 2
                                    else _pal["text"]))
            self.single_list.addItem(it)
        n = len(eng.singles)
        self.single_count_lbl.setText(f"{n}")
        self.single_count_lbl.setStyleSheet(
            f"font-weight:bold;font-size:13px;color:{palette()['accent']};"
            f"background:transparent;")
        try:
            self._panel._single_tick()
        except Exception:
            pass

    def _apply_palette(self):
        self.single_list.setStyleSheet(_list_qss(palette()["text"]))
        self.single_count_lbl.setStyleSheet(
            f"font-weight:bold;font-size:13px;color:{palette()['accent']};"
            f"background:transparent;")


class DJPanel(QWidget):
    status = pyqtSignal(str)

    _conn_state = pyqtSignal(bool)
    _conn_msg = pyqtSignal(str)
    _kicked = pyqtSignal()
    _engine_msg = pyqtSignal(str)
    _song_changed = pyqtSignal(str)
    _talking_changed = pyqtSignal(bool)
    _single_state = pyqtSignal(bool, str)
    _ad_state = pyqtSignal(bool, str)
    _audio_dev_evt = pyqtSignal(object)
    _reload_req = pyqtSignal()
    _log_req = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._ui_hazir = False
        self.setWindowTitle(SURUM_ADI)
        self.setWindowFlags(Qt.Window)
        try:
            from core.ekran_yardimi import boyut_ayarla
            _w, _h = boyut_ayarla((1600, 870))
            self.setMinimumSize(min(1020, _w), min(680, _h))
            self.resize(_w, _h)
        except Exception:
            self.setMinimumSize(1020, 680)
            self.resize(1600, 870)

        cfg = _load_dj_config()

        cfg["auto_reconnect"] = False
        self.auto_reconnect = False
        cfg["booth"] = True
        try:
            _save_dj_config({"auto_reconnect": False, "booth": True})
            self._mark_yayin_acik(False)
        except Exception:
            pass

        self._bg = BgPane(self)
        self._bg.lower()

        self.conn = BroadcastConnection()
        self.conn.listener_count = None
        self._lst_loop = False
        self._lst_lock = threading.Lock()
        self.engine = DJEngine(self.conn)
        self.dj_name = (cfg.get("dj_name") or "DJ").strip() or "DJ"
        self._broadcast_connected = False
        self._broadcast_start = 0.0
        self._mini = None
        self._tom_bot = TomBot()
        self._tom_bot.set_engine(self.engine)
        self.engine.on_istek_anons = self._istek_oncesi_anons
        self._istek_seq = 0
        self._req_lock = threading.Lock()
        self._failed_req = set()
        self._dl_semafor = threading.BoundedSemaphore(2)
        self._dl_active = 0
        self._istek_sahipleri = {}
        self._armagan_sahipleri = {}
        self._geveze_frames = {}
        self._sahip_lock = threading.Lock()
        self._interlude_no = 0
        self._kimlik_kalan = 9
        self._istek_kalan = 4
        self._dinleyici_kalan = 6
        self._top5_kalan = 8
        self._bilmece_sayac = 0
        self._son_istek_liste_ts = 0.0

        self._gelen_mesajlar = []
        self._gelen_mesaj_no = 0
        self._mesaj_lock = threading.Lock()
        self._mesaj_okunuyor = False
        self._mesaj_penceresi = None
        self._bos_mesaj_anonsu_yapildi = False
        self._mesaj_kutusu_acik = True
        self._tom_bot.mesaj_kutusu_acik = True

        self._dj_kutusu_penceresi = None
        self._dj_kutusu_secili = 0
        self._dj_kutusu_sarki_sayaci = 0
        self._dj_kutusu_okunuyor = False
        self._dj_kutusu_acik = True
        self._dj_kutusu_lock = threading.Lock()

        self._tom_bot.istek.connect(self._on_irc_request)
        self._tom_bot.armagan.connect(self._on_irc_armagan)
        self._tom_bot.komut.connect(self._on_irc_command)
        self._tom_bot.radyo_komut.connect(self._on_radyo_komut)
        self._tom_bot.greeted.connect(
            lambda ch, n, r: self._log(f"[BOT] {n}: {r[:60]}"))
        self._tom_bot.log.connect(self._log)
        self._tom_bot.anons_goster.connect(self._goster_gecici)
        self._tom_bot.dj_yaz_geldi.connect(self._djyaz_ekle)
        self._tom_bot.geveze_armagan.connect(self._on_geveze_armagan)
        self._tom_bot.okey_hash_gerekli.connect(self._on_okey_hash_gerekli)
        self._build_signals()

        QTimer.singleShot(2200, self._baslangic_bot)

        self.auto_reconnect = False
        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._refresh_status)
        self._status_timer.start(800)
        self._meter_timer = QTimer(self)
        self._meter_timer.timeout.connect(self._refresh_meters)
        self._meter_timer.start(60)

        self._layout_timer = QTimer(self)
        self._layout_timer.timeout.connect(self._save_card_layout)
        self._layout_timer.start(3000)
        self._son_shoutcast_metadata = None
        self._meta_hata_bildirildi = False
        self._meta_timer = QTimer(self)
        self._meta_timer.timeout.connect(self._meta_yeniden_dene)
        self._meta_timer.start(15000)

        self._setup_ui()
        self._load_fields(cfg)

        if not cfg.get("_audio_temiz_v2"):
            self.mixer.boost_slider.setValue(10)
            guncel = _load_dj_config()
            guncel["_audio_temiz_v2"] = True
            guncel["mic_boost"] = 10
            _save_dj_config(guncel)
            self._log("Temiz ses profili uygulandı: boost 10 dB, gürültü engelleme açık.")

        temiz = bool(cfg.get("mic_clean_audio", True))
        otomatik = bool(cfg.get("audio_device_auto", True))
        for chk, deger in ((self.mixer.temiz_ses_check, temiz),
                           (self.mixer.cihaz_auto_check, otomatik)):
            chk.blockSignals(True)
            chk.setChecked(deger)
            chk.blockSignals(False)
        self.engine.set_clean_audio(temiz)
        self.engine.set_audio_device_auto(otomatik)

        self._single_folder = str(cfg.get("single_folder", "") or "")

        for sp in (cfg.get("single_paths") or []):
            if isinstance(sp, list) and len(sp) >= 2 and os.path.isfile(sp[0]):
                title = sp[1]
                dur = float(sp[2]) if len(sp) > 2 and isinstance(sp[2], (int, float)) else 0.0
                self.engine.singles.append((sp[0], title, dur, None))
        self._reload_single_list()

        self._single_idx = 0
        self._single_frames = None
        self._single_clk = QTimer(self)
        self._single_clk.timeout.connect(self._single_tick)
        self._single_clk.start(1000)
        self.engine.set_ad_interval(cfg.get("single_auto_min", 4) or 4)
        if cfg.get("single_auto", False):
            self.engine.set_ads_enabled(True)

        if not self._load_saved_list(cfg):
            self._auto_load_saved_folder(cfg)
        self._apply_connection_state(False)
        self._apply_palette()
        try:
            from ui import dj_theme
            dj_theme.tema_uygula(self, load_theme())
        except Exception:
            pass
        self._ui_hazir = True
        QTimer.singleShot(2600, self._yerel_dinlemeyi_baslat)

    def _yerel_dinlemeyi_baslat(self):
        """Yayın kapalıyken şarkıyı yerel çıkıştan çalar."""
        try:
            if not getattr(self.engine, "_running", False):
                self.engine.start()
            if not getattr(self.engine, "current", None):
                self.engine.play_first_normal()
            self._log(
                "Yerel dinleme hazır - şarkıyı bu bilgisayardan "
                "dinleyebilirsiniz (yayına bağlanılmadı).")
        except Exception as e:
            self._log(f"Yerel dinleme başlatılamadı: {e}")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._bg.setGeometry(self.rect())

    def showEvent(self, e):
        super().showEvent(e)
        if getattr(self, "_arrange_pending", False):
            self._arrange_pending = False
            self._first_arrange()

    def _v12_saat_tik(self):
        try:
            import datetime as _dt
            t = _dt.datetime.now()
            self.saat_lbl.setText(t.strftime("%H:%M:%S  %d.%m.%Y"))
        except Exception:
            pass
        self._v12_update_info()

    def _v12_update_info(self):
        try:
            eng = self.engine
            canli = bool(getattr(self, "_broadcast_connected", False))
            _pal = palette()
            if canli:
                renk = (_pal["danger"] if int(time.time()) % 2 == 0
                        else _pal["text"])
                self.onair_hdr.setText("\u25cf YAYINDA")
                self.onair_hdr.setStyleSheet(
                    "color:%s;font-size:13px;font-weight:bold;"
                    "background:transparent;padding:0 8px;" % renk)
                self._v12_yayinda_lbl.setText("\u25cf YAYINDA")
                self._v12_yayinda_lbl.setStyleSheet(
                    "color:%s;font-size:17px;font-weight:bold;"
                    "background:transparent;" % renk)
                if getattr(self, "_broadcast_start", 0):
                    s = int(time.time() - self._broadcast_start)
                    h, rem = divmod(s, 3600)
                    m, sec = divmod(rem, 60)
                    self._v12_bilgi_sure.setText(
                        f"YAYIN S\u00dcRES\u0130: {h:02d}:{m:02d}:{sec:02d}")
                    self._v12_bilgi_sure.setStyleSheet(
                        "color:%s;font-size:13px;font-weight:bold;"
                        "background:transparent;" % _pal["text"])
            else:
                self.onair_hdr.setText("\u25cb YAYIN KAPALI")
                self.onair_hdr.setStyleSheet(
                    "color:%s;font-size:13px;font-weight:bold;"
                    "background:transparent;padding:0 8px;"
                    % _pal["danger"])
                self._v12_yayinda_lbl.setText("\u25cb YAYIN KAPALI")
                self._v12_yayinda_lbl.setStyleSheet(
                    "color:%s;font-size:17px;font-weight:bold;"
                    "background:transparent;" % _pal["danger"])
            br = getattr(self.conn, "bitrate", None) or 128
            self._v12_bilgi_br.setText(f"B\u0130TRATE: {int(br)} kbps")

            dur = getattr(eng, "remaining_seconds", 0) or 0
            cur = getattr(eng, "current", None)
            toplam = 0.0
            if cur and len(cur) >= 3:
                try:
                    toplam = float(cur[2] or 0)
                except (TypeError, ValueError):
                    toplam = 0.0
            if toplam > 0:
                oran = int(1000 * max(0.0, min(1.0, 1 - (dur / toplam))))
                self._v12_sure_cubugu.setValue(oran)
                t = max(0, int(dur))
                self._v12_sure_txt.setText(f"KALAN: {t//60:02d}:{t%60:02d}")
            else:
                self._v12_sure_cubugu.setValue(0)
                self._v12_sure_txt.setText("KALAN: --:--")
        except Exception:
            pass

    def _yuvarlak(self, txt, renk, hover, tooltip, slot):
        b = QPushButton(txt)
        b.setFixedSize(54, 54)
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(tooltip)
        b.setStyleSheet(
            f"QPushButton {{ background:{renk}; color:{metin_rengi(renk)};"
            f" border:2px solid {hover}; border-radius:27px;"
            f" font-size:20px; font-weight:bold; }}"
            f"QPushButton:hover {{ background:{hover};"
            f" color:{metin_rengi(hover)}; }}")
        b.clicked.connect(slot)
        return b

    def _kur_v12_transport(self):
        bar = QHBoxLayout()
        bar.setSpacing(12)
        self._v12_tr = QFrame()
        self._v12_tr.setFixedHeight(70)
        self._v12_tr.setStyleSheet(
            "QFrame { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #211703, stop:1 #211703); border:2px solid #D4AF37;"
            " border-radius:16px; }")
        tl = QHBoxLayout(self._v12_tr)
        tl.setContentsMargins(14, 8, 14, 8)
        tl.setSpacing(10)

        tl.addWidget(self._yuvarlak(
            "\u25b6", "#2E7D5B", "#5BD6A0", "\u00c7AL / ba\u015flat", self._v12_play))
        tl.addWidget(self._yuvarlak(
            "\u23f9", "#E8892B", "#E8892B", "DUR", self._v12_stop))
        tl.addWidget(self._yuvarlak(
            "\u23ed", "#B8860B", "#D4AF37", "SONRAK\u0130 \u015eARKI", self._v12_next))

        self._v12_oto_btn = QPushButton("\U0001f3a7 OTO DJ")
        self._v12_oto_btn.setCheckable(True)
        self._v12_oto_btn.setChecked(bool(self.engine.auto_dj))
        self._v12_oto_btn.setCursor(Qt.PointingHandCursor)
        self._v12_oto_btn.setToolTip("Oto-DJ: sarkilar otomatik sirayla devam eder")
        self._v12_oto_btn.setStyleSheet(
            "QPushButton { background:#211703; color:#D4AF37;"
            " border:2px solid #D4AF37; border-radius:12px; padding:6px 14px;"
            " font-size:13px; font-weight:bold; }"
            "QPushButton:checked { background:#4A3507; color:#FFF4D6; }"
            "QPushButton:hover { background:#4A3507; }")
        self._v12_oto_btn.toggled.connect(self._v12_oto_dj)
        tl.addWidget(self._v12_oto_btn)

        self._v12_ai_anons_cb = QCheckBox("AI Anons Etsin Mi")
        self._v12_ai_anons_cb.setFont(QFont("Segoe UI", 15, QFont.Bold))
        self._v12_ai_anons_cb.setCursor(Qt.PointingHandCursor)
        _ap = palette()
        self._v12_ai_anons_cb.setStyleSheet(
            "QCheckBox { background:transparent; color:%s; spacing:10px;"
            " font-size:16px; font-weight:bold; padding:4px 2px; }"
            % _ap["text"] + _tik_qss())
        self._v12_ai_anons_cb.setToolTip(
            "Isaretliyse yapay zeka istek anonslarini ve yayin ici sesli "
            "duyurulari okur.\nIsaretli degilse hic anonsa girmez, yayinda "
            "hic konusmaz.")
        self._v12_ai_anons_cb.toggled.connect(self._on_ai_anons_toggle)
        tl.addWidget(self._v12_ai_anons_cb)

        tl.addWidget(self._yuvarlak(
            "\u266b", "#4A3507", "#B8860B", "J\u0130NGLE / arka planda fon m\u00fczik",
            lambda: self._v12_go(3)))
        tl.addWidget(self._yuvarlak(
            "\u25aa", "#E8892B", "#B8860B", "REKLAM y\u00f6netimi", lambda: self._v12_go(1)))
        tl.addWidget(self._yuvarlak(
            "\u2630", "#2E7D5B", "#5BD6A0", "\u00c7ALMA L\u0130STES\u0130", lambda: self._v12_go(0)))
        tl.addStretch(1)

        bar.addWidget(self._v12_tr, 1)
        return bar

    def _kur_v12_islemler(self):
        row = QHBoxLayout()
        row.setSpacing(10)

        def _bar(renk, acik):
            b = QFrame()
            b.setFixedHeight(30)
            b.setStyleSheet(
                f"background:{renk};border-radius:8px;")
            bl = QHBoxLayout(b)
            bl.setContentsMargins(10, 0, 10, 0)
            bl.setSpacing(8)
            t = QLabel(acik)
            t.setStyleSheet("color:#FFF4D6;font-size:13px;font-weight:bold;"
                            "background:transparent;")
            bl.addWidget(t)
            bl.addStretch(1)
            h = QLabel("\u2713 HAZIR")
            h.setStyleSheet("color:#5BD6A0;font-size:13px;font-weight:bold;"
                            "background:transparent;")
            bl.addWidget(h)
            return b

        rk = QFrame()
        rk.setStyleSheet(
            "QFrame { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 #7C3A05, stop:1 #7C3A05); border:2px solid #B8860B;"
            " border-radius:14px; }")
        rl = QVBoxLayout(rk)
        rl.setContentsMargins(10, 8, 10, 10)
        rl.setSpacing(6)
        rl.addWidget(_bar(
            "rgba(184, 134, 11, 45)",
            "\U0001f4e2  REKLAM Y\u00d6NET\u0130M\u0130"))
        rl.addWidget(QLabel(
            "Reklam listesini se\u00e7, y\u00fckle, \u00e7al ve yay\u0131nla; "
            "reklam molas\u0131nda fon m\u00fczik oynar.",
            ))
        self._v12_c_slot = QWidget()
        self._v12_c_slot.setStyleSheet("background:transparent;")
        rl.addWidget(self._v12_c_slot, 1)
        row.addWidget(rk, 1)

        sk = QFrame()
        sk.setStyleSheet(
            "QFrame { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 #211703, stop:1 #0D0901); border:2px solid #D4AF37;"
            " border-radius:14px; }")
        sl = QVBoxLayout(sk)
        sl.setContentsMargins(10, 8, 10, 10)
        sl.setSpacing(6)
        sl.addWidget(_bar(
            "rgba(212, 175, 55, 45)",
            "\U0001f3b5  \u015eARKI L\u0130STES\u0130"))
        sl.addWidget(QLabel(
            "\u015eark\u0131lar\u0131 se\u00e7, y\u00fckle, \u00e7al; TOM bot "
            "IRC'de isteklerini toplar, s\u0131rayla \u00e7alar ve anons eder.",
            ))
        self._v12_a_slot = QWidget()
        self._v12_a_slot.setStyleSheet("background:transparent;")
        sl.addWidget(self._v12_a_slot, 1)
        row.addWidget(sk, 1)

        return row

    def _v12_gom_kartlar(self):
        try:
            if getattr(self, "_c_card", None) is not None:
                lay = QVBoxLayout(self._v12_c_slot)
                lay.setContentsMargins(0, 0, 0, 0)
                lay.addWidget(self._c_card)
                self._c_card.setVisible(True)
            if getattr(self, "_a_card", None) is not None:
                lay = QVBoxLayout(self._v12_a_slot)
                lay.setContentsMargins(0, 0, 0, 0)
                lay.addWidget(self._a_card)
                self._a_card.setVisible(True)
        except Exception as e:
            self._log(f"Kart gomme hatasi: {e}")

    def _v12_kur_icerik(self):
        self._v12_kabuklar = []
        self._v12_kabuk_stil = []

        def _k(kabuk):
            self._v12_kabuklar.append(kabuk)
            try:
                self._v12_kabuk_stil.append(kabuk.styleSheet())
            except Exception:
                self._v12_kabuk_stil.append("")
            return kabuk

        self._v12_alt_grd.addWidget(_k(self._v12_sayfa_karti(
            "\U0001f3b5 \u015eARKI L\u0130STES\u0130",
            "\u015eark\u0131 se\u00e7, y\u00fckle, kar\u0131\u015f\u0131k \u00e7al; "
            "TOM bot IRC isteklerini toplar ve s\u0131rayla \u00e7alar.",
            "#B8860B", "#D4AF37", "#D4AF37", self._a_card)), 0, 0)
        self._v12_alt_grd.addWidget(_k(self._v12_sayfa_karti(
            "\U0001f4e2 REKLAM Y\u00d6NET\u0130M\u0130",
            "Reklam listesi se\u00e7, y\u00fckle, \u00e7al; "
            "reklam molas\u0131nda fon m\u00fczik oynar.",
            "#7C3A05", "#2A1D05", "#D4AF37", self._c_card)), 0, 1)
        self._v12_alt_grd.addWidget(_k(self._v12_sayfa_karti(
            "\U0001f3a4 M\u0130KROFON Y\u00d6NET\u0130M\u0130",
            "PTT, mikrofon seviyesi, kulakl\u0131k ve otomatik miks "
            "kontrol\u00fc tek kartta.",
            "#E8892B", "#E8892B", "#E8892B", self._mix_card)), 1, 0)
        self._v12_alt_grd.addWidget(_k(self._v12_sayfa_karti(
            "\U0001f3b6 J\u0130NGLE / FON M\u00dcZ\u0130K",
            "\u015eark\u0131 aralar\u0131nda tan\u0131t\u0131m sesleri ve "
            "fon m\u00fczi\u011fi kontrol\u00fc bu kartta.",
            "#4A3507", "#B8860B", "#D4AF37", self._fon_card)), 1, 1)
        self._v12_go(0)

    def _v12_sayfa_karti(self, baslik, aciklama, r1, r2, r3, icerik):
        kabuk = QFrame()
        kabuk.setStyleSheet(
            f"QFrame {{ background:#211703; border:3px solid {r3};"
            f" border-radius:16px; }}")
        kl = QVBoxLayout(kabuk)
        kl.setContentsMargins(0, 0, 0, 10)
        kl.setSpacing(0)
        band = QFrame()
        band.setFixedHeight(48)
        band.setStyleSheet(
            f"QFrame {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            f" stop:0 {r1}, stop:1 {r2});"
            f" border-top-left-radius:13px; border-top-right-radius:13px; }}")
        bl = QHBoxLayout(band)
        bl.setContentsMargins(14, 0, 14, 0)
        bl.setSpacing(10)
        bt = QLabel(baslik)
        bt.setStyleSheet("color:#FFF4D6;font-size:16px;font-weight:bold;"
                         "background:transparent;")
        bl.addWidget(bt)
        ba = QLabel(aciklama)
        ba.setStyleSheet("color:rgba(255, 244, 214, 220);font-size:13px;"
                         "background:transparent;")
        bl.addWidget(ba, 1)
        rozet = QLabel("\u25cf AKT\u0130F")
        rozet.setStyleSheet(
            f"color:#FFF4D6;background:rgba(255, 244, 214, 40);"
            f"border:1px solid rgba(255, 244, 214, 120);border-radius:10px;"
            f"padding:3px 10px;font-size:13px;font-weight:bold;")
        bl.addWidget(rozet)
        kl.addWidget(band)
        govde = QWidget()
        govde.setAttribute(Qt.WA_StyledBackground, True)
        govde.setStyleSheet("background:#211703;")
        gl = QVBoxLayout(govde)
        gl.setContentsMargins(10, 10, 10, 10)
        if getattr(icerik, "_bar", None) is not None:
            icerik._bar.hide()
        icerik.setParent(govde)
        gl.addWidget(icerik, 1)
        kl.addWidget(govde, 1)
        return kabuk

    def _kur_v12_yayin_sayfa(self):
        y = QFrame()
        y.setStyleSheet(
            "QFrame { background:#211703; border:3px solid #5BD6A0;"
            " border-radius:16px; }")
        l = QVBoxLayout(y)
        l.setContentsMargins(16, 14, 16, 14)
        l.setSpacing(10)
        ust = QHBoxLayout()
        ust.setSpacing(16)
        canli = QFrame()
        canli.setFixedSize(112, 112)
        canli.setStyleSheet(
            "QFrame { background:qradialgradient(cx:0.5, cy:0.4, radius:0.8,"
            " fx:0.5, fy:0.4, stop:0 #5BD6A0, stop:1 #2E7D5B);"
            " border:3px solid #5BD6A0; border-radius:56px; }")
        cl = QVBoxLayout(canli)
        cl.setAlignment(Qt.AlignCenter)
        cdot = QLabel("\u25cf")
        cdot.setAlignment(Qt.AlignCenter)
        cdot.setStyleSheet("color:#FFF4D6;font-size:34px;background:transparent;")
        cl.addWidget(cdot)
        ctxt = QLabel("CANLI")
        ctxt.setAlignment(Qt.AlignCenter)
        ctxt.setStyleSheet("color:#FFF4D6;font-size:17px;font-weight:bold;"
                           "background:transparent;")
        cl.addWidget(ctxt)
        ust.addWidget(canli)
        sirs = QVBoxLayout()
        sirs.setSpacing(6)
        bas = QLabel("\U0001f4e1  YAYIN KONTROL\u00dc")
        bas.setStyleSheet("color:#5BD6A0;font-size:20px;font-weight:bold;"
                          "background:transparent;")
        sirs.addWidget(bas)
        ack = QLabel(
            "Shoutcast istasyonu a\u00e7\u0131kken rozet ye\u015fil yanar ve "
            "dinleyiciler istasyona ba\u011flanabilir.")
        ack.setStyleSheet("color:#F3D27A;font-size:13px;background:transparent;")
        ack.setWordWrap(True)
        sirs.addWidget(ack)
        butsat = QHBoxLayout()
        butsat.setSpacing(10)
        nyan = QPushButton("\u25b6  YAYINI BA\u015eLAT / DURDUR")
        nyan.setFixedHeight(40)
        nyan.setMinimumWidth(230)
        nyan.setCursor(Qt.PointingHandCursor)
        nyan.setStyleSheet(
            "QPushButton { background:#2E7D5B; color:#FFF4D6;"
            " border:1px solid #5BD6A0; border-radius:10px;"
            " font-size:14px; font-weight:bold; }"
            "QPushButton:hover { background:#5BD6A0; }")
        nyan.clicked.connect(lambda: self.connect_btn.click())
        butsat.addWidget(nyan)
        sirs.addLayout(butsat)
        ust.addLayout(sirs, 1)
        l.addLayout(ust)

        def _kutu(baslik, deger_lbl, renk):
            k = QFrame()
            k.setMinimumHeight(74)
            k.setStyleSheet(
                f"QFrame {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                f" stop:0 {renk}, stop:1 #211703);"
                f" border:2px solid #D4AF37; border-radius:12px; }}")
            kl = QVBoxLayout(k)
            kl.setContentsMargins(12, 8, 12, 8)
            kl.setSpacing(2)
            bt = QLabel(baslik)
            bt.setStyleSheet("color:#FFF4D6;font-size:13px;font-weight:bold;"
                             "background:transparent;")
            kl.addWidget(bt)
            dv = QLabel(deger_lbl)
            dv.setStyleSheet("color:#F3D27A;font-size:18px;font-weight:bold;"
                             "background:transparent;")
            kl.addWidget(dv)
            return k, dv

        self._v12_dinleyici_lbl = QLabel()
        kutu1, self._v12_dinleyici_lbl = _kutu(
            "\U0001f465 D\u0130NLEY\u0130C\u0130", "--", "#2E7D5B")
        kutu2, self._v12_sure_kutu = _kutu(
            "\u23f1 YAYIN S\u00dcRES\u0130", "00:00:00", "#D4AF37")
        kutu3, self._v12_bitrate_kutu = _kutu(
            "\u26a1 B\u0130TRATE", "128 kbps", "#7C3A05")
        ksat = QHBoxLayout()
        ksat.setSpacing(10)
        ksat.addWidget(kutu1)
        ksat.addWidget(kutu2)
        ksat.addWidget(kutu3)
        l.addLayout(ksat)
        l.addStretch(1)
        self._v12_dinleyici_timer = QTimer(self)
        self._v12_dinleyici_timer.timeout.connect(self._v12_dinleyici_tik)
        self._v12_dinleyici_timer.start(2000)
        return y

    def _v12_dinleyici_tik(self):
        eng = getattr(self, "engine", None)
        sayi = None
        if eng is not None:
            sayi = getattr(eng, "listener_count", None)
        try:
            self._v12_dinleyici_lbl.setText(
                str(sayi) if isinstance(sayi, int) else "--")
        except Exception:
            pass

    def _v12_yayin_penceresi(self):
        try:
            if getattr(self, "_v12_yayin_dlg", None) is None:
                d = QDialog(self)
                d.setWindowTitle("YAYIN KONTROL\u00dc")
                d.setStyleSheet("background:#211703;")
                dl = QVBoxLayout(d)
                dl.setContentsMargins(0, 0, 0, 0)
                dl.addWidget(self._kur_v12_yayin_sayfa())
                d.resize(700, 480)
                self._v12_yayin_dlg = d
            self._v12_yayin_dlg.show()
            self._v12_yayin_dlg.raise_()
            self._v12_yayin_dlg.activateWindow()
        except Exception as e:
            self._log(f"Yayin penceresi: {e}")

    def _v12_go(self, i):
        try:
            i = int(i)
            if not getattr(self, "_v12_kabuklar", None):
                return
            if getattr(self, "_v12_odak_timer", None) is not None:
                try:
                    self._v12_odak_timer.stop()
                except Exception:
                    pass
            _pal = palette()
            for idx, kb in enumerate(self._v12_kabuklar):
                if idx == i:
                    kb.setStyleSheet(
                        "QFrame { background:%s; border:4px solid %s;"
                        " border-radius:16px; }"
                        % (_pal["card"], _pal["text"]))
                else:
                    try:
                        kb.setStyleSheet(
                            tema_cevir(self._v12_kabuk_stil[idx]))
                    except Exception:
                        pass
            if getattr(self, "_v12_odak_timer", None) is None:
                self._v12_odak_timer = QTimer(self)
                self._v12_odak_timer.setSingleShot(True)
                self._v12_odak_timer.timeout.connect(self._v12_odak_sifirla)
            self._v12_odak_timer.start(900)
        except Exception as e:
            self._log(f"Icerik hatasi: {e}")

    def _v12_odak_sifirla(self):
        try:
            for idx, kb in enumerate(self._v12_kabuklar):
                try:
                    kb.setStyleSheet(
                        tema_cevir(self._v12_kabuk_stil[idx]))
                except Exception:
                    pass
        except Exception:
            pass

    def _v12_play(self):
        try:
            self.engine.play_next()
        except Exception as e:
            self._log(f"Calma hatasi: {e}")

    def _v12_stop(self):
        try:
            self.engine.stop_music()
        except Exception as e:
            self._log(f"Durma hatasi: {e}")

    def _v12_next(self):
        try:
            self.engine.play_next()
        except Exception as e:
            self._log(f"Sonraki sarki: {e}")

    def _v12_oto_dj(self, checked):
        try:
            self.engine.auto_dj = bool(checked)
            self.engine.modelist = "karma" if checked else "sira"
            self.engine._invalidate_preload()
            self._v12_oto_btn.setText(
                "\U0001f3a7 OTO DJ" if not checked else "\U0001f3a7 OTO DJ A\u00c7IK")
            if checked:
                self.engine.play_next()
        except Exception as e:
            self._log(f"Oto-DJ: {e}")

    def _kur_v12_info(self):
        info = QHBoxLayout()
        info.setSpacing(10)

        self._v12_kart1 = QFrame()
        self._v12_kart1.setFixedHeight(152)
        self._v12_kart1.setMinimumWidth(150)
        self._v12_kart1.setStyleSheet(
            "QFrame { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 #E8892B, stop:1 #B8860B); border:3px solid #E8892B;"
            " border-radius:16px; }")
        c1 = QVBoxLayout(self._v12_kart1)
        c1.setContentsMargins(6, 4, 6, 4)
        c1.setSpacing(2)
        mik1 = QLabel("\U0001f3a4")
        mik1.setAlignment(Qt.AlignCenter)
        mik1.setStyleSheet("font-size:44px;color:#FFF4D6;background:transparent;")
        self._v12_yayinda_lbl = QLabel("\u25cf YAYINDA")
        self._v12_yayinda_lbl.setAlignment(Qt.AlignCenter)
        self._v12_yayinda_lbl.setStyleSheet(
            "color:#5BD6A0;font-size:19px;font-weight:bold;background:transparent;")
        c1.addWidget(mik1)
        c1.addWidget(self._v12_yayinda_lbl)
        self._v12_kart1_dalga = _V12Dalga(self._v12_kart1)
        c1.addWidget(self._v12_kart1_dalga, 0, Qt.AlignCenter)
        info.addWidget(self._v12_kart1, 0)

        k2 = QFrame()
        k2.setFixedHeight(152)
        k2.setMinimumWidth(300)
        k2.setStyleSheet(
            "QFrame { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 #D4AF37, stop:1 #D4AF37); border:3px solid #F3D27A;"
            " border-radius:16px; }")
        c2 = QVBoxLayout(k2)
        c2.setContentsMargins(12, 6, 12, 6)
        c2.setSpacing(3)
        bas2 = QLabel("\U0001f3b5  \u015eU AN \u00c7ALAN \u015eARKI")
        bas2.setStyleSheet("color:#FFF4D6;font-size:13px;font-weight:bold;"
                           "background:transparent;")
        c2.addWidget(bas2)
        sirk_row = QHBoxLayout()
        sirk_row.setSpacing(10)
        self._v12_kapak = QLabel("\U0001f3b5")
        self._v12_kapak.setFixedSize(58, 58)
        self._v12_kapak.setAlignment(Qt.AlignCenter)
        self._v12_kapak.setStyleSheet(
            "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 #4A3507, stop:1 #0D0901); color:#F3D27A;"
            " font-size:28px; border:2px solid #F3D27A; border-radius:29px;")
        sirk_row.addWidget(self._v12_kapak)
        sirk_box = QVBoxLayout()
        sirk_box.setSpacing(2)
        self._v12_sarki_lbl = QLabel("yukleniyor...")
        self._v12_sarki_lbl.setStyleSheet(
            "color:#FFF4D6;font-size:16px;font-weight:bold;background:transparent;")
        self._v12_sarki_lbl.setWordWrap(True)
        sirk_box.addWidget(self._v12_sarki_lbl)
        self._v12_sure_txt = QLabel("KALAN: --:--")
        self._v12_sure_txt.setStyleSheet(
            "color:#F3D27A;font-size:13px;font-weight:bold;background:transparent;")
        sirk_box.addWidget(self._v12_sure_txt)
        sirk_row.addLayout(sirk_box, 1)
        c2.addLayout(sirk_row)
        self._v12_sure_cubugu = QProgressBar()
        self._v12_sure_cubugu.setRange(0, 1000)
        self._v12_sure_cubugu.setValue(0)
        self._v12_sure_cubugu.setTextVisible(False)
        self._v12_sure_cubugu.setFixedHeight(12)
        self._v12_sure_cubugu.setStyleSheet(
            "QProgressBar { background:#211703; border:1px solid #F3D27A;"
            " border-radius:6px; }"
            "QProgressBar::chunk { background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #F3D27A, stop:1 #FFF4D6); border-radius:6px; }")
        c2.addWidget(self._v12_sure_cubugu)
        info.addWidget(k2, 1)

        k3 = QFrame()
        k3.setFixedHeight(152)
        k3.setMinimumWidth(190)
        k3.setStyleSheet(
            "QFrame { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 #5BD6A0, stop:1 #D4AF37); border:3px solid #FFF4D6;"
            " border-radius:16px; }")
        c3 = QVBoxLayout(k3)
        c3.setContentsMargins(12, 6, 12, 6)
        c3.setSpacing(2)
        bas3 = QLabel("\U0001f4ca YAYIN B\u0130LG\u0130LER\u0130")
        bas3.setStyleSheet("color:#FFF4D6;font-size:13px;font-weight:bold;"
                           "background:transparent;")
        self._v12_bilgi_sure = QLabel("YAYIN S\u00dcRES\u0130: 00:00:00")
        self._v12_bilgi_din = QLabel("D\u0130NLEY\u0130C\u0130: SHOUTCAST ALINABILIR")
        self._v12_bilgi_br = QLabel("B\u0130TRATE: 128 kbps")
        for lbl in (self._v12_bilgi_sure, self._v12_bilgi_din,
                    self._v12_bilgi_br):
            lbl.setStyleSheet("color:#FFF4D6;font-size:13px;font-weight:bold;"
                              "background:transparent;")
        c3.addWidget(bas3)
        c3.addWidget(self._v12_bilgi_sure)
        c3.addWidget(self._v12_bilgi_din)
        c3.addWidget(self._v12_bilgi_br)
        info.addWidget(k3, 0)

        return info

    def _kur_v12_sidebar(self, body):
        from core.app_paths import resource_path as _rp
        sb = QWidget()
        sb.setFixedWidth(196)
        sb.setStyleSheet(
            "QWidget { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #211703, stop:1 #211703);"
            " border-right: 3px solid #D4AF37; }")
        lay = QVBoxLayout(sb)
        lay.setContentsMargins(8, 8, 8, 10)
        lay.setSpacing(6)

        def _btn(metin, renk, hover, slot):
            b = QPushButton(metin)
            b.setFixedHeight(44)
            b.setStyleSheet(
                f"QPushButton {{ background:{renk};"
                f" color:{metin_rengi(renk)};"
                f" border:1px solid {hover}; border-radius:10px;"
                f" font-size:14px; font-weight:bold; text-align:left;"
                f" padding-left:12px; }}"
                f"QPushButton:hover {{ background:{hover};"
                f" color:{metin_rengi(hover)}; }}")
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(slot)
            lay.addWidget(b)
            return b

        _btn("\U0001f3a4 M\u0130KROFON", "#E8892B", "#E8892B",
             lambda: self._v12_go(2))
        _btn("\U0001f4f6 YAYIN", "#2E7D5B", "#5BD6A0",
             self._v12_yayin_penceresi)
        _btn("\U0001f3b5 \u00c7ALMA L\u0130STES\u0130", "#4A3507", "#D4AF37",
             lambda: self._v12_go(0))
        _btn("\U0001f4e2 REKLAMLAR", "#7C3A05", "#B8860B",
             lambda: self._v12_go(1))
        _btn("\U0001f3b6 J\u0130NGLE", "#4A3507", "#B8860B",
             lambda: self._v12_go(3))
        _btn("\U0001f510 L\u0130SANS", "#4A3507", "#D4AF37",
             self._v12_lisans)
        self._v12_guncelle_btn = _btn(
            "\u2b06 G\u00dcNCELLE", "#4A3507", "#D4AF37",
            self._v12_guncelle)

        lay.addStretch(1)

        pix = QPixmap(_rp("panel.png"))
        logo2 = QLabel()
        if not pix.isNull():
            logo2.setPixmap(pix.scaled(176, 34, Qt.IgnoreAspectRatio,
                                       Qt.SmoothTransformation))
        logo2.setFixedHeight(36)
        logo2.setStyleSheet("background:#0D0901;border-radius:6px;")
        lay.addWidget(logo2, 0, Qt.AlignCenter)

        self._v12_dalga = _V12Dalga(sb)
        self._v12_dalga.setStyleSheet("background:transparent;")
        lay.addWidget(self._v12_dalga)
        self._v12_dalga_timer = QTimer(self)
        self._v12_dalga_timer.timeout.connect(self._v12_dalga_tik)
        self._v12_dalga_timer.start(130)

        body.addWidget(sb)

    def _toggle_mic_v12(self):
        m = getattr(self, "mixer", None) or getattr(self, "_mix_card", None)
        if m is not None:
            m.show()
            m.raise_()
            m.activateWindow()

    def _v12_lisans(self):
        try:
            from ui.lisans_ekrani import LisansEkrani
            w = getattr(self, "_v12_lisans_ekran", None)
            if w is None or not isinstance(w, LisansEkrani):
                w = LisansEkrani()
                w._kapatta_uygulama_kapanir = False
                self._v12_lisans_ekran = w
            w.show()
            w.raise_()
            w.activateWindow()
        except Exception as e:
            self._log("Lisans ekrani acilamadi: %s" % e)

    def _v12_guncelle(self):
        if getattr(self, "_v12_guncelle_islem", False):
            return
        btn = getattr(self, "_v12_guncelle_btn", None)
        self._v12_guncelle_islem = True
        if btn is not None:
            btn.setEnabled(False)
            btn.setText("\u23f3 KONTROL ED\u0130L\u0130YOR...")

        class _KontrolThread(QThread):
            bitti = pyqtSignal(object)

            def run(self):
                from core import guncelleme
                try:
                    self.bitti.emit(guncelleme.kontrol())
                except Exception:
                    self.bitti.emit(None)

        th = _KontrolThread(self)
        self._v12_guncelle_thread = th
        th.bitti.connect(
            lambda plan: self._v12_guncelle_kontrol_sonuc(plan, btn))
        th.start()

    def _v12_guncelle_kontrol_sonuc(self, plan, btn):
        self._v12_guncelle_thread = None
        if btn is not None:
            btn.setEnabled(True)
            btn.setText("\u2b06 G\u00dcNCELLE")
        if plan is None:
            self._v12_guncelle_islem = False
            QMessageBox.warning(
                self, "G\u00fcncelleme",
                "G\u00fcncelleme kontrol\u00fc ba\u015far\u0131s\u0131z. "
                "\u0130nternet ba\u011flant\u0131s\u0131n\u0131 kontrol edin.")
            return
        if not plan.get("var"):
            self._v12_guncelle_islem = False
            QMessageBox.information(
                self, "G\u00fcncelleme",
                "G\u00fcncel s\u00fcr\u00fcm\u00fc kullan\u0131yorsunuz.")
            return
        cevap = QMessageBox.question(
            self, "G\u00fcncelleme",
            "Yeni g\u00fcncelleme var (%d dosya). "
            "Y\u00fcklenip yeniden ba\u015flat\u0131ls\u0131n m\u0131?"
            % len(plan.get("degisen", [])),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if cevap != QMessageBox.Yes:
            self._v12_guncelle_islem = False
            return
        if btn is not None:
            btn.setEnabled(False)
            btn.setText("\u23f3 Y\u00dcKLEN\u0130YOR...")

        class _YukleThread(QThread):
            bitti = pyqtSignal(bool)

            def __init__(self, plan, parent=None):
                super().__init__(parent)
                self.plan = plan

            def run(self):
                from core import guncelleme
                try:
                    self.bitti.emit(bool(guncelleme.guncelle(self.plan)))
                except Exception:
                    self.bitti.emit(False)

        th = _YukleThread(plan, self)
        self._v12_guncelle_thread = th
        th.bitti.connect(lambda ok: self._v12_guncelle_yukle_sonuc(ok, btn))
        th.start()

    def _v12_guncelle_yukle_sonuc(self, ok, btn):
        self._v12_guncelle_thread = None
        self._v12_guncelle_islem = False
        if btn is not None:
            btn.setEnabled(True)
            btn.setText("\u2b06 G\u00dcNCELLE")
        if not ok:
            QMessageBox.warning(
                self, "G\u00fcncelleme",
                "G\u00fcncelleme y\u00fcklenemedi. "
                "\u0130nternet ba\u011flant\u0131s\u0131n\u0131 kontrol edip "
                "tekrar deneyin.")
            return
        self._v12_guncelle_yeniden_baslat()

    def _v12_guncelle_yeniden_baslat(self):
        import subprocess
        import sys
        if getattr(sys, "frozen", False):
            komut = [sys.executable] + list(sys.argv[1:])
            calisma = os.path.dirname(sys.executable)
        else:
            ana = os.path.abspath(
                os.path.join(os.path.dirname(__file__), "..", "main.py"))
            komut = [sys.executable, ana] + list(sys.argv[1:])
            calisma = os.path.dirname(ana)
        bayrak = 0
        if sys.platform == "win32":
            bayrak = (getattr(subprocess, "DETACHED_PROCESS", 0)
                      | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        try:
            subprocess.Popen(komut, cwd=calisma, creationflags=bayrak)
        except Exception as e:
            self._log("Yeniden ba\u015flatma hatasi: %s" % e)
            return
        QApplication.quit()

    def _v12_temalar(self):
        """Tema secim penceresini acar; Uygula secili temayi canli uygular."""
        try:
            from ui.tema_penceresi import TemaPenceresi
            eski = getattr(self, "_v12_tema_ekran", None)
            if eski is not None:
                try:
                    eski.close()
                    eski.deleteLater()
                except Exception:
                    pass
            w = TemaPenceresi(self, uygula=self._apply_theme)
            self._v12_tema_ekran = w
            w.show()
            w.raise_()
            w.activateWindow()
        except Exception as e:
            self._log("Tema penceresi acilamadi: %s" % e)

    def _v12_dalga_tik(self):
        eng = getattr(self, "engine", None)
        if eng is None:
            return
        import math
        caliyor = bool(getattr(eng, "current", None))
        if caliyor:
            g = 0.5 + 0.5 * abs(math.sin(time.time() * 2.3
                                        + (_random.random() * 0.5)))
        else:
            g = 0.08 + 0.05 * abs(math.sin(time.time() * 0.7))
        self._v12_dalga.ayarla(g)
        if hasattr(self, "_v12_kart1_dalga"):
            self._v12_kart1_dalga.ayarla(g)

    def _card_css(self, card):
        t = palette()
        card.setStyleSheet(
            f"QFrame#panelCard {{ background-color:{t['card']};"
            f" border:2px solid {t['border']}; border-radius:14px; }}")
        card.repaint_bar()

    def _apply_palette(self):
        self.setStyleSheet(theme_qss())
        self.time_label.setStyleSheet(
            f"color:{palette()['yellow']};font-weight:bold;font-size:21px;"
            f"background:transparent;")
        self.auto_reconnect_check.setStyleSheet(
            f"QCheckBox {{ color:{palette()['sub']}; font-size:14px;"
            f" font-weight:bold; spacing:8px; }}"
            + _tik_qss())
        if hasattr(self, "mixer") and hasattr(self.mixer, "cihaz_lbl"):
            renk = palette()["sub"]
            self.mixer.cihaz_lbl.setStyleSheet(
                f"color:{renk};font-size:13px;font-weight:bold;"
                "background:transparent;")
            for chk in (self.mixer.temiz_ses_check,
                        self.mixer.cihaz_auto_check):
                chk.setStyleSheet(
                    f"QCheckBox {{ color:{renk}; font-size:13px;"
                    " font-weight:bold; spacing:6px; }"
                    + _tik_qss())
        if hasattr(self, "_cards_list"):
            for c in self._cards_list:
                try:
                    c._apply_palette()
                    c.repaint_bar()
                    c.update()
                except Exception:
                    pass

    def _build_signals(self):
        self._conn_state.connect(self._on_conn_state)
        self._conn_msg.connect(self._conn_status)
        self._kicked.connect(self._on_kicked)
        self._engine_msg.connect(self._engine_status)
        self._song_changed.connect(self._on_song_change)
        self._talking_changed.connect(self._on_talking_change)
        self._single_state.connect(self._on_single_state)
        self._ad_state.connect(self._on_ad_state)
        self._audio_dev_evt.connect(self._on_audio_device)
        self._reload_req.connect(self._reload_everything)
        self._log_req.connect(self._log)
        self.conn.on_status = self._conn_msg.emit
        self.conn.on_state_change = self._conn_state.emit
        self.conn.on_kick = self._kicked.emit
        self.engine.on_status = self._engine_msg.emit
        self.engine.on_song_change = self._song_changed.emit
        self.engine.on_talking_change = self._talking_changed.emit
        self.engine.on_single_state = self._single_state.emit
        self.engine.on_ad_state = self._ad_state.emit
        self.engine.on_audio_device_change = self._audio_dev_evt.emit

    def _conn_status(self, text):
        self._log(text)

    def _engine_status(self, text):
        self._log(text)

    def _on_single_state(self, active, title):
        if active:
            self._log(f"Single/reklam caliyor - muzik kislildi: {title}")
        else:
            self._log("Single/reklam bitti, sarki sesi eski seviyesine acildi.")
            if str(title or "").startswith("Gelen Mesaj"):
                self._mesaj_okunuyor = False
                self._mesaj_sirasiyla_oku()

    def _on_ad_state(self, active, title):
        if hasattr(self, "_c_card"):
            self._c_card.reload()

    def _setup_ui(self):
        from ui.dj_theme import THEMES, DragBar
        from ui.v12_radyo import _Wifi
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 8, 12, 10)
        root.setSpacing(8)

        bar = DragBar(SURUM_ADI, self,
                      height=40, accent=palette()["accent"])
        bar.setMinimumHeight(40)
        arr = bar.layout()
        arr.setSpacing(6)

        _logo_pix = QPixmap(resource_path("panel.png"))
        if not _logo_pix.isNull():
            self._v12_logo = QLabel()
            self._v12_logo.setPixmap(_logo_pix.scaled(
                200, 40, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
            self._v12_logo.setFixedSize(200, 40)
            self._v12_logo.setStyleSheet(
                "background:#0D0901;border:none;border-radius:6px;")
            arr.insertWidget(0, self._v12_logo)

        self.saat_lbl = QLabel("--:--:--  --.--.----")
        self.saat_lbl.setStyleSheet(
            "color:#FFF4D6;font-size:15px;font-weight:bold;"
            "background:transparent;padding:0 8px;")
        self.onair_hdr = QLabel("\u25cf YAYINDA")
        self.onair_hdr.setStyleSheet(
            "color:#5BD6A0;font-size:14px;font-weight:bold;"
            "background:transparent;padding:0 8px;")
        arr.addWidget(self.onair_hdr, 0, Qt.AlignRight)
        arr.addWidget(self.saat_lbl, 0, Qt.AlignRight)
        self._v12_saat_timer = QTimer(self)
        self._v12_saat_timer.timeout.connect(self._v12_saat_tik)
        self._v12_saat_timer.start(1000)
        self._v12_saat_tik()
        self.theme_combo = QComboBox()
        self.theme_combo.setObjectName("headCb")
        for name in TEMA_SECENEKLERI:
            self.theme_combo.addItem(name, name)
        self.theme_combo.setMaximumWidth(150)
        self.theme_combo.setCurrentText(load_theme())
        self.theme_combo.currentIndexChanged.connect(self._on_theme_picked)
        self.theme_btn = QPushButton("\U0001fa84")
        self.theme_btn.setObjectName("headBtn")
        self.theme_btn.setToolTip("Sonraki tema")
        self.theme_btn.setFixedWidth(44)
        self.theme_btn.clicked.connect(self._cycle_theme)
        arr.addWidget(self.theme_btn, 0, Qt.AlignRight)
        arr.addWidget(self.theme_combo, 0, Qt.AlignRight)
        a_btn = QPushButton("\U0001f3ad A")
        a_btn.setObjectName("headBtn")
        a_btn.setCheckable(True)
        a_btn.setChecked(True)
        a_btn.setToolTip("A - \u015eARKI L\u0130STES\u0130 g\u00f6ster/gizle")
        a_btn.clicked.connect(self._toggle_a)
        b_btn = QPushButton("\U0001f5d3 B")
        b_btn.setObjectName("headBtn")
        b_btn.setCheckable(True)
        b_btn.setChecked(True)
        b_btn.setToolTip("B - B\u0130TEN \u015eARKILAR g\u00f6ster/gizle")
        b_btn.clicked.connect(self._toggle_b)
        c_btn = QPushButton("\U0001f4e2 C")
        c_btn.setObjectName("headBtn")
        c_btn.setCheckable(True)
        c_btn.setChecked(True)
        c_btn.setToolTip("C - RADYO SINGLE g\u00f6ster/gizle")
        c_btn.clicked.connect(self._toggle_c)
        m_btn = QPushButton("M\u0130KSER")
        m_btn.setObjectName("headBtn")
        m_btn.setCheckable(True)
        m_btn.setChecked(True)
        m_btn.setToolTip("DJ M\u0130KSER penceresini g\u00f6ster/gizle")
        m_btn.clicked.connect(self._toggle_mix)
        f_btn = QPushButton("FON")
        f_btn.setObjectName("headBtn")
        f_btn.setCheckable(True)
        f_btn.setChecked(True)
        f_btn.setToolTip("FON M\u00dcZ\u0130K penceresini g\u00f6ster/gizle")
        f_btn.clicked.connect(self._toggle_fon)
        sets_btn = QPushButton("AYARLAR \u2699")
        sets_btn.setObjectName("headBtn")
        sets_btn.clicked.connect(self._open_settings)
        irc_btn = QPushButton("BOT \U0001f916")
        irc_btn.setObjectName("headBtn")
        irc_btn.setToolTip("Radyo Bot ayarlari (Okey / IRC)")
        irc_btn.clicked.connect(self._open_irc_settings)
        ai_btn = QPushButton("AP\u0130 \u26a1")
        ai_btn.setObjectName("headBtn")
        ai_btn.setToolTip("Yapay zeka (Gemini) ayarlari")
        ai_btn.clicked.connect(self._open_settings)
        for w in (a_btn, b_btn, c_btn, m_btn, f_btn, irc_btn, sets_btn, ai_btn):
            arr.addWidget(w, 0, Qt.AlignRight)
        self._api_wifi = _Wifi()
        self._api_wifi.setToolTip("AI API baglant\u0131 durumu")
        self._api_wifi.set_bagli(self._api_hazir())
        arr.addWidget(self._api_wifi, 0, Qt.AlignRight)
        for _w in (self.theme_btn, self.theme_combo,
                   a_btn, b_btn, c_btn, m_btn, f_btn,
                   sets_btn, irc_btn):
            _w.hide()
        close_btn = _dot_btn("\u2212", "K\u00fc\u00e7\u00fclt")
        close_btn.clicked.connect(self._minimize_to_mini)
        x_btn = _dot_btn("\u2715", "Kapat", close=True)
        x_btn.clicked.connect(self.close)
        arr.addWidget(close_btn, 0, Qt.AlignRight)
        arr.addWidget(x_btn, 0, Qt.AlignRight)
        bar.hide()
        root.addWidget(bar)
        self._header_buttons = {"A": a_btn, "B": b_btn, "C": c_btn,
                                "M": m_btn, "F": f_btn}
        self._header_buttons["MINI"] = close_btn
        self._header_buttons["X"] = x_btn

        top = QHBoxLayout()
        self.now_playing = NowPlayingLabel()
        top.addWidget(self.now_playing, 1)
        self.time_label = QLabel("-:-- / -:--")
        self.time_label.setStyleSheet("color:#FFF4D6;font-weight:bold;font-size:16px;")
        top.addWidget(self.time_label)
        self.live_badge = QLabel("\u26d4 YAYINDA DEGIL")
        self.live_badge.setAlignment(Qt.AlignCenter)
        self.live_badge.setMinimumWidth(150)
        self.live_badge.setStyleSheet(
            "background:#7C3A05;color:#E8892B;border:1px solid #E8892B;"
            "border-radius:10px;padding:5px 12px;font-size:13px;font-weight:bold;")
        self.connect_btn = QPushButton("BAGLAN")
        self.connect_btn.setObjectName("accentBtn")
        self.connect_btn.setMinimumHeight(36)
        self.connect_btn.setMinimumWidth(150)
        self.connect_btn.clicked.connect(self._on_connect_clicked)
        self.auto_reconnect_check = QCheckBox("OTO BAGLAN")
        self.auto_reconnect_check.setToolTip("Kesilirse 4 saniyede bir tekrar baglanir")
        self.auto_reconnect_check.setChecked(self.auto_reconnect)
        self.auto_reconnect_check.toggled.connect(self._on_auto_reconnect)
        self.connect_btn.hide()
        self.auto_reconnect_check.hide()
        self.now_playing.hide()
        self.time_label.hide()
        self.live_badge.hide()
        root.addLayout(top)

        self.gecici_label = QLabel("")
        self.gecici_label.setWordWrap(True)
        self.gecici_label.setStyleSheet(
            "color:#F3D27A;font-size:15px;font-weight:bold;"
            "background:rgba(33, 23, 3, 0.55);border:1px solid #8A6512;"
            "border-radius:8px;padding:6px 10px;")
        self.gecici_label.hide()
        root.addWidget(self.gecici_label)
        self._gecici_timer = QTimer(self)
        self._gecici_timer.setSingleShot(True)
        self._gecici_timer.timeout.connect(self.gecici_label.hide)

        self._istek_kutusu = QWidget()
        self._istek_kutusu.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self._istek_kutusu.setAttribute(Qt.WA_TranslucentBackground)
        self._istek_kutusu.setFixedSize(800, 50)
        self._istek_kutu_label = QLabel(self._istek_kutusu)
        self._istek_kutu_label.setGeometry(0, 0, 800, 50)
        self._istek_kutu_label.setWordWrap(True)
        self._istek_kutu_label.setStyleSheet(
            "background:rgba(33, 23, 3, 235);"
            "color:#F3D27A;font-size:14px;font-weight:bold;"
            "border:1px solid #8A6512;border-radius:8px;padding:6px 12px;")
        self._istek_kutu_timer = QTimer(self)
        self._istek_kutu_timer.setSingleShot(True)
        self._istek_kutu_timer.timeout.connect(self._istek_kutusu.hide)

        self._fal_kutusu = QWidget()
        self._fal_kutusu.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self._fal_kutusu.setAttribute(Qt.WA_TranslucentBackground)
        self._fal_kutusu.setFixedSize(900, 150)
        self._fal_kutu_label = QLabel(self._fal_kutusu)
        self._fal_kutu_label.setGeometry(0, 0, 900, 150)
        self._fal_kutu_label.setWordWrap(True)
        self._fal_kutu_label.setStyleSheet(
            "background:rgba(33, 23, 3, 240);"
            "color:#F3D27A;font-size:15px;font-weight:bold;"
            "border:1px solid #4A3507;border-radius:10px;padding:8px 14px;")
        self._fal_kutu_timer = QTimer(self)
        self._fal_kutu_timer.setSingleShot(True)
        self._fal_kutu_timer.timeout.connect(self._fal_kutusu.hide)

        self._kose_kutusu = QWidget()
        self._kose_kutusu.setWindowFlags(
            Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self._kose_kutusu.setAttribute(Qt.WA_TranslucentBackground)
        self._kose_kutusu.setFixedSize(920, 440)
        self._kose_kutu_label = QLabel(self._kose_kutusu)
        self._kose_kutu_label.setGeometry(0, 0, 920, 440)
        self._kose_kutu_label.setWordWrap(True)
        self._kose_kutu_label.setStyleSheet(
            "background:rgba(33, 23, 3, 240);"
            "color:#F3D27A;font-size:15px;font-weight:bold;"
            "border:1px solid #8A6512;border-radius:10px;padding:10px 16px;")
        self._kose_kutu_timer = QTimer(self)
        self._kose_kutu_timer.setSingleShot(True)
        self._kose_kutu_timer.timeout.connect(self._kose_kutusu.hide)

        self._desk = QWidget()
        _body = QHBoxLayout()
        _body.setSpacing(10)
        _body.setContentsMargins(0, 8, 0, 8)
        self._kur_v12_sidebar(_body)
        _orta = QVBoxLayout()
        _orta.setSpacing(8)
        _orta.addLayout(self._kur_v12_info(), 0)
        _orta.addLayout(self._kur_v12_transport(), 0)
        self._v12_alt_grd = QGridLayout()
        self._v12_alt_grd.setSpacing(10)
        _orta.addLayout(self._v12_alt_grd, 1)
        _body.addLayout(_orta, 1)
        _govde = QFrame(self)
        _govde.setStyleSheet(
            "QFrame { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 #211703, stop:1 #0D0901); border:1px solid #4A3507;"
            " border-radius:16px; }")
        _gL = QVBoxLayout(_govde)
        _gL.setContentsMargins(10, 10, 10, 10)
        _gL.addLayout(_body, 1)
        _govde.hide()
        self._govde = _govde
        self._desk.hide()
        from ui.v12_radyo import V12Radyo
        self._kur = V12Radyo(self)
        root.addWidget(self._kur, 1)

        self._mix_card = MixerCard(self._desk, self)
        self.mixer = self._mix_card
        self.mixer.bind(self._on_ptt, self._on_auto_mic,
                        self._on_mic_volume, self._on_boost)
        self.mixer._temiz_ses_handler = self._on_temiz_ses
        self.mixer._cihaz_auto_handler = self._on_cihaz_auto
        (self.ptt_btn, self.speak_ind, self.scope, self.auto_mic_check,
         self.mic_vol_slider, self.mic_vol_value, self.mic_meter,
         self.music_meter, self.out_meter) = (
            self.mixer.ptt_btn, self.mixer.speak_ind, self.mixer.scope,
            self.mixer.auto_mic_check, self.mixer.mic_vol_slider,
            self.mixer.mic_vol_value, self.mixer.mic_meter,
            self.mixer.music_meter, self.mixer.out_meter)

        self._fon_card = FonMuzikCard(self._desk, self)
        self.fon_toggle = self._fon_card.fon_toggle
        self.auto_dj_check = self._fon_card.auto_dj_check
        self.ai_anons_check = self._fon_card.ai_anons_check
        self.high_prio_check = self._fon_card.high_prio_check
        self.booth_check = self._fon_card.booth_check
        self.mute_check = self._fon_card.mute_check
        self.vol_slider = self._fon_card.vol_slider
        self.vol_value = self._fon_card.vol_value
        self.play_btn = self._fon_card.play_btn
        self.pause_btn = self._fon_card.pause_btn
        self.duck_bar = self._fon_card.duck_bar
        self.duck_fill = self._fon_card.duck_fill

        self._a_card = SongListCard(self._desk, self)
        self._b_card = PlayedCard(self._desk, self)
        self._c_card = SingleCard(self._desk, self)
        self._layout_cards()
        self._v12_kur_icerik()

        foot = QHBoxLayout()
        foot.setContentsMargins(14, 6, 14, 6)
        foot.setSpacing(12)
        self.status_label = QLabel("Durum: bagli degil")
        self.status_label.setStyleSheet(
            "font-size:18px;font-weight:bold;color:#5BD6A0;"
            "background:transparent;border:none;")
        self.status_label.hide()
        foot.addWidget(self.status_label)
        root.addLayout(foot)

        self.single_check = self._c_card.single_check
        self.single_combo = self._c_card.single_combo
        self.single_status_lbl = self._c_card.single_status_lbl
        self.reklam_cur_lbl = self._c_card.reklam_cur_lbl
        self._log("Hazir. Ayarlar'dan bilgileri gir, BAGLAN ile yayina basla.")
        self._arrange_pending = True

    def _first_arrange(self):
        try:
            has_saved = bool(_load_dj_config().get("card_geometry"))
        except Exception:
            has_saved = False
        if not has_saved:
            self._auto_arrange(())
            self._save_card_layout()

    def _layout_cards(self):
        cards = {
            "M": self._mix_card,
            "F": self._fon_card,
            "A": self._a_card,
            "B": self._b_card,
            "C": self._c_card,
        }
        for key, card in cards.items():
            card._card_key = key
        self._cards_list = [cards["A"], cards["B"], cards["C"],
                            cards["M"], cards["F"]]
        self._def_cards = cards
        desk = self._desk
        saved = {}
        try:
            saved = (_load_dj_config().get("card_geometry") or {})
        except Exception:
            saved = {}
        restored = set()
        for key, card in cards.items():
            geo = saved.get(key)
            if not geo:
                continue
            try:
                fit_w = max(card.minimumWidth(), card.sizeHint().width())
                fit_h = max(card.minimumHeight(), card.sizeHint().height())
                w = max(fit_w, int(geo.get("w", card.width())))
                h = max(fit_h, int(geo.get("h", card.height())))
                x = int(geo.get("x", card.x()))
                y = int(geo.get("y", card.y()))
                card.resize(w, h)
                card.move(x, y)
                card.setVisible(bool(geo.get("visible", True)))
                restored.add(key)
            except Exception:
                pass
        if not restored:
            restored = set()
        self._restored_cards = restored

    def _clamp_cards_to_desk(self):
        desk = self._desk
        if desk is None:
            return
        for card in getattr(self, "_cards_list", []):
            if not card.isVisible():
                continue
            x = max(0, min(card.x(), desk.width() - card.width()))
            y = max(0, min(card.y(), desk.height() - card.height()))
            if (x, y) != (card.x(), card.y()):
                card.move(x, y)

    def _auto_arrange(self, skip=()):
        desk = self._desk
        cards = self._def_cards
        dw, dh = desk.width(), desk.height()
        if dw < 120 or dh < 120:
            return
        marg = 14
        gap = 14
        top_y = 14
        m_minh = cards["M"].minimumHeight()
        a_minh = cards["A"].minimumHeight()
        c_minh = cards["C"].minimumHeight()
        bottom_min = max(a_minh, c_minh, 180)
        avail = dh - 2 * marg - gap
        if avail >= m_minh + bottom_min:
            extra = avail - m_minh - bottom_min
            rh1 = m_minh + int(extra * 0.55)
            rh2 = avail - rh1
        else:
            rh2 = max(120, min(bottom_min, avail - 120))
            rh1 = max(0, avail - rh2)
        rh1 = max(0, min(rh1, avail - 120))
        rh2 = max(0, avail - rh1)

        mw = int((dw - 3 * marg - 2 * gap) / 3)
        mw = max(mw, cards["M"].minimumWidth())
        remainder_w = dw - marg - mw - gap - marg
        fw = max(cards["F"].minimumWidth(), min(cards["F"].width(),
                                                max(mw, remainder_w)))
        fh = max(cards["F"].minimumHeight(), min(cards["F"].height(), rh1))

        m_geo = (marg, top_y, mw, rh1)
        f_geo = (marg + mw + gap, top_y, fw, min(fh, rh1))

        ay = top_y + rh1 + gap
        cw = int((dw - 2 * marg - 2 * gap) / 3)
        a_geo = (marg, ay, cw, rh2)
        b_geo = (marg + cw + gap, ay, cw, rh2)
        c_geo = (marg + 2 * (cw + gap), ay, cw, rh2)

        geos = {"M": m_geo, "F": f_geo,
                "A": a_geo, "B": b_geo, "C": c_geo}
        for key, (cx, cy, cw_geo, ch_geo) in geos.items():
            card = cards[key]
            if card._card_key in skip:
                continue
            if cy + ch_geo > dh:
                ch_geo = max(120, dh - cy - marg)
            if cx + cw_geo > dw:
                cw_geo = max(card.minimumWidth(), dw - cx - marg)
            card.resize(int(cw_geo), int(ch_geo))
            card.move(int(cx), int(cy))
            card.show()
            card.raise_()

    def _save_card_layout(self):
        try:
            cards = getattr(self, "_cards_list", [])
            if not cards:
                return
            dj = _load_dj_config()
            geo = {}
            for card in cards:
                key = getattr(card, "_card_key", None)
                if not key:
                    continue
                g = card.geometry()
                geo[key] = {
                    "x": int(g.x()), "y": int(g.y()),
                    "w": int(g.width()), "h": int(g.height()),
                    "visible": not card.isHidden(),
                }
            dj["card_geometry"] = geo
            _save_dj_config(dj)
        except Exception:
            pass

    def _toggle_a(self, checked):
        if hasattr(self, "_a_card"):
            self._a_card.setVisible(bool(checked))
            self._a_card.raise_()
        self._save_card_layout()

    def _toggle_b(self, checked):
        if hasattr(self, "_b_card"):
            self._b_card.setVisible(bool(checked))
            self._b_card.raise_()
        self._save_card_layout()

    def _toggle_c(self, checked):
        if hasattr(self, "_c_card"):
            self._c_card.setVisible(bool(checked))
            self._c_card.raise_()
        if hasattr(self, "_header_buttons") and "C" in self._header_buttons:
            self._header_buttons["C"].setChecked(bool(checked))
        self._save_card_layout()

    def _toggle_mix(self, checked):
        if hasattr(self, "_mix_card"):
            self._mix_card.setVisible(bool(checked))
            self._mix_card.raise_()
        if hasattr(self, "_header_buttons") and "M" in self._header_buttons:
            self._header_buttons["M"].setChecked(bool(checked))
        self._save_card_layout()

    def _toggle_fon(self, checked):
        if hasattr(self, "_fon_card"):
            self._fon_card.setVisible(bool(checked))
            self._fon_card.raise_()
        if hasattr(self, "_header_buttons") and "F" in self._header_buttons:
            self._header_buttons["F"].setChecked(bool(checked))
        self._save_card_layout()

    def _cycle_theme(self):
        names = list(TEMA_SECENEKLERI)
        cur = load_theme()
        try:
            nxt = names[(names.index(cur) + 1) % len(names)]
        except ValueError:
            nxt = names[0]
        self._apply_theme(nxt)

    def _on_theme_picked(self, idx):
        name = self.theme_combo.currentData()
        if name:
            self._apply_theme(name)

    def _apply_theme(self, name):
        from ui import dj_theme
        save_theme(name)
        self._apply_palette()
        self._reload_everything()
        dj_theme.tema_uygula(self, name)
        try:
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentText(name)
            self.theme_combo.blockSignals(False)
        except Exception:
            pass
        self._log(f"Tema degistirildi: {name}")

    def _minimize_to_mini(self):
        self.showMinimized()

    def _pool_config(self):
        return _load_dj_config()

    def _load_fields(self, cfg):
        self.auto_mic_check.setChecked(cfg.get("auto_mic", False))
        self.auto_dj_check.setChecked(cfg.get("auto_dj", False))
        self.ai_anons_check.setChecked(
            bool(cfg.get("voice_anons_enabled", False)))
        try:
            self.engine.voice_anons_enabled = bool(
                cfg.get("voice_anons_enabled", False))
        except Exception:
            pass
        self._ai_anons_sync(bool(cfg.get("voice_anons_enabled", False)))
        self.high_prio_check.setChecked(
            bool(cfg.get("high_priority", False)))
        self.mute_check.setChecked(cfg.get("mute", False))
        self.booth_check.setChecked(cfg.get("booth", True))
        self.engine.set_auto_mic(self.auto_mic_check.isChecked())
        self.engine.auto_dj = self.auto_dj_check.isChecked()
        self.engine.set_booth_mute(self.mute_check.isChecked())
        self.engine._booth_enabled = self.booth_check.isChecked()
        vol = cfg.get("volume", 100)
        if isinstance(vol, (int, float)):
            self.vol_slider.setValue(int(vol))
        mic_vol = cfg.get("mic_volume", 100)
        if isinstance(mic_vol, (int, float)):
            self.mic_vol_slider.setValue(int(mic_vol))
        boost = cfg.get("mic_boost", 18)
        if isinstance(boost, (int, float)):
            self.mixer.boost_slider.setValue(int(boost))
            self.mixer.boost_value.setText(f"{int(boost)} dB")
            self.engine.set_mic_boost_db(boost)
        self.engine.auto_reconnect = False
        self.engine.set_mic_device(cfg.get("mic_device"))
        self.engine.set_bt_headset_auto(cfg.get("bt_headset_auto", True))
        self.engine.set_output_device(None)
        minv = cfg.get("single_auto_min", 5)
        self.single_combo.setCurrentIndex(self.single_combo.findText(f"{minv} dk"))
        auto = bool(cfg.get("single_auto", False))
        self.single_check.setChecked(auto)
        self.engine.set_ads_enabled(auto)
        try:
            self._kur._reklam_ui_senkron()
        except Exception:
            pass

    def _open_settings(self):
        dlg = DjSettingsDialog(self)
        if dlg.exec_() == dlg.Accepted:
            self._kulaklik_yenile()
        else:
            self._log("Ayarlar degistirilmedi.")

    def _kulaklik_yenile(self):
        """Ayarlar'daki KAYDET ile birebir ayni islem.

        Sol menudeki KULAKLIK YENILE butonu de dogrudan burayi cagirir;
        boylece ayarlar uygulanir, cikis cihazi yeniden baglanir ve
        otomatik cihaz algilamasi yeniden kurulur.
        """
        eski_bag = (getattr(self.conn, "host", ""),
                    getattr(self.conn, "port", None),
                    getattr(self.conn, "password", ""),
                    getattr(self.conn, "mount", ""),
                    getattr(self.conn, "server_type", ""),
                    getattr(self.conn, "name", ""),
                    getattr(self.conn, "description", ""))
        f = self._pool_config()
        self.dj_name = (f.get("dj_name") or "DJ").strip() or "DJ"
        if self._mini is not None:
            self._mini.apply_station(self.dj_name)
        self.engine.set_mic_device(f.get("mic_device"))
        self.engine.set_bt_headset_auto(f.get("bt_headset_auto", True))
        self.engine.set_output_device(None)
        self.auto_reconnect = bool(f.get("auto_reconnect", False))
        self.auto_reconnect_check.setChecked(self.auto_reconnect)
        self.ai_anons_check.setChecked(
            bool(f.get("voice_anons_enabled", False)))
        self._save_full()
        self.conn.configure(
            f.get("host", ""), f.get("port", self.conn.DEFAULT_PORT),
            f.get("password", ""), f.get("mount") or "/live",
            name=f.get("dj_name", ""), description=f.get("slogan", ""),
            server_type=f.get("server_type", "icecast"))
        yeni_bag = (getattr(self.conn, "host", ""),
                    getattr(self.conn, "port", None),
                    getattr(self.conn, "password", ""),
                    getattr(self.conn, "mount", ""),
                    getattr(self.conn, "server_type", ""),
                    getattr(self.conn, "name", ""),
                    getattr(self.conn, "description", ""))
        self._log("Ayarlar harici pencerede kaydedildi.")
        if self.conn.is_connected and eski_bag != yeni_bag:
            self._son_shoutcast_metadata = None
            self.conn.stop()
            self.conn.start(reconnect=self.auto_reconnect, delay=4.0)
        else:
            try:
                if self.conn.is_connected and self.engine.current:
                    self._guncelle_shoutcast_metadata(
                        self.engine.current[1], force=True)
            except Exception:
                pass

    def _open_irc_settings(self):
        dlg = IrcSettingsDialog(
            self, bot=self._tom_bot,
            on_connect=lambda: self._start_irc_bot(force=True),
            on_disconnect=self._stop_irc_bot)
        res = dlg.exec_()
        if res == 10:
            self._start_irc_bot()
        elif res == 11:
            self._stop_irc_bot()
            self._log("Bot baglantisi kesildi.")
        elif res == dlg.Accepted:
            self._log("Bot ayarlari kaydedildi.")
        else:
            self._log("Bot ayarlari degistirilmedi.")

    def _on_ai_anons_toggle(self, v):
        _save_dj_config({"voice_anons_enabled": bool(v)})
        try:
            self.engine.voice_anons_enabled = bool(v)
            if not v:
                self.engine.stop_voice_anons()
        except Exception:
            pass
        self._ai_anons_sync(bool(v))
        if v:
            self._log("AI sesli anons acik (isaretli kutu).")
        else:
            self._log("AI sesli anons kapali - yayinda konusmayacak (aninda kesildi).")

    def _ai_anons_sync(self, v):
        for cb in (getattr(self, "ai_anons_check", None),
                   getattr(self, "_v12_ai_anons_cb", None),
                   getattr(getattr(self, "_kur", None), "tr_ai_anons", None)):
            if cb is not None and cb.isChecked() != bool(v):
                cb.blockSignals(True)
                cb.setChecked(bool(v))
                cb.blockSignals(False)

    def _on_high_prio_toggle(self, v):
        from core.oncelik import set_priority
        _save_dj_config({"high_priority": bool(v)})
        set_priority(bool(v))
        if v:
            self._log("Yuksek oncelik acik - uygulama onceligi 'Yukari'.")
        else:
            self._log("Yuksek oncelik kapali - uygulama 'Normal' oncelikte.")

    def _save_full(self):
        dj = _load_dj_config()
        dj["auto_mic"] = self.auto_mic_check.isChecked()
        dj["auto_dj"] = self.auto_dj_check.isChecked()
        dj["voice_anons_enabled"] = self.ai_anons_check.isChecked()
        dj["high_priority"] = self.high_prio_check.isChecked()
        dj["mute"] = self.mute_check.isChecked()
        dj["booth"] = self.booth_check.isChecked()
        dj["volume"] = self.vol_slider.value()
        dj["mic_volume"] = self.mic_vol_slider.value()
        dj["mic_boost"] = self.mixer.boost_slider.value()
        dj["mic_clean_audio"] = self.mixer.temiz_ses_check.isChecked()
        dj["audio_device_auto"] = self.mixer.cihaz_auto_check.isChecked()
        dj["_audio_temiz_v2"] = True
        dj["auto_reconnect"] = self.auto_reconnect_check.isChecked()
        dj["single_auto"] = self.single_check.isChecked()
        dj["single_auto_min"] = self._single_min()
        dj["single_paths"] = [(p, t, d) for p, t, d, _ in self.engine.singles]
        dj["single_folder"] = str(getattr(self, "_single_folder", "") or "")
        _save_dj_config(dj)
        self.engine.set_audio_device_auto(
            bool(self.mixer.cihaz_auto_check.isChecked()))
        self._save_card_layout()

    def _single_min(self):
        return [2, 3, 4, 5, 10][self.single_combo.currentIndex()]

    def _single_minute_cfg(self, _):
        minutes = self._single_min()
        self.engine.set_ad_interval(minutes)
        self._log(f"Oto-reklam araligi: {minutes} dakika")
        self._save_full()
        try:
            self._kur._reklam_ui_senkron()
        except Exception:
            pass

    def _single_toggled(self, on):
        self.engine.set_ads_enabled(on)
        self._log("Oto-reklam ACIK - belirli araliklarla reklam calar, "
                  "sarki sesi kislir, reklam biter, sarki sesi acilir."
                  if on else "Oto-reklam kapatildi, reklamlar durdu.")
        self._save_full()
        try:
            self._kur._reklam_ui_senkron()
        except Exception:
            pass

    def _single_tick(self):
        eng = self.engine
        if not hasattr(self, "single_check"):
            return
        if not self.single_check.isChecked():
            self.single_status_lbl.setText("Oto-reklam KAPALI - single listesinden cal")
            self.reklam_cur_lbl.setText("Reklam bekleniyor (oto-reklam kapali)")
        elif eng.jingle_active and eng.ad_active:
            self.single_status_lbl.setText(
                f"\u25b6 REKLAM: {eng.jingle_title} - muzik KISILDI")
            self.single_status_lbl.setStyleSheet(
                f"font-weight:bold;font-size:14px;color:{palette()['yellow']};"
                f"background:transparent;")
            self.reklam_cur_lbl.setText(
                f"Reklam caliyor: {eng.jingle_title}\nSarki sesi kislildi, "
                "reklam bitince eski sesine donecek.")
        elif eng.jingle_active:
            self.single_status_lbl.setText(
                f"\u25b6 SINGLE: {eng.jingle_title} - muzik KISILDI")
            self.single_status_lbl.setStyleSheet(
                f"font-weight:bold;font-size:14px;color:{palette()['yellow']};"
                f"background:transparent;")
            self.reklam_cur_lbl.setText(f"Single caliyor: {eng.jingle_title}")
        else:
            n = int(eng.secs_to_next_ad())
            mm, ss = divmod(max(0, n), 60)
            self.single_status_lbl.setText(f"Sonraki reklam: {mm:02d}:{ss:02d}")
            self.single_status_lbl.setStyleSheet(
                "font-weight:bold;font-size:14px;color:%s;"
                "background:transparent;" % palette()["sub"])
            self.reklam_cur_lbl.setText(
                "Reklam bekleniyor - muzik normal seviyede")

    def _reload_single_list(self):
        if hasattr(self, "_c_card"):
            self._c_card.reload()
        if hasattr(self, "_kur"):
            try:
                self._kur.reload_all()
            except Exception:
                pass

    def _stop_single(self):
        self.engine.stop_single()
        self._log("Single/reklam durduruldu, sarki sesi acildi.")

    def _pick_single_folder(self):
        last = str(getattr(self, "_single_folder", "") or "")
        folder = QFileDialog.getExistingDirectory(self, "Reklam Klasoru Sec", last)
        if folder:
            self._single_folder = os.path.abspath(folder)
            _save_dj_config({"single_folder": self._single_folder})
            exts = DJEngine.AUDIO_EXTS
            found = []
            for root, _, files in os.walk(folder):
                for fn in sorted(files):
                    if fn.lower().endswith(exts):
                        found.append(os.path.join(root, fn))
            for fp in found:
                self.engine.add_single(fp)
            self._reload_single_list()
            self._save_full()
            if found:
                self._log(f"{len(found)} reklam eklendi: {folder}")
            else:
                self._log(
                    f"Klasorde ses dosyasi bulunamadi: {folder}")

    def _pick_single_files(self):
        last = str(getattr(self, "_single_folder", "") or "")
        if not last:
            last = str(self.engine.singles[0][0]) if self.engine.singles else ""
            last = os.path.dirname(last) if last else ""
        files, _ = QFileDialog.getOpenFileNames(
            self, "Reklam Dosyalari", last,
            "Ses Dosyalari (*.mp3 *.ogg *.wav *.flac *.m4a *.aac *.opus)")
        if files:
            self._single_folder = os.path.abspath(os.path.dirname(files[0]))
            _save_dj_config({"single_folder": self._single_folder})
        for fp in files:
            self.engine.add_single(fp)
        self._reload_single_list()
        self._save_full()
        self._log(f"{len(files)} reklam eklendi.")

    def _clear_singles(self):
        self.engine.clear_singles()
        self._reload_single_list()
        self._save_full()
        self._log("Reklam listesi temizlendi.")

    def _on_fon_toggle(self, on):
        self._fon_on = on
        if on:
            self.engine.set_master_volume(self.vol_slider.value() / 100.0)
            self._log("Fon muzik acildi.")
        else:
            self.engine.set_master_volume(0.0)
            self._log("Fon muzik kapatildi (muzik sessiz).")

    def _toggle_pause(self):
        self.engine.paused = not self.engine.paused
        state = "duraklatildi" if self.engine.paused else "devam"
        self._log(f"Yayin {state}.")
        self.pause_btn.setText("\u25b6 Devam" if self.engine.paused else "\u23f8 Durdur")

    def _on_volume(self, val):
        self.vol_value.setText(f"{val}%")
        if getattr(self, "_fon_on", True):
            self.engine.set_master_volume(val / 100.0)
        self._save_full()

    def _on_mic_volume(self, val):
        self.mic_vol_value.setText(f"{val}%")
        self.engine.set_mic_gain(val / 100.0)
        self._save_full()

    def _on_boost(self, val):
        self.mixer.boost_value.setText(f"{val} dB")
        self.engine.set_mic_boost_db(val)
        self._save_full()

    def _on_temiz_ses(self, on):
        self.engine.set_clean_audio(bool(on))
        self._log("Temiz ses açık - gürültü engelleme ve otomatik seviye aktif."
                  if on else "Temiz ses kapalı - mikrofon ham işleniyor.")
        self._save_full()

    def _on_cihaz_auto(self, on):
        self.engine.set_audio_device_auto(bool(on))
        self._log("Kulaklık / hoparlör otomatik algılama açıldı."
                  if on else "Otomatik cihaz algılama kapatıldı.")
        self._save_full()

    def _on_audio_device(self, bilgi):
        if not getattr(self, "mixer", None):
            return
        ad = str(bilgi.get("cikis_adi") or "") or "varsayılan çıkış"
        if bilgi.get("kulaklik"):
            tur = "KULAKLIK"
            if bilgi.get("handsfree"):
                tur += " (Hands-free - kalite düşük)"
            durum = "lokal dinleme AÇIK"
        elif bilgi.get("hoparlor"):
            tur = "HOPARLÖR"
            durum = "lokal dinleme AÇIK (PTT'de otomatik kesilir)"
        else:
            tur = "BELİRSİZ"
            durum = "lokal dinleme mevcut ayarda"
        if getattr(self, "booth_check", None) is not None:
            hedef = bool(self.engine._booth_enabled)
            if self.booth_check.isChecked() != hedef:
                self.booth_check.blockSignals(True)
                self.booth_check.setChecked(hedef)
                self.booth_check.blockSignals(False)
        if getattr(self, "_son_cihaz_etiketi", None) != (tur, ad, durum):
            self._son_cihaz_etiketi = (tur, ad, durum)
            self.mixer.cihaz_lbl.setText(f"{tur}: {ad} | {durum}")
            self._log(f"Ses cihazı: {tur} - {ad} ({durum}).")

    def _on_auto_mic(self, on):
        self.engine.set_auto_mic(on)
        self._log("Oto-mik acildi - konustukca muzik alcalir, DJ sesi one cikar."
                  if on else "Oto-mik kapatildi.")
        self._save_full()

    def _on_auto_reconnect(self, checked):
        self.auto_reconnect = checked
        self.engine.auto_reconnect = checked
        if hasattr(self.conn, "_reconnect_enabled"):
            self.conn._reconnect_enabled = checked
        self._save_full()

    def _on_connect_clicked(self):
        if self.conn.is_connected:
            self._stop_stream()
        else:
            self._start_stream()

    def _start_stream(self):
        f = self._pool_config()
        if not f.get("host") or not f.get("password"):
            QMessageBox.warning(
                self, "Eksik Bilgi",
                "Radyo IP ve yayin sifresi gerekli!\n"
                "AYARLAR butonuna tiklayip bilgileri girip kaydedin.")
            self._open_settings()
            return
        self.conn.configure(
            f["host"], f["port"], f["password"], f["mount"],
            name=f.get("dj_name", ""), description=f.get("slogan", ""),
            server_type=f.get("server_type", "icecast"))
        reconnect = bool(f.get("auto_reconnect", False))
        self.conn.start(reconnect=reconnect, delay=4.0)
        self.engine.start()
        if not getattr(self.engine, "current", None):
            try:
                self.engine.play_first_normal()
            except Exception as e:
                self._log(f"Ilk sarki baslatilamadi: {e}")
        shown_port = self.conn.source_port if self.conn.server_type in ("shoutcast", "shoutcast2") else f['port']
        self._log(
            f"DJ {f.get('dj_name') or 'yayin'} canli yayinda! "
            f"({f['host']}:{shown_port})")
        cfg = _load_dj_config()
        if cfg.get("irc_auto_connect"):
            if self._bot_platform(cfg) == "okey":
                hazir = bool(cfg.get("okey_nick") and cfg.get("okey_hash"))
            else:
                hazir = bool(cfg.get("irc_server"))
            if hazir:
                self._start_irc_bot()

    def _stop_stream(self):
        self.conn.stop()
        self._son_shoutcast_metadata = None
        self._broadcast_connected = False
        self._tom_bot.broadcast_active = False
        self._giris_sunusu_yapildi = False
        self._mark_yayin_acik(False)
        self._apply_connection_state(False)
        self._save_full()
        self._log("Yayin durduruldu (yerel dinleme devam ediyor).")

    def _on_conn_state(self, connected):
        if connected and not bool(getattr(self.conn, "is_connected", False)):
            return
        if connected:
            self._broadcast_connected = True
            self._broadcast_start = time.time()
            self._lstd_baslat()
            self._son_shoutcast_metadata = None
            try:
                cur = getattr(self.engine, "current", None)
                if cur and len(cur) >= 2 and cur[1]:
                    self._guncelle_shoutcast_metadata(cur[1], force=True)
            except Exception:
                pass
        else:
            self._broadcast_connected = False
            self._lstd_durdur()
        self._tom_bot.broadcast_active = connected
        self._mark_yayin_acik(connected)
        self._apply_connection_state(connected)
        if connected:
            self._yayin_giris_sunusu()

    def _yayin_giris_sunusu(self):
        """Yayina girince ilk sunusu: kanal yazar, secili DJ sesiyle okur."""
        bot = getattr(self, "_tom_bot", None)
        if bot is None or getattr(self, "_giris_sunusu_yapildi", False):
            return
        self._giris_sunusu_yapildi = True
        try:
            cfg = _load_dj_config() or {}
            dj = str(cfg.get("dj_name") or "").strip()
            if not dj:
                dj = str(cfg.get("voice_anons_voice") or "melis").strip()
            saat = datetime.datetime.now().hour
            if 5 <= saat < 12:
                selam = "Gunaydin"
            elif 12 <= saat < 18:
                selam = "Iyi gunler"
            elif 18 <= saat < 23:
                selam = "Iyi aksamlar"
            else:
                selam = "Iyi geceler"

            ses_metin = (
                "%s! Ben DJ'niz %s. Yayinimiz basliyor. "
                "Sarki istekleriniz icin kanala cal Ahmet Kaya, Kum Gibi "
                "yazabilirsiniz. Tabii ki sadece Ahmet Kaya'da kalmasin; "
                "farkli sanatcilardan da onerilerinizi bekliyoruz. "
                "Biz haziriz, siz de hazir misiniz?"
                % (selam, dj))
            bot._dj_voice(ses_metin, "Yayin Acilis Sunusu",
                          istek_korumali=False, temiz_parentez=False,
                          atla_engel=True)
        except Exception as e:
            self._log(f"Acilis sunusu hatasi: {e}")

    def _djyaz_ekle(self, nick, mesaj, onay=False):
        """!djyaz / !mesaj mesajini kuyruga ekler (en fazla 5)."""
        if not getattr(self, "_mesaj_kutusu_acik", True):
            return
        try:
            with self._mesaj_lock:
                if len(self._gelen_mesajlar) >= 5:
                    dolu = True
                else:
                    self._gelen_mesaj_no += 1
                    self._gelen_mesajlar.append({
                        "no": self._gelen_mesaj_no,
                        "nick": nick or "?",
                        "metin": str(mesaj or "")[:300],
                    })
                    dolu = False
            if dolu:
                try:
                    kanal = getattr(self._tom_bot.irc, "channel", None) or "#test"
                    cfg = self._tom_bot._ai_cfg()
                    sure = int(cfg.get("cool", 5) or 5)
                    self._tom_bot.send(
                        kanal,
                        "\x02\x0304%s\x03\x0f Mesaj listem dolu, biraz mesaj "
                        "arasinda nefes alalim \x0304bekleyiniz\x03\x0f "
                        "\x0305lütfen\x03\x0f (%d dk)\x03\x0f"
                        % (nick, sure))
                except Exception:
                    pass
                self._log("!djyaz: mesaj kutusu dolu, gonderen uyarildi.")
                return
            if onay:
                try:
                    kanal = getattr(self._tom_bot.irc, "channel", None) or "#test"
                    self._tom_bot.send(
                        kanal,
                        "\x02\x0304%s\x03\x0f \x0303Mesajınızı\x03\x0f "
                        "\x0306DJ'e Gönderdim ilginiz için\x03\x0f "
                        "\x0303teşşekür ederim.\x03\x0f" % nick)
                except Exception:
                    pass
            self._log(f"!djyaz: {nick} -> {str(mesaj)[:60]}")
            self._mesaj_penceresini_guncelle()
            self._mesaj_sirasiyla_oku()
        except Exception as e:
            self._log(f"!djyaz hatasi: {e}")

    def _mesaj_penceresini_guncelle(self):
        pencere = getattr(self, "_mesaj_penceresi", None)
        if pencere is None:
            return
        try:
            pencere.liste.clear()
            with self._mesaj_lock:
                for m in self._gelen_mesajlar:
                    pencere.liste.addItem(
                        f"\u2605 {m['no']}. {m['nick']}: {m['metin']}")
        except Exception:
            pass

    def _gelen_mesaj_penceresi_ac(self):
        """Gelen Mesaj butonu: 700x400 numarali mesaj kutusu."""
        pencere = getattr(self, "_mesaj_penceresi", None)
        if pencere is not None:
            pencere.show()
            pencere.raise_()
            self._mesaj_penceresini_guncelle()
            return
        from PyQt5.QtWidgets import QDialog, QListWidget, QPushButton
        from PyQt5.QtGui import QFont
        _pal = palette()
        dlg = QDialog(self)
        dlg.setWindowTitle("Sİzden Gelen mesajlar")
        dlg.setFixedSize(700, 400)
        dlg.setStyleSheet(
            "QDialog { background:%(bg)s; }"
            "QLabel { color:%(sub)s; font-size:14px; font-weight:bold; }"
            "QListWidget { background:%(list_bg)s; color:%(text)s;"
            " border:1px solid %(border)s; border-radius:8px;"
            " font-family:'Segoe UI'; font-size:13px;"
            " font-weight:bold; font-style:normal; padding:6px; }"
            % {"bg": _pal["card"], "sub": _pal["sub"],
               "list_bg": _pal["list_bg"], "text": _pal["text"],
               "border": _pal["border"]})
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(10)
        aciklama = QLabel(
            "\u0130rc yada Okey sunucusundan <b>!djyaz mesaj</b> veya "
            "<b>!mesaj Nick mesaj</b> yazarak mesaj g\u00f6nderebilirsiniz. "
            "Mesajlar numaral\u0131 olarak eklenir ve se\u00e7ili DJ taraf\u0131ndan "
            "s\u0131ra ile okunur. En fazla 5 mesaj bekleyebilir.")
        aciklama.setWordWrap(True)
        aciklama.setStyleSheet(
            "color:%s; font-size:13px; font-weight:normal;"
            % _pal["sub"])
        lay.addWidget(aciklama)
        durum_row = QHBoxLayout()
        durum_row.setSpacing(10)
        dlg.durum_lbl = QLabel()
        dlg.durum_lbl.setWordWrap(True)
        durum_row.addWidget(dlg.durum_lbl, 1)
        dlg.ac_kapat_btn = QPushButton("MESAJ KAPAT")
        dlg.ac_kapat_btn.setCursor(Qt.PointingHandCursor)
        dlg.ac_kapat_btn.setStyleSheet(
            "QPushButton { background:%(btn)s; color:%(btn_tc)s;"
            " border:1px solid %(border)s; border-radius:8px;"
            " padding:7px 12px; font-size:13px; font-weight:bold; }"
            "QPushButton:hover { background:%(hover)s;"
            " color:%(hover_tc)s; }"
            % {"btn": _pal["card2"], "btn_tc": _pal["text"],
               "border": _pal["border"], "hover": _pal["list_sel"],
               "hover_tc": metin_rengi(_pal["list_sel"], _pal["card2"],
                                       _pal["text"])})
        dlg.ac_kapat_btn.clicked.connect(self._mesaj_kutusu_toggle)
        durum_row.addWidget(dlg.ac_kapat_btn)
        lay.addLayout(durum_row)
        dlg.liste = QListWidget()
        dlg.liste.setFont(QFont("Segoe UI", 13, QFont.Bold))
        lay.addWidget(dlg.liste, 1)
        self._mesaj_penceresi = dlg
        self._mesaj_kutusu_durumunu_guncelle()
        self._mesaj_penceresini_guncelle()
        dlg.show()

    def _mesaj_kutusu_durumunu_guncelle(self):
        pencere = getattr(self, "_mesaj_penceresi", None)
        if pencere is None:
            return
        acik = bool(getattr(self, "_mesaj_kutusu_acik", True))
        pencere.ac_kapat_btn.setText("MESAJ KAPAT" if acik else "MESAJ AÇ")
        _pal = palette()
        if acik:
            pencere.durum_lbl.setText(
                "Mesaj kutusu: AÇIK - mesajlar aliniyor.")
            pencere.durum_lbl.setStyleSheet(
                "color:%s; font-size:13px; font-weight:bold;"
                % _pal["green"])
        else:
            pencere.durum_lbl.setText(
                "Mesaj kutusu: KAPALI - yeni mesaj alinmiyor.")
            pencere.durum_lbl.setStyleSheet(
                "color:%s; font-size:13px; font-weight:bold;"
                % _pal["danger"])

    def _mesaj_kutusu_toggle(self):
        self._mesaj_kutusu_acik = not bool(
            getattr(self, "_mesaj_kutusu_acik", True))
        self._tom_bot.mesaj_kutusu_acik = self._mesaj_kutusu_acik
        self._mesaj_kutusu_durumunu_guncelle()
        self._log("Mesaj kutusu %s."
                  % ("acildi" if self._mesaj_kutusu_acik else "kapatildi"))

    def _mesaj_sirasiyla_oku(self):
        """Kuyruktaki mesajlari sirayla TTS ile okur; muzik anons surence kisilir."""
        with self._mesaj_lock:
            if self._mesaj_okunuyor:
                return
            if not self._gelen_mesajlar:
                bos = not self._bos_mesaj_anonsu_yapildi
                if bos:
                    self._bos_mesaj_anonsu_yapildi = True
                mesaj = None
            else:
                mesaj = dict(self._gelen_mesajlar[0])
                self._mesaj_okunuyor = True
        if mesaj is None:
            if bos:
                threading.Thread(
                    target=self._bos_mesaj_anonsu_worker,
                    daemon=True, name="BosMesajAnonsu").start()
            return

        def _worker():
            try:
                from core.tts import (generate_voice_anons,
                                      play_voice_anons_streaming)
                cfg = _load_dj_config() or {}
                voice = str(cfg.get("voice_anons_voice") or "melis")
                key = str(cfg.get("ai_api_key") or "")
                ses_metin = (
                    f"Dinleyicimiz {mesaj['nick']} diyor ki: "
                    f"{mesaj['metin']}. Siz de mesajlarinizi bana "
                    f"gonderebilirsiniz, hemen okurum.")
                baslik = "Gelen Mesaj #%d" % mesaj["no"]
                ok = False
                try:
                    ok = bool(play_voice_anons_streaming(
                        self.engine, ses_metin, voice, key, baslik,
                        mute_music=True))
                except Exception as e:
                    self._log(f"Canli streaming hatasi: {e}")
                if not ok:
                    frames = generate_voice_anons(ses_metin, voice=voice,
                                                  api_key=key)
                    if not frames:
                        self._log("Gelen mesaj TTS uretilemedi.")
                        with self._mesaj_lock:
                            self._mesaj_okunuyor = False
                        return
                    ok = self.engine.play_voice_anons(
                        frames, baslik, mute_music=True)
                    if not ok:
                        with self._mesaj_lock:
                            self._mesaj_okunuyor = False
                        return
                with self._mesaj_lock:
                    self._gelen_mesajlar = [
                        m for m in self._gelen_mesajlar
                        if m["no"] != mesaj["no"]]
                self._mesaj_penceresini_guncelle()
                self._log(f"Gelen mesaj #{mesaj['no']} okundu: {mesaj['nick']}")
            except Exception as e:
                self._log(f"Gelen mesaj anons hatasi: {e}")
                with self._mesaj_lock:
                    self._mesaj_okunuyor = False

        threading.Thread(target=_worker, daemon=True,
                         name="GelenMesajAnonsu").start()

    def _bos_mesaj_anonsu_worker(self):
        try:
            from core.tts import (generate_voice_anons,
                                  play_voice_anons_streaming)
            cfg = _load_dj_config() or {}
            voice = str(cfg.get("voice_anons_voice") or "melis")
            key = str(cfg.get("ai_api_key") or "")
            metin = (
                "Degerli dinleyicilerimiz, mesaj kosesine siz de "
                "katilabilirsiniz. Ornagin, !djyaz Ayse, ornek. "
                "Siz de mesajlarinizi bana gonderebilirsiniz, hemen okurum.")
            baslik = "Gelen Mesaj - Bos"
            ok = False
            try:
                ok = bool(play_voice_anons_streaming(
                    self.engine, metin, voice, key, baslik, mute_music=True))
            except Exception as e:
                self._log(f"Canli streaming hatasi: {e}")
            if not ok:
                frames = generate_voice_anons(metin, voice=voice, api_key=key)
                if frames:
                    self.engine.play_voice_anons(
                        frames, baslik, mute_music=True)
        except Exception as e:
            self._log(f"Bos mesaj anonsu hatasi: {e}")

    def _dj_kutusu_penceresi_ac(self):
        """Sol menudeki DJ KUTUSU dugmesi: 889x500 acilir pencere."""
        pencere = getattr(self, "_dj_kutusu_penceresi", None)
        if pencere is not None:
            pencere.show()
            pencere.raise_()
            self._dj_kutusu_listesini_guncelle()
            return
        from PyQt5.QtWidgets import QTextEdit
        dlg = QDialog(self)
        dlg.setWindowTitle("DJ KUTUSU")
        dlg.setFixedSize(889, 500)
        dlg.dk_font = QFont("Segoe UI", 13, QFont.Bold)
        dlg.setFont(dlg.dk_font)
        dlg.setStyleSheet(
            "QDialog { background:#120C02; font-family:'Segoe UI';"
            " font-size:13pt; font-weight:bold; }"
            "QLabel { color:#F3D27A; font-family:'Segoe UI';"
            " font-size:13pt; font-weight:bold; }"
            "QLineEdit, QTextEdit { background:#1D1403; color:#FFF4D6;"
            " border:1px solid #D4AF37; border-radius:8px;"
            " font-family:'Segoe UI'; font-size:13pt; font-weight:bold;"
            " padding:6px; }"
            "QListWidget { background:#1D1403; color:#FFF4D6;"
            " border:1px solid #D4AF37; border-radius:8px;"
            " font-family:'Segoe UI'; font-size:13pt; font-weight:bold;"
            " padding:5px; }"
            "QListWidget::item { padding:6px 8px;"
            " font-family:'Segoe UI'; font-size:13pt; font-weight:bold; }"
            "QListWidget::item:selected { background:#B8860B; color:#FFF4D6; }"
            "QPushButton { background:#4A3507; color:#FFF4D6;"
            " border:1px solid #D4AF37; border-radius:8px;"
            " font-family:'Segoe UI'; font-size:13pt; font-weight:bold;"
            " padding:8px 12px; min-height:36px; }"
            "QPushButton:hover { background:#6B4C08; }")
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(14, 14, 14, 14)
        lay.setSpacing(8)

        baslik = QLabel("DJ KUTUSU")
        baslik.setFont(dlg.dk_font)
        baslik.setStyleSheet(
            "color:#FFF4D6; font-family:'Segoe UI';"
            " font-size:13pt; font-weight:bold;")
        lay.addWidget(baslik)

        nick_row = QHBoxLayout()
        nick_row.setSpacing(8)
        nick_lbl = QLabel("NICK")
        nick_lbl.setFont(dlg.dk_font)
        nick_lbl.setFixedWidth(90)
        dlg.nick_edit = QLineEdit()
        dlg.nick_edit.setFont(dlg.dk_font)
        dlg.nick_edit.setPlaceholderText("Mesaj sahibinin nick'i")
        nick_row.addWidget(nick_lbl)
        nick_row.addWidget(dlg.nick_edit, 1)
        lay.addLayout(nick_row)

        metin_lbl = QLabel("METİN")
        metin_lbl.setFont(dlg.dk_font)
        lay.addWidget(metin_lbl)
        dlg.metin_edit = QTextEdit()
        dlg.metin_edit.setFont(dlg.dk_font)
        dlg.metin_edit.setFixedHeight(110)
        dlg.metin_edit.setPlaceholderText("Okunacak mesajı buraya yazın")
        lay.addWidget(dlg.metin_edit)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        dugmeler = (
            ("KAYDET", self._dj_kutusu_kaydet),
            ("GÜNCELLE", self._dj_kutusu_guncelle),
            ("SİL", self._dj_kutusu_sil),
            ("KUTU KAPAT", self._dj_kutusu_toggle),
        )
        for etiket, slot in dugmeler:
            b = QPushButton(etiket)
            b.setCursor(Qt.PointingHandCursor)
            b.setFont(dlg.dk_font)
            b.clicked.connect(slot)
            btn_row.addWidget(b)
        dlg.ac_kapat_btn = btn_row.itemAt(len(dugmeler) - 1).widget()
        lay.addLayout(btn_row)

        dlg.liste = QListWidget()
        dlg.liste.setFont(dlg.dk_font)
        dlg.liste.currentRowChanged.connect(self._dj_kutusu_secim_degisti)
        lay.addWidget(dlg.liste, 1)

        dlg.durum_lbl = QLabel()
        dlg.durum_lbl.setFont(dlg.dk_font)
        dlg.durum_lbl.setWordWrap(True)
        lay.addWidget(dlg.durum_lbl)

        self._dj_kutusu_penceresi = dlg
        self._dj_kutusu_secili = 0
        self._dj_kutusu_listesini_guncelle()
        self._dj_kutusu_durumunu_guncelle()
        dlg.show()

    def _dj_kutusu_secim_degisti(self, row):
        if isinstance(row, int) and row >= 0:
            self._dj_kutusu_secili = row

    def _dj_kutusu_listesini_guncelle(self):
        pencere = getattr(self, "_dj_kutusu_penceresi", None)
        if pencere is None:
            return
        kayitlar = _dj_kutusu.yukle()
        pencere.liste.blockSignals(True)
        pencere.liste.clear()
        for i, kayit in enumerate(kayitlar):
            item = QListWidgetItem(
                f"{i + 1}. {kayit['nick']}: {kayit['metin']}")
            item.setFont(getattr(pencere, "dk_font",
                                 QFont("Segoe UI", 13, QFont.Bold)))
            pencere.liste.addItem(item)
        if kayitlar:
            pencere.liste.setCurrentRow(
                min(self._dj_kutusu_secili, len(kayitlar) - 1))
        pencere.liste.blockSignals(False)

    def _dj_kutusu_form(self):
        pencere = getattr(self, "_dj_kutusu_penceresi", None)
        if pencere is None:
            return None
        nick = str(pencere.nick_edit.text() or "").strip()
        metin = " ".join(str(pencere.metin_edit.toPlainText() or "").split())
        if not nick or not metin:
            self._dj_kutusu_durumunu_guncelle(
                "Nick ve metin alanları boş olamaz.")
            return None
        return {"nick": nick, "metin": metin}

    def _dj_kutusu_durumunu_guncelle(self, mesaj=None):
        pencere = getattr(self, "_dj_kutusu_penceresi", None)
        if pencere is None:
            return
        acik = bool(getattr(self, "_dj_kutusu_acik", True))
        pencere.ac_kapat_btn.setText("KUTU KAPAT" if acik else "KUTU AÇ")
        txt = ("DJ kutusu: AÇIK - her 5 şarkıda bir okunur."
               if acik else
               "DJ kutusu: KAPALI - mesaj okunmaz.")
        if mesaj:
            txt += "  " + str(mesaj)
        pencere.durum_lbl.setText(txt)
        _pal = palette()
        renk = _pal["green"] if acik else _pal["danger"]
        pencere.durum_lbl.setStyleSheet(
            f"color:{renk}; font-family:'Segoe UI';"
            " font-size:13pt; font-weight:bold;")

    def _dj_kutusu_kaydet(self):
        kayit = self._dj_kutusu_form()
        if kayit is None:
            return
        if _dj_kutusu.ekle(kayit["nick"], kayit["metin"]):
            self._dj_kutusu_secili = max(0, len(_dj_kutusu.yukle()) - 1)
            self._dj_kutusu_listesini_guncelle()
            pencere = self._dj_kutusu_penceresi
            pencere.nick_edit.clear()
            pencere.metin_edit.clear()
            self._dj_kutusu_durumunu_guncelle("Kayıt eklendi.")
            self._log(f"DJ kutusuna kayit eklendi: {kayit['nick']}")
        else:
            self._dj_kutusu_durumunu_guncelle("Kayıt yazılamadı.")

    def _dj_kutusu_guncelle(self):
        pencere = getattr(self, "_dj_kutusu_penceresi", None)
        if pencere is None:
            return
        row = pencere.liste.currentRow()
        if row < 0:
            self._dj_kutusu_durumunu_guncelle("Güncellenecek kaydı seçin.")
            return
        kayit = self._dj_kutusu_form()
        if kayit is None:
            return
        if _dj_kutusu.guncelle(row, kayit["nick"], kayit["metin"]):
            self._dj_kutusu_secili = row
            self._dj_kutusu_listesini_guncelle()
            self._dj_kutusu_durumunu_guncelle("Kayıt güncellendi.")
            self._log(f"DJ kutusu kaydi guncellendi: {kayit['nick']}")
        else:
            self._dj_kutusu_durumunu_guncelle("Kayıt güncellenemedi.")

    def _dj_kutusu_sil(self):
        pencere = getattr(self, "_dj_kutusu_penceresi", None)
        if pencere is None:
            return
        row = pencere.liste.currentRow()
        if row < 0:
            self._dj_kutusu_durumunu_guncelle("Silinecek kaydı seçin.")
            return
        if _dj_kutusu.sil(row):
            self._dj_kutusu_secili = max(0, row - 1)
            self._dj_kutusu_listesini_guncelle()
            pencere.nick_edit.clear()
            pencere.metin_edit.clear()
            self._dj_kutusu_durumunu_guncelle("Kayıt silindi.")
            self._log("DJ kutusu kaydi silindi.")
        else:
            self._dj_kutusu_durumunu_guncelle("Kayıt silinemedi.")

    def _dj_kutusu_toggle(self):
        self._dj_kutusu_acik = not bool(getattr(self, "_dj_kutusu_acik", True))
        self._dj_kutusu_durumunu_guncelle()
        self._log("DJ kutusu %s."
                  % ("acildi" if self._dj_kutusu_acik else "kapatildi"))

    def _dj_kutusu_sarki_hatirlat(self):
        with self._dj_kutusu_lock:
            self._dj_kutusu_sarki_sayaci += 1
            sayac = self._dj_kutusu_sarki_sayaci
        if sayac % 5 == 0:
            self._dj_kutusu_anonsu()

    def _dj_kutusu_anonsu(self):
        """Secili DJ kutusu mesajini TTS ile okur; kanala hicbir metin gitmez."""
        if not getattr(self, "_dj_kutusu_acik", True):
            return
        try:
            if (getattr(self.engine, "jingle_frames", None) is not None
                    or getattr(self.engine, "_voice_anons_active", False)
                    or getattr(self.engine, "_ptt_paused", False)):
                return
        except Exception:
            pass
        with self._dj_kutusu_lock:
            if self._dj_kutusu_okunuyor:
                return
            self._dj_kutusu_okunuyor = True
        kayit = _dj_kutusu.secilecek(getattr(self, "_dj_kutusu_secili", 0))
        if not kayit:
            with self._dj_kutusu_lock:
                self._dj_kutusu_okunuyor = False
            return

        def _worker():
            try:
                from core.tts import (generate_voice_anons,
                                      play_voice_anons_streaming)
                cfg = _load_dj_config() or {}
                voice = str(cfg.get("voice_anons_voice") or "melis")
                key = str(cfg.get("ai_api_key") or "")
                metin = ("DJ kutusundan %s diyor ki: %s"
                         % (kayit["nick"], kayit["metin"]))
                baslik = "DJ Kutusu - %s" % kayit["nick"]
                ok = False
                try:
                    ok = bool(play_voice_anons_streaming(
                        self.engine, metin, voice, key, baslik,
                        mute_music=True))
                except Exception as e:
                    self._log(f"DJ kutusu canli TTS hatasi: {e}")
                if not ok:
                    frames = generate_voice_anons(
                        metin, voice=voice, api_key=key)
                    if frames:
                        ok = bool(self.engine.play_voice_anons(
                            frames, baslik, mute_music=True))
                if ok:
                    self._log(f"DJ kutusu anonsu okundu: {kayit['nick']}")
                else:
                    self._log("DJ kutusu mesaji TTS ile uretilemedi.")
            except Exception as e:
                self._log(f"DJ kutusu anons hatasi: {e}")
            finally:
                with self._dj_kutusu_lock:
                    self._dj_kutusu_okunuyor = False

        threading.Thread(target=_worker, daemon=True,
                         name="DjKutusuAnonsu").start()

    def _lstd_baslat(self):
        try:
            self._lst_loop = True
            if not getattr(self, "_lst_thread", None) or not self._lst_thread.is_alive():
                self._lst_thread = threading.Thread(
                    target=self._lstd_dongu, daemon=True, name="DinleyiciSayaci")
                self._lst_thread.start()
        except Exception:
            pass

    def _lstd_durdur(self):
        try:
            self._lst_loop = False
        except Exception:
            pass
        try:
            with self._lst_lock:
                self.conn.listener_count = None
        except Exception:
            pass

    def _lstd_dongu(self):
        import time as _t
        while getattr(self, "_lst_loop", False):
            try:
                if self.conn.is_connected:
                    f = self._pool_config()
                    n = fetch_listener_count(
                        f.get("host"), f.get("port"), f.get("password"),
                        f.get("server_type", "icecast"), f.get("mount", "/live"))
                    with self._lst_lock:
                        self.conn.listener_count = n
                else:
                    with self._lst_lock:
                        self.conn.listener_count = None
            except Exception:
                pass
            _t.sleep(5)

    def _mark_yayin_acik(self, on):
        try:
            p = os.path.join(data_dir(), "yayin_acik")
            if on:
                with open(p, "w", encoding="utf-8"):
                    pass
            else:
                if os.path.isfile(p):
                    os.remove(p)
        except Exception:
            pass

    def _bot_platform(self, cfg):
        p = str((cfg or {}).get("bot_platform") or "").strip().lower()
        if p in ("okey", "irc"):
            return p
        return ("irc" if str((cfg or {}).get("irc_server") or "").strip()
                else "okey")

    def _on_okey_hash_gerekli(self):
        self._log(
            "Okey hash gecersiz veya bulunamadi. "
            "Menu > BOT AYARLARI > HASH AL ile yeni hash alin.")

    def _baslangic_bot(self):
        try:
            cfg = _load_dj_config()
            if not cfg.get("irc_auto_connect"):
                return
            platform = self._bot_platform(cfg)
            if platform == "okey":
                hazir = bool(cfg.get("okey_nick") and cfg.get("okey_hash"))
            else:
                hazir = bool(cfg.get("irc_server"))
            if hazir and not (self._tom_bot.enabled and self._tom_bot.connected):
                self._start_irc_bot()
        except Exception:
            pass

    def _start_irc_bot(self, force=False):
        if (not force and getattr(self._tom_bot, "enabled", False)
                and self._tom_bot.connected):
            return
        cfg = _load_dj_config()
        if self._bot_platform(cfg) == "okey":
            self._start_okey_bot(cfg)
        else:
            self._start_irc_only_bot(cfg)

    def _start_okey_bot(self, cfg):
        srv = str(cfg.get("okey_server") or "").strip()
        if not srv:
            self._log(
                "Okey botu icin sunucu adresi gerekli. "
                "Menu > BOT AYARLARI'ndan sunucu ve portu girin.")
            return
        if "radyoserver" in srv.lower() or "okeylisans.com" in srv.lower():
            self._log(
                "UYARI: Bu adres radyo yayin sunucusudur. Okey sohbeti icin "
                "WSS sohbet sunucusu ve portu girilmelidir.")
        try:
            port = int(cfg.get("okey_port") or 0)
        except Exception:
            port = 0
        if not port:
            self._log(
                "Okey botu icin port gerekli. "
                "Menu > BOT AYARLARI'ndan portu girin.")
            return
        nick = str(cfg.get("okey_nick") or "").strip()
        hash_ = str(cfg.get("okey_hash") or "").strip()
        pwd = str(cfg.get("okey_password") or "")
        if not nick or not hash_:
            self._log(
                "Okey botu icin Nick ve Hash gerekli. "
                "Menu > BOT AYARLARI > HASH AL ile hash alin.")
            return
        self._tom_bot.start(srv, port, nick, "#Lobi", pwd,
                            platform="okey", hash=hash_)
        self._log(f"[OKEY] Baglaniliyor: {srv}:{port} nick={nick}")

    def _start_irc_only_bot(self, cfg):
        srv = str(cfg.get("irc_server") or "").strip()
        if not srv:
            self._log(
                "IRC botu icin sunucu adresi gerekli. "
                "Menu > BOT AYARLARI'ndan girin.")
            return
        try:
            port = int(cfg.get("irc_port", 6667) or 6667)
        except Exception:
            port = 6667
        nick = cfg.get("irc_nick", "DJBot") or "DJBot"
        chan = (cfg.get("irc_channel", "#Sohbet") or "#Sohbet").split(",")[0].strip()
        if not chan:
            chan = "#Sohbet"
        pwd = cfg.get("irc_password", "")
        self._tom_bot.start(srv, port, nick, chan, pwd, platform="irc")
        self._log(f"[IRC] Baglaniliyor: {srv}:{port} nick={nick} kanal={chan}")

    def _stop_irc_bot(self):
        self._tom_bot.stop()

    def _eser_guvenlik_kontrol(self, channel, nick, query, title,
                               artist, dur, baglam="istek"):
        """Eseri indirmeden önce içerik güvenliği taramasından geçirir.

        Dönen sonuç ``uygun=False`` ise çağıran taraf indirmeyi iptal eder.
        Uygun eserlerde ``sure`` alanı, tarama sırasında bulunan gerçek
        süreyi taşıyabilir.
        """
        from core.sarki_guvenlik import tara, neden_metni

        def _bildir():
            self._tom_bot.send(
                channel,
                f"\x02\x0306{nick}\x03 \x0303Eser taranıyor, "
                f"lütfen bekleyiniz...\x0f")

        tarama = tara(query, title, artist, dur, bildirim=_bildir)
        if not tarama.uygun:
            islem = ("yayına alamıyorum" if baglam == "istek"
                     else "armağan edemiyorum")
            self._tom_bot.send(
                channel,
                f"\x02\x0306{nick}\x03\x0f \x0301{neden_metni(tarama)}; "
                f"bu eseri {islem}, üzgünüm\x03\x0f")
            self._log(
                f"[BOT] {nick} {baglam} REDDEDILDI (guvenlik: "
                f"{tarama.kategori}/{tarama.eslesen}: {title})")
        return tarama

    def _on_irc_request(self, channel, nick, query):
        if not query.strip():
            return
        if not self._broadcast_connected:
            self._tom_bot.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f "
                f"\x0301yayin kapali, istek alamiyorum\n"
                f"\x0301yayin acilinca istek kabul ederim \x0306\u266A\x03\x0f")
            self._log(f"[BOT] {nick} istek REDDEDILDI (yayin kapali)")
            return
        self._log(f"[BOT] {nick} istek: {query}")
        hitap = _tom_hitap(nick)

        from core.tom_bot import find_banned, _sarki_temiz_adi
        yasak = find_banned(query)
        if yasak:
            self._tom_bot.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f \x0301bu icerik yasakli, "
                f"isteginizi yapamiyorum uzgunum\x03\x0f")
            self._log(f"[BOT] {nick} istek REDDEDILDI (yasakli icerik: {yasak})")
            return

        if self._istek_tavan_dolu():
            self._tom_bot.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f \x0301kuyruk dolu su an, "
                f"once istedikleriniz calmali, birazdan tekrar "
                f"yazabilirsin\x03\x0f \U0001F60A")
            self._log(f"[BOT] {nick} istek REDDEDILDI (kuyruk tavan dolu)")
            return

        with self._req_lock:
            self._dl_active += 1

        self._istek_seq += 1
        seq = self._istek_seq

        def _worker():
            try:
                from core.song_downloader import search_song, download_song
                with self._dl_semafor:
                    result = search_song(query)
                if not result:
                    self._req_kayit_basarisiz(seq)
                    self._tom_bot.send(
                        channel,
                        f"\x02\x0306{nick}\x03\x0f \x02\x0306'{query}' icin "
                        f"sarki bulamadim, uzgunum {hitap}\x03\x0f \U0001F61E")
                    return
                title, url, dur, artist = result
                artist = (artist or "").strip()
                if find_banned(title + " " + artist):
                    self._req_kayit_basarisiz(seq)
                    self._tom_bot.send(
                        channel,
                        f"\x02\x0306{nick}\x03\x0f \x02\x0306'{title}' icerik "
                        f"yasakli, indiremiyorum uzgunum {hitap}\x03\x0f")
                    self._log(f"[BOT] {nick} eseri REDDEDILDI (yasakli: {title})")
                    return

                tarama = self._eser_guvenlik_kontrol(
                    channel, nick, query, title, artist, dur, "istek")
                if not tarama.uygun:
                    self._req_kayit_basarisiz(seq)
                    return
                if tarama.sure and not dur:
                    dur = tarama.sure
                sure_txt = ""
                if dur:
                    m, s = divmod(int(dur), 60)
                    h, m = divmod(m, 60)
                    sure_txt = f"{h:02d}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
                bulundu = "\x02\x0305Eser bulundu:\x03 "
                if artist:
                    bulundu += ("\x0303Sarkici:\x03 \x0301"
                                + artist + "\x03 ")
                bulundu += ("\x0303Eseri:\x03 \x0301" + title + "\x03")
                if sure_txt:
                    bulundu += (" \x0303Suresi:\x03 \x0301"
                                + sure_txt + "\x03")
                bulundu += "\x0f"
                self._tom_bot.send(channel, bulundu)
                download_dir = r"C:\istekler"
                with self._dl_semafor:
                    path = download_song(url, download_dir, sorgu=query,
                                         baslik=title)
                if path and os.path.isfile(path):
                    self.engine.add_song(path, istek=True)
                    with self._sahip_lock:
                        self._istek_sahipleri[os.path.normpath(path)] = nick
                        if len(self._istek_sahipleri) > 200:
                            for eski in list(self._istek_sahipleri)[:50]:
                                self._istek_sahipleri.pop(eski, None)
                    eser_t = _sarki_temiz_adi(
                        f"{artist} - {title}" if artist else title)
                    try:
                        toplam = self.engine.istek_count()
                        if toplam > 1:
                            simdi = time.time()
                            if (simdi
                                    - getattr(self, "_son_istek_liste_ts",
                                              0.0) >= 90.0):
                                adaylar = self._istek_adaylari(5)
                                if adaylar:
                                    self._son_istek_liste_ts = simdi
                                    self._tom_bot.dj_interlude(
                                        "istek_liste", istekler=adaylar,
                                        istek_toplam=toplam,
                                        dinleyici_sayisi=(
                                            self._dinleyici_sayisi()))
                    except Exception:
                        pass
                    self._tom_bot.voice_anons(nick, eser_t, path)
                    self._reload_everything()
                    sira = self.engine.istek_sirasi(path)
                    self._tom_bot.send(
                        channel,
                        _random.choice(_ISTEK_INDIRILDI).format(
                            n=nick, s=sira))
                    self._log(
                        f"[BOT] {nick} eseri {sira}. istek sirasina alindi: {title}")
                else:
                    self._req_kayit_basarisiz(seq)
                    self._tom_bot.send(
                        channel,
                        f"\x02\x0306{nick}\x03\x0f \x02\x0306'{title}' "
                        f"indirilemedi, uzgunum {hitap}\x03\x0f \U0001F61E")
            except Exception as e:
                self._req_kayit_basarisiz(seq)
                self._tom_bot.send(
                    channel,
                    f"\x02\x0306{nick}\x03\x0f "
                    f"\x02\x0306Hata: {str(e)[:80]}\x03\x0f \U0001F61E")
            finally:
                with self._req_lock:
                    self._dl_active = max(0, self._dl_active - 1)

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    def _on_geveze_armagan(self, path, kime, puan, eser, frames):
        try:
            p = os.path.normpath(path)
            with self._sahip_lock:
                self._armagan_sahipleri[p] = ("Tom", kime)
            if frames:
                try:
                    self.engine.enqueue_voice_anons(
                        list(frames), "Geveze Armagan")
                except Exception:
                    pass
            self._reload_everything()
            self._log(f"[GEVEZE] {kime} ({puan} puan) -> {eser} armagan edildi.")
        except Exception:
            pass

    def _on_irc_armagan(self, channel, nick, kimden, kime, query):
        if not (query or "").strip():
            return
        if not self._broadcast_connected:
            self._tom_bot.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f "
                f"\x0301yayin kapali, armagan kabul edemiyorum\n"
                f"\x0301yayin acilinca armagan kabul ederim \x0306\u266A\x03\x0f")
            self._log(f"[BOT] {nick} armagan REDDEDILDI (yayin kapali)")
            return
        self._log(f"[BOT] {nick} armagan: {kimden} -> {kime}: {query}")
        hitap = _tom_hitap(nick)

        from core.tom_bot import find_banned, _sarki_temiz_adi, _armagan_sonek
        yasak = find_banned(query)
        if yasak:
            self._tom_bot.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f \x0301bu icerik yasakli, "
                f"armagan edemiyorum uzgunum\x03\x0f")
            self._log(f"[BOT] {nick} armagan REDDEDILDI (yasakli: {yasak})")
            return

        with self._req_lock:
            self._istek_seq += 1
            seq = self._istek_seq

        if self._istek_tavan_dolu():
            self._tom_bot.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f \x0301kuyruk dolu su an, "
                f"birazdan armagan kabul edebilirim\x03\x0f \U0001F60A")
            self._log(f"[BOT] {nick} armagan REDDEDILDI (kuyruk tavan dolu)")
            return

        with self._req_lock:
            self._dl_active += 1

        def _worker():
            try:
                from core.song_downloader import search_song, download_song
                with self._dl_semafor:
                    result = search_song(query)
                if not result:
                    self._req_kayit_basarisiz(seq)
                    self._tom_bot.send(
                        channel,
                        f"\x02\x0306{nick}\x03\x0f \x02\x0306'{query}' icin "
                        f"sarki bulamadim, uzgunum {hitap}\x03\x0f \U0001F61E")
                    return
                title, url, dur, artist = result
                artist = (artist or "").strip()
                if find_banned(title + " " + artist):
                    self._req_kayit_basarisiz(seq)
                    self._tom_bot.send(
                        channel,
                        f"\x02\x0306{nick}\x03\x0f \x02\x0306'{title}' icerik "
                        f"yasakli, armagan edemiyorum uzgunum {hitap}"
                        f"\x03\x0f")
                    self._log(f"[BOT] {nick} armagan REDDEDILDI (yasakli: {title})")
                    return

                tarama = self._eser_guvenlik_kontrol(
                    channel, nick, query, title, artist, dur, "armagan")
                if not tarama.uygun:
                    self._req_kayit_basarisiz(seq)
                    return
                if tarama.sure and not dur:
                    dur = tarama.sure
                download_dir = r"C:\istekler"
                with self._dl_semafor:
                    path = download_song(url, download_dir, sorgu=query,
                                         baslik=title)
                if path and os.path.isfile(path):
                    self.engine.add_song(path, istek=True)
                    with self._sahip_lock:
                        self._istek_sahipleri[os.path.normpath(path)] = nick
                        self._armagan_sahipleri[os.path.normpath(path)] = (
                            kimden, kime)
                        if len(self._istek_sahipleri) > 200:
                            for eski in list(self._istek_sahipleri)[:50]:
                                self._istek_sahipleri.pop(eski, None)
                        if len(self._armagan_sahipleri) > 200:
                            for eski in list(self._armagan_sahipleri)[:50]:
                                self._armagan_sahipleri.pop(eski, None)
                    eser_t = _sarki_temiz_adi(
                        f"{artist} - {title}" if artist else title)
                    self._tom_bot.voice_anons_armagan(
                        kimden, kime, eser_t, path)
                    self._reload_everything()
                    sira = self.engine.istek_sirasi(path)
                    eser = _sarki_temiz_adi(
                        f"{artist} - {title}" if artist else title)
                    self._tom_bot.send(
                        channel,
                        f"\x02\x0303{kimden}\x03\x0f, "
                        f"\x02\x0306{kime}'{_armagan_sonek(kime)}\x03\x0f "
                        f"\x02\x0305{eser}\x03\x0f eserini "
                        f"\x0306armağan etti\x03\x0f \U0001F49D "
                        f"\x0303İndirdim, listeye ekledim, "
                        f"\x0305No:\x02{sira}\x03\x0f")
                    self._log(
                        f"[BOT] {nick} armagan: {kimden}->{kime} "
                        f"{sira}. sirada: {eser}")
                else:
                    self._req_kayit_basarisiz(seq)
                    self._tom_bot.send(
                        channel,
                        f"\x02\x0306{nick}\x03\x0f \x02\x0306'{title}' "
                        f"indirilemedi, uzgunum {hitap}\x03\x0f \U0001F61E")
            except Exception as e:
                self._req_kayit_basarisiz(seq)
                self._tom_bot.send(
                    channel,
                    f"\x02\x0306{nick}\x03\x0f "
                    f"\x02\x0306Hata: {str(e)[:80]}\x03\x0f \U0001F61E")
            finally:
                with self._req_lock:
                    self._dl_active = max(0, self._dl_active - 1)

        import threading
        threading.Thread(target=_worker, daemon=True).start()

    def _req_kayit_basarisiz(self, seq):
        with self._req_lock:
            self._failed_req.add(seq)

    def _istek_tavan_dolu(self):
        try:
            bekleyen = self.engine.istek_count() if self.engine else 0
        except Exception:
            bekleyen = 0
        with self._req_lock:
            isleyen = self._dl_active
        return (bekleyen + isleyen) >= 10

    def _radyo_acik_mi(self):
        try:
            if bool(getattr(self.conn, "is_connected", False)):
                return True
            if bool(getattr(self, "_broadcast_connected", False)):
                return True
            if bool(getattr(self._tom_bot, "broadcast_active", False)):
                return True
        except Exception:
            pass
        return False

    def _radyo_oto_baglan_kapat(self):
        """Oto Baglan isaretini kaldirir; radyo kapaninca tekrar baglanmaz."""
        kutular = (
            getattr(self, "auto_reconnect_check", None),
            getattr(getattr(self, "_kur", None), "oto_baglan_check", None),
        )
        for kutu in kutular:
            if kutu is None:
                continue
            try:
                kutu.blockSignals(True)
                kutu.setChecked(False)
            except Exception:
                pass
            finally:
                try:
                    kutu.blockSignals(False)
                except Exception:
                    pass
        self.auto_reconnect = False
        try:
            self.engine.auto_reconnect = False
        except Exception:
            pass
        try:
            if hasattr(self.conn, "_reconnect_enabled"):
                self.conn._reconnect_enabled = False
        except Exception:
            pass
        try:
            self._save_full()
        except Exception:
            pass

    def _radyo_calan_eser(self):
        """Calan eseri 'sarki -- sanatci' biciminde dondurur."""
        try:
            cur = getattr(self.engine, "current", None)
            if not cur or len(cur) < 2 or not cur[1]:
                return ""
            from core.tom_bot import _sarki_temiz_adi
            ad = _sarki_temiz_adi(os.path.splitext(cur[1])[0])
            if " - " in ad:
                sol, sag = ad.split(" - ", 1)
                sol, sag = sol.strip(), sag.strip()
                if sol and sag:
                    return f"{sag} -- {sol}"
            return ad
        except Exception:
            return ""

    def _on_radyo_komut(self, channel, nick, islem):
        """IRC / Okey sunucusundan gelen Radyo Kontrol komutlarini uygular."""
        try:
            if islem == "baglan":
                if self._radyo_acik_mi():
                    self._tom_bot.send(
                        channel,
                        f"\u2139 {nick}, radyo zaten a\u00e7\u0131k. "
                        f"\U0001f7e2")
                    return
                f = self._pool_config()
                if not f.get("host") or not f.get("password"):
                    self._tom_bot.send(
                        channel,
                        "\u26a0 Radyo ba\u015flat\u0131lamad\u0131: radyo IP "
                        "veya yay\u0131n \u015fifresi eksik. Ayarlar > "
                        "Yay\u0131n bilgilerini kontrol edin.")
                    return
                self._start_stream()
                self._tom_bot.send(
                    channel,
                    "\U0001f3b5 Radyo ba\u015flat\u0131ld\u0131. "
                    "Y\u00f6netici taraf\u0131ndan yay\u0131na girildi. "
                    "\u0130steklerinizi !cal Ahmet Kaya Kum Gibi yazarak "
                    "isteklerde bulunabilirsiniz. \u0130yi e\u011flenceler "
                    "dileriz. \U0001f3b6")
            elif islem == "bitir":
                self._radyo_oto_baglan_kapat()
                self._stop_stream()
                self._tom_bot.send(
                    channel,
                    "Radyo ba\u011flant\u0131s\u0131 yetkili taraf\u0131ndan "
                    "kesildi. \u0130yi e\u011flenceler dileriz.")
            elif islem == "durum":
                if self._radyo_acik_mi():
                    eser = self._radyo_calan_eser()
                    if eser:
                        self._tom_bot.send(
                            channel,
                            f"Radyo Yay\u0131nda : \u00c7alan eser : {eser} "
                            f"keyifli saatler dileriz. \U0001f3b5")
                    else:
                        self._tom_bot.send(
                            channel,
                            "Radyo Yay\u0131nda : \u00c7alan eser : "
                            "Hen\u00fcz \u015fark\u0131 ba\u015flamad\u0131, "
                            "keyifli saatler dileriz. \U0001f3b5")
                else:
                    self._tom_bot.send(
                        channel,
                        "Radyo \u015fu an kapal\u0131. \u0130yi e\u011flenceler "
                        "dileriz. \U0001f534")
        except Exception as e:
            try:
                self._log(f"Radyo komut hatasi: {e}")
            except Exception:
                pass

    def _on_irc_command(self, channel, nick, cmd):
        low = cmd.lower().strip()
        if low == "!calan":
            cur = self.engine.current
            if cur and cur[1]:
                self._tom_bot.send(
                    channel,
                    f"\x03\x02\x0303Su an calan: "
                    f"\x03\x02\x0303{cur[1]}\x03\x0f "
                    f"\x0303\U0001F3B5\x03\x0f")
            else:
                self._tom_bot.send(
                    channel,
                    "\x0306Su an bir sarki calinmiyor \x03\x0f")
        elif low == "!sira":
            q = self.engine.queue
            if q:
                n = len(q)
                sk = self.engine.istek_count()
                first = q[0][1] if q else ""
                if sk:
                    ilk = self.engine.first_istek_index()
                    ad = q[ilk][1] if ilk is not None else first
                    self._tom_bot.send(
                        channel,
                        f"\x03\x02\x0306{sk} oncelikli istek + "
                        f"{n - sk} normal sarki bekliyor\x03\x0f | "
                        f"\x0306Sira: \x03\x02\x0303{ad}\x03\x0f "
                        f"\x0303\U0001F3B5\x03\x0f")
                else:
                    self._tom_bot.send(
                        channel,
                        f"\x03\x02\x0306{n} sarki bekliyor\x03\x0f | "
                        f"\x0306Siradaki: \x03\x02\x0303{first}\x03\x0f "
                        f"\x0303\U0001F3B5\x03\x0f")
            else:
                self._tom_bot.send(
                    channel,
                    "\x0306Kuyruk bos \x03\x0f \U0001F614")
        elif low.startswith("!del"):
            self._on_irc_del(channel, nick, cmd)

    def _on_irc_del(self, channel, nick, cmd):
        try:
            n = int(cmd.lower().replace("!del", "").strip())
        except ValueError:
            n = 0
        if n <= 0:
            self._tom_bot.send(
                channel,
                f"\x0305!del N\x03\x0f \x0306kullanimi: N = "
                f"\x0303istek sira numarasi\x03\x0f (kendi isteginizi "
                f"silebilirsiniz)")
            return
        cfg = _load_dj_config()
        owner = str(cfg.get("ai_owner_nick", "") or "").casefold()
        soran = nick or ""
        with self._sahip_lock:
            sahipler = dict(self._istek_sahipleri)
        q = self.engine.queue
        sayac = 0
        hedef = None
        for i, (p, _t) in enumerate(q):
            anahtar = os.path.normpath(p)
            if self.engine._istek_key(p) in self.engine.istek_paths:
                sayac += 1
                if sayac == n:
                    hedef = i
                    break
        if hedef is None:
            self._tom_bot.send(
                channel,
                f"\x0305{nick}\x03\x0f \x0306{n}. istek kuyrukta yok\x03\x0f")
            return
        hedef_path = os.path.normpath(q[hedef][0])
        istek_sahibi = sahipler.get(hedef_path, "").casefold() or ""
        yetkili = (soran.casefold() == owner) or not owner or (
            soran.casefold() == istek_sahibi)
        if not yetkili:
            self._tom_bot.send(
                channel,
                f"\x0305{nick}\x03\x0f \x0306sadece istegi atan veya sahip "
                f"silebilir\x03\x0f")
            return
        removed = self.engine.remove_song(hedef)
        if removed:
            with self._sahip_lock:
                self._istek_sahipleri.pop(hedef_path, None)
            self._reload_everything()
            ad = removed[1]
            self._tom_bot.send(
                channel,
                f"\x0305{istek_sahibi or nick}\x03\x0f istegi \x0306silindi"
                f": \x0306{ad}\x03\x0f")
            self._log(f"[BOT] {nick} istegi sildi: {ad}")
        else:
            self._tom_bot.send(
                channel,
                f"\x0306Istek silinemedi, kuyruk degismis olabilir\x03\x0f \U0001F61F")

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.WindowStateChange:
            if self.isMinimized():
                self._show_mini()
            else:
                self._hide_mini()

    def _ensure_mini(self):
        if self._mini is None:
            self._mini = MiniDjWidget(self)
        return self._mini

    def _show_mini(self):
        m = self._ensure_mini()
        m.apply_station(self.dj_name)
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            m.move(geo.right() - m.width() - 20, geo.bottom() - m.height() - 40)
        m.show()
        m.raise_()

    def _hide_mini(self):
        if self._mini is not None:
            self._mini.hide()

    def _on_kicked(self):
        self._log("Sunucu tarafindan kesildi (kick). Oto-baglan aktifse tekrar baglanir.")

    def _apply_connection_state(self, connected):
        _pal = palette()
        if connected:
            self.connect_btn.setText("BAGLANTIYI KES")
            self.connect_btn.setObjectName("dangerBtn")
            self.status_label.setText("Durum: BAGLI - canli yayin aktif")
            self.status_label.setStyleSheet(
                "font-size:18px;font-weight:bold;color:%s;"
                "background:transparent;" % _pal["green"])
            self.live_badge.setText("\u25cf  CANLI YAYIN")
            _bg = _pal["list_sel"]
            self.live_badge.setStyleSheet(
                "background:%s;color:%s;border:1px solid %s;"
                "border-radius:10px;padding:5px 12px;font-size:13px;"
                "font-weight:bold;"
                % (_bg, metin_rengi(_bg), _pal["green"]))
        else:
            self.connect_btn.setText("BAGLAN")
            self.connect_btn.setObjectName("accentBtn")
            self.status_label.setText("Durum: BAGLI DEGIL")
            self.status_label.setStyleSheet(
                "font-size:18px;font-weight:bold;color:%s;"
                "background:transparent;" % _pal["danger"])
            self.live_badge.setText("\u26d4 YAYINDA DEGIL")
            _bg = _pal["list_hover"]
            self.live_badge.setStyleSheet(
                "background:%s;color:%s;border:1px solid %s;"
                "border-radius:10px;padding:5px 12px;font-size:13px;"
                "font-weight:bold;"
                % (_bg, _pal["danger"], _pal["danger"]))
        self.setStyleSheet(theme_qss())

    def _on_ptt(self, checked):
        self.engine.set_mic(checked)
        self.speak_ind.set_talking(checked)
        if checked:
            self.ptt_btn.setText("M\u0130KROFON  \U0001f3a4\nKONUSUYOR")
            self._log("Mikrofon ACIK - muzik %%1'e indi, sesiniz yayinda.")
        else:
            self.ptt_btn.setText("M\u0130KROFON  \U0001f3a4\nbas\u0131l\u0131 tut")

    def _on_talking_change(self, talking):
        self.speak_ind.set_talking(talking)
        self.scope.set_talking(talking)
        if talking and not self.speak_ind._talking_set_log:
            self.speak_ind._talking_set_log = True
            if getattr(self.engine, "mic_active", False):
                self._log("BAS KONUS: muzik %%1'e indi, mikrofon one cikti.")
            else:
                self._log("Konusma algilandi - muzik hafifce arkada kalir, DJ sesi one cikar.")
        if not talking:
            self.speak_ind._talking_set_log = False

    def _refresh_status(self):
        if self.engine.current and self.engine._frames is not None:
            rem = self.engine.remaining_seconds
            tot = self.engine.current_duration
            self.time_label.setText(f"{_fmt_time(rem)} / {_fmt_time(tot)}")
        else:
            self.time_label.setText("-:-- / -:--")
        try:
            self._api_wifi.set_bagli(self._api_hazir())
        except Exception:
            pass

    def _api_hazir(self):
        try:
            from core.settings_store import load_config
            cfg = (load_config() or {}).get("dj", {}) or {}
            if not cfg.get("ai_api_enabled", True):
                return False
            return bool((str(cfg.get("ai_api_key") or "")).strip()
                        or (str(cfg.get("ai_api_key2") or "")).strip()
                        or (str(cfg.get("ai_test_key") or "")).strip())
        except Exception:
            return False

    def _refresh_meters(self):
        e = self.engine
        _pal = palette()
        self.mic_meter.setValue(e.mic_peak_level)
        self.music_meter.setValue(e.music_level)
        out = max(e.mic_peak_level if e.is_talking else 0.0, e.music_level)
        self.out_meter.setValue(out)
        talking = e.is_talking
        self.mic_meter.set_effect(e.mic_peak_level if talking else 0.0)
        self.mic_meter.set_base_color(
            _pal["accent"] if talking else _pal["list_sel"])
        try:
            if talking:
                amp = 90 + int(e.mic_peak_level * 120)
                q = QColor(_pal["accent"])
                k = max(0.25, min(1.0, amp / 255.0))
                r, g, b = (int(q.red() * k), int(q.green() * k),
                           int(q.blue() * k))
                self.mic_area.setStyleSheet(
                    "QFrame { background-color: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                    " stop:0 rgba(%d,%d,%d,245), stop:1 rgba(%d,%d,%d,245));"
                    " border: 2px solid %s; border-radius: 12px; }"
                    % (r, g, b, int(r * 0.6), int(g * 0.6), int(b * 0.6),
                       _pal["accent2"]))
            else:
                c = QColor(_pal["card"])
                c2 = QColor(_pal["list_bg"])
                self.mic_area.setStyleSheet(
                    "QFrame { background-color: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                    " stop:0 rgba(%d,%d,%d,235), stop:1 rgba(%d,%d,%d,235));"
                    " border: 1px solid %s; border-radius: 12px; }"
                    % (c.red(), c.green(), c.blue(),
                       c2.red(), c2.green(), c2.blue(), _pal["danger"]))
        except Exception:
            pass
        self.music_meter.set_base_color(_pal["list_sel"])
        self.out_meter.set_base_color(
            _pal["list_sel"] if talking else _pal["border"])
        self.scope.set_talking(talking)
        self.scope.set_level(e.music_level)
        self.scope.set_mic_level(e.mic_peak_level if talking else 0.0)
        try:
            duck = getattr(e, "duck_current", 1.0)
            self.duck_fill.setGeometry(
                2, 2, max(2, int((self.duck_bar.width() - 4) * duck)), self.duck_bar.height() - 4)
        except Exception:
            pass
        on = self.conn.is_connected
        self.mixer.live_dot.setText("\u25cf CANLI" if on else "\u25cf YAYINA KAPALI")
        self.mixer.live_dot.setStyleSheet(
            "color:%s;font-size:14px;font-weight:bold;background:transparent;"
            % (_pal["green"] if on else _pal["danger"]))

    def _pick_folder(self):
        start = self._dj_start_dir()
        folder = QFileDialog.getExistingDirectory(self, "Sarki Klasoru Sec", start or "")
        if folder:
            found = self.engine.scan_folder(folder)
            self._save_dj_folder(folder)
            self._reload_everything()
            self._log(f"{len(found)} sarki eklendi: {folder}")

    def _pick_file(self):
        start = self._dj_start_dir()
        files, _ = QFileDialog.getOpenFileNames(
            self, "Sarki Dosyalari", start or "",
            "Ses Dosyalari (*.mp3 *.ogg *.wav *.flac *.m4a *.aac *.wma *.opus *.mp4)")
        for fp in files:
            self.engine.add_song(fp)
        if files:
            self._save_dj_folder(os.path.dirname(files[0]))
        self._reload_everything()

    def _dj_start_dir(self):
        p = str(_load_dj_config().get("dj_folder_path", "") or "")
        return p if p and os.path.isdir(p) else ""

    def _save_dj_folder(self, path):
        dj = _load_dj_config()
        dj["dj_folder_path"] = path
        _save_dj_config(dj)

    def _save_list(self):
        dj = _load_dj_config()
        dj["dj_list"] = [(p, t) for p, t in self.engine.queue]
        _save_dj_config(dj)
        self._log(f"Liste kalici kaydedildi ({len(self.engine.queue)} sarki).")

    def _load_saved_list(self, cfg):
        kayitli = cfg.get("dj_list") or []
        eklenen = 0
        for kayit in kayitli:
            if isinstance(kayit, (list, tuple)) and len(kayit) >= 2:
                yol = kayit[0]
                if isinstance(yol, str) and os.path.isfile(yol):
                    self.engine.add_song(yol)
                    eklenen += 1
        if eklenen:
            self._reload_everything()
            self._log(f"Kayitli sarki listesi yuklendi ({eklenen} sarki).")
        return eklenen

    def _auto_load_saved_folder(self, cfg):
        saved = str(cfg.get("dj_folder_path", "") or "")
        if saved and os.path.isdir(saved):
            found = self.engine.scan_folder(saved)
            self._reload_everything()
            self._log(f"Kayitli sarki klasoru yuklendi ({len(found)} sarki): {saved}")

    def _refresh_from_folder(self):
        saved = str(_load_dj_config().get("dj_folder_path", "") or "")
        if not saved or not os.path.isdir(saved):
            self._log("Yenilenecek kayitli klasor bulunamadi.")
            return
        mevcut = {os.path.normcase(os.path.normpath(p))
                  for p, _t in list(self.engine.queue)}
        eklenen = 0
        for root, _dirs, files in os.walk(saved):
            for fn in sorted(files):
                if not fn.lower().endswith(self.engine.AUDIO_EXTS):
                    continue
                yol = os.path.join(root, fn)
                anahtar = os.path.normcase(os.path.normpath(yol))
                if anahtar in mevcut:
                    continue
                self.engine.add_song(yol)
                mevcut.add(anahtar)
                eklenen += 1
        self._reload_everything()
        self._log(f"Klasor yeniden tarandi: {eklenen} yeni sarki eklendi ({saved}).")

    def _reload_everything(self):
        if self.thread() is not QThread.currentThread():
            self._reload_req.emit()
            return
        if hasattr(self, "_cards_list"):
            for card in self._cards_list:
                try:
                    card.reload()
                except Exception:
                    pass
        if hasattr(self, "_kur"):
            try:
                self._kur.reload_all()
            except Exception:
                pass

    def _play_selected(self):
        row = self._a_card.selected_row() if hasattr(self, "_a_card") else -1
        if row < 0:
            self._play_next_auto()
            return
        if self.engine.play_index(row):
            self._reload_everything()
            self.engine.start()
            self._log(f"Caliniyor: {self.engine.current[1]}")

    def _play_next_auto(self):
        if self.engine.play_next():
            self._reload_everything()
            self.engine.start()

    def _remove_selected(self):
        row = self._a_card.selected_row() if hasattr(self, "_a_card") else -1
        if self.engine.remove_song(row):
            self._reload_everything()
            self._log("Sarki listeden silindi.")

    def _on_clear_queue_clicked(self):
        self.engine.clear_queue()
        self._reload_everything()
        self._log("Kuyruk temizlendi.")

    def _on_song_change(self, title):
        self.now_playing.set_song(title)
        if hasattr(self, "_v12_sarki_lbl"):
            self._v12_sarki_lbl.setText(title or "yukleniyor...")
        self._reload_everything()
        if title:
            self._log(f"Sarki basladi: {title}")
            self._maybe_anons(title)
            self._dj_kutusu_sarki_hatirlat()
        self._guncelle_shoutcast_metadata(title, force=True)

    def _guncelle_shoutcast_metadata(self, title, force=False):
        try:
            baslik = str(title or "").strip()
            if not baslik:
                return
            cfg = self._pool_config()
            st = str(cfg.get("server_type") or "icecast").strip().lower()
            dj_adi = str(cfg.get("dj_name") or "").strip()
            slogan = str(cfg.get("slogan") or "").strip()
            on_ek = dj_adi if st == "shoutcast" else (dj_adi or slogan)
            ayirac = " : " if st == "shoutcast" else " - "
            if on_ek and baslik.lower().startswith(
                    (on_ek.lower() + ayirac, on_ek.lower() + " - ")):
                metin = baslik
            elif on_ek:
                metin = f"{on_ek}{ayirac}{baslik}"
            else:
                metin = baslik
            metin = " ".join(metin.split())[:200]
            if not metin:
                return
            if not force and getattr(self, "_son_shoutcast_metadata", None) == metin:
                return
            if self.conn.is_connected:
                self.conn.send_metadata(
                    metin, on_result=lambda ok: self._metadata_sonucu(ok, metin))
            else:
                self._son_shoutcast_metadata = None
        except Exception:
            pass

    def _meta_yeniden_dene(self):
        if not getattr(self, "_broadcast_connected", False):
            return
        if getattr(self, "_son_shoutcast_metadata", None):
            return
        try:
            cur = getattr(self.engine, "current", None)
            if cur and len(cur) >= 2 and cur[1]:
                self._guncelle_shoutcast_metadata(cur[1], force=True)
        except Exception:
            pass

    def _metadata_sonucu(self, ok, metin):
        if ok:
            self._son_shoutcast_metadata = metin
            self._meta_hata_bildirildi = False
        else:
            self._son_shoutcast_metadata = None
            if not getattr(self, "_meta_hata_bildirildi", False):
                self._meta_hata_bildirildi = True
                self._log("Shoutcast metadata gonderilemedi; sunucu adi/sifresi "
                          "veya baglantili yayin kontrol edilmeli.")

    def _dinleyici_sayisi(self):
        try:
            n = getattr(self.conn, "listener_count", None)
            return int(n) if n is not None else None
        except Exception:
            return None

    def _istek_adaylari(self, limit=5):
        """Kuyruktaki bekleyen istekleri sira, nick, sanatci ve eserle doner."""
        try:
            from core.tom_bot import _sarki_temiz_adi, _sanatci_eser_ayir
            with self._sahip_lock:
                sahipler = dict(self._istek_sahipleri)
            try:
                with self.engine._lock:
                    kuyruk = list(self.engine.queue)
                    istekler = set(self.engine.istek_paths)
            except Exception:
                kuyruk = list(self.engine.queue)
                istekler = set(getattr(self.engine, "istek_paths", set()))
            sonuc = []
            sira = 0
            for path, baslik in kuyruk:
                try:
                    anahtar = self.engine._istek_key(path)
                except Exception:
                    anahtar = os.path.normcase(os.path.normpath(path))
                if anahtar not in istekler:
                    continue
                sira += 1
                nick = (sahipler.get(os.path.normpath(path))
                        or "bir dinleyici")
                temiz = _sarki_temiz_adi(baslik or os.path.basename(path))
                sanatci, eser = _sanatci_eser_ayir(temiz)
                if not eser:
                    eser = temiz or "sarki"
                sonuc.append((sira, nick, sanatci, eser, path))
                if limit and len(sonuc) >= limit:
                    break
            return sonuc
        except Exception:
            return []

    def _top5_adaylari(self, limit=5):
        """Isteklerden baslayarak onizlemelik 5 eser secar."""
        try:
            from core.tom_bot import _sarki_temiz_adi, _sanatci_eser_ayir
            try:
                with self.engine._lock:
                    kuyruk = list(self.engine.queue)
                    istekler = set(self.engine.istek_paths)
            except Exception:
                kuyruk = list(self.engine.queue)
                istekler = set(getattr(self.engine, "istek_paths", set()))
            sonuc = []
            gorulen = set()
            try:
                cur = getattr(self.engine, "current", None)
                calan = os.path.normpath(cur[0]) if cur and cur[0] else ""
            except Exception:
                calan = ""

            def _ekle(path, baslik):
                try:
                    anahtar = self.engine._istek_key(path)
                except Exception:
                    anahtar = os.path.normcase(os.path.normpath(path))
                if anahtar in gorulen:
                    return
                if calan and os.path.normpath(path) == calan:
                    return
                temiz = _sarki_temiz_adi(baslik or os.path.basename(path))
                sanatci, eser = _sanatci_eser_ayir(temiz)
                if not eser:
                    return
                gorulen.add(anahtar)
                sonuc.append((sanatci, eser, path))

            for path, baslik in kuyruk:
                try:
                    anahtar = self.engine._istek_key(path)
                except Exception:
                    anahtar = os.path.normcase(os.path.normpath(path))
                if anahtar in istekler:
                    _ekle(path, baslik)
                if limit and len(sonuc) >= limit:
                    break
            if not limit or len(sonuc) < limit:
                for path, baslik in kuyruk:
                    try:
                        anahtar = self.engine._istek_key(path)
                    except Exception:
                        anahtar = os.path.normcase(os.path.normpath(path))
                    if anahtar not in istekler:
                        _ekle(path, baslik)
                    if limit and len(sonuc) >= limit:
                        break
            return sonuc[:limit] if limit else sonuc
        except Exception:
            return []

    def _istek_oncesi_anons(self, path, title):
        try:
            p = os.path.normpath(path)
            with self._sahip_lock:
                nick = self._istek_sahipleri.get(p)
                armagan = self._armagan_sahipleri.get(p)
            if nick:
                self._tom_bot.voice_anons_sync(nick, title, path)
            elif armagan:
                kimden, kime = armagan
                self._tom_bot.voice_anons_armagan_sync(
                    kimden, kime, title, path)
        except Exception:
            pass

    def _maybe_anons(self, title):
        try:
            from core.tom_bot import _sarki_temiz_adi, _anons_debug
            if not self._tom_bot.broadcast_active:
                _anons_debug("Anons atlandi | yayin kapali (bot=%s)"
                             % self._tom_bot.enabled)
                return
            cur = self.engine.current
            if not cur or not cur[0]:
                _anons_debug("Anons atlandi | calan sarki yok")
                return
            path = os.path.normpath(cur[0])
            temiz = os.path.splitext(title or "")[0].strip()
            temiz = _sarki_temiz_adi(temiz or title)
            with self._sahip_lock:
                armagan = self._armagan_sahipleri.get(path)
                if armagan:
                    kimden, kime = armagan
                    self._armagan_sahipleri.pop(path, None)
                nick = self._istek_sahipleri.get(path)
                if nick:
                    self._istek_sahipleri.pop(path, None)
                gev_frames = self._geveze_frames.pop(path, None)
            if armagan:
                _anons_debug("Armagan sarkisi | once anons | %s"
                             % (temiz or title))
                if gev_frames:
                    try:
                        self.engine.register_istek_anons(
                            path, list(gev_frames))
                    except Exception:
                        pass
                return
            if nick:
                _anons_debug("Istek sarkisi | once anons | %s | %s"
                             % (nick, temiz or title))
                return
            self._dj_interlude()
        except Exception:
            pass

    def _dj_interlude(self):
        """Her sarki gecisinde tam olarak bir anons yapar."""
        try:
            from core.tom_bot import _anons_debug
            if not self._tom_bot.broadcast_active:
                _anons_debug(
                    "Interlude atlandi | yayin kapali (bot=%s)"
                    % self._tom_bot.enabled)
                return
            self._interlude_no += 1
            n = self._interlude_no
            self._bilmece_sayac = getattr(self, "_bilmece_sayac", 0) + 1
            istek_var = self.engine.first_istek_index() is not None
            istek_yok = not istek_var
            toplam = self.engine.istek_count() if istek_var else 0
            sayi = self._dinleyici_sayisi()

            if istek_var:
                self._istek_kalan = getattr(self, "_istek_kalan", 4) - 1
                if self._istek_kalan <= 0:
                    self._istek_kalan = 4
                    istekler = self._istek_adaylari(5)
                    if istekler:
                        _anons_debug(
                            "Interlude #%d | istek_liste | %d istek"
                            % (n, toplam))
                        self._son_istek_liste_ts = time.time()
                        self._tom_bot.dj_interlude(
                            "istek_liste", istekler=istekler,
                            istek_toplam=toplam, dinleyici_sayisi=sayi)
                        return
            else:
                self._istek_kalan = getattr(self, "_istek_kalan", 4) - 1
                self._dinleyici_kalan = getattr(
                    self, "_dinleyici_kalan", 6) - 1
                self._top5_kalan = getattr(self, "_top5_kalan", 8) - 1
                self._kimlik_kalan = getattr(self, "_kimlik_kalan", 9) - 1

                if self._top5_kalan <= 0:
                    self._top5_kalan = 8
                    adaylar = self._top5_adaylari(5)
                    if adaylar:
                        _anons_debug("Interlude #%d | top5 | %d eser"
                                     % (n, len(adaylar)))
                        self._tom_bot.dj_interlude("top5", top5=adaylar)
                        return

                if self._dinleyici_kalan <= 0:
                    self._dinleyici_kalan = 6
                    _anons_debug("Interlude #%d | dinleyici | sayi=%s"
                                 % (n, sayi))
                    self._tom_bot.dj_interlude(
                        "dinleyici", dinleyici_sayisi=sayi)
                    return

                if self._istek_kalan <= 0:
                    self._istek_kalan = 4
                    _anons_debug("Interlude #%d | nasil" % n)
                    self._tom_bot.dj_interlude("nasil")
                    return

                if self._kimlik_kalan <= 0:
                    self._kimlik_kalan = 9
                    _anons_debug("Interlude #%d | kimlik" % n)
                    self._tom_bot.dj_interlude("kimlik")
                    return

            if self._bilmece_sayac >= 15:
                self._bilmece_sayac = 0
                _anons_debug("Interlude #%d | bilmece" % n)
                self._tom_bot.dj_interlude("bilmece", istek_yok=istek_yok)
                return

            if n % 6 == 0:
                _anons_debug("Interlude #%d | siir" % n)
                self._tom_bot.dj_interlude("siir", istek_yok=istek_yok)
                return

            tip = ["sohbet", "komik", "geveze", "sohbet",
                   "seslenme", "icerik", "sohbet", "armagan",
                   "sohbet", "nasil"][(n - 1) % 10]
            if istek_var and tip == "nasil":
                tip = "sohbet"
            _anons_debug("Interlude #%d | %s | istek_var=%s"
                         % (n, tip, istek_var))
            self._tom_bot.dj_interlude(tip, istek_yok=istek_yok)
        except Exception as e:
            try:
                from core.tom_bot import _anons_debug
                _anons_debug("Interlude HATA | %r" % (e,))
            except Exception:
                pass

    def _on_queue_reordered(self, old_row, new_row):
        if old_row < 0 or old_row == new_row:
            self._reload_everything()
            return
        if self.engine.reorder_queue(old_row, new_row):
            self._reload_everything()
            self._log("A listesinde sira degistirildi.")
        else:
            self._reload_everything()

    def _on_played_reordered(self, old_row, new_row):
        if old_row < 0 or old_row == new_row:
            self._reload_everything()
            return
        if self.engine.reorder_played(old_row, new_row):
            self._reload_everything()
            self._log("B listesinde sira degistirildi.")
        else:
            self._reload_everything()

    def _goster_gecici(self, etiket, nick, metin):
        if not etiket or not metin:
            self.gecici_label.hide()
            return
        try:
            self._tom_bot.panel_anons_seslendir(etiket, nick, metin)
        except Exception:
            pass
        if etiket in ("SIIR", "HIKAYE", "DOGUM GUNU"):
            self._kose_kutusu.hide()
            self.gecici_label.hide()
            return
        isaret = {"FAL": "\U0001F9EF", "ISTEK": "\U0001F3B5"}.get(etiket, "\U0001F50A")
        if etiket == "ISTEK":
            self._istek_kutu_label.setText(f"{isaret} istek » {nick}: {metin}")
            self._istek_kutusu.move(
                self.x() + max(10, (self.width() - 800) // 2),
                self.y() + 55)
            self._istek_kutusu.show()
            sure = max(12000, min(90000, 5000 + len(metin) * 70))
            self._istek_kutu_timer.start(sure)
            return
        if etiket == "FAL":
            self._fal_kutu_label.setText(f"{isaret} FAL » {nick}: {metin}")
            self._fal_kutusu.move(
                self.x() + max(10, (self.width() - 900) // 2),
                self.y() + 60)
            self._fal_kutusu.show()
            sure = max(15000, min(120000, 6000 + len(metin) * 70))
            self._fal_kutu_timer.start(sure)
            return
        if (etiket in ("SIIR", "HIKAYE", "FIKRA")
                or len(metin) > 200):
            self._kose_kutu_label.setText(
                f"{isaret} {etiket} » {nick}: {metin}")
            self._kose_kutusu.move(
                self.x() + max(10, (self.width() - 920) // 2),
                self.y() + 40)
            self._kose_kutusu.show()
            sure = max(45000, min(240000, 8000 + len(metin) * 150))
            self._kose_kutu_timer.start(sure)
            return
        self.gecici_label.setText(f"{isaret} {etiket} » {nick}: {metin}")
        sure = int(min(45000, 5000 + len(metin) * 60))
        self._gecici_timer.start(sure)
        self.gecici_label.show()

    def _log(self, text):
        if self.thread() is not QThread.currentThread():
            self._log_req.emit(text)
            return
        try:
            self._reload_everything()
        except Exception:
            pass

    def closeEvent(self, event):
        self._hide_mini()
        if not self._confirm_save():
            event.ignore()
            return
        try:
            self._save_full()
        except Exception:
            pass
        try:
            self._save_card_layout()
        except Exception:
            pass
        try:
            self.engine.stop()
        except Exception:
            pass
        try:
            self.conn.stop()
        except Exception:
            pass
        try:
            from core.tts import _tts_kapat
            _tts_kapat()
        except Exception:
            pass
        self._mark_yayin_acik(False)
        super().closeEvent(event)

    def _confirm_save(self):
        _t = palette()
        box = QMessageBox(self)
        box.setWindowTitle("Ayarlari Kaydet")
        box.setIcon(QMessageBox.Question)
        box.setText("Ayarlar kaydedilsin mi?")
        save_btn = box.addButton("Kaydet", QMessageBox.AcceptRole)
        no_btn = box.addButton("Vazgec", QMessageBox.RejectRole)
        save_btn.setStyleSheet(_save_btn_qss(
            _t["accent"], _t["accent2"], _t["border"]))
        no_btn.setStyleSheet(_save_btn_qss(
            _t["card2"], _t["border"], _t["border"]))
        box.setStyleSheet(_save_qss())
        box.exec_()
        return box.clickedButton() is save_btn
