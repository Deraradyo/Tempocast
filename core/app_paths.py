import os
import shutil
import sys


SURUM = "V38"
SURUM_ADI = "Okey Radyo v38 Pro Gold"

# Bakim surumu icin ayri veri klasoru (eski kurulumlarla carismamasi icin).
VERI_KLASORU = "TempocastBakim"
# Eski surum veri klasorlerinden tasima yapilmaz; tamamen izole calisir.
ESKI_VERI_KLASORLERI = ()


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
    """Veritabanini yalnizca bakim veri klasorunde tutar, baska yerden tasimaz."""
    return os.path.join(data_dir(), ad)


def config_path():
    return db_path("config.db")


def lisans_path():
    return db_path("lisans.db")

