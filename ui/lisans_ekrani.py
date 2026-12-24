
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer, QRectF
from PyQt5.QtGui import (QFont, QPixmap, QColor, QPainter, QBrush,
                         QLinearGradient, QPen)
from PyQt5.QtWidgets import (
    QWidget, QLabel, QLineEdit, QPushButton, QVBoxLayout, QHBoxLayout,
    QApplication, QProgressBar,
)

from core import lisans

try:
    from ui.dj_theme import palette
except Exception:  # pragma: no cover - arayuz olmadan calisma
    def palette():
        return {
            "bg_a": "#120C02", "bg_b": "#2A1D05", "card": "#211703",
            "card2": "#171002", "border": "#A97B15", "text": "#FFF4D6",
            "sub": "#F3D27A", "muted": "#D3AE55", "accent": "#D4AF37",
            "accent2": "#FFD86B", "green": "#5BD6A0", "danger": "#E8892B",
            "yellow": "#FFE07A", "list_bg": "#0D0901",
            "list_sel": "#8A6512", "list_hover": "#4A3507",
        }


_ROL_ESLEME = {
    "#D4AF37": "accent",
    "#B8860B": "muted",
    "#5BD6A0": "green",
    "#E8892B": "danger",
    "#F3D27A": "sub",
    "#FFF4D6": "text",
}


def _rol_rengi(renk):
    """Eski altin tonlarini aktif tema rolune cevirir."""
    t = palette()
    rol = _ROL_ESLEME.get(str(renk or "").upper())
    return t[rol] if rol else (renk or t["sub"])


class _AktivasyonThread(QThread):
    sonuc = pyqtSignal(object)

    def __init__(self, anahtar, parent=None):
        super().__init__(parent)
        self._anahtar = anahtar

    def run(self):
        try:
            k = lisans.aktiflestir(self._anahtar)
            self.sonuc.emit(("ok", k))
        except lisans.LisansHatasi as e:
            self.sonuc.emit(("hata", str(e)))
        except Exception as e:
            self.sonuc.emit(("hata", "Beklenmedik hata: %s" % (e or e.__class__.__name__)))


