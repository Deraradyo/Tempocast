import sys
import os
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Windows: yönetici olarak aç, Everyone izinlerini ve Defender istisnalarını
# ilk açılışta kendiliğinden uygula (ağır kısım panel açıldıktan sonra arka
# planda). Başarısızlık uygulamayı durdurmaz.
if sys.platform == "win32":
    try:
        from core import windows_ayarlar as _win_ayarlar
        if _win_ayarlar.yonetici_ile_baslat():
            sys.exit(0)
        # Agir icacls/Defender islemleri arayuz acildiktan sonra arka
        # planda uygulanir; acilisin yavaslamasini engeller.
    except Exception:
        pass

import io as _io

if sys.stdout is None:
    sys.stdout = _io.StringIO()

if sys.stderr is None:
    sys.stderr = _io.StringIO()


def _pyqt_kuruldu():
    if getattr(sys, "frozen", False):
        try:
            import PyQt5
            return True
        except ImportError:
            return False
    try:
        import PyQt5
        return True
    except ImportError:
        pass
    print("PyQt5 kuruluyor (bu islem bir kez yapilir)...")
    try:
        import subprocess
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "PyQt5"],
            stdout=subprocess.DEVNULL,
        )
    except Exception:
        return False
    return True


_dogrulama_pencere = None
_dogrulama_t = None
_periyodik_t = None
_periyodik_timer = None
_periyodik_durdur = False

_LISANS_ATLANIR_HORLAR = ("Sunucuya ulasilamadi", "gecersiz yanit",
                           "Beklenmedik hata")


def _lisans_geri_celinmis(kayit, hata):
    if kayit:
        return False
    h = str(hata or "")
    return bool(h) and not any(a in h for a in _LISANS_ATLANIR_HORLAR)

_lisans_pencere = None

_ACILIS_MIN_SURE = 0.7

_LISANS_PERIYOT_DK = 20


def _lisans_ekranini_goster(window, mesaj=None, yeniden_acilinca=None):
    global _lisans_pencere
    from ui.lisans_ekrani import LisansEkrani
    ekran = LisansEkrani(mesaj=mesaj)

    def _onay(_k):
        if yeniden_acilinca is not None:
            try:
                yeniden_acilinca()
            except Exception:
                pass
        window.show()

    ekran.onaylandi.connect(_onay)

    def _kapaninca(*_a):
        global _lisans_pencere
        _lisans_pencere = None

    ekran.destroyed.connect(_kapaninca)
    _lisans_pencere = ekran
    ekran.show()


def _guncel_surumle_baslat():
    """Lisanssiz calismayi engeller, GitHub'dan degisen dosyalari ceker
    ve indirilen main.py varsa calismayi ona devreder."""
    import importlib
    import runpy
    from PyQt5.QtCore import QEventLoop
    from PyQt5.QtWidgets import QApplication
    from ui.lisans_ekrani import LisansEkrani
    from core import lisans as lisans_mod
    from core import guncelleme

    mesaj = None
    while True:
        kayit, hata = lisans_mod.sunucu_dogrula()
        if kayit or (hata and "Sunucuya ulasilamadi" in str(hata)):
            break
        dongu = QEventLoop()
        ekran = LisansEkrani(mesaj=mesaj)
        ekran.onaylandi.connect(dongu.quit)
        QApplication.instance().aboutToQuit.connect(dongu.quit)
        ekran.show()
        dongu.exec_()
        if not lisans_mod.gecerli_kayit():
            sys.exit(0)
        mesaj = None

    if os.environ.get("TEMPOCAST_GUNCEL_SURUM") == "1":
        return False

    guncelleme.guncelle()
    hedef = guncelleme.yerel_main()
    if not hedef:
        return False

    os.environ["TEMPOCAST_GUNCEL_SURUM"] = "1"
    # RAM'deki lisans durumunu indirilen module aktar (diske yazilmaz).
    for paket in ("core", "ui"):
        p = os.path.join(guncelleme.KOK, paket)
        mod = sys.modules.get(paket)
        if os.path.isdir(p) and mod is not None and hasattr(mod, "__path__"):
            if p not in mod.__path__:
                mod.__path__.insert(0, p)
    if getattr(sys, "frozen", False):
        for imp in list(sys.meta_path):
            if "FrozenImporter" in type(imp).__name__:
                sys.meta_path.remove(imp)
                sys.meta_path.append(imp)
    for ad in list(sys.modules):
        if ad.startswith(("core.", "ui.")):
            sys.modules.pop(ad, None)
    sys.path.insert(0, guncelleme.KOK)
    try:
        yeni = importlib.import_module("core.lisans")
        yeni._ANAHTAR = lisans_mod._ANAHTAR
        yeni._son_basarili = lisans_mod._son_basarili
    except Exception:
        pass
    runpy.run_path(hedef, run_name="__main__")
    return True


