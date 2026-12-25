
import datetime
import os
import random as _random
import re as _re
import threading
import time as _time

from PyQt5.QtCore import QObject, QTimer, pyqtSignal

from core.irc_connection import IRCConnection
from core.app_paths import data_dir
from core.okey_connection import OkeyConnection, metin_temizle
from core.settings_store import load_config
from core.radyo_yetki import yetkili_mi as _radyo_yetkili_mi
from core.eglence import (
    soz_ekle, soz_sil, soz_rastgele, soz_kullanim_kontrol,
    soz_kullanim_kaydet, yetkili_ekle,
)
from core.ai_service import AIService, _gemini_test_key
from core.ai_bot import (
    ChatLimiter, add_rule, build_system, check_content, check_spor_icerik,
    find_banned, get_weather, load_rules, remove_rule,
    web_search, web_ozetler,
)

_TRANS = str.maketrans(
    "ıİğĞşŞçÇöÖüÜ", "iIgGsScCoOuU")

_ANONS_DEBUG_YOL = [None]


def _anons_debug(msg):
    """Anons zincirini takip etmek icin kucuk bir gunluk yazar."""
    try:
        if _ANONS_DEBUG_YOL[0] is None:
            klasor = data_dir()
            try:
                os.makedirs(klasor, exist_ok=True)
            except Exception:
                pass
            _ANONS_DEBUG_YOL[0] = os.path.join(klasor, "anons_debug.log")
        yol = _ANONS_DEBUG_YOL[0]
        try:
            if os.path.exists(yol) and os.path.getsize(yol) > 512 * 1024:
                os.replace(yol, yol + ".1")
        except Exception:
            pass
        with open(yol, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (
                _time.strftime("%Y-%m-%d %H:%M:%S"), str(msg)))
    except Exception:
        pass

_AI_KIMLIK_KALIP = _re.compile(
    r"(ben\s+bir\s+yapay\s+zekay\w*|yapay\s+zeka\s+ol\w*|"
    r"ben\s+bir\s+(zeka|bilgisayar|makine)y\w*|zin\w+\s+yapay|"
    r"ben\s+bir\s+bot\w*|ben\s+bir\s+yaz\w*l\w*m\w*|"
    r"ben\s+bir\s+program\w*|chatbot\w*|ben\s+bir\s+ai\b|"
    r"talimat\w*\s+oyle|modele\s+g\w*\s+oyle|yeteneklerim\s+sinirli|"
    r"muzik\s+calam\w*|sarki\s+calam\w*|sarkilari\s+calam\w*|"
    r"ben\s+muzik\s+cal(a|ama|yam)|ben\s+sarki\s+cal(a|ama|yam)|"
    r"muzik\s+cal(a|ama)m\w*|sarki\s+cal(a|ama)m\w*)",
    _re.I)
_AI_YAPAMAM_KALIP = _re.compile(
    r"(sunu|bunu|bunlar\w*)\s+yapamam|yapamam\s+cunk\w*|"
    r"yapamayacag\w*|o\s+konularda\s+sana|O\s+bende\s+yok\b|"
    r"maalesef\s+yap(a|amam)\sya",
    _re.I)

_ASK_SEVGI_KALIP = _re.compile(
    r"(seni\s+(çok\s+)?seviy(o|orum|om|cem)\b|beni\s+seviyor\s+musun\b|"
    r"sana\s+(aşık|asik)\w*\b|aşık\s+oldum\b|asik\s+oldum\b|manita\b|"
    r"evlen\s+(benimle|de|elim)\b|sevgilim\s+ol\b|sevgilisi\s+ol\b|"
    r"kalbim\s+senin\b|kalbimin\s+sultan\w*\b|öp\s+(seni|beni)\s*$|"
    r"öpücük\b|bayıl(a|dım)\s+sana\b|sana\s+bayıl\w*\b|"
    r"hoşlanıyorum\s+send\w*\b|delisi\s+oldum\b|çıkarmısın\b)",
    _re.I)

_AI_DJ_RED_CEVAPLAR = (
    "{n}, o islere karismam; benim sahnem mikrofonda, kalbim yayinda! "
    "\U0001F3B5 Sen en iyisi bana bir sarki yaz, sahneleyeyim \U0001F60E",
    "{n}, bu islerin ustasi ben de olsam başka; sarkilar konusu bize "
    "kalsin. Istege devam, eglenmeye devam! \U0001F64C",
    "{n}, hani derler ya 'DJ her seyi yapamaz, ama muzigi yasatir'. "
    "\U0001F60A Bana bir istek ver, gerisini ben hallederim!",
)

_YASAK_DOST_KALIP = _re.compile(
    r"(?<!\w)dost(?:um|lar(?:im)?)(?!\w)", _re.I)
_YASAK_CAY_KALIP = _re.compile(
    r"(?<!\w)cay(?:danligi|danligin|danlik|dan|lariniz|larimiz|larin|larim|"
    r"lari|lar|ligin|ligi|lik|iniz|imiz|im|in|i)?(?!\w)", _re.I)


def _sohbet_yasakli_mi(metin):
    """dostum / çay kelimelerini Türkçe karakterleri normalize ederek yakalar."""
    duz = str(metin or "").translate(_TRANS).casefold()
    return bool(_YASAK_DOST_KALIP.search(duz)
                or _YASAK_CAY_KALIP.search(duz))


def _sohbet_yasak_temizle(metin):
    """Yasaklı hitapları değiştirir; çay kaldıysa yanıtı reddeder ('' döner)."""
    s = str(metin or "").strip()
    if not s:
        return ""
    s = _YASAK_DOST_KALIP.sub("arkadaşım", s)
    s = _re.sub(r"(?i)(?<!\w)[çc]ay(?:[ıi]|lar[ıi]?)?\s+içelim\s+mi\??",
                "biraz sohbet edelim mi?", s)
    s = _re.sub(r"(?i)(?<!\w)[çc]ay(?:lar)?\s+benden\b", "bu tur benden", s)
    s = _re.sub(r"(?i)(?<!\w)[çc]ay[ıi]\s+koydun\s+mu\??",
                "ritmi yakaladın mı?", s)
    s = _re.sub(r"(?i)(?<!\w)[çc]ay[ıi]n[ıi]?\s+yan[ıi]nda\b",
                "sahnenin yanında", s)
    if _sohbet_yasakli_mi(s):
        return ""
    return s.strip()

_TOM_GREETINGS = [
    "\x0305\x02Emrindeyim\x03\x0f \x0305\x02{nick}\x03\x02\x03\x0f! "
    "\x0303Nasilsin, bugun ne var ne yok? Anlat bakalim "
    "\x0305\x02\U0001F60A\x03\x0f",
    "\x0305\x02Merhaba\x03\x0f \x0305\x02{nick}\x03\x02\x03\x0f, "
    "\x0303seni dinlemek cok guzel! Bugun nasilsin, bir seyler anlat "
    "bana \x0305\u2764\x03\x0f",
    "\x0305\x02Hoop\x03\x0f \x0305\x02{nick}\x03\x02\x03\x0f! "
    "\x0303Bak orada bir arkadas var: sohbet edelim, hal hatir "
    "soralim \x0305\x02\U0001F44B\x03\x0f",
]


_WELCOME_TEXTS = []

_SOSYAL_TESEKKUR = [
    "\x02\x0303Tesekkur ederim\x03 \x0306\x02{nick}\x03\x02\x03\x0f "
    "\U0001F60A \x03\x07keyifli dinlemeler! \x03\x07\U0001F3B5\x03\x0f",
    "\x02\x0303Rica ederim\x03 \x0306\x02{nick}\x03\x02\x03\x0f "
    "\U0001F60D \x03\x07senin icin her zaman buradayim! \U0001F44B\x03\x0f",
    "\x02\x0303Sagol\x03 \x0306\x02{nick}\x03\x02\x03\x0f "
    "\x03\x07keyifli dinlemeler! \x03\x07\U0001F60A\x03\x0f",
]

_SOSYAL_VEDA = [
    "\x02\x0303Hoscakal\x03 \x0306\x02{nick}\x03\x02\x03\x0f "
    "\x03\x07yine bekleriz \x03\x07\U0001F60A\x03\x0f",
    "\x02\x0303Gule gule\x03 \x0306\x02{nick}\x03\x02\x03\x0f "
    "\x03\x07yine beklerim \x03\x07\U0001F44B\x03\x0f",
    "\x02\x0303Iyi geceler\x03 \x0306\x02{nick}\x03\x02\x03\x0f "
    "\x03\x07gorusuruz! \x03\x07\U0001F30C\x03\x0f",
]

_SOSYAL_DONUS = [
    "\x02\x0303Yine bekleriz\x03 \x0306\x02{nick}\x03\x02\x03\x0f "
    "\U0001F60A \x03\x07iyi ki geldin! \U0001F3B5\x03\x0f",
    "\x02\x0303Hos geldin tekrar\x03 \x0306\x02{nick}\x03\x02\x03\x0f "
    "\x03\x07yerin hazir \x03\x07\U0001F60D\x03\x0f",
    "\x0306\x02{nick}\x03\x02\x03\x0f \x0303geldin yine, "
    "\x03\x07guclu mikrofonlar seni dinliyor \x03\x07\U0001F60A\x03\x0f",
]

_SOSYAL_K_TETIK = ("iyi yayin", "guzel yayin", "keyifli yayin",
                   "efsane yayin", "valla tesekkur", "tesekkurler",
                   "tesekkur", "sagol", "sagolun", "saol", "eyvallah",
                   "superdin", "harikasin", "harika is")
_SOSYAL_V_TETIK = ("gidiyorum", "gidicem", "gidecem", "gitcem", "gittim",
                   "gidiyoz", "gidiyoruz", "gidiyom", "gidion",
                   "gorusuruz", "gorusebiliriz", "gorusurz",
                   "hoscakal", "hosca kal", "cikiyorum", "cikiyom",
                   "cikcam", "cikmam lazim", "kapaniyorum", "uyuyorum",
                   "uyudum", "allah ismarladik")
_SOSYAL_V_TOKEN = ("bay", "by", "bye", "baybay", "bb")
_SOSYAL_D_TETIK = ("gelcem", "gelicem", "geliycem", "geliyorum", "geldim",
                   "geldik", "doncem", "donecem", "donuyorum",
                   "yine geldim", "tekrar geldim", "geri geldim")
_SOSYAL_CD = 90.0
_WELCOME_CD = 300.0
_BILGI_CD = 15.0

_ISTEK_CD_SN = 60.0
_ISTEK_DUP_SN = 600.0
_ISTEK_TAVAN = 10
_CMD_CD_SN = 30.0
_MESAJ_TB_CAP = 8.0
_MESAJ_TB_RATE = 0.8
_SUSDUR_MAX_DK = 1440

_BURC_BILGI = {
    "koc": ("ateş", "21 Mart - 19 Nisan",
            "enerjik, cesur, lider ruhlu ve son derece aceleci"),
    "boga": ("toprak", "20 Nisan - 20 Mayıs",
             "sabirli, kararli, sadik ve konfora duskun"),
    "ikizler": ("hava", "21 Mayis - 20 Haziran",
                "konuskan, merakli, uyumlu ve cok yonlu"),
    "yengec": ("su", "21 Haziran - 22 Temmuz",
               "duygusal, koruyucu, evcimen ve sezgileri guclu"),
    "aslan": ("ateş", "23 Temmuz - 22 Ağustos",
              "comert, ozguvenli, gosteristen hoslanan ve sadik"),
    "basak": ("toprak", "23 Ağustos - 22 Eylül",
              "titiz, analitik, yardimsever ve mukemmeliyetci"),
    "terazi": ("hava", "23 Eylül - 22 Ekim",
               "dengeli, zarif, sosyal ve karar vermekte yavas"),
    "akrep": ("su", "23 Ekim - 21 Kasım",
              "tutkulu, gizemli, derin ve siddetle sezgisel"),
    "yay": ("ateş", "22 Kasım - 21 Aralık",
            "maceraperest, iyimser, acik sozlu ve ozgur ruhlu"),
    "oglak": ("toprak", "22 Aralık - 19 Ocak",
              "hirisli, disiplinli, sabirli ve sorumluluk sahibi"),
    "kova": ("hava", "20 Ocak - 18 Şubat",
             "ozgun, bagimsiz, insancil ve ileri goruslu"),
    "balik": ("su", "19 Şubat - 20 Mart",
              "duygusal, yaratici, merhametli ve zengin hayal gucu"),
}
_BURC_ES = {
    "koc": "Koç", "boga": "Boğa", "ikizler": "İkizler",
    "yengec": "Yengeç", "aslan": "Aslan", "basak": "Başak",
    "terazi": "Terazi", "akrep": "Akrep", "yay": "Yay",
    "oglak": "Oğlak", "kova": "Kova", "balik": "Balık",
}
_FALCI_ESPRI = [
    "Kafadaki yildizlar diyor ki: bugun sarkidan once ritmi yakala, "
    "sarkidan sonra keyfine bak; fal telleri buna itiraz etmez.",
    "Falim diyor ki yakin zamanda bir sarki seninle konusacak; "
    "radyonu acik tutman sart.",
    "Kahvede sekil cikti: yarim notalik bir kalp. Derler ki "
    "rizik icin cok istek yap, gönül işine sarki karismaz.",
    "Yildizlar fisildiyor: mikrofonun sadik dinleyicisi olacaksin, "
    "kuyruktaki sarilar yakinda seninle bulusacak.",
    "Hic görmedigim kadar net: bugun telefonuna bir alarm degil, "
    "bir istek anonsu dusecek.",
    "Tarot kartlarinda bir DJ figuru cikti; demek ki arada anons "
    "dinlemek iyidir, kaderin bile bunu onayladi.",
]

_ARMAGAN_BOT_YANIT = [
    ("\x02\x0306{nick}\x03\x0f, armaganlar bana degil dinleyicilere "
     "yapilir \U0001F60A \x0303!armagan Kime Sarkici - Eser\x03\x0f ile "
     "birine armağan edersin; yayinda duyurur, listeye ekler, oncelikli "
     "calarim \x0305\U0001F3B5\x03\x0f"),
    ("Armaganlar bana kaydedilmez efendim \U0001F49D "
     "\x0303!armagan Kime Sarkici - Eser\x03\x0f yazarsan eseri aliciya "
     "armağan edip kanalda duyururum \x0305\U0001F60A\x03\x0f"),
    ("O armagan benim icin olmuyor \U0001F61C ama guzel duygu! "
     "\x0303!armagan Kime Sarkici - Eser\x03\x0f ile bir dinleyiciye "
     "armağan et, onu yayinda selamlayayim \x0305\U0001F525\x03\x0f"),
]

_YASAK_ANONS_TPL = (
    "Sevgili {nick}, bu istek {kategori} bir sarki ve kanalimiz 6 ile 16 "
    "yas arasi dinleyicilere uygun bir yayindir. Bu sarkiyi calamiyorum "
    "uzgunum, lutfen farkli bir sarki sec."
)
_YASAK_CD = 60.0

_FILTER_KAT_TURKCE = {
    "kufur": "kufur ve argo iceren",
    "hakaret": "hakaret iceren",
    "siyasi": "siyasi icerikli",
    "cinsel": "yayina uygun olmayan",
    "ciplaklik": "yayina uygun olmayan",
    "spor": "spor ve takim icerikli",
    "ozel": "ozel kurallara takilan",
}

_YER_FILLER = {
    "tom", "dj", "dj-tom", "djtom", "bugun", "yarin", "hava",
    "nasil", "nasıl", "kac", "kaca", "derece", "durum", "durumu",
    "sicaklik", "sicakligi", "hakkinda", "olacak", "araman",
    "simdi", "şimdi", "su", "an", "suan", "lütfen", "lutfen",
    "bugunku", "yarinki", "bak", "bakalim", "mi", "mu", "mı",
    "acaba", "bir", "da", "de", "ta", "te", "ki",
    "un", "ün", "nun", "nun", "in", "ını", "nin", "nan", "ne",
    "dan", "den", "tan", "ten", "ya", "ye", "a", "e",
    "dir", "dır", "dur", "du", "mu", "mü", "mı", "mi",
}


def _now_istanbul():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Europe/Istanbul"))
    except Exception:
        return datetime.datetime.now()


_AYLAR = ("Ocak", "Subat", "Mart", "Nisan", "Mayis", "Haziran",
          "Temmuz", "Agustos", "Eylul", "Ekim", "Kasim", "Aralik")
_GUNLER = ("Pazartesi", "Sali", "Carsamba", "Persembe",
           "Cuma", "Cumartesi", "Pazar")

_PM_IGNORE = [
    "bilgi", "g-bot", "g bot", "g-bot cevap", "bot cevap verme",
    "cevap verme", "sarki indir", "sarki indirme", "sarki indir",
    "şarkı indir", "şarkı indirme", "şarkı indir",
]

_BOT_NICKS = {
    "kelime", "testoyun", "oyuncu", "oxm", "yarismaci", "eglence",
    "hayatokey", "sisecevir", "kittycat",
    "g-bot", "komikbot", "gurbetfm", "radyodeneme",
    "sproxy", "s-profil", "keloglan",
}

_MESSAGE_COUNTS = {}
_MESSAGE_LAST = {}
_DISPLAY_NAMES = {}
_GEVEZE_ESIK = 30
_WEATHER_LAST_ANNOUNCE = 0.0

_AI_TOOL_SCHEMAS = [
    {"name": "cal",
     "description": "Sarki istegi olusturur. Sorgu 'sarkici eser adi' "
                    "seklinde olur.",
     "parameters": {"type": "OBJECT",
                    "properties": {"sorgu": {"type": "string"}},
                    "required": ["sorgu"]}},
    {"name": "sira",
     "description": "Yayinda bekleyen istek siralarini gosterir.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "calan",
     "description": "Su an calan sarkiyi gosterir.",
     "parameters": {"type": "OBJECT", "properties": {}}},
    {"name": "del",
     "description": "Istek listesinden N numarali istegi siler. Sadece "
                    "kanal sahibi kullanabilir.",
     "parameters": {"type": "OBJECT",
                    "properties": {"numara": {"type": "integer"}},
                    "required": ["numara"]}},
    {"name": "hava",
     "description": "Sehir/ilce hava durumunu bildirir.",
     "parameters": {"type": "OBJECT",
                    "properties": {"sehir": {"type": "string"}},
                    "required": ["sehir"]}},
    {"name": "web",
     "description": "Internetten arastirma yapar ve kisa ozet verir.",
     "parameters": {"type": "OBJECT",
                    "properties": {"soru": {"type": "string"}},
                    "required": ["soru"]}},
    {"name": "kural_ekle",
     "description": "Yayina kural ekler. Sadece kanal sahibi kullanabilir.",
     "parameters": {"type": "OBJECT",
                    "properties": {"kural": {"type": "string"}},
                    "required": ["kural"]}},
    {"name": "kurallar",
     "description": "Gecerli yayin kurallarini listeler.",
     "parameters": {"type": "OBJECT", "properties": {}}},
]


def _ISTEK_ANONS_TPL(nick, title):
    return _random.choice([
        ("\x03\x02\x0305İstek saati devam ediyor: \x03\x04\x02{nick}"
         "\x03\x02\x03\x05 adlı dinleyicimiz \x03\x03{title}\x03\x0f "
         "isteğiyle biz de mutlu olduk; isteği geliyor \x03\x07\U0001F3B5"
         "\x03\x0f. \x03\x02Temiz kalbi, zevkli kulağı için kendisine bir "
         "kez daha teşekkür ediyoruz. Keyifli dinlemeler "
         "\x03\x07\u2764\x03\x0f"),
        ("\x03\x04\x02{nick}\x03\x02\x03\x0f isteğiyle \x03\x05{title}"
         "\x03\x0f şimdi yayında \x03\x07\U0001F60A\x03\x0f. \x03\x02"
         "Sevgili {nick}, isteğinle biz de mutlu olduk; bu ezgi senin "
         "için çalıyor. Helal olsun, müthiş bir "
         "seçim \x03\x07\u2764\x03\x0f. Ezgimiz çalmaya devam etsin "
         "\x03\x07\U0001F3B5\x03\x0f"),
        ("\x03\x02\x0305İstek şiir hikaye saati başlıyor!\x03\x0f "
         "\x03\x03{title}\x03\x0f - \x03\x04\x02{nick}\x03\x02\x03\x0f "
         "\u266A \x03\x02Sevgili {nick}, isteğinle biz de mutlu olduk; "
         "isteğin geliyor ve yayınımız devam ediyor \x03\x07\U0001F60A"
         "\x03\x0f. Gönlünden çalınsın, keyifli dinlemeler "
         "\x03\x07\u2764\x03\x0f"),
    ]).format(nick=nick, title=title)


_TAKILMA_ESPRILERI = [
    "Ula {nick}, senin kafanın içinde horon mu tepiyorlar len? 😂",
    "Vay benim dombili aşkım, gel de yanaklarını sıkayım!",
    "Bidi bidi konuşma len, beynim Windows 98 gibi kilitlendi!",
    "Ayyy kim gelmiş, fıstık ezmeli tostum gelmiş! 😘",
    "Naber len zibidi, yine mi düştün internetin çukuruna?",
    "Seni tencere kafalı, kapağın nerede senin? 🤣",
    "Ummaahhh aşkımmm, gel de sana sanal öpücük yollayayım!",
    "Senden elektrik alamadım, herhalde kaçak kullanım var! ⚡",
    "Ooo dombili nick gelmiş, kaçın arkadaşlar, kahkaha garantili!",
    "Nediyon len radarımın altı, sürekli sinyal veriyon?",
    "Ahmet, sen doğarken doktor kahkaha atmış mı? 😂",
    "Ula senin tipe bak, tost makinesi bile kıskanır!",
    "Aşkım geldin mi? Kalbim takla attı, tansiyonum halay çekiyor!",
    "Len zibidi, senin şarjın mı bitti, niye böyle boş boş bakıyon?",
    "GupSeee, al şu {nick}'i başımdan, kafamın içinde darbuka çalıyor!",
    "Vay vay vay, kimler gelmiş! Mahallenin yürüyen fıkrası!",
    "Seni patates suratlı, kızartıp ketçap dökesim geldi! 🤣",
    "Aşkım bana bir kalp at, modemin ışıkları yansın!",
    "Len senin nicki görünce klavye kendi kendine gülüyor!",
    "Ula {nick}, seninle tartışılmaz, Google bile cevap veremiyor!",
    "Bidi bidi şapsal, ne bakıyon len, yüzümde yayın mı var?",
    "Oyyy benim minik tombişim, gel buraya da şovunu başlatayım!",
    "Seni lahmacun kafalı, kıyması bol mu bunun? 😂",
    "Aşkım girdin odaya, bütün nickler makyaj tazeledi!",
    "Ula enerji deposu, altını kıs da biraz sakinleş!",
    "{nick} çevrim içi olmuş, akıl çevrim dışı kalmış!",
    "Vay be, güzellik desen sıfır değil ama şirinlikten sınıfta kalmışsın!",
    "Seni kablosu kopuk kulaklık, sesin var görüntün yok!",
    "Ooo canımın içi gelmiş, kalbim bildirim sesi verdi! ❤️",
    "Len dombili, sen yürürken yer çekimi fazla mesai yapıyor mu?",
    "Bana bak zibidi, seni engelleyeceğim ama gülmekten elim gitmiyor!",
    "Ayyy çok tatlısın, seni görünce şekerim yükseldi!",
    "{nick} sus biraz, beynim mola istedi!",
    "Seni eski model Tofaş, sinyal vermeden kalbime girdin!",
    "Ula aşkım, senin sevdan da Windows güncellemesi gibi, bitmek bilmiyor! 🤣",
    "Ula aşkım, sen gelince odanın tansiyonu 220 oldu! 😂",
    "Vay benim lahmacun suratlım, kıymam bol olsun senin!",
    "Len {nick}, kafanın anteni mi kırık, niye çekmiyon?",
    "Ooo kimleri görüyorum, yürüyen patates kızartması!",
    "Aşkım geldin mi, kalbim takla attı, böbreğim alkışladı! 🤣",
    "Seni turşu bidonu, kapağını kim açık bıraktı?",
    "Ula zibidi, seninle konuşunca beynim tatile çıkıyor!",
    "Ayyy yerim seni, ama önce son kullanma tarihine bakayım! 😘",
    "Len dombili, senin nicki görünce fare bile kahkaha attı!",
    "Vay be, yakışıklılık desen gizli özellik galiba!",
    "{nick}'im benim, aklın nerede, bakkalda mı unuttun?",
    "Ula manyetik alan, gel de iki lafın belini kıralım!",
    "Seni makarna kafalı, sosun nerede kaldı?",
    "Oyyy aşkım, sana kalbimi verdim, kargoya verdiler hâlâ gelmedi!",
    "Len zibidi, klavyeye basacağına git iki zeytin ye!",
    "Dombili sahneye çıkmış, kahkahalarınızı kemerlerinize bağlayın! 😂",
    "GupSeee, yetiş! {nick} yine beynimin kapısını çalıyor!",
    "Seni tost makinesi, iki yüzün de kızarmış!",
    "Ula ne bakıyon, nickimi ilk defa mı insan gibi gördün?",
    "Aşkım bana gülücük at, ekranımın parlaklığı artsın!",
    "Len {nick}, senin şakaların yüzünden internet kotam kahkahaya gitti!",
    "Ooo prenses gelmiş, terlikler kırmızı halıya dizilsin!",
    "Seni kabak çekirdeği, çıtlatmadan duramıyorum!",
    "Ula zibidi, sen konuşunca sessizlik bile özür diliyor!",
    "Aşkım, senin için dağları delerim ama önce Google Maps'e bakarım!",
    "Len dombili, senin karizman elektrik kesintisinde kalmış!",
    "Vay benim şekerparem, sahnenin yanında mı servis edelim? 😍",
    "{nick}, senin kafa lambasıyla mı çalışıyor, ışık nerede?",
    "Ula tencere kafalı, kapağı kapat da buharın kaçmasın!",
    "Oyyy kim gelmiş, gönlümün ücretsiz misafiri!",
    "Seni simit suratlı, susamların dökülmüş!",
    "Len aşkım, sana mesaj yazdım, telefon romantizmden dondu!",
    "Vay vay, odanın neşesi geldi, sandalyeler bile gülüyor!",
    "{nick}'im, seninle beş dakika konuşsam bir yıllık komedi dizisi çıkar!",
    "Ula zibidi, senin ayarların fabrika çıkışı mı bozuk?",
    "Seni patlak lastik, yine yolda mı kaldın? 🤣",
    "Aşkım, sana kalp gönderdim, kargo yanlışlıkla patates götürmüş!",
    "Len ne dikiliyon, müzede heykel miyim ben?",
    "Ooo dombili, geldin mi? Kahkaha butonunu hazırlayın!",
    "Seni ayran kafalı, çalkalanmadan içilmiyorsun!",
    "Ula {nick}, senin mantık tatile çıkmış, dönüş bileti almamış!",
    "Ayyy canım benim, senin şirinliğin yüzünden fare imleci kalp oldu! ❤️",
    "Len zibidi, laf yetiştireceğine önce kendine yetiş!",
    "Vay benim çorba kaşığım, yine nerelerde yüzüyorsun?",
    "Aşkım, sen gelince oda güzelleşti; modem bile hızlandı!",
    "Seni patates çuvalı, yuvarlanarak mı geldin len?",
    "Ula {nick}, senin espriler eski ekmek gibi, bayat ama kıtır!",
    "Oyyy benim sanal sevgilim, seni görünce klavyem titredi!",
    "Len dombili, nickin bile senden önce odaya sığmadı!",
    "GupSe, bunu al başımdan, kafamda düğün konvoyu kurdu!",
    "Seni çamaşır mandalı, her lafa tutunuyorsun!",
    "Aşkım, senin gülüşün Wi-Fi gibi, herkese yayılıyor!",
    "Ula zibidi, seninle uğraşmak tam zamanlı meslek oldu!",
    "{nick} çevrim içi, akıl hâlâ yükleniyor... yüzde bir! 😂",
    "Seni şapşal, gözlerin neden iki ayrı kanaldan yayın yapıyor?",
    "Vay benim minik lokumum, seni sahneye mi alsam?",
    "Len aşkım, kalbime girdin ama ayakkabılarını kapıda çıkar!",
    "Ula dombili, senin karizman pazar filesinde kalmış!",
    "Ayyy çok tatlısın, seni görünce dişim ağrımaya başladı!",
    "{nick}, seninle sohbet edince beynim uçak moduna geçiyor!",
    "Seni dedikodu tabağı, her lafın altında sen varsın!",
    "Ooo kim gelmiş, odanın yürüyen bildirim sesi!",
    "Len zibidi, sen susunca internet bile rahat nefes alıyor!",
    "Aşkım, sana bir ömür veririm ama taksitleri sen öde! 😜",
    "Ula millet, Tom geldi! Kahkahaları açın, ciddiyeti kapatın! 🤖😂",
]


