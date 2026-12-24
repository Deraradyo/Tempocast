
import importlib
import importlib.util
import subprocess
import sys

from PyQt5.QtCore import Qt, QThread, pyqtSignal, QTimer, QLineF, QPointF
from PyQt5.QtGui import (
    QPixmap, QColor, QPainter, QBrush, QLinearGradient, QPen,
    QPainterPath, QRadialGradient,
)
from PyQt5.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame, QApplication,
    QSizePolicy,
)

from core.app_paths import resource_path, SURUM_ADI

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

PAKETLER = [
    ("PyQt5", "PyQt5"),
    ("miniaudio", "miniaudio"),
    ("lameenc", "lameenc"),
    ("pyaudio", "PyAudio"),
    ("irc", "irc"),
    ("yt_dlp", "yt-dlp"),
    ("requests", "requests"),
]

_BITIS_BEKLE_MS = 4200


def eksik_paketler():
    # Paketleri gercekten import etmek (irc, yt-dlp, pyaudio...) acilista
    # saniyeler aliyordu. find_spec yalnizca kurulu olup olmadigina bakar.
    eksik = []
    for imp, pip in PAKETLER:
        try:
            if importlib.util.find_spec(imp) is not None:
                continue
        except (ImportError, AttributeError, ValueError):
            pass
        eksik.append((imp, pip))
    return eksik


class _AkisBar(QWidget):

    _FRAME_MS = 28

    def __init__(self, parent=None, genislik=720, yukseklik=24):
        super().__init__(parent)
        self._v = 0
        self._parlama = 0.0
        self.setFixedSize(genislik, yukseklik)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tik)
        self._timer.start(self._FRAME_MS)

    def setValue(self, v):
        self._v = max(0, min(100, int(v)))
        self.update()

    def value(self):
        return self._v

    def _tik(self):
        self._parlama = (self._parlama + 0.03) % 1.0
        if self._v < 100:
            self.update()

    def paintEvent(self, _):
        t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        r = h / 2.0
        zemin = QPainterPath()
        zemin.addRoundedRect(0.5, 0.5, w - 1, h - 1, r, r)
        p.setPen(QPen(QColor(t["sub"]), 1))
        zemin_renk = QColor(t["list_bg"])
        zemin_renk.setAlpha(190)
        p.setBrush(QBrush(zemin_renk))
        p.drawPath(zemin)
        parlak = QColor(t["text"])
        dol = int(w * self._v / 100.0)
        if dol > 2:
            clip = QPainterPath()
            clip.addRoundedRect(1, 1, dol - 1, h - 2, r, r)
            p.save()
            p.setClipPath(clip)
            grad = QLinearGradient(0, 0, dol, 0)
            grad.setColorAt(0.0, QColor(t["accent"]))
            grad.setColorAt(0.5, QColor(t["accent2"]))
            grad.setColorAt(1.0, QColor(t["list_sel"]))
            p.fillRect(1, 1, dol, h - 2, QBrush(grad))
            parlak = QColor(t["text"])
            p.setPen(QPen(QColor(parlak.red(), parlak.green(), parlak.blue(), 80), 1))
            p.drawLine(1, 1, dol, 1)
            suz = 110.0
            x0 = dol - suz + (self._parlama * (dol + suz)) - suz
            ig = QLinearGradient(x0, 0, x0 + suz, 0)
            ig.setColorAt(0.0, QColor(parlak.red(), parlak.green(), parlak.blue(), 0))
            ig.setColorAt(0.5, QColor(parlak.red(), parlak.green(), parlak.blue(), 70))
            ig.setColorAt(1.0, QColor(parlak.red(), parlak.green(), parlak.blue(), 0))
            p.setBrush(QBrush(ig))
            p.setPen(Qt.NoPen)
            p.drawRect(int(x0), 1, int(suz) + 1, h - 2)
            p.restore()
        if dol >= 2:
            ucg = QLinearGradient(dol - 30, 0, dol, 0)
            ucg.setColorAt(0.0, QColor(parlak.red(), parlak.green(), parlak.blue(), 0))
            ucg.setColorAt(1.0, QColor(parlak.red(), parlak.green(), parlak.blue(), 110))
            p.setPen(Qt.NoPen)
            p.setBrush(QBrush(ucg))
            p.drawRect(dol - 30, 1, 30, h - 2)
        p.end()


