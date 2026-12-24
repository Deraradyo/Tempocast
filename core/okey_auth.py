
import base64
import http.cookiejar
import json
import urllib.error
import urllib.parse
import urllib.request

from core.settings_store import load_config

DEFAULT_SITE_NAME = ""

_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/124.0 Safari/537.36"),
    "X-Requested-With": "XMLHttpRequest",
    "Accept": "application/json, text/javascript, */*; q=0.01",
}


def normalize_site_name(site_name):
    value = str(site_name or "").strip()
    if not value:
        return ""
    value = value.strip("/ \\")
    parsed = urllib.parse.urlsplit(value if "://" in value else "https://%s" % value)
    host = (parsed.netloc or parsed.path or value).strip("/ \\")
    host = host.split("/", 1)[0].strip()
    if not host:
        return ""
    return host


def _config_site_name():
    cfg = load_config() or {}
    dj = cfg.get("dj", {}) or {}
    value = dj.get("okey_site_name") or dj.get("okey_site") or ""
    return str(value or "").strip()


def _active_site_name(site_name=None):
    if site_name is not None:
        candidate = str(site_name or "").strip()
        if candidate:
            return normalize_site_name(candidate)
    cfg_value = _config_site_name()
    if cfg_value:
        return normalize_site_name(cfg_value)
    return ""


def _site_headers_for(site_name):
    site = normalize_site_name(site_name)
    headers = {
        "User-Agent": _HEADERS["User-Agent"],
        "X-Requested-With": _HEADERS["X-Requested-With"],
        "Accept": _HEADERS["Accept"],
    }
    if site:
        headers["Referer"] = "https://%s/" % site
        headers["Origin"] = "https://%s" % site
    return headers


LOGIN_URL = "https://%s/php/index.php" % _active_site_name()


def build_login_url(site_name=None):
    site = _active_site_name(site_name)
    if not site:
        return ""
    return "https://%s/php/index.php" % site


def build_site_headers(site_name=None):
    return _site_headers_for(_active_site_name(site_name))


class OkeyAuthError(Exception):
    pass


def _coz(raw):
    if isinstance(raw, str):
        return raw
    try:
        return raw.decode("utf-8")
    except Exception:
        return raw.decode("iso-8859-9", "replace")


class OkeyAuthSession:

    def __init__(self, timeout=30, site_name=None):
        self.timeout = timeout
        self.site_name = _active_site_name(site_name)
        self.login_url = build_login_url(self.site_name)
        self.headers = build_site_headers(self.site_name)
        self.cookies = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cookies))
        self.sid = ""
        self.captcha_png = b""

    def _post(self, data, url=None, timeout=None):
        url = url or self.login_url
        if not url:
            raise OkeyAuthError("Site adresi girilmedi. Ayarlardan Okey site domainini yazin.")
        body = None
        if data is not None:
            body = urllib.parse.urlencode(data).encode("utf-8")
        req = urllib.request.Request(url, data=body, headers=self.headers,
                                     method="POST")
        try:
            with self.opener.open(req, timeout=timeout or self.timeout) as r:
                return _coz(r.read())
        except urllib.error.HTTPError as e:
            raise OkeyAuthError("Sunucu hatasi (HTTP %s)" % e.code)
        except urllib.error.URLError as e:
            raise OkeyAuthError("Siteye ulasilamadi: %s" % (e.reason,))
        except Exception as e:
            raise OkeyAuthError("Baglanti hatasi: %s" % (e,))

    def _sid_guncelle(self):
        for c in self.cookies:
            if c.name.upper() == "PHPSESSID":
                self.sid = c.value
                return
        self.sid = ""

    def fetch_captcha(self):
        raw = self._post({"Komut": "KODAL"})
        try:
            data = json.loads(raw)
            x0 = data["x"][0]
        except Exception:
            raise OkeyAuthError("Guvenlik kodu alinamadi (beklenmeyen yanit).")
        if str(x0.get("k", "")).upper() == "HATA":
            raise OkeyAuthError(str(x0.get("s") or "Guvenlik kodu alinamadi."))
        kod = str(x0.get("s") or "")
        if not kod:
            raise OkeyAuthError("Guvenlik kodu bos geldi.")
        try:
            png = base64.b64decode(kod.split(",", 1)[1])
        except Exception:
            raise OkeyAuthError("Guvenlik kodu resmi cozulemedi.")
        self.captcha_png = png
        self._sid_guncelle()
        return png

    def login(self, nick, sifre, kod):
        nick = str(nick or "").strip()
        sifre = str(sifre or "")
        kod = str(kod or "").strip()
        if not nick:
            raise OkeyAuthError("Nick bos olamaz.")
        if not sifre:
            raise OkeyAuthError("Sifre bos olamaz.")
        if not kod:
            raise OkeyAuthError("Guvenlik kodu bos olamaz.")

        self._sid_guncelle()
        url = self.login_url + ("?sid=" + urllib.parse.quote(self.sid)
                                if self.sid else "")
        raw = self._post({"Komut": "GIRIS", "kull": nick,
                          "sifre": sifre, "gvn": kod}, url=url)
        try:
            data = json.loads(raw)
            x = data["x"]
            x0 = x[0]
        except Exception:
            raise OkeyAuthError("Giris yaniti cozulemedi. Site degismis olabilir.")

        durum = str(x0.get("k", "")).upper()
        if durum in ("HATA", "UYARI"):
            raise OkeyAuthError(str(x0.get("s") or "Giris reddedildi."))
        if durum != "TAMAM":
            raise OkeyAuthError("Beklenmeyen giris yaniti: %s" % durum)
        try:
            x1 = x[1]
            hash_ = str(x1.get("t") or "").strip()
            kanonik = str(x1.get("k") or nick).strip() or nick
        except Exception:
            raise OkeyAuthError("Giris basarili gorunuyor ama hash alinamadi.")
        if not hash_:
            raise OkeyAuthError("Giris basarili gorunuyor ama hash bos geldi.")
        return {
            "nick": kanonik,
            "hash": hash_,
            "odalar": x0.get("s") or [],
        }


def hash_al(nick, sifre, kod, session=None, site_name=None):
    s = session or OkeyAuthSession(site_name=site_name)
    return s.login(nick, sifre, kod)