_ERKEK_ADLARI = {
    "ahmet", "mehmet", "mustafa", "ali", "veli", "huseyin", "hasan",
    "ibrahim", "ismail", "osman", "omer", "emre", "kerem", "yusuf",
    "burak", "mert", "kaan", "eren", "berk", "baran", "mete", "tarkan",
    "radko", "rambo", "ramo", "ramoo", "emrecan", "furkan", "adem",
    "sahin", "bora", "tuna", "demir", "arslan", "kagan", "doruk",
    "selim", "halil", "nihy", "tarik", "izzet", "hakan", "sercan",
    "tolga", "ugur", "samil", "yildirim", "orhan", "bekir", "abdullah",
    "faruk", "harun", "yasin", "nakip", "decost", "aksoy",
    "can", "cem", "cengiz", "cihan", "cetin", "davut", "engin", "eray",
    "erdal", "ergun", "ertugrul", "fatih", "ferhat", "gokhan", "gurkan",
    "ilker", "kemal", "levent", "mahmut", "murat", "musa", "necati",
    "nedim", "nihat", "oguz", "oktay", "onur", "ozgur", "polat", "recep",
    "ridvan", "sedat", "selcuk", "serdar", "serkan", "sinan", "suleyman",
    "sukru", "taner", "tayfun", "temel", "tuncay", "ufuk", "umut",
    "vedat", "volkan", "yakup", "yalcin", "yasar", "zafer",
}

_KADIN_ADLARI = {
    "ayse", "fatma", "zeynep", "esra", "elvan", "emine", "hatice",
    "sebnem", "jale", "gul", "nur", "nil", "ela", "elif", "ecem",
    "yagmur", "deniz", "pinar", "selin", "buse", "busra", "dilara",
    "kerime", "hulya", "fulya", "meltem", "cagla", "gamze", "ilayda",
    "sevgi", "yasemin", "zuhal", "merve", "meryem", "rabia", "nazli",
    "sibel", "tugba", "ozlem", "gizem", "kubra", "beyza", "cennet",
    "cicek", "kelebek", "kitty", "melis", "best", "berna", "sarisin",
    "sarisin", "betul", "kader", "seyma",
    "melike", "ceren", "irem", "sude", "derin", "azra", "ecrin", "defne",
    "lale", "mine", "nurgul", "perihan", "serpil", "songul", "sule",
    "tulay", "zehra", "zeliha", "aylin", "ayten", "burcu", "cansu",
    "damla", "derya", "duygu", "eda", "esma", "ezgi", "filiz", "gokce",
    "gulsen", "hande", "hazal", "hilal", "ipek", "leyla", "naz", "nazan",
    "nergis", "neslihan", "nurcan", "ozge", "pelin", "selma", "sevim",
    "sevil", "sultan", "tuba", "tugce", "ayfer", "ayla", "belgin",
    "canan", "cigdem", "dilek", "ebru", "ece", "emel", "esin", "gonul",
    "gulay", "gulnur", "inci", "kadriye", "nurten", "sema", "serap",
    "yesim", "zubeyde",
}


def _cinsiyet_tahmini(nick):
    if not nick:
        return None
    ad = "".join(ch for ch in nick.strip().translate(_TRANS).casefold().split()[0]
                 if ch.isalnum() or ch in "_-.")
    for parca in ad.split("_"):
        h = parca.strip(".-").strip()
        if h in _KADIN_ADLARI:
            return "kadin"
        if h in _ERKEK_ADLARI:
            return "erkek"
    return None


def _vakit_selam():
    h = int(_time.strftime("%H"))
    if 5 <= h < 12:
        return _random.choice([
            "Günaydın dinleyiciler! Kahvenizi alin, sabah yayini basliyor.",
            "Günaydın, keyifli bir sabahdan herkese merhaba! Yayindayiz.",
        ])
    if 12 <= h < 18:
        return _random.choice([
            "İyi günler, öğle arasindan herkese merhaba! Yayin acik.",
            "Günaydın degil, gündüzün en güzel vakti: merhaba herkese!",
        ])
    if 18 <= h < 24:
        return _random.choice([
            "İyi aksamlar! Isinden gelip radyoya oturan herkese merhaba!",
            "Akşam oldu, muzik vakti! İyi aksamlar sevgili dinleyiciler!",
        ])
    return _random.choice([
        "İyi geceler, gece kuslarina özel yayin devam ediyor!",
        "Gecenin bir vakti, frekansımız hâlâ sıcacık! İyi geceler!",
    ])


_KOSE_GIRISLERI = {
    "siir": [
        "Sevgili radyo severler, {r} olarak şiir köşemiz başlıyor.",
        "Değerli dinleyicilerimiz, mısraların dünyasına birlikte dalalım; "
        "şiir köşemiz açılıyor.",
        "Dostlar, bu akşam gönüllerin dilinden konuşacağız: şiir köşemiz "
        "yayında.",
    ],
    "hikaye": [
        "Sevgili dinleyiciler, {r} olarak hikâye köşemiz başlıyor.",
        "Dostlar, kulaklarınızı dinlendirecek bir hikâye var; hikâye "
        "köşemize hoş geldiniz.",
        "Bir hikâye bir yolculuktur; bugünkü durağımızı sizinle "
        "paylaşacağız. Hikâye köşemiz başlıyor.",
    ],
    "fikra": [
        "Sevgili radyo severler, {r} olarak fıkra köşemiz başlıyor.",
        "Dostlar, yüzünüzü güldürecek bir fıkra geliyor; kahkaha köşemiz "
        "açılıyor.",
        "Bugünün gülümsemesi hazır; fıkra köşemiz sizi bekliyor.",
    ],
    "istek": [
        "Sevgili dinleyiciler, {r} olarak istek köşemiz başlıyor.",
        "Dostlar, müziğin yönünü siz belirliyorsunuz; canlı istekler "
        "başlıyor.",
        "Sıra sizde, müzik bizde! İstek köşemiz açılıyor.",
    ],
}


def _kose_girisi(tur):
    secim = _KOSE_GIRISLERI.get(tur or "")
    if not secim:
        return ""
    return (_vakit_selam() + " "
            + _sohbet_sec(secim).format(r=_radyo_tanimi()))


def _geveze_ozet(sinir=3):
    global _MESSAGE_COUNTS
    try:
        sirali = sorted(
            ((isim, sayi) for isim, sayi in _MESSAGE_COUNTS.items()
             if sayi >= _GEVEZE_ESIK),
            key=lambda x: x[1], reverse=True)
    except Exception:
        return ""
    if not sirali:
        return ""
    parcalar = []
    for i, (isim, sayi) in enumerate(sirali[:max(1, int(sinir))]):
        goster = _DISPLAY_NAMES.get(isim, isim)
        parcalar.append("%d. %s (%d mesaj)" % (i + 1, goster, sayi))
    return ", ".join(parcalar)


_SIIR_GIRIS = (
    "Sevgili Radyo severler, şiir köşemiz başlıyor. Kalemimden dört "
    "kıtalık bir şiirle karşınızdayım."
)
_SIIR_ANONS = (
    "Bir akşamdır bu, tellerde nakış nakış,\n"
    "Notalar bin bir renge boyanmış.\n"
    "Şu radyoda çalan her ezgi,\n"
    "Gönüllerin ortak dili, tek bakış.\n\n"
    "Yıldızlar usulca pencereye konar,\n"
    "Ay, sazın teline gümüşten donar.\n"
    "Besteler aydınlanır hüznünle,\n"
    "Her tını kalbimde iz bırakır.\n\n"
    "Ne varsa gönülde taşıdığımız,\n"
    "Türkülerde saklı, şiirlerde yaşar.\n"
    "Bir ah, bir gülüş, bin hasret,\n"
    "Melodi olur, demet demet başlar.\n\n"
    "Bu gece müzikle başlayan yolda,\n"
    "Sevgiyi, umudu götürün koynunuzda.\n"
    "Bize düşen yalnız dinlemek değil,\n"
    "Ruhu kaptırmaktır bu güzel yolda.\n")

_HIKAYE_ANONS = (
    "Bir kıssa anlatayım: Yıllar önce küçük bir kasabada, sazıyla herkesin "
    "gönlüne dokunan bir usta yaşarmış. Akşamları çınarın altına kurulur, "
    "tellerine dokunduğunda sokaktaki herkes susar, çocuklar bile oyunu "
    "bırakırmış. Bir gün ustanın elleri titremeye başlamış; artık eskisi "
    "gibi çalamıyormuş. Kırgınlığını kimseye söylememiş, sazını duvara "
    "asmış. Aylar sonra mahallenin küçük kızı kapısına gelmiş: 'Usta, "
    "tellerine dokunmadan da bize şarkı öğretir misin?' demiş. Usta "
    "gülümsemiş; o akşam sazı eline almadan, sözle, hep birlikte "
    "söylemişler. Meğer müzik yalnızca tellerde değil, paylaşılan bir "
    "yürekte yaşarmış. O gün kasaba, ustanın en güzel şarkısını hiç "
    "susmadan söylemiş.")

_DOGUM_GUNU_MESAJ = (
    "Sevgili dinleyiciler, bugün güzel bir kutlama var! {est}, {kime} "
    "adlı dinleyicimizin doğum gününü bizimle paylaşıyor. {kime}, yeni "
    "yaşın kutlu olsun; sağlık, mutluluk ve müzik dolu yıllar dilerim. "
    "Mumlarını üfle, dileğini tut; biz de buradan en güzel şarkıyla "
    "sana eşlik edelim.",
    "Sevgili dinleyiciler, mikrofonu güzel bir haber için açtık: "
    "{est}, {kime} adlı dinleyicimizin doğum gününü unutmadı. {kime}, "
    "iyi ki doğdun! Yeni yaşında kalbin hep müzikle, evin hep "
    "kahkahayla dolsun. {est}, bu güzel jestin için sana da teşekkür "
    "ederiz.",
    "Bugün {kime} için özel bir gün! {est}, {kime} adlı dinleyicimizin "
    "doğum gününü kutlamak için bize katıldı. {kime}, yeni yaşın "
    "sağlık, huzur ve bol bol güzel şarkı getirsin. Mumlarını üfle, "
    "dileğini tut; biz burada senin için çalmaya devam ediyoruz.",
)


def _DJ_NASIL_ISTEK_SES():
    havuz = [
        ("Nasıl şarkı istenir? Kanal içine, ünlem çal yazıp şarkının adını "
         "göndermeniz yeterli. Örneğin, ünlem çal Sezen Aksu sen ağlama. "
         "İsteğiniz anında sıraya girer ve hemen çalar."),
        ("Şarkı isteği çok kolay! Kanal içine ünlem çal yazın, boşluk "
         "bırakıp şarkıcının adını ve eserini ekleyin; mesela ünlem çal "
         "Sezen Aksu sen ağlama. İsteğinizi anında alır, hemen sıraya "
         "koyarım. Hepinizi istek köşesine bekliyorum!"),
        ("Mikrofon açık, istek köşesi hazır! Şarkı istemek için kanal "
         "içine ünlem çal yazıp şarkı adını gönderin. Örnek: ünlem çal "
         "Sezen Aksu sen ağlama. İşte bu kadar; isteğiniz o an sıraya "
         "girer ve burada çalar. Gönlünüzden geçeni bekliyorum!"),
        ("İstek hattı açık dostlar! Ne dinlemek istiyorsanız kanala "
         "ünlem çal ve eser adı yazmanız yeterli. Siz seçin, ben "
         "çalayım; {r} olarak müziği birlikte yaşayalım."),
    ]
    return _sohbet_sec(havuz).format(r=_radyo_tanimi())


def _DJ_GEVEZE_SESI(geveze):
    if not (geveze or "").strip():
        return ("Bu akşamki geveze listemiz henüz oluşmadı. Hepinizi "
                "sohbete bekliyoruz, konuştukça puanlar yükselir.")
    return ("Ve işte bu akşamın gevezeleri: {geveze}. Dereceye giren "
            "herkese teşekkürler, sohbetimize devam edelim!").format(
                geveze=geveze)


def _DJ_SESLENME_SES(hedef):
    if hedef:
        havuz = [
            ("Hey {hedef}, hadi kalk! {r} yayında. Müzik çalıyor, "
             "armağanlar gidiyor, sıcak sohbet seni bekliyor. {hedef}, "
             "buradaysan gönlünü çalınsın!"),
            ("Sevgili {hedef}, seni çok özledik! Yayındayız, canlı sen de "
             "ol. Kanal içine ünlem çal yazıp şarkını yolla; seni "
             "müziğinle selamlayalım."),
            ("{hedef}, uyumak ne zaman? Şimdi tam zamanı! En güzel "
             "şarkılar burada, gönlünü müziğe bırak. {r} seni bekliyor."),
            ("{hedef} nerelerdesin? Mikrofon açık, istek hattı senin "
             "için hazır. Bir selam ver, en güzel şarkıyı birlikte "
             "seçelim!"),
        ]
        return _sohbet_sec(havuz).format(hedef=hedef, r=_radyo_tanimi())
    havuz = [
        ("Hepiniz hadi, {r} yayında! Müzik, armağan ve sıcak sohbet "
         "başladı; buradasınız değil mi? Kanal içine yazın, "
         "isteklerinizi dinleyelim."),
        ("Dikkat dinleyiciler! Yayın tamamen canlı. Şarkı isteyin, "
         "armağanlar gönderin, gecemiz daha yeni başlıyor. Hepinizi "
         "müziğin kucağına bekliyoruz."),
        ("Sesinizi duyuyoruz ama isimlerinizi de görelim! Kanal içine "
         "ünlem dinle yazın, sizi burada anons edelim. Müzik sizinle "
         "güzel!"),
    ]
    return _sohbet_sec(havuz).format(r=_radyo_tanimi())


_SOHBET_KADIN = [
    "Sen çok tatlısın canım {nick}, biraz sohbet edelim mi?",
    "Seni seviyorum {nick}, iyi ki varsın canım!",
    "{nick} canım, sen çok tatlısın; bu akşam muhabbet benden!",
    "Güzelim {nick}, seninle konuşmak ne güzel; havalar nasıl orada?",
    "{nick}, seni seviyorum canım; bu şarkı senin için çalsın!",
    "Canım {nick}, sen çok tatlısın; kanal seninle güzelleşti!",
    "Ayyy {nick} canım, seni görünce içim açıldı; neler yapıyorsun?",
    "{nick} güzelim, bu akşam keyfin yerinde mi?",
]
_SOHBET_ERKEK = [
    "Ooo {nick} naber abi?",
    "{nick} dombili, naber len, biraz takılayım mı?",
    "Naber {nick}, yine mi buradasın dombili?",
    "{nick} abi, hoş geldin; bugün neler oluyor?",
    "Ooo {nick} gelmiş, naber kardeşim?",
    "{nick} dombili, senle Avrupa turu atalım mı?",
    "{nick} abi, keyfin yerinde mi?",
    "Ula {nick}, naber len, muhabbet benden!",
]
_SOHBET_GENEL = [
    "{nick}, biraz sohbet edelim mi?",
    "{nick} naber?",
    "{nick}, senle Avrupa turu atalım mı?",
    "Ooo {nick} gelmiş, hoş geldin!",
    "{nick}, bu akşam keyfin yerinde mi?",
    "{nick}, sen de buradaysan muhabbet benden!",
    "{nick}, muhabbetin güzel; devam edelim mi?",
    "{nick}, bugün hangi müzikleri dinledin?",
]
_SOHBET_OKEY = [
    "Ooo {nick} naber len, biraz sohbet edelim mi?",
    "{nick} dombili, okey masasında da bu kadar konuşuyor musun?",
    "{nick}, napıyon len, ritmi yakaladın mı?",
]
_SOHBET_IRC = [
    "Ooo {nick} naber, biraz sohbet edelim mi?",
    "{nick}, bu kadar sessiz olma; muhabbete bekliyoruz!",
    "{nick}, hoş geldin; bu akşam keyfin yerinde mi?",
]
_SOHBET_YAYIN = [
    "{nick}, istek kutusu açık; sıradaki eseri sen belirle!",
    "{nick}, şarkılar arasındaki köşede şiir mi, hikâye mi olsun?",
    "{nick}, mikrofon hazır; bir eser söyle, hemen alayım!",
    "{nick}, bugünün listesi epey keyifli, birlikte dinleyelim mi?",
    "{nick}, radyo köşesinde sıra sende; bir istek yolla!",
    "Arkadaşlar, istek hattı açık; çalan eserden sonra sizin seçiminiz!",
    "Sıradaki şarkıyı birlikte seçelim; isteklerinizi bekliyorum!",
]
_SOHBET_AILE = [
    "Sunucumuz çok güzel yaa, kocaman aileyiz; bidi bidi biz burdayız, ya sen?",
    "Burası kocaman bir aile; bidi bidi biz burdayız, siz de hoş geldiniz!",
    "Sunucumuz çok güzel, hep birlikte kocaman bir aileyiz; bidi bidi biz burdayız ya sen?",
    "Bidi bidi biz burdayız; sunucumuz çok güzel, kocaman bir aileyiz!",
    "Sunucumuz çok güzel yaa; bidi bidi biz burdayız, siz neredesiniz?",
]

_SON_SOHBET = []
_SON_SOHBET_NICK = []
_SON_HAVUZ = {}


def _sohbet_sec(havuz):
    """Ayni havuzdaki anonsun kisa surede tekrar etmesini engeller."""
    havuz = list(havuz or [])
    if not havuz:
        return ""
    try:
        anahtar = tuple(havuz)
    except Exception:
        anahtar = None
    if anahtar is not None:
        gecmis = _SON_HAVUZ.get(anahtar)
        if gecmis is None:
            gecmis = []
            _SON_HAVUZ[anahtar] = gecmis
            if len(_SON_HAVUZ) > 128:
                for k in list(_SON_HAVUZ)[:-128]:
                    _SON_HAVUZ.pop(k, None)
    else:
        gecmis = _SON_SOHBET
    adaylar = [s for s in havuz if s not in gecmis]
    if not adaylar:
        adaylar = list(havuz)
    secim = _random.choice(adaylar)
    gecmis.append(secim)
    sinir = max(1, len(havuz) - 1)
    if len(gecmis) > sinir:
        del gecmis[:-sinir]
    _SON_SOHBET.append(secim)
    if len(_SON_SOHBET) > 24:
        del _SON_SOHBET[:-24]
    return secim


_RADYO_TANIMLARI = [
    "bölgenin en iyi radyosu",
    "gönüllerin buluştuğu radyo",
    "gecenin en sıcak frekansı",
    "müziğin evi",
    "sizin radyonuz",
    "dostların buluştuğu istasyon",
    "keyfin adresi",
    "sevgiyle yayın yapan radyo",
]


def _radyo_tanimi():
    """Radyo tanitimini her seferinde farkli sozlerle verir."""
    return _sohbet_sec(_RADYO_TANIMLARI)


def _ses_nick(nick):
    """TTS'in nicki akici okumasi icin ayirici karakterleri temizler."""
    temiz = _re.sub(r"[_\|\.\-\^`\[\]\{\}]+", " ", str(nick or ""))
    temiz = _re.sub(r"\s{2,}", " ", temiz).strip()
    return temiz or str(nick or "").strip()


def _DJ_AILE_SES():
    return _sohbet_sec(_SOHBET_AILE)


def _DJ_SOHBET_SES(hedef="", cinsiyet=None, platform="okey",
                   on_air=None):
    hedef = (hedef or "").strip()
    if on_air:
        return _sohbet_sec(_SOHBET_YAYIN).format(
            nick=_ses_nick(hedef) or "arkadaşlar")
    if not hedef:
        return _DJ_AILE_SES()
    if cinsiyet == "kadin":
        havuz = list(_SOHBET_KADIN)
    elif cinsiyet == "erkek":
        havuz = list(_SOHBET_ERKEK)
        havuz += (_SOHBET_OKEY if platform == "okey" else _SOHBET_IRC)
    else:
        havuz = list(_SOHBET_GENEL)
        havuz += (_SOHBET_OKEY if platform == "okey" else _SOHBET_IRC)
    return _sohbet_sec(havuz).format(nick=_ses_nick(hedef))


_DJ_KOMIK_SOZLER = [
    "Günün sözü: Radyoyu açmayan kaybeder; açık unutan da fatura öder!",
    "Günün sözü: Bu gece hava soğuk, kanal sıcak; üşüyen gelsin, biz ısıtırız... müzikle!",
    "Günün sözü: Sabah kahvesi olmadan DJ olunmaz; olunursa da kimse kahvesiz takılmaz!",
    "Günün sözü: DJ'in iki derdi var: şarkı bitsin istemiyor, istek de bir türlü gelmiyor!",
    "Günün sözü: Aşk gelince şarkı susar; şarkı gelince aşk biraz beklesin!",
    "Günün sözü: Gece üçte hâlâ buradaysan uyumuyorsun demektir; ben de öyleyim, mazeretim yok!",
    "Günün sözü: Uykun varsa git yat; ama önce şarkıyı bitir, yarım kalan şarkı rüyana girer!",
    "Günün sözü: İstek hattı hep açık; ama istek atanın da hattı açık olsun!",
    "Günün sözü: Radyoda kaybolmak yoktur; sadece şarkı arası vardır!",
    "Günün sözü: Az konuş, çok dinle; ama istek atmayı da unutma!",
    "Günün sözü: Kalp kırılmaz bu radyoda; sadece şarkılar bölünür, o da arada!",
    "Günün sözü: Yıldızlar söner, biz sönmeden yayındayız; iyi geceler!",
    "Günün sözü: Kahveni al, koltuğa kurul; şimdi radyo modu, telefon sonra!",
    "Günün sözü: Ben sadece düğmeye basarım, gerisini müzik yapar... gerisi yalan, ben de severek dinliyorum!",
    "Günün sözü: Bugün de dün gibi geçecek; biz yine şarkılarla süsleriz!",
    "Günün sözü: Hesap kitap bilmem ama sıra sayısını iyi bilirim: sizde!",
]


def _DJ_KOMIK_SOZ_SES():
    return _random.choice(_DJ_KOMIK_SOZLER)


_BILMECE_SN = 300

_BILMECELER = [
    ("Ağzı var dili yok, okur okur her şeyi anlatır. Neyim?",
     "kitap"),
    ("Döner durur, iğnesi hiç yorulmaz, zamanı gösterir. Neyim?",
     "saat"),
    ("Işık varsa arkandasın, kaçamazsın; karanlıkta yok olursun. Neyim?",
     "gölge"),
    ("Yazarsın konuşur, ama kendi kelimesi hiç olmaz. Neyim?",
     "kalem"),
    ("Yüzümü görürsün, ben seni görmem; sana benzerim. Neyim?",
     "ayna"),
    ("Bitmez denir ama tükenir; satın alınamaz ama harcanır. Neyim?",
     "zaman"),
    ("Dört ayağı var, hiç yürümez; üzerine oturursun. Neyim?",
     "sandalye"),
    ("Sıcakta erir, soğukta sertleşir; avucunda kaybolur. Neyim?",
     "buz"),
    ("Denizde yaşar, karada sustuğundan hiç şikâyet etmez. Neyim?",
     "balık"),
    ("Gece parlar, gündüz kaybolur; gökyüzünde bekler durur. Neyim?",
     "yıldız"),
    ("İçinde bütün dünya saklıdır; açınca yolunu bulursun. Neyim?",
     "harita"),
    ("Elle tutulmaz ama ağızla söylenir; kırılınca geri gelmez. Neyim?",
     "söz"),
]


def _bilmece_sade(metin):
    t = str(metin or "").translate(_TRANS).lower()
    return _re.sub(r"[^a-z0-9]+", " ", t).strip()


def _DJ_BILMECE_SES(soru):
    return ("Dikkat radyo severler, bilmece vakti! Bilmecem şu: {soru} "
            "Doğru cevabı kanala ilk yazan dinleyici kazanır!").format(
                soru=soru)


def _KIMLIK_KUSAGI():
    h = int(_time.strftime("%H"))
    if 5 <= h < 12:
        return "sabah kuşağında"
    if 12 <= h < 18:
        return "gündüz kuşağında"
    if 18 <= h < 24:
        return "akşam kuşağında"
    return "gece kuşağında"


