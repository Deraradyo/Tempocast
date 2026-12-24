import json
import os
import threading

from core.app_paths import (
    ESKI_VERI_KLASORLERI, app_dir, config_path, data_dir)
from core.db_store import kv_oku, kv_yaz

_LOCK = threading.Lock()
_TABLO = "ayarlar"

# load_config() arayuz kurulurken yuzlerce kez cagriliyor. Her cagride yeni
# bir SQLite baglantisi acmak acilisi saniyelerce uzatiyordu; bu yuzden son
# okunan ayarlar ve dosya damgasi bellekte tutulur.
_CACHE = None
_CACHE_DAMGA = None

_LEGACY_KLASORLER = ESKI_VERI_KLASORLERI


def config_file_path():
    return config_path()


def _eski_config_yollari():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    yollar = [os.path.join(data_dir(), "config.json")]
    yollar.extend(os.path.join(base, ad, "config.json")
                  for ad in _LEGACY_KLASORLER)
    yollar.append(os.path.join(app_dir(), "config.json"))
    # Ayni dosyayi birden fazla kez denemeyi onle.
    return list(dict.fromkeys(yollar))


def _eski_config_oku():
    """Eski JSON ayar dosyalarini sirayla dener, ilk gecerli olani dondurur."""
    for kaynak in _eski_config_yollari():
        try:
            with open(kaynak, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            continue
    return None


def _dosya_damgasi(yol):
    try:
        durum = os.stat(yol)
        return (durum.st_mtime_ns, durum.st_size)
    except OSError:
        return None


def load_config():
    global _CACHE, _CACHE_DAMGA
    with _LOCK:
        yol = config_file_path()
        damga = _dosya_damgasi(yol)
        if _CACHE is not None and damga is not None and damga == _CACHE_DAMGA:
            return _CACHE
        # Veritabani ilk kez olusuyorsa eski JSON ayarlarini iceri aktar.
        if damga is None:
            eski = _eski_config_oku()
            if eski is not None:
                kv_yaz(yol, eski, _TABLO)
                _CACHE = eski
                _CACHE_DAMGA = _dosya_damgasi(yol)
                return eski
        veri = kv_oku(yol, _TABLO)
        _CACHE = veri
        _CACHE_DAMGA = _dosya_damgasi(yol)
        return veri


def save_config(cfg):
    global _CACHE, _CACHE_DAMGA
    with _LOCK:
        if not isinstance(cfg, dict):
            cfg = {}
        yol = config_file_path()
        tamam = kv_yaz(yol, cfg, _TABLO)
        if tamam:
            _CACHE = cfg
            _CACHE_DAMGA = _dosya_damgasi(yol)
        else:
            _CACHE = None
            _CACHE_DAMGA = None
