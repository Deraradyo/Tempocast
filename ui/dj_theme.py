
from PyQt5.QtCore import Qt, QRectF, QEvent, QObject
from PyQt5.QtGui import (QPainter, QBrush, QLinearGradient, QRadialGradient,
                         QColor, QImage, QPalette, QPixmap, QPen)
from PyQt5.QtWidgets import (QApplication, QWidget, QLabel, QHBoxLayout,
                             QPushButton, QCheckBox, QLineEdit, QTextEdit,
                             QPlainTextEdit, QMessageBox)

import base64
import os
import re

from core.settings_store import load_config, save_config

_SIFRE_PREFIX = "enc:"
_XOR = 0x5A


def _sifrele(deger):
    s = str(deger or "")
    if not s or s.startswith(_SIFRE_PREFIX):
        return s
    try:
        x = bytes(b ^ _XOR for b in s.encode("utf-8"))
        return _SIFRE_PREFIX + base64.b64encode(x).decode("ascii")
    except Exception:
        return s


def _sifre_coz(deger):
    s = str(deger or "")
    if not s or not s.startswith(_SIFRE_PREFIX):
        return s
    try:
        x = base64.b64decode(s[len(_SIFRE_PREFIX):])
        return bytes(b ^ _XOR for b in x).decode("utf-8")
    except Exception:
        return s


def _load_dj_config():
    cfg = load_config() or {}
    dj = cfg.get("dj", {}) or {}
    if dj.get("password"):
        dj = dict(dj)
        dj["password"] = _sifre_coz(dj["password"])
    return dj


def _save_dj_config(dj):
    cfg = load_config() or {}
    old = cfg.get("dj", {}) or {}
    old.update(dj or {})
    if old.get("password") and not str(old["password"]).startswith(
            _SIFRE_PREFIX):
        old = dict(old)
        old["password"] = _sifrele(old["password"])
    cfg["dj"] = old
    save_config(cfg)


