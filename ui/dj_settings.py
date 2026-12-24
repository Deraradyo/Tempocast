from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QCheckBox, QGroupBox, QComboBox, QFormLayout, QScrollArea, QWidget,
    QMessageBox, QTextEdit, QApplication, QSpinBox, QFrame, QSizePolicy,
    QStackedWidget, QFileDialog,
)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import (QColor, QFont, QFontMetrics, QIcon, QPainter, QPixmap,
                         QLinearGradient, QPainterPath)

import os
import struct
import subprocess
import tempfile
import uuid

from core.dj_engine import DJEngine
from core.ai_service import ai_test_question, _gemini_test_key
from core.tts import generate_voice_anons
from core import lisans as lisans_mod
from ui.dj_theme import (
    _load_dj_config, _save_dj_config, theme_qss, palette, metin_rengi,
)


def _wav_kaydet(path, pcm, rate=44100, kanal=1, bite=16):
    data = b"".join(struct.pack("<h", s) for s in pcm)
    with open(path, "wb") as f:
        f.write(b"RIFF")
        f.write(struct.pack("<I", 36 + len(data)))
        f.write(b"WAVEfmt ")
        f.write(struct.pack("<IHHIIHH", 16, 1, kanal, rate,
                            rate * kanal * bite // 8, kanal * bite // 8, bite))
        f.write(b"data")
        f.write(struct.pack("<I", len(data)))
        f.write(data)


def _ses_cal(path):
    araci = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "$s = (New-Object Media.SoundPlayer('%s')); $s.PlaySync();" % path],
        creationflags=araci)


class _VoiceTestThread(QThread):

    done = pyqtSignal(object)

    def __init__(self, voice, api_key, metin):
        super().__init__()
        self._voice = voice
        self._api_key = api_key
        self._metin = metin

    def run(self):
        try:
            frames = generate_voice_anons(
                self._metin, voice=self._voice, api_key=self._api_key)
            if not frames:
                self.done.emit(
                    ("hata", "Seçili ses ile anons üretilemedi.\n"
                             "Başka bir ses (Emel/Ahmet) kullanılmadı; "
                             "anons atlandı.\n"
                             "(İnternet, API anahtarı veya canlı ses hatası "
                             "olabilir.)"))
                return
            wav = os.path.join(tempfile.gettempdir(),
                               "dj_anons_test_%s.wav" % uuid.uuid4().hex[:8])
            _wav_kaydet(wav, frames)
            try:
                _ses_cal(wav)
            finally:
                try:
                    os.remove(wav)
                except Exception:
                    pass
            self.done.emit(("ok", self._voice))
        except Exception as e:
            self.done.emit(("hata", str(e)))


class _AITestThread(QThread):

    done = pyqtSignal(object)

    def __init__(self, provider, api_key, model, base_url):
        super().__init__()
        self._provider = provider
        self._api_key = api_key
        self._model = model
        self._base_url = base_url

    def run(self):
        try:
            cevap = ai_test_question(
                self._provider, self._api_key, self._model, self._base_url)
            self.done.emit(("ok", cevap))
        except Exception as e:
            self.done.emit(("hata", str(e)))


_ARKA_PLAN_THREADLER = []


def _arka_plan_tut(thread):
    """Pencere kapansa bile çalışan arka plan iş parçacığını canlı tut."""
    if thread is None:
        return
    try:
        if not thread.isRunning():
            return
    except Exception:
        return
    _ARKA_PLAN_THREADLER.append(thread)

    def _bitir(t=thread):
        try:
            if t in _ARKA_PLAN_THREADLER:
                _ARKA_PLAN_THREADLER.remove(t)
        except Exception:
            pass

    try:
        thread.finished.connect(_bitir)
    except Exception:
        pass


_FIELD_SS = (
    "QLineEdit {{"
    "  font-size: 22px; font-weight: bold; color: #FFF4D6;"
    "  background-color: #211703; border: 2px solid #D4AF37;"
    "  border-radius: 22px; padding: 8px 18px; min-height: 34px;"
    "}}"
    "QLineEdit:focus {{ border: 2px solid #FFD86B; }}"
    "QLineEdit::placeholder {{ font-weight: normal; color: #D4AF37; }}"
)

_COMBO_SS = (
    "QComboBox {{"
    "  font-size: 22px; font-weight: bold; color: #FFF4D6;"
    "  background-color: #211703; border: 2px solid #D4AF37;"
    "  border-radius: 22px; padding: 8px 18px; min-height: 34px;"
    "}}"
    "QComboBox:focus {{ border: 2px solid #FFD86B; }}"
    "QComboBox::drop-down {{ border: none; width: 26px; padding-right: 6px; }}"
    "QComboBox::down-arrow {{ image: none; width: 0px; height: 0px; }}"
    "QComboBox QLineEdit {{"
    "  color: #FFF4D6; background-color: #211703; border: none;"
    "  font-size: 22px; font-weight: bold;"
    "}}"
    "QComboBox QAbstractItemView {{"
    "  font-size: 22px; color: #FFF4D6; background-color: #211703;"
    "  selection-background-color: #D4AF37; selection-color: #FFF4D6;"
    "  border: 1px solid #4A3507; border-radius: 8px;"
    "}}"
    "QComboBox QAbstractItemView::item {{ padding: 12px 18px; }}"
    "QComboBox QAbstractItemView::item:hover {{"
    "  background-color: #4A3507; color: #FFF4D6;"
    "}}"
    "QComboBox QAbstractItemView::item:disabled {{"
    "  color: #FFF4D6; background: #211703; font-weight: bold;"
    "}}"
)

_VOICE_COMBO_SS = (
    "QComboBox {{"
    "  font-size: 22px; font-weight: bold; color: #FFF4D6;"
    "  background-color: #211703; border: 2px solid {text_color};"
    "  border-radius: 22px; padding: 8px 18px; min-height: 34px;"
    "}}"
    "QComboBox:focus {{ border: 2px solid #FFD86B; }}"
    "QComboBox::drop-down {{ border: none; width: 26px; padding-right: 6px; }}"
    "QComboBox::down-arrow {{ image: none; width: 0px; height: 0px; }}"
    "QComboBox QAbstractItemView {{"
    "  font-size: 22px; font-weight: bold; color: #FFF4D6;"
    "  background-color: #211703; border: 1px solid #4A3507;"
    "  border-radius: 8px;"
    "}}"
    "QComboBox QAbstractItemView::item {{ padding: 12px 18px; }}"
    "QComboBox QAbstractItemView::item:hover {{"
    "  background-color: #4A3507;"
    "}}"
)

_VOICE_COLORS = {
    "emel": "#4A3507",
    "ahmet": "#B8860B",
    "mert": "#D4AF37",
    "selin": "#D4AF37",
    "kaan": "#D4AF37",
    "baran": "#D4AF37",
    "ece": "#D4AF37",
    "zeynep": "#D4AF37",
    "emre": "#D4AF37",
    "melis": "#D4AF37",
}

_VOICE_OPTIONS = [
    ("emel", "Emel (Kadın DJ)"),
    ("ahmet", "Ahmet (Erkek DJ)"),
    ("mert", "Canlı: Mert (Jarvis Sesi)"),
    ("selin", "Canlı: Selin"),
    ("kaan", "Canlı: Kaan"),
    ("baran", "Canlı: Baran"),
    ("ece", "Canlı: Ece"),
    ("zeynep", "Canlı: Zeynep"),
    ("emre", "Canlı: Emre"),
    ("melis", "Canlı: Melis"),
]


def _voice_swatch(color_hex, size=14):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color_hex))
    p.drawEllipse(0, 0, size, size)
    p.end()
    return pm

_CHK_SS = (
    "QCheckBox {"
    "  font-size: 22px; font-weight: bold; color: #FFF4D6;"
    "  spacing: 10px; min-height: 32px;"
    "}"
)

_GRP_SS = (
    "QGroupBox {{"
    "  font-size: 27px; font-weight: bold; color: #E8892B;"
    "  background-color: #D4AF37; border: 2px solid #F3D27A;"
    "  border-radius: 16px;"
    "  margin-top: 20px; padding: 38px 24px 24px 24px;"
    "}}"
    "QGroupBox::title {{"
    "  subcontrol-origin: margin; subcontrol-position: top left;"
    "  padding: 8px 22px; left: 20px;"
    "  background-color: #D4AF37;"
    "}}"
)

_LABEL_SS = (
    "font-size: 22px; font-weight: bold; color: #FFF4D6;"
)

_BTN_SS = (
    "QPushButton {{ font-size: 22px; font-weight: bold;"
    " border-radius: 12px; padding: 12px 34px; min-height: 46px; }}"
)

_INFO_SS = (
    "font-size: 22px; font-weight: bold; color: #FFF4D6; background: #211703;"
    " border: 2px solid #D4AF37; border-radius: 12px; padding: 12px 16px;"
)

_INFO_MONO_SS = (
    "font-size: 22px; font-family: Consolas; font-weight: bold; color: #FFF4D6;"
    " background: #211703; border: 2px solid #D4AF37; border-radius: 12px;"
    " padding: 12px 16px;"
)

_INFO_MUTE_SS = "font-size: 22px; font-weight: bold; color: #FFF4D6;"


class _ResimDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)

    def paintEvent(self, ev):
        p = QPainter(self)
        r = self.rect()
        p.fillRect(r, QColor(palette()["list_bg"]))
        p.end()
        super().paintEvent(ev)

    def _kart(self, baslik, alt_metin=None):
        kart = QFrame()
        kart.setObjectName("modcard")
        kart.setStyleSheet(_MOD_CARD_SS)
        kv = QVBoxLayout(kart)
        kv.setContentsMargins(20, 16, 20, 20)
        kv.setSpacing(14)
        if baslik:
            hd = QHBoxLayout()
            hd.setSpacing(10)
            dot = QFrame()
            dot.setFixedSize(8, 8)
            dot.setStyleSheet("background:%s; border-radius:4px; border:none;"
                              % palette()["accent"])
            hd.addWidget(dot)
            t = QLabel(baslik)
            t.setStyleSheet(_MOD_SECT_SS)
            hd.addWidget(t)
            hd.addStretch(1)
            if alt_metin:
                a = QLabel(alt_metin)
                a.setStyleSheet("font-size: 14px; font-weight: 600; color: %s;"
                                % palette()["sub"])
                hd.addWidget(a)
            kv.addLayout(hd)
        return kart, kv

    def _kutulari_sigdir(self):
        for w in self.findChildren(QWidget):
            if isinstance(w, (QComboBox, QCheckBox, QLineEdit, QSpinBox)):
                if w.minimumWidth() < 120:
                    w.setMinimumWidth(120)
                w.setSizePolicy(QSizePolicy.Expanding,
                                w.sizePolicy().verticalPolicy())


_SPIN_SS = (
    "QSpinBox {{"
    "  font-size: 22px; font-weight: bold; color: #FFF4D6;"
    "  background-color: #211703; border: 2px solid #B8860B;"
    "  border-radius: 22px; padding: 4px 16px; min-height: 32px;"
    "}}"
    "QSpinBox:focus {{ border: 2px solid #5BD6A0; }}"
    "QSpinBox::up-button, QSpinBox::down-button {{"
    "  background-color: #4A3507; border: none; width: 18px;"
    "  border-radius: 10px; margin: 2px 4px 2px 2px;"
    "}}"
)

_MOD_CARD_SS = (
    "QFrame#modcard {"
    "  background-color: rgba(33, 23, 3, 205);"
    "  border: 1px solid #4A3507;"
    "  border-radius: 14px;"
    "}"
)

_MOD_SECT_SS = (
    "font-size: 16px; font-weight: 700; color: #F3D27A;"
    " padding-left: 2px;"
)

