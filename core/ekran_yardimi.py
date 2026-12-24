

def ekran_boyutu():
    try:
        from PyQt5.QtWidgets import QApplication
        a = QApplication.instance()
        if a is not None and a.primaryScreen() is not None:
            g = a.primaryScreen().availableGeometry()
            return (int(g.width()), int(g.height()))
    except Exception:
        pass
    try:
        import ctypes
        import os
        if os.name == "nt":
            u = ctypes.windll.user32
            w, h = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
            return (int(w), int(h))
    except Exception:
        pass
    return (1920, 1080)


def boyut_ayarla(istenen):
    w, h = istenen
    ew, eh = ekran_boyutu()
    if ew and eh:
        w = min(int(w), max(400, int(ew) - 40))
        h = min(int(h), max(300, int(eh) - 60))
    return (int(w), int(h))