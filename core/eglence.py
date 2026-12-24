# -*- coding: utf-8 -*-
"""Eglence modulu: !söz ekle/sil ve !söz (rastgele) komutlari.

Veriler C:\sozler\sozler.txt dosyasinda saklanir.
Yayin kesilmez; sadece sohbet kanalina mesaj gonderilir.
"""

import os
import re
import time
import random
import threading
from collections import defaultdict, deque

SOZLER_KLASOR = r"C:\sozler"
SOZLER_DOSYA = os.path.join(SOZLER_KLASOR, "sozler.txt")

# ---- Sinirlar ----
EKLE_BEKLE_SN = 10           # Ayni kullanici 10 sn'de bir soz ekleyebilir
EKLE_MAX_SAYI = 3            # Kullanici basina maksimum 3 soz
SOZ_PENCERE_SN = 60          # !souz icin pencere (1 dakika)
SOZ_MAX_PENCERE = 5          # 1 dakikada en fazla 5 !souz kullanimi
SOZ_COOLDOWN_SN = 10         # Kullanici basina 10 saniyede bir !souz

_lock = threading.RLock()
_sozler = []                 # [{"no": int, "metin": str, "ekleyen": str, "zaman": float}]
_son_no = 0
_ekle_zaman = defaultdict(float)      # nick -> son ekle zamani
_ekle_sayi = defaultdict(int)         # nick -> ekleme sayisi
_soz_kullanim = defaultdict(deque)    # nick -> !souz kullanim zamani kuyrugu
_soz_nick_son = defaultdict(float)    # nick -> son !souz zamani
_YETKILI = set()                     # Sadece bu nickler baska nick'in sozunu silebilir

_KUFUR = {
    "amcık", "amcik", "amına", "amina", "orospu", "siktir", "siktirge",
    "çakal", "caka", "akbaba", "göt", "got", "götveren", "gotveren",
    "piç", "pic", "salak", "aptal", "mal", "yaşak", "yasak", "taşak",
    "tasak", "malik",
}


def _klasor_olustur():
    try:
        os.makedirs(SOZLER_KLASOR, exist_ok=True)
    except Exception:
        pass


def _temizle_nick(nick):
    return (nick or "").strip(" @+%&~").strip()


def _satir_coz(satir):
    """'No|Metin|Ekleyen|Zaman' satirini soz dict'e cevirir."""
    parcalar = str(satir).split("|")
    if len(parcalar) < 3:
        return None
    try:
        return {
            "no": int(parcalar[0]),
            "metin": parcalar[1],
            "ekleyen": parcalar[2] if len(parcalar) > 2 else "",
            "zaman": float(parcalar[3]) if len(parcalar) > 3 else time.time(),
        }
    except Exception:
        return None


def _yukle():
    global _sozler, _son_no
    _klasor_olustur()
    _sozler = []
    try:
        if os.path.exists(SOZLER_DOSYA):
            with open(SOZLER_DOSYA, "r", encoding="utf-8") as f:
                for satir in f:
                    satir = satir.strip()
                    if not satir:
                        continue
                    soz = _satir_coz(satir)
                    if soz:
                        _sozler.append(soz)
            if _sozler:
                _son_no = max(
                    (int(s.get("no", 0)) for s in _sozler), default=0)
    except Exception:
        _sozler = []
        _son_no = 0


def _kaydet():
    _klasor_olustur()
    try:
        with open(SOZLER_DOSYA, "w", encoding="utf-8") as f:
            for soz in _sozler:
                metin = soz["metin"].replace("|", " ")
                f.write("%d|%s|%s|%f\n" % (
                    soz["no"], metin, soz.get("ekleyen", ""),
                    soz.get("zaman", 0.0)))
    except Exception:
        pass


def _kufur_var_mi(metin):
    low = metin.lower()
    for k in _KUFUR:
        if k in low:
            return True
    return False


def yetkili_ekle(nick):
    """Bot sahibi nick'i — bu nick baska kisinin sozunu silebilir."""
    n = _temizle_nick(nick)
    if n:
        _YETKILI.add(n)