class LisansEkrani(QWidget):

    onaylandi = pyqtSignal(dict)

    def __init__(self, parent=None, mesaj=None):
        super().__init__(parent)
        self._tamEbat = (900, 640)
        try:
            from core.ekran_yardimi import boyut_ayarla
            self._tamEbat = boyut_ayarla(self._tamEbat)
        except Exception:
            pass
        self._durum_renk = palette()["accent"]
        self._surukle = False
        self._surukle_nokta = None
        self._giris_mesaj = mesaj
        self._kapatta_uygulama_kapanir = True

        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(*self._tamEbat)
        self._ortala()

        self._logo_pm = QPixmap()

        self._kur_arayuz()

    def _ortala(self):
        ekran = QApplication.primaryScreen().availableGeometry()
        self.move(ekran.center().x() - self._tamEbat[0] // 2,
                  ekran.center().y() - self._tamEbat[1] // 2)

    def mousePressEvent(self, olay):
        if olay.button() == Qt.LeftButton:
            self._surukle = True
            self._surukle_nokta = olay.globalPos() - self.frameGeometry().topLeft()
        super().mousePressEvent(olay)

    def mouseMoveEvent(self, olay):
        if self._surukle and self._surukle_nokta is not None:
            self.move(olay.globalPos() - self._surukle_nokta)
        super().mouseMoveEvent(olay)

    def mouseReleaseEvent(self, olay):
        self._surukle = False
        self._surukle_nokta = None
        super().mouseReleaseEvent(olay)

    def _kur_arayuz(self):
        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        kok.setSpacing(0)

        govde = QHBoxLayout()
        govde.setContentsMargins(36, 32, 36, 28)
        govde.setSpacing(0)

        sol = QWidget()
        sol.setFixedWidth(298)
        s = QVBoxLayout(sol)
        s.setContentsMargins(16, 14, 24, 14)
        s.setSpacing(0)

        ust = QHBoxLayout()
        rozet = QLabel("T")
        rozet.setAlignment(Qt.AlignCenter)
        rozet.setFixedSize(54, 54)
        rozet.setStyleSheet(
            "background: qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            " stop:0 #D4AF37, stop:1 #B8860B);"
            " color:#FFF4D6; font-size:26px; font-weight:900; border-radius:15px;")
        ust.addWidget(rozet)
        ust.addSpacing(12)
        marka_lbl = QLabel("TEMPOCAST")
        marka_lbl.setStyleSheet(
            "color:#FFF4D6; font-size:19px; font-weight:800;"
            " letter-spacing:3px;")
        ust.addWidget(marka_lbl)
        ust.addStretch(1)
        s.addLayout(ust)

        s.addSpacing(36)
        baslik2 = QLabel("PROFESYONEL\nRADYO YAYIN SISTEMI")
        baslik2.setStyleSheet(
            "color:#FFF4D6; font-size:16px; font-weight:700;"
            " letter-spacing:1px; line-height:1.4;")
        s.addWidget(baslik2)
        s.addSpacing(8)
        slogan = QLabel(
            "Canli DJ, istek kosesi, otomatik muzik ve yapay zeka "
            "destekli tam donanimli yayin otomasyonu.")
        slogan.setWordWrap(True)
        slogan.setStyleSheet(
            "color:#D4AF37; font-size:13px; line-height:1.6;")
        s.addWidget(slogan)
        s.addStretch(1)

        sunro = QHBoxLayout()
        self._sunucu_lbl = QLabel("GitHub k55.txt ile dogrulama")
        self._sunucu_lbl.setWordWrap(True)
        self._sunucu_lbl.setStyleSheet(
            "color:#D4AF37; font-size:13px; font-weight:600;")
        sunro.addWidget(self._sunucu_lbl)
        sunro.addStretch(1)
        s.addLayout(sunro)

        govde.addWidget(sol, 0)

        sag = QVBoxLayout()
        sag.setContentsMargins(40, 6, 12, 6)
        sag.setSpacing(0)

        baslik = QLabel("LISANS DOGRULAMA")
        baslik.setStyleSheet(
            "color:#FFF4D6; font-size:22px; font-weight:800;"
            " letter-spacing:1px;")
        sag.addWidget(baslik)
        sag.addSpacing(8)
        altb = QLabel("Lisans anahtarinizi girin; yazilim GitHub'daki\n"
                      "k55.txt listesi ile tam eslesme yapar.")
        altb.setStyleSheet("color:#B8860B; font-size:13px; line-height:1.5;")
        sag.addWidget(altb)

        sag.addSpacing(26)
        self._anahtar = self._altici(
            "LISANS ANAHTARI", "65HG-THJ9-MD65-89TH", mono=True)
        sag.addWidget(self._anahtar[0])
        sag.addSpacing(6)
        sag.addWidget(self._anahtar[1])

        sag.addSpacing(18)
        self._durum_lbl = QLabel(" ")
        self._durum_lbl.setWordWrap(True)
        self._durum_lbl.setStyleSheet(
            "color:#D4AF37; font-size:13px; line-height:1.4;")
        sag.addWidget(self._durum_lbl)
        self._durum_lbl.setMinimumHeight(42)

        sag.addSpacing(8)
        self._aktif_btn = QPushButton("DOGRULA VE BASLAT")
        self._aktif_btn.setCursor(Qt.PointingHandCursor)
        self._aktif_btn.setStyleSheet(
            "QPushButton { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #D4AF37, stop:1 #4A3507); color:#FFF4D6; border:none;"
            " border-radius:13px; padding:16px; font-size:15px;"
            " font-weight:800; letter-spacing:1px; }"
            "QPushButton:hover { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #D4AF37, stop:1 #B8860B); }"
            "QPushButton:pressed { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #D4AF37, stop:1 #4A3507); }"
            "QPushButton:disabled { background:#211703; color:#B8860B; }")
        self._aktif_btn.clicked.connect(self._aktiflestir_basla)
        sag.addWidget(self._aktif_btn)

        sag.addSpacing(12)
        self._bar = QProgressBar()
        self._bar.setFixedHeight(6)
        self._bar.setTextVisible(False)
        self._bar.setStyleSheet(
            "QProgressBar { border:none; background:#211703; border-radius:3px; }"
            "QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #D4AF37, stop:1 #B8860B); border-radius:3px; }")
        self._bar.setRange(0, 0)
        self._bar.hide()
        sag.addWidget(self._bar)
        sag.addStretch(1)

        govde.addLayout(sag, 1)
        govde.addStretch(0)
        kok.addLayout(govde, 1)

        alt = QHBoxLayout()
        alt.setContentsMargins(40, 6, 36, 16)
        tel = QLabel("\u00a9 2026 WWW.TEMPOCAST.NET")
        tel.setStyleSheet("color:#4A3507; font-size:13px; letter-spacing:1px;")
        alt.addWidget(tel)
        alt.addStretch(1)
        kapat = QPushButton("KAPAT")
        kapat.setCursor(Qt.PointingHandCursor)
        kapat.setStyleSheet(
            "QPushButton { color:#E8892B; font-size:13px; font-weight:700;"
            " border:1px solid #E8892B; border-radius:10px;"
            " padding:7px 16px; background:rgba(255, 123, 114, .18); }"
            "QPushButton:hover { background:#E8892B; }")
        kapat.clicked.connect(self._kapat_tikla)
        alt.addWidget(kapat)
        kok.addLayout(alt)

        k = lisans.kayitli()
        if k:
            self._anahtar[1].setText(k.get("lisans_no", ""))
        if self._giris_mesaj:
            self._durum(self._giris_mesaj, "#E8892B")

    def _altici(self, etiket, ph, mono=False):
        lbl = QLabel(etiket)
        lbl.setStyleSheet(
            "color:#D4AF37; font-size:13px; font-weight:700;"
            " letter-spacing:2px;")
        alan = QLineEdit()
        alan.setPlaceholderText(ph)
        alan.setFixedHeight(52)
        alan.setStyleSheet(
            "QLineEdit { background:#0D0901; border:1px solid #4A3507;"
            " border-radius:12px; color:#FFF4D6; font-size:15px;"
            " padding:0px 16px; }"
            "QLineEdit:focus { border-color:#D4AF37; }")
        if mono:
            alan.setFont(QFont("Consolas", 14))
            alan.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        return (lbl, alan)

    def _durum(self, metin, renk=None):
        self._durum_renk = _rol_rengi(renk or self._durum_renk)
        self._durum_lbl.setStyleSheet(
            "color:%s;font-size:13px;line-height:1.4;" % self._durum_renk)
        self._durum_lbl.setText(metin)

    def _aktiflestir_basla(self):
        anahtar = self._anahtar[1].text().strip()

        if not anahtar:
            self._durum("Lisans anahtarini girin.", "#E8892B")
            return
        self._aktif_btn.setDisabled(True)
        self._bar.show()
        self._durum("GitHub k55.txt uzerinden dogrulaniyor...", "#F3D27A")
        self._t = _AktivasyonThread(anahtar, self)
        self._t.sonuc.connect(self._aktivasyon_dondu)
        self._t.start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._akma)
        self._timer.start(90)

    def _akma(self):
        val = self._bar.value() or 0
        self._bar.setValue((val + 8) % 200)

    def _aktivasyon_dondu(self, sonuc):
        try:
            self._timer.stop()
        except Exception:
            pass
        self._bar.hide()
        self._aktif_btn.setDisabled(False)
        tur, bilgi = sonuc
        if tur == "ok":
            self._durum("Lisans gecerli (k55.txt ile eslesdi).")
            QTimer.singleShot(600, self._onayli_goster)
        else:
            self._durum(bilgi, "#E8892B")

    def _kapat_tikla(self):
        if self._kapatta_uygulama_kapanir:
            QApplication.instance().quit()
        else:
            self.hide()

    def _onayli_goster(self):
        self.hide()
        self.onaylandi.emit(lisans.kayitli())

    def paintEvent(self, _):
        t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()

        gr = QLinearGradient(0, 0, w, h)
        gr.setColorAt(0.0, QColor(t["list_bg"]))
        gr.setColorAt(0.6, QColor(t["card"]))
        gr.setColorAt(1.0, QColor(t["card"]))
        p.setBrush(QBrush(gr))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 26, 26)

        ana = QColor(t["accent"])
        ara = QColor(t["list_sel"])
        tep = QLinearGradient(140, 0, w - 140, 0)
        tep.setColorAt(0.0, QColor(ana.red(), ana.green(), ana.blue(), 0))
        tep.setColorAt(0.5, QColor(ana.red(), ana.green(), ana.blue(), 210))
        tep.setColorAt(1.0, QColor(ara.red(), ara.green(), ara.blue(), 0))
        p.setBrush(QBrush(tep))
        p.drawRoundedRect(QRectF(18, 12, w - 36, 3), 2, 2)

        sol = QColor(t["list_bg"])
        sol.setAlpha(235)
        p.setBrush(sol)
        p.drawRoundedRect(QRectF(1, 1, 297, h - 2), 26, 26)
        p.setPen(QPen(QColor(ana.red(), ana.green(), ana.blue(), 70), 1))
        p.drawLine(298, 18, 298, h - 18)

        self._ciz_ekolayzer(p)

        p.setBrush(QColor(ara.red(), ara.green(), ara.blue(), 24))
        p.drawEllipse(w - 150, -70, 220, 220)

        p.setPen(QPen(QColor(ana.red(), ana.green(), ana.blue(), 90), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(self.rect().adjusted(1, 1, -2, -2), 26, 26)

    def _ciz_ekolayzer(self, p):
        t = palette()
        taban = self.height() - 74
        yuk = [46, 72, 34, 58, 82, 40, 66, 50, 76, 36, 62, 44]
        ana = QColor(t["accent"])
        ara = QColor(t["list_sel"])
        x = 46
        for i, v in enumerate(yuk):
            r = QRectF(x, taban - v + 10, 9, v)
            renk = ara if i % 2 else ana
            g = QLinearGradient(0, taban, 0, taban - v)
            g.setColorAt(0.0, QColor(renk.red(), renk.green(), renk.blue(), 40))
            g.setColorAt(1.0, QColor(renk.red(), renk.green(), renk.blue(), 190))
            p.setBrush(QBrush(g))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, 3, 3)
            x += 20
        p.setPen(QPen(QColor(ana.red(), ana.green(), ana.blue(), 50), 1))
        p.drawLine(46, taban + 6, 250, taban + 6)