def _DJ_KIMLIK_SES():
    kusak = _KIMLIK_KUSAGI()
    havuz = [
        ("Sevgili dinleyiciler, {r} olarak yayındayız! Yayınımız {k} "
         "devam ediyor. İstek saati de açık: kanala ünlem çal yazıp "
         "Sezen Aksu sen ağlama gibi şarkınızı gönderin, hemen sıraya "
         "alalım!"),
        ("Burası {r}; şu an {k} sizinleyiz. İstekleriniz için kanala "
         "ünlem çal yazmanız yeterli: ünlem çal Sezen Aksu Sen Ağlama "
         "örneğindeki gibi; isteğiniz anında sıraya girer!"),
        ("Yayınımız {k} devam ediyor ve {r} burada! Şarkı isteklerinizi "
         "bekliyoruz: kanala ünlem çal yazıp şarkı adını gönderin, "
         "örneğin ünlem çal Sezen Aksu Sen Ağlama. Sıra sizde, müzik "
         "bizde!"),
        ("{k} yayındayız dostlar. Müziğin tadını çıkarırken isteğinizi "
         "de bırakın: kanala ünlem çal ve eser adı yazın. {r} olarak "
         "gönlünüzden geçeni çalmaya hazırız."),
        ("Sevgili dinleyiciler, {k} birlikteyiz. Şarkı seçmek çok "
         "kolay: ünlem çal Sezen Aksu sen ağlama örneğindeki gibi "
         "kanala yazın, sıraya alalım. {r} sizin seçiminizle güzel!"),
        ("Mikrofon bizde, kumanda sizde! {k} devam eden yayınımızda "
         "isteklerinizi bekliyoruz. Ünlem çal yazıp eser adını "
         "gönderin; {r} olarak hemen çalalım."),
    ]
    return _sohbet_sec(havuz).format(k=kusak, r=_radyo_tanimi())


def _GEVEZE_ARMAGAN_SES(nick, puan, eser):
    return _random.choice([
        ("Ooo, bugün sohbetin en çok konuşanı {nick}! {puan} puanla "
         "kanalın yıldızı sensin, bravo sana! {nick}, sana {eser} "
         "eserini armağan ediyorum; keyifle dinle!").format(
             nick=nick, puan=puan, eser=eser),
        ("İşte günün parlayanı: {nick}! {puan} puanla en çok konuşan "
         "sensin; harikasın {nick}! Bu {eser} eseri sana armağan olsun, "
         "yüreğine çalınsın!").format(
             nick=nick, puan=puan, eser=eser),
        ("Dikkat! Günün en çok konuşanı {nick}, {puan} puanla birinci "
         "sırada. Bravo sana {nick}! Sana {eser} gönderiyorum, "
         "keyifli dinlemeler!").format(
             nick=nick, puan=puan, eser=eser),
    ])


_ISTEK_OVGU = [
    "İsteğini aldım {n}, helal sana, nefis bir seçim.",
    "{n}, mükemmel bir eser seçtin; {r} bu ezgiyi senin için çalıyor.",
    "{n}, çok güzel eser, helal sana. Bu parça gönlüne çalınsın.",
    "{n}, harika bir seçim! {r} bu ezgiyi senin isteğinle çalıyor.",
    "Bu istek {n} için! Öylesine güzel bir parça ki, kulaklarınıza "
    "bayram yaşatacak. Helal sana {n}.",
    "{n}, bu seçiminle yayına renk kattın; {r} olarak seni kutluyoruz, "
    "iyi ki varsın!",
]


def _istek_ovgu(nick):
    return _sohbet_sec(_ISTEK_OVGU).format(n=nick, r=_radyo_tanimi())


def _ISTEK_KABUL_SES(nick, title):
    giris = _kose_girisi("istek")
    ovgu = _istek_ovgu(nick)
    return (
        "{giris} Sevgili {nick}, isteginle biz de mutlu olduk; {title} "
        "istegi geliyor ve yayinimiz devam ediyor. {ovgu} Bu ezgi "
        "{nick} icin caliyor; umarim yuzunde kocaman bir gulumsetme "
        "yapar. Bu aksam sizinle olmaktan "
        "keyif aliyoruz; siz istersiniz, biz calariz. Gönlünden calsin, "
        "keyifli dinlemeler!"
    ).format(giris=giris, nick=nick, title=title, ovgu=ovgu)


def _ISTEK_KISA_SES(nick, title):
    return _random.choice([
        "{title} şarkısı, {nick} için çalıyor. İyi dinlemeler {nick}!",
        "Sevgili {nick}, isteğin {title} şimdi geliyor. Keyifli dinlemeler!",
        "{nick} istedi, {title} çalınıyor. Bu akşam da müzik hiç "
        "dinmesin; keyifli dinlemeler!",
        "İstek saati devam ediyor! Sevgili {nick}, {title} isteğin "
        "geliyor. Keyifli dinlemeler!",
    ]).format(nick=nick, title=title)


def _DJ_ARMAGAN_SES(kime):
    if (kime or "").strip():
        havuz = [
            ("Bu şarkıyı sevgili {kime}'ye armağan ediyorum. {r} armağan "
             "köşemiz açık; sen de biri için şarkı istemek istersen, "
             "kanal içine ünlem çal yazman yeterli."),
            ("Ezgiler bazen en güzel hediye olur. Bu parçayı, bu akşam "
             "bize eşlik eden {kime}'ye armağan ediyorum. Gönlüne "
             "çalınsın, iyi dinlemeler!"),
            ("Kimi sevdiğini bir şarkıyla anlatır bu radyo. Bu eser "
             "sevgili {kime}'nin gönlüne armağanımız olsun. İstek "
             "köşesi hazır, sıradaki şarkı senin olsun!"),
            ("{kime}, bu ezgi sana gelsin! {r} olarak sevgiyi müzikle "
             "paylaşıyoruz. Sen de sevdiğine şarkı armağan etmek "
             "istersen kanala ünlem çal yaz."),
        ]
        return _sohbet_sec(havuz).format(kime=kime, r=_radyo_tanimi())
    havuz = [
        ("Bu parça, {r} olarak gönülden bir hediye; sizin için yayında. "
         "Siz de birine şarkı armağan etmek isterseniz kanal içine ünlem "
         "çal yazıp şarkı adını gönderin."),
        ("Bu ezgi hepimize armağan olsun. Bayrak gibi dalgalansın, istek "
         "köşesi de bekliyor; ünlem çal yazın, gönlünüzdeki çalınsın."),
        ("Müzik, sevgiyi en güzel anlatan dildir. Sevdiklerinize bir "
         "şarkı armağan edin; kanala ünlem çal yazmanız yeterli, "
         "{r} olarak hemen sıraya alalım."),
    ]
    return _sohbet_sec(havuz).format(r=_radyo_tanimi())


_SIRA_ADLARI = ("bir", "iki", "üç", "dört", "beş")


def _istek_kayit_coz(kayit):
    """Istek kaydini (sira, nick, sanatci, eser) seklinde dondurur."""
    if isinstance(kayit, dict):
        return (int(kayit.get("sira") or 0), str(kayit.get("nick") or ""),
                str(kayit.get("artist") or ""), str(kayit.get("eser") or ""))
    try:
        return (int(kayit[0] or 0), str(kayit[1] or ""),
                str(kayit[2] or ""), str(kayit[3] or ""))
    except Exception:
        return (0, "", "", "")


def _DJ_ISTEK_LISTE_SES(istekler, toplam=None):
    """Bekleyen istekleri sira, isteyen kisi ve eser adiyla anlatir."""
    istekler = list(istekler or [])
    if not istekler:
        return _DJ_NASIL_ISTEK_SES()
    try:
        toplam = int(toplam if toplam is not None else len(istekler))
    except Exception:
        toplam = len(istekler)
    toplam = max(toplam, len(istekler))
    parcalar = ["Değerli dinleyiciler, işte istek köşemiz. Şu an toplam "
                "%d isteğiniz var." % toplam]
    for i, kayit in enumerate(istekler[:5]):
        _s, nick, sanatci, eser = _istek_kayit_coz(kayit)
        if not eser:
            continue
        sira_adi = _SIRA_ADLARI[i] if i < len(_SIRA_ADLARI) else str(i + 1)
        nick = _ses_nick(nick) or "bir dinleyici"
        if sanatci:
            parcalar.append("Sıra %s: %s, %s sanatçısından %s istemiş."
                            % (sira_adi, nick, sanatci, eser))
        else:
            parcalar.append("Sıra %s: %s, %s istemiş."
                            % (sira_adi, nick, eser))
    if toplam > 5:
        parcalar.append("Ve %d istek daha sırada bekliyor." % (toplam - 5))
    _s, ilk_nick, _a, ilk_eser = _istek_kayit_coz(istekler[0])
    ilk_nick = _ses_nick(ilk_nick) or "bir dinleyici"
    if ilk_eser:
        parcalar.append("Sırada %s adlı dinleyicimiz var: %s. İsteğinizi "
                        "kaçırmayın; kanala ünlem çal yazmanız yeterli."
                        % (ilk_nick, ilk_eser))
    else:
        parcalar.append("Sırada %s adlı dinleyicimiz var. İsteğinizi "
                        "kaçırmayın; kanala ünlem çal yazmanız yeterli."
                        % ilk_nick)
    return " ".join(parcalar)


def _DJ_DINLEYICI_SES(sayi=None):
    if sayi is not None:
        havuz = [
            ("Sevgili dinleyiciler, şu an bizi %s kişi dinliyor. Sizi de "
             "görelim: kanala ünlem dinle ve adınızı yazın, örneğin ünlem "
             "dinle Ayşe. Sizi burada anons edelim, hepinize teşekkür "
             "ederiz!" % sayi),
            ("Bakın kaç kişiyiz: şu an %s dinleyici bizimle. Bizi kimler "
             "dinliyor görelim! Kanala ünlem dinle ve adınızı yazın; sizi "
             "burada sevgiyle anons edelim." % sayi),
            ("Frekansımızda şu an %s dinleyici var. Siz de adınızı "
             "bırakın: kanala ünlem dinle ve isminizi yazın, sizi tek tek "
             "anons edelim. Hepinize teşekkürler!" % sayi),
        ]
    else:
        havuz = [
            ("Sevgili dinleyiciler, bizi kimler dinliyor görelim! Kanala "
             "ünlem dinle ve adınızı yazın, örneğin ünlem dinle Ayşe. Sizi "
             "burada anons edelim, hepinize teşekkür ederiz!"),
            ("Sesimizi duyan herkes burada mı? Kanala ünlem dinle yazıp "
             "adınızı bırakın; {r} olarak sizi tek tek anons edelim."),
            ("Dinleyici köşemiz açık! Kanala ünlem dinle ve isminizi "
             "yazın; {r} olarak sizi burada sevgiyle anons edelim."),
        ]
    return _sohbet_sec(havuz).format(r=_radyo_tanimi())


def _DINLEYICI_TESEKKUR_SES(isim):
    isim = _ses_nick(isim) or "sevgili dinleyicimiz"
    havuz = [
        ("Sevgili dinleyiciler, bizi şu an {i} dinliyor. {i}, seni "
         "gönülden tebrik ediyorum, teşekkür ederiz! Seninle birlikte "
         "daha güzeliz, iyi ki varsın!"),
        ("{i}, yayınımızı dinlediğin için çok teşekkürler! Sevgili "
         "dinleyiciler, bizi şu an {i} dinliyor. {i}, seni gönülden "
         "kutluyorum, iyi ki varsın!"),
        ("İşte dinleyicimiz {i}! Bizi dinlediğin için teşekkür ederiz "
         "{i}; seni gönülden tebrik ediyorum. {r} sizinle daha güzel!"),
    ]
    return _sohbet_sec(havuz).format(i=isim, r=_radyo_tanimi())


def _DJ_TOP5_GIRIS_SES():
    havuz = [
        ("Değerli dinleyiciler, işte isteklerinizden seçtiğim top beş! "
         "Her sırada sanatçıyı ve eseri birlikte söylüyorum, ardından "
         "kısa bir bölüm dinliyoruz. Kulaklarınız hazır olsun!"),
        ("Sevgili dinleyiciler, top beş listemiz başlıyor! Sıra numarası, "
         "sanatçı ve eser adını birlikte anons edeceğim; sonra yedi "
         "saniyelik bir bölüm çalacağım. Keyifli dinlemeler!"),
        ("{r} olarak en çok istenen beş eseri sizin için seçtim. Her "
         "sırada önce sanatçı ve eser adı, ardından kısa bir müzik! "
         "Top beş başlıyor."),
    ]
    return _sohbet_sec(havuz).format(r=_radyo_tanimi())


def _TOP5_SANATCI_SES(sira, sanatci, eser=""):
    try:
        sira = int(sira)
    except Exception:
        sira = 1
    ad = _SIRA_ADLARI[sira - 1] if 1 <= sira <= len(_SIRA_ADLARI) else str(sira)
    sanatci = (sanatci or "").strip()
    eser = (eser or "").strip()
    if sanatci and eser:
        return "Sıra %s: %s, %s!" % (ad, sanatci, eser)
    if eser:
        return "Sıra %s: %s!" % (ad, eser)
    if sanatci:
        return "Sıra %s: %s!" % (ad, sanatci)
    return "Sıra %s, dinleyicilerimizin seçimi!" % ad


_DJ_YAYIN_KAPALI = [
    "yayın kapalı şu an, istek alamıyorum {n} üzgünüm \U0001F641 yayın "
    "açılınca !cal ile isteğini gönderebilirsin \U0001F60A",
    "{n}, şu an yayında değilim, istek alamıyorum üzgünüm. Yayın "
    "başlayınca ilk istek senin olsun, söz! \U0001F3B5",
    "istek alamıyorum {n}, yayın kapalı. Açılır açılmaz burada "
    "duyuracağım, o zaman !cal ile gel \U0001F44B",
]


def _yayin_kapali_yanit(nick):
    return _random.choice(_DJ_YAYIN_KAPALI).format(n=nick)


_KOSE_KAPANISLARI = {
    "siir": [
        "Bu şiir, bu akşam gönlünüze armağan olsun. İsteklerinizi de "
        "bekliyorum, keyifli dinlemeler!",
        "Dizeler bu gece size emanet. Şimdi istek sırası sizde: kanal "
        "içine çal yazmanız yeterli, keyifli dinlemeler!",
    ],
    "fikra": [
        "İşte benden bu kadar! Çal komutuyla sıradaki gülümsemeyi sizin "
        "istenız; keyifli dinlemeler!",
        "Hah, güldük eğlendik! Sıradaki espriyi sizden alayım: "
        "isteklerinizi bekliyorum, keyifli dinlemeler!",
    ],
    "hikaye": [
        "Bu hikâyeyi gönlünüze emanet ediyorum. Sıradaki hikâye için "
        "isteklerinizi bekliyorum, keyifli dinlemeler!",
        "Kıssadan hisse bu kadar! Kendi hikâyenizi de çal yazarak "
        "bize getirebilirsiniz, keyifli dinlemeler!",
    ],
}


def _kose_kapanis(tur):
    secim = _KOSE_KAPANISLARI.get(tur or "")
    if not secim:
        return ""
    return _random.choice(secim)


_FIKRA_RADYO = (
    "Sevgili dinleyiciler, gülmeye hazır olun. Bir dinleyicimiz bana "
    "sormuş: 'Tom, şarkılar neden hep en çok, tam da canım sıkkınken "
    "güzel gelir?' Demiş ki bizim dinleyici: 'Ben üzüntülüyken çalınca "
    "her türkü ağlatıyor, neşeli iken aynı şarkı oynatıyor.' Ne diyeyim "
    "arkadaşım, müzik de insan gibi; sen gülünce o da güler. Neyse ki "
    "sizlere bu akşam kimse üzülmesin, çünkü istek köşemiz açık, "
    "gönlünüzden geçeni çalıyoruz."
)

def _UZUN_ANONS_TPL(nick, title, calan="", sira="", geveze=""):
    siradaki = (sira if sira and "bilinmiyor" not in sira
                else "az sonra sırası gelecek")
    geveze_bolum = ""
    if (geveze or "").strip():
        geveze_bolum = (
            "Bu şarkıyı kanalımızın en konuşkan dinleyicilerine armağan "
            "ediyorum. İşte bu akşamın gevezeleri: {geveze}. Siz "
            "olmasaydınız bu radyo bu kadar canlı olmazdı, hepinize "
            "gönülden teşekkür ederim. "
        ).format(geveze=geveze)
    calan_bolum = ""
    if (calan or "").strip() and "bilinmiyor" not in calan:
        calan_bolum = (
            "Öncesinde {calan} ile moralimiz yerindeydi. "
        ).format(calan=calan)
    return (
        "Sevgili radyo severler, değerli dinleyicilerimiz! Bugün öyle "
        "güzel bir akşama başladık ki, hepiniz hoş geldiniz. Önce size "
        "kendi kalemimden dört kıtalık bir şiir armağan etmek "
        "istiyorum.\n\n"
        "{siir}\n\n"
        "Bu dizeler bu akşamın tüm dinleyicileri için.\n\n"
        "{hikaye}\n\n"
        "{geveze}"
        "{calan}"
        "Değerli dinleyicimiz {nick}, kanalımıza ulaşıp çok özel bir "
        "istekte bulundu: {title}. Sevgili {nick}, bu şarkıyı sen "
        "istedin, bu şarkı SANA armağandır. İsteğin için yürekten "
        "teşekkür ediyorum, umarım bu ezgi tam da yüreğine dokunur.\n\n"
        "Gözlerinizi kapatın, derin bir nefes alın. {title}, adeta "
        "içimizdeki duyguların tercümanı; her notası yüreğinize "
        "dokunsun.\n\n"
        "Bu parçanın ardından {sira2} ile yolculuğumuza devam edeceğiz. "
        "Siz de kalbinizdeki şarkıyı çaldırmak istiyorsanız kanalımıza "
        "ünlem çal yazarak parça adınızı göndermeniz yeterli.\n\n"
        "Bu akşam bize eşlik ettiğiniz için teşekkürler. İyi "
        "dinlemeler, iyi geceler diyorum, sevgiyle kalın!"
    ).format(nick=nick, title=title, siir=_SIIR_ANONS,
             hikaye=_HIKAYE_ANONS, geveze=geveze_bolum,
             calan=calan_bolum, sira2=siradaki)


def _engine_sarki_manzara(engine):
    try:
        calan = ""
        sira = ""
        if engine is not None:
            if getattr(engine, "current", None):
                calan = engine.current[1] if len(engine.current) > 1 else ""
            q = getattr(engine, "queue", None) or []
            idx = getattr(engine, "current_index", -1)
            if 0 <= idx + 1 < len(q):
                sira = q[idx + 1][1] if len(q[idx + 1]) > 1 else ""
        calan = str(calan or "").strip() or "(su an bilinmiyor)"
        if (sira or "").strip():
            sira = str(sira).strip()
        else:
            sira = "(henuz belli degil)"
        return calan, sira
    except Exception:
        return "(bilinmiyor)", "(bilinmiyor)"


_ANONS_ARTIFACT_RE = _re.compile(
    r"(?i)\byumu[şs]ak\s*z\b(?:\s+(?:ile\s+)?"
    r"(?:okunur|soylenir|denir|okunmali|telaffuz\s*edilir|diye\s*okunur))?")


def _anons_temizle(text):
    text = (text or "")
    text = _re.sub(r"[\x00-\x08\x0e-\x1f]|(\x03\d{0,2}(,\d{1,2})?)", "", text)
    text = text.replace("\x02", "")
    text = _re.sub(r"[\(\（\[]+.*?[\)\）\]]+", " ", text, flags=_re.S)
    text = _re.sub(r"\*[^*]*\*", " ", text)
    text = _ANONS_ARTIFACT_RE.sub(" ", text)
    text = _re.sub(r"[ \t]{2,}", " ", text)
    return text.strip(" \t.,;:!?…-–—\u2018\u2019\u201c\u201d")


def _tts_metin(text, temiz_parentez=True):
    text = _re.sub(r"\x03\d{0,2}(?:,\d{1,2})?", "", (text or ""))
    text = text.replace("\x02", "")
    text = _re.sub(r"[\x00-\x08\x0e-\x1f]", "", text)
    text = _re.sub(r"!(?:cal)\b", "ünlem çal", text, flags=_re.I)
    text = _re.sub(
        r"[\U0001F000-\U0001FAFF\U0001F900-\U0001F9FF\u2600-\u27BF"
        r"\uFE0F\u200D]", "", text)
    if not temiz_parentez:
        text = _ANONS_ARTIFACT_RE.sub(" ", text)
        text = _re.sub(r"[ \t]{2,}", " ", text)
        return text.strip(" \t.,;:!?…-–—\u2018\u2019\u201c\u201d")
    text = _re.sub(r"[\(\（\[]+.*?[\)\）\]]+", " ", text, flags=_re.S)
    text = _ANONS_ARTIFACT_RE.sub(" ", text)
    text = _re.sub(r"\*[^*]*\*", " ", text)
    text = _re.sub(r"[ \t]{2,}", " ", text)
    return text.strip(" \t.,;:!?…-–—\u2018\u2019\u201c\u201d")


_META_GIRIS_RE = _re.compile(
    r"^(?:[^.\n!?:]*?(?:bilgi icin|hemen hazirl|"
    r"\btabii\b|\belbette\b|\banladim\b|\banliyorum\b|\biste\b|"
    r"\bpeki\b|\btesekkur\b)[^.\n!?:]*?[.\n!?:]\s*)+",
    flags=_re.I | _re.S)


def _meta_giris_sil(text):
    if not text:
        return text
    es = (text or "").translate(_TRANS)
    m = _META_GIRIS_RE.match(es)
    if not m:
        return text
    kalan = (text[len(m.group(0)):] or "").strip()
    return kalan if len(kalan) >= 30 else text


_META_YORUM_PAT = [
    _re.compile(
        r"\b(?:ne\s+kadar|ne|cok)\s+guzel\s+bir\s+(?:hikaye|siir|dize|"
        r"fikra|soz|masal|sarki|anons|yorum|bolum)\b"),
    _re.compile(
        r"\bharika\s+bir\s+(?:hikaye|siir|dize|fikra|soz|masal|"
        r"sarki|anons)\b"),
    _re.compile(
        r"\b(?:bu|iste)\s+(?:hikaye|siir|dize|fikra|masal|soz)\s+"
        r"(?:cok\s+|ne\s+kadar\s+|gercekten\s+|bana\s+)*?(?:guzel|"
        r"keyifli|hos|harika|anlamli|etkileyici)\b"),
    _re.compile(
        r"\b(?:ne\s+|cok\s+)?(?:guzel|keyifli|hos|harika)\s+"
        r"(?:hikaye|siir|dize|fikra|masal)\b"),
    _re.compile(
        r"\b(?:hikaye|siir|dize|fikra|masal|dizeler)\s+"
        r"(?:beni\s+aldi|cok\s+hosuma\s+gitti|kulagima\s+hos\s+"
        r"geldi|icime\s+isledi|hosuma\s+gitti)\b"),
    _re.compile(r"\b(?:bayildim|cok\s+begendim|ne\s+de\s+guzel(?:mis)?"
                r")\b"),
    _re.compile(
        r"\bbolgenin\s+en\s+iyi\s+radyosu(?:ymus|ymis|mus|mis|"
        r"da)\b"),
    _re.compile(
        r"\b(?:radyo|program|kanal)(?:miz|muz(?:da)?)?\s+(?:cok\s+"
        r"guzel|cok\s+iyi|begeniliyor|begenildi|harika|supersin)\b"),
]


def _meta_yorum_sil(text):
    if not (text or "").strip():
        return text
    kalan = []
    for satir in (text or "").split("\n"):
        s = satir.strip()
        if not s:
            kalan.append("")
            continue
        parcalar = [c.strip() for c in
                    _re.split(r"(?<=[.!?…»])\s+", s) if c.strip()]
        if not parcalar:
            kalan.append(s)
            continue
        temiz = [c for c in parcalar
                 if not any(p.search(c.translate(_TRANS).lower())
                            for p in _META_YORUM_PAT)]
        if not temiz:
            continue
        kalan.append(" ".join(temiz) if len(temiz) != len(parcalar) else s)
    sonuc = "\n".join(kalan).strip()
    return sonuc if sonuc else text


_META_ACK = ("anladim", "anliyorum", "tamam", "peki", "olur",
             "tabii", "elbette")


_YAZMA_META_PAT = [
    _re.compile(r"\bne\s+yaz\w*orsun(?:uz)?\b|\bne\s+yaz\w*iyorsun(?:uz)?\b"),
    _re.compile(r"\byaz\w*orsunuz\b|\byaz\w*iyorsunuz\b"),
    _re.compile(r"\bne\s+(?:ok\w*uyorsunuz|soyl\w*uyorsunuz)\b"),
    _re.compile(r"\b(?:yazdim|yazdi|yazdimda|yazdigim|yazilmis|"
                r"yaziliyor|yaziyorum|yazmaya\s+calistim|"
                r"yazmaya\s+calisiyorum)\b"),
    _re.compile(r"\b(?:acele ettim|acele ediyorum|hizli yazdim|"
                r"kafamdan|kafamda|ilham|ilham geldi|canim yaniyor)\b"),
    _re.compile(r"\b(?:bu|iste|bu sefer|bu defa)\s+"
                r"(?:siir|hikaye|masal|fikra|anlati|kisa hikaye|siirim)\s*"
                r"[\w\s]{0,20}?"
                r"(?:geldi|oldu|cikti|hosuna gitti|guzel mi|oldu mu|"
                r"begendiniz mi|hos oldu mu|yakisti mi)\b"),
    _re.compile(r"\b(?:dinleyin de|siz de okuyun|siz okuyun|"
                r"okuyun da|okuyun da gorun|dinleyip de gorun)\b"),
    _re.compile(r"\b(?:basladim|bitirdim|bitiriyorum|tamamladim|"
                r"okumaya basliyorum|okumaya basladim)\b"),
    _re.compile(r"\b(?:okuyorum|okuyoruz|sunuyorum|sunuyoruz|"
                r"anlatiyorum|oku+yorum|dinliyorum)\b"),
]


def _yazma_meta_cumle_mi(cumle):
    t = (cumle or "").translate(_TRANS).lower()
    t = _re.sub(r"[^a-z0-9 ]+", " ", t)
    t = _re.sub(r"[ \t]{2,}", " ", t).strip()
    if not t:
        return False
    return any(p.search(t) for p in _YAZMA_META_PAT)


def _yazma_meta_sil(text):
    t = (text or "").strip()
    if not t:
        return ""
    kalan = []
    for satir in t.split("\n"):
        s = satir.strip()
        if not s:
            kalan.append("")
            continue
        if _yazma_meta_cumle_mi(s):
            continue
        parcalar = [c.strip() for c in
                    _re.split(r"(?<=[.!?…»])\s+", s) if c.strip()]
        if not parcalar:
            kalan.append(s)
            continue
        temiz = [c for c in parcalar if not _yazma_meta_cumle_mi(c)]
        if not temiz:
            continue
        kalan.append(" ".join(temiz) if len(temiz) != len(parcalar) else s)
    sonuc = "\n".join(kalan).strip()
    return sonuc


