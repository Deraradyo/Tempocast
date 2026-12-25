"""Sol menudeki TEMALAR dugmesinin actigi renk secim penceresi."""

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QLinearGradient, QPainter
from PyQt5.QtWidgets import (
    QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QVBoxLayout, QWidget)

from ui.dj_theme import (
    THEMES, TEMA_SECENEKLERI, aktif_tema, load_theme, palette, metin_rengi,
    _3D_TEMA)


class _Onizleme(QWidget):
    """Tema kartinin ustundeki renk onizlemesi."""

    def __init__(self, ad, parent=None):
        super().__init__(parent)
        self._ad = ad
        self._t = THEMES[ad]
        self.setMinimumHeight(58)

    def paintEvent(self, _ev):
        t = self._t
        u3d = self._ad == _3D_TEMA
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        g = QLinearGradient(0, 0, w, h)
        if u3d:
            g.setColorAt(0.0, QColor(t["accent2"]))
            g.setColorAt(0.12, QColor(t["border"]))
            g.setColorAt(0.55, QColor(t["bg_b"]))
            g.setColorAt(1.0, QColor(t["list_bg"]))
        else:
            g.setColorAt(0.0, QColor(t["bg_a"]))
            g.setColorAt(1.0, QColor(t["bg_b"]))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(0, 0, w, h, 10, 10)

        cg = QLinearGradient(0, 9, 0, h - 9)
        if u3d:
            cg.setColorAt(0.0, QColor(t["accent2"]))
            cg.setColorAt(0.12, QColor(t["card"]))
            cg.setColorAt(1.0, QColor(t["card2"]))
        else:
            cg.setColorAt(0.0, QColor(t["card"]))
            cg.setColorAt(1.0, QColor(t["card"]))
        p.setBrush(cg)
        p.drawRoundedRect(10, 9, w - 20, h - 18, 8, 8)
        if u3d:
            p.setPen(QColor(t["accent2"]))
            p.drawRoundedRect(10, 9, w - 20, h - 18, 8, 8)
            p.setPen(Qt.NoPen)
            p.setFont(QFont("Segoe UI Symbol", 12, 900))
            p.setPen(QColor(t["card2"]))
            p.drawText(18, 17, 34, h - 34, Qt.AlignCenter, "\u265b")

        bg = QLinearGradient(0, 17, 0, h - 17)
        bg.setColorAt(0.0, QColor(t["accent2"] if u3d else t["accent"]))
        bg.setColorAt(1.0, QColor(t["list_sel"] if u3d else t["accent"]))
        p.setBrush(bg)
        p.drawRoundedRect(18, 17, 34, h - 34, 5, 5)

        p.setBrush(QColor(t["sub"]))
        p.drawRoundedRect(60, 18, max(10, w - 138), 7, 3, 3)
        p.setBrush(QColor(t["muted"]))
        p.drawRoundedRect(60, 31, max(10, w - 170), 6, 3, 3)

        for i, rol in enumerate(("accent2", "green", "danger")):
            p.setBrush(QColor(t[rol]))
            p.drawEllipse(w - 56 + i * 14, h // 2 - 5, 10, 10)
        p.end()


class TemaKarti(QFrame):
    """Tek bir tema secenegi; secilince ince vurgu cercevesi alir."""

    tiklandi = pyqtSignal(str)

    def __init__(self, ad, parent=None):
        super().__init__(parent)
        self.ad = ad
        self._t = THEMES[ad]
        self._secili = False
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumSize(270, 132)
        self.setMaximumHeight(150)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 9, 10, 9)
        lay.setSpacing(7)
        lay.addWidget(_Onizleme(ad, self), 1)

        alt = QHBoxLayout()
        alt.setSpacing(6)
        ad_lbl = QLabel(ad)
        ad_lbl.setStyleSheet(
            "background:transparent;font-size:14px;font-weight:800;"
            "color:%s;" % self._t["text"])
        alt.addWidget(ad_lbl)
        alt.addStretch(1)
        self._nokta = QLabel("\u25cf")
        self._nokta.setStyleSheet(
            "background:transparent;font-size:14px;font-weight:bold;"
            "color:%s;" % self._t["accent"])
        alt.addWidget(self._nokta)
        lay.addLayout(alt)

        self.set_secili(False)

    def set_secili(self, secili):
        self._secili = bool(secili)
        t = self._t
        if self._secili:
            kenar = t["accent"]
            self._nokta.setText("\u25c9")
        else:
            kenar = t["border"]
            self._nokta.setText("\u25cf")
        self.setStyleSheet(
            "QFrame { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 %s, stop:1 %s);"
            " border:2px solid %s; border-radius:14px; }"
            % (t["card"], t["card2"], kenar))

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.tiklandi.emit(self.ad)
            ev.accept()
            return
        super().mousePressEvent(ev)