_MOD_LABEL_SS = (
    "font-size: 18px; font-weight: 700; color: #F3D27A;"
)

_MOD_EDIT_META = (
    "QLineEdit {"
    "  font-size: 19px; color: #FFFFFF; font-weight: 700;"
    "  background-color: #211703;"
    "  border: 1px solid #4A3507; border-radius: 10px;"
    "  padding: 0 16px; min-height: 46px;"
    "  selection-background-color: #8A6512; selection-color: #FFFFFF;"
    "}"
    "QLineEdit:hover { border-color: #B8860B; }"
    "QLineEdit:focus { border-color: #D4AF37; background-color: #211703; }"
    "QLineEdit:disabled { color: #D4AF37; background-color: #0D0901; }"
    "QLineEdit::placeholder { color: #D4AF37; font-weight: 400; }"
    "QTextEdit {"
    "  font-size: 19px; color: #FFFFFF; font-weight: 700;"
    "  background-color: #211703;"
    "  border: 1px solid #4A3507; border-radius: 10px;"
    "  padding: 12px 16px;"
    "  selection-background-color: #8A6512; selection-color: #FFFFFF;"
    "}"
    "QTextEdit:hover { border-color: #B8860B; }"
    "QTextEdit:focus { border-color: #D4AF37; background-color: #211703; }"
    "QTextEdit::placeholder { color: #D4AF37; font-weight: 400; }"
    "QSpinBox {"
    "  font-size: 19px; color: #FFFFFF; font-weight: 700;"
    "  background-color: #211703;"
    "  border: 1px solid #4A3507; border-radius: 10px;"
    "  padding: 0 8px; min-height: 46px;"
    "  selection-background-color: #8A6512; selection-color: #FFFFFF;"
    "}"
    "QSpinBox:focus { border-color: #D4AF37; }"
    "QSpinBox::up-button, QSpinBox::down-button {"
    "  background-color: #4A3507; border: none; width: 22px;"
    "  border-radius: 6px; margin: 3px;"
    "}"
)

_MOD_FIELD_SS = _MOD_EDIT_META

_MOD_COMBO_SS = (
    "QComboBox {{"
    "  font-size: 19px; color: #FFF4D6;"
    "  background-color: #211703;"
    "  border: 1px solid #4A3507; border-radius: 10px;"
    "  padding: 0 36px 0 16px; min-height: 46px;"
    "}}"
    "QComboBox:hover {{ border-color: #B8860B; }}"
    "QComboBox:focus {{ border-color: #D4AF37; }}"
    "QComboBox::drop-down {{ border: none; width: 32px; }}"
    "QComboBox::down-arrow {{ image: url(\"{arrow}\"); width: 14px; height: 14px; }}"
    "QComboBox QLineEdit {{"
    "  font-size: 19px; color: #FFF4D6; background: transparent; border: none;"
    "}}"
    "QComboBox QAbstractItemView {{"
    "  font-size: 17px; color: #FFF4D6; background-color: #211703;"
    "  border: 1px solid #4A3507; border-radius: 8px;"
    "  padding: 6px; outline: none;"
    "}}"
    "QComboBox QAbstractItemView::item {{ padding: 12px 16px; border-radius: 6px; }}"
    "QComboBox QAbstractItemView::item:hover {{ background-color: #4A3507; }}"
    "QComboBox QAbstractItemView::item:selected {{ background-color: #D4AF37; }}"
    "QComboBox QAbstractItemView::item:disabled {{ color: #D4AF37; background: transparent; }}"
)

_MOD_VOICE_COMBO_SS = (
    "QComboBox {{"
    "  font-size: 19px; color: #FFF4D6;"
    "  background-color: #211703;"
    "  border: 1px solid {text_color}; border-radius: 10px;"
    "  padding: 0 36px 0 16px; min-height: 46px;"
    "}}"
    "QComboBox:hover {{ border-color: #D4AF37; }}"
    "QComboBox::drop-down {{ border: none; width: 32px; }}"
    "QComboBox::down-arrow {{ image: url(\"{arrow}\"); width: 14px; height: 14px; }}"
    "QComboBox QAbstractItemView {{"
    "  font-size: 17px; color: #FFF4D6; background-color: #211703;"
    "  border: 1px solid #4A3507; border-radius: 8px; padding: 6px;"
    "}}"
    "QComboBox QAbstractItemView::item {{ padding: 12px 16px; border-radius: 6px; }}"
    "QComboBox QAbstractItemView::item:hover {{ background-color: #4A3507; }}"
    "QComboBox QAbstractItemView::item:selected {{ background-color: #D4AF37; }}"
)

_MOD_CHK_SS = (
    "QCheckBox {"
    "  font-size: 17px; font-weight: 700; color: #FFF4D6; spacing: 12px;"
    "}"
    "QCheckBox:hover { color: #FFF4D6; }"
)

_MOD_BTN_SS = (
    "QPushButton { font-size: 19px; font-weight: 800;"
    "  border-radius: 10px; padding: 0 14px; min-height: 48px; }"
)

_MOD_GHOST_SS = (
    "QPushButton { font-size: 19px; font-weight: 800; color: #FFF4D6;"
    "  background: transparent; border: 1px solid #B8860B;"
    "  border-radius: 10px; padding: 0 14px; min-height: 48px; }"
    "QPushButton:hover { background: #211703; border-color: #B8860B; }"
)

_MOD_STATUS_SS = (
    "font-size: 17px; font-weight: 700; color: #F3D27A;"
    " background: rgba(74, 53, 7, 220); border: 1px solid #4A3507;"
    " border-radius: 12px; padding: 12px 18px;"
)

_MOD_INFO_SS = (
    "font-size: 17px; font-weight: 600; color: #F3D27A;"
    " line-height: 150%;"
)

_combo_arrow_data = None


def _combo_arrow_path():
    global _combo_arrow_data
    if _combo_arrow_data is not None:
        return _combo_arrow_data
    _combo_arrow_data = ""
    try:
        pm = QPixmap(14, 14)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#D4AF37"))
        path = QPainterPath()
        path.moveTo(2.5, 5)
        path.lineTo(11.5, 5)
        path.lineTo(7, 10.5)
        path.closeSubpath()
        p.drawPath(path)
        p.end()
        fp = os.path.join(tempfile.gettempdir(), "dj_mod_arrow.png")
        ok = pm.save(fp, "PNG")
        if ok and os.path.exists(fp):
            _combo_arrow_data = fp.replace("\\", "/")
    except Exception:
        _combo_arrow_data = ""
    return _combo_arrow_data


class _LisansDogrulaThread(QThread):
    sonuc = pyqtSignal(object)

    def run(self):
        self.sonuc.emit(lisans_mod.sunucu_dogrula())


