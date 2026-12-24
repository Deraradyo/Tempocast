"""Lisans dogrulama (GitHub k55.txt tam eslesmesi + Windows kayit defteri).

Gecerli anahtar, GitHub k55.txt ile tam eslesme kontrolunden sonra
``HKEY_CURRENT_USER\\Software\\TempocastBakim\\k5`` altina yazilir.
Program her acilista bu kaydi okur ve yeniden GitHub k55.txt ile dogrular;
k55.txt diske indirilmez, anahtar yalnizca RAM'de ve k5 kaydinda tutulur.
"""

import sys
import time

import requests

try:
    import winreg
except ImportError:  # pragma: no cover - Windows disi
    winreg = None

_K55_URL = "https://raw.githubusercontent.com/Deraradyo/Tempocast/main/k55.txt"
_CEVRIMDISI_SURE = 5 * 60 * 60  # saniye
_TIMEOUT = 5

_REG_YOL = r"Software\TempocastBakim"
_REG_K5 = _REG_YOL + r"\k5"

_ANAHTAR = ""
_son_basarili = None


class LisansHatasi(Exception):
    pass


def _normalize(anahtar):
    return (anahtar or "").strip().upper()


def _k5_yaz(no):
    """Gecerli lisansi regedit k5 altina kaydeder (hatada engel olmaz)."""
    if winreg is None or sys.platform != "win32":
        return False
    try:
        with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, _REG_K5, 0,
                winreg.KEY_ALL_ACCESS) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, no)
            winreg.SetValueEx(k, "lisans", 0, winreg.REG_SZ, no)
            # Eklenen her anahtar k5 altinda kendi adiyla gorunur.
            winreg.SetValueEx(k, no, 0, winreg.REG_SZ, "1")
        return True
    except Exception:
        return False


def _k5_oku():
    """k5 altindaki aktif lisansi okur; yoksa bos dondurur."""
    if winreg is None or sys.platform != "win32":
        return ""
    try:
        with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, _REG_K5, 0,
                winreg.KEY_READ) as k:
            try:
                deger, _ = winreg.QueryValueEx(k, "lisans")
            except FileNotFoundError:
                deger, _ = winreg.QueryValueEx(k, "")
            return _normalize(deger)
    except Exception:
        return ""


def _k5_temizle():
    if winreg is None or sys.platform != "win32":
        return
    try:
        with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, _REG_K5, 0,
                winreg.KEY_ALL_ACCESS) as k:
            winreg.DeleteValue(k, "lisans")
    except Exception:
        pass
    try:
        with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, _REG_K5, 0,
                winreg.KEY_ALL_ACCESS) as k:
            winreg.DeleteValue(k, "")
    except Exception:
        pass


def kayit_yukle():
    """k5 kaydindaki lisansi RAM'e alir; her acilista bir kez cagrilir."""
    global _ANAHTAR, _son_basarili
    no = _k5_oku()
    if no:
        _ANAHTAR = no
        _son_basarili = time.monotonic()
    return _ANAHTAR


kayit_yukle()


def anahtar_var():
    return bool(_ANAHTAR)


def kayitli() -> dict:
    if not _ANAHTAR:
        return {}
    return {"lisans_no": _ANAHTAR}


def gecerli_kayit() -> dict:
    return kayitli()


def _k55_indir():
    """k55.txt'yi diske yazmadan RAM'e okur ve anahtar kumesini dondurur."""
    try:
        yanit = requests.get(
            _K55_URL,
            params={"_": time.monotonic_ns()},
            headers={"Cache-Control": "no-cache"},
            timeout=_TIMEOUT,
        )
    except requests.exceptions.RequestException as e:
        raise LisansHatasi(
            "Sunucuya ulasilamadi: %s" % (str(e) or e.__class__.__name__))

    if yanit.status_code != 200:
        raise LisansHatasi(
            "Sunucuya ulasilamadi (HTTP %s)." % yanit.status_code)

    metin = yanit.content.decode("utf-8", errors="replace")
    return {satir.strip().upper()
            for satir in metin.splitlines() if satir.strip()}


def aktiflestir(anahtar):
    """Girilen anahtari GitHub k55.txt ile dogrular, k5'e kaydeder."""
    global _ANAHTAR, _son_basarili
    no = _normalize(anahtar)
    if not no:
        raise LisansHatasi("Lisans anahtari girin.")

    anahtarlar = _k55_indir()
    if no not in anahtarlar:
        raise LisansHatasi(
            "Lisans anahtari gecersiz (k55.txt ile eslesmedi).")

    _ANAHTAR = no
    _son_basarili = time.monotonic()
    _k5_yaz(no)
    return kayitli()


def sunucu_dogrula():
    """RAM'deki anahtari her seferinde GitHub k55.txt ile yeniden dogrular."""
    global _son_basarili
    if not _ANAHTAR:
        return None, "Lisans anahtari girilmedi."

    try:
        anahtarlar = _k55_indir()
    except LisansHatasi as e:
        hata = str(e)
    except Exception as e:
        hata = "Sunucuya ulasilamadi: %s" % (e or e.__class__.__name__)
    else:
        if _ANAHTAR in anahtarlar:
            _son_basarili = time.monotonic()
            return kayitli(), None
        return None, "Lisans anahtari gecersiz (k55.txt ile eslesmedi)."

    # Internet koptugunda / GitHub'a erisilemediginde 5 saatlik tolerans.
    # time.monotonic() sistem saati degisikliginden etkilenmez.
    if (_son_basarili is not None
            and time.monotonic() - _son_basarili <= _CEVRIMDISI_SURE):
        return None, hata
    return None, ("Cevrimdisi dogrulama suresi doldu (5 saat). "
                  "Internet baglantisini kontrol edip yeniden dogrulayin.")


def sil():
    """Aktif lisansi RAM'den ve k5 kaydindan temizler."""
    global _ANAHTAR, _son_basarili
    _ANAHTAR = ""
    _son_basarili = None
    _k5_temizle()
