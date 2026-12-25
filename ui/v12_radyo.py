
import math
import os
import time

from PyQt5.QtCore import Qt, QTimer, QRectF, QSize
from PyQt5.QtGui import (
    QColor, QPainter, QPen, QPixmap, QLinearGradient, QFont, QFontMetrics,
    QPainterPath, QBrush)
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame,
    QListWidget, QListWidgetItem, QLineEdit, QCheckBox, QSlider,
    QGridLayout, QSpinBox, QAbstractItemView, QStyledItemDelegate, QStyle,
    QStyleOptionViewItem, QApplication)

try:
    from core.app_paths import resource_path as _rp, config_path as _cfg_path
except Exception:
    _rp = lambda *a: a[0] if a else ""
    _cfg_path = lambda: ""

try:
    from ui.dj_theme import (gold_pixmap, palette, metin_rengi, _tik_qss,
                             aktif_tema, _3D_TEMA, tema_dinleyici_ekle)
except Exception:
    _3D_TEMA = "Altın Kral 3D"

    def gold_pixmap(pix):
        return pix

    def metin_rengi(renk, koyu="#171002", acik="#FFF4D6"):
        return acik

    def _tik_qss(ad=None):
        return ""

    def aktif_tema():
        return "Altin Kral"

    def tema_dinleyici_ekle(fn):
        pass

    def palette():
        return {
            "bg_a": "#120C02", "bg_b": "#2A1D05", "card": "#211703",
            "card2": "#171002", "border": "#A97B15", "text": "#FFF4D6",
            "sub": "#F3D27A", "muted": "#D3AE55", "accent": "#D4AF37",
            "accent2": "#FFD86B", "green": "#5BD6A0", "danger": "#E8892B",
            "yellow": "#FFE07A", "list_bg": "#0D0901",
            "list_sel": "#8A6512", "list_hover": "#4A3507",
        }


_PAL = palette()
_LAV_1 = _PAL["list_bg"]
_LAV_2 = _PAL["bg_b"]
_CERCEVE = "1px solid %s" % _PAL["border"]
_BAND_YAYIN = (_PAL["border"], _PAL["list_sel"])
_BAND_CALAN = (_PAL["list_sel"], _PAL["list_hover"])
_BAND_BILGI = (_PAL["border"], _PAL["list_sel"])
_BAND_SARKI = (_PAL["list_sel"], _PAL["list_hover"])
_BAND_REKLAM = (_PAL["border"], _PAL["list_sel"])
_BAND_MIKRO = (_PAL["list_sel"], _PAL["list_hover"])
_BAND_JINGLE = (_PAL["list_hover"], _PAL["card2"])

_YESIL = _PAL["green"]
_YESIL_H = _PAL["green"]
_KIRMIZI = _PAL["danger"]
_KIRMIZI_H = _PAL["danger"]
_MAVI = _PAL["list_sel"]
_MAVI_H = _PAL["border"]
_SARI = _PAL["border"]
_TURUNCU = _PAL["list_sel"]
_TURUNCU_H = _PAL["border"]
_TURKUAZ = _PAL["border"]
_TURKUAZ_H = _PAL["list_sel"]
_GRI = _PAL["list_hover"]
_GRI_H = _PAL["list_sel"]


def _btn_qss(renk, hover, yukseklik=None, font_size=14):
    h = "" if yukseklik is None else f" height:{yukseklik}px;"
    if aktif_tema() == _3D_TEMA:
        t = palette()
        hi = t["accent2"]
        lo = t["list_sel"]
        return (
            f"QPushButton {{"
            f" background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            f" stop:0 {hi}, stop:0.18 {t['accent']},"
            f" stop:0.55 {t['border']}, stop:0.9 {lo}, stop:1 {t['card2']});"
            f" color:{t['card2']}; border:2px solid {lo};"
            f" border-top:2px solid {hi}; border-radius:9px;"
            f" font-size:{font_size}px; font-weight:900; padding:0 12px;{h} }}"
            f"QPushButton:hover {{"
            f" background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            f" stop:0 {t['text']}, stop:0.25 {hi},"
            f" stop:0.7 {t['accent']}, stop:1 {t['border']});"
            f" color:{t['card2']}; border-top:2px solid {t['text']}; }}"
            f"QPushButton:pressed {{"
            f" background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            f" stop:0 {lo}, stop:0.5 {t['card2']}, stop:1 {t['border']});"
            f" color:{hi}; border-bottom:2px solid {hi}; }}"
            f"QPushButton:disabled {{ background:{t['card2']};"
            f" color:{t['muted']}; border:1px solid {lo}; }}"
            f"QPushButton:checked {{"
            f" background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
            f" stop:0 {t['text']}, stop:0.3 {hi}, stop:1 {t['accent']});"
            f" color:{t['card2']}; border:2px solid {t['text']}; }}")
    return (
        f"QPushButton {{ background:{renk}; color:{metin_rengi(renk)};"
        f" border:2px solid rgba(255, 244, 214, 90); border-radius:8px;"
        f" font-size:{font_size}px; font-weight:900; padding:0 12px;{h} }}"
        f"QPushButton:hover {{ background:{hover};"
        f" color:{metin_rengi(hover)}; }}"
        f"QPushButton:disabled {{ background:#3A2A08; color:#FFF4D6; }}"
        f"QPushButton:checked {{ background:{hover}; color:{metin_rengi(hover)};"
        f" border:2px solid #FFF4D6; }}")


def _label(stil):
    l = QLabel()
    l.setStyleSheet(stil)
    return l


class _SarkiBasligi(QWidget):
    """Sarki adini net, keskin ve animasyonsuz sekilde gosterir."""

    def __init__(self, metin="", renk="#F3D27A", boyut=20, parent=None):
        super().__init__(parent)
        self._metin = ""
        self._renk = QColor(palette()["sub"])
        if renk and renk.startswith("#"):
            self._renk = QColor(renk)
        self._font = QFont("Segoe UI")
        self._font.setPixelSize(int(boyut))
        self._font.setBold(True)
        self._parlak = QColor(palette()["text"])
        self._koyu = QColor(palette()["muted"])
        self.setMinimumHeight(int(boyut) + 18)
        self.setText(metin)

    def setText(self, metin):
        metin = str(metin or "")
        if metin == self._metin:
            return
        self._metin = metin
        self.update()

    def text(self):
        return self._metin

    def set_font_size(self, boyut):
        self._font.setPixelSize(int(boyut))
        self.setMinimumHeight(int(boyut) + 18)
        self.update()

    def paintEvent(self, ev):
        w = self.width()
        h = self.height()
        if w <= 1 or h <= 1 or not self._metin:
            return

        pal = palette()
        self._renk = QColor(pal["sub"])
        self._parlak = QColor(pal["text"])
        self._koyu = QColor(pal["muted"])
        metin = self._metin
        fm = QFontMetrics(self._font)
        if fm.horizontalAdvance(metin) > w - 10:
            metin = fm.elidedText(metin, Qt.ElideRight, max(10, w - 10))
        tw = fm.horizontalAdvance(metin)
        y = int((h + fm.ascent() - fm.descent()) / 2)
        x = max(0, (w - tw) // 2)

        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setFont(self._font)

        p.setPen(QColor(0, 0, 0, 185))
        p.drawText(x + 1, y + 1, metin)

        yol = QPainterPath()
        yol.addText(x, y, self._font, metin)
        g = QLinearGradient(0, y - fm.ascent(), 0, y + fm.descent())
        g.setColorAt(0.0, self._parlak)
        g.setColorAt(0.45, self._renk)
        g.setColorAt(1.0, self._koyu)
        p.save()
        p.setClipPath(yol)
        p.fillRect(0, 0, w, h, QBrush(g))
        p.restore()

        if tw > 12:
            ly = min(h - 2, y + fm.descent() + 4)
            alt = QColor(pal["accent2"])
            cizgi = QLinearGradient(x, 0, x + tw, 0)
            cizgi.setColorAt(0.0, QColor(alt.red(), alt.green(), alt.blue(), 0))
            cizgi.setColorAt(0.18, QColor(alt.red(), alt.green(), alt.blue(), 110))
            cizgi.setColorAt(0.5, QColor(alt.red(), alt.green(), alt.blue(), 185))
            cizgi.setColorAt(0.82, QColor(alt.red(), alt.green(), alt.blue(), 110))
            cizgi.setColorAt(1.0, QColor(alt.red(), alt.green(), alt.blue(), 0))
            p.fillRect(QRectF(x, ly, tw, 1.6), QBrush(cizgi))
        p.end()


class _Kart(QFrame):

    def __init__(self, baslik, band_renk1, band_renk2, anne):
        super().__init__(anne)
        pal = palette()
        if aktif_tema() == _3D_TEMA:
            self.setStyleSheet(
                f"QFrame {{"
                f" background:qlineargradient(x1:0,y1:0,x2:0.35,y2:1,"
                f" stop:0 {pal['accent2']}, stop:0.05 {pal['border']},"
                f" stop:0.45 {pal['card']}, stop:1 {pal['card2']});"
                f" border:2px solid {pal['border']};"
                f" border-top:2px solid {pal['accent2']};"
                f" border-bottom:2px solid {pal['list_sel']};"
                f" border-radius:12px; }}")
        else:
            self.setStyleSheet(
                f"QFrame {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                f" stop:0 {pal['card']}, stop:1 {pal['card2']});"
                f" border:1px solid {pal['border']}; border-radius:12px; }}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        band = QFrame()
        band.setFixedHeight(34)
        band.setStyleSheet(
            f"QFrame {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            f" stop:0 {band_renk1}, stop:1 {band_renk2});"
            f" border-top-left-radius:11px; border-top-right-radius:11px; }}")
        bl = QHBoxLayout(band)
        bl.setContentsMargins(12, 0, 12, 0)
        bt = QLabel(baslik)
        bt.setStyleSheet(
            f"color:{metin_rengi(band_renk1)};font-size:13px;"
            "font-weight:bold;background:transparent;")
        bl.addWidget(bt)
        bl.addStretch(1)
        lay.addWidget(band)
        govde = QWidget()
        govde.setAttribute(Qt.WA_StyledBackground, True)
        govde.setStyleSheet("background:transparent;")
        self.band = band
        self.body = govde
        self.lay = QVBoxLayout(govde)
        self.lay.setContentsMargins(10, 8, 10, 8)
        self.lay.setSpacing(6)
        lay.addWidget(govde, 1)