class DjSettingsDialog(_ResimDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("DJ Yayin Ayarlari")
        try:
            from core.ekran_yardimi import boyut_ayarla
            _w, _h = boyut_ayarla((860, 760))
            self.setMinimumSize(min(760, _w), min(560, _h))
            self.resize(_w, _h)
        except Exception:
            self.setMinimumSize(760, 560)
            self.resize(860, 760)
        self.setStyleSheet(theme_qss())

        cfg = _load_dj_config()

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 24)
        root.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(12)
        bar = QFrame()
        bar.setFixedSize(5, 44)
        bar.setStyleSheet("background:#D4AF37; border-radius:3px; border:none;")
        head.addWidget(bar)
        tbox = QVBoxLayout()
        tbox.setSpacing(2)
        title = QLabel("DJ Yayin Ayarlari")
        title.setStyleSheet(
            "font-size: 26px; font-weight: 800; color: #FFF4D6; padding: 0;")
        tbox.addWidget(title)
        head.addLayout(tbox)
        head.addStretch(1)
        self.lisans_btn = QPushButton("LISANS BILGILERI")
        self.lisans_btn.setMinimumWidth(200)
        self.lisans_btn.setCursor(Qt.PointingHandCursor)
        self.lisans_btn.setStyleSheet(
            _MOD_BTN_SS +
            "QPushButton { background: #D4AF37; color: %s;"
            " border: 1px solid #D4AF37; }"
            "QPushButton:hover { background: #D4AF37; }"
            % metin_rengi("#D4AF37"))
        self.lisans_btn.setToolTip(
            "Lisans bilgilerini ayri pencerede gosterir / dogrular")
        self.lisans_btn.clicked.connect(self._on_lisans_bilgi)
        head.addWidget(self.lisans_btn)
        root.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            "QScrollArea { border: none; background: transparent; }"
            "QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }"
            "QScrollBar::handle:vertical { background: #4A3507;"
            " border-radius: 5px; min-height: 30px; }"
            "QScrollBar::handle:vertical:hover { background: #B8860B; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {"
            " background: transparent; }")
        self._scroll = scroll
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        cl = QVBoxLayout(container)
        cl.setContentsMargins(0, 0, 8, 0)
        cl.setSpacing(14)
        self._scroll_container = container

        kart, kv = self._kart("BAGLANTI", "Icecast2 / Shoutcast sunucu bilgileri")
        g = QFormLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(12)
        g.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.type_combo = QComboBox()
        self.type_combo.setStyleSheet(
            _MOD_COMBO_SS.format(arrow=_combo_arrow_path()))
        self.type_combo.setMinimumHeight(46)
        self.type_combo.addItem("Icecast2", "icecast")
        self.type_combo.addItem("SHOUTcast v1", "shoutcast")
        self.type_combo.addItem("SHOUTcast v2 (tek port)", "shoutcast2")
        self.type_combo.setToolTip(
            "Icecast2: baglanti portu + /mount kullanir.\n"
            "SHOUTcast v1: kaynak portu = port + 1\n"
            "SHOUTcast v2 (tek port): ayni port")

        self.host_edit = QLineEdit()
        self.host_edit.setPlaceholderText("orn: 82.1.20.5")
        self.host_edit.setStyleSheet(_MOD_FIELD_SS)
        self.port_edit = QLineEdit()
        self.port_edit.setPlaceholderText("8000")
        self.port_edit.setStyleSheet(_MOD_FIELD_SS)
        self.pass_edit = QLineEdit()
        self.pass_edit.setPlaceholderText("yayin sifresi")
        self.pass_edit.setEchoMode(QLineEdit.Password)
        self.pass_edit.setStyleSheet(_MOD_FIELD_SS)
        self.mount_edit = QLineEdit()
        self.mount_edit.setPlaceholderText("/live")
        self.mount_edit.setStyleSheet(_MOD_FIELD_SS)
        self.djname_edit = QLineEdit()
        self.djname_edit.setPlaceholderText("DJ adi")
        self.djname_edit.setStyleSheet(_MOD_FIELD_SS)
        self.slogan_edit = QLineEdit()
        self.slogan_edit.setPlaceholderText("Slogan / aciklama")
        self.slogan_edit.setStyleSheet(_MOD_FIELD_SS)

        self.eglence_aktif_cb = QCheckBox("Eglence bot aktif")
        self.eglence_aktif_cb.setStyleSheet(_MOD_CHK_SS)
        self.eglence_aktif_cb.setChecked(True)
        self.eglence_aktif_cb.setToolTip(
            "Isaretliyse !soz ve !kismet komutlari calisir. "
            "Isaretli degilse eglence botu durur.")

        self.eglence_sahip_edit = QLineEdit()
        self.eglence_sahip_edit.setPlaceholderText("Bot sahibi nick")
        self.eglence_sahip_edit.setStyleSheet(_MOD_FIELD_SS)
        self.eglence_sahip_edit.setToolTip(
            "Sadece bu nick !sil No:<no> ile baska kullaniciyin sozunu silebilir.")

        for lbl, w in [
            ("Sunucu Turu", self.type_combo),
            ("Radyo IP", self.host_edit),
            ("Port", self.port_edit),
            ("Yayin Sifresi", self.pass_edit),
            ("Mount", self.mount_edit),
            ("DJ Adi", self.djname_edit),
            ("Slogan", self.slogan_edit),
        ]:
            ll = QLabel(lbl)
            ll.setStyleSheet(_MOD_LABEL_SS)
            g.addRow(ll, w)

        self.auto_check = QCheckBox(
            "Oto-baglan (5 sn) - sunucu keserse tekrar baglan")
        self.auto_check.setStyleSheet(_MOD_CHK_SS)

        g.addRow("", self.eglence_aktif_cb)
        _lbl_eglence_sahip = QLabel("Eglence Sahip Nick")
        _lbl_eglence_sahip.setStyleSheet(_MOD_LABEL_SS)
        g.addRow(_lbl_eglence_sahip, self.eglence_sahip_edit)

        self.mic_combo = QComboBox()
        self.mic_combo.setStyleSheet(
            _MOD_COMBO_SS.format(arrow=_combo_arrow_path()))
        self.mic_combo.setMinimumHeight(46)
        self.mic_combo.setMaximumWidth(560)
        self.mic_combo.addItem("Sistem varsayilani", None)
        try:
            for idx, name in DJEngine(None).list_input_devices():
                self.mic_combo.addItem(f"{idx}: {name}", idx)
        except Exception:
            pass

        ml = QLabel("Mikrofon Cihazi")
        ml.setStyleSheet(_MOD_LABEL_SS)
        g.addRow(ml, self.mic_combo)
        g.addRow("", self.auto_check)
        kv.addLayout(g)
        cl.addWidget(kart)

        dev_kart, dv = self._kart("CIHAZ", "Kulaklik & bluetooth cikisi")
        d = QFormLayout()
        d.setHorizontalSpacing(16)
        d.setVerticalSpacing(12)
        d.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.output_combo = QComboBox()
        self.output_combo.setStyleSheet(
            _MOD_COMBO_SS.format(arrow=_combo_arrow_path()))
        self.output_combo.setMinimumHeight(46)
        self.output_combo.setMaximumWidth(560)
        self.output_combo.addItem(
            "Otomatik - Windows varsayilani (kulaklik/hoparlor)", None)
        self.output_combo.setCurrentIndex(0)
        self.output_combo.setEnabled(False)
        self.output_combo.setToolTip(
            "Cikis cihazi config'e kaydedilmez. cikis.py her aciliste ve "
            "kulaklik tak/cikar oldugunda Windows'un varsayilan cihazini "
            "otomatik kullanir.")

        self.bt_check = QCheckBox(
            "Bluetooth kulaklik varsa otomatik ona yonlen")
        self.bt_check.setStyleSheet(_MOD_CHK_SS)
        self.bt_check.setToolTip(
            "Etkinse: bagli bir Bluetooth kulaklik/headset algilandiginda "
            "ses otomatik oraya gider; kulaklik bagli degilse sistem "
            "varsayilani/ustte sectiginiz cihaz kullanilir.")

        ol = QLabel("Cikis Cihazi")
        ol.setStyleSheet(_MOD_LABEL_SS)
        d.addRow(ol, self.output_combo)
        d.addRow("", self.bt_check)
        dv.addLayout(d)
        cl.addWidget(dev_kart)

        ind_kart, iv = self._kart(
            "INDIRME", "YouTube dogrulamasi ve SoundCloud yedegi")
        ind = QFormLayout()
        ind.setHorizontalSpacing(16)
        ind.setVerticalSpacing(12)
        ind.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.cerez_edit = QLineEdit()
        self.cerez_edit.setReadOnly(True)
        self.cerez_edit.setPlaceholderText(
            "Otomatik: tarayici cerezleri (Edge/Chrome/Firefox) denenir")
        self.cerez_edit.setStyleSheet(_MOD_FIELD_SS)

        self.cerez_btn = QPushButton("COOKIES.TXT SEC")
        self.cerez_btn.setStyleSheet(_MOD_GHOST_SS)
        self.cerez_btn.setCursor(Qt.PointingHandCursor)
        self.cerez_btn.setToolTip(
            "YouTube'da oturum actiginiz tarayicidan disa aktardiginiz "
            "cookies.txt dosyasini secin. Dosya programin veri klasorune "
            "kopyalanir ve indirmelerde kullanilir.")
        self.cerez_btn.clicked.connect(self._cerez_sec)

        self.cerez_temiz_btn = QPushButton("TEMIZLE")
        self.cerez_temiz_btn.setStyleSheet(_MOD_GHOST_SS)
        self.cerez_temiz_btn.setCursor(Qt.PointingHandCursor)
        self.cerez_temiz_btn.setToolTip(
            "Kayitli cookies.txt dosyasini kaldirir; tarayici cerezleri "
            "otomatik denenmeye devam eder.")
        self.cerez_temiz_btn.clicked.connect(self._cerez_sil)

        cerez_satir = QHBoxLayout()
        cerez_satir.setSpacing(10)
        cerez_satir.addWidget(self.cerez_edit, 1)
        cerez_satir.addWidget(self.cerez_btn)
        cerez_satir.addWidget(self.cerez_temiz_btn)

        self.cerez_durum = QLabel("")
        self.cerez_durum.setWordWrap(True)
        self.cerez_durum.setStyleSheet(
            "color:#D3AE55; font-size:13px; background:transparent;")

        cl_lbl = QLabel("YouTube Cerez Dosyasi")
        cl_lbl.setStyleSheet(_MOD_LABEL_SS)
        ind.addRow(cl_lbl, cerez_satir)
        ind.addRow("", self.cerez_durum)
        iv.addLayout(ind)
        cl.addWidget(ind_kart)

        cl.addStretch(1)

        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        btns = QHBoxLayout()
        btns.setSpacing(12)
        save_btn = QPushButton("KAYDET")
        save_btn.setObjectName("greenBtn")
        save_btn.setMinimumWidth(160)
        save_btn.setStyleSheet(
            _MOD_BTN_SS +
            "QPushButton { background: #5BD6A0; color: %s;"
            " border: 1px solid #2E7D5B; }"
            "QPushButton:hover { background: #5BD6A0; }"
            % metin_rengi("#5BD6A0"))
        save_btn.clicked.connect(self._on_save)
        cancel_btn = QPushButton("IPTAL")
        cancel_btn.setMinimumWidth(120)
        cancel_btn.setStyleSheet(_MOD_GHOST_SS)
        cancel_btn.clicked.connect(self.reject)
        btns.addWidget(cancel_btn, 1)
        btns.addStretch(3)
        btns.addWidget(save_btn, 2)
        root.addLayout(btns)

        srv_type = str(cfg.get("server_type", "icecast")).lower()
        if srv_type == "shoutcast":
            self.type_combo.setCurrentIndex(1)
        elif srv_type == "shoutcast2":
            self.type_combo.setCurrentIndex(2)
        else:
            self.type_combo.setCurrentIndex(0)
        self.host_edit.setText(cfg.get("host", ""))
        self.port_edit.setText(str(cfg.get("port", "") or ""))
        self.pass_edit.setText(cfg.get("password", ""))
        self.mount_edit.setText(cfg.get("mount", "") or "")
        self.djname_edit.setText(cfg.get("dj_name", ""))
        self.slogan_edit.setText(cfg.get("slogan", ""))
        self.eglence_aktif_cb.setChecked(bool(cfg.get("eglence_aktif", True)))
        self.eglence_sahip_edit.setText(str(cfg.get("eglence_sahip", "") or ""))
        self.auto_check.setChecked(cfg.get("auto_reconnect", False))
        saved_mic = cfg.get("mic_device")
        for i in range(self.mic_combo.count()):
            if self.mic_combo.itemData(i) == saved_mic:
                self.mic_combo.setCurrentIndex(i)
                break
        self.output_combo.setCurrentIndex(0)
        self.bt_check.setChecked(cfg.get("bt_headset_auto", True))
        self._kutulari_sigdir()
        self._cerez_guncelle()

    def _cerez_guncelle(self):
        try:
            from core.song_downloader import cerez_dosyasi
            yol = cerez_dosyasi() or ""
        except Exception:
            yol = ""
        self._cerez_yolu = yol
        self.cerez_edit.setText(yol)
        if yol:
            self.cerez_durum.setText(
                "Cerez dosyasi hazir. YouTube bot dogrulamasi asilirken bu "
                "dosya kullanilir.")
        else:
            self.cerez_durum.setText(
                "Cerez secilmedi. Tarayici cerezleri otomatik denenir; "
                "YouTube olmazsa SoundCloud yedegi devreye girer.")

    def _cerez_sec(self):
        dosya, _ = QFileDialog.getOpenFileName(
            self, "YouTube cookies.txt dosyasi sec", "",
            "Cerez dosyasi (*.txt);;Tum dosyalar (*)")
        if not dosya:
            return
        try:
            import shutil
            from core.app_paths import data_dir
            hedef = os.path.join(data_dir(), "cookies.txt")
            shutil.copyfile(dosya, hedef)
            self._cerez_yolu = hedef
            self.cerez_edit.setText(hedef)
            self.cerez_durum.setText(
                "Cerez dosyasi kaydedildi; indirmelerde kullanilacak.")
            _save_dj_config({"youtube_cookies": hedef})
        except Exception as exc:
            QMessageBox.warning(
                self, "Cerez Hatasi",
                "Cerez dosyasi kopyalanamadi:\n%s" % exc)

    def _cerez_sil(self):
        self._cerez_yolu = ""
        self.cerez_edit.setText("")
        self.cerez_durum.setText(
            "Cerez dosyasi kaldirildi. Tarayici cerezleri otomatik denenir.")
        try:
            from core.app_paths import data_dir
            for ad in ("cookies.txt", "cerez.txt"):
                yol = os.path.join(data_dir(), ad)
                if os.path.isfile(yol):
                    os.remove(yol)
        except Exception:
            pass
        try:
            _save_dj_config({"youtube_cookies": ""})
        except Exception:
            pass

    def _on_lisans_bilgi(self):
        dlg = LisansBilgiDialog(self)
        dlg.exec_()

    def _values(self):
        return {
            "server_type": self.type_combo.currentData() or "icecast",
            "host": self.host_edit.text().strip(),
            "port": self.port_edit.text().strip(),
            "password": self.pass_edit.text(),
            "mount": self.mount_edit.text().strip(),
            "dj_name": self.djname_edit.text().strip(),
            "slogan": self.slogan_edit.text().strip(),
            "eglence_aktif": self.eglence_aktif_cb.isChecked(),
            "eglence_sahip": self.eglence_sahip_edit.text().strip(),
            "auto_reconnect": self.auto_check.isChecked(),
            "mic_device": self.mic_combo.currentData(),
            "bt_headset_auto": self.bt_check.isChecked(),
            "youtube_cookies": getattr(self, "_cerez_yolu", ""),
        }

    def _on_save(self):
        _save_dj_config(self._values())
        self.accept()

    def saved_values(self):
        return self._values()