THEMES = {
    "Altin Kral": {
        "bg_a": "#120C02", "bg_b": "#2A1D05", "card": "#211703",
        "card2": "#171002", "border": "#A97B15",
        "text": "#FFF4D6", "sub": "#F3D27A", "muted": "#D3AE55",
        "accent": "#D4AF37", "accent2": "#FFD86B", "green": "#C9A94A",
        "danger": "#E8892B", "yellow": "#FFE07A", "list_bg": "#0D0901",
        "list_sel": "#8A6512", "list_hover": "#4A3507",
    },
    "Saf Altin": {
        "bg_a": "#161000", "bg_b": "#332300", "card": "#261B02",
        "card2": "#1B1301", "border": "#D4AF37",
        "text": "#FFF7E0", "sub": "#FFD86B", "muted": "#D8B657",
        "accent": "#FFD86B", "accent2": "#FFF0B0", "green": "#E8C766",
        "danger": "#E8892B", "yellow": "#FFE07A", "list_bg": "#100B00",
        "list_sel": "#A97B15", "list_hover": "#5A420C",
    },
    "Kraliyet Altini": {
        "bg_a": "#151004", "bg_b": "#342605", "card": "#271C04",
        "card2": "#1C1403", "border": "#D4AF37",
        "text": "#FFF6DC", "sub": "#FFD86B", "muted": "#DDBB62",
        "accent": "#FFD86B", "accent2": "#FFF0B8", "green": "#E8C766",
        "danger": "#E8892B", "yellow": "#FFE07A", "list_bg": "#100B01",
        "list_sel": "#B8860B", "list_hover": "#5A420C",
    },
    "Bronz": {
        "bg_a": "#150D04", "bg_b": "#30200B", "card": "#241809",
        "card2": "#1A1105", "border": "#A97024",
        "text": "#FFF0D4", "sub": "#E8B874", "muted": "#C99653",
        "accent": "#B87333", "accent2": "#E0A560", "green": "#D19A55",
        "danger": "#E8892B", "yellow": "#FFD86B", "list_bg": "#0F0902",
        "list_sel": "#8A561B", "list_hover": "#4E320F",
    },
    "Sampanya": {
        "bg_a": "#171307", "bg_b": "#332B12", "card": "#26200D",
        "card2": "#1C1708", "border": "#C7AE6B",
        "text": "#FFFBEA", "sub": "#F0DFA8", "muted": "#D6C084",
        "accent": "#DCC787", "accent2": "#FFF0BE", "green": "#D8C078",
        "danger": "#E8892B", "yellow": "#FFE7A0", "list_bg": "#100D04",
        "list_sel": "#9B8543", "list_hover": "#584A1F",
    },
    "Antik Altin": {
        "bg_a": "#0E0B03", "bg_b": "#241B08", "card": "#1B1406",
        "card2": "#120D03", "border": "#7A5D22",
        "text": "#F5E6BF", "sub": "#D9BC75", "muted": "#B89A55",
        "accent": "#A8842C", "accent2": "#D8B55E", "green": "#C9A94A",
        "danger": "#D97706", "yellow": "#F2CE6B", "list_bg": "#090701",
        "list_sel": "#6B5018", "list_hover": "#3A2B0C",
    },
    "Gece Mavisi": {
        "bg_a": "#2A0505", "bg_b": "#521010", "card": "#08152A",
        "card2": "#060F20", "border": "#3B6FD4",
        "text": "#FFFFFF", "sub": "#9CC2FF", "muted": "#6E93D6",
        "accent": "#0B5CD5", "accent2": "#1E6FEA", "green": "#5B9BFF",
        "danger": "#E8892B", "yellow": "#FFE07A", "list_bg": "#03080F",
        "list_sel": "#1443A0", "list_hover": "#0A2550",
    },
    "Zumrut Sarayi": {
        "bg_a": "#04120D", "bg_b": "#0C241A", "card": "#081B13",
        "card2": "#05120C", "border": "#2F8A66",
        "text": "#FFFFFF", "sub": "#C2EFD9", "muted": "#8AC4A7",
        "accent": "#247E58", "accent2": "#4FC08A", "green": "#4FC08A",
        "danger": "#D85A52", "yellow": "#D6EFC2", "list_bg": "#020C08",
        "list_sel": "#176245", "list_hover": "#0B2A1D",
    },
    "Gumus": {
        "bg_a": "#121417", "bg_b": "#23272C", "card": "#1A1E23",
        "card2": "#111418", "border": "#7C8792",
        "text": "#F7F9FB", "sub": "#C8D0D8", "muted": "#98A3AE",
        "accent": "#616D7A", "accent2": "#A9B4BF", "green": "#7FB09B",
        "danger": "#D06B64", "yellow": "#CBD5DF", "list_bg": "#0B0D10",
        "list_sel": "#47515B", "list_hover": "#2A3037",
    },
    "Kirmizi": {
        "bg_a": "#150506", "bg_b": "#2A0B0D", "card": "#1D0A0C",
        "card2": "#120507", "border": "#7E2A2E",
        "text": "#FFFFFF", "sub": "#F2C9C9", "muted": "#CC9494",
        "accent": "#8E1F24", "accent2": "#C13B40", "green": "#7FAE93",
        "danger": "#E05252", "yellow": "#EBC9C9", "list_bg": "#0D0405",
        "list_sel": "#5E171B", "list_hover": "#351012",
    },
    "Altın Kral 3D": {
        "bg_a": "#0A0601", "bg_b": "#2B1C04", "card": "#231704",
        "card2": "#140D02", "border": "#F5C542",
        "text": "#FFF9E6", "sub": "#FFE38A", "muted": "#E8C263",
        "accent": "#F5C542", "accent2": "#FFF3B8", "green": "#E8C766",
        "danger": "#E8892B", "yellow": "#FFE98A", "list_bg": "#0B0701",
        "list_sel": "#B8860B", "list_hover": "#5A420C",
    },
}

_VARSAYILAN_TEMA = "Altin Kral"
_3D_TEMA = "Altın Kral 3D"


TEMA_SECENEKLERI = ["Altin Kral", "Gumus", "Kirmizi", "Zumrut Sarayi",
                    _3D_TEMA]


def save_theme(name):
    dj = _load_dj_config()
    dj["theme"] = name if name in THEMES else _VARSAYILAN_TEMA
    _save_dj_config(dj)


def load_theme():
    dj = _load_dj_config()
    name = dj.get("theme", "") or ""
    
    if name == "Mor Kraliyet":
        name = "Gumus"
    
    return name if name in TEMA_SECENEKLERI else _VARSAYILAN_TEMA


def palette(name=None):
    return THEMES[name or load_theme()]



_EK_ROL = {
    "#6B4C08": "list_sel",
    "#5A420C": "list_hover",
    "#3A2A08": "list_hover",
    "#4A3507": "list_hover",
    "#FFF3C4": "text",
    "#D8B657": "muted",
    "#2A2A2A": "list_bg",
    "#B8B8B8": "border",
    
    "#5BD6A0": "green",
    "#16A34A": "green",
    "#15803D": "list_sel",
    "#2E7D5B": "list_sel",
    "#2563EB": "accent",
    "#1E40AF": "list_sel",
    "#7C3AED": "accent",
    "#6D28D9": "list_sel",
    "#A78BFA": "accent2",
    "#B8860B": "list_sel",
    "#7C3A05": "list_hover",
    "#1D1403": "card2",
    
    "#1A1204": "text",
    "#D97706": "danger",
    "#FF7B72": "danger",
}


