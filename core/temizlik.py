"""Arka planda uretilen gecici ses/kayit dosyalarini otomatik temizler.

Program TTS anonslari, ASCI olmayan sarki yollarini kopyalarken olusan
gecici mp3'leri ve benzeri dosyalari ``tempfile.gettempdir()`` icine yazar.
Bu modul 10 dakikadan eskilerini siler; yeni uretilen dosyalari (su an
kullanilanlari) norlamaz.
"""

import os
import tempfile
import threading
import time

# Sadece programin urettigi dosya adlari ve ses/kayit uzantilari.
_ONCEKLER = ("dj_", "dj_voice_", "dj_anons_", "ircmaster_cmd")
_UZANTILAR = (".mp3", ".wav", ".wma", ".ogg", ".m4a", ".aac", ".opus",
              ".log", ".txt")


def temizle(dakika=10):
    """10 dakikadan (veya verilen sureden) eski gecici kayitlari siler.

    Silinen dosya sayisini dondurur. Acik/kilitli dosyalar atlanir.
    """
    sinir = time.time() - max(1, int(dakika)) * 60.0
    klasor = tempfile.gettempdir()
    try:
        adlar = os.listdir(klasor)
    except Exception:
        return 0

    silinen = 0
    for ad in adlar:
        if not ad.startswith(_ONCEKLER):
            continue
        if not ad.lower().endswith(_UZANTILAR):
            continue
        yol = os.path.join(klasor, ad)
        try:
            if not os.path.isfile(yol):
                continue
            if os.stat(yol).st_mtime > sinir:
                continue
            os.remove(yol)
            silinen += 1
        except Exception:
            # Kilitli veya silinemeyen dosya bir sonraki turda yeniden denenir.
            pass
    return silinen


def baslat(dakika=10, aralik_saniye=60):
    """Periyodik temizligi arka planda baslatir (daemon thread)."""
    try:
        temizle(dakika)
    except Exception:
        pass

    def _dongu():
        while True:
            time.sleep(max(5, int(aralik_saniye)))
            try:
                temizle(dakika)
            except Exception:
                pass

    t = threading.Thread(target=_dongu, name="GeciciTemizlik", daemon=True)
    t.start()
    return t