class _OnayWidget(QWidget):

    _FRAME_MS = 26

    def __init__(self, basarili, parent=None, boyut=140):
        super().__init__(parent)
        self._basarili = basarili
        self._t = 0.0
        self.setFixedSize(boyut, boyut)
        self._kalin = max(6, int(boyut * 0.075))
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tik)
        self._timer.start(self._FRAME_MS)

    def _tik(self):
        if self._t < 1.0:
            self._t = min(1.0, self._t + 0.045)
            self.update()

    def paintEvent(self, _):
        t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = self.width() / 2.0
        R = self.width() / 2.0 - self._kalin
        daire = 0.3 + 0.7 * self._t
        ref = QColor(t["green"] if self._basarili else t["danger"])
        dal = QRadialGradient(c, c, R)
        dal.setColorAt(0.0, ref.lighter(135))
        dal.setColorAt(1.0, ref)
        p.setPen(QPen(ref.darker(120), self._kalin))
        p.setBrush(QBrush(dal))
        p.drawEllipse(QPointF(c, c), R * daire, R * daire)
        k = self._t
        p.setPen(QPen(QColor(t["card2"]), self._kalin + 1, Qt.SolidLine,
                      Qt.RoundCap, Qt.RoundJoin))
        if self._basarili and k > 0.45:
            e = min(1.0, (k - 0.45) / 0.55)
            p.drawLine(QLineF(c - R * 0.45, c, c - R * 0.12, c + R * 0.42))
            p.drawLine(QLineF(c - R * 0.12, c + R * 0.42,
                              c + R * 0.38 + R * 0.3 * e,
                              c - R * 0.35 * e))
        elif not self._basarili and k > 0.5:
            e = min(1.0, (k - 0.5) / 0.5)
            a = R * 0.32 * e
            p.drawLine(QLineF(c - a, c - a, c + a, c + a))
            p.drawLine(QLineF(c - a, c + a, c + a, c - a))
        p.end()


