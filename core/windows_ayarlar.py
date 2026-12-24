"""Windows izinleri, yönetici açılışı ve Defender istisnaları.

Uygulama ilk açılışta (veya program yolu/sürümü değiştiğinde) kendiliğinden:

* kendi klasörüne ``Everyone:(RX)`` (okuma + çalıştırma),
* veri klasörüne ``Everyone:(M)`` (değiştirme) izni verir,
* program klasörünü, veri klasörünü ve ``OkeyRadyoV38ProGold.exe``
  işlem adını Microsoft Defender istisnalarına ekler,
* yönetici olarak açılmadıysa UAC penceresiyle yönetici olarak yeniden başlar.

İşlemler tekrarlanabilir (idempotent): bir kez uygulandıktan sonra sonraki
açılışlarda komut çalıştırılmaz. Her adım hata vermez; bir şey başarısız
olsa bile uygulama normal şekilde açılmaya devam eder.
"""

import os
import subprocess
import sys

_SURUM = "v38"
_FLAG = "--yonetici-modu"
_MARKER_ADI = "windows_ayarlar_v38.db"
_TABLO = "durum"
_EXE_ADI = "OkeyRadyoV38ProGold.exe"


def _win32():
    return sys.platform == "win32"


def _yol(tur):
    try:
        from core.app_paths import app_dir, data_dir
        return app_dir() if tur == "app" else data_dir()
    except Exception:
        if tur == "app":
            if getattr(sys, "frozen", False):
                return os.path.dirname(sys.executable)
            return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        taban = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(taban, "OkeyRadyoV37")


def _marker_yolu():
    try:
        from core.app_paths import db_path
        return db_path(_MARKER_ADI)
    except Exception:
        return os.path.join(_yol("data"), _MARKER_ADI)


def admin_mi():
    """Gerçekten yükseltilmiş (elevated) yönetici yetkisi var mı?"""
    if not _win32():
        return True
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def _tirnakla(deger):
    return '"' + str(deger).replace('"', '\\"') + '"'


def _ps_kacis(deger):
    return str(deger).replace("'", "''")


def _komut_calistir(komut, zaman_asimi=90):
    try:
        bayraklar = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        p = subprocess.run(
            komut, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            creationflags=bayraklar, timeout=zaman_asimi)
        try:
            cikti = (p.stdout or b"").decode("utf-8", "replace")
        except Exception:
            cikti = ""
        return p.returncode == 0, cikti.strip()
    except Exception as exc:
        return False, str(exc)


def everyone_izni():
    """Program ve veri klasörlerine güvenli Everyone izni verir.

    Program klasörü yalnızca okuma/çalıştırma (RX); veri klasörü değiştirme
    (M). Tam kontrol (F) asla verilmez.
    """
    if not _win32():
        return True, "Windows değil, atlandı"
    if not admin_mi():
        return False, "yönetici yetkisi yok"

    win = os.environ.get("WINDIR", r"C:\Windows")
    icacls = os.path.join(win, "System32", "icacls.exe")
    if not os.path.isfile(icacls):
        icacls = "icacls"

    gorevler = [
        (_yol("app"), "(RX)"),
        (_yol("data"), "(M)"),
    ]
    hatalar = []
    for klasor, izin in gorevler:
        if not os.path.isdir(klasor):
            continue
        ok, mesaj = _komut_calistir(
            [icacls, klasor, "/grant", "*S-1-1-0:" + izin, "/T", "/C"],
            zaman_asimi=120)
        if not ok:
            hatalar.append("%s: %s" % (os.path.basename(klasor), mesaj[:120]))
    if hatalar:
        return False, "; ".join(hatalar)
    return True, "Everyone izinleri uygulandı"