class LisansBilgiDialog(QDialog):

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Lisans Bilgileri")
        try:
            from core.ekran_yardimi import boyut_ayarla
            _w, _h = boyut_ayarla((560, 470))
            self.setMinimumSize(min(520, _w), min(430, _h))
            self.resize(_w, _h)
        except Exception:
            self.setMinimumSize(520, 430)
            self.resize(560, 470)
        self.setStyleSheet(theme_qss())

        k = lisans_mod.kayitli()

        root = QVBoxLayout(self)
        root.setContentsMargins(30, 24, 30, 24)
        root.setSpacing(16)

        title = QLabel("Hosgeldiniz 👋")
        title.setStyleSheet(
            f"font-size: 30px; font-weight: bold; color: {palette()['accent']};")
        root.addWidget(title)

        grp = QGroupBox("Lisans Bilgileri")
        grp.setStyleSheet(_GRP_SS)
        g = QFormLayout(grp)
        g.setHorizontalSpacing(18)
        g.setVerticalSpacing(12)
        g.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self._lg_welcome = QLabel("Hosgeldiniz, DJ!")
        self._lg_welcome.setStyleSheet(_LABEL_SS)
        g.addRow(self._lg_welcome)

        self._lg_no = QLabel(k.get("lisans_no", "-") or "-")
        self._lg_no.setStyleSheet(_INFO_MONO_SS)
        g.addRow("Lisans Anahtari:", self._lg_no)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self._lg_btn = QPushButton("LISANSI DOGRULA")
        self._lg_btn.setMinimumHeight(40)
        self._lg_btn.setCursor(Qt.PointingHandCursor)
        self._lg_btn.setStyleSheet(
            _BTN_SS +
            "QPushButton { background-color: #4A3507; color: white;"
            " border: 2px solid #4A3507; }"
            "QPushButton:hover { background-color: #4A3507; }")
        self._lg_btn.clicked.connect(self._on_lisans_dogrula)
        btn_row.addWidget(self._lg_btn)
        btn_row.addStretch(1)

        self._lg_durum = QLabel(
            "GitHub k55.txt uzerinden lisans dogrulamasi icin tiklayin.")
        self._lg_durum.setWordWrap(True)
        self._lg_durum.setStyleSheet(_INFO_MUTE_SS)

        drow = QHBoxLayout()
        drow.setSpacing(16)
        drow.addLayout(btn_row, 1)
        drow.addWidget(self._lg_durum, 1)
        g.addRow(drow)

        root.addWidget(grp)

        kapat = QPushButton("KAPAT")
        kapat.setMinimumHeight(44)
        kapat.setMinimumWidth(160)
        kapat.setStyleSheet(
            _BTN_SS +
            "QPushButton { background-color: #E8892B; color: %s;"
            " border: 2px solid #E8892B; }"
            "QPushButton:hover { background-color: #E8892B; }"
            % metin_rengi("#E8892B"))
        kapat.clicked.connect(self.accept)
        root.addWidget(kapat, 0, Qt.AlignRight)

    def _on_lisans_dogrula(self):
        self._lg_btn.setDisabled(True)
        self._lg_durum.setText("GitHub k55.txt uzerinden dogrulaniyor...")
        self._lg_durum.setStyleSheet(
            "font-size: 22px; color: %s;" % palette()["accent"])
        QApplication.processEvents()
        self._lg_t = _LisansDogrulaThread(self)
        self._lg_t.sonuc.connect(self._lisans_dondu)
        self._lg_t.start()

    def _lisans_dondu(self, sonuc):
        self._lg_btn.setDisabled(False)
        kayit, hata = sonuc
        if kayit:
            self._guncelle_lisans_bilgi(kayit)
            self._lg_durum.setText("Lisans gecerli \u2713 (k55.txt ile eslesdi)")
            self._lg_durum.setStyleSheet(
                "font-size: 22px; color: %s;" % palette()["green"])
        else:
            self._lg_durum.setText("Lisans gecersiz: %s" % (hata or "bilinmiyor"))
            self._lg_durum.setStyleSheet(
                "font-size: 22px; color: %s;" % palette()["danger"])

    def _guncelle_lisans_bilgi(self, kayit):
        self._lg_no.setText(kayit.get("lisans_no", "-") or "-")


class _OkeyCaptchaFetchThread(QThread):
    hazir = pyqtSignal(object)
    hata = pyqtSignal(str)

    def __init__(self, site_name=None):
        super().__init__()
        self.site_name = site_name

    def run(self):
        try:
            from core.okey_auth import OkeyAuthSession
            s = OkeyAuthSession(site_name=self.site_name)
            s.fetch_captcha()
            self.hazir.emit(s)
        except Exception as e:
            self.hata.emit(str(e))


class _OkeyLoginThread(QThread):
    tamam = pyqtSignal(object)
    hata = pyqtSignal(str)

    def __init__(self, session, nick, sifre, kod):
        super().__init__()
        self.session = session
        self.nick = nick
        self.sifre = sifre
        self.kod = kod

    def run(self):
        try:
            veri = self.session.login(self.nick, self.sifre, self.kod)
            self.tamam.emit(veri)
        except Exception as e:
            self.hata.emit(str(e))


_OKEY_THREADLAR = set()


def _okey_thread_tut(thread):
    _OKEY_THREADLAR.add(thread)
    thread.finished.connect(lambda t=thread: _OKEY_THREADLAR.discard(t))