class _KurulumThread(QThread):

    durum = pyqtSignal(object)
    sonuc = pyqtSignal(object)

    def __init__(self, eksikler, parent=None):
        super().__init__(parent)
        self._eksikler = list(eksikler or [])

    def run(self):
        eksikler = self._eksikler
        if not eksikler:
            eksikler = eksik_paketler()
        if not eksikler:
            self.sonuc.emit((True, []))
            return
        toplam = len(eksikler)
        kalan = []
        for i, (imp, pip_paket) in enumerate(eksikler):
            bas = int(i / toplam * 100)
            bit = int((i + 1) / toplam * 100)
            adim = max(1, (bit - bas) // 3)
            self.durum.emit((pip_paket, "kuruluyor", bas))
            ilerle = bas
            try:
                prc = subprocess.Popen(
                    [sys.executable, "-m", "pip", "install",
                     "--disable-pip-version-check", pip_paket],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    universal_newlines=True, encoding="utf-8",
                    errors="replace")
                for satir in iter(prc.stdout.readline, ""):
                    s = satir.strip().lower()
                    if not s:
                        continue
                    if s.startswith("collecting") or "downloading" in s:
                        ilerle = max(ilerle, bas + adim)
                    elif ("installing collected" in s or
                            "building wheel" in s or
                            "running setup" in s):
                        ilerle = max(ilerle, bas + adim * 2)
                    elif "successfully installed" in s:
                        ilerle = bit
                    self.durum.emit((pip_paket, "ilerliyor",
                                     min(ilerle, bit)))
                prc.wait()
            except Exception:
                pass
            try:
                importlib.import_module(imp)
                self.durum.emit((pip_paket, "tamam", bit))
            except ImportError:
                kalan.append(pip_paket)
                self.durum.emit((pip_paket, "hatali", bit))
        self.sonuc.emit((not kalan, kalan))


class KurulumKontrolEkrani(QWidget):

    bitti = pyqtSignal(object)

    def __init__(self, eksikler, parent=None):
        super().__init__(parent)
        self._eksikler = list(eksikler or [])
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        try:
            from core.ekran_yardimi import boyut_ayarla
            self._tamEbat = boyut_ayarla((1180, 700))
        except Exception:
            self._tamEbat = (1180, 700)
        self.setFixedSize(*self._tamEbat)
        self._ortala()

        kok = QVBoxLayout(self)
        kok.setContentsMargins(22, 20, 22, 22)
        kok.setSpacing(14)

        # --- Gold başlık bandı ---
        baslik = QFrame(self)
        baslik.setObjectName("kurHeader")
        baslik.setStyleSheet(
            "QFrame#kurHeader { background:qlineargradient(x1:0,y1:0,"
            "x2:1,y2:0, stop:0 #D4AF37, stop:1 #B8860B);"
            " border:1px solid #FFD86B; border-radius:14px; }")
        baslik.setFixedHeight(84)
        bl = QVBoxLayout(baslik)
        bl.setContentsMargins(26, 8, 26, 8)
        bl.setSpacing(2)
        sb = QLabel(SURUM_ADI.upper())
        sb.setStyleSheet(
            "color:#1A1204;font-size:25px;font-weight:900;letter-spacing:2px;"
            "background:transparent;")
        sb.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        bl.addWidget(sb)
        alt = QLabel("GÜNLÜK PAKET KONTROLÜ  •  GOLD EDITION")
        alt.setStyleSheet(
            "color:#3A2A08;font-size:13px;font-weight:800;letter-spacing:3px;"
            "background:transparent;")
        alt.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        bl.addWidget(alt)
        kok.addWidget(baslik)

        # --- İlerleme kartı ---
        self._icerik = QFrame(self)
        self._icerik.setObjectName("kurCard")
        self._icerik.setStyleSheet(
            "QFrame#kurCard { background:qlineargradient(x1:0,y1:0,"
            "x2:0,y2:1, stop:0 #2A1D05, stop:1 #120C02);"
            " border:1px solid #A97B15; border-radius:16px; }")
        self._icerik.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        ic = QHBoxLayout(self._icerik)
        ic.setContentsMargins(34, 26, 34, 26)
        ic.setSpacing(34)

        sol = QVBoxLayout()
        sol.setSpacing(12)
        self._pct_lbl = QLabel("0%")
        self._pct_lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._pct_lbl.setStyleSheet(
            "color:#FFD86B;font-size:78px;font-weight:900;"
            "background:transparent;letter-spacing:2px;")
        sol.addWidget(self._pct_lbl)
        self._bar = _AkisBar(genislik=680, yukseklik=26)
        sol.addWidget(self._bar, 0, Qt.AlignLeft)
        self._paket_lbl = QLabel("Hazırlanıyor...")
        self._paket_lbl.setStyleSheet(
            "color:#F3D27A;font-size:17px;font-weight:700;"
            "background:transparent;")
        sol.addWidget(self._paket_lbl)
        self._durum_lbl = QLabel(
            "KURULUM YAPILIYOR... LÜTFEN BEKLEYİNİZ")
        self._durum_lbl.setStyleSheet(
            "color:#D3AE55;font-size:15px;font-weight:800;letter-spacing:2px;"
            "background:transparent;")
        sol.addWidget(self._durum_lbl)
        sol.addStretch(1)
        ic.addLayout(sol, 1)

        ayrac = QFrame()
        ayrac.setFixedWidth(1)
        ayrac.setStyleSheet("background:#A97B15;border:none;")
        ic.addWidget(ayrac)

        sag = QVBoxLayout()
        sag.setSpacing(10)
        pk_baslik = QLabel("PAKETLER")
        pk_baslik.setStyleSheet(
            "color:#A97B15;font-size:13px;font-weight:900;letter-spacing:3px;"
            "background:transparent;")
        sag.addWidget(pk_baslik)
        self._paket_liste = QLabel("")
        self._paket_liste.setStyleSheet(
            "color:#FFF4D6;font-size:15px;font-weight:600;"
            "background:transparent;line-height:150%;")
        self._paket_liste.setAlignment(Qt.AlignTop)
        sag.addWidget(self._paket_liste, 1)
        ic.addLayout(sag, 0)
        self._paket_durumlari = {}
        self._listeyi_yenile()
        kok.addWidget(self._icerik, 1)

        # --- Bitişte büyüyen sonuç paneli (başlangıçta gizli) ---
        self._sonuc = QFrame(self)
        self._sonuc.setObjectName("kurSonuc")
        self._sonuc.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._sonuc.setMinimumHeight(300)
        sl = QVBoxLayout(self._sonuc)
        sl.setContentsMargins(30, 22, 30, 22)
        sl.setSpacing(10)
        self._sonuc_ust = QHBoxLayout()
        self._sonuc_ust.setSpacing(26)
        self._kontrol = None
        self._sonuc_ust.addStretch(1)
        sag_sonuc = QVBoxLayout()
        sag_sonuc.setSpacing(8)
        self._sonuc_baslik = QLabel("KURULUM TAMAMLANDI")
        self._sonuc_baslik.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._sonuc_baslik.setStyleSheet(
            "color:#FFD86B;font-size:38px;font-weight:900;letter-spacing:2px;"
            "background:transparent;")
        sag_sonuc.addWidget(self._sonuc_baslik)
        self._sonuc_detay = QLabel("")
        self._sonuc_detay.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._sonuc_detay.setStyleSheet(
            "color:#F3D27A;font-size:18px;font-weight:700;"
            "background:transparent;")
        sag_sonuc.addWidget(self._sonuc_detay)
        self._sonuc_paketler = QLabel("")
        self._sonuc_paketler.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self._sonuc_paketler.setStyleSheet(
            "color:#FFF4D6;font-size:15px;font-weight:600;"
            "background:transparent;line-height:160%;")
        sag_sonuc.addWidget(self._sonuc_paketler, 1)
        self._sonuc_ust.addLayout(sag_sonuc, 1)
        sl.addLayout(self._sonuc_ust, 1)
        self._sonuc.hide()
        kok.addWidget(self._sonuc, 0)

        self._t = None
        self._baslat()

    def _ortala(self):
        ekran = QApplication.primaryScreen().availableGeometry()
        self.move(ekran.center().x() - self.width() // 2,
                  ekran.center().y() - self.height() // 2)

    def paintEvent(self, _):
        t = palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        gr = QLinearGradient(0, 0, 0, h)
        gr.setColorAt(0.0, QColor(t["bg_b"]))
        gr.setColorAt(1.0, QColor(t["list_bg"]))
        p.setBrush(QBrush(gr))
        p.setPen(Qt.NoPen)
        p.drawRect(0, 0, w, h)
        p.end()
        super().paintEvent(_)

    def _listeyi_yenile(self):
        t = palette()
        satirlar = []
        for imp, pip in PAKETLER:
            durum = self._paket_durumlari.get(pip, "bekliyor")
            if durum == "tamam":
                isaret, renk = "&#10003;", t["green"]
            elif durum == "hatali":
                isaret, renk = "&#10007;", t["danger"]
            elif durum in ("kuruluyor", "ilerliyor"):
                isaret, renk = "&#9679;", t["accent2"]
            else:
                isaret, renk = "&#9675;", t["muted"]
            satirlar.append(
                "<span style='color:%s;font-size:17px;'>%s</span> "
                "<span style='color:%s;'>%s</span>"
                % (renk, isaret, t["text"], pip))
        self._paket_liste.setText("<br>".join(satirlar))

    def _baslat(self):
        self._t = _KurulumThread(self._eksikler, self)
        self._t.durum.connect(self._guncelle)
        self._t.sonuc.connect(self._bitti)
        self._t.start()

    def _guncelle(self, veri):
        paket, durum, yuzde = veri
        self._bar.setValue(yuzde)
        self._pct_lbl.setText("%d%%" % yuzde)
        self._paket_durumlari[paket] = durum
        self._listeyi_yenile()
        if durum == "kuruluyor":
            self._paket_lbl.setText("Hazırlanıyor: %s" % paket)
        elif durum == "ilerliyor":
            self._paket_lbl.setText("Kuruluyor: %s" % paket)
        elif durum == "tamam":
            self._paket_lbl.setText("Doğrulandı: %s" % paket)
        else:
            self._paket_lbl.setText("Kurulamadı: %s" % paket)
        QApplication.processEvents()

    def _bitti(self, veri):
        basarili, kalan = veri
        self._bar.setValue(100)
        self._pct_lbl.setText("100%")
        for imp, pip in PAKETLER:
            if pip not in self._paket_durumlari:
                self._paket_durumlari[pip] = "tamam" if basarili else "hatali"
        self._listeyi_yenile()

        # İlerleme kartı yerini büyük sonuç paneline bırakır.
        self._icerik.hide()
        self._sonuc.show()
        layout = self.layout()
        layout.setStretchFactor(self._icerik, 0)
        layout.setStretchFactor(self._sonuc, 1)

        if self._kontrol is None:
            self._kontrol = _OnayWidget(basarili, self._sonuc, boyut=150)
            self._sonuc_ust.insertWidget(0, self._kontrol)
            self._sonuc_ust.insertStretch(1, 1)
            self._kontrol.show()

        t = palette()
        toplam = len(self._eksikler) or len(PAKETLER)
        if basarili:
            self._sonuc.setStyleSheet(
                "QFrame#kurSonuc { background:qlineargradient(x1:0,y1:0,"
                "x2:1,y2:1, stop:0 %s, stop:1 %s);"
                " border:2px solid %s; border-radius:18px; }"
                % (t["bg_b"], t["bg_a"], t["accent"]))
            self._sonuc_baslik.setText("KURULUM TAMAMLANDI")
            self._sonuc_baslik.setStyleSheet(
                "color:%s;font-size:38px;font-weight:900;"
                "letter-spacing:2px;background:transparent;" % t["accent2"])
            self._sonuc_detay.setText(
                "%d paket kontrol edildi — hepsi hazır." % toplam)
            self._sonuc_paketler.setText(
                "<span style='color:%s;font-size:17px;'>&#10003;</span> "
                "<span style='color:%s;'>Tüm bileşenler güncel ve kullanıma "
                "hazır.</span>" % (t["green"], t["sub"]))
        else:
            self._sonuc.setStyleSheet(
                "QFrame#kurSonuc { background:qlineargradient(x1:0,y1:0,"
                "x2:1,y2:1, stop:0 %s, stop:1 %s);"
                " border:2px solid %s; border-radius:18px; }"
                % (t["bg_b"], t["bg_a"], t["danger"]))
            self._sonuc_baslik.setText("KURULUM TAMAMLANAMADI")
            self._sonuc_baslik.setStyleSheet(
                "color:%s;font-size:38px;font-weight:900;"
                "letter-spacing:2px;background:transparent;" % t["danger"])
            self._sonuc_detay.setText(
                "Kurulamayan paketler: %s" % ", ".join(kalan))
            self._sonuc_paketler.setText(
                "<span style='color:%s;font-size:17px;'>&#10007;</span> "
                "<span style='color:%s;'>İnternet bağlantısını kontrol edip "
                "uygulamayı yeniden açın.</span>"
                % (t["danger"], t["sub"]))
        QApplication.processEvents()
        QTimer.singleShot(
            _BITIS_BEKLE_MS, lambda: self.bitti.emit((basarili, kalan)))