def _lisans_periyodik_baslat(window):
    global _periyodik_t, _periyodik_timer, _periyodik_durdur
    from PyQt5.QtCore import QThread, pyqtSignal, QTimer
    from core import lisans as lisans_mod

    _periyodik_durdur = False

    class _PeriyotThread(QThread):
        sonuc = pyqtSignal(object)

        def run(self):
            self.sonuc.emit(lisans_mod.sunucu_dogrula())

    def tur():
        global _periyodik_durdur, _periyodik_t
        if _periyodik_durdur:
            return
        if _periyodik_t is not None and _periyodik_t.isRunning():
            _periyodik_timer = QTimer.singleShot(
                _LISANS_PERIYOT_DK * 60 * 1000, tur)
            return

        def dondu(sonuc):
            global _periyodik_durdur
            kayit, hata = sonuc
            try:
                if kayit:
                    window._log("Lisans sunucuda dogrulandi (periyodik kontrol).")
                elif _lisans_geri_celinmis(kayit, hata):
                    _periyodik_durdur = True
                    window._log(f"Lisans sunucu tarafindan iptal edildi: {hata}")
                    window.hide()
                    _lisans_ekranini_goster(
                        window,
                        mesaj="Lisans anahtariniz gecersiz veya k55.txt listesinden kaldirildi:\n%s\n\n"
                              "Gecerli bir lisans anahtari ile yeniden dogrulayin."
                              % (str(hata or "bilinmiyor")),
                        yeniden_acilinca=lambda: _lisans_periyodik_baslat(window))
                    return
                elif "Sunucuya ulasilamadi" in str(hata):
                    pass
                elif "gecersiz yanit" in str(hata):
                    pass
                else:
                    window._log(f"Lisans sunucu tarafindan reddedildi: {hata}")
            except Exception:
                pass
            if _periyodik_durdur:
                return
            _periyodik_timer = QTimer.singleShot(
                _LISANS_PERIYOT_DK * 60 * 1000, tur)

        def _thread_bitti():
            global _periyodik_t
            if _periyodik_t is not None and not _periyodik_t.isRunning():
                _periyodik_t = None

        t = _PeriyotThread()
        t.finished.connect(_thread_bitti)
        t.sonuc.connect(dondu)
        _periyodik_t = t
        t.start()

    _periyodik_timer = QTimer.singleShot(_LISANS_PERIYOT_DK * 60 * 1000, tur)


_dogrulama_sinifi = None


def _dogrulama_thread_olustur():
    """Lisans dogrulama thread'ini (bir kez tanimlanarak) dondurur."""
    global _dogrulama_sinifi
    if _dogrulama_sinifi is None:
        from PyQt5.QtCore import QThread, pyqtSignal

        class _DogrulamaThread(QThread):
            sonuc = pyqtSignal(object)

            def __init__(self, parent=None):
                super().__init__(parent)
                self.veri = None

            def run(self):
                from core import lisans as lisans_mod
                try:
                    veri = lisans_mod.sunucu_dogrula()
                except Exception as exc:
                    veri = (None, str(exc))
                self.veri = veri
                self.sonuc.emit(veri)

        _dogrulama_sinifi = _DogrulamaThread
    return _dogrulama_sinifi


def _dogrulama_baslat():
    """Lisans sunucu kontrolunu erkenden baslatir (arayuz kurulurken).

    Boylece saniyeler suren ag kontrolu, DJ panelinin hazirlanmasiyla ayni
    anda yapilir ve acilis kisalir. Lisans kaydi yoksa None doner.
    """
    global _dogrulama_t
    try:
        from core import lisans as lisans_mod
        if not lisans_mod.gecerli_kayit():
            return None
    except Exception:
        return None
    t = _dogrulama_thread_olustur()()
    _dogrulama_t = t
    t.start()
    return t


def _acilis_akisi(window, dogrulama_t=None):
    global _dogrulama_pencere, _dogrulama_t
    from PyQt5.QtCore import QTimer
    from core import lisans as lisans_mod
    from ui.dj_panel import AcilisEkrani

    gecerli = lisans_mod.gecerli_kayit()
    if not gecerli:
        _lisans_ekranini_goster(
            window, yeniden_acilinca=lambda: _lisans_periyodik_baslat(window))
        return

    baslama = time.monotonic()
    splash = AcilisEkrani()
    _dogrulama_pencere = splash

    if dogrulama_t is None:
        dogrulama_t = _dogrulama_thread_olustur()()
        _dogrulama_t = dogrulama_t
        dogrulama_t.start()

    _alindi = {"v": False}

    def dondu(sonuc):
        if _alindi["v"]:
            return
        _alindi["v"] = True
        kayit, hata = sonuc
        bekle = max(0.0, _ACILIS_MIN_SURE - (time.monotonic() - baslama))

        def tamamla():
            try:
                splash.tamamlandi()
            except Exception:
                pass
            QTimer.singleShot(250, gecis)

        def gecis():
            global _dogrulama_pencere, _dogrulama_t, _periyodik_durdur
            splash.hide()
            if _dogrulama_t is not None:

                def _t_bitti(_f=None):
                    global _dogrulama_t
                    if (_dogrulama_t is not None
                            and not _dogrulama_t.isRunning()):
                        _dogrulama_t = None

                try:
                    _dogrulama_t.finished.connect(_t_bitti)
                except Exception:
                    pass
                _dogrulama_t.wait(3000)
            _dogrulama_pencere = None
            if _lisans_geri_celinmis(kayit, hata):
                _periyodik_durdur = True
                _lisans_ekranini_goster(
                    window,
                    mesaj="Lisans anahtariniz gecersiz veya k55.txt listesinden kaldirildi:\n%s\n\n"
                          "Gecerli bir lisans anahtari ile yeniden dogrulayin."
                          % (str(hata or "bilinmiyor")),
                    yeniden_acilinca=lambda: _lisans_periyodik_baslat(window))
                return
            window.show()
            try:
                if kayit:
                    window._log("Lisans sunucuda gecerli.")
                else:
                    window._log(f"Lisans sunucu kontrolu basarisiz: {hata}")
            except Exception:
                pass
            _lisans_periyodik_baslat(window)

        if bekle > 0:
            QTimer.singleShot(int(bekle * 1000), tamamla)
        else:
            tamamla()

    splash.show()
    dogrulama_t.sonuc.connect(dondu)
    # Sonuc, baglanti kurulmadan once gelmis olabilir; o durumda elle isle.
    if (not dogrulama_t.isRunning()
            and getattr(dogrulama_t, "veri", None) is not None):
        dondu(dogrulama_t.veri)


