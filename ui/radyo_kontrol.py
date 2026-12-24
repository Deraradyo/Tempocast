# -*- coding: utf-8 -*-
"""Radyo Kontrol paneli.

Yetkili nickleri yonetir ve IRC/Okey sunucusunda kullanilabilen
``!radyo`` komutlarini kompakt bir 500x500 pencerede gosterir.
"""

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QPushButton, QVBoxLayout,
)

from core import radyo_yetki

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
    t = palette()
    rol = _ROL_ESLEME.get(str(renk or "").upper())
    return t[rol] if rol else (renk or t["sub"])

_ARKA = "#0D0901"
_KART = "#211703"
_MOR = "#D4AF37"
_MAVI = "#D4AF37"
_YESIL = "#5BD6A0"
_KIRMIZI = "#E8892B"
_SARI = "#D4AF37"
_CYAN = "#D4AF37"
_PEMBE = "#D4AF37"
_YAZI = "#FFF4D6"
_ACIK = "#F3D27A"

_KOMUTLAR = (
    ("!radyo baslat",
     "Yayını açar, şarkıyı çalar.",
     _YESIL, "#5BD6A0"),
    ("!radyo durum",
     "Durum ve çalan eseri bildirir.",
     _CYAN, "#D4AF37"),
    ("!radyo bitir",
     "Yayını kapatır, bağlanmaz.",
     _KIRMIZI, "#E8892B"),
)


def _btn(metin, renk, hover, yukseklik=34, boyut=13):
    b = QPushButton(metin)
    b.setCursor(Qt.PointingHandCursor)
    b.setMinimumHeight(yukseklik)
    b.setStyleSheet(
        "QPushButton {"
        " background:%s; color:#FFF4D6; border:1px solid rgba(255, 244, 214, 130);"
        " border-radius:8px; font-size:%dpx; font-weight:bold; padding:0 8px;"
        " }"
        "QPushButton:hover { background:%s; border:1px solid #FFF4D6; }"
        "QPushButton:pressed { background:%s; }"
        % (renk, boyut, hover, hover))
    return b


class RadyoKontrolDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Radyo Kontrol")
        self.setFixedSize(500, 500)
        self.setModal(True)
        self.setStyleSheet(
            "QDialog { background:qlineargradient(x1:0, y1:0, x2:1, y2:1,"
            " stop:0 #0D0901, stop:0.5 #211703, stop:1 #211703); }"
            "QLabel { color:%s; background:transparent; }"
            "QLineEdit {"
            " background:#211703; color:#FFF4D6; border:2px solid %s;"
            " border-radius:8px; padding:6px 10px; font-size:14px;"
            " font-weight:bold;"
            " }"
            "QLineEdit:focus { border:2px solid %s; background:#211703; }"
            "QListWidget {"
            " background:#211703; color:#FFF4D6; border:2px solid %s;"
            " border-radius:8px; font-size:13px; font-weight:bold;"
            " padding:3px;"
            " }"
            "QListWidget::item { padding:5px 6px; border-radius:5px; }"
            "QListWidget::item:selected { background:%s; color:#FFF4D6; }"
            "QListWidget::item:hover { background:#4A3507; }"
            "QToolTip { background:#211703; color:#FFF4D6;"
            " border:1px solid %s; padding:4px; }"
            % (_YAZI, _MOR, _CYAN, _MAVI, _MOR, _CYAN))
        self._kur()

    # ---------------------------------------------------------------- yapi
    def _kart(self, kenar):
        kart = QFrame()
        kart.setObjectName("kart")
        kart.setStyleSheet(
            "QFrame#kart { background:%s; border:2px solid %s;"
            " border-radius:12px; }" % (_KART, kenar))
        return kart

    def _kur(self):
        kok = QVBoxLayout(self)
        kok.setContentsMargins(14, 12, 14, 12)
        kok.setSpacing(8)

        baslik = QLabel("\U0001f4fb  RADYO KONTROL")
        baslik.setStyleSheet(
            "color:%s; font-size:21px; font-weight:bold;"
            " background:transparent;" % _SARI)
        kok.addWidget(baslik)

        alt = QLabel("Yetkili nickler ve canlı yayın komutları")
        alt.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold;"
            " background:transparent;" % _CYAN)
        kok.addWidget(alt)

        orta = QHBoxLayout()
        orta.setSpacing(10)
        orta.addWidget(self._yetkili_bolumu(), 1)
        orta.addWidget(self._komut_bolumu(), 1)
        kok.addLayout(orta, 1)

        kapat = _btn("\u2716  KAPAT", _MOR, "#F3D27A", 36, 14)
        kapat.clicked.connect(self.accept)
        kok.addWidget(kapat)

    def _yetkili_bolumu(self):
        kart = self._kart(_MOR)
        lay = QVBoxLayout(kart)
        lay.setContentsMargins(10, 9, 10, 10)
        lay.setSpacing(7)

        ust = QHBoxLayout()
        ust.setSpacing(6)
        baslik = QLabel("\U0001f465  YETKİLİLER")
        baslik.setStyleSheet(
            "color:%s; font-size:16px; font-weight:bold;"
            " background:transparent;" % _SARI)
        ust.addWidget(baslik, 1)
        yenile = _btn("\u21bb", _MAVI, "#D4AF37", 26, 15)
        yenile.setFixedWidth(30)
        yenile.setToolTip("Yetkili listesini yenile")
        yenile.clicked.connect(self._listele)
        ust.addWidget(yenile)
        lay.addLayout(ust)

        self.nick_edit = QLineEdit()
        self.nick_edit.setPlaceholderText("Yetkili nick yaz...")
        self.nick_edit.setMinimumHeight(34)
        self.nick_edit.returnPressed.connect(self._ekle)
        lay.addWidget(self.nick_edit)

        satir = QHBoxLayout()
        satir.setSpacing(7)
        self.ekle_btn = _btn("\u2795  EKLE", _YESIL, "#5BD6A0", 34, 13)
        self.ekle_btn.clicked.connect(self._ekle)
        self.sil_btn = _btn("\U0001f5d1  SİL", _KIRMIZI, "#E8892B", 34, 13)
        self.sil_btn.clicked.connect(self._sil)
        satir.addWidget(self.ekle_btn, 1)
        satir.addWidget(self.sil_btn, 1)
        lay.addLayout(satir)

        self.yetkili_liste = QListWidget()
        self.yetkili_liste.setMinimumHeight(132)
        self.yetkili_liste.setToolTip(
            "Silmek için nicki seçin, düzenlemek için çift tıklayın.")
        self.yetkili_liste.itemDoubleClicked.connect(self._nick_doldur)
        lay.addWidget(self.yetkili_liste, 1)

        self.durum_lbl = QLabel("")
        self.durum_lbl.setWordWrap(True)
        self.durum_lbl.setMinimumHeight(28)
        self.durum_lbl.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold;"
            " background:transparent;" % _ACIK)
        lay.addWidget(self.durum_lbl)
        return kart

    def _komut_bolumu(self):
        kart = self._kart(_CYAN)
        lay = QVBoxLayout(kart)
        lay.setContentsMargins(10, 9, 10, 10)
        lay.setSpacing(7)

        baslik = QLabel("\U0001f3a7  SUNUCU KOMUTLARI")
        baslik.setStyleSheet(
            "color:%s; font-size:16px; font-weight:bold;"
            " background:transparent;" % _CYAN)
        lay.addWidget(baslik)

        for komut, aciklama, renk, hover in _KOMUTLAR:
            lay.addWidget(self._komut_karti(komut, aciklama, renk, hover))

        not_lbl = QLabel(
            "\U0001f512  Sadece sahip ve yetkililer kullanabilir.")
        not_lbl.setWordWrap(True)
        not_lbl.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold;"
            " background:transparent;" % _SARI)
        lay.addWidget(not_lbl)
        lay.addStretch(1)
        return kart

    def _komut_karti(self, komut, aciklama, renk, hover):
        kutu = QFrame()
        kutu.setObjectName("komutKutu")
        kutu.setStyleSheet(
            "QFrame#komutKutu { background:#211703; border:1px solid %s;"
            " border-left:5px solid %s; border-radius:8px; }"
            % (_MAVI, renk))
        lay = QVBoxLayout(kutu)
        lay.setContentsMargins(8, 5, 8, 6)
        lay.setSpacing(2)

        komut_lbl = QLabel(komut)
        komut_lbl.setStyleSheet(
            "color:%s; font-size:15px; font-weight:bold;"
            " background:transparent;" % hover)
        lay.addWidget(komut_lbl)

        aciklama_lbl = QLabel(aciklama)
        aciklama_lbl.setWordWrap(True)
        aciklama_lbl.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold;"
            " background:transparent;" % _YAZI)
        lay.addWidget(aciklama_lbl)
        return kutu

    # ------------------------------------------------------------- islemler
    def _durum(self, metin, renk=_ACIK):
        self.durum_lbl.setText(metin)
        self.durum_lbl.setStyleSheet(
            "color:%s; font-size:13px; font-weight:bold;"
            " background:transparent;" % _rol_rengi(renk))

    def _nick_doldur(self, item):
        nick = item.data(Qt.UserRole)
        if nick:
            self.nick_edit.setText(str(nick))

    def _secili_nick(self):
        item = self.yetkili_liste.currentItem()
        if item is None:
            return ""
        return str(item.data(Qt.UserRole) or "")

    def _ekle(self):
        nick = self.nick_edit.text().strip()
        if not nick:
            self._durum("\u26a0  Önce bir nick yazın.", _SARI)
            return
        if radyo_yetki.sahip_mi(nick):
            self._durum("\u2139  '%s' zaten sahip nick olarak yetkili." % nick,
                        _SARI)
            return
        if radyo_yetki.yetkili_ekle(nick):
            self.nick_edit.clear()
            self._yenile("\u2705  '%s' yetkili listesine eklendi." % nick,
                         "#5BD6A0")
        else:
            self._durum("\u2139  '%s' zaten yetkili listesinde." % nick, _SARI)

    def _sil(self):
        nick = self._secili_nick() or self.nick_edit.text().strip()
        if not nick:
            self._durum("\u26a0  Listeden silinecek yetkiliyi seçin veya "
                        "nick yazın.", _SARI)
            return
        if radyo_yetki.sahip_mi(nick):
            self._durum("\U0001f512  Sahip nick yetkili listesinden silinemez.",
                        "#E8892B")
            return
        if radyo_yetki.yetkili_sil(nick):
            self.nick_edit.clear()
            self._yenile("\U0001f5d1  '%s' yetkili listesinden silindi." % nick,
                         "#E8892B")
        else:
            self._durum("\u2139  '%s' yetkili listesinde bulunamadı." % nick,
                        _SARI)

    def _listele(self):
        self._yenile("\U0001f4cb  Yetkili listesi güncellendi.", _CYAN)

    def _yenile(self, mesaj=None, renk=_ACIK):
        self.yetkili_liste.clear()

        sahip = radyo_yetki.sahip_nick()
        if sahip:
            item = QListWidgetItem("\U0001f451  SAHİP  \u2022  %s" % sahip)
            item.setData(Qt.UserRole, sahip)
            item.setForeground(QColor(_rol_rengi(_SARI)))
        else:
            item = QListWidgetItem(
                "\U0001f451  SAHİP  \u2022  Ayarlardan sahip nick girin")
            item.setData(Qt.UserRole, "")
            item.setForeground(QColor(_rol_rengi("#E8892B")))
        self.yetkili_liste.addItem(item)

        for i, nick in enumerate(radyo_yetki.yetkililer(), 1):
            item = QListWidgetItem("\u2b50  %d.  %s" % (i, nick))
            item.setData(Qt.UserRole, nick)
            item.setForeground(QColor(_rol_rengi(_ACIK)))
            self.yetkili_liste.addItem(item)

        sayi = len(radyo_yetki.yetkililer())
        if mesaj:
            self._durum(mesaj, renk)
        elif sayi:
            self._durum("Toplam %d yetkili nick listeleniyor." % sayi, _ACIK)
        else:
            self._durum("Henüz ek yetkili yok; sadece sahip nick yetkili.",
                        _ACIK)

    def showEvent(self, e):
        super().showEvent(e)
        self._yenile()