def _parlaklik(q):
    """WCAG bagil parlaklik (0..1)."""
    def _k(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return (0.2126 * _k(q.red()) + 0.7152 * _k(q.green())
            + 0.0722 * _k(q.blue()))


def _kontrast(a, b):
    """Iki bagil parlaklik arasindaki WCAG kontrast orani."""
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def metin_rengi(renk, koyu=None, acik=None):
    """Dolgu renginin parlakligina gore okunakli yazi rengi secer.

    Varsayilan olarak paletin kendi metin renkleri kullanilir; boylece
    secilen renk de tema degisiminde birlikte tasinir ve kontrast korunur.
    """
    try:
        if koyu is None or acik is None:
            pal = palette()
            koyu = koyu or pal["card2"]
            acik = acik or pal["text"]
        q = QColor(renk)
        if not q.isValid():
            return acik
        lq = _parlaklik(q)
        lk = _parlaklik(QColor(koyu))
        la = _parlaklik(QColor(acik))
        return koyu if _kontrast(lq, lk) >= _kontrast(lq, la) else acik
    except Exception:
        return acik if acik else "#FFF4D6"


_SON_TEMA = _VARSAYILAN_TEMA
_ILK_UYGULAMA_DONE = False
_TEMA_DINLEYICILERI = []


def tema_dinleyici_ekle(fn):
    if fn not in _TEMA_DINLEYICILERI:
        _TEMA_DINLEYICILERI.append(fn)


def aktif_tema():
    """Arayuze en son uygulanan temanin adini dondurur."""
    return _SON_TEMA


def _renk_eslemesi(eski_ad, yeni_ad):
    """Eski tema renklerinden yeni tema renklerine tek gecis haritasi."""
    eski = THEMES.get(eski_ad) or THEMES[_VARSAYILAN_TEMA]
    yeni = THEMES.get(yeni_ad) or THEMES[_VARSAYILAN_TEMA]
    esleme = {}
    for anahtar, deger in eski.items():
        if anahtar in yeni:
            esleme[str(deger).upper()] = yeni[anahtar]
    for kaynak, rol in _EK_ROL.items():
        if rol in yeni:
            
            esleme.setdefault(kaynak.upper(), yeni[rol])
     
    esleme.setdefault(
        "#2E7D5B", QColor(yeni["green"]).darker(135).name())
    return esleme


_RGBA_RE = re.compile(
    r"rgba\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*([0-9.]+)\s*\)",
    re.IGNORECASE)


def _rgba_cevir(esleme, m):
    try:
        r, g, b = (max(0, min(255, int(m.group(i)))) for i in (1, 2, 3))
        anahtar = "#%02X%02X%02X" % (r, g, b)
        hedef = esleme.get(anahtar)
        if not hedef:
            return m.group(0)
        q = QColor(hedef)
        if not q.isValid():
            return m.group(0)
        return "rgba(%d, %d, %d, %s)" % (
            q.red(), q.green(), q.blue(), m.group(4))
    except Exception:
        return m.group(0)


def _widget_boya(w, esleme):
    """Widget'in kendi stillerindeki renkleri tek gecisde cevirir."""
    try:
        ss = w.styleSheet()
        if ss and "#" in ss:
            yeni = re.sub(
                r"#[0-9A-Fa-f]{6}",
                lambda m: esleme.get(m.group(0).upper(), m.group(0)),
                ss)
            yeni = _RGBA_RE.sub(lambda m: _rgba_cevir(esleme, m), yeni)
            if yeni != ss:
                w.setStyleSheet(yeni)
        w.update()
    except Exception:
        pass


_TIK_YOLU = None


def _tik_dosyasi():
    """Tum temalarda okunakli, kalin bir tik isareti uretir."""
    global _TIK_YOLU
    if _TIK_YOLU and os.path.isfile(_TIK_YOLU):
        return _TIK_YOLU
    try:
        from core.app_paths import data_dir
        klasor = data_dir()
    except Exception:
        klasor = os.path.join(
            os.environ.get("APPDATA") or os.path.expanduser("~"),
            "TempocastBakim")
        try:
            os.makedirs(klasor, exist_ok=True)
        except Exception:
            pass
    yol = os.path.join(klasor, "secim_tik_beyaz.png")
    try:
        img = QImage(20, 20, QImage.Format_ARGB32)
        img.fill(QColor(0, 0, 0, 0))
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing, True)
        kalem = QPen(QColor("#FFFFFF"))
        kalem.setWidth(4)
        kalem.setCapStyle(Qt.RoundCap)
        kalem.setJoinStyle(Qt.RoundJoin)
        p.setPen(kalem)
        p.drawLine(3, 11, 8, 16)
        p.drawLine(8, 16, 17, 4)
        p.end()
        img.save(yol, "PNG")
    except Exception:
        pass
    _TIK_YOLU = yol.replace("\\", "/")
    return _TIK_YOLU


