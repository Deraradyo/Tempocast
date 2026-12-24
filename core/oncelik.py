
import ctypes
import os

_NORMAL_PRIORITY_CLASS = 0x00000020
_ABOVE_NORMAL_PRIORITY_CLASS = 0x00008000
_PROCESS_SET_INFORMATION = 0x0200
_PROCESS_QUERY_INFORMATION = 0x0400


def _kernel():
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    k.OpenProcess.argtypes = [ctypes.c_uint, ctypes.c_int, ctypes.c_uint]
    k.SetPriorityClass.restype = ctypes.c_int
    k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    k.GetPriorityClass.restype = ctypes.c_uint
    k.GetPriorityClass.argtypes = [ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    return k


def _handle(k, hak):
    return k.OpenProcess(ctypes.c_uint(hak), ctypes.c_int(False),
                         ctypes.c_uint(os.getpid()))


def _sinif_uygula(sinif):
    try:
        k = _kernel()
        handle = _handle(k, _PROCESS_SET_INFORMATION)
        if not handle:
            return False
        try:
            return bool(k.SetPriorityClass(handle, ctypes.c_uint(sinif)))
        finally:
            k.CloseHandle(handle)
    except Exception:
        return False


def set_priority(yuksek=True):
    return _sinif_uygula(
        _ABOVE_NORMAL_PRIORITY_CLASS if yuksek else _NORMAL_PRIORITY_CLASS)


_THREAD_PRIORITY_NORMAL = 0
_THREAD_PRIORITY_TIME_CRITICAL = 15


def _thread_kernel():
    k = ctypes.windll.kernel32
    k.GetCurrentThread.restype = ctypes.c_void_p
    k.SetThreadPriority.restype = ctypes.c_int
    k.SetThreadPriority.argtypes = [ctypes.c_void_p, ctypes.c_int]
    return k


def ses_thread_oncelik(yuksek=True):
    try:
        k = _thread_kernel()
        return bool(k.SetThreadPriority(
            k.GetCurrentThread(),
            _THREAD_PRIORITY_TIME_CRITICAL if yuksek
            else _THREAD_PRIORITY_NORMAL))
    except Exception:
        return False


def zamanlayici_basla(ms=1):
    try:
        return int(ctypes.windll.winmm.timeBeginPeriod(int(ms))) == 0
    except Exception:
        return False


def zamanlayici_bitir(ms=1):
    try:
        return int(ctypes.windll.winmm.timeEndPeriod(int(ms))) == 0
    except Exception:
        return False


def gecerli_yuksek():
    try:
        k = _kernel()
        handle = _handle(k, _PROCESS_QUERY_INFORMATION)
        if not handle:
            return False
        try:
            return k.GetPriorityClass(handle) == _ABOVE_NORMAL_PRIORITY_CLASS
        finally:
            k.CloseHandle(handle)
    except Exception:
        return False