def _koyu(renk, oran):
    """Tema rengini belirtilen oranda koyulastirir (HSV value)."""
    try:
        return QColor(renk).darker(int(oran))
    except Exception:
        return QColor(renk)


class _SarkiDelegate(QStyledItemDelegate):
    """Sarki listesi icin numara rozetli, kalin ve efektli satir cizimi.

    Varsayilan liste cizimi yerine her satir kendi cizilir; boylece numara
    rozeti, golgeli baslik ve istek yildizi profesyonel bir gorunum alir.
    """

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QSize(s.width(), 46)

    def paint(self, p, option, index):
        t = palette()
        r = option.rect.adjusted(2, 2, -2, -2)
        p.save()
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)

        secili = bool(option.state & QStyle.State_Selected)
        uzerinde = bool(option.state & QStyle.State_MouseOver)
        istek = bool(index.data(Qt.UserRole + 1))
        sira = index.data(Qt.UserRole + 2) or (index.row() + 1)

        if secili:
            g = QLinearGradient(r.left(), 0, r.right(), 0)
            g.setColorAt(0.0, _koyu(t["accent"], 145))
            g.setColorAt(1.0, _koyu(t["accent2"], 130))
            p.setPen(QPen(_koyu(t["accent2"], 145), 1))
            p.setBrush(g)
            p.drawRoundedRect(r, 9, 9)
        elif uzerinde:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t["list_hover"]))
            p.drawRoundedRect(r, 9, 9)
        elif index.row() % 2 == 1:
            c = QColor(t["card"])
            c.setAlpha(130)
            p.setPen(Qt.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(r, 9, 9)

        badge = QRectF(r.left() + 6, r.top() + (r.height() - 26) / 2.0, 36, 26)
        gb = QLinearGradient(badge.left(), badge.top(),
                             badge.left(), badge.bottom())
        if istek:
            gb.setColorAt(0.0, _koyu(t["danger"], 130))
            gb.setColorAt(1.0, _koyu(t["accent"], 145))
        elif secili:
            gb.setColorAt(0.0, QColor(255, 255, 255, 55))
            gb.setColorAt(1.0, QColor(255, 255, 255, 18))
        else:
            gb.setColorAt(0.0, _koyu(t["accent"], 130))
            gb.setColorAt(1.0, _koyu(t["accent2"], 120))
        p.setPen(QPen(QColor(255, 255, 255, 55), 1))
        p.setBrush(gb)
        p.drawRoundedRect(badge, 7, 7)

        nf = QFont(option.font)
        nf.setBold(True)
        nf.setWeight(QFont.Black)
        nf.setPixelSize(15)
        p.setFont(nf)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(badge, Qt.AlignCenter, str(sira))

        x = int(badge.right()) + 12
        tx = QRectF(x, r.top(), r.right() - x - 26, r.height())
        tf = QFont(option.font)
        tf.setBold(True)
        tf.setWeight(QFont.Black)
        tf.setPixelSize(18)
        tf.setLetterSpacing(QFont.AbsoluteSpacing, 0.3)
        p.setFont(tf)
        if secili:
            renk = QColor("#FFFFFF")
        elif istek:
            renk = _koyu(t["yellow"], 120)
        else:
            renk = _koyu(t["text"], 112)
        fm = QFontMetrics(tf)
        metin = fm.elidedText(str(index.data(Qt.DisplayRole) or ""),
                              Qt.ElideRight, max(10, int(tx.width())))
        ty = int(tx.top() + (tx.height() + fm.ascent() - fm.descent()) / 2.0)
        p.setPen(QColor(0, 0, 0, 140))
        p.drawText(int(tx.left()) + 1, ty + 1, metin)
        p.setPen(renk)
        p.drawText(int(tx.left()), ty, metin)

        if istek:
            sf = QFont(option.font)
            sf.setBold(True)
            sf.setPixelSize(15)
            p.setFont(sf)
            p.setPen(_koyu(t["yellow"], 120))
            p.drawText(QRectF(r.right() - 24, r.top(), 18, r.height()),
                       Qt.AlignCenter, "\u2605")

        if not secili:
            p.setPen(QPen(_koyu(t["border"], 155), 1))
            p.drawLine(int(r.left()) + 8, int(r.bottom()),
                       int(r.right()) - 8, int(r.bottom()))
        p.restore()


class _SesBar(QWidget):
    def __init__(self, anne=None):
        super().__init__(anne)
        self._deger = 0.0
        self.setMinimumHeight(34)

    def setValue(self, v):
        try:
            self._deger = max(0.0, min(1.0, float(v)))
        except Exception:
            self._deger = 0.0
        self.update()

    def paintEvent(self, ev):
        t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(t["border"]), 1))
        p.setBrush(QColor(t["card"]))
        p.drawRoundedRect(1, 1, w - 2, h - 2, 7, 7)
        dolgu = max(2, int((w - 8) * self._deger))
        if dolgu > 2:
            g = QLinearGradient(0, 0, w, 0)
            g.setColorAt(0, QColor(t["green"]))
            g.setColorAt(0.6, QColor(t["accent"]))
            g.setColorAt(1, QColor(t["danger"]))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawRoundedRect(4, 4, dolgu, h - 8, 5, 5)
        p.end()


class _DuckBar(QWidget):

    def __init__(self, anne=None):
        super().__init__(anne)
        self._deger = 1.0
        self.setMinimumHeight(14)

    def setValue(self, v):
        try:
            self._deger = max(0.0, min(1.0, float(v)))
        except Exception:
            self._deger = 1.0
        self.update()

    def paintEvent(self, ev):
        t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor(t["border"]), 1))
        p.setBrush(QColor(t["card"]))
        p.drawRoundedRect(1, 1, w - 2, h - 2, 7, 7)
        dolgu = max(2, int((w - 8) * self._deger))
        if dolgu > 2:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(t["accent"]))
            p.drawRoundedRect(4, 4, dolgu, h - 8, 5, 5)
        p.end()


def _resim_yukle(ad):
    try:
        return QPixmap(_rp(ad))
    except Exception:
        return QPixmap()


class _LogoPanel(QWidget):

    def __init__(self, anne=None):
        super().__init__(anne)
        self._pix = QPixmap()

    def set_pixmap(self, pix):
        self._pix = QPixmap(pix) if not pix.isNull() else QPixmap()
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if not self._pix.isNull():
            s = self._pix.size()
            s.scale(self.width(), self.height(), Qt.KeepAspectRatio)
            x = max(0, (self.width() - s.width()) // 2)
            y = max(0, (self.height() - s.height()) // 2)
            p.drawPixmap(x, y, s.width(), s.height(), self._pix)
        p.end()


class _MikIkon(QWidget):

    def __init__(self, anne=None):
        super().__init__(anne)
        self.setFixedSize(60, 60)
        self._on = False
        self._konus = False

    def set_state(self, aktif, konus):
        self._on = bool(aktif)
        self._konus = bool(konus)
        self.update()

    def paintEvent(self, ev):
        t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        g = QLinearGradient(0, 0, w, h)
        g.setColorAt(0, QColor(t["list_hover"]))
        g.setColorAt(1, QColor(t["list_bg"]))
        p.setBrush(g)
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(0, 0, w, h, 13, 13)
        renk = QColor(t["danger"]) if self._on and self._konus else (
            QColor(t["green"]) if self._on else QColor(t["accent"]))
        p.setPen(QPen(renk, 3))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(1, 1, w - 2, h - 2, 12, 12)
        p.setPen(QPen(QColor(t["accent"]), 1))
        p.setBrush(QColor(t["text"]))
        p.drawRoundedRect(21, 7, 18, 16, 5, 5)
        for i in range(1, 3):
            yy = 10 + i * 4
            p.drawLine(23, yy, 37, yy)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t["sub"]))
        p.drawRect(28, 23, 4, 7)
        p.setBrush(QColor(t["text"]))
        p.drawArc(QRectF(20, 26, 20, 18), 180 * 16, 180 * 16)
        p.setBrush(QColor(t["accent"]))
        p.drawRoundedRect(18, 46, 24, 3, 2, 2)
        p.end()


class _Wifi(QWidget):

    def __init__(self, anne=None):
        super().__init__(anne)
        self.setFixedSize(26, 22)
        self._bagli = False

    def set_bagli(self, v):
        self._bagli = bool(v)
        self.update()

    def paintEvent(self, ev):
        t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        sx, sy = w / 52.0, h / 44.0
        r = lambda v: int(round(v))
        p.setPen(QPen(QColor(t["border"]), 1))
        p.setBrush(QColor(t["card"]))
        p.drawRoundedRect(0, 0, w, h, r(10 * sx), r(10 * sy))
        renk = QColor(t["green"]) if self._bagli else QColor(t["danger"])
        aci = QColor(t["green"]) if self._bagli else QColor(t["danger"])
        kalem = max(2, r(5 * min(sx, sy)))
        p.setPen(QPen(renk, kalem))
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(r(9 * sx), r(1 * sy), r(34 * sx), r(32 * sy)), 25 * 16, 130 * 16)
        p.drawArc(QRectF(r(14 * sx), r(5 * sy), r(24 * sx), r(24 * sy)), 30 * 16, 120 * 16)
        p.setPen(QPen(aci, kalem))
        p.drawArc(QRectF(r(19 * sx), r(9 * sy), r(14 * sx), r(14 * sy)), 40 * 16, 100 * 16)
        p.setPen(Qt.NoPen)
        p.setBrush(renk)
        p.drawEllipse(r(21 * sx), r(35 * sy), r(10 * sx), r(10 * sy))
        p.end()