def _tik_qss(ad=None):
    t = THEMES.get(ad) or palette()
    yol = _tik_dosyasi()
    return (
        "QCheckBox::indicator { width:24px; height:24px;"
        " background:%s; border:2px solid %s; border-radius:6px; }"
        "QCheckBox::indicator:hover { border-color:%s; }"
        "QCheckBox::indicator:checked { background:%s;"
        " border:2px solid %s; image:url(\"%s\"); }"
        % (t["list_bg"], t["border"], t["accent"],
           t["list_bg"], t["accent"], yol))


def _tik_ekle(w, ad=None):
    try:
        if not isinstance(w, QCheckBox):
            return
        mevcut = w.styleSheet() or ""
        if "secim_tik_beyaz.png" in mevcut:
            return
        w.setStyleSheet(mevcut + _tik_qss(ad))
    except Exception:
        pass


def _placeholder_duzelt(w, ad=None):
    """Metin kutularinin ipucu yazisini temanin acik tonuna cekar."""
    try:
        if isinstance(w, QLineEdit):
            tur = "QLineEdit"
        elif isinstance(w, QTextEdit):
            tur = "QTextEdit"
        elif isinstance(w, QPlainTextEdit):
            tur = "QPlainTextEdit"
        else:
            return
        t = THEMES.get(ad) or THEMES.get(_SON_TEMA) or palette()
        renk = t["sub"]
        ss = w.styleSheet() or ""
        kural = "%s::placeholder { color:%s; }" % (tur, renk)
        if kural not in ss and "::placeholder" in ss:
            w.setStyleSheet(ss + "\n" + kural)
        try:
            ph = w.palette()
            ph.setColor(QPalette.PlaceholderText, QColor(renk))
            w.setPalette(ph)
        except Exception:
            pass
    except Exception:
        pass


def _agaci_boya(pencere, esleme, ad=None):
    _widget_boya(pencere, esleme)
    _placeholder_duzelt(pencere, ad)
    try:
        for w in pencere.findChildren(QWidget):
            _widget_boya(w, esleme)
            _placeholder_duzelt(w, ad)
    except Exception:
        pass


def _mesaj_qss(ad=None):
    """Uyari / bilgi pencerelerini de temaya uydurur."""
    t = THEMES.get(ad) or THEMES.get(_SON_TEMA) or palette()
    return (
        "QMessageBox { background-color:%s; }"
        "QMessageBox QLabel { color:%s; font-size:15px;"
        " font-weight:600; background:transparent; }"
        "QMessageBox QPushButton { background:%s; color:%s;"
        " border:1px solid %s; border-radius:8px; padding:7px 18px;"
        " font-size:14px; font-weight:bold; min-width:90px; }"
        "QMessageBox QPushButton:hover { background:%s; color:%s; }"
        % (t["card"], t["text"], t["accent"], metin_rengi(t["accent"]),
           t["border"], t["accent2"], metin_rengi(t["accent2"])))


def tema_cevir(metin, ad=None):
    """Altin (varsayilan) renklerle yazilmis bir stili temaya cevirir."""
    try:
        esleme = _renk_eslemesi(_VARSAYILAN_TEMA, ad or _SON_TEMA)
        yeni = re.sub(
            r"#[0-9A-Fa-f]{6}",
            lambda m: esleme.get(m.group(0).upper(), m.group(0)),
            str(metin))
        return _RGBA_RE.sub(lambda m: _rgba_cevir(esleme, m), yeni)
    except Exception:
        return metin


def _tema_haric_mi(w):
    try:
        p = w
        while p is not None:
            if p.property("tema_haric"):
                return True
            p = p.parentWidget()
    except Exception:
        pass
    return False