def soz_ekle(metin, ekleyen):
    """!söz ekle <metin> — No ve Ekleyen otomatik eklenir.

    Dondurur: (basarili: bool, mesaj: str)
    """
    global _son_no
    with _lock:
        nick = _temizle_nick(ekleyen)
        if not nick:
            return False, "Gecersiz nick."
        if not metin or not metin.strip():
            return False, "Soz metni bos olamaz."

        simdi = time.time()

        # 1) 10 sn cooldown (ekleme)
        son = _ekle_zaman.get(nick, 0.0)
        if simdi - son < EKLE_BEKLE_SN:
            kalan = int(EKLE_BEKLE_SN - (simdi - son)) + 1
            return False, (
                "%s 10 sn'de bir soz ekleyebilirsin. Kalan: %d sn"
                % (nick, kalan))

        # 2) Maksimum 3 ekleme
        if _ekle_sayi.get(nick, 0) >= EKLE_MAX_SAYI:
            return False, (
                "%s En fazla %d soz ekleyebilirsin."
                % (nick, EKLE_MAX_SAYI))

        # 3) Kufur filtresi
        if _kufur_var_mi(metin):
            return False, "Kufurlu icerik eklenemez."

        # 4) No otomatik artan
        no = _son_no + 1

        soz = {
            "no": no,
            "metin": metin.strip(),
            "ekleyen": nick,
            "zaman": simdi,
        }
        _sozler.append(soz)
        _son_no = no
        _ekle_zaman[nick] = simdi
        _ekle_sayi[nick] = _ekle_sayi.get(nick, 0) + 1
        _kaydet()
        return True, (
            "%s sözünüzü ekledim iyi eğlenceler dilerim. No:%d" % (nick, no))


def soz_sil(no, silen):
    """!söz sil No:<n>  veya  !sil No:<n>

    Dondurur: (basarili: bool, mesaj: str)
    """
    with _lock:
        nick = _temizle_nick(silen)
        try:
            no = int(no)
        except Exception:
            return False, "Gecersiz numara."
        for i, s in enumerate(_sozler):
            if int(s.get("no", 0)) == no:
                ekleyen = s.get("ekleyen", "")
                if ekleyen != nick and nick not in _YETKILI:
                    return False, (
                        "Sadece sozun ekleyeni veya bot sahibi silebilir.")
                _sozler.pop(i)
                _kaydet()
                return True, (
                    "%s Sözünü sildim iyi eğlenceler dilerim No:%d" % (nick, no))
        return False, "No:%d bulunamadi." % no


def soz_rastgele(nick):
    """!söz — Rastgele bir soz dondurur (bildirim mesaji ile)."""
    nick = _temizle_nick(nick)
    with _lock:
        if not _sozler:
            return "Henuz soz eklenmemis."
        s = random.choice(_sozler)
        return (
            "%s iste sozun : > %s < ekleyen : %s No:%d "
            "Silmek icin !söz sil No:%d"
            % (nick, s["metin"], s.get("ekleyen", "?"), s["no"], s["no"])
        )


def soz_kullanim_kontrol(nick):
    """!souz kullanim sinirlarini kontrol eder.

    Dondurur: (kullanabilir: bool, kalan_sn:int)
    """
    nick = _temizle_nick(nick)
    simdi = time.time()

    # 1) 10 saniye cooldown
    son = _soz_nick_son.get(nick, 0.0)
    if simdi - son < SOZ_COOLDOWN_SN:
        kalan = int(SOZ_COOLDOWN_SN - (simdi - son)) + 1
        return False, kalan

    # 2) 1 dakikada en fazla 5 kez
    kuyruk = _soz_kullanim.get(nick, deque())
    while kuyruk and kuyruk[0] < simdi - SOZ_PENCERE_SN:
        kuyruk.popleft()
    if len(kuyruk) >= SOZ_MAX_PENCERE:
        kalan = int(SOZ_PENCERE_SN - (simdi - kuyruk[0])) + 1
        return False, kalan

    return True, 0


def soz_kullanim_kaydet(nick):
    nick = _temizle_nick(nick)
    simdi = time.time()
    _soz_kullanim[nick].append(simdi)
    _soz_nick_son[nick] = simdi


_yukle()
