import os
import shutil
import sys


SURUM = "V38"
SURUM_ADI = "Okey Radyo v38 Pro Gold"

# Tum surumler icin tek veri klasoru adi.
VERI_KLASORU = "OkeyRadyoV37"
# Onceki surumlerin kullandigi veri klasorleri. Yalnizca ilk acilista yeni
# klasore tasimak/aktarmak icin okunur; artik hicbir dosya buraya yazilmaz.
ESKI_VERI_KLASORLERI = ("okeyradyov32", "tempocastv32", "tempocastv19")


def _appdata():
    return os.environ.get("APPDATA") or os.path.expanduser("~")


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_path(*parts):
    base = getattr(sys, "_MEIPASS", None)
    if not base:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)


def _eski_klasoru_tasi(hedef):
    """Eski surum veri klasorunu tek ``OkeyRadyoV37`` klasorune tasir."""
    for ad in ESKI_VERI_KLASORLERI:
        kaynak = os.path.join(_appdata(), ad)
        if not os.path.isdir(kaynak):
            continue
        try:
            os.rename(kaynak, hedef)
            return True
        except Exception:
            pass
        # Klasor kilitliyse (ornegin baska bir kopya acikken) kopyalamayi dene.
        try:
            shutil.copytree(kaynak, hedef)
            return True
        except Exception:
            continue
    return False


def data_dir():
    d = os.path.join(_appdata(), VERI_KLASORU)
    if not os.path.isdir(d):
        _eski_klasoru_tasi(d)
    if not os.path.isdir(d):
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
    return d


def _tasi(kaynak, hedef):
    """Dosyayi tasir; olmazsa kopyalayip kaynagi siler."""
    try:
        os.replace(kaynak, hedef)
        return True
    except Exception:
        pass
    try:
        shutil.copy2(kaynak, hedef)
    except Exception:
        return False
    try:
        os.remove(kaynak)
    except Exception:
        pass
    return True


def db_path(ad):
    """Veritabani dosyasini veri klasorunde tutar.

    Eski surumler veritabanlarini exe klasorune yaziyordu; ilk acilista
    bunlar ``OkeyRadyoV37`` klasorune tasinir. Boylece tum kalici veri tek
    yerde toplanir ve exe klasoru salt okunur olabilir.
    """
    hedef = os.path.join(data_dir(), ad)
    if not os.path.isfile(hedef):
        kaynak = os.path.join(app_dir(), ad)
        if os.path.isfile(kaynak):
            _tasi(kaynak, hedef)
            for ek in ("-journal", "-wal", "-shm"):
                if os.path.isfile(kaynak + ek):
                    _tasi(kaynak + ek, hedef + ek)
    return hedef


def config_path():
    return db_path("config.db")


def lisans_path():
    return db_path("lisans.db")