class _TemaFiltresi(QObject):
    """Sonradan acilan pencereleri de aktif temaya uyarlar."""

    def eventFilter(self, obj, ev):
        try:
            if ev.type() == QEvent.Show and isinstance(obj, QWidget):
                if isinstance(obj, QCheckBox):
                    _tik_ekle(obj, _SON_TEMA)
                if (isinstance(obj, QMessageBox)
                        and _SON_TEMA != _VARSAYILAN_TEMA):
                    obj.setStyleSheet(_mesaj_qss(_SON_TEMA))
                if obj.isWindow():
                    if (not obj.property("tema_haric")
                            and obj.property("tema_durum") != _SON_TEMA):
                        esleme = _renk_eslemesi(_VARSAYILAN_TEMA, _SON_TEMA)
                        _agaci_boya(obj, esleme, _SON_TEMA)
                        obj.setProperty("tema_durum", _SON_TEMA)
                    try:
                        for w in obj.findChildren(QCheckBox):
                            _tik_ekle(w, _SON_TEMA)
                    except Exception:
                        pass
                elif (_SON_TEMA != _VARSAYILAN_TEMA
                      and not _tema_haric_mi(obj)):
                    esleme = _renk_eslemesi(_VARSAYILAN_TEMA, _SON_TEMA)
                    _widget_boya(obj, esleme)
                    _placeholder_duzelt(obj, _SON_TEMA)
        except Exception:
            pass
        return False


_TEMA_FILTRESI = None


def _filtreyi_kur():
    global _TEMA_FILTRESI
    if _TEMA_FILTRESI is not None:
        return
    app = QApplication.instance()
    if app is None:
        return
    _TEMA_FILTRESI = _TemaFiltresi(app)
    app.installEventFilter(_TEMA_FILTRESI)


def tema_uygula(kok, ad):
    """Tema rengini tum acik pencerelere canli olarak uygular.

    Renkler string tabanli stillerde tek gecisde degistirilir; boylece
    ayni renk birden fazla role eslense bile ara renk olusmaz.
    """
    global _SON_TEMA, _ILK_UYGULAMA_DONE
    if ad not in THEMES:
        ad = _VARSAYILAN_TEMA
    _filtreyi_kur()
    eski = _SON_TEMA if _SON_TEMA in THEMES else _VARSAYILAN_TEMA
    
    if eski != ad or not _ILK_UYGULAMA_DONE:
        
        esleme = _renk_eslemesi(_VARSAYILAN_TEMA, ad)
        if eski != _VARSAYILAN_TEMA:
            esleme.update(_renk_eslemesi(eski, ad))
        pencereler = []
        try:
            pencereler = list(QApplication.topLevelWidgets())
        except Exception:
            pencereler = []
        if kok is not None and kok not in pencereler:
            pencereler.append(kok)
        for pencere in pencereler:
           
            if pencere.property("tema_haric"):
                continue
            _agaci_boya(pencere, esleme, ad)
            
            try:
                for w in pencere.findChildren(QWidget):
                    if isinstance(w, DragBar):
                        w._boya()
            except Exception:
                pass
            try:
                pencere.setProperty("tema_durum", ad)
            except Exception:
                pass
            try:
                for w in pencere.findChildren(QCheckBox):
                    _tik_ekle(w, ad)
            except Exception:
                pass
    _SON_TEMA = ad
    _ILK_UYGULAMA_DONE = True
    for fn in list(_TEMA_DINLEYICILERI):
        try:
            fn(ad)
        except Exception:
            pass
    return ad


def tema_hazirla(ad):
    """Kayitli temayi pencereler olusmadan once etkinlestirir.

    Yalnizca yeni acilan pencerelerin (ornegin kurulum/lisans) dogru
    renklerle cizilmesini saglar; ana panelin ilk boyamasini engellemez.
    """
    global _SON_TEMA
    if ad not in THEMES:
        ad = _VARSAYILAN_TEMA
    _filtreyi_kur()
    _SON_TEMA = ad
    return ad


def _aaa(hexcolor, a):
    if (isinstance(hexcolor, str) and hexcolor.startswith("#")
            and len(hexcolor) == 7):
        return "#" + a + hexcolor[1:]
    return hexcolor


