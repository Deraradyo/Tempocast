
import threading
import time

try:
    import pyaudio
    _HAS_PYAUDIO = True
except Exception:
    pyaudio = None
    _HAS_PYAUDIO = False

# PortAudio başlatma/kapatma iş parçacıkları arasında güvenli değildir.
# Mikrofon akışı ile cihaz izleyici aynı kilidi kullanır.
_PYAUDIO_LOCK = threading.RLock()


_KULAKLIK = (
    "kulaklık", "kulaklik", "headphone", "headset", "earphone", "earbud",
    "airpod", "aypod", "boomset", " gaming ", "jabra", "plantronics",
    "logitech g", "hyperx", "steelseries", "beats",
)
_HOPARLOR = (
    "hoparlör", "hoparlor", "speaker", "monitor", "masaüstü", "masaustu",
    "sound bar", "soundbar",
)
_BLUETOOTH = (
    "bluetooth", "le audio", "a2dp", "wireless", "kablosuz", "airpod",
    "jabra", "buds",
)
_HANDSFREE = ("hands-free", "handsfree", "el libre", "telefon")


def ad_duzelt(ad):
    """PortAudio'nun UTF-8 baytları Latin-1 olarak okuma sorununu düzeltir.

    Windows'ta cihaz adı ``HoparlÃ¶r`` gelebilir; latin-1 -> utf-8 dönüşümü
    ``Hoparlör`` yapar. Düzgün gelen adlar değiştirilmez.
    """
    s = str(ad or "")
    try:
        duzeltilen = s.encode("latin-1").decode("utf-8")
        if duzeltilen != s:
            return duzeltilen
    except Exception:
        pass
    return s


def cihaz_turu(ad):
    """Cihaz adından kulaklık / hoparlör / bluetooth sınıflandırması."""
    low = ad_duzelt(ad).lower()
    bt = any(k in low for k in _BLUETOOTH)
    handsfree = any(k in low for k in _HANDSFREE)
    kulaklik = any(k in low for k in _KULAKLIK)
    hoparlor = any(k in low for k in _HOPARLOR)

    if kulaklik or (bt and not hoparlor):
        tur = "kulaklik"
    elif hoparlor:
        tur = "hoparlor"
    elif bt:
        tur = "kulaklik"
    else:
        tur = "bilinmiyor"
    return {
        "tur": tur,
        "kulaklik": tur == "kulaklik",
        "hoparlor": tur == "hoparlor",
        "bluetooth": bt,
        "handsfree": handsfree and tur == "kulaklik",
    }


class SesCihazlari:
    """PyAudio üzerinden cihaz listesi ve varsayılan çıkış bilgisi."""

    _lock = threading.RLock()
    _pa = None

    @classmethod
    def _audio(cls):
        if not _HAS_PYAUDIO:
            return None
        with _PYAUDIO_LOCK:
            if cls._pa is None:
                try:
                    cls._pa = pyaudio.PyAudio()
                except Exception:
                    return None
            return cls._pa

    @classmethod
    def kapat(cls):
        with _PYAUDIO_LOCK:
            pa = cls._pa
            cls._pa = None
            if pa is not None:
                try:
                    pa.terminate()
                except Exception:
                    pass

    @classmethod
    def durumu(cls):
        """Anlık cihaz durumu sözlüğü (hata durumunda boş bilgi)."""
        bilgi = {
            "var": False,
            "cikis_adi": "",
            "giris_adi": "",
            "giris_index": None,
            "cikis_index": None,
            "tur": "bilinmiyor",
            "kulaklik": False,
            "hoparlor": False,
            "bluetooth": False,
            "handsfree": False,
            "cihazlar": [],
        }
        pa = cls._audio()
        if pa is None:
            return bilgi
        try:
            with _PYAUDIO_LOCK:
                cihazlar = []
                for i in range(pa.get_device_count()):
                    d = pa.get_device_info_by_index(i)
                    cihazlar.append({
                        "index": i,
                        "ad": ad_duzelt(d.get("name", "")),
                        "giris": (d.get("maxInputChannels") or 0) > 0,
                        "cikis": (d.get("maxOutputChannels") or 0) > 0,
                    })
                try:
                    cikis = pa.get_default_output_device_info()
                except Exception:
                    cikis = {}
                try:
                    giris = pa.get_default_input_device_info()
                except Exception:
                    giris = {}
        except Exception:
            return bilgi

        ad = ad_duzelt(cikis.get("name") or "")
        sinif = cihaz_turu(ad)
        bilgi.update(sinif)
        bilgi.update({
            "var": True,
            "cikis_adi": ad,
            "giris_adi": ad_duzelt(giris.get("name") or ""),
            "giris_index": giris.get("index"),
            "cikis_index": cikis.get("index"),
            "cihazlar": cihazlar,
        })
        return bilgi


class CihazIzleyici:
    """Cihaz tak-çıkar / varsayılan çıkış değişimini izler.

    ``callback(bilgi)`` yalnızca durum değiştiğinde çağrılır (ilk çağrı
    ``start()`` sırasında yapılır). Geri çağrı izleyici iş parçacığından
    gelir; arayüz tarafında Qt sinyali ile ana iş parçacığına taşınmalıdır.
    """

    def __init__(self, aralik=1.5):
        self.aralik = max(0.5, float(aralik))
        self._dur = threading.Event()
        self._thread = None
        self._callback = None
        self._onceki_imza = None
        self._son_bilgi = None

    def start(self, callback):
        self._callback = callback
        if self._thread is not None and self._thread.is_alive():
            return
        self._dur.clear()
        self._thread = threading.Thread(
            target=self._loop, daemon=True, name="SesCihazIzleyici")
        self._thread.start()

    def stop(self):
        self._dur.set()
        th = self._thread
        self._thread = None
        if th is not None and th.is_alive():
            th.join(timeout=0.5)

    @staticmethod
    def _imza(bilgi):
        return (
            bilgi.get("cikis_adi", ""),
            bilgi.get("giris_adi", ""),
            bilgi.get("giris_index"),
            bilgi.get("tur", ""),
            tuple((d.get("index"), d.get("ad"), d.get("giris"), d.get("cikis"))
                  for d in bilgi.get("cihazlar", [])),
        )

    def _loop(self):
        while not self._dur.is_set():
            bilgi = SesCihazlari.durumu()
            if bilgi.get("var"):
                imza = self._imza(bilgi)
                if imza != self._onceki_imza:
                    self._onceki_imza = imza
                    self._son_bilgi = bilgi
                    try:
                        self._callback(bilgi)
                    except Exception:
                        pass
            self._dur.wait(self.aralik)