def _ai_kimlik_siz_mi(metin):
    t = (metin or "").strip()
    if not t:
        return False
    if _re.search(_AI_KIMLIK_KALIP, t):
        return False
    if _re.search(_AI_YAPAMAM_KALIP, t):
        return False
    n = t.translate(_TRANS).lower()
    if _re.search(r"\bben\s+(?:bir\s+)?(?:yapay\s+zeka|ai|bot|asistan|"
                  r"robot|bilgisayar|makine|model|dijital|yazilim|"
                  r"uygulama|sistem)\w*", n):
        return False
    if _re.search(r"\b(?:yapay\s+zeka|yapay\s+intelligence|dil\s+modeli|"
                  r"sozlesmeli\s+zeka|buyuk\s+dil\s+modeli)\w*", n):
        return False
    if _re.search(r"\b(?:sunu|bunu|bunlari|istedi|isteyeni|istedi|"
                  r"istedigin)\s+(?:yapamam|yapmiyorum|olamam|basaramam|"
                  r"gerceklestiremem|gerceklestiremiyorum|"
                  r"yerine\s+getiremem)\b", n):
        return False
    if _re.search(r"\b(?:yetersizim|yetersizsin|yeteneklerim\s+sinirli|"
                  r"gerceklestiremiyorum|gerceklestiremem|basaramam|"
                  r"yapamadim|yapamayacagim|olamiyorum|edemiyorum|edemem)\b",
                  n):
        return False
    if _re.search(r"\b(?:muzik|sarki|video|fotograf|film)\s+"
                  r"(?:calmiyorum|calamam|calmiyor|oynayamam)\w*", n):
        return False
    if _re.search(r"\b(?:dinleyici\s+degilsen|yayinci\s+degilsen|"
                  r"dj\s+degilsen|sadece\s+metin|yalnizca\s+metin)\b", n):
        return False
    return True


def _kose_meta_kalip_var_mi(metin):
    t = (metin or "").translate(_TRANS).lower()
    if not t.strip():
        return False
    if any(p.search(t) for p in _META_YORUM_PAT):
        return True
    return _yazma_meta_cumle_mi(metin)


_SIIR_BASLIK_PAT = _re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:[0-9]{1,2}\s*[.)\-:]?\s*)?"
    r"(?:k[ıi]ta|b[öo]l[üu]m)\s*[:\-)]?\s*[0-9]{0,2}\s*$",
    _re.I)
_SIIR_SATIR_NO_PAT = _re.compile(r"^\s*[0-9]{1,2}\s*[.)\-:]\s+")


def _siir_duzenle(metin):
    """AI siir cevabini 4 kita x 4 dize duzenine getirir.

    Baslik, numara ve markdown isaretlerini temizler; kitalar bos satirla
    ayrilmamissa 16 dizelik metni dortlu gruplara boler.
    """
    t = (metin or "").replace("\r\n", "\n").replace("\r", "\n")
    t = t.replace("**", "").replace("__", "")
    t = _re.sub(r"(?m)^\s*#{1,6}\s*", "", t)

    ham = []
    for satir in t.split("\n"):
        s = satir.strip()
        if not s:
            ham.append("")
            continue
        if s.startswith("```") or _SIIR_BASLIK_PAT.match(s):
            continue
        s = _SIIR_SATIR_NO_PAT.sub("", s).strip()
        if s:
            ham.append(s)

    bloklar, mevcut = [], []
    for s in ham:
        if not s:
            if mevcut:
                bloklar.append(mevcut)
                mevcut = []
            continue
        mevcut.append(s)
    if mevcut:
        bloklar.append(mevcut)

    toplam = sum(len(b) for b in bloklar)
    if 16 < toplam <= 20:
        for _ in range(toplam - 16):
            if bloklar and bloklar[0]:
                bloklar[0] = bloklar[0][1:]
                if not bloklar[0]:
                    bloklar.pop(0)
            else:
                break

    dizeler = [s for b in bloklar for s in b]

    if len(bloklar) == 4 and all(len(b) == 4 for b in bloklar):
        kitalar = bloklar
    elif len(dizeler) == 16:
        kitalar = [dizeler[i:i + 4] for i in range(0, 16, 4)]
    elif len(bloklar) == 2 and all(len(b) == 8 for b in bloklar):
        kitalar = [b[i:i + 4] for b in bloklar for i in (0, 4)]
    elif len(bloklar) == 4:
        kitalar = [b[:4] for b in bloklar if len(b) >= 4]
    else:
        return "\n\n".join("\n".join(b) for b in bloklar).strip()

    if len(kitalar) != 4 or any(len(k) != 4 for k in kitalar):
        return "\n\n".join("\n".join(b) for b in bloklar).strip()
    return "\n\n".join("\n".join(k) for k in kitalar)


def _siir_gibi_mi(metin, kita=4):
    """Metnin tam olarak `kita` kitadan ve her kitarin 4 dizeden olusmasini
    dogrular."""
    t = _siir_duzenle(metin)
    if not t:
        return False
    kitalar = [k.strip() for k in _re.split(r"\n\s*\n+", t) if k.strip()]
    if len(kitalar) != kita:
        return False
    for k in kitalar:
        satirlar = [s.strip() for s in k.splitlines() if s.strip()]
        if len(satirlar) != 4:
            return False
        if any(len(s) > 90 for s in satirlar):
            return False
    return True


def _siir_uret(svc, sistem, user):
    """4 kita x 4 dizeden olusan gecerli bir siir uretir; iki denemede
    basarisiz olursa None dondurur."""
    for deneme in range(2):
        try:
            istek = user
            if deneme:
                istek += (" SIMDI SADECE 4 KITA yaz; her kita TAM 4 dize "
                          "(toplam 16 dize) olsun, kitalar arasina bos "
                          "satir koy, baska hicbir sey yazma.")
            yanit = svc.ask(sistem, istek)
        except Exception:
            yanit = None
        yanit = _meta_yorum_sil(_anons_temizle(str(yanit or "").strip()))
        yanit = _siir_duzenle(yanit)
        if (yanit and not _dinleyici_ovgu_mi(yanit)
                and _ai_kimlik_siz_mi(yanit) and not _self_atif_mi(yanit)
                and _siir_gibi_mi(yanit, 4)):
            return yanit
    return None


_META_TASK = ("gerekiyor", "gerekir", "gerekli", "yazmam", "yapmam",
              "yazacagim", "hazirlayacagim", "hazirliyorum", "hazirladim",
              "anlatacagim", "anlaticagim", "olusturacagim",
              "olusturuyorum", "sunacagim", "sunuyorum", "basliyorum")


def _meta_yanit_mi(metin):
    t = (metin or "").translate(_TRANS).lower()
    t = _re.sub(r"[^a-z0-9 ]+", " ", t)
    t = _re.sub(r"[ \t]{2,}", " ", t).strip()
    if not t:
        return True
    if len(t) > 120:
        return False
    return (any(k in t for k in _META_ACK)
            and any(k in t for k in _META_TASK))


def _self_atif_mi(metin):
    t = (metin or "").translate(_TRANS).lower()
    t = _re.sub(r"[^a-z0-9 ]+", " ", t)
    t = _re.sub(r"[ \t]{2,}", " ", t).strip()
    if not t:
        return False
    for kelime in ("anladim", "anliyorum", "tamam", "peki",
                   "tesekkur ederim", "tesekkurler", "rica ederim",
                   "sag ol", "sagol", "eyvallah", "bana tesekkur",
                   "ben tesekkur", "secerim", "sectim", "dinlerim",
                   "sundum", "sundum sana", "yaptim", "hallettim",
                   "gorevimi", "gorev tamam", "kendime tesekkur",
                   "bilgi faydali oldu", "faydali oldu", "bilgi icin "
                   "tesekkur", "bilgi verdin", "ogrenmis oldum",
                   "harika bir sistem", "istek yapmak cok kolaymis",
                   "istek almak kolay", "istem kolay", "istem yapmak",
                   "sistem hakkinda", "yapilabiliyormus",
                   "istemek kolay", "istemek kolaymis", "kolay bir yontem",
                   "kolay bir yontemmis", "yontemmus", "yontemis",
                   "istek yapmanin", "istek yapmanin yolu", "sarki istegi "
                   " nasil", "anlatayim nasil", "yapabilirsiniz",
                   "nereye", "nereye yaz", "isteklerimizi", "isteklerinizi",
                   "istek isteklerini", "kanala yaz", "kanalimiza yaz",
                   "kanaliniza yaz", "yazin yeter", "yazman yeter",
                   "yazman yeterli", "yazmaniz yeterli", "cal komutu",
                   "komutuyla", "komutla", "komut ile", "sisteme",
                   "harika bir jest"):
        if kelime in t:
            return True
    return False


def _dinleyici_ovgu_mi(metin):
    t = (metin or "").translate(_TRANS).lower()
    t = _re.sub(r"[^a-z0-9 ]+", " ", t)
    t = _re.sub(r"[ \t]{2,}", " ", t).strip()
    if not t or len(t) > 2200:
        return False
    sahip = ("siiriniz", "hikayeniz", "fikraniz", "yazdigin",
             "anlattigin", "anlattigini", "dinledik", "dinleyenlerin")
    ovgu = ("cok guzel", "harika", "mukemmel", "super", "begenildi",
            "begeniyoruz", "bravo", "alkis", "basimizin ustunde",
            "basimizin uzerinde", "yeriniz var", "adina cekildi")
    if any(s in t for s in sahip) and any(o in t for o in ovgu):
        return True
    for kal in ("siiriniz cok guzel", "siirinizi cok begeniyoruz",
                "hikayeniz cok guzel", "fikraniz cok guzeldi",
                "biz cok begeniyoruz", "bizim adiniza cokguzel",
                "bir alkis alalim", "begenildigi icin mutluyuz",
                "dinleyenler olarak cok sevincli", "sizlere tesekkur",
                "ne guzelmis", "cok guzelmis", "harikaymis",
                "ne kadar guzel", "mukemmelmis", "buyuk bir keyifle",
                "buyuk keyifle", "keyifle dinleyecek",
                "keyifle dinleyeceksiniz", "dinleyicileriniz",
                "dinleyicilerimiz", "dinleyicilerine", "siz de dinleyin"):
        if kal in t:
            return True
    return False


def _istek_anons_iptal_mi(metin):
    t = (metin or "").translate(_TRANS).lower()
    t = _re.sub(r"[^a-z0-9 ]+", " ", t)
    t = _re.sub(r"[ \t]{2,}", " ", t).strip()
    if not t:
        return False
    for k in ("reklam", "tempocast", "www", "ziyaret", "satin al",
              "sat in al", "sitemiz", "sitemizi", "web site",
              "radyonuzu kur", "radyonu kur", "kendi radyonu",
              "programi edin", "programini al", "program al",
              "internet radyo", "radyo kurmak", "radyo kur",
              "radyo acmak", "radyo programi", "kendi radyom",
              "radyo yayini", "kurmak guzel", "guzel bir secenek"):
        if k in t:
            return True
    for kal in ("siir kosesi", "siir kosesinde", "siir kosemiz",
                "siir saati", "siir saati basliyor",
                "hikaye kosesi", "hikaye kosesinde", "hikaye kosemiz",
                "hikaye saati", "fikra kosesi", "masal kosesi",
                "geveze kosesi", "anons kosesi",
                "istek siir hikaye", "istek ve siir", "siir ve hikaye",
                "hikaye ve siir"):
        if kal in t:
            return True
    return False


def _sarki_temiz_adi(title):
    t = (title or "").strip()
    t = t.replace(" – ", " - ").replace(" — ", " - ")
    t = _re.sub(
        r"\.(?:mp3|wav|m4a|aac|ogg|oga|opus|flac|wma|webm|mp4)\s*$",
        "", t, flags=_re.I)
    t = _re.sub(r"\s*\[\s*[A-Za-z0-9_-]{6,14}\s*\]\s*$", "", t)
    t = _re.sub(r"\s*-\s*[0-9a-f]{6}\s*$", "", t, flags=_re.I)
    t = _re.sub(
        r"\s*-\s*(?=[A-Za-z0-9]{6,12}\s*$)(?=[^\s]*\d)"
        r"[A-Za-z0-9]{6,12}\s*$", "", t)
    t = _re.sub(r"\s*-\s*[Tt]opic\s*(?=-\s|$)", "", t)
    t = _re.sub(
        r"\s*\(?\s*(?:official\s+(?:audio|video)|official\s+music\s+video"
        r"|lyrics|with\s+lyrics|hd|full\s+album)\s*\)?\s*$",
        "", t, flags=_re.I)
    t = _re.sub(
        r"\s*\([^()]*(?:versiyon|version|remix|akustik|canli|live|"
        r"genisletilmis|resmi|official|duet|slow|klip)[^()]*\)\s*",
        " ", t, flags=_re.I)
    t = _re.sub(r"\s+-\s*$", "", t)
    parcalar = [p.strip() for p in t.split("-") if p.strip()]
    if len(parcalar) >= 3 and parcalar[0].lower() == parcalar[-1].lower():
        t = " - ".join(parcalar[:-1])
    t = _re.sub(r"[ \t]{2,}", " ", t)
    return t.strip(" -")


def _sanatci_eser_ayir(title):
    """'Sanatci - Eser' basligini sanatci ve eser olarak ayirir."""
    t = _sarki_temiz_adi(title)
    if " - " in t:
        sanatci, eser = t.split(" - ", 1)
        return sanatci.strip(), eser.strip()
    return "", t.strip()


def _armagan_sonek(ad):
    norm = (ad or "").strip().rstrip("'").translate(_TRANS).lower()
    if not norm:
        return "le"
    unlu = "aeıioöuü"
    son_v = next((c for c in reversed(norm) if c in unlu), "")
    kalin = son_v in "aıou"
    if norm[-1] in unlu:
        return "yla" if kalin else "yle"
    return "la" if kalin else "le"