def _qss_3d(ad):
    if ad != _3D_TEMA:
        return ""
    t = THEMES[_3D_TEMA]
    hi = t["accent2"]
    lo = t["list_sel"]
    return f"""
QGroupBox {{
    background: qlineargradient(x1:0,y1:0,x2:0.3,y2:1,
        stop:0 {hi}, stop:0.08 {t['border']}, stop:0.45 {t['card']},
        stop:0.92 {t['card2']}, stop:1 {lo});
    border: 2px solid {t['border']};
    border-top: 2px solid {hi};
    border-bottom: 2px solid {lo};
    border-radius: 13px; margin-top: 18px; padding: 12px 10px 10px 10px;
}}
QGroupBox::title {{ color:{hi}; font-size:15px; font-weight:900; }}
QFrame#panelCard {{
    background: qlineargradient(x1:0,y1:0,x2:0.4,y2:1,
        stop:0 {hi}, stop:0.06 {t['border']}, stop:0.5 {t['card']},
        stop:1 {t['card2']});
    border: 2px solid {t['border']};
    border-top: 2px solid {hi};
    border-bottom: 2px solid {lo};
    border-radius: 14px;
}}
QPushButton {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 {hi}, stop:0.16 {t['accent']}, stop:0.52 {t['border']},
        stop:0.88 {lo}, stop:1 {t['card2']});
    color: {t['card2']};
    border: 2px solid {lo};
    border-top: 2px solid {hi};
    border-radius: 9px;
    padding: 6px 12px; font-weight: 900; font-size: 14px;
}}
QPushButton:hover {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 {t['text']}, stop:0.2 {hi}, stop:0.6 {t['accent']},
        stop:1 {t['border']});
    color: {t['card2']};
    border-top: 2px solid {t['text']};
}}
QPushButton:pressed {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 {lo}, stop:0.4 {t['card2']}, stop:1 {t['border']});
    color: {hi};
    border: 2px solid {t['card2']};
    border-bottom: 2px solid {hi};
}}
QPushButton#accentBtn, QPushButton#headBtn {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 {t['text']}, stop:0.18 {hi}, stop:0.55 {t['accent']},
        stop:1 {lo});
    color: {t['card2']};
    border: 2px solid {lo}; border-top: 2px solid {t['text']};
}}
QListWidget::item:selected {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 {t['border']}, stop:0.5 {t['list_sel']}, stop:1 {lo});
    color: {t['text']};
    border-top: 1px solid {hi};
}}
QLineEdit, QComboBox, QSpinBox {{
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 {t['card2']}, stop:1 {t['list_bg']});
    border: 2px solid {lo};
    border-top: 2px solid {t['border']};
}}
"""


