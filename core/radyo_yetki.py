"""Radyo Kontrol yetkilileri.

Yetkili nickler ``config.db`` icindeki ``dj.radyo_yetkililer`` alaninda
saklanir. Ayarlardaki sahip nick her zaman yetkilidir.
"""

import threading

from core.settings_store import load_config, save_config

_ANAHTAR = "radyo_yetkililer"
_KILIT = threading.RLock()


def _dj(cfg):
    if not isinstance(cfg, dict):
        cfg = {}
    dj = cfg.get("dj")
    if not isinstance(dj, dict):
        dj = {}
        cfg["dj"] = dj
    return cfg, dj


def sahip_nick():
    """Ayarlarda tanimli sahip nickini dondurur."""
    cfg = load_config() or {}
    dj = cfg.get("dj") or {}
    return str(dj.get("ai_owner_nick", "") or "").strip()


def sahip_mi(nick):
    n = str(nick or "").strip().casefold()
    s = sahip_nick().casefold()
    return bool(n and s and n == s)


def yetkililer():
    """Kayitli yetkili nicklerin tekrarsiz listesini dondurur."""
    cfg = load_config() or {}
    dj = cfg.get("dj") or {}
    ham = dj.get(_ANAHTAR)
    if not isinstance(ham, (list, tuple)):
        return []
    sonuc = []
    gorulen = set()
    for deger in ham:
        nick = str(deger or "").strip()
        if not nick:
            continue
        anahtar = nick.casefold()
        if anahtar in gorulen:
            continue
        gorulen.add(anahtar)
        sonuc.append(nick)
    return sonuc


def yetkili_mi(nick):
    """Sahip veya kayitli yetkili ise True dondurur."""
    n = str(nick or "").strip().casefold()
    if not n:
        return False
    if sahip_mi(nick):
        return True
    return any(n == kayit.casefold() for kayit in yetkililer())


def yetkili_ekle(nick):
    """Yetkili listesine nick ekler. Zaten varsa False dondurur."""
    nick = str(nick or "").strip()
    if not nick:
        return False
    if sahip_mi(nick):
        return False
    with _KILIT:
        cfg = load_config() or {}
        cfg, dj = _dj(cfg)
        mevcut = [str(x or "").strip() for x in (dj.get(_ANAHTAR) or [])
                  if isinstance(x, (str, int))]
        if any(x and x.casefold() == nick.casefold() for x in mevcut):
            return False
        mevcut.append(nick)
        dj[_ANAHTAR] = mevcut
        save_config(cfg)
    return True


def yetkili_sil(nick):
    """Yetkili listesinden nick siler. Bulunamazsa False dondurur."""
    nick = str(nick or "").strip()
    if not nick:
        return False
    with _KILIT:
        cfg = load_config() or {}
        cfg, dj = _dj(cfg)
        mevcut = [str(x or "").strip() for x in (dj.get(_ANAHTAR) or [])
                  if isinstance(x, (str, int))]
        yeni = [x for x in mevcut if x and x.casefold() != nick.casefold()]
        if len(yeni) == len(mevcut):
            return False
        dj[_ANAHTAR] = yeni
        save_config(cfg)
    return True