def defender_istisna():
    """Programı ve veri klasörünü Defender istisnalarına ekler."""
    if not _win32():
        return True, "Windows değil, atlandı"
    if not admin_mi():
        return False, "yönetici yetkisi yok"

    win = os.environ.get("WINDIR", r"C:\Windows")
    ps = os.path.join(win, "System32", "WindowsPowerShell", "v1.0",
                      "powershell.exe")
    if not os.path.isfile(ps):
        ps = "powershell.exe"

    yollar = [_yol("app"), _yol("data")]
    yollar = [_ps_kacis(p) for p in yollar if p and os.path.isdir(p)]
    if not yollar:
        return False, "istisna eklenecek klasör bulunamadı"

    yollar_ks = ",".join("'%s'" % p for p in yollar)
    komut_ici = (
        "$ErrorActionPreference='Stop'; "
        "$mp = Get-MpPreference; "
        "foreach ($p in @(%s)) { "
        "  if ($mp.ExclusionPath -notcontains $p) { "
        "    Add-MpPreference -ExclusionPath $p } }; "
        "$mp = Get-MpPreference; "
        "if ($mp.ExclusionProcess -notcontains '%s') { "
        "  Add-MpPreference -ExclusionProcess '%s' }; "
        "'OK'" % (yollar_ks, _ps_kacis(_EXE_ADI), _ps_kacis(_EXE_ADI))
    )
    ok, mesaj = _komut_calistir([
        ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
        "-Command", komut_ici], zaman_asimi=90)
    if not ok or "OK" not in mesaj:
        return False, (mesaj or "Defender komutu başarısız")[:200]
    return True, "Defender istisnaları eklendi"


def _ayarlandi_mi():
    try:
        from core.db_store import kv_oku
        kayit = kv_oku(_marker_yolu(), _TABLO)
        return (kayit.get("surum") == _SURUM and
                kayit.get("app") == _yol("app") and
                kayit.get("data") == _yol("data"))
    except Exception:
        return False


def _ayarlandi_yaz():
    try:
        from core.db_store import kv_yaz
        kayit = {"surum": _SURUM, "app": _yol("app"), "data": _yol("data")}
        kv_yaz(_marker_yolu(), kayit, _TABLO)
    except Exception:
        pass


def uygula(force=False):
    """Tüm Windows ayarlarını tek seferde uygular (hata fırlatmaz)."""
    sonuc = {"admin": admin_mi(), "izin": None, "defender": None,
             "atlandi": False}
    if not _win32() or not sonuc["admin"]:
        sonuc["atlandi"] = True
        return sonuc
    if not force and _ayarlandi_mi():
        sonuc["atlandi"] = True
        return sonuc

    sonuc["izin"] = everyone_izni()
    sonuc["defender"] = defender_istisna()
    if ((sonuc["izin"] or (False,))[0] and
            (sonuc["defender"] or (False,))[0]):
        _ayarlandi_yaz()
    return sonuc


def yonetici_ile_baslat():
    """Yönetici değilse UAC ile yükseltilmiş kopyayı açar.

    Döndürdüğü ``True`` değeri, yeni sürecin başlatıldığını ve mevcut
    sürecin kapanması gerektiğini gösterir.
    """
    if not _win32() or admin_mi() or _FLAG in sys.argv:
        return False
    try:
        import ctypes
        if getattr(sys, "frozen", False):
            exe = sys.executable
            arglar = [a for a in sys.argv[1:] if a != _FLAG]
        else:
            exe = sys.executable
            betik = os.path.abspath(sys.argv[0])
            arglar = [_tirnakla(betik)]
            arglar += [_tirnakla(a) for a in sys.argv[1:] if a != _FLAG]
        parametreler = " ".join([_FLAG] + arglar).strip()
        rc = ctypes.windll.shell32.ShellExecuteW(
            None, "runas", exe, parametreler,
            os.getcwd() or _yol("app"), 1)
        return int(rc) > 32
    except Exception:
        return False


def durum():
    """Tanılama için kısa durum sözlüğü."""
    return {
        "admin": admin_mi(),
        "ayarlandi": _ayarlandi_mi(),
        "program": _yol("app"),
        "veri": _yol("data"),
        "exe_istisnasi": _EXE_ADI,
    }