def theme_qss(name=None, extra_card=""):
    ad = name or _SON_TEMA
    t = palette(ad)
    card = t["card"]
    card2 = t["card2"]
    list_bg = t["list_bg"]
    list_sel = t["list_sel"]
    list_hover = t["list_hover"]
    border = t["border"]
    return f"""
QWidget {{ background-color: transparent; color: {t['text']};
           font-family: 'Segoe UI'; font-size: 15px; }}
QLabel {{ background: transparent; color: {t['text']}; font-size: 15px; }}
QGroupBox {{
    background-color: {card}; border: 1px solid {border};
    border-radius: 12px; margin-top: 18px; padding: 12px 10px 10px 10px;
}}
QGroupBox::title {{
    subcontrol-origin: margin; left: 14px; padding: 0 8px;
    color: {t['text']}; font-weight: bold; font-size: 15px;
    background: transparent;
}}
QLineEdit {{
    background-color: {list_bg}; color: {t['text']};
    border: 1px solid {border}; border-radius: 8px;
    padding: 6px 9px; font-size: 15px; font-weight: 600;
    selection-background-color: {t['accent']};
    selection-color: {metin_rengi(t['accent'], t['card2'], t['text'])};
}}
QLineEdit:focus {{ border: 1px solid {t['accent']}; }}
QTextEdit, QPlainTextEdit {{
    background-color: {list_bg}; color: {t['text']};
    border: 1px solid {border}; border-radius: 8px;
    padding: 6px 9px; font-size: 15px; font-weight: 600;
    selection-background-color: {t['accent']};
    selection-color: {metin_rengi(t['accent'], t['card2'], t['text'])};
}}
QSpinBox {{
    background-color: {list_bg}; color: {t['text']};
    border: 1px solid {border}; border-radius: 8px;
    padding: 4px 8px; font-size: 15px; font-weight: 600;
    selection-background-color: {t['accent']};
    selection-color: {metin_rengi(t['accent'], t['card2'], t['text'])};
}}
QPushButton {{
    background-color: {card2}; color: {t['text']};
    border: 1px solid {border}; border-radius: 9px;
    padding: 6px 12px; font-weight: bold; font-size: 14px;
}}
QPushButton:hover {{ border: 1px solid {t['accent']}; color: {t['sub']}; }}
QPushButton:pressed {{ background-color: {list_sel}; }}
QPushButton#accentBtn {{ background-color: {t['accent']}; border: none; color: {metin_rengi(t['accent'], t['card2'], t['text'])}; }}
QPushButton#accentBtn:hover {{ background-color: {t['accent2']}; color: {metin_rengi(t['accent2'], t['card2'], t['text'])}; }}
QPushButton#dangerBtn {{ background-color: {t['danger']}; border: none; color: {metin_rengi(t['danger'], t['card2'], t['text'])}; }}
QPushButton#greenBtn {{ background-color: {t['green']}; border: none; color: {metin_rengi(t['green'], t['card2'], t['text'])}; }}
QCheckBox {{ spacing: 9px; font-size: 14px; font-weight: 600;
    color: {t['text']}; background: transparent; }}
{_tik_qss(name)}
QComboBox {{
    background-color: {card2}; color: {t['text']};
    border: 1px solid {border}; border-radius: 8px; padding: 6px 10px;
    font-size: 14px;
}}
QComboBox QAbstractItemView {{ background-color: {card2}; color: {t['text']}; font-weight: 600;
    selection-background-color: {list_sel};
    selection-color: {metin_rengi(list_sel, card2, t['text'])}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox#headCb {{
    font-size: 15px; font-weight: bold; padding: 7px 12px; border-radius: 9px;
}}
QPushButton#headBtn {{
    font-size: 15px; font-weight: bold; padding: 9px 17px; border-radius: 10px;
}}
QListWidget {{
    background-color: {list_bg}; border: 1px solid {border};
    border-radius: 10px; outline: 0; color: {t['text']}; font-size: 15px;
}}
QListWidget::item {{ padding: 7px 9px; border-radius: 6px; color: {t['text']}; }}
QListWidget::item:selected {{ background-color: {list_sel};
    color: {metin_rengi(list_sel, card2, t['text'])}; }}
QListWidget::item:hover {{ background-color: {list_hover}; }}
QScrollBar:vertical {{ background: {card2}; width: 12px; }}
QScrollBar::handle:vertical {{ background: {border}; border-radius: 6px; min-height: 28px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QSlider::groove:horizontal {{ height: 8px; background: {list_bg};
    border: 1px solid {border}; border-radius: 4px; }}
QSlider::sub-page:horizontal {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
    stop:0 {t['green']}, stop:0.6 {t['accent']}, stop:1 {t['accent2']});
    border-radius: 4px; }}
QSlider::handle:horizontal {{ width: 20px; height: 20px; margin: -7px 0;
    background: {t['text']}; border: 2px solid {t['border']};
    border-radius: 10px; }}
QSlider::handle:horizontal:hover {{ background: {t['accent2']}; }}
QSplitter::handle {{ background: {border}; }}
QFrame#panelCard {{
    background-color: {card}; border: 2px solid {border};
    border-radius: 14px;
}}
QFrame#barCard {{
    background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                                stop:0 {t['accent']}, stop:1 {t['accent2']});
    border: none; border-top-left-radius: 12px; border-top-right-radius: 12px;
}}
QFrame#sep {{ color: {border}; }}
{extra_card}
""" + _qss_3d(ad)


def gold_pixmap(pix):
    """Logo görsellerini gold palete boyar (şeffaflık ve parlaklık korunur).

    Orijinal PNG dosyalarına dokunulmaz; yalnızca arayüze çizilen kopya
    dönüştürülür. Böylece lacivert/mor logolar da gold temaya uyar.
    """
    if pix is None or pix.isNull():
        return pix
    img = pix.toImage().convertToFormat(QImage.Format_ARGB32)
    
    try:
        import numpy as np
        w, h = img.width(), img.height()
        bpl = img.bytesPerLine()
        ptr = img.bits()
        ptr.setsize(img.byteCount())
        ham = np.frombuffer(ptr, dtype=np.uint8)
        satirlar = ham.reshape((h, bpl))[:, :w * 4].reshape((h, w, 4))
        mavi = satirlar[..., 0].astype(np.float32)
        yesil = satirlar[..., 1].astype(np.float32)
        kirmizi = satirlar[..., 2].astype(np.float32)
        parlaklik = (0.299 * kirmizi + 0.587 * yesil
                     + 0.114 * mavi) / 255.0
        satirlar[..., 2] = (0x12 + parlaklik * (0xFF - 0x12)).astype(
            np.uint8)
        satirlar[..., 1] = (0x0C + parlaklik * (0xF4 - 0x0C)).astype(
            np.uint8)
        satirlar[..., 0] = (0x02 + parlaklik * (0xD6 - 0x02)).astype(
            np.uint8)
        return QPixmap.fromImage(img)
    except Exception:
        pass

    
    for y in range(img.height()):
        for x in range(img.width()):
            renk = img.pixelColor(x, y)
            a = renk.alpha()
            if not a:
                continue
            parlaklik = (0.299 * renk.red() + 0.587 * renk.green()
                         + 0.114 * renk.blue()) / 255.0
            r = int(0x12 + parlaklik * (0xFF - 0x12))
            g = int(0x0C + parlaklik * (0xF4 - 0x0C))
            b = int(0x02 + parlaklik * (0xD6 - 0x02))
            img.setPixelColor(x, y, QColor(r, g, b, a))
    return QPixmap.fromImage(img)