class TomBot(QObject):
    istek = pyqtSignal(str, str, str)
    armagan = pyqtSignal(str, str, str, str, str)
    komut = pyqtSignal(str, str, str)
    radyo_komut = pyqtSignal(str, str, str)
    greeted = pyqtSignal(str, str, str)
    log = pyqtSignal(str)
    anons_goster = pyqtSignal(str, str, str)
    dj_yaz_geldi = pyqtSignal(str, str, bool)
    geveze_armagan = pyqtSignal(str, str, str, str, object)
    baglanti_durumu = pyqtSignal(str, str)
    okey_hash_gerekli = pyqtSignal()

    _TR_MAP = _TRANS

    _EMOJI_MAP = {
        "\U0001F3B5": "*",
        "\U0001F60D": "<3",
        "\U0001F44B": "{o/}",
        "\U0001F601": ":)",
        "\U0001F496": "<3",
        "\U0001F60E": ";)",
        "\U0001F525": "*alev*",
        "\U0001F641": ":/",
        "\U0001F60A": ":)",
        "\U0001F609": ";)",
        "\U0001F916": "{bot}",
        "\U0001F622": ":(",
        "\U0001F44A": "*",
    }

    _AI_CFG_TTL = 3.0
    _ai_cfg_cache = None
    _ai_cfg_cache_time = 0.0
    _bot_words_cache = None
    _bot_words_cache_time = 0.0

    def _baglanti_olustur(self, platform):
        if str(platform or "").lower() == "okey":
            conn = OkeyConnection()
            conn.auto_reconnect_enabled = True
        else:
            conn = IRCConnection()
            conn.auto_reconnect_enabled = False
            conn.nick_auto_retry = True
        conn.set_callbacks(
            connected=self._on_connected,
            message=self._on_message,
            privmsg=self._on_privmsg,
            user_join=self._on_user_join,
            user_part=self._on_user_part,
            quit=self._on_kullanici_ayrildi,
            nick_change=self._on_kullanici_nick,
            names=self._on_names,
            error=self._on_error,
            status=self._on_status,
            auth_failed=self._on_auth_failed,
        )
        return conn

    def __init__(self, parent=None):
        super().__init__(parent)
        self.enabled = False
        self.broadcast_active = False
        self._greet_cds = {}
        self._platform = "irc"
        self.irc = self._baglanti_olustur("irc")
        self._eglence_aktif = True
        self._eglence_sahip = ""
        self._sosyal_cd = {}
        self._armagan_cd = {}
        self._welcome_cd = {}
        self._istek_cd = {}
        self._istek_son = {}
        self._istek_son_ts = {}
        self._cmd_cd = {}
        self._susdurma = {}
        self._sustur_set = set()
        self._sustur_mtime = None
        self._bilmece = None
        self._bilmece_son = -1
        self._tb_tokens = float(_MESAJ_TB_CAP)
        self._tb_ts = _time.time()
        self._chan_users = {}
        self.ai_tools = {
            "hava": self._tool_hava,
            "kural_ekle": self._tool_kural_ekle,
            "kurallar": self._tool_kurallar,
            "web": self._tool_web,
        }
        self._lim_key = None
        self._limiter = ChatLimiter()
        self.mesaj_kutusu_acik = True

        self._engine = None
        self._last_voice_anons_time = 0.0
        self._voice_anons_lock = threading.Lock()
        self._aralik_atla = False
        self._panel_sesli = []
        self._panel_sesli_lock = threading.Lock()
        self._dj_icerik_sub = 0
        self._nasil_timer = QTimer(self)
        self._nasil_timer.setInterval(30 * 60 * 1000)
        self._nasil_timer.timeout.connect(self._nasil_hatirlat)
        self._nasil_timer.start()

    @staticmethod
    def _ai_cfg():
        now = _time.time()
        if (TomBot._ai_cfg_cache is not None
                and now - TomBot._ai_cfg_cache_time < TomBot._AI_CFG_TTL):
            return TomBot._ai_cfg_cache
        cfg = (load_config() or {}).get("dj", {}) or {}
        platform = str(cfg.get("bot_platform") or "").strip().lower()
        if platform not in ("okey", "irc"):
            platform = ("irc" if str(cfg.get("irc_server") or "").strip()
                        else "okey")
        nick_key = "okey_nick" if platform == "okey" else "irc_nick"
        provider = str(cfg.get("ai_provider", "") or "")
        api_key = str(cfg.get("ai_api_key", "") or "")
        if provider == "gemini" and not api_key:
            api_key = _gemini_test_key()
        api_key2 = str(cfg.get("ai_api_key2", "") or "")
        if provider == "gemini" and api_key2:
            try:
                from core.ai_service import set_fallback_key
                set_fallback_key(api_key2)
            except Exception:
                pass
        sonuc = {
            "provider": provider,
            "api_key": api_key,
            "api_key2": api_key2,
            "model": str(cfg.get("ai_model", "") or ""),
            "owner": str(cfg.get("ai_owner_nick", "") or ""),
            "personality": str(cfg.get("ai_personality", "") or ""),
            "filters": bool(cfg.get("ai_filters", True)),
            "api_enabled": bool(cfg.get("ai_api_enabled", True)),
            "max_q": int(cfg.get("ai_max_questions", 3) or 3),
            "cool": int(cfg.get("ai_cooldown_min", 5) or 5),
            "botname": str(cfg.get("irc_botname", "Tom") or "Tom"),
            "nick": str(cfg.get(nick_key, "") or ""),
            "platform": platform,
        }
        TomBot._ai_cfg_cache = sonuc
        TomBot._ai_cfg_cache_time = now
        return sonuc

    def _bot_words(self):
        now = _time.time()
        if (TomBot._bot_words_cache is not None
                and now - TomBot._bot_words_cache_time < TomBot._AI_CFG_TTL):
            return TomBot._bot_words_cache
        cfg = self._ai_cfg()
        isimler = set()
        for ad in (cfg["botname"], cfg["nick"]):
            if ad:
                low = ad.lower()
                isimler.add(low)
                isimler.add(low.replace("-", " "))
                isimler.add(low.replace(" ", "-"))
        TomBot._bot_words_cache = isimler
        TomBot._bot_words_cache_time = now
        return isimler

    def _kucuk(self, text):
        return str(text or "").translate(_TRANS).lower()

    def _bir_nesne(self, msg):
        if not msg:
            return False
        low = self._kucuk(msg)
        for ad in self._bot_words():
            ad = ad.strip()
            if not ad:
                continue
            pos = 0
            while True:
                pos = low.find(ad, pos)
                if pos == -1:
                    break
                once = low[pos - 1] if pos > 0 else ""
                if once.isalpha():
                    pos += len(ad)
                    continue
                ek = ""
                for c in low[pos + len(ad):]:
                    if not c.isalpha():
                        break
                    ek += c
                if len(ek) <= 2:
                    return True
                pos += len(ad)
        return False

    def _is_owner(self, nick):
        o = self._ai_cfg()["owner"]
        return bool(o) and (nick or "").casefold() == o.casefold()

    def _komut_cd_izin(self, nick, kod):
        key = ((nick or "").casefold(), kod)
        simdi = _time.time()
        es = self._cmd_cd.get(key, 0)
        if simdi - es < _CMD_CD_SN:
            return False
        if len(self._cmd_cd) > 1000:
            esik = simdi - 120
            for k, t in list(self._cmd_cd.items()):
                if t < esik:
                    self._cmd_cd.pop(k, None)
        self._cmd_cd[key] = simdi
        return True

    def _istek_cd_izin(self, nick, armagan=False):
        key = (("arm_" if armagan else "") + (nick or "")).casefold()
        simdi = _time.time()
        es = self._istek_cd.get(key, 0)
        if simdi - es < _ISTEK_CD_SN:
            return False
        self._istek_cd[key] = simdi
        return True

    def _istek_tekrari(self, nick, metin):
        key = (nick or "").casefold()
        m = (metin or "").strip().lower()
        simdi = _time.time()
        if (m and self._istek_son.get(key) == m
                and simdi - self._istek_son_ts.get(key, 0) < _ISTEK_DUP_SN):
            return True
        self._istek_son[key] = m
        self._istek_son_ts[key] = simdi
        return False

    def _kuyruk_dolu(self):
        eng = self._engine
        if eng is None:
            return False
        try:
            count = eng.istek_count() if hasattr(eng, "istek_count") else 0
        except Exception:
            count = 0
        return count >= _ISTEK_TAVAN

    def _sustur_yolu(self):
        return os.path.join(data_dir(), "sustur.txt")

    @staticmethod
    def _sustur_ad(satir):
        parca = (satir or "").strip()
        ad, ayr, son = parca.rpartition("|")
        if not ayr:
            return parca, None
        try:
            return ad, float(son)
        except ValueError:
            return parca, None

    def _sustur_listesi(self):
        try:
            yol = self._sustur_yolu()
            mt = os.path.getmtime(yol)
            if self._sustur_mtime == mt:
                return self._sustur_set
            yeni = set()
            with open(yol, "r", encoding="utf-8") as f:
                for satir in f:
                    if not satir.strip() or satir.strip().startswith("#"):
                        continue
                    ad, bit = self._sustur_ad(satir)
                    if not ad:
                        continue
                    if bit is not None and _time.time() >= bit:
                        continue
                    yeni.add(ad.casefold())
            self._sustur_set = yeni
            self._sustur_mtime = mt
        except Exception:
            self._sustur_set = getattr(self, "_sustur_set", set())
        return self._sustur_set

    def _susdurulu(self, nick):
        key = (nick or "").casefold()
        if key and key in self._sustur_listesi():
            return True
        simdi = _time.time()
        bit = self._susdurma.get(key, 0)
        if bit and simdi < bit:
            return True
        if bit:
            self._susdurma.pop(key, None)
        return False

    def _bilmece_baslat(self):
        if self._bilmece is not None:
            return
        try:
            secim = _random.randrange(len(_BILMECELER))
            if secim == self._bilmece_son:
                secim = (secim + 1) % len(_BILMECELER)
            self._bilmece_son = secim
            soru, cevap = _BILMECELER[secim]
            ch = self.irc.channel
            durum = {
                "soru": soru,
                "cevap": cevap,
                "cev_sade": _bilmece_sade(cevap),
                "kanal": ch,
                "bitis": _time.time() + _BILMECE_SN,
            }
            self._bilmece = durum
            self.send(ch, (
                "\x03\x02\x0306? BILMECE ?\x03\x0f\n"
                "\x03\x02\x0303{soru}\x03\x0f\n"
                "\x02\x0305Ilk dogru cevabi yazan kazanir\x03\x0f "
                "\x02\x0306(cevap suresi 5 dakika)\x03\x0f"
            ).format(soru=soru))
            self._dj_voice(_DJ_BILMECE_SES(soru),
                           "DJ Program - Bilmece", istek_korumali=True)
            threading.Thread(target=self._bilmece_sure_doldu,
                             args=(durum,), daemon=True).start()
        except Exception:
            self._bilmece = None

    def _bilmece_sure_doldu(self, durum):
        try:
            _time.sleep(_BILMECE_SN)
        except Exception:
            return
        if self._bilmece is not durum:
            return
        self._bilmece = None
        try:
            self.send(durum["kanal"], (
                "\x03\x02\x0305Sure doldu!\x03\x0f "
                "\x02\x0306Cevap:\x03\x0f "
                "\x02\x0303{c}\x03\x0f "
                "\x0306Bilen cikmadi, bir dahakine!\x03\x0f").format(
                    c=durum["cevap"]))
        except Exception:
            pass

    def _bilmece_kontrol(self, channel, nick, msg):
        durum = self._bilmece
        if not durum:
            return False
        if durum["bitis"] < _time.time():
            return False
        cev = durum.get("cev_sade") or ""
        if len(cev) < 3:
            return False
        mesaj = _bilmece_sade(msg)
        if not _re.search(r"(?<![a-z0-9])" + _re.escape(cev)
                          + r"(?![a-z0-9])", mesaj):
            return False
        self._bilmece = None
        self.send(channel, (
            "\x03\x02\x0306{nick}\x03\x0f "
            "\x02\x0303bildi!\x03\x0f "
            "\x02\x0305Dogru cevap:\x03\x0f "
            "\x02\x0303{c}\x03\x0f "
            "\x02\x0306Tebrikler!\x03\x0f \U0001F389").format(
                nick=nick, c=durum["cevap"]))
        return True

    def _akis_izin(self):
        simdi = _time.time()
        self._tb_tokens = min(float(_MESAJ_TB_CAP),
                              self._tb_tokens + (simdi - self._tb_ts)
                              * _MESAJ_TB_RATE)
        self._tb_ts = simdi
        if self._tb_tokens >= 1.0:
            self._tb_tokens -= 1.0
            return True
        return False

    @property
    def connected(self):
        try:
            if not getattr(self, "irc", None):
                return False
            srv = getattr(self.irc, "server_obj", None)
            if srv is None:
                return False
            return bool(srv.is_connected())
        except Exception:
            return False

    def start(self, server, port, nick, channel, password="",
              platform="irc", hash=""):
        self.stop()
        self.enabled = True
        self.broadcast_active = False
        platform = str(platform or "irc").lower()
        if platform == "okey":
            if not isinstance(self.irc, OkeyConnection):
                self.irc = self._baglanti_olustur("okey")
        else:
            if not isinstance(self.irc, IRCConnection):
                self.irc = self._baglanti_olustur("irc")
        self._platform = platform

        try:
            _cfg = load_config() or {}
            _dj = _cfg.get("dj", {}) or {}
            self._eglence_aktif = bool(_dj.get("eglence_aktif", True))
            self._eglence_sahip = str(_dj.get("eglence_sahip", "")).strip()
            if self._eglence_sahip:
                yetkili_ekle(self._eglence_sahip)
        except Exception:
            self._eglence_aktif = True
            self._eglence_sahip = ""

        try:
            if platform == "okey":
                self.irc.connect(server, port, nick, channel, password,
                                 hash=hash)
            else:
                self.irc.connect(server, port, nick, channel, password)
        except Exception as e:
            self.log.emit("[TOM] Baglanti baslatilamadi: %s" % e)

    def stop(self):
        self.enabled = False
        self.broadcast_active = False
        try:
            self.irc.disconnect()
        except Exception:
            pass

    def _ascii(self, text):
        if not text:
            return ""
        if getattr(self.irc, "platform", "") == "okey":
            return metin_temizle(text)
        text = str(text).translate(self._TR_MAP)
        for emoji, rep in self._EMOJI_MAP.items():
            text = text.replace(emoji, rep)
        keep = set("\x02\x03\x07\x0f\x16\x1d\x1f")
        out = []
        for ch in text:
            o = ord(ch)
            if o < 32:
                if ch in keep:
                    out.append(ch)
                continue
            if o == 127:
                continue
            if 32 <= o <= 126:
                out.append(ch)
        return "".join(out)

    def _kanal_izinli(self, channel):
        ch = str(channel or "").strip()
        if not ch or ch.startswith("PM:"):
            return False
        irc = getattr(self, "irc", None)
        if irc is None:
            return False
        try:
            return bool(irc.is_allowed_channel(ch))
        except Exception:
            return False

    def send(self, channel, text):
        if not self.enabled:
            return False
        try:
            ch = str(channel or "").strip()
            hedef_pm = ch.startswith("PM:")
            if not hedef_pm and not self._kanal_izinli(ch):
                return False
            satirlar = str(text).replace("\r\n", "\n").replace(
                "\r", "\n").split("\n")
            if len(satirlar) <= 1:
                return self._tek_satir_gonder(ch, hedef_pm,
                                              self._ascii(text))
            threading.Thread(target=self._cok_satir_gonder,
                             args=(ch, hedef_pm, satirlar),
                             daemon=True).start()
            return True
        except Exception:
            return False

    def _tek_satir_gonder(self, ch, hedef_pm, temiz):
        if not temiz:
            return False
        if hedef_pm:
            return self.irc.send_private_message(ch[3:], temiz)
        return self.irc.send_message(temiz, ch)

    def _cok_satir_gonder(self, ch, hedef_pm, satirlar):
        ilk = True
        for s in satirlar:
            if not ilk:
                _time.sleep(0.6)
            ilk = False
            temiz = self._ascii(s)
            if not temiz:
                continue
            try:
                self._tek_satir_gonder(ch, hedef_pm, temiz)
            except Exception:
                pass

    def _nasil_hatirlat(self):
        if not (self.broadcast_active and self._engine is not None):
            return
        self._dj_voice(_DJ_NASIL_ISTEK_SES(), "DJ Program - Istek Kosesi",
                       istek_korumali=True)

    def _on_connected(self):
        etiket = "OKEY" if getattr(self.irc, "platform", "") == "okey" else "IRC"
        self.log.emit(
            "[%s] Baglandi: nick=%s, kanal=%s" %
            (etiket, self.irc.nickname, self.irc.channel))

    def _on_status(self, text, state=""):
        try:
            self.baglanti_durumu.emit(str(text or ""), str(state or ""))
        except Exception:
            pass

    def _on_auth_failed(self):
        self.log.emit(
            "[OKEY] Hash gecersiz veya bulunamadi. "
            "Bot Ayarlari > HASH AL ile yeniden giris yapin.")
        try:
            self.okey_hash_gerekli.emit()
        except Exception:
            pass

    def _on_error(self, msg):
        self.log.emit("[TOM] " + str(msg))

    def _maybe_greet(self, channel, nick, msg):
        if self._is_bot(nick):
            return
        if not self._bir_nesne(msg):
            return
        selam = _random.choice(_TOM_GREETINGS).format(nick=nick)
        self.send(channel, selam)

    def _on_user_join(self, channel, nick, ident, host):
        if not self.enabled:
            return
        if not self._kanal_izinli(channel):
            return
        key = (nick or "").strip("@+%&~").casefold()
        if not key or key == self.irc.nickname.casefold():
            return
        self._uye_ekle(channel, nick)
        if self._is_bot(nick):
            return

    def _on_user_part(self, channel, nick, ident, host):
        if not self._kanal_izinli(channel):
            return
        self._uye_sil(channel, nick)

    def _on_kullanici_ayrildi(self, nick, ident, host):
        for sozluk in self._chan_users.values():
            sozluk.pop((nick or "").strip("@+%&~").casefold(), None)

    def _on_kullanici_nick(self, old, new):
        if not old or not new or old.casefold() == new.casefold():
            return
        eski = old.strip("@+%&~").casefold()
        for sozluk in self._chan_users.values():
            gorunen = sozluk.pop(eski, None)
            if gorunen:
                sozluk[new.strip("@+%&~").casefold()] = new.strip("@+%&~")
        bit = self._susdurma.pop(old.casefold(), None)
        if bit is not None:
            self._susdurma[new.casefold()] = bit
        if old.casefold() in self._sustur_listesi():
            try:
                yol = self._sustur_yolu()
                satirlar = []
                if os.path.exists(yol):
                    with open(yol, "r", encoding="utf-8") as f:
                        satirlar = [x for x in f.read().splitlines()
                                    if x.strip()]
                cikti = []
                eski = old.strip("@+%&~")
                for x in satirlar:
                    ad, ayr, son = x.strip().rpartition("|")
                    if not ayr:
                        ad, son = x.strip(), ""
                    if ad.casefold() == eski.casefold():
                        cikti.append(new.strip("@+%&~")
                                     + ("|" + son if ayr else ""))
                    else:
                        cikti.append(x)
                with open(yol, "w", encoding="utf-8") as f:
                    if cikti:
                        f.write("\n".join(cikti) + "\n")
                self._sustur_mtime = None
            except Exception:
                pass

    def _on_names(self, channel, names):
        key = (channel or "").strip().lower()
        if not key:
            return
        sozluk = {}
        for n in names or []:
            temiz = (n or "").strip("~&@%+")
            if temiz:
                sozluk.setdefault(temiz.casefold(), temiz)
        self._chan_users[key] = sozluk

    def _uye_ekle(self, channel, nick):
        key = (channel or "").strip().lower()
        if not key:
            return
        temiz = (nick or "").strip("~&@%+")
        if not temiz:
            return
        sozluk = self._chan_users.setdefault(key, {})
        sozluk[temiz.casefold()] = temiz

    def _uye_sil(self, channel, nick):
        key = (channel or "").strip().lower()
        if not key:
            return
        sozluk = self._chan_users.get(key)
        if sozluk:
            sozluk.pop((nick or "").strip("@+%&~").casefold(), None)

    def _kanal_uyeleri(self, channel, kaldi_mi=True):
        key = (channel or "").strip().lower()
        sozluk = self._chan_users.get(key) or {}
        benim = (self.irc.nickname or "tom").casefold()
        listem = []
        for nick in sozluk.values():
            temiz = (nick or "").strip("@+%&~")
            if not temiz or temiz.casefold() == benim or self._is_bot(temiz):
                continue
            listem.append(temiz)
        return listem

    @staticmethod
    def _is_bot(nick):
        base = (nick or "").strip("@+%&~").lower()
        return base in _BOT_NICKS or base.endswith(".bot") or base.endswith("-bot")

    def _on_message(self, channel, nick, message):
        if not self.enabled:
            return
        if nick.lower() == self.irc.nickname.lower():
            return
        if self._is_bot(nick):
            return
        if not self._kanal_izinli(channel):
            return
        msg = (message or "").strip()
        if not msg:
            return
        if self._susdurulu(nick):
            return
        if not self._is_owner(nick) and not self._akis_izin():
            _radyo_istegi = (
                self._kucuk(msg).split(None, 1)[0] == "!radyo"
                if msg else False)
            if not (_radyo_istegi and _radyo_yetkili_mi(nick)):
                return
        global _MESSAGE_COUNTS, _MESSAGE_LAST, _DISPLAY_NAMES
        nick_key = nick.casefold()
        _MESSAGE_COUNTS[nick_key] = _MESSAGE_COUNTS.get(nick_key, 0) + 1
        _MESSAGE_LAST[nick_key] = _time.time()
        _DISPLAY_NAMES[nick_key] = nick
        if len(_MESSAGE_COUNTS) > 250:
            esik = _time.time() - 3600
            eski = [k for k, son in _MESSAGE_LAST.items() if son < esik]
            for k in eski:
                _MESSAGE_COUNTS.pop(k, None)
                _MESSAGE_LAST.pop(k, None)
                _DISPLAY_NAMES.pop(k, None)
        if self._bilmece_kontrol(channel, nick, msg):
            return
        handled = self._handle_command(channel, nick, msg)
        if handled:
            return
        adreslendi = self._bir_nesne(msg)
        if self._yerel_bilgi(channel, nick, msg, adreslendi):
            return
        if self._social_tepki(channel, nick, msg):
            return
        if self._armagan_sohbet(channel, nick, msg):
            return
        if adreslendi:
            if not self._chat(channel, nick, msg):
                self._maybe_greet(channel, nick, msg)

    def _yer_bul(self, low):
        kelimeler = [t for t in _re.split(r"[^a-z0-9]+", low) if t]
        adaylar = []
        for t in kelimeler:
            if t in _YER_FILLER:
                continue
            if any(k in t for k in ("hava", "sicak", "derece", "durum",
                                    "nasil", "kac", "suan", "bugun",
                                    "yarin")):
                continue
            adaylar.append(t)
        yer = " ".join(adaylar[:2])
        return yer or "istanbul"

    def _yerel_bilgi(self, channel, nick, msg, adreslendi):
        if not self.enabled or not adreslendi or self._is_bot(nick):
            return False
        low = self._kucuk(msg)
        if not low:
            return False
        simdi = _time.time()
        key = (nick or "").casefold()
        cdkey = "i:" + key

        _yonelim = ("yayinda" in low or "canli" in low or "canlida" in low
                    or "mikrofon" in low)
        _soru_eki = ("misin", "misin", "musun", "musunuz", "misiniz",
                     "misiniz", "miyiz", "miyiz", "miyorsun",
                     "miyorsunuz", "miyim", "misiniz")
        _soru_pcik = _re.search(r"\b(?:mi|mı|mu|mü)\b", low) is not None
        if _yonelim and (any(q in low for q in _soru_eki) or _soru_pcik):
            if simdi - self._sosyal_cd.get(cdkey, 0) < _BILGI_CD:
                return True
            self._sosyal_cd[cdkey] = simdi
            if self.broadcast_active:
                yanit = ("Evet, su an yayindayiz! Muzik akiyor, "
                         "isteklerinizi bekliyorum \x03\x07\U0001F3B5\x03\x0f")
            else:
                yanit = ("Hayir, su an yayinda degilim. Kanala guvenle "
                         "istek yazabilirsiniz; yayina basladigimizda "
                         "herkese duyuracagim \x03\x07\U0001F4A1\x03\x0f")
            self.send(channel,
                      "\x03\x02\x0306{nick}\x03\x02\x03\x0f {yanit}".format(
                          nick=nick, yanit=yanit))
            return True

        hava = (any(w in low for w in ("hava", "derece", "sicaklik"))
            and any(w in low for w in ("nasil", "kac", "durum", "durumu",
                                       "hakkinda", "olacak", "ka"))) \
            or low.rstrip("?").startswith("tom hava")
        if hava:
            if simdi - self._sosyal_cd.get(cdkey, 0) < _BILGI_CD:
                return True
            yer = self._yer_bul(low)
            yanit = get_weather(yer)
            self._sosyal_cd[cdkey] = simdi
            self.send(
                channel,
                "\x03\x02\x0306{nick}\x03\x02\x03\x0f {yanit}".format(
                    nick=nick, yanit=yanit))
            return True

        if "saat" in low and any(w in low for w in ("kac", "suan", "simdi",
                                                    "ne")):
            if simdi - self._sosyal_cd.get(cdkey, 0) < _BILGI_CD:
                return True
            self._sosyal_cd[cdkey] = simdi
            saat = _now_istanbul().strftime("%H:%M")
            self.send(channel,
                      "\x03\x02\x0306{nick}\x03\x02\x03\x0f "
                      "su an saat \x03\x02\x0303{saat}\x03\x0f".format(
                          nick=nick, saat=saat))
            return True

        if any(t in low for t in ("hangi gun", "gunlerden", "hangi tarih",
                                  "tarih kac", "gununa girdik")):
            if simdi - self._sosyal_cd.get(cdkey, 0) < _BILGI_CD:
                return True
            self._sosyal_cd[cdkey] = simdi
            n = _now_istanbul()
            tarih = "%s, %d %s %d" % (
                _GUNLER[n.weekday()], n.day, _AYLAR[n.month - 1], n.year)
            self.send(channel,
                      "\x03\x02\x0306{nick}\x03\x02\x03\x0f "
                      "\x03\x0303{tarih}\x03\x0f".format(
                          nick=nick, tarih=tarih))
            return True

        return False

    def _social_tepki(self, channel, nick, msg):
        if not self.enabled or self._is_bot(nick):
            return False
        return False

    def _armagan_sohbet(self, channel, nick, msg):
        if not self.enabled or self._is_bot(nick):
            return False
        low = self._kucuk(msg)
        if not low:
            return False
        if "armagan" not in low and "hediye" not in low:
            return False
        if not self._bir_nesne(msg):
            return False
        key = (nick or "").casefold()
        simdi = _time.time()
        if simdi - self._armagan_cd.get(key, 0) < 90:
            return True
        self._armagan_cd[key] = simdi
        self.send(channel, _random.choice(_ARMAGAN_BOT_YANIT).format(nick=nick))
        return True

    def _on_privmsg(self, nick, message):
        if not self.enabled:
            return
        if nick.lower() == self.irc.nickname.lower():
            return
        if self._is_bot(nick):
            return
        if self._susdurulu(nick):
            return
        text = (message or "").strip()
        if not text:
            return
        low = text.lower()
        if any(k in low for k in _PM_IGNORE):
            return
        if (low.startswith(("cal ", "çal ", "!cal "))
                or low in ("cal", "çal", "!cal")):
            parcalar = text.split(None, 1)
            rest = parcalar[1].strip() if len(parcalar) > 1 else ""
            if not self.broadcast_active:
                self.irc.send_private_message(
                    nick, self._ascii(_yayin_kapali_yanit(nick)))
                return
            if not self._istek_cd_izin(nick):
                self.irc.send_private_message(
                    nick, self._ascii(
                        "\x0301az once istek yaptin, sarki arasinda nefes "
                        f"alalim {int(_ISTEK_CD_SN)} sn\x03\x0f \U0001F60A"))
                return
            if self._istek_tekrari(nick, rest):
                return
            if self._kuyruk_dolu():
                self.irc.send_private_message(
                    nick, self._ascii(
                        "\x0301kuyruk dolu su an; sarkin kuyrukta, "
                        "birazdan tekrar yazabilirsin\x03\x0f \U0001F60A"))
                return
            self.istek.emit("PM:" + nick, nick, rest)
            self.irc.send_private_message(
                nick, self._ascii(
                    f"\x0303Sarkin kuyruga eklendi {nick}!\x03\x0f "
                    f"\x0305birazdan yayinda duyacaksin "
                    f"\U0001F3B5 \U0001F496\x03\x0f"))
            self.log.emit(f"[TOM] PM istek kabul: {nick} -> {rest}")
            return
        yanit = (
            "\x0303Sarkini ozelden bile dinlemek istemen cok tatli "
            "\x03\x07\u2764\x03\x0f "
            "\x0303kanala \x0306!yardim\x03\x0f \x0303yazarak komutlarin "
            "tamamini gorebilirsin \U0001F3B5 "
            "\x0306!cal sarkici adi - eser adi\x03\x0f "
            "\x02yazarsan sarkini hemen islerim \U0001F496"
        )
        self.irc.send_private_message(nick, self._ascii(yanit))
        self.greeted.emit("(PM)", nick, yanit)

    def _cmd_radyo(self, channel, nick, rest):
        """Radyo Kontrol komutlari. Sadece sahip ve yetkililer kullanir."""
        if not _radyo_yetkili_mi(nick):
            self.send(
                channel,
                "\x02\x0304{nick}\x03\x0f \x0301Bu alanda yetkili "
                "de\u011filsiniz.\x03\x0f \x0306\u0130yi e\u011flenceler "
                "dileriz.\x03\x0f".format(nick=nick))
            return True

        islem = self._kucuk(rest).strip()
        if islem in ("baglan", "baslat", "ac", "acil"):
            self.radyo_komut.emit(channel, nick, "baglan")
            return True
        if islem in ("bitir", "durdur", "kapat", "kapa"):
            self.radyo_komut.emit(channel, nick, "bitir")
            return True
        if islem in ("durum", "status", "hal"):
            self.radyo_komut.emit(channel, nick, "durum")
            return True

        self.send(
            channel,
            "\x02\x0306RADYO KONTROL KOMUTLARI\x03\x0f\n"
            "\x0303!radyo baslat\x03\x0f \u2192 Yayini acar ve ilk normal "
            "sarkiyi calar.\n"
            "\x0302!radyo durum\x03\x0f \u2192 Yayin durumunu ve calan "
            "eseri bildirir.\n"
            "\x0304!radyo bitir\x03\x0f \u2192 Yayini kapatir ve Oto "
            "Baglan'i kaldirir.")
        return True

    def _dm_gonder(self, channel, nick, mesaj, hedef_nick=None, onayli=False):
        """!djyaz / !mesaj: bot ayari soru limiti + icerik filtresi uygulanir."""
        mesaj = (mesaj or "").strip()
        if not mesaj:
            return False
        if not getattr(self, "mesaj_kutusu_acik", True):
            self.send(
                channel,
                "\x02\x0306%s\x03\x0f \x0301mesaj kutusu su an kapali, "
                "mesaj gonderemezsiniz\x03\x0f" % nick)
            return False
        cfg = self._ai_cfg()
        if cfg.get("filters") and check_content(mesaj):
            self.send(
                channel,
                "\x02\x0304%s\x03\x0f \x0301mesajiniz icerik filtresine "
                "takildi, DJ'e iletemem\x03\x0f" % nick)
            return False
        self._ensure_limiter(cfg)
        ok, wait = self._limiter.state(nick)
        if not ok:
            self.send(
                channel,
                "\x02\x0304%s\x03\x0f \x0306cok mesaj gonderdiniz, "
                "%d sn sonra tekrar deneyin\x03\x0f" % (nick, wait))
            return False
        self.dj_yaz_geldi.emit(hedef_nick or nick, mesaj, bool(onayli))
        return True

    def _handle_command(self, channel, nick, msg):
        low = msg.lower()
        first = low.split(None, 1)[0] if low else ""
        rest = msg[len(first):].strip() if first else ""

        if first == "!radyo":
            return self._cmd_radyo(channel, nick, rest)

        if first == "!armagan":
            return self._cmd_armagan(channel, nick, rest)

        if first in ("!cal", "cal", "çal"):
            if not self.broadcast_active:
                self.send(
                    channel,
                    "\x03\x02\x0306{yanit}\x03\x0f".format(
                        yanit=_yayin_kapali_yanit(nick)))
                return True
            if not self._istek_cd_izin(nick):
                self.send(
                    channel,
                    f"\x03\x02\x0306{nick}\x03\x0f \x0301az once istek "
                    f"yaptin; sarki arasinda nefes alalim, {int(_ISTEK_CD_SN)} "
                    f"sn sonra yeni bir istek alabilirsin"
                    f"\x03\x0f \U0001F60A")
                return True
            if self._istek_tekrari(nick, rest):
                return True
            if self._kuyruk_dolu():
                self.send(
                    channel,
                    f"\x03\x02\x0306{nick}\x03\x0f \x0301kuyruk dolu su "
                    f"an; once istedikleriniz calmali, birazdan tekrar "
                    f"yazabilirsin"
                    f"\x03\x0f \U0001F60A")
                return True
            banned = check_content(rest)
            if not banned:
                ban_spor = check_spor_icerik(rest)
                if ban_spor:
                    banned = ("spor", ban_spor)
            if banned:
                kategori, _ = banned
                self.send(
                    channel,
                    f"\x03\x02\x0306{nick}\x03\x0f \x0301bu eser "
                    f"kanalimiza uygun degil, calamiyorum uzgunum"
                    f"\x03\x0f \x0303farkli bir eser secersen seve seve "
                    f"calarim\x03\x0f")
                return True
            self.istek.emit(channel, nick, rest)
            return True

        if first == "!calan":
            self.komut.emit(channel, nick, msg)
            return True

        if first == "!sira":
            if not self._komut_cd_izin(nick, "sira"):
                self.send(
                    channel,
                    f"\x03\x02\x0306{nick}\x03\x0f \x0301sakin ol, {int(_CMD_CD_SN)} "
                    f"sn'de bir sorgulayabilirsin\x03\x0f \U0001F60A")
                return True
            self.komut.emit(channel, nick, msg)
            return True

        if first == "!del":
            if not self._komut_cd_izin(nick, "del"):
                self.send(
                    channel,
                    f"\x03\x02\x0306{nick}\x03\x0f \x0301o kadar hizli "
                    f"degil, {int(_CMD_CD_SN)} sn'de bir islem yapabilirsin"
                    f"\x03\x0f \U0001F60A")
                return True
            self.komut.emit(channel, nick, msg)
            return True

        if first == "!susdur" or first == "!sustur":
            return self._cmd_susdur(channel, nick, rest)

        if first == "!geveze":
            if not self._komut_cd_izin(nick, "geveze"):
                self.send(
                    channel,
                    "\x02\x0306{nick}\x03\x0f \x0303birazdan\x03\x0f "
                    "\x0306{sn}\x03\x0f \x0303sn sonra tekrar dene\x03\x0f "
                    "\U0001F60A").format(nick=nick,
                                         sn=int(_CMD_CD_SN))
                return True
            return self._cmd_geveze(channel, nick)

        if first == "!fikra":
            if not self._komut_cd_izin(nick, "fikra"):
                self.send(
                    channel,
                    f"\x03\x02\x0306{nick}\x03\x0f \x0301fikralar arasinda "
                    f"{int(_CMD_CD_SN)} sn dinlenelim, diger dinleyicilere de "
                    f"sira var\x03\x0f \U0001F60A")
                return True
            return self._cmd_fikra(channel, nick)

        if first == "!kutla":
            return self._cmd_kutla(channel, nick, rest)

        if first == "!siir":
            return self._cmd_siir(channel, nick)

        if first == "!hikaye":
            return self._cmd_hikaye(channel, nick)

        if first == "!dinle":
            return self._cmd_dinle(channel, nick, rest)

        if first == "!falci":
            return self._cmd_falci(channel, nick, rest)

        if first == "!djyaz":
            self._dm_gonder(channel, nick, (rest or "").strip())
            return True

        if first == "!mesaj":
            parcalar = (rest or "").split(None, 1)
            if len(parcalar) < 2:
                self.send(
                    channel,
                    "\x02\x0306Kullanim:\x03\x0f \x0303!mesaj Nick "
                    "mesaj metni\x03\x0f")
                return True
            hedef_nick = parcalar[0].strip()
            metin = parcalar[1].strip()
            self._dm_gonder(channel, nick, metin,
                            hedef_nick=hedef_nick, onayli=True)
            return True

        if first in ("!komut", "!komutlar", "!yardim", "!help"):
            _komutlar = [
                ("!cal sarkici - eser", "sarki istegi yapar"),
                ("!calan", "su an calan sarkiyi soyler"),
                ("!sira", "calma listesi sirasini gosterir"),
                ("!del", "oynatma listesinden eser siler"),
                ("!sustur Nick [dk]", "nick'i susturur; sure yazilmazsa "
                 "suresiz (ornek: !sustur Ayse 60)"),
                ("!sustur ac Nick", "susturmayi kaldirir"),
                ("!armagan Kime - Eser", "sarkiyi birine armagan eder"),
                ("!kutla Nick", "dogum gunu anonsu yapar"),
                ("!siir", "siir kosesi acar"),
                ("!hikaye", "hikaye kosesi acar"),
                ("!fikra", "fikra kosesi acar"),
                ("!geveze", "en cok konusanlari ozetler"),
                ("!dinle Isim", "dinleyiciyi anons eder ve tesekkur eder"),
                ("!falci Burc", "burc falina bakar"),
                ("!djyaz mesaj", "DJ'e mesaj gonderir, sira ile okunur"),
                ("!mesaj Nick mesaj", "Nick'e kanal onayli mesaj gonderir"),
                ("!soz ekle <metin>", "soz ekler (No ve Ekleyen otomatik)"),
                ("!sil No:66", "soz siler (sadece bot sahibi/ekleyen)"),
            ]
            self.send(
                nick,
                "\x02\x1d\x0306Tempocast DJ komut listesi\x03\x0f "
                "\x02\x1d\x0303(ozel liste)\x03\x0f")
            for _k, _a in _komutlar:
                try:
                    self.irc.send_private_message(nick, self._ascii("\x02\x0306{_k}\x03\x0f \x02\x0305\u25B8\x03\x0f \x02\x0303{_a}\x03\x0f".format(_k=_k, _a=_a)))
                except Exception:
                    try:
                        self.irc.send_notice(nick, self._ascii("\x02\x0306{_k}\x03\x0f \x02\x0305\u25B8\x03\x0f \x02\x0303{_a}\x03\x0f".format(_k=_k, _a=_a)))
                    except Exception:
                        pass
                _time.sleep(0.25)
            self.send(
                channel,
                f"\x03\x02\x0305{nick}\x03\x02\x03\x0f: komut listesi "
                f"\x0305\x02ozel mesajla gonderildi\x03\x0f "
                f"\x0305\u2728\x03\x0f")
            return True

        if first in ("!söz", "!soz"):
            if not self._eglence_aktif:
                return True
            if not self._kanal_izinli(channel):
                return True
            parcalar = rest.split(None, 1)
            alt = parcalar[0] if parcalar else ""
            if alt == "ekle":
                metin = rest[len("ekle"):].strip()
                if not metin:
                    self.send(
                        channel,
                        f"\x03\x02\x0306{nick}\x03\x0f: kullanim "
                        f"\x03\x02\x0303!söz ekle <metin>\x03\x0f "
                        f"ornek: !söz ekle hayat güzeldir\x03\x0f \U0001F60A")
                    return True
                ok, mesaj = soz_ekle(metin, nick)
                self.send(channel, mesaj)
                return True
            if alt == "sil":
                m = _re.search(r"No\s*:\s*(\d+)", rest, _re.I)
                if not m:
                    self.send(
                        channel,
                        f"\x03\x02\x0306{nick}\x03\x0f: kullanim "
                        f"\x03\x02\x0303!söz sil No:<no>\x03\x0f "
                        f"ornek: !söz sil No:66\x03\x0f \U0001F60A")
                    return True
                no = m.group(1)
                ok, mesaj = soz_sil(no, nick)
                self.send(channel, mesaj)
                return True
            kullanabilir, kalan = soz_kullanim_kontrol(nick)
            if not kullanabilir:
                self.send(
                    channel,
                    f"\x03\x02\x0306{nick}\x03\x0f \x0301az once soz "
                    f"istirdin; {kalan} sn sonra tekrar dene\x03\x0f "
                    f"\U0001F60A")
                return True
            soz_kullanim_kaydet(nick)
            self.send(channel, soz_rastgele(nick))
            return True

        if first in ("!sil", "!silsöz"):
            if not self._eglence_aktif:
                return True
            if not self._kanal_izinli(channel):
                return True
            m = _re.search(r"No\s*:\s*(\d+)", rest, _re.I)
            if not m:
                self.send(
                    channel,
                    f"\x03\x02\x0306{nick}\x03\x0f: kullanim "
                    f"\x03\x02\x0303!sil No:<no>\x03\x0f "
                    f"ornek: !sil No:66\x03\x0f \U0001F60A")
                return True
            no = m.group(1)
            ok, mesaj = soz_sil(no, nick)
            self.send(channel, mesaj)
            return True

        return False

    def _cmd_armagan(self, channel, nick, rest):
        parcalar = (rest or "").split(None, 1)
        if len(parcalar) < 2:
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f: kullanim "
                f"\x03\x02\x0303!armagan Kime Sarkici - Eser\x03\x0f "
                f"ornegin: \x03\x0305!armagan ayse muslum gurses biz "
                f"babadan boyle gorduk\x03\x0f \U0001F60A")
            return True
        kime, sarki = parcalar[0].strip(), parcalar[1].strip()
        if not kime or not sarki:
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f: kullanim "
                f"\x03\x02\x0303!armagan Kime Sarkici - Eser\x03\x0f "
                f"ornegin: \x03\x0305!armagan ayse muslum gurses biz "
                f"babadan boyle gorduk\x03\x0f \U0001F60A")
            return True
        kime_low = self._kucuk(kime)
        bot_adi = set(self._bot_words())
        bot_adi.update({"sana", "size", "bana", "kendime", "kendimize",
                        "kendinize", "bize", "kendi"})
        if not kime_low or kime_low in bot_adi:
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f: armagan alicisi "
                f"\x0301'{kime}'\x03\x0f kabul edilemez efendim. "
                f"\x03\x02\x0303!armagan Kime Sarkici - Eser\x03\x0f "
                f"ile armagan; kendine veya bota armagan olmaz "
                f"\U0001F60A")
            return True
        if not self.broadcast_active:
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f \x0306yayin kapali su an, "
                f"armagan kabul edemiyorum uzgunum\x03\x0f \U0001F641")
            return True
        if not self._istek_cd_izin(nick, armagan=True):
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f \x0301az once bir armagan "
                f"yaptin; {int(_ISTEK_CD_SN)} sn sonra bir yeniden "
                f"yazabilirsin\x03\x0f \U0001F60A")
            return True
        if self._kuyruk_dolu():
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f \x0301kuyruk dolu su an; "
                f"birazdan armagan kabul edebilirim\x03\x0f \U0001F60A")
            return True
        banned = check_content(sarki)
        if not banned:
            ban_spor = check_spor_icerik(sarki)
            if ban_spor:
                banned = ("spor", ban_spor)
        if banned:
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f \x0301bu eser kanalimiza "
                f"uygun degil, armagan edemiyorum uzgunum\x03\x0f "
                f"\x0303farkli bir eser secersen seve seve calarim"
                f"\x03\x0f")
            return True
        self.armagan.emit(channel, nick, nick, kime, sarki)
        return True

    def _cmd_susdur(self, channel, nick, rest):
        if not self._is_owner(nick):
            o = (self._ai_cfg()["owner"] or "").strip()
            if not o:
                sebep = ("sahip nick henuz ayarlanmadi; once Ayarlar > "
                         "Yapay Zeka > Sahip Nick alanina kendi nick'ini "
                         "yazip KAYDET")
            else:
                sebep = "susturma islemleri sadece kanal sahibine ozel"
            self.send(channel,
                      "\x02\x0306{nick}\x03\x0f \x0304{sebep}\x03\x0f"
                      .format(nick=nick, sebep=sebep))
            return True
        parcalar = (rest or "").split()
        if not parcalar:
            self.send(channel,
                      "\x02\x0306{nick}\x03\x0f: kullanim "
                      "\x02\x0303!sustur Nick [dk]\x03\x0f "
                      "\x0306(sure yazilmazsa suresiz) · "
                      "\x02\x0303!sustur ac Nick\x03\x0f\x0306 - acar"
                      "\x03\x0f".format(nick=nick))
            return True
        kaldir = parcalar[0].lower() in ("ac", "kaldir", "serbest")
        if kaldir:
            hedef = (parcalar[1] if len(parcalar) > 1 else "").strip()
            if not hedef:
                self.send(channel,
                          "\x0306acilacak nick'i de yaz (ornek: "
                          "!sustur ac Ayse)\x03\x0f")
                return True
        else:
            hedef = parcalar[0].strip()
        sure_dk = None
        if not kaldir and len(parcalar) > 1:
            bulgu = _re.findall(r"\d+", parcalar[1])
            if bulgu:
                sure_dk = max(1, min(int(bulgu[0]), _SUSDUR_MAX_DK))
        yol = self._sustur_yolu()
        try:
            satirlar = []
            if os.path.exists(yol):
                with open(yol, "r", encoding="utf-8") as f:
                    satirlar = [s for s in f.read().splitlines()
                                if s.strip()]
            key = hedef.casefold()

            def ad_of(s):
                return self._sustur_ad(s)[0].casefold()

            kalan = [s for s in satirlar if ad_of(s) != key]
            if kaldir:
                if len(kalan) == len(satirlar):
                    self.send(channel,
                              "\x0306{h} zaten susturulmamis\x03\x0f"
                              .format(h=hedef))
                    return True
                with open(yol, "w", encoding="utf-8") as f:
                    if kalan:
                        f.write("\n".join(kalan) + "\n")
                self._sustur_mtime = None
                self.send(channel,
                          "\x02\x0306{h}\x03\x0f \x0303kullanicisi serbest "
                          "birakildi\x03\x0f \x0306artik istedigi gibi "
                          "konusabilir\x03\x0f".format(h=hedef))
                return True
            if sure_dk is None:
                kayit = hedef
                sure_metin = "suresiz"
            else:
                kayit = "%s|%d" % (hedef,
                                   int(_time.time() + sure_dk * 60))
                sure_metin = "%d dk" % sure_dk
            kalan.append(kayit)
            with open(yol, "w", encoding="utf-8") as f:
                f.write("\n".join(kalan) + "\n")
            self._sustur_mtime = None
            self.send(channel,
                      "\x02\x0306{h}\x03\x0f \x0304kullanicisi "
                      "{sure} susturuldu\x03\x0f \x0306artik seninle "
                      "konusmicam, puan da eklemem\x03\x0f\n"
                      "\x0306acmak icin: \x02\x0303!sustur ac {h}"
                      "\x03\x0f".format(h=hedef, sure=sure_metin))
        except Exception:
            self.send(channel,
                      "\x0304susturma yapilamadi, tekrar dene\x03\x0f")
        return True

    def _cmd_geveze(self, channel, nick):
        global _MESSAGE_COUNTS
        adaylar = [(_DISPLAY_NAMES.get(isim, isim), sayi)
                   for isim, sayi in _MESSAGE_COUNTS.items()
                   if sayi >= _GEVEZE_ESIK and not self._susdurulu(isim)]
        if not adaylar:
            self.send(channel,
                      "\x03\x02\x0306{nick}\x03\x0f: \x0306Henuz "
                      "{esik} mesaji gecen kimse yok, listeye girmek icin "
                      "biraz daha konusun!\x03\x0f".format(
                          nick=nick, esik=_GEVEZE_ESIK))
            return True
        sirali = sorted(adaylar, key=lambda x: x[1],
                        reverse=True)[:20]
        Y = "\x0303\x02"
        M = "\x0306\x02"
        K = "\x0304\x02"
        B = "\x03\x0f"
        til = "=" * 28
        tablo = (Y + til + B + "\n"
                 + Y + "  KANALIN GEVEZELERI  " + B + "\n"
                 + Y + til + B + "\n")
        unvanlar = {0: K + "* PATRON" + B}
        for i, (isim, sayi) in enumerate(sirali):
            unvan = unvanlar.get(i, K + "* {0}.".format(i + 1) + B)
            tablo += ("  " + unvan + "  "
                      + M + isim + B + "  "
                      + Y + "Puan: " + str(sayi) + B + "\n")
        self.send(channel, tablo.rstrip("\n"))
        ozet = _geveze_ozet(3)
        self._dj_voice(_DJ_GEVEZE_SESI(ozet), "DJ Program - Geveze",
                       istek_korumali=True, temiz_parentez=False)
        if sirali:
            threading.Thread(target=self._geveze_armagan_worker,
                             args=(channel, sirali[0]), daemon=True).start()
        return True

    def _geveze_armagan_worker(self, channel, lider):
        try:
            if not (self.enabled and self.broadcast_active
                    and self._engine is not None):
                return
            kime, puan = lider
            eng = self._engine
            cur_key = ""
            if eng.current and eng.current[0]:
                cur_key = eng._istek_key(eng.current[0])
            adaylar = []
            with eng._lock:
                for i, (p, t) in enumerate(eng.queue):
                    key = eng._istek_key(p)
                    if key == cur_key or key in eng.istek_paths:
                        continue
                    adaylar.append((i, p, t))
            if not adaylar:
                return
            _idx, path, title = _random.choice(adaylar)
            bulunan = None
            with eng._lock:
                for i, (p, t) in enumerate(eng.queue):
                    if p == path:
                        bulunan = i
                        break
            if bulunan is None:
                return
            eng.remove_song(bulunan)
            eng.add_song(path, index=0)
            eser = _sarki_temiz_adi(title)
            cfg = self._ai_cfg()
            voice_cfg = (load_config() or {}).get("dj", {}) or {}
            frames = None
            if voice_cfg.get("voice_anons_enabled", False):
                try:
                    from core.tts import generate_voice_anons
                    ses = _GEVEZE_ARMAGAN_SES(kime, puan, eser)
                    frames = generate_voice_anons(
                        ses, voice=voice_cfg.get("voice_anons_voice", "emel"),
                        api_key=cfg.get("api_key"))
                except Exception:
                    frames = None
            self.geveze_armagan.emit(path, kime, str(puan), eser, frames)
        except Exception:
            pass

    @staticmethod
    def _yerel_fikra():
        fikralar = [
            "Adamın biri bilgisayarına 'Windows' kurmuş. Bilgisayar "
            "sormuş: 'Hayatında en çok neyi seversin?' Adam: 'Linux'u!'",
            "Programcı neden gozluk takar? Cunku C# goremez!",
            "Bir bug oldugunu soyledim, musteri 'öldür onu' dedi. "
            "Ben de 'zaten uygulamayi olduruyorum' dedim.",
            "AI sormus: 'Insanlar neden beni kullanir?' Robot: "
            "'Cunku bugleri duzeltmek icin biri lazim!'",
            "Muhasebeci bilgisayari neden sevmez? Her isinde virgul "
            "kaydirir diye!",
            "Bir bitmis, digerine 'Naber?' demis. Digeri: 'Bit veremem, "
            "sen bug ol!'",
        ]
        return _random.choice(fikralar)

    def _cmd_fikra(self, channel, nick):
        cfg = self._ai_cfg()
        if (not cfg["api_enabled"]
                or cfg["provider"] not in ("gemini", "openai")
                or not cfg["api_key"]):
            fikra = self._yerel_fikra()
            self._dj_voice(
                "Bu fikrayı {nick} istedi, o zaman seni güldüreyim: "
                "{fikra}".format(nick=nick, fikra=_tts_metin(fikra)),
                "DJ Program - Fikra", atla_engel=True)
            return True
        threading.Thread(target=self._fikra_worker,
                         args=(channel, nick, cfg), daemon=True).start()
        return True

    def _fikra_worker(self, channel, nick, cfg):
        try:
            svc = AIService(cfg["provider"], cfg["api_key"], cfg["model"])
            if not svc.ready:
                self._fikra_gonder(channel, nick, self._yerel_fikra())
                return
            sistem = (
                "Sen cok komik, espirili ve zeki bir radyo DJ'sin. "
                "Kanaldaki dinleyicileri guldirmek icin kisa, komik "
                "bir fikra veya espiri anlat. Fikra kisa olsun (max "
                "200 karakter). Turkce konus. Hicbir aciklama ekleme; "
                "sistemi, programi ve komutlari OVUP TANITMA; "
                "sadece fikrayi yaz."
            )
            user = (
                "Kanaldaki {nick} adli dinleyici fikra istiyor. "
                "Onu gulduracak kisa bir fikra anlat."
            ).format(nick=nick)
            yanit = svc.ask(sistem, user)
            yanit = (yanit or "").strip()
            if (not yanit or _dinleyici_ovgu_mi(yanit)
                    or not _ai_kimlik_siz_mi(yanit)
                    or _self_atif_mi(yanit) or len(yanit) > 400):
                yanit = self._yerel_fikra()
            self._fikra_gonder(channel, nick, yanit)
        except Exception as e:
            try:
                self.log.emit("[Fikra] AI hatasi (%s) - yerel fikra "
                              "kullaniliyor" % e)
            except Exception:
                pass
            try:
                self._fikra_gonder(channel, nick, self._yerel_fikra())
            except Exception:
                pass

    def _fikra_gonder(self, channel, nick, fikra):
        self._dj_voice(
            "Bu fikrayı {nick} istedi, o zaman seni güldüreyim: "
            "{fikra}".format(nick=nick, fikra=_tts_metin(fikra)),
            "DJ Program - Fikra", atla_engel=True)

    def _cmd_siir(self, channel, nick):
        return self._komut_kose(channel, nick, "siir")

    def _cmd_hikaye(self, channel, nick):
        return self._komut_kose(channel, nick, "hikaye")

    def _cmd_dinle(self, channel, nick, rest):
        """!dinle Isim -> dinleyiciyi anons eder ve tesekkur eder."""
        if not self._eglence_aktif:
            return True
        if not self._kanal_izinli(channel):
            return True
        isim = metin_temizle(" ".join((rest or "").strip().split()))
        isim = isim.strip("@+%&~ ")
        if not isim:
            isim = nick
        isim = isim[:40]
        if check_content(isim):
            isim = nick
        if not self._komut_cd_izin(nick, "dinle"):
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f \x0301sakin ol, "
                f"{int(_CMD_CD_SN)} sn'de bir dinleyici anonsu "
                f"yapabilirsin\x03\x0f \U0001F60A")
            return True
        if not self.broadcast_active:
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f \x0301yayin kapali; "
                f"acilinca seni de anons ederim\x03\x0f \U0001F641")
            return True
        self.send(
            channel,
            f"\x03\x02\x0306{isim}\x03\x0f \x0303bizi dinliyor; "
            f"gönülden teşekkürler, iyi ki varsın!\x03\x0f "
            f"\x0306\u2764\x03\x0f")
        self._dj_voice(_DINLEYICI_TESEKKUR_SES(isim),
                       "DJ Program - Dinleyici", istek_korumali=False,
                       atla_engel=True)
        return True

    @staticmethod
    def _kose_hazirlaniyor_mesaji(kime, tur):
        pos = "siir" if tur == "siir" else "hikaye"
        pos += "n" if pos[-1] in "aeıioöuü" else "in"
        return ("\x02\x0306{kime}, \x0303{pos} hazirlaniyor; "
                "\x0305birazdan senin icin okuyorum \x0306\u266A\x0f "
                "\U0001F3B5").format(kime=kime, pos=pos)

    @staticmethod
    def _kose_hazir_mesaji(kime, tur):
        pos = "siir" if tur == "siir" else "hikaye"
        pos += "n" if pos[-1] in "aeıioöuü" else "in"
        return ("\x02\x0306{kime}, \x0303{pos} hazir; "
                "\x0305simdi okuyorum \x0306\u266A\x0f "
                "\U0001F3B5").format(kime=kime, pos=pos)

    def _komut_kose(self, channel, nick, tur):
        cfg = self._ai_cfg()
        kime = nick
        if not (cfg["api_enabled"]
                and cfg["provider"] in ("gemini", "openai")
                and cfg["api_key"] and cfg["model"]):
            if tur == "siir":
                metin = _SIIR_ANONS
                ad = "SIIR"
            else:
                metin = _HIKAYE_ANONS
                ad = "HIKAYE"
            self.send(channel, self._kose_hazirlaniyor_mesaji(kime, tur))
            self._dj_voice(
                "{k1} bu {ad_okunus}'yi istedi; iste {k1} icin geliyor: "
                "{metin}".format(k1=kime, ad_okunus=ad.lower(),
                                 metin=_tts_metin(metin)),
                "DJ Program - {ad}".format(ad=ad.title()),
                istek_korumali=True, atla_engel=True)
            return True
        self.send(channel, self._kose_hazirlaniyor_mesaji(kime, tur))
        threading.Thread(
            target=self._komut_kose_worker,
            args=(channel, kime, tur, cfg), daemon=True).start()
        return True

    def _komut_kose_worker(self, channel, kime, tur, cfg):
        try:
            svc = AIService(cfg["provider"], cfg["api_key"], cfg["model"])
            if not svc.ready:
                self.send(channel,
                          f"\x03\x02\x0306{kime}\x03\x0f \x0306"
                          f"{tur.upper()} uretilemedi, tekrar deneyin "
                          f"\U0001F614\x03\x0f")
                return
            if tur == "siir":
                sistem = (
                    "Sen DJ {bot}; dinleyiciler icin SESLI okumak uzere "
                    "ORİJİNAL bir siir yaz. MUTLAKA 4 KITA, her kita "
                    "4 DIZE olsun (16 dize). Tema ask, hasret, muzik "
                    "veya gece olsun; kafiye ve ruha dikkat et, duygulu "
                    "ve icten yaz. SADECE siir metni: baslik, sayi, "
                    "parantez, aciklama EKLEME; kitalar arasina bos "
                    "satir birak. Dinleyici yaniti, ovgu, alkis, "
                    "tesekkur veya icerik yorumu YAZMA."
                ).format(bot=cfg["botname"] or "Tom")
                user = ("Kanaldaki {k} adli dinleyicinin istedigi "
                        "4 kitalik siirini yaz.".format(k=kime))
                ad = "SIIR"
            else:
                sistem = (
                    "Sen DJ {bot}; yayinda dinleyicilere kisa ve icten "
                    "bir hikaye anlatacaksin. SADECE hikayenin metnini "
                    "yaz, 10-14 cumle. Hikaye TAM olmali ve su yapiyi "
                    "izlemeli: (1) giris: sahneyi ve kisiyi tanit, "
                    "(2) gelisme: olayi ve duyguyu isle, (3) sonuc: "
                    "hikayeyi baglayan net bir kapanis cumlesi yaz. "
                    "Yarim cumle, yarim hikaye veya 'devam edecek' "
                    "ifadesi BIRAKMA. Bir muzisyen, saz ustasi veya "
                    "turku dinleyen biri hakkinda olsun; sicak, duygulu "
                    "ve akicil bir dille anlat; dovusu olmayan bir "
                    "olay. SADECE hikaye metni; dinleyici yaniti, ovgu, "
                    "alkis, tesekkur veya icerik yorumu YAZMA."
                ).format(bot=cfg["botname"] or "Tom")
                user = ("Kanaldaki {k} adli dinleyicinin istedigi "
                        "hikayenin metnini yaz.".format(k=kime))
                ad = "HIKAYE"
            if tur == "siir":
                yanit = _siir_uret(svc, sistem, user)
                if not yanit:
                    yanit = _SIIR_ANONS
            else:
                yanit = svc.ask(sistem, user)
                yanit = _meta_yorum_sil(
                    _anons_temizle(str(yanit or "").strip()))
                if (not yanit or _dinleyici_ovgu_mi(yanit)
                        or not _ai_kimlik_siz_mi(yanit)
                        or _self_atif_mi(yanit)
                        or len(yanit) < 200 or len(yanit) > 2200):
                    yanit = _HIKAYE_ANONS
            self.send(channel, self._kose_hazir_mesaji(kime, tur))
            self._panel_anons(
                ad, kime,
                "Bu {ad} {kime} istedi:\n{yanit}".format(
                    ad=ad.lower(), kime=kime, yanit=yanit[:1400]),
                ses_metin="{k1} bu {ad_okunus}'yi istedi; işte {k1} için geliyor: "
                          "{metin}".format(k1=kime, ad_okunus=ad.lower(),
                                           metin=_tts_metin(yanit)),
                baslik="DJ Program - {ad}".format(ad=ad.title()),
                istek_korumali=True)
        except Exception:
            try:
                sablon = _SIIR_ANONS if tur == "siir" else _HIKAYE_ANONS
                giris = _kose_girisi(tur)
                metin = _anons_temizle(
                    "{g} {s}".format(g=giris, s=sablon).strip())
                ad = "SIIR" if tur == "siir" else "HIKAYE"
                self._dj_voice(
                    "{k1} bu {ok}'yi istedi; işte {k1} için geliyor: "
                    "{metin}".format(k1=kime, ok=ad.lower(),
                                     metin=_tts_metin(metin)),
                    "DJ Program - {ad}".format(ad=ad.title()),
                    istek_korumali=True, atla_engel=True)
            except Exception:
                pass

    def _cmd_kutla(self, channel, nick, rest):
        kime = (rest or "").strip()
        if not kime:
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f: kullanim "
                f"\x03\x02\x0303!kutla Nick\x03\x0f ornegin: "
                f"\x03\x07!kutla Ayse\x03\x0f \U0001F973")
            return True
        cfg = self._ai_cfg()
        if (cfg["api_enabled"] and cfg["provider"] in ("gemini", "openai")
                and cfg["api_key"] and cfg["model"]):
            threading.Thread(target=self._kutla_worker,
                             args=(channel, nick, kime, cfg),
                             daemon=True).start()
        else:
            self._kutla_hazir(channel, nick, kime)
        return True

    def _kutla_hazir(self, channel, nick, kime):
        mesaj = _random.choice(_DOGUM_GUNU_MESAJ).format(kime=kime, est=nick)
        mesaj_ascii = _meta_yorum_sil(_anons_temizle(mesaj))
        self._panel_anons("DOGUM GUNU", nick, mesaj_ascii, mesaj_ascii,
                          baslik="DJ Program - Dogum Gunu",
                          istek_korumali=True)

    def _kutla_worker(self, channel, nick, kime, cfg):
        try:
            svc = AIService(cfg["provider"], cfg["api_key"], cfg["model"])
            if not svc.ready:
                self._kutla_hazir(channel, nick, kime)
                return
            sistem = (
                "Sen canli radyo DJ'si {bot}sin ve MIKROFONDAKI SUNUCUSUN; "
                "dinleyici degilsin. {est} adli dinleyici, {kime} adli "
                "dinleyicinin dogum gununu kanaldan seninle kutluyor. "
                "Bu ikili icin SEMPATIK, EG'LENCELI ve UZUN bir dogum "
                "gunu anonsu yaz: en az 6-7 CUMLE, 350-600 karakter. "
                "Hem {est}'in kutlama jestini hem {kime}'nin yeni "
                "yasini an; {kime}'ye ismiyle hitap et, mum ufleyip "
                "dilek dilemesini mohikanlar, iyi ki dogdugunu, saglik "
                "ve kahkaha dolu yillar dileyerek kapat. ISTEĞEN KİŞİ "
                "ALKIŞLANSIN: {est}'in bu guzel duyarliligi icin ona "
                "da ovgu yaz. SADECE anons metni; baslik ve aciklama "
                "EKLEME; yapay zeka oldugundan BAHSETME, sen canli "
                "DJ'sin; 'istedim', 'dinledim' gibi dinleyici "
                "ifadeleri YASAK."
            ).format(bot=cfg["botname"] or "Tom", est=nick, kime=kime)
            user = ("{est} adli dinleyici, {kime} adli dinleyicinin "
                    "dogum gunu kutlamasini istedi. Canli, uzun, "
                    "eglenceli dogum gunu anonsunu yaz.").format(
                        est=nick, kime=kime)
            yanit = svc.ask(sistem, user)
            yanit = _meta_yorum_sil(_anons_temizle(str(yanit or "").strip()))
            if (not yanit or len(yanit) < 30 or len(yanit) > 800
                    or check_content(yanit) or _dinleyici_ovgu_mi(yanit)
                    or not _ai_kimlik_siz_mi(yanit)
                    or _self_atif_mi(yanit)):
                yanit = _random.choice(_DOGUM_GUNU_MESAJ).format(
                    kime=kime, est=nick)
            self._panel_anons("DOGUM GUNU", nick, _anons_temizle(yanit),
                              _tts_metin(yanit),
                              baslik="DJ Program - Dogum Gunu",
                              istek_korumali=True)
        except Exception:
            self._kutla_hazir(channel, nick, kime)

    def _cmd_falci(self, channel, nick, rest):
        if not self._komut_cd_izin(nick, "falci"):
            return True
        burc = self._kucuk((rest or "").strip())
        if burc not in _BURC_BILGI:
            self.send(
                channel,
                f"\x03\x02\x0306{nick}\x03\x0f: fal bakmak icin bir burc "
                f"yaz \x03\x0303!falci Koc|Boga|Ikizler|Yengec|Aslan|Basak"
                f"|Terazi|Akrep|Yay|Oglak|Kova|Balik\x03\x0f \U0001F52E")
            return True
        burc_ad = _BURC_ES[burc]
        self.send(channel,
                  f"\x03\x02\x0306{nick}\x03\x0f: \x0305falina bakiyorum, "
                  f"az bekle... sarki sonunda yayinda okunacak \U0001F9EF\x03\x0f")
        threading.Thread(target=self._falci_worker,
                         args=(channel, nick, burc, burc_ad, self._ai_cfg()),
                         daemon=True).start()
        return True

    def _falci_worker(self, channel, nick, burc, burc_ad, cfg):
        element, tarih, ozellik = _BURC_BILGI[burc]
        espri = _random.choice(_FALCI_ESPRI)
        icerik = ""
        try:
            icerik = web_ozetler(
                "{b} burcu gunluk burc yorumu {g}"
                .format(b=burc_ad, g=_time.strftime("%d %B")), limit=2)
        except Exception:
            icerik = ""
        if not icerik or len(icerik) < 25:
            try:
                icerik = web_search(
                    "{b} burcu gunluk burc yorumu".format(b=burc_ad), limit=5)
            except Exception:
                icerik = ""
        icerik = _anons_temizle(icerik)
        if not icerik or len(icerik) < 25:
            icerik = (
                "{b} burcu {t} araligi; {el} elementi ile {oz} olarak "
                "bilinir.").format(b=burc_ad, t=tarih, el=element, oz=ozellik)
        icerik = icerik[:750]
        metin = ("{n}, falin bakildi: {b} burcunun icin astroloji "
                 "arastirmasini tamamladim; iste sana ozel "
                 "ozellikler! {i} {e}").format(n=nick, b=burc_ad,
                                               i=icerik, e=espri)
        self._panel_anons("FAL", nick, metin, metin,
                          baslik="DJ Program - Fal", istek_korumali=False)

    def _panel_anons(self, etiket, nick, metin, ses_metin=None,
                     ses=True, baslik=None, **ses_kw):
        if not etiket or not metin:
            return
        with self._panel_sesli_lock:
            self._panel_sesli.append((etiket, metin, _time.time()))
            if len(self._panel_sesli) > 80:
                del self._panel_sesli[:-80]
        try:
            self.anons_goster.emit(etiket, nick, metin)
        except Exception:
            pass
        if ses:
            try:
                self._dj_voice(_tts_metin(ses_metin or metin),
                               baslik or ("DJ Program - " + str(etiket)),
                               atla_engel=True, **ses_kw)
            except Exception as e:
                try:
                    self.log.emit("[TOM] Panel anons ses hatasi: %r" % (e,))
                except Exception:
                    pass

    def panel_anons_seslendir(self, etiket, nick, metin):
        if not etiket or not metin or etiket == "ANONS UYARI":
            return
        simdi = _time.time()
        with self._panel_sesli_lock:
            kayitlar = list(self._panel_sesli)
        for e, m, t in reversed(kayitlar):
            if simdi - t > 20:
                break
            if e == etiket and m == metin:
                return
        _anons_debug("Panel anonsu seslendiriliyor | %s | %s"
                     % (etiket, str(metin)[:90]))
        self._panel_anons(etiket, nick, metin,
                          baslik="DJ Program - " + str(etiket))

    def _istek_anonsu(self, nick, metin):
        self._panel_anons("ISTEK", nick, metin,
                          baslik="DJ Program - Istek Kosesi")

    def anons_sarki(self, nick, title):
        if not self.enabled or not self.broadcast_active:
            return
        t = _sarki_temiz_adi(title)
        if not t:
            return
        self.send(self.irc.channel,
                  f"\x03\x02\x0305Istek kosesinden \x03\x04\x02{nick}"
                  f"\x03\x02\x03\x05 adli dinleyicimize selam! \x03\x0f"
                  f"\x03\x02Biraz once bizimle paylastigi eser simdi "
                  f"yayinda: \x03\x06\x02{_sarki_temiz_adi(t)}\x03\x0f "
                  f"\x03\x07\U0001F3B5\x03\x0f \x03\x02Onun zevkli secimi icin "
                  f"kendisine tesekkur ederiz \x03\x07\u2764\x03\x0f")
        cfg = self._ai_cfg()
        if not (cfg["api_enabled"]
                and cfg["provider"] in ("gemini", "openai")
                and cfg["api_key"] and cfg["model"]):
            self._istek_anonsu(
                nick, _anons_temizle(_ISTEK_ANONS_TPL(nick, t)))
            return
        threading.Thread(target=self._anons_worker,
                         args=(nick, t, cfg), daemon=True).start()

    def _anons_worker(self, nick, title, cfg):
        try:
            svc = AIService(cfg["provider"], cfg["api_key"], cfg["model"])
            if not svc.ready:
                self._istek_anonsu(
                    nick, _anons_temizle(_ISTEK_ANONS_TPL(nick, title)))
                return
            bot = cfg["botname"] or "Tom"
            sistem = (
                "Sen {bot}, tempocast.net radyosunun canli DJ'si ve "
                "mikrofonu elinde tutan SUNUCUSUN; dinleyici degilsin. "
                "{nick} adli dinleyici '{title}' sarkisini istedi ve "
                "sarki simdi caliyor."
                "\nBunu ZARIF ve KISA bir anonsla duyur (1-2 cumle, "
                "150-300 karakter). UZUN anons istegi böler ve "
                "dinleyiciyi yorar; anons kisa kalsin."
                "\nAnonsun icinde SADECE sunlar olacak:"
                "\n- {nick} adina seslen, sevgiyle."
                "\n- '{title}' sarkisinin adini mutlaka soyle."
                "\n- Kisa bir iyi dilek ile bitir."
                "\nAnonsun disinda HICBIR SEY YAZMA: anonsu "
                "yaptigini/kurallari/aciklamayi, 'istemek kolay', "
                "'kanala yaz', 'komut', 'anladim', 'tesekkur ederim' "
                "gibi cumleleri yazma; dinleyici gibi konusma."
                "\nYASAK ICERIK: tempocast.net reklamini, web sitesini, "
                "ziyaret/satin alima davetini, program tanitimini ve "
                "siir/hikaye/fikra kosesi gibi BASKA kose duyurusunu "
                "anonsa KESINLIKLE KARISTIRMA; anons YALNIZCA "
                "{nick} ve {title} hakkinda olsun."
            ).format(bot=bot, nick=nick, title=title)
            user = ("Istegi duyuran kisa ve sicak DJ anonsunu "
                    "yaz.").format(nick=nick, title=title)
            yanit = svc.ask(sistem, user)
            yanit = (yanit or "").strip()
            nk = (nick or "").strip().casefold()
            yk = (title or "").strip().casefold()[:18]
            uh = yanit.casefold()
            if (not yanit or check_content(yanit)
                    or len(yanit) > 400
                    or _meta_yanit_mi(yanit) or not nk
                    or (nk and nk not in uh)
                    or (yk and yk not in uh)
                    or not _ai_kimlik_siz_mi(yanit)
                    or _self_atif_mi(yanit)
                    or _istek_anons_iptal_mi(yanit)):
                self._istek_anonsu(
                    nick, _anons_temizle(_ISTEK_ANONS_TPL(nick, title)))
                return
            yanit = _anons_temizle(yanit)
            if not yanit:
                self._istek_anonsu(
                    nick, _anons_temizle(_ISTEK_ANONS_TPL(nick, title)))
                return
            if len(yanit) > 400:
                yanit = yanit[:400].rsplit(" ", 1)[0] + ".."
            _anons_debug("Istek anonsu | %s | %s" % (nick, yanit[:100]))
            self._istek_anonsu(nick, yanit)
        except Exception as e:
            _anons_debug("Istek anonsu hatasi | %s | %r" % (nick, e))
            try:
                self._istek_anonsu(
                    nick, _anons_temizle(_ISTEK_ANONS_TPL(nick, title)))
            except Exception:
                pass

    def set_engine(self, engine):
        self._engine = engine

    def armagan_anons(self, kimden, kime, title):
        if not self.enabled or not self.broadcast_active:
            return
        kime = (kime or "").strip()
        if not kime or self._kucuk(kime) in set(self._bot_words()):
            return
        t = (title or "").strip()
        if not t:
            return
        self.send(
            self.irc.channel,
            f"\x03\x02\x0306{kimden}\x03\x0f, \x03\x02\x0306{kime}'\x03\x0fye "
            f"\x03\x05{_sarki_temiz_adi(t)}\x03\x0f şarkıyı armağan ediyor. "
            f"Keyifli dinlemeler, gönlünüze çalınsın! \U0001F3B5")

    def voice_anons_armagan(self, kimden, kime, title, path=None):
        if not self.enabled or not self._engine or not self.broadcast_active:
            return
        t = (title or "").strip()
        if not t:
            return
        kimden = (kimden or "").strip()
        kime = (kime or "").strip()
        if not kime or self._kucuk(kime) in set(self._bot_words()):
            return
        cfg = self._ai_cfg()
        voice_cfg = (load_config() or {}).get("dj", {}) or {}
        if not voice_cfg.get("voice_anons_enabled", False):
            return
        voice = voice_cfg.get("voice_anons_voice", "emel")
        metin = _sarki_temiz_adi(t)
        ses = (f"{kimden}, {kime}'ye {metin} şarkıyı armağan ediyor. "
               f"Keyifli dinlemeler, gönlünüze çalınsın!")
        threading.Thread(
            target=self._voice_anons_armagan_worker,
            args=(ses, cfg, voice, path), daemon=True).start()

    def _voice_anons_armagan_worker(self, ses, cfg, voice, path):
        try:
            from core.tts import generate_voice_anons
            frames = generate_voice_anons(ses, voice=voice,
                                          api_key=cfg.get("api_key"))
            if frames and self._engine:
                if path:
                    self._engine.register_istek_anons(path, frames)
                else:
                    self._engine.play_voice_anons(frames, "Armağan Anons")
        except Exception:
            pass

    def voice_anons_armagan_sync(self, kimden, kime, title, path):
        if not self.enabled or not self._engine or not self.broadcast_active:
            return False
        if not path or not kime:
            return False
        cfg = self._ai_cfg()
        voice_cfg = (load_config() or {}).get("dj", {}) or {}
        if not voice_cfg.get("voice_anons_enabled", False):
            return False
        ses = ("{kimden}, {kime}'ye {metin} şarkıyı armağan ediyor. "
               "Keyifli dinlemeler, gönlünüze çalınsın!").format(
                   kimden=kimden, kime=kime,
                   metin=_sarki_temiz_adi(title))
        try:
            from core.tts import generate_voice_anons
            frames = generate_voice_anons(
                ses, voice=voice_cfg.get("voice_anons_voice", "emel"),
                api_key=cfg.get("api_key"))
        except Exception:
            frames = None
        if frames:
            self._engine.register_istek_anons(path, frames)
            _anons_debug("Istek oncesi anons hazir | %s | %s | %d frame"
                         % (kimden, kime, len(frames)))
            return True
        _anons_debug("Istek oncesi anons uretilemedi | %s | %s" % (kimden, kime))
        return False

    def voice_anons(self, nick, title, path=None):
        if not self.enabled or not self._engine or not self.broadcast_active:
            return
        t = _sarki_temiz_adi(title)
        if not t:
            return
        cfg = self._ai_cfg()
        voice_cfg = (load_config() or {}).get("dj", {}) or {}
        if not voice_cfg.get("voice_anons_enabled", False):
            return
        threading.Thread(target=self._voice_anons_worker,
                         args=(nick, t, cfg, voice_cfg.get("voice_anons_voice", "emel"), path),
                         daemon=True).start()

    def voice_anons_sync(self, nick, title, path):
        if not self.enabled or not self._engine or not self.broadcast_active:
            return False
        if not path:
            return False
        t = _sarki_temiz_adi(title)
        if not t:
            return False
        cfg = self._ai_cfg()
        voice_cfg = (load_config() or {}).get("dj", {}) or {}
        if not voice_cfg.get("voice_anons_enabled", False):
            return False
        metin = _tts_metin(_ISTEK_KISA_SES(nick, t))
        try:
            from core.tts import generate_voice_anons
            frames = generate_voice_anons(
                metin, voice=voice_cfg.get("voice_anons_voice", "emel"),
                api_key=cfg.get("api_key"))
        except Exception:
            frames = None
        if frames:
            self._engine.register_istek_anons(path, frames)
            _anons_debug("Istek oncesi anons hazir | %s | %s | %d frame"
                         % (nick, t, len(frames)))
            return True
        _anons_debug("Istek oncesi anons uretilemedi | %s | %s" % (nick, t))
        return False

    def _voice_anons_worker(self, nick, title, cfg, voice, path):
        try:
            metin = _ISTEK_KISA_SES(nick, title)
            if cfg["provider"] in ("gemini", "openai") and cfg["api_key"] and cfg["model"]:
                svc = AIService(cfg["provider"], cfg["api_key"], cfg["model"])
                if svc.ready:
                    bot = cfg["botname"] or "Tom"
                    sistem = (
                        "Sen {bot}, tempocast.net radyosunun canli DJ'si "
                        "ve mikrofonu elinde tutan SUNUCUSUN. Sen "
                        "dinleyici degilsin; {nick} dinleyicisi seninle "
                        "konusuyor, sen onun istegini yayina duyuruyorsun."
                        "\n{nick} adli dinleyici '{title}' sarkisini "
                        "istedi, sarki simdi calmaya basliyor."
                        "\nBunu ZARIF ve KISA bir anonsla duyur (1-2 "
                        "cumle, 120-260 karakter). UZUN anons istegi "
                        "böler ve dinleyiciyi yorar; bu yuzden oyunuz "
                        "kisa kalsin."
                        "\nAnonsunun icinde SADECE sunlar olacak:"
                        "\n- {nick} adina seslen."
                        "\n- '{title}' sarkisinin adini mutlaka soyle."
                        "\n- Kisa bir iyi dilek ile bitir."
                        "\nAnonsun disinda HICBIR SEY YAZMA: anonsu "
                        "yaptigini/kurallari/aciklamayi, 'istemek kolay', "
                        "'kanala yaz', 'komut', 'anladim', 'tesekkur "
                        "ederim' gibi cumleleri yazma; dinleyici gibi "
                        "konusma."
                    ).format(bot=bot, nick=nick, title=title)
                    user = ("Istenen sarki icin KISA ve sicak DJ anonsunu "
                            "yaz.")
                    yanit = svc.ask(sistem, user)
                    yanit = (yanit or "").strip()
                    nk = (nick or "").strip().casefold()
                    yk = (title or "").strip().casefold()[:18]
                    uh = yanit.casefold()
                    if (yanit and not check_content(yanit)
                            and not _meta_yanit_mi(yanit)
                            and _ai_kimlik_siz_mi(yanit)
                            and not _self_atif_mi(yanit)
                            and not _istek_anons_iptal_mi(yanit)
                            and nk in uh and (yk and yk in uh)
                            and 60 <= len(yanit) <= 400):
                        metin = yanit
            metin = _tts_metin(metin) or _tts_metin(
                _ISTEK_KISA_SES(nick, title)) or (
                    "{nick} in istegi caliyor: {title}. Keyifli dinlemeler!"
                ).format(nick=nick, title=title)
            from core.tts import generate_voice_anons
            frames = generate_voice_anons(metin, voice=voice,
                                          api_key=cfg.get("api_key"))
            if frames and self._engine:
                if path:
                    self._engine.register_istek_anons(path, frames)
                else:
                    self._engine.play_voice_anons(frames, "Istek Anons")
        except Exception:
            try:
                metin = _tts_metin(_ISTEK_KISA_SES(nick, title)) or (
                    "{nick} in istegi caliyor: {title}. Keyifli dinlemeler!"
                ).format(nick=nick, title=title)
                from core.tts import generate_voice_anons
                frames = generate_voice_anons(metin, voice=voice,
                                              api_key=cfg.get("api_key"))
                if frames and self._engine:
                    if path:
                        self._engine.register_istek_anons(path, frames)
                    else:
                        self._engine.play_voice_anons(frames, "Istek Anons")
            except Exception:
                pass

    def dj_interlude(self, tip, istek_yok=False, istekler=None,
                     istek_toplam=None, dinleyici_sayisi=None, top5=None):
        if not self.broadcast_active:
            _anons_debug("dj_interlude atlandi | yayin kapali")
            return
        self._aralik_atla = True
        try:
            if tip == "istek_liste":
                self._dj_istek_liste(istekler, istek_toplam)
                return
            if tip == "dinleyici":
                self._dj_dinleyici(dinleyici_sayisi)
                return
            if tip == "top5":
                self._dj_top5(top5)
                return
            if tip == "kimlik":
                self._dj_voice(_DJ_KIMLIK_SES(), "DJ Program - Kimlik",
                               istek_korumali=False)
                return
            if tip == "nasil":
                if self._calan_istek():
                    self._dj_voice(_DJ_AILE_SES(), "DJ Program - Seslenme")
                else:
                    self._dj_voice(_DJ_NASIL_ISTEK_SES(),
                                   "DJ Program - Nasil Istek",
                                   istek_korumali=True)
                return
            if tip == "komik":
                self._dj_voice(_DJ_KOMIK_SOZ_SES(),
                               "DJ Program - Gunun Sozu",
                               istek_korumali=True)
                return
            if tip == "bilmece":
                if self._bilmece is not None:
                    self._dj_voice(_DJ_KIMLIK_SES(), "DJ Program - Kimlik")
                else:
                    self._bilmece_baslat()
                return
            if tip == "geveze":
                g = _geveze_ozet(3)
                self._dj_voice(_DJ_GEVEZE_SESI(g), "DJ Program - Geveze",
                               istek_korumali=True, temiz_parentez=False)
                return
            if tip == "sohbet":
                self._dj_sohbet()
                return
            if tip in ("icerik", "siir"):
                threading.Thread(
                    target=self._dj_icerik_worker_ses,
                    kwargs={"zorla_siir": tip == "siir"},
                    daemon=True).start()
                return
            if tip == "armagan":
                self._dj_armagan(istek_yok=istek_yok)
                return
            if tip == "seslenme":
                self._dj_seslenme(istek_yok=istek_yok)
        except Exception as e:
            _anons_debug("dj_interlude HATA | %r" % (e,))

    def _dj_istek_liste(self, istekler=None, toplam=None):
        """Bekleyen istek kuyrugunu sira ve isteyen kisiyle anlatir."""
        if not self.broadcast_active:
            return
        try:
            metin = _DJ_ISTEK_LISTE_SES(istekler, toplam)
            self._dj_voice(metin, "DJ Program - Istek Kosesi",
                           istek_korumali=False)
        except Exception:
            pass

    def _dj_dinleyici(self, sayi=None):
        if not self.broadcast_active:
            return
        try:
            self._dj_voice(_DJ_DINLEYICI_SES(sayi),
                           "DJ Program - Dinleyici",
                           istek_korumali=False)
        except Exception:
            pass

    def _dj_top5(self, adaylar=None):
        """Istek listesinden secilen 5 eseri onizlemeli anons eder."""
        adaylar = list(adaylar or [])
        if not self.broadcast_active or not adaylar:
            return
        voice_cfg = (load_config() or {}).get("dj", {}) or {}
        if not voice_cfg.get("voice_anons_enabled", False):
            _anons_debug("Top5 atlandi | voice_anons_enabled kapali")
            return
        threading.Thread(target=self._dj_top5_worker,
                         args=(adaylar, voice_cfg), daemon=True).start()

    @staticmethod
    def _top5_yumusat(frames):
        """Onizleme basi ve sonunda tik sesi olmamasi icin fade uygular."""
        try:
            from core.dj_engine import SAMPLE_RATE
        except Exception:
            SAMPLE_RATE = 44100
        try:
            toplam = len(frames)
            if toplam < 8:
                return frames
            fade = min(int(toplam * 0.12), int(0.25 * SAMPLE_RATE))
            if fade < 2:
                return frames
            for i in range(fade):
                k = i / float(fade)
                frames[i] *= k
                frames[toplam - 1 - i] *= k
        except Exception:
            pass
        return frames

    def _top5_onizleme(self, path, saniye=7, baslangic=20):
        """Eserin 20. saniyesinden 7 saniyelik hafif bir bolum cikarir."""
        if not path:
            return None
        try:
            from core.dj_engine import SAMPLE_RATE
        except Exception:
            SAMPLE_RATE = 44100
        try:
            import shutil
            import subprocess
            import tempfile
            import uuid
            exe = shutil.which("ffmpeg")
            if not exe:
                try:
                    from core.song_downloader import _ffmpeg_exe
                    exe = _ffmpeg_exe()
                except Exception:
                    exe = None
            if exe:
                kw = {}
                if os.name == "nt":
                    kw["creationflags"] = 0x08000000

                def _kes(offset):
                    cikti = os.path.join(
                        tempfile.gettempdir(),
                        "dj_top5_%s.wav" % uuid.uuid4().hex[:8])
                    try:
                        cmd = [exe, "-y", "-hide_banner", "-loglevel",
                               "error", "-ss", str(offset), "-i", path,
                               "-t", str(saniye), "-ac", "1",
                               "-ar", str(SAMPLE_RATE), "-f", "wav", cikti]
                        subprocess.run(cmd, stdout=subprocess.DEVNULL,
                                       stderr=subprocess.DEVNULL,
                                       timeout=25, **kw)
                        return self._engine._load_wav(cikti)
                    finally:
                        try:
                            os.remove(cikti)
                        except Exception:
                            pass

                for offset in ((baslangic, 0) if baslangic else (0,)):
                    try:
                        frames = _kes(offset)
                    except Exception:
                        frames = None
                    if frames:
                        return frames
        except Exception:
            pass
        try:
            frames = self._engine._decode_file(path)
            start = max(0, int(baslangic * SAMPLE_RATE))
            parca = frames[start:start + int(saniye * SAMPLE_RATE)]
            if parca:
                return parca
            return frames[:int(saniye * SAMPLE_RATE)]
        except Exception:
            return None

    def _dj_top5_worker(self, adaylar, voice_cfg):
        try:
            from core.tts import generate_voice_anons
            cfg = self._ai_cfg()
            voice = voice_cfg.get("voice_anons_voice", "emel")
            api_key = cfg.get("api_key")
            parcalar = []
            try:
                from core.dj_engine import SAMPLE_RATE as _SR
            except Exception:
                _SR = 44100
            ara = [0.0] * int(0.25 * _SR)

            def _ekle(metin):
                try:
                    frames = generate_voice_anons(
                        _tts_metin(metin), voice=voice, api_key=api_key)
                except Exception:
                    frames = None
                if frames:
                    parcalar.extend(frames)
                    parcalar.extend(ara)

            _ekle(_DJ_TOP5_GIRIS_SES())
            for i, kayit in enumerate(adaylar[:5]):
                try:
                    sanatci, eser, path = kayit[0], kayit[1], kayit[2]
                except Exception:
                    continue
                if not (eser or "").strip():
                    continue
                _ekle(_TOP5_SANATCI_SES(i + 1, sanatci, eser))
                onizleme = self._top5_onizleme(path)
                if onizleme:
                    parcalar.extend(self._top5_yumusat(onizleme))
                    parcalar.extend(ara)
            if not (parcalar and self._engine):
                return
            for _ in range(24):
                if not getattr(self._engine, "_voice_anons_active", False):
                    break
                _time.sleep(0.25)
            caldi = bool(self._engine.play_voice_anons(
                parcalar, "DJ Program - Top 5", mute_music=False))
            _anons_debug("Top5 anons | %s | %s frame"
                         % ("OK" if caldi else "ATLANDI", len(parcalar)))
            if caldi:
                try:
                    self._panel_anons(
                        "ANONS", "DJ", "Top 5 istek listesi yayında.",
                        ses=False)
                except Exception:
                    pass
        except Exception as e:
            _anons_debug("Top5 HATA | %r" % (e,))

    def _dj_seslenme(self, istek_yok=False):
        if not self.broadcast_active:
            return
        try:
            ch = self.irc.channel
            uyeler = self._kanal_uyeleri(ch)
            hedef = _random.choice(uyeler) if uyeler else ""
            self._dj_voice(_DJ_SESLENME_SES(hedef), "DJ Program - Seslenme",
                           istek_korumali=True)
        except Exception:
            pass

    def _dj_sohbet(self):
        """Kanalda yazan bir dinleyiciye ismiyle sicak/eglenceli seslenir."""
        if not self.broadcast_active:
            return
        try:
            platform = self._ai_cfg().get("platform", "okey")
            uyeler = self._kanal_uyeleri(self.irc.channel)
            simdi = _time.time()
            yazanlar = [n for n in uyeler
                        if simdi - _MESSAGE_LAST.get(n.casefold(), 0) <= 360]
            havuz = yazanlar + uyeler
            taze = [n for n in havuz
                    if n.casefold() not in _SON_SOHBET_NICK]
            if not taze:
                taze = havuz
            hedef = _random.choice(taze) if taze else ""
            if hedef:
                _SON_SOHBET_NICK.append(hedef.casefold())
                if len(_SON_SOHBET_NICK) > 12:
                    del _SON_SOHBET_NICK[:-12]
            if not hedef or _random.random() < 0.22:
                metin = _DJ_AILE_SES()
            else:
                metin = _DJ_SOHBET_SES(
                    hedef, _cinsiyet_tahmini(hedef), platform)
            _anons_debug(
                "Sohbet anonsu | hedef=%s | platform=%s | uye=%d | yazan=%d | %s"
                % (hedef or "-", platform, len(uyeler), len(yazanlar),
                   metin[:110]))
            self._dj_voice(metin, "DJ Program - Sohbet",
                           istek_korumali=False)
        except Exception:
            pass

    def _dj_armagan(self, istek_yok=False):
        if not self.broadcast_active:
            return
        try:
            uyeler = self._kanal_uyeleri(self.irc.channel)
            hedef = _random.choice(uyeler) if uyeler else ""
            self._dj_voice(_DJ_ARMAGAN_SES(hedef), "DJ Program - Armagan",
                           istek_korumali=True)
        except Exception:
            pass

    def _yasak_uyar_anons(self, nick, kategori="yasakli"):
        return

    def _dj_voice(self, metin, baslik="DJ Program", istek_korumali=False,
                  temiz_parentez=True, dosya_yolu=None, atla_engel=False):
        if not metin or not self._engine or not self.broadcast_active:
            _anons_debug(
                "DJ ses atlandi | metin=%s engine=%s yayin=%s"
                % (bool(metin), bool(self._engine), self.broadcast_active))
            return
        if not _ai_kimlik_siz_mi(metin):
            _anons_debug("DJ ses atlandi | kimlik filtresi: " + metin[:90])
            return
        voice_cfg = (load_config() or {}).get("dj", {}) or {}
        if not voice_cfg.get("voice_anons_enabled", False):
            _anons_debug("DJ ses atlandi | voice_anons_enabled kapali")
            return
        interval = int(voice_cfg.get("voice_anons_interval_sec", 45) or 45)
        now = _time.time()
        if not atla_engel and not getattr(self, "_aralik_atla", False):
            with self._voice_anons_lock:
                if now - self._last_voice_anons_time < interval:
                    _anons_debug(
                        "DJ ses atlandi | aralik beklemede (%.0f/%.0f sn)"
                        % (now - self._last_voice_anons_time, interval))
                    return
                self._last_voice_anons_time = now
        cfg = self._ai_cfg()
        voice = voice_cfg.get("voice_anons_voice", "emel")
        _anons_debug("DJ ses uretiliyor | %s | ses=%s | %s"
                     % (baslik, voice, metin[:110]))
        threading.Thread(target=self._dj_voice_worker,
                         args=(metin, baslik, cfg, voice, istek_korumali,
                               temiz_parentez, dosya_yolu, atla_engel),
                         daemon=True).start()

    def _dj_voice_izinli(self):
        voice_cfg = (load_config() or {}).get("dj", {}) or {}
        if not voice_cfg.get("voice_anons_enabled", False):
            return False
        if self._aralik_atla or getattr(self, "_interlude_izin", False):
            return True
        interval = int(voice_cfg.get("voice_anons_interval_sec", 45) or 45)
        now = _time.time()
        with self._voice_anons_lock:
            return now - self._last_voice_anons_time >= interval

    def _dj_voice_worker(self, metin, baslik, cfg, voice, istek_korumali=False,
                         temiz_parentez=True, dosya_yolu=None, atla_engel=False):
        try:
            from core.tts import (generate_voice_anons,
                                  play_voice_anons_streaming)
            tts_metin = _tts_metin(metin, temiz_parentez=temiz_parentez)

            if istek_korumali and not atla_engel:
                eng = self._engine
                cur = getattr(eng, "current", None)
                cur_path = cur[0] if cur and len(cur) > 0 else ""
                try:
                    istek_sirali = (eng.first_istek_index() is not None)
                except Exception:
                    istek_sirali = False
                try:
                    calan_istek = bool(cur_path) and eng.is_istek(cur_path)
                except Exception:
                    calan_istek = False
                if istek_sirali or calan_istek:
                    _anons_debug("DJ ses atlandi | istek sirasi korumali")
                    return

            caldi = False
            if self._engine and len(tts_metin) <= 420:
                try:
                    caldi = bool(play_voice_anons_streaming(
                        self._engine, tts_metin, voice,
                        cfg.get("api_key"), baslik))
                except Exception as e:
                    _anons_debug("Canli streaming hatasi: %r" % (e,))
            elif len(tts_metin) > 420:
                _anons_debug(
                    "Uzun metin | streaming yerine tam TTS | %d kr"
                    % len(tts_metin))

            if not caldi:
                frames = generate_voice_anons(
                    tts_metin, voice=voice, api_key=cfg.get("api_key"))
                _anons_debug(
                    "TTS sonuc | %s | ses=%s | %s | %s frame"
                    % (baslik, voice, "OK" if frames else "YOK",
                       len(frames) if frames else 0))
                if frames:
                    try:
                        _tepe = max(abs(int(v)) for v in frames)
                        _rms = (sum(float(v) * v for v in frames)
                                / len(frames)) ** 0.5
                        _anons_debug(
                            "TTS seviye | tepe=%d rms=%.0f" % (_tepe, _rms))
                    except Exception:
                        pass
                if not (frames and self._engine):
                    _anons_debug("DJ ses uretmedi | %s | ekrana uyari basildi"
                                 % baslik)
                    try:
                        self._panel_anons(
                            "ANONS UYARI", "DJ",
                            "Ses uretilemedi, anons yayina gitmedi.",
                            ses=False)
                    except Exception:
                        pass
                    if dosya_yolu:
                        try:
                            os.remove(dosya_yolu)
                        except Exception:
                            pass
                    return
                caldi = bool(self._engine.play_voice_anons(frames, baslik))
            _anons_debug("DJ ses caldi | %s | %s"
                         % (baslik, "EVET" if caldi else "HAYIR"))
            try:
                if caldi:
                    self._panel_anons("ANONS", "DJ", tts_metin[:160],
                                      ses=False)
                else:
                    self._panel_anons(
                        "ANONS UYARI", "DJ",
                        "Ses uretilemedi, anons yayina gitmedi.",
                        ses=False)
            except Exception:
                pass
            if dosya_yolu:
                try:
                    os.remove(dosya_yolu)
                except Exception:
                    pass
        except Exception:
            if dosya_yolu:
                try:
                    os.remove(dosya_yolu)
                except Exception:
                    pass
            pass

    def _istek_engeli(self):
        eng = self._engine
        if eng is None:
            return True
        try:
            if eng.first_istek_index() is not None:
                return True
            cur = getattr(eng, "current", None)
            if cur and cur[0] and eng.is_istek(cur[0]):
                return True
        except Exception:
            return True
        return False

    def _calan_istek(self):
        eng = self._engine
        if eng is None:
            return True
        try:
            cur = getattr(eng, "current", None)
            return bool(cur and cur[0] and eng.is_istek(cur[0]))
        except Exception:
            return True

    def _dj_icerik_worker_ses(self, zorla_siir=False):
        try:
            if not self.broadcast_active:
                return
            cfg = self._ai_cfg()
            if not self._dj_voice_izinli():
                return
            if zorla_siir:
                tur = 0
            else:
                self._dj_icerik_sub += 1
                _rotasyon = {1: 0, 2: 1, 3: 0, 0: 2}
                tur = _rotasyon[self._dj_icerik_sub % 4]
            try:
                metin = self._dj_icerik_metin(tur, cfg)[0]
            except Exception:
                metin = None
            if not metin:
                _sablonlar = {0: _SIIR_ANONS, 1: _FIKRA_RADYO,
                              2: _HIKAYE_ANONS}
                metin = _sablonlar.get(tur, _SIIR_ANONS)
            giris_tur = {0: "siir", 1: "fikra", 2: "hikaye"}.get(tur, "siir")
            giris = _kose_girisi(giris_tur)
            if giris:
                if (giris_tur != "siir"
                        or "şiir köşemiz" not in metin.lower()):
                    metin = "{giris} {metin}".format(giris=giris, metin=metin)
            kapanis = _kose_kapanis(giris_tur)
            if kapanis:
                metin = "{metin} {kapanis}".format(metin=metin, kapanis=kapanis)
            adlar = {0: "SIIR", 1: "FIKRA", 2: "HIKAYE"}
            temiz = _meta_yorum_sil(_anons_temizle(metin))
            if temiz:
                metin = temiz
            self.log.emit("[DJ] %s:\n%s" % (adlar.get(tur, "ICERIK"),
                                            metin.strip()))
            dosya = None
            if tur in (0, 2):
                try:
                    _kose_dir = data_dir()
                    if _kose_dir:
                        os.makedirs(_kose_dir, exist_ok=True)
                    dosya = os.path.join(
                        _kose_dir, "siir.txt" if tur == 0 else "hikaye.txt")
                    with open(dosya, "w", encoding="utf-8") as _f:
                        _f.write(metin)
                except Exception:
                    dosya = None
            self._dj_voice(metin, "DJ Program - Anlatim",
                           istek_korumali=False, dosya_yolu=dosya)
        except Exception:
            pass

    def _dj_icerik_metin(self, tur, cfg):
        svc = AIService(cfg["provider"], cfg["api_key"], cfg["model"])
        if not svc.ready:
            return None, None
        bot = cfg["botname"] or "Tom"
        if tur == 0:
            sistem = (
                "Sen DJ {bot}; dinleyicilere SESLİ okutacaksan bilinen "
                "buyuk bir Turk sairinin (Nazim Hikmet, Cahit Sitki "
                "Taranci, Attilâ Ilhan, Orhan Veli, Cemal Sureya, "
                "Ozdemir Asaf, Necip Fazil, Yahya Kemal veya benzeri) "
                "en guzel siirlerinden birini hatirla ve 4 KITA "
                "(her kita 4 DIZE, 16 dize) oldugu gibi yaz; sair adi "
                "ve baslik EKLEME, sadece dizeler. Hatirlayamazsan "
                "ask, hasret, ayrilik veya gece temali USTA İSLİK, "
                "güçlü imge ve gercek kafiye ile ORJİNAL 4 kitalik "
                "siir yaz. "
                "YASAK KONULAR: muzik, radyo, DJ, sarki, sanatci, "
                "program, internet, reklam, teknoloji, yapay zeka, bot "
                "VE bunlarin cagrisimlari; 'ben yapay zekayim', "
                "'yapamam', 'muzik/sarki calamiyorum' gibi cumleler "
                "ASLA yazilmaz; siir saf lirik olsun. SADECE siir "
                "metni: baslik, sayi, parantez, aciklama EKLEME; "
                "kitalar arasina bos satir birak."
            ).format(bot=bot)
            user = "Yayinda okunacak 4 kitalik siirini yaz."
            etiket = "SIIR"
        elif tur == 1:
            sistem = (
                "Sen DJ {bot}; yayinda dinleyicilere kisa ve komik "
                "bir radyo fikrasi anlatacaksin. SADECE fikranin "
                "hikayesini yaz, 8-12 cumle. Konu radyo, DJ, "
                "dinleyici veya muzik olsun; son cumlesi esprinin "
                "patlama noktasi olsun. Kufur, argo, ayrimci ve "
                "siyasi espriler YASAK. SADECE fikra metni."
            ).format(bot=bot)
            user = "Anlatacagim fikranin metnini yaz."
            etiket = "FIKRA"
        elif tur == 2:
            sistem = (
                "Sen DJ {bot}; yayinda dinleyicilere dinletmek icin "
                "kisa ve icten bir hikaye anlatacaksin. Bilinen bir "
                "Turk hikayecisinin (Sait Faik Abasiyanik, " 
                "Sabahattin Ali, Omer Seyfettin, Resat Nuri, "
                "Halide Edip, Yakup Kadri vb. usta kalemlerin) "
                "hatirladigin kisa bir kissa/anesini 8-12 cumleyle "
                "icten, akici, sicak ve duygulu dille yaz; yazar "
                "adini EKLEME, sadece hikaye. Hatirlayamazsan "
                "dovussuz, insani ve sicak bir olay anlat. "
                "RADYO, MUZIK YAYINI, PROGRAM, INTERNET, REKLAM, "
                "SANATCI, TEKNOLOJI kelimelerini ve cagrisimlarini "
                "HIC KULLANMA; hikaye saF ve insani olsun. "
                "SADECE hikaye metni."
            ).format(bot=bot)
            user = "Anlatacagim hikayenin metnini yaz."
            etiket = "HIKAYE"
        else:
            sistem = ""
            etiket = "SIIR"
        sistem = (sistem + " YAYIN KURALI: Sen bir radyo YAYINCISIN; "
                  "sarkilar arasinda dinleyiciler icin siir/hikaye/fikra "
                  "YAZAR ve mikrofonla SESLI OKURSUN. ASLA dinleyici, "
                  "izleyici veya yorumcu DEGILSIN. "
                  "Bu yazi mikrofon basindan "
                  "dinleyicilere SUNULACAK; sen icerigin ANLATICISI ve "
                  "SUNUCUSUSUN, dinleyici DEGILSIN. Yazdigin TAMAMEN "
                  "ICERIGIN KENDISI olsun (siir dizeyi, fikra olayi, "
                  "hikaye macerasi); dinleyici yaniti, ovgu, alkis, "
                  "tesekkur ve icerik hakkinda analiz/onay yorumu "
                  "HIC YAZMA; kendinden ve yayindan bahsetme; sistemi, "
                  "programi, komutlari veya uygulamayi TANITIP OVME; "
                  "radyonun/adresi/adi/programi hakkinda disaridan "
                  "konusma ('bolgenin en iyi radyosu', 'radyo "
                  "begeniliyormus', 'cok guzel bir yayin' gibi "
                  "SEY, bir dinleyici gibi); yayini ovme, kendini "
                  "ovme; "
                  "dogrudan "
                  "icerigin KENDISIYLE basla, sonda yorum yapma. "
                  "ASIL KURAL: Ilk kelime dogrudan ICERIGIN kendisi "
                  "olsun. 'Bu siir iyi geldi', 'ne yaziyorsunuz', "
                  "'yazdim da', 'acele ettim', 'kafamdan geldi', "
                  "'dinleyin de gorun', 'okuyun da gorun', 'benden ne "
                  "bekliyorsunuz' gibi YAZMA/URETME SURECI sozu, "
                  "kendi eseri hakkinda yorum, dinleyiciye soru veya "
                  "'simdi okuyorum/sunuyorum' tarzi hazirlik cumlesi "
                  "ASLA yazma; bu sozcuk geerse cevap REDDEDILIR. "
                  "Sadece icerigin kendisi: siirde sadece DIZELER, "
                  "fikrada sadece fikra, hikayede sadece hikaye.")
        try:
            yanit_kutusu = {}

            def _gorev():
                try:
                    yanit_kutusu["v"] = svc.ask(sistem, user)
                except Exception:
                    yanit_kutusu["v"] = None

            _t = threading.Thread(target=_gorev, daemon=True,
                                  name="DJIcerikAI")
            _t.start()
            _t.join(30.0)
            if _t.is_alive():
                return None, None
            yanit = _anons_temizle(str(yanit_kutusu.get("v") or ""))
            yanit = _meta_giris_sil(yanit)
            yanit = _meta_yorum_sil(yanit)
            yanit = _yazma_meta_sil(yanit)
            if etiket == "SIIR":
                yanit = _siir_duzenle(yanit)
            if (not yanit or check_content(yanit)
                    or _dinleyici_ovgu_mi(yanit)
                    or _kose_meta_kalip_var_mi(yanit)
                    or _self_atif_mi(yanit)
                    or _meta_yanit_mi(yanit)
                    or _istek_anons_iptal_mi(yanit)
                    or _re.search(_AI_KIMLIK_KALIP, yanit)
                    or _re.search(_AI_YAPAMAM_KALIP, yanit)
                    or len(yanit) < 200 or len(yanit) > 1400):
                return None, None
            if etiket == "SIIR":
                if not _siir_gibi_mi(yanit, 4):
                    return None, None
            basliklar = {"SIIR": "DJ'den ozel bir SIIR",
                         "FIKRA": "DJ'den kisa bir FIKRA",
                         "HIKAYE": "DJ'den kisa bir HIKAYE"}
            if etiket == "SIIR":
                yanit = (_SIIR_GIRIS + "\n\n" + yanit).strip()
            ilk = yanit.replace("\n", " ")[:70].strip()
            teaser = ("\x03\x02{baslik}\x03\x0f: \"{ilk}...\" - "
                      "sesli dinleyin \x03\x07\U0001F3A7\x03\x0f").format(
                          baslik=basliklar[etiket], ilk=ilk)
            return yanit, teaser
        except Exception:
            return None, None

    def _chat(self, channel, nick, text):
        cfg = self._ai_cfg()
        if not cfg["api_enabled"]:
            return True
        if cfg["provider"] not in ("gemini", "openai"):
            return False
        threading.Thread(target=self._chat_worker,
                         args=(channel, nick, text, cfg), daemon=True).start()
        return True

    def _ensure_limiter(self, cfg):
        key = (cfg["max_q"], cfg["cool"])
        if self._lim_key != key:
            self._lim_key = key
            self._limiter = ChatLimiter(cfg["max_q"], cfg["cool"])

    def _chat_worker(self, channel, nick, text, cfg):
        nk = (nick or "").strip()
        cinsiyet = _cinsiyet_tahmini(nk)
        on_air = bool(getattr(self, "broadcast_active", False))
        gonderildi = False

        def _havuz_yaniti():
            return _DJ_SOHBET_SES(nk, cinsiyet, cfg["platform"],
                                  on_air=on_air)

        try:
            if not self.enabled or not (text or "").strip():
                return
            self._ensure_limiter(cfg)
            ok, wait = self._limiter.state(nick)
            if not ok:
                self.send(channel,
                          f"\x03\x02\x0306{nick}\x03\x0f \x0306cok soru "
                          f"sordunuz, {wait} sn sonra tekrar "
                          f"yazabilirsiniz\x03\x0f \U0001F495")
                return
            if check_content(text):
                self.send(channel,
                          f"\x03\x02\x0306{nick}\x03\x0f \x0301bu icerik "
                          f"yasakli, cevap veremem uzgunum\x03\x0f \U0001F634")
                return
            if _re.search(_ASK_SEVGI_KALIP, text):
                self.send(channel,
                          f"\x03\x05\x02Başımı belaya sokma \x02"
                          f"\x0306\x02{nick}\x03\x02\x03\x05\x02, ben böyle "
                          f"iyiyim \x03\x0f\U0001F60A")
                return
            svc = AIService(cfg["provider"], cfg["api_key"], cfg["model"])
            if not svc.ready:
                yanit = _havuz_yaniti()
                self.send(channel, yanit)
                gonderildi = True
                self._dj_voice(_tts_metin(yanit), "DJ Program - AI Sohbet",
                               atla_engel=True)
                return
            sistem = build_system(cfg["botname"], cfg["owner"],
                                  cfg["personality"], load_rules(),
                                  cfg["filters"], on_air=on_air)
            if cinsiyet == "kadin":
                _ihitap = "abla, canim, guzelim"
                _cins = "muhtemelen bir BAYAN"
            elif cinsiyet == "erkek":
                _ihitap = "abi, kardes, usta"
                _cins = "muhtemelen bir ERKEK"
            else:
                _ihitap = "canim, arkadasim"
                _cins = "cinsiyeti belirsiz"
            if on_air:
                sistem += (
                    "\nYAYIN DURUMU: SU AN CANLI YAYINDASIN. Cevabini "
                    "YAYIN KONULARINDAN kur: calan/calacak sarki, istek "
                    "kuyrugu, sira, siir/hikaye/fikra kosesi, dinleyici "
                    "anonslari ve muzik. Kendiliginden 'yayindayiz' diye "
                    "ilan verme; acikca sorulursa kisa ve NET 'evet' de.")
            else:
                sistem += (
                    "\nYAYIN DURUMU: SU AN CANLI YAYIN YOK. Normal gunluk "
                    "sohbet yap; hava, gunluk olaylar, hobiler, kitap, film, "
                    "oyun, seyahat ve kisa espriler gibi DEGİŞİK konulardan "
                    "yaz. 'yayindayiz', 'canlidayim', 'mikrofon basindayim', "
                    "'sarkiyi sunuyorum', 'radyomuz' gibi ifadeleri KULLANMA; "
                    "sorulursa sadece 'hayir, su an yayinda degilim' de.")
            sistem += (
                "\nYASAK HITAP VE KONU: 'dost' kokunden gelen hitaplari ve "
                "sicak icesek onerilerini ASLA KULLANMA. Hitabi ve konuyu "
                "her mesajda degistir; ayni hitabi veya ayni konuyu tekrar "
                "tekrar kullanma."
                "\nSANA SU ANDA '%s' (%s) ADLI DINLEYICI YAZIYOR."
                "\nHITAP: adina gore ve %s dinleyiciye uygun hitap kullan "
                "('%s' gibi); agir resmiyetten, 'degerli dinleyici', "
                "'sevgili dinleyicimiz' gibi kaliplardan UZAK DUR."
                "\nCELIK KURAL: Bu bir SOHBET. Yayin durumu ne ise ona gore "
                "yukaridaki YAYIN DURUMU kuralina uy; kendiliginden yayin "
                "ilanı yapma. Yalniz kullanici acikca 'yayinda misin', "
                "'canli misin' diye SORARSA kisa ve NET cevap ver; "
                "haricinde bu konuyu asla acma."
                "\nYAPACAKLARIN:"
                "\n1. Cevabi cok KISA tut (1 cumle, 100-130 karakter)."
                "\n2. Onun adiyla basla, hitap kullan ('%s, ...')."
                "\n3. Bazen sakaci, bazen guler yuzlu, bazen eglenceli konus; "
                "dinleyici espri yaptiysa 'bu atisin yerindeydi' gibi "
                "neseli karsi atislar yap. Kisa, yaratici ve gunluk "
                "konusma dilinde soyle."
                "\n4. Dinleyici seni atistirmaya cagirir, laf atarsa: sen "
                "basit cevap verme, ZEKICE, neseli ve yaratici bir 'usta "
                "atisi' ile karsi gel (sie 'klavyenle mi dovuyorsun beni? "
                "cok korktum' gibi minik takilmalar); kavga etme, kufur "
                "etme, asagilama; en sonunda yine sicak bir cumleyle "
                "kapat."
                "\n5. Gerekiyorsa kisa bir web arastirmasi yapip yardimci "
                "ol; aksi halde gunluk konulardan farkli bir sey sec ve "
                "cevabi kisa tut."
                "\n6. ASLA 'ben bir yapay zekayim', 'ben bir zekayim', "
                "'ben botum', 'yeteneklerim sinirli', 'edemem', 'yapamam' "
                "deme; olumsuz ve caresiz cumle KURMA. Kendini hicbir "
                "zaman dinleyici gibi sunma: SEN bu kanalin DJ'sisin, "
                "dinleyiciye cevap veren tarafsin."
                "\n7. Aski/sevgiyi dile getirir veya sana karsi ilgi "
                "gosterirse UZATMADAN ve aynen su cumleyi yaz: "
                "'Basimi belaya sokma %s, ben boyle iyiyim' ve konuyu "
                "kapat (devam cumlesi EKLEME)."
                "\n8. Dinleyici sana ya da birbirine laf atip atisirsa, "
                "kavga edersen: KAVGA ETME, hakaret etme, seviyeyi "
                "dusurme. Zekice, neseli, esprili bir 'usta atis'la "
                "karsi atis yap (ornegin dort gozu, 'klavyenle mi', "
                "kopyala-yapistir esprisi gibi), lafi guzelce geri "
                "gonderme; taraf tutma, kanali muhabbete cevir."
                % (nk, _cins, _cins, _ihitap, nk, nk))
            try:
                _ornek = _random.sample(
                    _TAKILMA_ESPRILERI,
                    k=min(8, len(_TAKILMA_ESPRILERI)))
            except Exception:
                _ornek = _TAKILMA_ESPRILERI[:8]
            sistem += (
                "\n9. TAKILMA/ESPRI HAZINESI: Asagidaki cumleler tarz ve "
                "tondur; bunlari AYNEN kopyalama, dinleyicinin adini ve "
                "durumu uyarlayarak ZEKICE, NESELI ve SEVECEN bir takilma "
                "ya da ozel yanit uret. KUFUR, HAKARET, ASAGILAMA YOK; "
                "karsi taraf alinacak gibi ise kullanma, yumusak davran:")
            for _s in _ornek:
                sistem += "\n- " + _s.replace("{nick}", nk)
            sistem += "\nCevapla:"

            yanit = svc.ask(sistem, text, None, None)
            yanit = _sohbet_yasak_temizle(yanit)
            if not yanit:
                self.send(channel, _havuz_yaniti())
                gonderildi = True
                return
            if _meta_yanit_mi(yanit) or _self_atif_mi(yanit):
                yanit2 = (svc.ask(
                    sistem + "\nKullaniciya DOGRUDAN cevap ver; "
                             "'anladim, sunu yazmam gerekiyor' gibi islem "
                             "oncesi meta notlari YAZMA, hemen gercek "
                             "cevabi soyle.",
                    text) or "").strip()
                yanit2 = _sohbet_yasak_temizle(yanit2)
                if yanit2:
                    yanit = yanit2
            uh = yanit.casefold()
            if nk and (nk.casefold() not in uh):
                yanit3 = (svc.ask(
                    sistem + "\nSON UCARI: Verdigin cevapta dinleyicinin "
                             "adi gecmiyor. '%s' adini cevabinin icinde "
                             "MUTLAKA an (ornegin '%s, dedigin gibi...'), "
                             "ardindan dogrudan, kisa ve sicak cevabi yaz. "
                             "Baska bir sey EKLEME." % (nk, nk),
                    text) or "").strip()
                yanit3 = _sohbet_yasak_temizle(yanit3)
                if yanit3 and (nk.casefold() in yanit3.casefold()):
                    yanit = yanit3
                else:
                    yanit4 = (svc.ask(
                        sistem + "\nKisa ve sicak bir yanit yaz; '%s' "
                                 "adini anmak icin cok ugrasma, kisa tut."
                        % nk) or "").strip()
                    yanit4 = _sohbet_yasak_temizle(yanit4)
                    if yanit4:
                        yanit = yanit4
            yanit = _sohbet_yasak_temizle(_anons_temizle(yanit) or yanit)
            if not yanit:
                yanit = _havuz_yaniti()
                self.send(channel, yanit)
                gonderildi = True
                self._dj_voice(_tts_metin(yanit), "DJ Program - AI Sohbet",
                               atla_engel=True)
                return
            if check_content(yanit):
                yanit = "bu konuda yardimci olamam, uzgunum :("
            if len(yanit) > 140:
                yanit2 = (svc.ask(
                    sistem + "\nCevabin COK UZUN. '%s' dinleyicisine TEK "
                             "ve KISA bir cumle ile cevap ver; 120 "
                             "karakteri GECME. Adini mutlaka an, "
                             "sadece cevabi yaz." % nk,
                    text) or "").strip()
                yanit2 = _sohbet_yasak_temizle(
                    _anons_temizle(yanit2) or yanit2)
                if (yanit2 and len(yanit2) <= 140
                        and nk.casefold() in yanit2.casefold()):
                    yanit = yanit2
                else:
                    yanit = yanit[:140].rsplit(" ", 1)[0] + "..."
            if (_re.search(_AI_KIMLIK_KALIP, yanit)
                    or _re.search(_AI_YAPAMAM_KALIP, yanit)
                    or _istek_anons_iptal_mi(yanit)):
                self.log.emit(
                    "[TOM] AI kimlik/yapamam yaniti bastirildi: %r"
                    % (yanit,))
                yanit = _random.choice(_AI_DJ_RED_CEVAPLAR).format(n=nick)
                self.send(channel, yanit)
                gonderildi = True
                try:
                    self._dj_voice(_tts_metin(yanit),
                                   "DJ Program - AI Sohbet",
                                   atla_engel=True)
                except Exception as e:
                    try:
                        self.log.emit("[TOM] AI ses uretme hatasi: %r" % (e,))
                    except Exception:
                        pass
                return
            self.send(channel, yanit)
            gonderildi = True
            _anons_debug("AI sohbet yaniti | %s | %s" % (nk, yanit[:100]))
            try:
                self._dj_voice(_tts_metin(yanit), "DJ Program - AI Sohbet",
                               atla_engel=True)
            except Exception as e:
                try:
                    self.log.emit("[TOM] AI ses uretme hatasi: %r" % (e,))
                except Exception:
                    pass
        except Exception as e:
            try:
                self.log.emit("[TOM] AI sohbet hatasi (%s): %r" %
                              (nick, e))
            except Exception:
                pass
            _anons_debug("AI sohbet hatasi | %s | %r" % (nk, e))
            if not gonderildi:
                try:
                    yanit = _havuz_yaniti()
                    self.send(channel, yanit)
                    self._dj_voice(_tts_metin(yanit),
                                   "DJ Program - AI Sohbet",
                                   atla_engel=True)
                except Exception:
                    pass

    def _tool_hava(self, channel, nick, args):
        return get_weather((args or {}).get("sehir", ""))

    def _tool_web(self, channel, nick, args):
        sonuc = web_search((args or {}).get("soru", ""))
        return sonuc or "arastirma sonucu bulunamadi"

    def _tool_kural_ekle(self, channel, nick, args):
        if not self._is_owner(nick):
            return "yetkiniz yok; kural islemleri sadece kanal sahibine ait"
        kural = (args or {}).get("kural", "") or ""
        if kural and add_rule(kural):
            return "kural eklendi: " + kural
        return "kural metni bos olamaz"

    def _tool_kurallar(self, channel, nick, args):
        if not self._is_owner(nick):
            return "yetkiniz yok; sadece kanal sahibi kurallari gorebilir"
        kurallar = load_rules()
        if not kurallar:
            return "henuz kural yok"
        return "; ".join("%d- %s" % (i + 1, k)
                         for i, k in enumerate(kurallar[:10]))