class OkeyCaptchaDialog(QDialog):

    def __init__(self, nick, sifre, parent=None, site_name=None):
        super().__init__(parent)
        self.setWindowTitle("Okey Girisi - Guvenlik Kodu")
        self.setMinimumWidth(460)
        self.setStyleSheet(theme_qss())
        self.hash = ""
        self.nick = str(nick or "").strip()
        self.sifre = str(sifre or "")
        self.site_name = str(site_name or "").strip() or "hayatokey.com"
        self._session = None
        self._bekleyen = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 20)
        root.setSpacing(12)

        baslik = QLabel("GUVENLIK KODU")
        baslik.setStyleSheet(
            "font-size:22px;font-weight:800;color:#F3D27A;")
        root.addWidget(baslik)

        bilgi = QLabel(
            "Asagidaki resimdeki 2 haneli kodu yazin. Kod dogruysa hesabin "
            "Okey girisi icin gereken hash alinir.")
        bilgi.setStyleSheet(_MOD_INFO_SS)
        bilgi.setWordWrap(True)
        root.addWidget(bilgi)

        self.image_lbl = QLabel("Yukleniyor...")
        self.image_lbl.setAlignment(Qt.AlignCenter)
        self.image_lbl.setFixedHeight(120)
        self.image_lbl.setStyleSheet(
            "background:#211703;border:1px solid #4A3507;border-radius:10px;"
            "color:#D4AF37;font-size:15px;")
        root.addWidget(self.image_lbl)

        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText("Guvenlik kodu")
        self.code_edit.setStyleSheet(_MOD_FIELD_SS)
        self.code_edit.setMaxLength(6)
        self.code_edit.returnPressed.connect(self._giris_yap)
        root.addWidget(self.code_edit)

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet(_MOD_STATUS_SS)
        self.status_lbl.setWordWrap(True)
        root.addWidget(self.status_lbl)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        self.yenile_btn = QPushButton("YENILE")
        self.yenile_btn.setStyleSheet(_MOD_GHOST_SS)
        self.yenile_btn.clicked.connect(lambda: self._yenile())
        self.giris_btn = QPushButton("GIRIS")
        self.giris_btn.setStyleSheet(
            _MOD_BTN_SS +
            "QPushButton{background:#D4AF37;color:%s;"
            "border:1px solid #4A3507;}"
            "QPushButton:hover{background:#D4AF37;}"
            "QPushButton:disabled{background:#4A3507;color:#D4AF37;"
            "border-color:#4A3507;}" % metin_rengi("#D4AF37"))
        self.giris_btn.clicked.connect(self._giris_yap)
        iptal = QPushButton("IPTAL")
        iptal.setStyleSheet(_MOD_GHOST_SS)
        iptal.clicked.connect(self.reject)
        btns.addWidget(iptal)
        btns.addStretch(1)
        btns.addWidget(self.yenile_btn)
        btns.addWidget(self.giris_btn)
        root.addLayout(btns)

        self._yenile()

    def _yenile(self):
        self.code_edit.clear()
        self._session = None
        self.giris_btn.setEnabled(False)
        self.yenile_btn.setEnabled(True)
        self.image_lbl.setText("Guvenlik kodu yukleniyor...")
        self.status_lbl.setText("Lutfen bekleyin...")
        t = _OkeyCaptchaFetchThread(site_name=self.site_name)
        t.hazir.connect(self._captcha_hazir)
        t.hata.connect(self._captcha_hata)
        _okey_thread_tut(t)
        t.start()

    def _captcha_hazir(self, session):
        self._session = session
        pm = QPixmap()
        try:
            pm.loadFromData(session.captcha_png)
        except Exception:
            pm = QPixmap()
        if pm.isNull():
            self.image_lbl.setText("Resim cozulemedi - YENILE'ye basin.")
            self.status_lbl.setText(self._bekleyen or "Resim yuklenemedi.")
            self._bekleyen = ""
            return
        self.image_lbl.setPixmap(pm.scaled(
            270, 118, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.giris_btn.setEnabled(True)
        if self._bekleyen:
            self.status_lbl.setText(self._bekleyen)
            self._bekleyen = ""
        else:
            self.status_lbl.setText("Resimdeki kodu yazin.")
        self.code_edit.setFocus()

    def _captcha_hata(self, msg):
        self.image_lbl.setText("Guvenlik kodu alinamadi.")
        self.status_lbl.setText("HATA: " + str(msg))
        self.yenile_btn.setEnabled(True)

    def _giris_yap(self):
        if self._session is None:
            self.status_lbl.setText("Once guvenlik kodu resmini yukleyin.")
            return
        kod = self.code_edit.text().strip()
        if not kod:
            self.status_lbl.setText("Guvenlik kodunu yazin.")
            self.code_edit.setFocus()
            return
        self.giris_btn.setEnabled(False)
        self.yenile_btn.setEnabled(False)
        self.status_lbl.setText("Giris yapiliyor...")
        t = _OkeyLoginThread(self._session, self.nick, self.sifre, kod)
        t.tamam.connect(self._giris_tamam)
        t.hata.connect(self._giris_hata)
        _okey_thread_tut(t)
        t.start()

    def _giris_tamam(self, veri):
        if not isinstance(veri, dict) or not veri.get("hash"):
            self._giris_hata("Hash alinamadi.")
            return
        self.hash = str(veri.get("hash") or "")
        self.nick = str(veri.get("nick") or self.nick)
        self.accept()

    def _giris_hata(self, msg):
        self._bekleyen = "HATA: " + str(msg)
        self.yenile_btn.setEnabled(True)
        self._yenile()


class IrcSettingsDialog(_ResimDialog):
    def __init__(self, parent=None, bot=None, on_connect=None,
                 on_disconnect=None):
        super().__init__(parent)
        self.setWindowTitle("Radyo Bot Ayarları")
        try:
            from core.ekran_yardimi import boyut_ayarla
            _w, _h = boyut_ayarla((880, 700))
            self.setMinimumSize(min(740, _w), min(520, _h))
            self.resize(_w, _h)
        except Exception:
            self.setMinimumSize(740, 520)
            self.resize(880, 700)
        self.setStyleSheet(theme_qss())

        self._bot = bot
        self._on_connect_cb = on_connect
        self._on_disconnect_cb = on_disconnect

        cfg = _load_dj_config()

        root = QVBoxLayout(self)
        root.setContentsMargins(34, 28, 34, 24)
        root.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(12)
        bar = QFrame()
        bar.setFixedSize(5, 44)
        bar.setStyleSheet("background:#D4AF37; border-radius:3px; border:none;")
        head.addWidget(bar)
        tbox = QVBoxLayout()
        tbox.setSpacing(2)
        title = QLabel("Radyo Bot")
        title.setStyleSheet(
            "font-size: 26px; font-weight: 800; color: #FFF4D6; padding: 0;")
        tbox.addWidget(title)
        alt = QLabel("Okey sohbeti veya klasik IRC — hepsi tek pencerede")
        alt.setStyleSheet("font-size: 14px; font-weight: 600; color: #D4AF37;")
        tbox.addWidget(alt)
        head.addLayout(tbox)
        head.addStretch(1)
        root.addLayout(head)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            "QScrollArea { border: none; background: transparent; }"
            "QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }"
            "QScrollBar::handle:vertical { background: #4A3507;"
            " border-radius: 5px; min-height: 30px; }"
            "QScrollBar::handle:vertical:hover { background: #B8860B; }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }"
            "QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {"
            " background: transparent; }")
        self._scroll = scroll
        container = QWidget()
        container.setStyleSheet("background: transparent;")
        cl = QVBoxLayout(container)
        cl.setContentsMargins(0, 0, 8, 0)
        cl.setSpacing(14)
        self._scroll_container = container

        self._build_irc_group(cl)

        self.irc_hint_lbl = QLabel(
            "BAĞLAN'a basınca ayarlar kaydedilir ve bot bağlanır.")
        self.irc_hint_lbl.setStyleSheet(_MOD_INFO_SS)
        self.irc_hint_lbl.setWordWrap(True)
        cl.addWidget(self.irc_hint_lbl)

        self.irc_status_lbl = QLabel("Durum: Koptu")
        self.irc_status_lbl.setStyleSheet(
            self._durum_stil(palette()["danger"]))
        self.irc_status_lbl.setWordWrap(True)
        cl.addWidget(self.irc_status_lbl)

        self._build_ai_group(cl)
        self._build_guvenlik_group(cl)

        cl.addStretch(1)

        scroll.setWidget(container)
        root.addWidget(scroll, 1)

        btns = QHBoxLayout()
        btns.setSpacing(10)
        save_btn = QPushButton("KAYDET")
        save_btn.setMinimumWidth(142)
        save_btn.setStyleSheet(
            _MOD_BTN_SS +
            "QPushButton { background: #5BD6A0; color: %s;"
            " border: 1px solid #2E7D5B; }"
            "QPushButton:hover { background: #5BD6A0; }"
            % metin_rengi("#5BD6A0"))
        save_btn.clicked.connect(self._on_save)
        connect_btn = QPushButton("BA\u011eLAN")
        connect_btn.setMinimumWidth(142)
        connect_btn.setStyleSheet(
            _MOD_BTN_SS +
            "QPushButton { background: #D4AF37; color: %s;"
            " border: 1px solid #4A3507; }"
            "QPushButton:hover { background: #D4AF37; }"
            % metin_rengi("#D4AF37"))
        connect_btn.setToolTip(
            "Ayarları kaydeder ve botu seçili platformda hemen bağlar")
        connect_btn.clicked.connect(self._on_connect)
        cancel_btn = QPushButton("KAPAT")
        cancel_btn.setMinimumWidth(112)
        cancel_btn.setStyleSheet(_MOD_GHOST_SS)
        cancel_btn.clicked.connect(self.reject)
        cut_btn = QPushButton("KOPAR")
        cut_btn.setMinimumWidth(112)
        cut_btn.setStyleSheet(
            _MOD_BTN_SS +
            "QPushButton { background: #211703; color: #E8892B;"
            " border: 1px solid #E8892B; }"
            "QPushButton:hover { background: #211703; border-color: #E8892B; }")
        cut_btn.setToolTip("Botun sohbet sunucusu ile bağlantısını keser")
        cut_btn.clicked.connect(self._on_cut)
        # Metin hiçbir ekran genişliğinde kırpılmasın: her butonun genişliği
        # 18px kalın yazının ölçüsüne göre yeniden hesaplanır.
        for _b in (cancel_btn, cut_btn, connect_btn, save_btn):
            _f = _b.font()
            _f.setPixelSize(18)
            _f.setBold(True)
            _gerek = QFontMetrics(_f).horizontalAdvance(_b.text()) + 40
            if _b.minimumWidth() < _gerek:
                _b.setMinimumWidth(_gerek)
        btns.addWidget(cancel_btn, 1)
        btns.addWidget(cut_btn, 2)
        btns.addStretch(3)
        btns.addWidget(connect_btn, 2)
        btns.addWidget(save_btn, 2)
        root.addLayout(btns)

        self._degerleri_yukle(cfg)
        self._load_ai(cfg)
        self._kutulari_sigdir()
        self._durum_baglan()
        self._durum_yenile()

    def _field(self, placeholder="", password=False):
        w = QLineEdit()
        w.setPlaceholderText(placeholder)
        w.setStyleSheet(_MOD_FIELD_SS)
        if password:
            w.setEchoMode(QLineEdit.Password)
        return w

    def _build_irc_group(self, cl):
        kart, kv = self._kart(
            "BAĞLANTI",
            "Botun bağlanacağı sohbet platformu ve hesap bilgileri")

        self.platform_combo = QComboBox()
        self.platform_combo.setMinimumHeight(46)
        self.platform_combo.setStyleSheet(
            _MOD_COMBO_SS.format(arrow=_combo_arrow_path()))
        self.platform_combo.addItem("Okey Sunucusu", "okey")
        self.platform_combo.addItem("IRC Sunucu", "irc")
        self.platform_combo.currentIndexChanged.connect(self._platform_degisti)

        okey_page = QWidget()
        okey_page.setStyleSheet("background: transparent;")
        of = QFormLayout(okey_page)
        of.setContentsMargins(0, 6, 0, 0)
        of.setHorizontalSpacing(16)
        of.setVerticalSpacing(12)
        of.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.okey_server_edit = self._field("hayatokey.mtroyun.com")
        self.okey_server_edit.setToolTip(
            "Okey SOHBET sunucusu: hayatokey.mtroyun.com\n"
            "Radyo yayın sunucusu (radyoserver2.okeylisans.com) buraya "
            "yazılmaz.")
        self.okey_site_edit = self._field("hayatokey.com")
        self.okey_site_edit.setToolTip(
            "Okey giriş sitesinin domain adını yazın. Örnek: hayatokey.com\n"
            "Hash alma işlemi bu adrese göre çalışır.")
        self.okey_port_edit = self._field("10941")
        self.okey_nick_edit = self._field("Okey hesap nick")
        self.okey_pass_edit = self._field(
            "Okey hesap şifresi (hash almak için)", password=True)
        self.okey_hash_edit = self._field("32 karakterlik giriş hash'i")

        self.okey_hash_btn = QPushButton("HASH AL")
        self.okey_hash_btn.setMinimumWidth(130)
        self.okey_hash_btn.setStyleSheet(
            _MOD_BTN_SS +
            "QPushButton { background: #D4AF37; color: %s;"
            " border: 1px solid #D4AF37; padding: 0 18px; }"
            "QPushButton:hover { background: #D4AF37; }"
            % metin_rengi("#D4AF37"))
        self.okey_hash_btn.setToolTip(
            "Nick ve şifre ile siteye giriş yapar, güvenlik kodunu\n"
            "sorar ve giriş hash'ini otomatik doldurur.")
        self.okey_hash_btn.clicked.connect(self._hash_al)

        hash_row = QHBoxLayout()
        hash_row.setSpacing(10)
        hash_row.addWidget(self.okey_hash_edit, 1)
        hash_row.addWidget(self.okey_hash_btn)

        for lbl, w in [
            ("Site Adı", self.okey_site_edit),
            ("Sunucu", self.okey_server_edit),
            ("Port", self.okey_port_edit),
            ("Nick", self.okey_nick_edit),
            ("Şifre", self.okey_pass_edit),
            ("Hash", hash_row),
        ]:
            ll = QLabel(lbl)
            ll.setStyleSheet(_MOD_LABEL_SS)
            of.addRow(ll, w)

        okey_info = QLabel(
            "Hash bir kez alınır ve sürekli kullanılır. Şifre yalnızca "
            "HASH AL için gereklidir. Aynı hesap hem oyunda hem botta açık "
            "olamaz; bot için ayrı bir hesap kullanmanız önerilir.")
        okey_info.setStyleSheet(_MOD_INFO_SS)
        okey_info.setWordWrap(True)
        of.addRow("", okey_info)

        irc_page = QWidget()
        irc_page.setStyleSheet("background: transparent;")
        inf = QFormLayout(irc_page)
        inf.setContentsMargins(0, 6, 0, 0)
        inf.setHorizontalSpacing(16)
        inf.setVerticalSpacing(12)
        inf.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.irc_server_edit = self._field("örn: irc.sunucu.com")
        self.irc_port_edit = self._field("6667")
        self.irc_nick_edit = self._field("DJBot")
        self.irc_pass_edit = self._field(
            "NickServ şifresi (opsiyonel)", password=True)
        self.irc_channel_edit = self._field("#Sohbet")

        for lbl, w in [
            ("IRC Sunucu", self.irc_server_edit),
            ("Port", self.irc_port_edit),
            ("Bot Nick", self.irc_nick_edit),
            ("Şifre", self.irc_pass_edit),
            ("Kanal", self.irc_channel_edit),
        ]:
            ll = QLabel(lbl)
            ll.setStyleSheet(_MOD_LABEL_SS)
            inf.addRow(ll, w)

        self.platform_stack = QStackedWidget()
        self.platform_stack.setStyleSheet("background: transparent;")
        self.platform_stack.addWidget(okey_page)
        self.platform_stack.addWidget(irc_page)

        self.irc_botname_edit = self._field("Tom")

        g = QFormLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(12)
        g.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        for lbl, w in [
            ("Platform", self.platform_combo),
            ("", self.platform_stack),
            ("Bot Adı", self.irc_botname_edit),
        ]:
            ll = QLabel(lbl)
            ll.setStyleSheet(_MOD_LABEL_SS)
            g.addRow(ll, w)

        self.irc_auto_check = QCheckBox("Oto-bağlan (yayın başlayınca)")
        self.irc_auto_check.setStyleSheet(_MOD_CHK_SS)
        self.irc_auto_check.setToolTip(
            "Yayın başladığında bot otomatik bağlanır.\n"
            "Yayın durduğunda bot otomatik ayrılır.")
        g.addRow("", self.irc_auto_check)

        kv.addLayout(g)
        cl.addWidget(kart)

    def _degerleri_yukle(self, cfg):
        platform = str(cfg.get("bot_platform") or "").strip().lower()
        if platform not in ("okey", "irc"):
            platform = ("irc" if str(cfg.get("irc_server") or "").strip()
                        else "okey")
        self.platform_combo.blockSignals(True)
        self.platform_combo.setCurrentIndex(1 if platform == "irc" else 0)
        self.platform_combo.blockSignals(False)
        self.platform_stack.setCurrentIndex(self.platform_combo.currentIndex())

        self.okey_site_edit.setText(
            str(cfg.get("okey_site_name") or cfg.get("okey_site") or ""))
        self.okey_server_edit.setText(str(cfg.get("okey_server") or ""))
        self.okey_port_edit.setText(str(cfg.get("okey_port") or ""))
        self.okey_nick_edit.setText(str(cfg.get("okey_nick") or ""))
        self.okey_pass_edit.setText(str(cfg.get("okey_password") or ""))
        self.okey_hash_edit.setText(str(cfg.get("okey_hash") or ""))

        self.irc_server_edit.setText(str(cfg.get("irc_server") or ""))
        self.irc_port_edit.setText(str(cfg.get("irc_port") or ""))
        self.irc_nick_edit.setText(str(cfg.get("irc_nick") or ""))
        self.irc_pass_edit.setText(str(cfg.get("irc_password") or ""))
        self.irc_channel_edit.setText(
            str(cfg.get("irc_channel") or ""))
        self.irc_botname_edit.setText(str(cfg.get("irc_botname") or ""))
        self.irc_auto_check.setChecked(bool(cfg.get("irc_auto_connect", False)))

    def _platform_degisti(self, *args):
        self.platform_stack.setCurrentIndex(self.platform_combo.currentIndex())
        try:
            if self._degerler()["bot_platform"] == "okey":
                self.irc_hint_lbl.setText(
                    "Okey sohbeti seçili. Bilgileri girip BAĞLAN'a basın.")
            else:
                self.irc_hint_lbl.setText(
                    "IRC sunucusu seçili. Bilgileri girip BAĞLAN'a basın.")
        except Exception:
            pass

    def _hash_al(self):
        nick = self.okey_nick_edit.text().strip()
        sifre = self.okey_pass_edit.text()
        if not nick:
            QMessageBox.warning(
                self, "Eksik Bilgi",
                "Hash almak için önce Okey Nick alanını doldurun.")
            self.okey_nick_edit.setFocus()
            return
        if not sifre:
            QMessageBox.warning(
                self, "Eksik Bilgi",
                "Hash almak için Okey Şifre alanını doldurun.\n"
                "Şifre yalnızca hash alınırken kullanılır.")
            self.okey_pass_edit.setFocus()
            return
        dlg = OkeyCaptchaDialog(nick, sifre, self,
                                site_name=self.okey_site_edit.text())
        if dlg.exec_() != QDialog.Accepted:
            return
        hash_ = str(dlg.hash or "").strip()
        if not hash_:
            return
        self.okey_hash_edit.setText(hash_)
        if dlg.nick:
            self.okey_nick_edit.setText(str(dlg.nick))
        self._kaydet()
        self.irc_hint_lbl.setText(
            "Hash alındı. Artık BAĞLAN'a basabilirsiniz.")

    def _degerler(self):
        return {
            "bot_platform": str(self.platform_combo.currentData() or "okey"),
            "okey_site_name": self.okey_site_edit.text().strip(),
            "okey_server": self.okey_server_edit.text().strip(),
            "okey_port": self.okey_port_edit.text().strip(),
            "okey_nick": self.okey_nick_edit.text().strip(),
            "okey_password": self.okey_pass_edit.text(),
            "okey_hash": self.okey_hash_edit.text().strip(),
            "irc_server": self.irc_server_edit.text().strip(),
            "irc_port": self.irc_port_edit.text().strip(),
            "irc_nick": self.irc_nick_edit.text().strip(),
            "irc_password": self.irc_pass_edit.text(),
            "irc_channel": self._kanal_degeri(),
            "irc_botname": self.irc_botname_edit.text().strip(),
            "irc_auto_connect": self.irc_auto_check.isChecked(),
        }

    def _kaydet(self):
        cfg = _load_dj_config()
        cfg.update(self._degerler())
        cfg.update(self._ai_values())
        _save_dj_config(cfg)
        return cfg

    @staticmethod
    def _port_gecerli(metin):
        try:
            port = int(str(metin).strip())
        except Exception:
            return False
        return 1 <= port <= 65535

    def _dogrula(self):
        d = self._degerler()
        if d["bot_platform"] == "okey":
            if not self.okey_site_edit.text().strip():
                QMessageBox.warning(
                    self, "Eksik Bilgi",
                    "Okey site adresi gerekli.\n"
                    "Örnek: hayatokey.com")
                self.okey_site_edit.setFocus()
                return False
            if not d["okey_server"]:
                QMessageBox.warning(
                    self, "Eksik Bilgi",
                    "Okey sunucu adresi gerekli.\n"
                    "Örnek: wss://domain.sunucu.com")
                self.okey_server_edit.setFocus()
                return False
            if not d["okey_nick"]:
                QMessageBox.warning(
                    self, "Eksik Bilgi",
                    "Okey Nick gerekli. Lütfen bot hesabının nick'ini yazın.")
                self.okey_nick_edit.setFocus()
                return False
            if not self._port_gecerli(d["okey_port"]):
                QMessageBox.warning(
                    self, "Geçersiz Port",
                    "Okey portu 1 ile 65535 arasında bir sayı olmalı.\n"
                    "Örnek: 10941")
                self.okey_port_edit.setFocus()
                return False
            if not d["okey_hash"]:
                QMessageBox.warning(
                    self, "Hash Gerekli",
                    "Okey giriş hash'i boş.\n\n"
                    "Nick ve şifreyi yazıp HASH AL düğmesine basın; "
                    "güvenlik kodunu girdikten sonra hash otomatik dolar.")
                self.okey_hash_btn.setFocus()
                return False
            if (len(d["okey_hash"]) != 32
                    or any(c not in "0123456789abcdefABCDEF"
                           for c in d["okey_hash"])):
                QMessageBox.warning(
                    self, "Geçersiz Hash",
                    "Okey giriş hash'i 32 karakterlik onaltılık (hex) "
                    "olmalı.\n\nHash'i HASH AL düğmesiyle yeniden alabilir "
                    "veya doğru hash'i yapıştırabilirsiniz.")
                self.okey_hash_btn.setFocus()
                return False
        else:
            if not d["irc_server"]:
                QMessageBox.warning(
                    self, "Eksik Bilgi", "IRC sunucu adresi gerekli.")
                self.irc_server_edit.setFocus()
                return False
            if not self._port_gecerli(d["irc_port"]):
                QMessageBox.warning(
                    self, "Geçersiz Port",
                    "IRC portu 1 ile 65535 arasında bir sayı olmalı.\n"
                    "Örnek: 6667")
                self.irc_port_edit.setFocus()
                return False
            if not d["irc_nick"]:
                QMessageBox.warning(
                    self, "Eksik Bilgi", "Bot Nick gerekli.")
                self.irc_nick_edit.setFocus()
                return False
            if not d["irc_channel"]:
                QMessageBox.warning(
                    self, "Eksik Bilgi",
                    "Kanal adı gerekli.\nÖrnek: #Sohbet")
                self.irc_channel_edit.setFocus()
                return False
        return True

    def _durum_baglan(self):
        sig = getattr(self._bot, "baglanti_durumu", None)
        if sig is None:
            return
        try:
            sig.connect(self._durum_guncelle)
        except Exception:
            pass

    def _durum_stil(self, renk):
        return _MOD_STATUS_SS + "color: %s;" % renk

    def _durum_yenile(self):
        conn = getattr(self._bot, "irc", None)
        if conn is not None and getattr(conn, "is_connected", False):
            nick = getattr(conn, "nickname", "") or ""
            self.irc_status_lbl.setText(
                "Durum: Ba\u011fland\u0131" + (" - " + nick if nick else ""))
            self.irc_status_lbl.setStyleSheet(
                self._durum_stil(palette()["green"]))
        else:
            self.irc_status_lbl.setText("Durum: Koptu")
            self.irc_status_lbl.setStyleSheet(
                self._durum_stil(palette()["danger"]))

    def _durum_guncelle(self, metin, durum=""):
        d = str(durum or "").lower()
        m = str(metin or "").strip()
        _pal = palette()
        if d == "connected":
            self.irc_status_lbl.setText("Durum: Ba\u011fland\u0131")
            self.irc_status_lbl.setStyleSheet(
                self._durum_stil(_pal["green"]))
            return
        if d in ("connecting", "reconnecting"):
            self.irc_status_lbl.setText("Durum: Ba\u011flan\u0131yor...")
            self.irc_status_lbl.setStyleSheet(
                self._durum_stil(_pal["accent"]))
        else:
            self.irc_status_lbl.setText("Durum: Koptu")
            self.irc_status_lbl.setStyleSheet(
                self._durum_stil(_pal["danger"]))
        if (m and d not in ("connected", "connecting", "reconnecting")
                and not any(k in m.lower() for k in ("kopt", "kesil"))):
            self.irc_status_lbl.setText(
                self.irc_status_lbl.text() + "  (" + m + ")")

    def done(self, r):
        try:
            sig = getattr(self._bot, "baglanti_durumu", None)
            if sig is not None:
                sig.disconnect(self._durum_guncelle)
        except Exception:
            pass
        for ad in ("_ai_test_thread", "_voice_test_thread"):
            t = getattr(self, ad, None)
            if t is None:
                continue
            try:
                t.done.disconnect()
            except Exception:
                pass
            _arka_plan_tut(t)
        super().done(r)

    def _build_ai_group(self, cl):
        kart, kv = self._kart(
            "YAPAY ZEKÂ", "Botun beyni ve konuşma ayarları")
        g = QFormLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(12)
        g.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.ai_provider_combo = QComboBox()
        self.ai_provider_combo.setStyleSheet(
            _MOD_COMBO_SS.format(arrow=_combo_arrow_path()))
        self.ai_provider_combo.setMinimumHeight(46)
        self.ai_provider_combo.addItem("KAPALI", "")
        self.ai_provider_combo.addItem("Google Gemini", "gemini")
        self.ai_provider_combo.addItem("OpenAI", "openai")
        self.ai_provider_combo.currentIndexChanged.connect(
            self._on_provider_changed)

        self.ai_key_edit = QLineEdit()
        self.ai_key_edit.setPlaceholderText(
            "API anahtarı (AI Studio'dan alınır)")
        self.ai_key_edit.setEchoMode(QLineEdit.Password)
        self.ai_key_edit.setStyleSheet(_MOD_FIELD_SS)

        self.ai_key2_edit = QLineEdit()
        self.ai_key2_edit.setPlaceholderText(
            "Yedek anahtar (ilk anahtarın kotası dolunca otomatik kullanılır)")
        self.ai_key2_edit.setEchoMode(QLineEdit.Password)
        self.ai_key2_edit.setStyleSheet(_MOD_FIELD_SS)

        self.ai_model_combo = QComboBox()
        self.ai_model_combo.setEditable(True)
        self.ai_model_combo.setInsertPolicy(QComboBox.NoInsert)
        self.ai_model_combo.setPlaceholderText("Model seçin veya yazın")
        self.ai_model_combo.setMinimumHeight(46)
        self.ai_model_combo.setStyleSheet(
            _MOD_COMBO_SS.format(arrow=_combo_arrow_path()))
        self._set_default_models()
        self.ai_model_combo.setMaximumWidth(560)

        self.ai_base_edit = QLineEdit()
        self.ai_base_edit.setPlaceholderText(
            "https://api.openai.com/v1 (OpenAI uyumlu özel sağlayıcı için)")
        self.ai_base_edit.setStyleSheet(_MOD_FIELD_SS)

        self.ai_owner_edit = QLineEdit()
        self.ai_owner_edit.setPlaceholderText(
            "Kural ekleme / istek silme yetkisi")
        self.ai_owner_edit.setStyleSheet(_MOD_FIELD_SS)

        self.ai_personality_edit = QTextEdit()
        self.ai_personality_edit.setPlaceholderText(
            "Botun kişiliği (boş bırakılırsa varsayılan kullanılır)")
        self.ai_personality_edit.setStyleSheet(_MOD_FIELD_SS)
        self.ai_personality_edit.setFixedHeight(88)

        self.ai_filters_check = QCheckBox(
            "İçerik filtresi (küfür / siyasi / cinsel)")
        self.ai_filters_check.setStyleSheet(_MOD_CHK_SS)
        self.ai_filters_check.setMaximumWidth(620)

        self.ai_maxq_edit = QLineEdit()
        self.ai_maxq_edit.setPlaceholderText("3")
        self.ai_maxq_edit.setStyleSheet(_MOD_FIELD_SS)
        self.ai_cool_edit = QLineEdit()
        self.ai_cool_edit.setPlaceholderText("5")
        self.ai_cool_edit.setStyleSheet(_MOD_FIELD_SS)

        for lbl, w in [
            ("Sağlayıcı", self.ai_provider_combo),
            ("API Anahtarı", self.ai_key_edit),
            ("Yedek Anahtar", self.ai_key2_edit),
            ("Model", self.ai_model_combo),
            ("Özel URL", self.ai_base_edit),
            ("Sahip Nick", self.ai_owner_edit),
            ("Kişilik", self.ai_personality_edit),
        ]:
            ll = QLabel(lbl)
            ll.setStyleSheet(_MOD_LABEL_SS)
            g.addRow(ll, w)

        ll = QLabel("Soru Limiti")
        ll.setStyleSheet(_MOD_LABEL_SS)
        limit_row = QHBoxLayout()
        limit_row.setSpacing(10)
        lq = QLabel("Kişi başına")
        lq.setStyleSheet(_MOD_LABEL_SS)
        limit_row.addWidget(lq)
        limit_row.addWidget(self.ai_maxq_edit, 1)
        lb = QLabel("bekleme (dk)")
        lb.setStyleSheet(_MOD_LABEL_SS)
        limit_row.addWidget(lb)
        limit_row.addWidget(self.ai_cool_edit, 1)
        limit_row.addStretch(1)
        g.addRow(ll, limit_row)

        self.ai_test_btn = QPushButton("YZ TESTİ")
        self.ai_test_btn.setMinimumWidth(120)
        self.ai_test_btn.setStyleSheet(
            _MOD_BTN_SS +
            "QPushButton { background: #4A3507; color: #FFF4D6;"
            " border: 1px solid #4A3507; }"
            "QPushButton:hover { background: #4A3507; }"
            "QPushButton:disabled { background: #4A3507; color: #D4AF37;"
            " border-color: #4A3507; }")
        self.ai_test_btn.setToolTip(
            "Girilen sağlayıcı, anahtar ve model ile kısa bir bağlantı testi "
            "yapar.\nTest arka planda çalışır; pencere donmaz.")
        self.ai_test_btn.clicked.connect(self._on_ai_test)
        self._ai_test_thread = None

        btnrow = QHBoxLayout()
        btnrow.setSpacing(10)
        btnrow.addWidget(self.ai_test_btn)
        btnrow.addStretch(1)
        g.addRow("", btnrow)

        g.addRow("", self.ai_filters_check)

        self.ai_test_lbl = QLabel("")
        self.ai_test_lbl.setStyleSheet(_MOD_INFO_SS)
        self.ai_test_lbl.setWordWrap(True)
        g.addRow("", self.ai_test_lbl)

        self.ai_api_check = QCheckBox(
            "Yapay zekâ API isteklerine cevap versin")
        self.ai_api_check.setStyleSheet(_MOD_CHK_SS)
        self.ai_api_check.setMaximumWidth(620)
        self.ai_api_check.setToolTip(
            "Seçiliyse: dinleyicilerin sorularına ve şarkılarına yapay zekâ "
            "(Gemini/OpenAI) cevap verir ve konuşur.\n"
            "Seçili değilse: yapay zekâ sessizdir, API isteklerine cevap "
            "vermez; !çal, !çalan, !sıra, !help, !yardim gibi normal "
            "komutlar çalışmaya devam eder.")
        g.addRow("", self.ai_api_check)

        ll = QLabel("Anons Aralığı")
        ll.setStyleSheet(_MOD_LABEL_SS)
        interval_row = QHBoxLayout()
        self.voice_interval_spin = QSpinBox()
        self.voice_interval_spin.setRange(10, 600)
        self.voice_interval_spin.setValue(45)
        self.voice_interval_spin.setSuffix(" sn")
        self.voice_interval_spin.setMinimumHeight(46)
        self.voice_interval_spin.setStyleSheet(_MOD_FIELD_SS)
        self.voice_interval_spin.setToolTip(
            "Aynı şarkı için arka arkaya sesli anons yapılmaz.\n"
            "Bu süre (saniye) dolmadan aynı istek için tekrar sesli anons "
            "oynatılmaz.")
        interval_row.addWidget(self.voice_interval_spin)
        interval_row.addStretch(1)
        g.addRow(ll, interval_row)

        ll = QLabel("Anons Sesi")
        ll.setStyleSheet(_MOD_LABEL_SS)
        self.voice_combo = QComboBox()
        self.voice_combo.setMinimumHeight(46)
        self.voice_combo.setMaximumWidth(560)
        self.voice_combo.setToolTip(
            "Gerçekçi Türkçe sinir ağı sesi\n"
            "Emel = Kadın DJ | Ahmet = Erkek DJ\n"
            "Canlı sesler = Gemini API anahtarıyla canlı sinir ağı sesi "
            "(Jarvis ile aynı)")
        for key, ekran in _VOICE_OPTIONS:
            self.voice_combo.addItem(
                QIcon(_voice_swatch(_VOICE_COLORS[key])), ekran, key)
        self.voice_combo.currentIndexChanged.connect(
            self._on_voice_combo_changed)
        self._on_voice_combo_changed()
        self._voice_test_thread = None
        self.voice_test_btn = QPushButton("SES TESTİ")
        self.voice_test_btn.setMinimumHeight(48)
        self.voice_test_btn.setCursor(Qt.PointingHandCursor)
        self.voice_test_btn.setToolTip(
            "Seçili ses ile kısa bir test anonsu üretir ve oynatır.\n"
            "Yani: seçtiğiniz sesi gerçekten duyarsınız; beğenmezseniz "
            "değiştirirsiniz.")
        self.voice_test_btn.setStyleSheet(
            _MOD_BTN_SS +
            "QPushButton { background: #D4AF37; color: %s;"
            " border: 1px solid #D4AF37; padding: 0 18px; }"
            "QPushButton:hover { background: #D4AF37; }"
            "QPushButton:disabled { background: #4A3507; color: #D4AF37;"
            " border-color: #4A3507; }" % metin_rengi("#D4AF37"))
        self.voice_test_btn.clicked.connect(self._on_voice_test)
        voice_row = QHBoxLayout()
        voice_row.setSpacing(10)
        voice_row.addWidget(self.voice_combo, 1)
        voice_row.addWidget(self.voice_test_btn)
        g.addRow(ll, voice_row)

        kv.addLayout(g)
        cl.addWidget(kart)

    def _build_guvenlik_group(self, cl):
        kart, kv = self._kart(
            "İÇERİK GÜVENLİĞİ",
            "İndirmeden önce küfür, hakaret, siyasi ve spor taraması")

        g = QFormLayout()
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(12)
        g.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)

        self.guv_check = QCheckBox(
            "İçerik güvenliği aktif (önerilir)")
        self.guv_check.setStyleSheet(_MOD_CHK_SS)
        self.guv_check.setMaximumWidth(620)
        self.guv_check.setToolTip(
            "Kapatılırsa !cal ve !armagan için içerik taraması yapılmaz.")

        self.guv_soz_check = QCheckBox(
            "Şarkı sözlerini internetten bulup tara")
        self.guv_soz_check.setStyleSheet(_MOD_CHK_SS)
        self.guv_soz_check.setMaximumWidth(620)
        self.guv_soz_check.setToolTip(
            "Eserin sözleri LRCLIB ve lyrics.ovh üzerinden bulunur; küfür, "
            "hakaret, siyasi, cinsel ve spor içerik aranır.\n"
            "Söz bulunamazsa istek engellenmez, yalnızca loga yazılır.")

        self.guv_hafif_check = QCheckBox(
            "Hafif/argo kelimeleri de engelle")
        self.guv_hafif_check.setStyleSheet(_MOD_CHK_SS)
        self.guv_hafif_check.setMaximumWidth(620)
        self.guv_hafif_check.setToolTip(
            "Salak, aptal, domuz gibi hafif kelimeler de engellenir.\n"
            "Kapalıyken yalnızca ağır küfür ve hakaretler engellenir; "
            "temiz şarkıların yanlışlıkla reddedilmesi önlenir.")

        self.guv_film_check = QCheckBox(
            "Film / dizi / kahkaha kesitlerini engelle")
        self.guv_film_check.setStyleSheet(_MOD_CHK_SS)
        self.guv_film_check.setMaximumWidth(620)
        self.guv_film_check.setToolTip(
            "Başlıkta kesit, sahne, kahkaha, skeç, bölüm gibi ifadeler "
            "varsa veya eser aşırı uzunsa reddedilir.")

        self.guv_sure_spin = QSpinBox()
        self.guv_sure_spin.setRange(1, 30)
        self.guv_sure_spin.setValue(7)
        self.guv_sure_spin.setSuffix(" dk")
        self.guv_sure_spin.setMinimumHeight(46)
        self.guv_sure_spin.setMaximumWidth(180)
        self.guv_sure_spin.setStyleSheet(_MOD_FIELD_SS)
        self.guv_sure_spin.setToolTip(
            "Bu süreden uzun eserler !cal ve !armagan için reddedilir.")

        for kutu in (self.guv_check, self.guv_soz_check,
                     self.guv_hafif_check, self.guv_film_check):
            g.addRow("", kutu)

        ll = QLabel("En Fazla Süre")
        ll.setStyleSheet(_MOD_LABEL_SS)
        sure_row = QHBoxLayout()
        sure_row.setSpacing(10)
        sure_row.addWidget(self.guv_sure_spin)
        lb = QLabel("dakika (önerilen: 7)")
        lb.setStyleSheet(_MOD_LABEL_SS)
        sure_row.addWidget(lb)
        sure_row.addStretch(1)
        g.addRow(ll, sure_row)

        bilgi = QLabel(
            "Söz bulunamazsa veya internet kesilirse istek engellenmez; "
            "durum sarki_guvenlik.log dosyasına yazılır. Aynı eser ikinci "
            "kez istendiğinde önbellekten anında yanıtlanır.")
        bilgi.setStyleSheet(_MOD_INFO_SS)
        bilgi.setWordWrap(True)
        g.addRow("", bilgi)

        kv.addLayout(g)
        cl.addWidget(kart)

    def _on_voice_combo_changed(self, *args):
        key = str(self.voice_combo.currentData() or "emel").lower()
        color = _VOICE_COLORS.get(key, "#4A3507")
        self.voice_combo.setStyleSheet(
            _MOD_VOICE_COMBO_SS.format(
                text_color=color, arrow=_combo_arrow_path()))

    def _on_voice_test(self):
        key = str(self.voice_combo.currentData() or "emel").lower()
        if self._voice_test_thread and self._voice_test_thread.isRunning():
            return
        ekran = dict(_VOICE_OPTIONS).get(key, key)
        ad = ekran.split("(")[0].replace("Canlı", "").strip() or key
        metin = (f"Merhaba, ben {ad}. Bu bir sesli anons testi. "
                 f"Bölgenin en iyi radyosunda size güzel şarkılar sunuyorum. "
                 f"Keyifli dinlemeler.")
        cfg = _load_dj_config() or {}
        api_key = str(self.ai_key_edit.text().strip()
                      or cfg.get("ai_api_key", "") or "").strip()
        if not api_key:
            api_key = _gemini_test_key() or ""
        self.voice_test_btn.setEnabled(False)
        self.voice_test_btn.setText("Üretiliyor...")
        self._voice_test_thread = _VoiceTestThread(key, api_key or None, metin)
        self._voice_test_thread.done.connect(self._on_voice_test_done)
        self._voice_test_thread.start()

    def _on_voice_test_done(self, sonuc):
        self.voice_test_btn.setEnabled(True)
        self.voice_test_btn.setText("SES TESTİ")
        durum, detay = sonuc
        if durum == "hata":
            QMessageBox.warning(self, "Ses Testi", detay)

    _GEMINI_GROUPS = [
        ("Flash - Hızlı (Ücretsiz)", [
            ("Gemini 3.5 Flash (Önerilen)", "gemini-3.5-flash"),
            ("Gemini 3.6 Flash", "gemini-3.6-flash"),
            ("Gemini 3 Flash-Preview (Ücretsiz)", "gemini-3-flash-preview"),
        ]),
        ("Flash-Lite - Ekonomik (Ücretsiz)", [
            ("Gemini 3.1 Flash-Lite", "gemini-3.1-flash-lite"),
        ]),
    ]
    _OPENAI_GROUPS = [
        ("GPT-5.6 - Yeni Nesil", [
            ("GPT-5.6 Sol (Önerilen)", "gpt-5.6-sol"),
            ("GPT-5.6 Terra", "gpt-5.6-terra"),
            ("GPT-5.6 Luna", "gpt-5.6-luna"),
        ]),
        ("GPT-5 Serisi", [
            ("GPT-5.5", "gpt-5.5"),
            ("GPT-5.4", "gpt-5.4"),
            ("GPT-5.4 Mini", "gpt-5.4-mini"),
            ("GPT-5.4 Nano", "gpt-5.4-nano"),
            ("GPT-5", "gpt-5"),
            ("GPT-5 Mini", "gpt-5-mini"),
            ("GPT-5 Nano", "gpt-5-nano"),
        ]),
        ("GPT-4 - Uyumluluk", [
            ("GPT-4.1", "gpt-4.1"),
            ("GPT-4.1 Mini", "gpt-4.1-mini"),
            ("GPT-4o", "gpt-4o"),
            ("GPT-4o Mini", "gpt-4o-mini"),
        ]),
        ("Akıl Yürütme", [
            ("o3", "o3"),
            ("o4-mini", "o4-mini"),
        ]),
    ]
    _EMPTY_GROUPS = [("", [])]

    _MODEL_UPGRADE = {
        "gemini-3.1-pro-preview": "gemini-3.5-flash",
        "gemini-2.5-flash": "gemini-3.5-flash",
        "gemini-2.5-pro": "gemini-3.5-flash",
        "gemini-2.5-flash-lite": "gemini-3.1-flash-lite",
        "gemini-2.0-flash": "gemini-3.5-flash",
        "gemini-2.0-flash-lite": "gemini-3.1-flash-lite",
        "gemini-1.5-flash": "gemini-3.5-flash",
        "gemini-1.5-pro": "gemini-3.5-flash",
        "gpt-3.5-turbo": "gpt-5.6-terra",
        "gpt-4": "gpt-5.6-sol",
        "gpt-4-turbo": "gpt-5.6-sol",
    }

    def _current_model_id(self):
        le = self.ai_model_combo.lineEdit()
        edit_txt = le.text().strip() if le is not None else None
        idx = self.ai_model_combo.currentIndex()
        if idx >= 0:
            d = self.ai_model_combo.itemData(idx)
            display = self.ai_model_combo.itemText(idx)
            if edit_txt is None or edit_txt == display:
                if d is not None:
                    return str(d)
                return edit_txt or ""
        return (edit_txt or "").strip()

    def _select_model(self, model_id, fallback=False):
        model_id = (model_id or "").strip()
        model_id = self._MODEL_UPGRADE.get(model_id, model_id)
        for i in range(self.ai_model_combo.count()):
            if str(self.ai_model_combo.itemData(i) or "") == model_id:
                self.ai_model_combo.setCurrentIndex(i)
                return
        if fallback:
            self.ai_model_combo.setCurrentIndex(
                min(1, self.ai_model_combo.count() - 1))
            return
        self.ai_model_combo.setCurrentText(model_id)

    def _fill_model_groups(self, gruplar):
        self.ai_model_combo.clear()
        m = self.ai_model_combo.model()
        for hdr, entries in gruplar:
            if self.ai_model_combo.count() > 0:
                self.ai_model_combo.insertSeparator(
                    self.ai_model_combo.count())
            row = self.ai_model_combo.count()
            self.ai_model_combo.addItem(hdr)
            it = m.item(row)
            if it is not None:
                f = it.font()
                f.setBold(True)
                it.setFont(f)
                it.setFlags(Qt.NoItemFlags)
            for ekran, mid in entries:
                self.ai_model_combo.addItem(ekran, mid)
        self.ai_model_combo.setCurrentIndex(
            min(1, self.ai_model_combo.count() - 1))

    def _set_default_models(self):
        self._fill_model_groups(self._GEMINI_GROUPS)

    def _groups_for(self, onay):
        if onay == "gemini":
            return self._GEMINI_GROUPS
        if onay == "openai":
            return self._OPENAI_GROUPS
        return self._EMPTY_GROUPS

    def _on_provider_changed(self, index):
        onay = self.ai_provider_combo.itemData(index) or ""
        onceki = self._current_model_id()
        self.ai_model_combo.blockSignals(True)
        self._fill_model_groups(self._groups_for(onay))
        self._select_model(onceki, fallback=True)
        self.ai_model_combo.blockSignals(False)

    def _ai_values(self):
        try:
            maxq = max(1, int(self.ai_maxq_edit.text().strip() or 3))
        except Exception:
            maxq = 3
        try:
            cool = max(1, int(self.ai_cool_edit.text().strip() or 5))
        except Exception:
            cool = 5
        vkey = str(self.voice_combo.currentData() or "emel").lower()
        degerler = {
            "ai_provider": self.ai_provider_combo.currentData() or "",
            "ai_api_key": self.ai_key_edit.text(),
            "ai_api_key2": self.ai_key2_edit.text(),
            "ai_model": self._current_model_id(),
            "ai_base_url": self.ai_base_edit.text().strip(),
            "ai_owner_nick": self.ai_owner_edit.text().strip(),
            "ai_personality": self.ai_personality_edit.toPlainText().strip(),
            "ai_filters": self.ai_filters_check.isChecked(),
            "ai_api_enabled": self.ai_api_check.isChecked(),
            "ai_max_questions": maxq,
            "ai_cooldown_min": cool,
            "voice_anons_interval_sec": int(self.voice_interval_spin.value()),
            "voice_anons_voice": vkey,
            "sarki_guvenlik": self.guv_check.isChecked(),
            "sarki_guvenlik_soz": self.guv_soz_check.isChecked(),
            "sarki_guvenlik_hafif": self.guv_hafif_check.isChecked(),
            "sarki_guvenlik_film": self.guv_film_check.isChecked(),
            "sarki_guvenlik_max_dk": int(self.guv_sure_spin.value()),
        }
        # Gizli yedek ses atanmaz: seçilen DJ sesi neyse yalnızca o ses
        # konuşur. Canlı ses üretilemezse anons atlanır; Emel/Ahmet'e
        # sessizce düşülmez.
        return degerler

    def _load_ai(self, cfg):
        prov = cfg.get("ai_provider", "")
        if prov == "gemini":
            self.ai_provider_combo.setCurrentIndex(1)
        elif prov == "openai":
            self.ai_provider_combo.setCurrentIndex(2)
        else:
            self.ai_provider_combo.setCurrentIndex(0)
        self.ai_key_edit.setText(cfg.get("ai_api_key", ""))
        self.ai_key2_edit.setText(cfg.get("ai_api_key2", ""))
        self._select_model(cfg.get("ai_model", ""))
        self.ai_base_edit.setText(cfg.get("ai_base_url", ""))
        self.ai_owner_edit.setText(cfg.get("ai_owner_nick") or "")
        self.ai_personality_edit.setPlainText(cfg.get("ai_personality", ""))
        self.ai_filters_check.setChecked(bool(cfg.get("ai_filters", True)))
        self.ai_api_check.setChecked(bool(cfg.get("ai_api_enabled", True)))
        self.ai_maxq_edit.setText(str(cfg.get("ai_max_questions", "") or ""))
        self.ai_cool_edit.setText(str(cfg.get("ai_cooldown_min", "") or ""))
        self.voice_interval_spin.setValue(int(cfg.get("voice_anons_interval_sec", 45)))
        vkey = str(cfg.get("voice_anons_voice", "emel") or "emel").lower()
        vkey = {
            "charon": "mert", "kore": "selin", "puck": "kaan", "fenrir": "baran",
            "aoede": "ece", "leda": "zeynep", "orus": "emre", "zephyr": "melis",
        }.get(vkey, vkey)
        vi = self.voice_combo.findData(vkey)
        self.voice_combo.setCurrentIndex(vi if vi >= 0 else 0)
        self.guv_check.setChecked(bool(cfg.get("sarki_guvenlik", True)))
        self.guv_soz_check.setChecked(
            bool(cfg.get("sarki_guvenlik_soz", True)))
        self.guv_hafif_check.setChecked(
            bool(cfg.get("sarki_guvenlik_hafif", False)))
        self.guv_film_check.setChecked(
            bool(cfg.get("sarki_guvenlik_film", True)))
        try:
            self.guv_sure_spin.setValue(
                int(cfg.get("sarki_guvenlik_max_dk", 7) or 7))
        except Exception:
            self.guv_sure_spin.setValue(7)

    def _ai_test_durum(self, metin, renk=None):
        if not hasattr(self, "ai_test_lbl"):
            return
        if renk is None:
            renk = palette()["accent"]
        self.ai_test_lbl.setText(metin)
        self.ai_test_lbl.setStyleSheet(_MOD_INFO_SS + "color: %s;" % renk)

    def _on_ai_test(self):
        prov = self.ai_provider_combo.currentData() or ""
        if not prov:
            self._ai_test_durum("Önce sağlayıcı seçin!")
            return
        if self._ai_test_thread and self._ai_test_thread.isRunning():
            return
        key = self.ai_key_edit.text().strip()
        model = self._current_model_id()
        base = self.ai_base_edit.text().strip()
        if prov == "gemini":
            key = key or _gemini_test_key()
        if not key or not model:
            self._ai_test_durum(
                "Sağlayıcı için önce API anahtarı ve model adı girin!")
            return
        self.ai_test_btn.setEnabled(False)
        self.ai_test_btn.setText("Test ediliyor...")
        self._ai_test_durum(
            "TEST EDİLİYOR LÜTFEN BEKLE...")
        self._ai_test_thread = _AITestThread(prov, key, model, base)
        self._ai_test_thread.done.connect(self._on_ai_test_done)
        self._ai_test_thread.start()

    def _on_ai_test_done(self, sonuc):
        self.ai_test_btn.setEnabled(True)
        self.ai_test_btn.setText("YZ TESTİ")
        durum, detay = sonuc
        if durum == "ok":
            cevap = str(detay)
            self._ai_test_durum(
                "TEST BAŞARILI: " + cevap[:120], palette()["green"])
            QMessageBox.information(
                self, "Yapay Zekâ Testi",
                "Bağlantı çalışıyor!\n\nCevap:\n" + cevap)
        else:
            hata = str(detay)
            self._ai_test_durum(
                "TEST HATASI: " + hata[:160], palette()["danger"])
            QMessageBox.warning(self, "Yapay Zekâ Testi", hata)

    def _kanal_degeri(self):
        ad = self.irc_channel_edit.text().strip().split(",")[0].strip()
        if not ad:
            return ""
        return ad if ad[0] in "#&+!" else f"#{ad}"

    def _on_save(self):
        if not self._dogrula():
            return
        self._kaydet()
        self.accept()

    def _on_connect(self):
        if not self._dogrula():
            return
        self._kaydet()
        if self._on_connect_cb is not None:
            try:
                self._on_connect_cb()
            except Exception as e:
                self.irc_status_lbl.setText(
                    "Bağlantı başlatılamadı: %s" % e)
                self.irc_status_lbl.setStyleSheet(
                    self._durum_stil(palette()["danger"]))
            return
        self.done(10)

    def _on_cut(self):
        if self._on_disconnect_cb is not None:
            try:
                self._on_disconnect_cb()
            except Exception:
                pass
            self._durum_yenile()
            return
        self.done(11)