class BgPane(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._alpha = 255

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        grad = QLinearGradient(0, 0, self.width(), self.height())
        pal = palette()
        if aktif_tema() == _3D_TEMA:
            grad.setColorAt(0.0, QColor(pal["card2"]))
            grad.setColorAt(0.22, QColor(pal["bg_b"]))
            grad.setColorAt(0.62, QColor(pal["bg_a"]))
            grad.setColorAt(1.0, QColor(pal["list_bg"]))
            p.setOpacity(self._alpha / 255.0)
            p.setBrush(QBrush(grad))
            p.drawRoundedRect(r, 14, 14)
            shine = QRadialGradient(
                self.width() * 0.18, self.height() * 0.06,
                max(self.width(), self.height()) * 0.75)
            parlak = QColor(pal["accent2"])
            parlak.setAlpha(64)
            shine.setColorAt(0.0, parlak)
            parlak.setAlpha(0)
            shine.setColorAt(1.0, parlak)
            p.setBrush(QBrush(shine))
            p.drawRoundedRect(r, 14, 14)
            p.setPen(QPen(QColor(pal["accent2"]), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 13, 13)
            kenar = QLinearGradient(0, 0, 0, self.height())
            kenar.setColorAt(0.0, QColor(pal["border"]))
            kenar.setColorAt(0.5, QColor(pal["list_sel"]))
            kenar.setColorAt(1.0, QColor(pal["card2"]))
            p.setPen(QPen(QBrush(kenar), 2))
            p.drawRoundedRect(r.adjusted(3, 3, -3, -3), 12, 12)
        else:
            grad.setColorAt(0, QColor(pal["bg_a"]))
            grad.setColorAt(1, QColor(pal["bg_b"]))
            p.setOpacity(self._alpha / 255.0)
            p.setBrush(QBrush(grad))
            p.drawRoundedRect(r, 14, 14)
        p.setOpacity(1.0)


class DragBar(QWidget):
    def __init__(self, title, win, height=46, accent=None):
        super().__init__(win)
        self._win = win
        self._drag_pos = None
        self.setFixedHeight(height)
        self.setObjectName("dragbar")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 2, 10, 2)
        lay.setSpacing(8)
        self._lbl = QLabel(title)
        lay.addWidget(self._lbl)
        lay.addStretch(1)
        self._boya()

    def _boya(self):
        """Zemin ve yazi rengini aktif temaya gore gunceller.

        Zemin tek parlak renk tutulur; yazi rengi zeminin parlakligina gore
        secilir. Boylece acik mavi uzerine beyaz yazi gibi okunmaz
        kombinler olusmaz.
        """
        acc = palette()["accent"]
        q = QColor(acc)
        parlaklik = (0.299 * q.red() + 0.587 * q.green()
                     + 0.114 * q.blue()) / 255.0
        baslik_renk = "#171002" if parlaklik > 0.58 else "#FFFFFF"
        if aktif_tema() == _3D_TEMA:
            t = palette()
            self.setStyleSheet(
                f"QWidget#dragbar {{"
                f" background: qlineargradient(x1:0,y1:0,x2:0,y2:1,"
                f" stop:0 {t['text']}, stop:0.2 {t['accent2']},"
                f" stop:0.55 {t['accent']}, stop:1 {t['list_sel']});"
                f" border-bottom: 2px solid {t['border']}; }}")
        else:
            self.setStyleSheet(
                f"QWidget#dragbar {{ background: {acc}; border: none; }}")
        self._lbl.setStyleSheet(
            f"font-size:24px;font-weight:bold;color:{baslik_renk};"
            "background:transparent;")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPos() - self._win.frameGeometry().topLeft()
            e.accept()

    def mouseMoveEvent(self, e):
        if self._drag_pos is not None and e.buttons() & Qt.LeftButton:
            self._win.move(e.globalPos() - self._drag_pos)
            e.accept()

    def mouseReleaseEvent(self, e):
        self._drag_pos = None