class _DjMixer(QWidget):

    RENKLER = ["#D4AF37", "#F3D27A", "#FFD86B", "#FFF4D6",
               "#D4AF37", "#FFD86B", "#F3D27A", "#F3D27A",
               "#D4AF37", "#F3D27A"]

    RENKLER_KONUS = ["#FFD86B", "#F3D27A", "#FFD86B", "#F3D27A",
                     "#F3D27A", "#F3D27A", "#F3D27A", "#D4AF37",
                     "#D4AF37", "#F3D27A"]

    def __init__(self, anne=None):
        super().__init__(anne)
        t = palette()
        self.setObjectName("djmix")
        self.setStyleSheet(
            f"QWidget#djmix {{ background:{t['list_bg']};"
            f" border:1px solid {t['border']}; border-radius:12px; }}")
        self.RENKLER = [t["accent"], t["sub"], t["accent2"], t["text"],
                        t["accent"], t["accent2"], t["sub"], t["sub"],
                        t["accent"], t["sub"]]
        self.RENKLER_KONUS = [t["accent2"], t["sub"], t["accent2"], t["sub"],
                              t["sub"], t["sub"], t["sub"], t["accent"],
                              t["accent"], t["sub"]]
        self._enerji = 0.0
        self._faz = 0.0
        self._konus = False
        self._z = QTimer(self)
        self._z.timeout.connect(self._adim)
        self._z.start(110)

    def set_enerji(self, v):
        self._enerji = max(0.0, min(1.0, float(v)))
        self.update()

    def set_konus(self, konus):
        self._konus = bool(konus)
        self.update()

    def _adim(self):
        self._faz += 0.5
        self.update()

    def paintEvent(self, ev):
        t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width()
        h = self.height()
        import math
        n = 18
        kapi = 3
        bosluk = max(1, (w - 6 - n * kapi) // (n + 1))
        dar = self._enerji < 0.05
        guclu = max(0.0, min(1.0, self._enerji))
        if self._konus:
            renkler = [t["accent2"], t["sub"], t["accent2"], t["sub"],
                       t["sub"], t["sub"], t["sub"], t["accent"],
                       t["accent"], t["sub"]]
        else:
            renkler = [t["accent"], t["sub"], t["accent2"], t["text"],
                       t["accent"], t["accent2"], t["sub"], t["sub"],
                       t["accent"], t["sub"]]
        x = 4 + bosluk
        for i in range(n):
            dalga = math.sin(self._faz + i * 0.55 + math.pi * 0.5)
            yuk = (0.06 + guclu * 0.94) * (0.25 + 0.75 * abs(dalga))
            tepe = int(h - 10 - yuk * (h - 18))
            if dar:
                p.setPen(QPen(QColor(t["card"]), 1))
                p.drawLine(x, h - 10 - 3, x, h - 10)
            else:
                renk = QColor(renkler[i % len(renkler)])
                g = QLinearGradient(0, h, 0, tepe)
                g.setColorAt(0.0, renk.darker(170))
                g.setColorAt(0.5, renk.darker(115))
                g.setColorAt(1.0, renk.lighter(115))
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawRoundedRect(x, tepe, kapi, max(1, h - 10 - tepe), 1, 1)
            x = x + kapi + bosluk
        p.setPen(QPen(QColor(t["accent2"]), 1))
        p.drawLine(4, h - 9, w - 4, h - 9)
        p.setPen(QPen(QColor(t["text"]), 2))
        p.drawLine(w // 2 - 16, h - 5, w // 2 + 16, h - 5)
        if self._konus:
            p.setPen(QPen(QColor(t["danger"]), 2))
            p.drawRect(1, 1, w - 2, h - 2)
        p.end()


class _DuckEfekt(QWidget):

    def __init__(self, anne=None):
        super().__init__(anne)
        self.setFixedSize(150, 30)
        self._deger = 1.0
        self._konus = False
        self._faz = 0.0
        self._z = QTimer(self)
        self._z.timeout.connect(self._adim)
        self._z.start(90)

    def set_deger(self, v, konus=False):
        self._deger = max(0.02, min(1.0, float(v)))
        self._konus = bool(konus)
        self.update()

    def _adim(self):
        self._faz += 0.35
        self.update()

    def paintEvent(self, ev):
        t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(t["list_bg"]))
        p.drawRoundedRect(0, 0, w, h, 10, 10)
        import math
        uz = int((w - 6) * self._deger)
        if uz > 0:
            g = QLinearGradient(0, 0, w, 0)
            g.setColorAt(0, QColor(t["accent"]))
            g.setColorAt(0.5, QColor(t["muted"]))
            g.setColorAt(1, QColor(t["accent"]))
            p.setBrush(g)
            p.drawRoundedRect(3, 3, uz - 3, h - 6, 7, 7)
        parlak = int((math.sin(self._faz) * 0.5 + 0.5) * max(8, uz - 14))
        if self._deger >= 0.02 and uz > 12:
            p.setPen(QPen(QColor(t["text"]), 3))
            p.drawLine(6 + parlak, 6, 6 + parlak, h - 6)
        if self._konus:
            p.setPen(QPen(QColor(t["danger"]), 2))
            p.drawRect(0, 0, w - 1, h - 1)
        p.end()


class V12Radyo(QWidget):

    def __init__(self, panel):
        super().__init__(panel)
        self.p = panel
        self.e = panel.engine
        self.conn = panel.conn
        self._kartlar = []
        self._btn_kayit = []
        self._nav_kayit = []
        tema_dinleyici_ekle(self._tema_3d_yenile)
        try:
            sig = getattr(panel._tom_bot, "baglanti_durumu", None)
            if sig is not None:
                sig.connect(self._bot_durum_yenile)
        except Exception:
            pass
        self._kur()
        self._tazele_timer = QTimer(self)
        self._tazele_timer.timeout.connect(self._tazele)
        self._tazele_timer.start(700)
        self._saat_timer = QTimer(self)
        self._saat_timer.timeout.connect(self._saat_tik)
        self._saat_timer.start(1000)
        self._oto_baglan_timer = QTimer(self)
        self._oto_baglan_timer.timeout.connect(self._oto_baglan_kontrol)
        self._oto_baglan_timer.start(4000)
        self.reload_all()

    def _oto_baglan_toglendi(self, checked):
        try:
            self.p._on_auto_reconnect(checked)
        except Exception:
            pass

    def _oto_baglan_kontrol(self):
        try:
            chk = getattr(self, "oto_baglan_check", None)
            if chk is None or not chk.isChecked():
                return
            if not getattr(self.conn, "is_connected", False):
                self.p._start_stream()
        except Exception:
            pass

    def paintEvent(self, ev):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(palette()["list_bg"]))
        p.end()
        super().paintEvent(ev)

    def _kart(self, baslik, r1, r2, odak=True):
        k = _Kart(baslik, r1, r2, self)
        if odak:
            self._kartlar.append(k)
        return k

    def _btn(self, metin, renk, hover, slot, checkable=False, font_size=13):
        b = QPushButton(metin)
        b.setStyleSheet(_btn_qss(renk, hover, font_size=font_size))
        b.setCursor(Qt.PointingHandCursor)
        b.setCheckable(checkable)
        b.clicked.connect(slot)
        if checkable:
            b.toggled.connect(slot)
        self._btn_kayit.append((b, renk, hover, font_size))
        return b

    def _tema_3d_yenile(self, ad=None):
        try:
            u3d = (ad or aktif_tema()) == _3D_TEMA
            pal = palette()
            for b, renk, hover, fs in getattr(self, "_btn_kayit", []):
                r = (pal["list_hover"] if renk == _GRI else renk)
                hv = (pal["list_sel"] if hover == _GRI_H else hover)
                b.setStyleSheet(_btn_qss(r, hv, font_size=fs))
            for b, renk in getattr(self, "_nav_kayit", []):
                b.setStyleSheet(self._nav_qss(renk, u3d))
            m = getattr(self, "_sol_menu_frame", None)
            if m is not None:
                if u3d:
                    m.setStyleSheet(
                        f"QFrame {{"
                        f" background:qlineargradient(x1:0,y1:0,x2:1,y2:0.4,"
                        f" stop:0 {pal['card2']}, stop:0.5 {pal['card']},"
                        f" stop:1 {pal['list_bg']});"
                        f" border:2px solid {pal['border']};"
                        f" border-top:2px solid {pal['accent2']};"
                        f" border-bottom:2px solid {pal['list_sel']};"
                        f" border-radius:12px; }}")
                else:
                    m.setStyleSheet(
                        f"QFrame {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                        f" stop:0 {_LAV_1}, stop:1 #211703);"
                        f" border:1px solid #A97B15; border-radius:12px; }}")
            lbl = getattr(self, "bot_ad_lbl", None)
            if lbl is not None:
                nick = lbl.text().replace("\u265b ", "").replace("\U0001f916 ", "")
                lbl.setText(("\u265b  " if u3d else "\U0001f916 ") + nick)
            for kart in getattr(self, "_kartlar", []):
                if u3d:
                    kart.setStyleSheet(
                        f"QFrame {{"
                        f" background:qlineargradient(x1:0,y1:0,x2:0.35,y2:1,"
                        f" stop:0 {pal['accent2']}, stop:0.05 {pal['border']},"
                        f" stop:0.45 {pal['card']}, stop:1 {pal['card2']});"
                        f" border:2px solid {pal['border']};"
                        f" border-top:2px solid {pal['accent2']};"
                        f" border-bottom:2px solid {pal['list_sel']};"
                        f" border-radius:12px; }}")
                else:
                    kart.setStyleSheet(
                        f"QFrame {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                        f" stop:0 {pal['card']}, stop:1 {pal['card2']});"
                        f" border:1px solid {pal['border']}; border-radius:12px; }}")
        except Exception:
            pass

    def _nav_qss(self, renk, u3d=False):
        if u3d:
            pal = palette()
            return (
                f"QPushButton {{"
                f" background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
                f" stop:0 {pal['accent2']}, stop:0.2 {pal['accent']},"
                f" stop:0.6 {pal['border']}, stop:1 {pal['list_sel']});"
                f" color:{pal['card2']}; border:2px solid {pal['list_sel']};"
                f" border-top:2px solid {pal['accent2']}; border-radius:9px;"
                f" font-size:15px; font-weight:900; padding-left:12px;"
                f" text-align:left; height:30px; }}"
                f"QPushButton:hover {{"
                f" background:qlineargradient(x1:0,y1:0,x2:0,y2:1,"
                f" stop:0 {pal['text']}, stop:0.3 {pal['accent2']},"
                f" stop:1 {pal['accent']});"
                f" border-top:2px solid {pal['text']}; }}"
                f"QPushButton:pressed {{ background:{pal['list_sel']};"
                f" color:{pal['accent2']}; }}")
        return (
            f"QPushButton {{ background:#211703; color:#FFF4D6;"
            f" border:2px solid {renk}; border-radius:8px;"
            f" font-size:15px; font-weight:900; padding-left:12px;"
            f" text-align:left; height:30px; }}"
            f"QPushButton:hover {{ background:{renk}; color:#FFF9E6;"
            f" border:2px solid #FFF4D6; }}"
            f"QPushButton:pressed {{ background:{renk}; color:#FFF9E6; }}")

    def _liste(self, font=14):
        t = palette()
        sec = metin_rengi(t["list_sel"], t["card2"], t["text"])
        l = QListWidget()
        l.setStyleSheet(
            f"QListWidget {{ background:{t['list_bg']}; color:{t['sub']};"
            f" border:1px solid {t['border']}; border-radius:8px;"
            f" font-size:{font}px; font-weight:bold; }}"
            f"QListWidget::item {{ padding:5px 9px; }}"
            f"QListWidget::item:selected {{ background:{t['list_sel']};"
            f" color:{sec}; }}"
            f"QListWidget::item:hover {{ background:{t['list_hover']}; }}")
        return l

    def _kaydir(self, metin, minv, maxv, val, slot):
        s = QSlider(Qt.Horizontal)
        s.setMinimum(minv)
        s.setMaximum(maxv)
        s.setValue(int(val))
        s.valueChanged.connect(slot)
        s.setStyleSheet(
            "QSlider::groove:horizontal { height:6px; background:#211703;"
            " border-radius:3px; }"
            "QSlider::handle:horizontal { width:16px; margin:-6px 0;"
            " background:#FFF4D6; border-radius:8px; }"
            "QSlider::sub-page:horizontal { background:#D4AF37;"
            " border-radius:3px; }")
        if metin:
            s.setToolTip(metin)
        return s

    def _kur(self):
        ana = QVBoxLayout(self)
        ana.setContentsMargins(0, 0, 0, 0)
        ana.setSpacing(8)
        satir = QHBoxLayout()
        satir.setSpacing(8)
        satir.addWidget(self._sol_menu(), 0)
        sag = QVBoxLayout()
        sag.setSpacing(8)
        sag.addLayout(self._ust_kartlar(), 0)
        sag.addWidget(self._transport(), 0)
        sag.addLayout(self._icerik_kartlar(), 1)
        satir.addLayout(sag, 1)
        ana.addLayout(satir, 1)

    def _sol_menu(self):
        from core.app_paths import resource_path as _rp
        m = QFrame()
        self._sol_menu_frame = m
        m.setFixedWidth(284)
        u3d = aktif_tema() == _3D_TEMA
        if u3d:
            pal = palette()
            m.setStyleSheet(
                f"QFrame {{"
                f" background:qlineargradient(x1:0,y1:0,x2:1,y2:0.4,"
                f" stop:0 {pal['card2']}, stop:0.5 {pal['card']},"
                f" stop:1 {pal['list_bg']});"
                f" border:2px solid {pal['border']};"
                f" border-top:2px solid {pal['accent2']};"
                f" border-bottom:2px solid {pal['list_sel']};"
                f" border-radius:12px; }}")
        else:
            m.setStyleSheet(
                f"QFrame {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
                f" stop:0 {_LAV_1}, stop:1 #211703);"
                f" border:1px solid #A97B15; border-radius:12px; }}")
        ml = QVBoxLayout(m)
        ml.setContentsMargins(10, 12, 10, 12)
        ml.setSpacing(8)
        logo = QLabel()
        try:
            pix = QPixmap(_rp("ustlogo.png"))
            if pix.isNull():
                pix = QPixmap(_rp("panel.png"))
            logo.setPixmap(pix.scaled(
                260, 110, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
        except Exception:
            logo.setText("KURUMSAL YAYIN PANELİ")
            logo.setStyleSheet(
                "color:#FFF4D6;font-size:14px;font-weight:bold;"
                "background:transparent;")
        ml.addWidget(logo, 0, Qt.AlignHCenter)

        def _nav(metin, renk, slot):
            b = QPushButton(metin)
            b.setStyleSheet(self._nav_qss(renk, u3d))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(slot)
            self._nav_kayit.append((b, renk))
            ml.addWidget(b)
            return b

        _nav("\U0001f4e6  DJ KUTUSU", _MAVI,
             self.p._dj_kutusu_penceresi_ac)
        _nav("\U0001f4e2  KULAKLIK YENİLE", _TURUNCU,
             self.p._kulaklik_yenile)
        _nav("\U0001f4fb  RADYO KONTROL", "#D4AF37",
             self._radyo_kontrol_ac)
        ml.addSpacing(6)

        _nav("\u2699  AYARLAR", _GRI, self.p._open_settings)
        _nav("\U0001f5e8  BOT AYARLARI", _GRI, self.p._open_irc_settings)
        _nav("\U0001f510  L\u0130SANS", _GRI,
             getattr(self.p, "_v12_lisans", lambda: None))
        tema = _nav("\U0001f3a8  TEMALAR", _GRI,
                    getattr(self.p, "_v12_temalar", lambda: None))
        tema.setToolTip("Aray\u00fcz rengini de\u011fi\u015ftir")
        _nav("\u2b06  G\u00dcNCELLE", _GRI,
             getattr(self.p, "_v12_guncelle", lambda: None))
        ml.addStretch(1)

        self.mikser = _DjMixer()
        self.mikser.setFixedHeight(96)
        ml.addWidget(self.mikser)
        return m

    def _ust_kartlar(self):
        row = QHBoxLayout()
        row.setSpacing(8)

        k1 = self._kart("\U0001f4e1  YAYIN DURUM", *_BAND_YAYIN, odak=False)
        k1.setFixedHeight(170)
        ust = QHBoxLayout()
        ust.setSpacing(8)
        self.yayin_durum = _label(
            "color:#E8892B;font-size:18px;font-weight:bold;background:transparent;")
        self.yayin_durum.setText("\u25cf  YAYIN KAPALI")
        ust.addWidget(self.yayin_durum)
        self.oto_baglan_check = QCheckBox("Oto Ba\u011flan (4 sn)")
        self.oto_baglan_check.setStyleSheet(
            "QCheckBox { color:#F3D27A; font-size:15px; font-weight:bold; }"
            + _tik_qss())
        self.oto_baglan_check.setChecked(False)
        self.oto_baglan_check.toggled.connect(self._oto_baglan_toglendi)
        ust.addSpacing(14)
        ust.addWidget(self.oto_baglan_check)
        ust.addStretch(1)
        k1.lay.addLayout(ust)
        bt = QHBoxLayout()
        bt.setSpacing(6)
        b1 = self._btn("\U0001f517  BA\u011eLAN", _PAL["green"], _PAL["green"],
                       self.p._start_stream)
        b2 = self._btn("\u23f9  Yay\u0131n Bitir", _KIRMIZI, _KIRMIZI_H, self.p._stop_stream)
        bt.addWidget(b1)
        bt.addWidget(b2)
        bt.addStretch(1)
        k1.lay.addLayout(bt)
        self.yayin_sunucu = _label(
            "color:#F3D27A;font-size:15px;font-weight:bold;background:transparent;")
        k1.lay.addWidget(self.yayin_sunucu)
        sat = QHBoxLayout()
        sat.setSpacing(16)
        self.dinleyici_lbl = _label(
            "color:#5BD6A0;font-size:17px;font-weight:bold;background:transparent;")
        self.dinleyici_lbl.setText("\U0001f465 Dinleyici: --")
        self.yayin_sure_lbl = _label(
            "color:#F3D27A;font-size:15px;font-weight:bold;background:transparent;")
        self.yayin_sure_lbl.setText("\u23f1 S\u00fcre: 00:00:00")
        sat.addWidget(self.dinleyici_lbl)
        sat.addWidget(self.yayin_sure_lbl)
        sat.addStretch(1)
        k1.lay.addLayout(sat)
        row.addWidget(k1, 10)

        k2 = self._kart("\U0001f3b5  \u00c7ALAN \u015eARKI", *_BAND_CALAN, odak=False)
        k2.setFixedHeight(170)
        self.sarki_lbl = _SarkiBasligi(
            "\U0001f3b5 \u00c7alan: -", "#F3D27A", 20)
        k2.lay.addWidget(self.sarki_lbl, 1)
        sure_sat = QHBoxLayout()
        sure_sat.setSpacing(18)
        self.sure_lbl = _label(
            "color:#F3D27A;font-size:20px;font-weight:bold;background:transparent;")
        self.sure_lbl.setText("\u23f1 S\u00fcre: --:--")
        self.kalan_lbl = _label(
            "color:#5BD6A0;font-size:20px;font-weight:bold;background:transparent;")
        self.kalan_lbl.setText("\u23f3 Kalan: --:--")
        sure_sat.addWidget(self.sure_lbl)
        sure_sat.addWidget(self.kalan_lbl)
        sure_sat.addStretch(1)
        k2.lay.addLayout(sure_sat)
        dur = QHBoxLayout()
        dur.setSpacing(12)
        self.oto_lbl = _label(
            "color:#D4AF37;font-size:13px;font-weight:bold;background:transparent;")
        self.oto_lbl.setText("")
        self.pause_lbl = _label(
            "color:#E8892B;font-size:13px;font-weight:bold;background:transparent;")
        self.pause_lbl.setText("")
        dur.addWidget(self.oto_lbl)
        dur.addWidget(self.pause_lbl)
        dur.addStretch(1)
        k2.lay.addLayout(dur)
        k2.lay.addStretch(1)
        row.addWidget(k2, 20)

        k3 = self._kart("\U0001f550  SAAT / DURUM", *_BAND_BILGI, odak=False)
        k3.setFixedHeight(170)
        k3.lay.setContentsMargins(10, 8, 10, 10)
        k3.lay.setSpacing(6)
        baslik_lbl = k3.band.findChild(QLabel)
        if baslik_lbl is not None:
            baslik_lbl.setAlignment(Qt.AlignHCenter)
            bl = k3.band.layout()
            for i in range(bl.count() - 1, -1, -1):
                if bl.itemAt(i).spacerItem() is not None:
                    bl.takeAt(i)
        u3d = aktif_tema() == _3D_TEMA
        pal = palette()
        k3.lay.addStretch(1)
        self.saat_lbl = _label(
            "color:%s;font-size:18px;font-weight:900;background:transparent;"
            % pal["text"])
        self.saat_lbl.setMinimumWidth(0)
        self.saat_lbl.setAlignment(Qt.AlignHCenter)
        self.saat_lbl.setText("--:--:--")
        k3.lay.addWidget(self.saat_lbl)
        self.tarih_lbl = _label(
            "color:%s;font-size:12px;font-weight:900;background:transparent;"
            % pal["sub"])
        self.tarih_lbl.setMinimumWidth(0)
        self.tarih_lbl.setAlignment(Qt.AlignHCenter)
        self.tarih_lbl.setText("")
        k3.lay.addWidget(self.tarih_lbl)
        self._saat_tik()

        ayirici = QFrame()
        ayirici.setFixedHeight(2)
        ayirici.setStyleSheet(
            f"QFrame {{ background:{pal['border']}; border:none;"
            f" border-radius:1px; }}")
        k3.lay.addWidget(ayirici)

        durum_sat = QHBoxLayout()
        durum_sat.setContentsMargins(0, 0, 0, 0)
        durum_sat.setSpacing(6)
        durum_sat.setAlignment(Qt.AlignHCenter)

        api_sut = QVBoxLayout()
        api_sut.setContentsMargins(0, 0, 0, 0)
        api_sut.setSpacing(4)
        api_bas = QHBoxLayout()
        api_bas.setContentsMargins(0, 0, 0, 0)
        api_bas.setSpacing(4)
        api_bas.setAlignment(Qt.AlignHCenter)
        self.api_wifi = _Wifi()
        self.api_wifi.set_bagli(False)
        self.api_wifi.setToolTip("API baglantisi")
        api_bas.addWidget(self.api_wifi)
        api_ad = _label(
            "color:%s;font-size:12px;font-weight:900;background:transparent;"
            % pal["sub"])
        api_ad.setAlignment(Qt.AlignHCenter)
        api_ad.setText("API")
        api_bas.addWidget(api_ad)
        api_sut.addLayout(api_bas)
        self.api_durum_lbl = _label(
            "color:#E8892B;font-size:12px;font-weight:900;background:transparent;")
        self.api_durum_lbl.setAlignment(Qt.AlignHCenter)
        self.api_durum_lbl.setText("KOPTU")
        api_sut.addWidget(self.api_durum_lbl)
        durum_sat.addLayout(api_sut)

        bol = QFrame()
        bol.setFixedWidth(2)
        bol.setFixedHeight(48)
        bol.setStyleSheet(
            f"QFrame {{ background:{pal['border']}; border:none;"
            f" border-radius:1px; }}")
        durum_sat.addWidget(bol)

        bot_sut = QVBoxLayout()
        bot_sut.setContentsMargins(0, 0, 0, 0)
        bot_sut.setSpacing(4)
        self.bot_ad_lbl = _label(
            "color:%s;font-size:12px;font-weight:900;background:transparent;"
            % pal["sub"])
        self.bot_ad_lbl.setAlignment(Qt.AlignHCenter)
        self.bot_ad_lbl.setText(("\u265b " if u3d else "\U0001f916 ") + "Tom")
        bot_sut.addWidget(self.bot_ad_lbl)
        self.bot_durum_lbl = _label(
            "color:#E8892B;font-size:12px;font-weight:900;background:transparent;")
        self.bot_durum_lbl.setAlignment(Qt.AlignHCenter)
        self.bot_durum_lbl.setText("\u25cf Koptu")
        self.bot_durum_lbl.setToolTip("Bot sunucu baglantisi")
        bot_sut.addWidget(self.bot_durum_lbl)
        durum_sat.addLayout(bot_sut)
        k3.lay.addLayout(durum_sat)
        k3.lay.addStretch(1)
        row.addWidget(k3, 13)
        return row

    def _transport(self):
        bar = QFrame()
        bar.setFixedHeight(64)
        bar.setStyleSheet(
            f"QFrame {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            f" stop:0 {_PAL['card']}, stop:1 {_PAL['bg_b']});"
            f" border:1px solid {_PAL['accent']}; border-radius:12px; }}")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(10, 8, 10, 8)
        bl.setSpacing(8)

        def _dug(metin, renk, hover, tip, slot):
            b = QPushButton(metin)
            b.setFixedSize(52, 48)
            b.setStyleSheet(
                f"QPushButton {{ background:{renk}; color:{metin_rengi(renk)};"
                f" border:1px solid rgba(255, 244, 214, 90); border-radius:24px;"
                f" font-size:23px; font-weight:bold; padding:0px;"
                f" text-align:center; }}"
                f"QPushButton:hover {{ background:{hover};"
                f" color:{metin_rengi(hover)}; }}"
                f"QPushButton:checked {{ background:{hover};"
                f" color:{metin_rengi(hover)}; border:2px solid #FFF4D6; }}")
            b.setToolTip(tip)
            b.setCursor(Qt.PointingHandCursor)
            b.setCheckable(bool(tip.startswith("OTO")))
            b.clicked.connect(slot)
            bl.addWidget(b)
            return b

        self.tr_play = _dug("\u25b6", _YESIL, _YESIL_H, "Cal", self.p._play_next_auto)
        self.tr_stop = _dug("\u25a0", _KIRMIZI, _KIRMIZI_H, "DUR",
                            self.e.stop_music)
        self.tr_next = _dug("\u23ed", _MAVI, _MAVI_H, "Sonraki", self.p._play_next_auto)
        self.tr_oto = _dug("\U0001f3a7", "#D4AF37", "#D4AF37", "OTO DJ", self._oto_dj)
        br = self._btn("GELEN MESAJ", _TURUNCU, _TURUNCU_H,
                       self.p._gelen_mesaj_penceresi_ac)
        br.setStyleSheet(_btn_qss(_TURUNCU, _TURUNCU_H, yukseklik=46)
                         .replace("font-size:13px", "font-size:17px")
                         .replace("padding:0 12px", "padding:0 18px"))
        br.setMinimumWidth(170)
        br.setToolTip(
            "Dinleyicilerin !djyaz ile gonderdigi mesajlari gosterir "
            "(en fazla 5). Mesajlar sira ile sesli okunur.")
        self.tr_ai_anons = QCheckBox("YAPAY ZEKA ANONS ETSİN Mİ ?")
        self.tr_ai_anons.setFont(QFont("Segoe UI", 14, QFont.Bold))
        self.tr_ai_anons.setCursor(Qt.PointingHandCursor)
        _tp = palette()
        self.tr_ai_anons.setStyleSheet(
            f"QCheckBox {{ background:transparent; color:{_tp['text']};"
            f" spacing:10px; font-size:15px; font-weight:bold; padding:4px 2px; }}"
            + _tik_qss())
        self.tr_ai_anons.setToolTip(
            "İşaretliyse yapay zekâ anonsları devam eder.\n"
            "İşaret kaldırılırsa yayında hiç anons yapılmaz.")
        self.tr_ai_anons.setChecked(
            bool(getattr(self.e, "voice_anons_enabled", True)))
        self.tr_ai_anons.toggled.connect(self.p._on_ai_anons_toggle)
        bl.addWidget(br)
        bl.addWidget(self.tr_ai_anons)
        bl.addStretch(1)
        bl_sag = QHBoxLayout()
        bl_sag.setSpacing(6)
        vm = _label("color:#F3D27A;font-size:14px;font-weight:bold;background:transparent;")
        vm.setText("\U0001f3b5 M\u00dczik")
        bl_sag.addWidget(vm)
        self.muzik_slider = self._kaydir(
            "Muzik sesi", 0, 100, 100, self._on_muzik)
        self.muzik_slider.setMinimumWidth(170)
        self.muzik_slider.setMinimumHeight(28)
        bl_sag.addWidget(self.muzik_slider)
        self.tr_muzik_val = QLabel("%100")
        self.tr_muzik_val.setStyleSheet(
            "color:#5BD6A0;font-size:13px;font-weight:bold;background:transparent;")
        self.tr_muzik_val.setMinimumWidth(42)
        bl_sag.addWidget(self.tr_muzik_val)
        bl.addLayout(bl_sag)
        return bar

    def _icerik_kartlar(self):
        grd = QGridLayout()
        grd.setSpacing(10)

        k1 = self._kart("\U0001f3b5  \u015eARKI L\u0130STES\u0130", *_BAND_SARKI)
        ust = QHBoxLayout()
        ust.setSpacing(6)
        b1 = self._btn("\U0001f4c1  Klas\u00f6r", _MAVI, _MAVI_H, self.p._pick_folder, font_size=15)
        b2 = self._btn("\U0001f4c2  Dosya", _MAVI, _MAVI_H, self.p._pick_file, font_size=15)
        b3 = self._btn("\U0001f4be  Kaydet", _GRI, _GRI_H, self.p._save_list, font_size=15)
        b4 = self._btn("\u2716  Sil", _KIRMIZI, _KIRMIZI_H, self._sarki_sil, font_size=15)
        b5 = self._btn("\U0001f9f9  Temizle", _KIRMIZI, _KIRMIZI_H, self._sarki_temizle, font_size=15)
        by = self._btn("\u21bb  Yenile", _TURKUAZ, _TURKUAZ_H, self._sarki_yenile, font_size=15)
        by.setToolTip("Kayitli klasoru yeniden tarar ve listeyi gunceller")
        for b in (b1, b2, b3, by, b4, b5):
            b.setMinimumHeight(36)
            ust.addWidget(b)
        ust.addStretch(1)
        k1.lay.addLayout(ust)
        self.sarki_ara = QLineEdit()
        self.sarki_ara.setPlaceholderText("Sarkida ara...")
        self.sarki_ara.setStyleSheet(
            "QLineEdit { background:#120C02; color:#F3D27A;"
            " border:1px solid #A97B15; border-radius:10px;"
            " padding:8px 12px; font-size:16px; font-weight:bold; }")
        self.sarki_ara.textChanged.connect(self._sarki_filtre)
        k1.lay.addWidget(self.sarki_ara)
        self.sarki_list = self._liste(18)
        self.sarki_list.setItemDelegate(_SarkiDelegate(self.sarki_list))
        self.sarki_list.setUniformItemSizes(True)
        self.sarki_list.setDragEnabled(True)
        self.sarki_list.setAcceptDrops(True)
        self.sarki_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.sarki_list.setDefaultDropAction(Qt.MoveAction)
        self.sarki_list.setDropIndicatorShown(True)
        self.sarki_list.model().rowsMoved.connect(self._sarki_tasindi)
        self.sarki_list.itemDoubleClicked.connect(self._sarki_cal)
        k1.lay.addWidget(self.sarki_list, 1)
        alt = QHBoxLayout()
        alt.setSpacing(6)
        self.sarki_sayi_lbl = _label(
            "color:#F3D27A;font-size:13px;font-weight:bold;background:transparent;")
        alt.addWidget(self.sarki_sayi_lbl)
        alt.addStretch(1)
        bcal = self._btn("\u25b6  Se\u00e7ileni \u00c7al", _YESIL, _YESIL_H, self._sarki_cal)
        bsn = self._btn("\u23ed  Sonraki", _MAVI, _MAVI_H, self.p._play_next_auto)
        alt.addWidget(bcal)
        alt.addWidget(bsn)
        k1.lay.addLayout(alt)
        grd.addWidget(k1, 0, 0, 2, 1)

        k2 = self._kart("\U0001f4e2  REKLAM Y\u00d6NET\u0130M\u0130", *_BAND_REKLAM)
        ust = QHBoxLayout()
        ust.setSpacing(6)
        ra1 = self._btn("\U0001f4c1  Klas\u00f6r", _TURUNCU, _TURUNCU_H, self.p._pick_single_folder)
        ra2 = self._btn("\U0001f4c2  Dosya", _TURUNCU, _TURUNCU_H, self.p._pick_single_files)
        ra3 = self._btn("\u2716  Sil", _KIRMIZI, _KIRMIZI_H, self._reklam_sil)
        ra4 = self._btn("\U0001f9f9  Temizle", _KIRMIZI, _KIRMIZI_H, self._reklam_temizle)
        for b in (ra1, ra2, ra3, ra4):
            ust.addWidget(b)
        ust.addStretch(1)
        k2.lay.addLayout(ust)
        self.reklam_yol_lbl = _label(
            "color:#FFD86B;font-size:15px;font-weight:bold;background:transparent;")
        self.reklam_yol_lbl.setWordWrap(True)
        self.reklam_yol_lbl.setText(
            "\U0001f4c1  " + (str(getattr(self.p, "_single_folder", "") or "")
                              or "Klas\u00f6r se\u00e7ilmedi"))
        k2.lay.addWidget(self.reklam_yol_lbl)
        self.reklam_list = self._liste(18)
        self.reklam_list.itemDoubleClicked.connect(self._reklam_cal)
        k2.lay.addWidget(self.reklam_list, 1)
        oko = QHBoxLayout()
        oko.setSpacing(6)
        self.oto_reklam_check = QCheckBox("Otomatik reklam")
        self.oto_reklam_check.setStyleSheet(
            "QCheckBox { color:#F3D27A; font-size:14px; font-weight:bold; }"
            + _tik_qss())
        self.oto_reklam_check.toggled.connect(self._reklam_oto_toggled)
        self.reklam_dk = QSpinBox()
        self.reklam_dk.setRange(1, 120)
        self.reklam_dk.setValue(self.e.ad_interval_min)
        self.reklam_dk.setSuffix(" dk")
        self.reklam_dk.valueChanged.connect(self._reklam_aralik)
        self.reklam_dk.setStyleSheet(
            "QSpinBox { background:#120C02; color:#F3D27A;"
            " border:1px solid #A97B15; border-radius:6px;"
            " padding:4px 6px; font-size:16px; font-weight:bold; }")
        rekal = _label("color:#F3D27A;font-size:14px;background:transparent;")
        rekal.setText("aral\u0131k:")
        oko.addWidget(self.oto_reklam_check)
        oko.addWidget(rekal)
        oko.addWidget(self.reklam_dk)
        oko.addStretch(1)
        bcal2 = self._btn("\u25b6  \u00c7al", _YESIL, _YESIL_H, self._reklam_cal)
        bdur2 = self._btn("\u25a0  Dur", _KIRMIZI, _KIRMIZI_H, lambda: self.e.stop_single())
        oko.addWidget(bcal2)
        oko.addWidget(bdur2)
        k2.lay.addLayout(oko)
        self.reklam_durum = _label(
            "color:#F3D27A;font-size:15px;font-weight:bold;background:transparent;")
        self.reklam_durum.setText("")
        k2.lay.addWidget(self.reklam_durum)
        grd.addWidget(k2, 1, 1)

        k3 = self._kart("\U0001f3a4  M\u0130KROFON", *_BAND_MIKRO)
        ikili = QHBoxLayout()
        ikili.setSpacing(10)
        sol_blok = QVBoxLayout()
        sol_blok.setSpacing(5)
        self.mik_ikon = _MikIkon()
        self.mik_ikon.set_state(False, False)
        sol_blok.addWidget(self.mik_ikon, 0, Qt.AlignHCenter)
        bas_mik = _label(
            "color:#E8892B;font-size:13px;font-weight:bold;background:transparent;")
        bas_mik.setText("PROFESYONEL\nM\u0130KROFON")
        bas_mik.setAlignment(Qt.AlignCenter)
        sol_blok.addWidget(bas_mik)
        self.mik_durum = _label(
            "color:#E8892B;font-size:13px;font-weight:bold;background:transparent;")
        self.mik_durum.setText("M\u0130K KAPALI")
        self.mik_durum.setAlignment(Qt.AlignCenter)
        sol_blok.addWidget(self.mik_durum)
        sol_blok.addStretch(1)
        ikili.addLayout(sol_blok, 0)
        sag_blok = QVBoxLayout()
        sag_blok.setSpacing(5)
        ust = QHBoxLayout()
        ust.setSpacing(6)
        self.ptt_btn = self._btn(
            "\U0001f3a4  BAS KONU\u015e", _KIRMIZI, _KIRMIZI_H,
            self._on_ptt, checkable=True)
        self.ptt_btn.setFixedSize(200, 30)
        self.ptt_btn.setStyleSheet(
            f"QPushButton {{ background:{_PAL['danger']};"
            f" color:{metin_rengi(_PAL['danger'])};"
            f" border:2px solid {_PAL['text']}; border-radius:8px;"
            f" font-size:15px; font-weight:bold; }}"
            f"QPushButton:hover {{ background:{_PAL['danger']}; }}"
            f"QPushButton:checked {{ background:{_PAL['green']};"
            f" color:{metin_rengi(_PAL['green'])};"
            f" border:2px solid {_PAL['text']}; }}"
            f"QPushButton:checked:hover {{ background:{_PAL['sub']};"
            f" color:{metin_rengi(_PAL['sub'])}; }}")
        ust.addWidget(self.ptt_btn, 0, Qt.AlignLeft)
        sag_blok.addLayout(ust)
        sat2 = QHBoxLayout()
        sat2.setSpacing(6)
        l1 = _label("color:#F3D27A;font-size:13px;background:transparent;")
        l1.setText("Mik seviye")
        sat2.addWidget(l1)
        self.mik_slider = self._kaydir("", 0, 100, 100, self._on_mik_gain)
        sat2.addWidget(self.mik_slider, 1)
        self.bilgi_gain = _label(
            "color:#E8892B;font-size:13px;background:transparent;")
        sat2.addWidget(self.bilgi_gain)
        sag_blok.addLayout(sat2)
        oto_sat = QHBoxLayout()
        oto_sat.setSpacing(6)
        self.oto_mik_check = QCheckBox("Oto-mikrofon (konu\u015fma alg\u0131la)")
        self.oto_mik_check.setStyleSheet(
            "QCheckBox { color:#F3D27A; font-size:13px; font-weight:bold; }"
            + _tik_qss())
        self.oto_mik_check.toggled.connect(self._on_oto_mik)
        oto_sat.addWidget(self.oto_mik_check)
        self.booth_check = QCheckBox("\U0001f507  Sesi Kapat")
        self.booth_check.setStyleSheet(
            "QCheckBox { color:#F3D27A; font-size:14px; font-weight:bold; }"
            + _tik_qss())
        self.booth_check.toggled.connect(self.e.set_booth_mute)
        oto_sat.addWidget(self.booth_check)
        self.temiz_ses_check = QCheckBox("Temiz Ses")
        self.temiz_ses_check.setChecked(True)
        self.temiz_ses_check.setToolTip(
            "Gürültü engelleme + otomatik seviye + yumuşak limiter")
        self.temiz_ses_check.setStyleSheet(
            "QCheckBox { color:#F3D27A; font-size:13px; font-weight:bold; }"
            + _tik_qss())
        self.temiz_ses_check.toggled.connect(self._on_temiz_ses)
        oto_sat.addWidget(self.temiz_ses_check)
        oto_sat.addStretch(1)
        sag_blok.addLayout(oto_sat)
        sat3 = QHBoxLayout()
        sat3.setSpacing(6)
        l2 = _label("color:#F3D27A;font-size:13px;background:transparent;")
        l2.setText("Mik boost")
        sat3.addWidget(l2)
        self.boost_slider = self._kaydir("", 0, 24, 8, self._on_boost)
        sat3.addWidget(self.boost_slider, 1)
        self.bilgi_boost = _label(
            "color:#E8892B;font-size:13px;background:transparent;")
        sat3.addWidget(self.bilgi_boost)
        sag_blok.addLayout(sat3)
        met = QHBoxLayout()
        met.setSpacing(6)
        l3 = _label("color:#F3D27A;font-size:13px;background:transparent;")
        l3.setText("Seviye")
        met.addWidget(l3)
        self.mik_meter = _SesBar()
        met.addWidget(self.mik_meter, 1)
        sag_blok.addLayout(met)
        kis = QHBoxLayout()
        kis.setSpacing(6)
        self.duck_check = QCheckBox("M\u00fczik K\u0131sma")
        self.duck_check.setChecked(True)
        self.duck_check.setStyleSheet(
            "QCheckBox { color:#D4AF37; font-size:13px; font-weight:bold; }"
            + _tik_qss())
        self.duck_check.toggled.connect(self._on_duck_toggle)
        kis.addWidget(self.duck_check)
        self.duck_efekt = _DuckEfekt()
        self.duck_efekt.setFixedHeight(20)
        kis.addWidget(self.duck_efekt, 1)
        sag_blok.addLayout(kis)
        ikili.addLayout(sag_blok, 1)
        k3.lay.addLayout(ikili)
        k3.lay.addStretch(1)
        grd.addWidget(k3, 0, 1)
        return grd

    def _saat_tik(self):
        try:
            from datetime import datetime as _dt
            bugun = _dt.now()
            aylar = {1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan",
                     5: "Mayıs", 6: "Haziran", 7: "Temmuz", 8: "Ağustos",
                     9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık"}
            gunler = {0: "Pazartesi", 1: "Salı", 2: "Çarşamba",
                      3: "Perşembe", 4: "Cuma", 5: "Cumartesi",
                      6: "Pazar"}
            self.saat_lbl.setText(bugun.strftime("%H:%M:%S"))
            self.tarih_lbl.setText(
                f"{bugun.day} {aylar[bugun.month]} {bugun.year}  "
                f"{gunler[bugun.weekday()]}")
        except Exception:
            pass

    def _radyo_kontrol_ac(self):
        try:
            from ui.radyo_kontrol import RadyoKontrolDialog
            dlg = RadyoKontrolDialog(self.p)
            dlg.exec_()
        except Exception as e:
            try:
                self.p._log(f"Radyo Kontrol acilamadi: {e}")
            except Exception:
                pass

    def _odak(self, i):
        try:
            i = int(i)
            t = palette()
            for idx, k in enumerate(self._kartlar):
                if idx == i:
                    k.setStyleSheet(
                        "QFrame { background:%s;"
                        " border:4px solid %s; border-radius:12px; }"
                        % (t["list_hover"], t["text"]))
                else:
                    k.setStyleSheet(
                        f"QFrame {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                        f" stop:0 {t['bg_b']}, stop:1 {t['bg_a']});"
                        f" border:1px solid {t['border']}; border-radius:12px; }}")
            if not hasattr(self, "_odak_timer"):
                self._odak_timer = QTimer(self)
                self._odak_timer.setSingleShot(True)
                self._odak_timer.timeout.connect(self._odak_sifirla)
            self._odak_timer.start(900)
        except Exception:
            pass

    def _odak_sifirla(self):
        try:
            t = palette()
            for k in self._kartlar:
                k.setStyleSheet(
                    f"QFrame {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
                    f" stop:0 {t['bg_b']}, stop:1 {t['bg_a']});"
                    f" border:1px solid {t['border']}; border-radius:12px; }}")
        except Exception:
            pass

    def _oto_dj(self, checked):
        try:
            self.e.auto_dj = bool(checked)
            self.e.modelist = "karma" if checked else "sira"
            self.e._invalidate_preload()
            if checked:
                self.e.play_next()
        except Exception:
            pass

    def _on_muzik(self, v):
        try:
            self.e.set_master_volume(max(0.0, min(1.0, int(v) / 100.0)))
            pct = int(v)
            if hasattr(self, "fon_value") and self.fon_value is not None:
                self.fon_value.setText(f"%{pct}")
            trv = getattr(self, "tr_muzik_val", None)
            if trv is not None:
                trv.setText(f"%{pct}")
        except Exception:
            pass

    def _on_duck_toggle(self, on):
        try:
            self.e.set_duck_enabled(bool(on))
        except Exception:
            pass

    def _on_ptt(self, checked):
        try:
            self.e.set_mic(bool(checked))
            if bool(checked):
                self.ptt_btn.setText("\U0001f3a4  KONU\u015eUYOR")
            else:
                self.ptt_btn.setText("\U0001f3a4  BAS KONU\u015e")
        except Exception:
            pass

    def _on_oto_mik(self, on):
        try:
            self.e.set_auto_mic(bool(on))
        except Exception:
            pass

    def _on_mik_gain(self, v):
        try:
            self.e.set_mic_gain(max(0.0, min(1.0, int(v) / 100.0)))
        except Exception:
            pass

    def _on_boost(self, v):
        try:
            self.e.set_mic_boost_db(int(v))
            self.bilgi_boost.setText(f"{v} dB")
        except Exception:
            pass

    def _on_temiz_ses(self, on):
        try:
            self.e.set_clean_audio(bool(on))
        except Exception:
            pass

    def _duraklat(self):
        try:
            self.e.paused = True
        except Exception:
            pass

    def _surdur(self):
        try:
            self.e.paused = False
        except Exception:
            pass

    def _reklam_aralik(self, v):
        try:
            self.e.set_ad_interval(int(v))
        except Exception:
            pass

    def _sarki_filtre(self, metin):
        for i in range(self.sarki_list.count()):
            it = self.sarki_list.item(i)
            it.setHidden(bool(metin) and metin.lower() not in it.text().lower())

    def _sarki_cal(self):
        row = self.sarki_list.currentRow()
        if row < 0 or row >= len(self.e.queue):
            self.p._play_next_auto()
            return
        try:
            if self.e.play_index(row):
                self.e.start()
                self.reload_all()
        except Exception:
            pass

    def _sarki_sil(self):
        row = self.sarki_list.currentRow()
        if 0 <= row < len(self.e.queue):
            self.e.remove_song(row)
            self.reload_all()

    def _sarki_tasindi(self, *args):
        try:
            e = self.e
            q = list(e.queue)
            yeni = []
            for i in range(self.sarki_list.count()):
                item = self.sarki_list.item(i)
                eski = item.data(Qt.UserRole)
                if isinstance(eski, int) and 0 <= eski < len(q):
                    yeni.append(q[eski])
            if len(yeni) == len(q):
                e.queue[:] = yeni
        except Exception:
            pass

    def _sarki_temizle(self):
        self.e.clear_queue()
        self.reload_all()

    def _sarki_yenile(self):
        """Kayitli sarki klasorunu yeniden tarar ve listeyi gunceller."""
        try:
            self.p._refresh_from_folder()
        except Exception as e:
            try:
                self.p._log(f"Liste yenilenemedi: {e}")
            except Exception:
                pass
        self.reload_all()

    def _reklam_cal(self):
        row = self.reklam_list.currentRow()
        if not (0 <= row < len(self.e.singles)):
            try:
                self.p._log("Calinacak reklami secin.")
            except Exception:
                pass
            return
        if not self.e.play_single_index(row):
            try:
                self.p._log("Reklam yuklenemedi/calinamadi.")
            except Exception:
                pass
            return
        try:
            if not getattr(self.e, "_running", False):
                self.e.start()
        except Exception as e:
            try:
                self.p._log(f"Reklam motoru baslatilamadi: {e}")
            except Exception:
                pass
        self.reload_all()
        try:
            if 0 <= row < self.reklam_list.count():
                self.reklam_list.setCurrentRow(row)
        except Exception:
            pass

    def _reklam_ui_senkron(self):
        """Oto-reklam kutusu ve araligi motorun guncel durumuna esitler."""
        try:
            self.oto_reklam_check.blockSignals(True)
            self.oto_reklam_check.setChecked(bool(self.e.ads_enabled))
        except Exception:
            pass
        finally:
            try:
                self.oto_reklam_check.blockSignals(False)
            except Exception:
                pass
        try:
            self.reklam_dk.blockSignals(True)
            self.reklam_dk.setValue(int(self.e.ad_interval_min))
        except Exception:
            pass
        finally:
            try:
                self.reklam_dk.blockSignals(False)
            except Exception:
                pass

    def _reklam_oto_toggled(self, on):
        """Otomatik reklami ac/kapat; C kartindaki kutuyla senkron tut."""
        on = bool(on)
        try:
            self.e.set_ads_enabled(on)
        except Exception:
            pass
        chk = getattr(self.p, "single_check", None)
        if chk is not None and chk.isChecked() != on:
            try:
                chk.blockSignals(True)
                chk.setChecked(on)
            finally:
                try:
                    chk.blockSignals(False)
                except Exception:
                    pass
        try:
            self.p._save_full()
        except Exception:
            pass
        self._reklam_ui_senkron()

    def _reklam_sil(self):
        row = self.reklam_list.currentRow()
        if 0 <= row < len(self.e.singles):
            self.e.remove_single(row)
            self.reload_all()

    def _reklam_temizle(self):
        self.e.clear_singles()
        self.reload_all()

    def reload_all(self):
        try:
            self._reload_sarki()
        except Exception:
            pass
        try:
            self._reload_reklam()
        except Exception:
            pass

    def _reload_sarki(self):
        e = self.e
        onceki = self.sarki_list.currentRow()
        metin = self.sarki_filtre_metni()
        self.sarki_list.blockSignals(True)
        self.sarki_list.clear()
        for i, (path, title) in enumerate(e.queue):
            etiket = title or os.path.basename(path)
            sira = i + 1
            itm = QListWidgetItem(etiket)
            itm.setData(Qt.UserRole, i)
            itm.setData(Qt.UserRole + 1, bool(self.e.is_istek(path)))
            itm.setData(Qt.UserRole + 2, sira)
            self.sarki_list.addItem(itm)
        self.sarki_list.blockSignals(False)
        if 0 <= onceki < self.sarki_list.count():
            self.sarki_list.setCurrentRow(onceki)
        if metin:
            self._sarki_filtre(metin)
        self.sarki_sayi_lbl.setText(
            f"Kuyruk: {len(e.queue)} \u2022 \u0130stek: {e.istek_count()}")

    def sarki_filtre_metni(self):
        try:
            return self.sarki_ara.text()
        except Exception:
            return ""

    def _reload_reklam(self):
        e = self.e
        onceki = self.reklam_list.currentRow()
        self.reklam_list.blockSignals(True)
        self.reklam_list.clear()
        for path, title, dur, _ in e.singles:
            etiket = title or os.path.basename(path)
            if dur:
                dk = int(dur) // 60
                sn = int(dur) % 60
                etiket = f"{etiket}  ({dk:02d}:{sn:02d})"
            self.reklam_list.addItem(QListWidgetItem(etiket))
        self.reklam_list.blockSignals(False)
        if 0 <= onceki < self.reklam_list.count():
            self.reklam_list.setCurrentRow(onceki)
        self._reklam_ui_senkron()

    def _bot_durum_yenile(self, *_args):
        try:
            tb = getattr(self.p, "_tom_bot", None)
            nick = getattr(getattr(tb, "irc", None), "nickname", "") or ""
            if not nick or nick.lower() in ("kullanici", "tom"):
                try:
                    cfg_nick = str(tb._ai_cfg().get("nick", "") or "")
                except Exception:
                    cfg_nick = ""
                nick = cfg_nick or "Tom"
            tac = "\u265b  " if aktif_tema() == _3D_TEMA else "\U0001f916 "
            self.bot_ad_lbl.setText(tac + nick)
            bot_on = bool(getattr(tb, "connected", False))
            if bot_on:
                self.bot_durum_lbl.setText("\u25cf Ba\u011fland\u0131")
                renk = palette()["green"]
            else:
                self.bot_durum_lbl.setText("\u25cf Koptu")
                renk = palette()["danger"]
            self.bot_durum_lbl.setStyleSheet(
                "color:%s;font-size:12px;font-weight:900;"
                "background:transparent;" % renk)
        except Exception:
            pass

    def _tazele(self):
        try:
            e = self.e
            on = bool(self.conn.is_connected)
            try:
                self.p._tom_bot.broadcast_active = bool(on)
            except Exception:
                pass
            if on:
                renk = (palette()["green"] if int(time.time()) % 2 == 0
                        else palette()["list_sel"])
                self.yayin_durum.setText("\u25cf  YAYINDA")
                self.yayin_durum.setStyleSheet(
                    "color:%s;font-size:18px;font-weight:bold;background:transparent;" % renk)
            else:
                self.yayin_durum.setText("\u25cf  YAYIN KAPALI")
                self.yayin_durum.setStyleSheet(
                    "color:%s;font-size:18px;font-weight:bold;"
                    "background:transparent;" % palette()["danger"])
            dgl = self._sunucu_bilgi()
            self.yayin_sunucu.setText(dgl)
            din = getattr(self.conn, "listener_count", None)
            if isinstance(din, int):
                self.dinleyici_lbl.setText(f"\U0001f465 Dinleyici: {din}")
                self.dinleyici_lbl.setStyleSheet(
                    "color:%s;font-size:17px;font-weight:bold;"
                    "background:transparent;" % palette()["green"])
            else:
                self.dinleyici_lbl.setText("\U0001f465 Dinleyici: --")
                self.dinleyici_lbl.setStyleSheet(
                    "color:%s;font-size:17px;font-weight:bold;"
                    "background:transparent;" % palette()["accent"])
            if on and getattr(self.p, "_broadcast_start", 0):
                s = int(time.time() - self.p._broadcast_start)
                hh, rem = divmod(s, 3600)
                mm, ss = divmod(rem, 60)
                self.yayin_sure_lbl.setText(f"\u23f1 S\u00fcre: {hh:02d}:{mm:02d}:{ss:02d}")
            else:
                self.yayin_sure_lbl.setText("\u23f1 S\u00fcre: --:--:--")
            cur = getattr(e, "current", None)
            if cur:
                baslik = (cur[1] or os.path.basename(cur[0]) or "").strip()
                if self.e.is_istek(cur[0]):
                    baslik = "\u27a4 \u0130STEK  " + baslik
                self.sarki_lbl.setText(f"\U0001f3b5 {baslik}")
            else:
                self.sarki_lbl.setText("\U0001f3b5 \u00c7alan: -")
            self.oto_lbl.setText(
                "\U0001f3a7 OTO DJ" if getattr(e, "auto_dj", False)
                else "\U0001f3b5 DJ manuel")
            try:
                oto_acik = bool(getattr(e, "auto_dj", False))
                if self.tr_oto.isChecked() != oto_acik:
                    self.tr_oto.blockSignals(True)
                    self.tr_oto.setChecked(oto_acik)
                    self.tr_oto.blockSignals(False)
            except Exception:
                pass
            self.pause_lbl.setText(
                "\u23f8 DURAKLATILDI" if getattr(e, "paused", False) else "")
            try:
                zf = lambda s: "%02d:%02d" % (max(0, int(s)) // 60, max(0, int(s)) % 60)
                pr = int(getattr(e, "current_elapsed", 0) or 0)
                ps = int(getattr(e, "current_duration", 0) or 0)
                self.sure_lbl.setText(f"\u23f1 S\u00fcre: {zf(ps)}")
                if ps > 0:
                    self.kalan_lbl.setText(
                        f"\u23f3 Kalan: {zf(max(0, ps - pr))}")
                else:
                    self.kalan_lbl.setText("\u23f3 Kalan: --:--")
            except Exception:
                pass
            if e.is_talking:
                self.mik_durum.setText("D\u0130NAM\u0130K OLARAK A\u00c7IK")
                self.mik_durum.setStyleSheet(
                    "color:%s;font-size:13px;font-weight:bold;"
                    "background:transparent;" % palette()["green"])
            elif e.auto_mic:
                self.mik_durum.setText("OTO-M\u0130K BEKLEMEDE")
                self.mik_durum.setStyleSheet(
                    "color:%s;font-size:13px;font-weight:bold;"
                    "background:transparent;" % palette()["accent"])
            else:
                self.mik_durum.setText("M\u0130K KAPALI")
                self.mik_durum.setStyleSheet(
                    "color:%s;font-size:13px;font-weight:bold;"
                    "background:transparent;" % palette()["danger"])
            self.mik_ikon.set_state(
                bool(e.mic_active or e.auto_mic), bool(e.is_talking))
            self.mik_meter.setValue(e.mic_peak_level)
            try:
                duck_acik = getattr(self, "duck_check", None) is None or \
                    self.duck_check.isChecked()
                duck_v = (getattr(e, "duck_current", 1.0) if duck_acik else 1.0)
                self.duck_efekt.set_deger(duck_v, bool(e.is_talking))
            except Exception:
                pass
            try:
                sarki_var = bool(e.current and not e.paused)
                if e.is_talking:
                    self.mikser.set_konus(True)
                    self.mikser.set_enerji(
                        0.85 + float(getattr(e, "mic_peak_level", 0.0)) * 0.15)
                else:
                    self.mikser.set_konus(False)
                    if sarki_var:
                        import math
                        pr = float(getattr(e, "current_elapsed", 0) or 0)
                        self.mikser.set_enerji(0.5 + 0.3 * math.sin(pr * 2.2))
                    else:
                        self.mikser.set_enerji(0.03)
            except Exception:
                pass
            self._bot_durum_yenile()
            try:
                bagli = bool(self.p._api_hazir())
                self.api_wifi.set_bagli(bagli)
                if bagli:
                    self.api_durum_lbl.setText("BA\u011eLI")
                    self.api_durum_lbl.setStyleSheet(
                        "color:%s;font-size:12px;font-weight:900;"
                        "background:transparent;" % palette()["green"])
                else:
                    self.api_durum_lbl.setText("KOPTU")
                    self.api_durum_lbl.setStyleSheet(
                        "color:%s;font-size:12px;font-weight:900;"
                        "background:transparent;" % palette()["danger"])
            except Exception:
                pass
            try:
                self.reklam_yol_lbl.setText(
                    "\U0001f4c1  " + (str(getattr(self.p, "_single_folder", "") or "")
                                      or "Klas\u00f6r se\u00e7ilmedi"))
            except Exception:
                pass
            try:
                ks = e.secs_to_next_ad()
                if not getattr(e, "ads_enabled", False):
                    self.reklam_durum.setText("\u23f9 Oto-reklam kapal\u0131")
                elif ks is None or ks <= 0:
                    self.reklam_durum.setText(
                        "\U0001f4e2 Reklam oynat\u0131l\u0131yor...")
                else:
                    dk2, sn2 = int(ks // 60), int(ks % 60)
                    self.reklam_durum.setText(
                        f"\U0001f4e2 Reklama kalan s\u00fcre: {dk2} dk {sn2:02d} sn")
            except Exception:
                pass
        except Exception:
            pass

    def _sunucu_bilgi(self):
        try:
            cfg = self.p._pool_config()
            host = cfg.get("host", "") or "-"
            sport = ""
            if getattr(self.conn, "server_type", "") in ("shoutcast", "shoutcast2"):
                sport = str(getattr(self.conn, "source_port", "") or "")
            port = sport or str(cfg.get("port", "") or "")
            return f"Sunucu: {host}:{port}"
        except Exception:
            return "Sunucu: -"