def main():
    if not _pyqt_kuruldu():
        print("PyQt5 kurulamadi. Internet baglantisini kontrol edin.")
        input("ENTER'a basin...")
        return
    try:
        from PyQt5.QtWidgets import QApplication, QMessageBox
        from PyQt5.QtGui import QFont, QIcon
        from ui.kurulum_ekrani import KurulumKontrolEkrani, eksik_paketler

        app = QApplication(sys.argv)
        if _guncel_surumle_baslat():
            return
        app.setApplicationName("Okey Radyo v38 Pro Gold")
        app.setStyle("Fusion")

        # Kayitli temayi ilk pencereler olusmadan etkinlestir. Boylece
        # kurulum/lisans gibi ana panelden once acilan ekranlar da dogru
        # renk paletiyle cizilir.
        try:
            from ui.dj_theme import tema_hazirla, load_theme
            tema_hazirla(load_theme())
        except Exception:
            pass

        # Arka planda uretilen gecici ses/kayit dosyalari 10 dk sonra silinir.
        try:
            from core.temizlik import baslat as _temizlik_baslat
            _temizlik_baslat(dakika=10, aralik_saniye=60)
        except Exception:
            pass

        try:
            from core.settings_store import load_config
            from core.oncelik import set_priority
            oncelik = (load_config() or {}).get("dj", {}).get(
                "high_priority", True)
            set_priority(bool(oncelik))
        except Exception:
            pass

        try:
            sys.setswitchinterval(0.001)
        except Exception:
            pass

        try:
            from core.app_paths import resource_path
            icon_path = resource_path("dj_panel.ico")
            if os.path.isfile(icon_path):
                app.setWindowIcon(QIcon(icon_path))
        except Exception:
            pass

        default_font = QFont("Segoe UI", 14)
        app.setFont(default_font)

        window = None

        def panel_baslat():
            nonlocal window
            # Ag kontrolu panel insasiyla paralel calissin (acilista ~4 sn
            # kazanc). Gecersiz kayitta None doner.
            dogrulama_t = _dogrulama_baslat()
            from ui.dj_panel import DJPanel
            window = DJPanel()
            from core.app_paths import SURUM_ADI
            window.setWindowTitle(SURUM_ADI)
            _acilis_akisi(window, dogrulama_t)
            # Windows izinleri/Defender istisnalari ilk açılışta agir
            # olabilir; arayuz hazir olduktan sonra arka planda uygula.
            if sys.platform == "win32":
                try:
                    import threading as _threading
                    from core import windows_ayarlar as _wa
                    _threading.Thread(
                        target=_wa.uygula, daemon=True).start()
                except Exception:
                    pass

        eksik = eksik_paketler()
        if eksik:
            kontrol = KurulumKontrolEkrani(eksik)

            def kurulum_bitti(veri):
                basarili, kalan = veri
                kontrol.close()
                if basarili:
                    panel_baslat()
                else:
                    QMessageBox.critical(
                        None, "Kurulum Hatasi",
                        "Bazi paketler kurulamadi: " + ", ".join(kalan) +
                        "\n\nInternet baglantisini kontrol edip tekrar acin.")
                    app.quit()

            kontrol.bitti.connect(kurulum_bitti)
            kontrol.show()
        else:
            panel_baslat()

        exit_code = app.exec_()
        sys.exit(exit_code)

    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print(f"HATA: {tb}")
        try:
            from PyQt5.QtWidgets import QApplication, QMessageBox
            app = QApplication.instance() or QApplication(sys.argv)
            QMessageBox.critical(None, "Hata", f"Uygulama acilirken hata olustu:\n\n{tb}")
        except Exception:
            pass
        input("\nPencereyi kapatmak icin ENTER'a basin...")


if __name__ == "__main__":
    main()