class TemaPenceresi(QDialog):
    """4 renkli tema secenegi ve Uygula dugmesi."""

    def __init__(self, parent=None, uygula=None):
        super().__init__(parent)
        self._uygula_cb = uygula
        self._secili = None
        self._kartlar = {}
        t = palette()

        self.setWindowTitle("Temalar")
        self.setWindowFlags(Qt.Dialog | Qt.WindowCloseButtonHint)
        self.setModal(False)
        self.setProperty("tema_haric", True)
        self.setMinimumWidth(624)
        self.setStyleSheet(
            "QDialog { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 %s, stop:1 %s); }"
            " QLabel { background:transparent; }"
            % (t["bg_a"], t["bg_b"]))

        ana = QVBoxLayout(self)
        ana.setContentsMargins(22, 18, 22, 18)
        ana.setSpacing(12)

        baslik = QLabel("TEMALAR")
        baslik.setStyleSheet(
            "color:%s;font-size:23px;font-weight:900;"
            "letter-spacing:1px;background:transparent;" % t["text"])
        ana.addWidget(baslik)
        alt = QLabel("Aray\u00fcz rengini se\u00e7in, Uygula ile an\u0131nda "
                     "de\u011fi\u015ftirin. Renkler mevcut tasar\u0131mla uyumludur.")
        alt.setWordWrap(True)
        alt.setStyleSheet(
            "color:%s;font-size:13px;background:transparent;" % t["sub"])
        ana.addWidget(alt)

        izgara = QGridLayout()
        izgara.setSpacing(10)
        for i, ad in enumerate(TEMA_SECENEKLERI):
            kart = TemaKarti(ad, self)
            kart.tiklandi.connect(self._sec)
            izgara.addWidget(kart, i // 2, i % 2)
            self._kartlar[ad] = kart
        ana.addLayout(izgara)
        ana.addStretch(1)

        dugmeler = QHBoxLayout()
        dugmeler.addStretch(1)
        kapat = QPushButton("Kapat")
        kapat.setCursor(Qt.PointingHandCursor)
        kapat.setMinimumSize(110, 38)
        kapat.setStyleSheet(
            "QPushButton { background:%s; color:%s; border:1px solid %s;"
            " border-radius:9px; font-size:14px; font-weight:bold; }"
            "QPushButton:hover { border:1px solid %s; color:%s; }"
            % (t["card2"], t["text"], t["border"], t["accent"], t["sub"]))
        kapat.clicked.connect(self.close)
        dugmeler.addWidget(kapat)

        self.uygula_btn = QPushButton("\u2714  Uygula")
        self.uygula_btn.setCursor(Qt.PointingHandCursor)
        self.uygula_btn.setMinimumSize(130, 38)
        self.uygula_btn.setStyleSheet(
            "QPushButton { background:%s; color:%s; border:none;"
            " border-radius:9px; font-size:14px; font-weight:bold; }"
            "QPushButton:hover { background:%s; color:%s; }"
            "QPushButton:disabled { background:%s; color:%s; }"
            % (t["accent"],
               metin_rengi(t["accent"], t["card2"], t["text"]),
               t["accent2"],
               metin_rengi(t["accent2"], t["card2"], t["text"]),
               t["card2"], t["muted"]))
        self.uygula_btn.clicked.connect(self._uygula)
        dugmeler.addWidget(self.uygula_btn)
        ana.addLayout(dugmeler)

        mevcut = aktif_tema()
        if mevcut not in self._kartlar:
            mevcut = load_theme()
        if mevcut in self._kartlar:
            self._sec(mevcut)

    def _sec(self, ad):
        self._secili = ad
        for isim, kart in self._kartlar.items():
            kart.set_secili(isim == ad)
        self.uygula_btn.setEnabled(bool(ad))

    def _uygula(self):
        if not self._secili:
            return
        ad = self._secili
        try:
            if self._uygula_cb is not None:
                self._uygula_cb(ad)
        finally:
            self.close()

    def showEvent(self, ev):
        super().showEvent(ev)
        ebeveyn = self.parentWidget()
        if ebeveyn is not None:
            try:
                merkez = ebeveyn.window().frameGeometry().center()
                self.move(merkez.x() - self.width() // 2,
                          merkez.y() - self.height() // 2)
            except Exception:
                pass
