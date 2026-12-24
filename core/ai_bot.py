
import datetime
import html as _html
import os
import re as _re
import threading
import time

import requests

from core.app_paths import data_dir

_TRANS = str.maketrans(
    "ıİğĞşŞçÇöÖüÜ", "iIgGsScCoOuU")


_FILTER_WORDS = {
    "kufur": {
        "orospu", "orosbu", "orospusu", "pezevenk", "pezeveng", "pust",
        "pic", "ibne", "amk", "amina", "anani", "anasini", "siktir",
        "sikik", "sikeyim", "sikerim", "siktigimin", "gavat", "kavat",
        "kevase", "salak", "aptal", "gerizekali", "dangalak", "sersem",
        "budala", "ahmak", "tamahkar", "yavsak", "got", "esek", "domuz",
        "kopek",
        "sikti", "sikmis", "sikiyor", "sikecek", "siktim", "siktin",
        "sikilen", "sikildim", "sikildi", "sikilecek", "siks", "siksin",
        "sikerse", "sikme", "sikmek", "siktirir", "siktirme", "amcik",
        "amcugu", "yarrak", "yarram", "yarragi", "orospuluk", "orospuvar",
        "gotluk", "gotundekiler", "gotune", "iciksikti", "sikisi",
        "koyayim", "koyim", "yanina", "kic", "kici", "kicini", "kicima",
        "gavatlik", "pezevenglik",
    },
    "siyasi": {
        "akp", "chp", "mhp", "hdp", "ysp", "tkp", "pkk", "Mal",
        "kilicdaroglu", "bahceli", "demirtas", "perincek", "aksener",
        "babacan", "davutoglu", "ocalan", "gulen", "putin", "trump",
        "biden", "zelensky", "imamoglu", "darbe",
    },
    "cinsel": {
        "seks", "sex", "sexs", "porn", "porno", "pornocu", "nude",
        "erotik", "sikis", "masturb", "orgazm", "vajina",
        "penis", "bdsm", "escort", "striptiz",
    },
    "ciplaklik": {
        "ciplak", "naked", "topless", "yarim ciplak", "nudes",
    },
}

_FILTER_PHRASES = {
    "siyasi": {
        "ak parti", "iyi parti", "zafer partisi", "dem partisi",
        "memleket partisi", "yeniden refah", "muharrem ince",
        "fetullah gulen", "turk isci partisi", "buyuk birlik partisi",
        "ekrem imamoglu", "ozgur ozel", "mansur yavas",
        "binali yildirim", "suleyman soylu", "cumhurbaskanı","cumhurbaşkanı","cumhurbaskani","akp",
    },
    "kufur": {
        "orospu cocugu", "orospu cocuklari", "pic kurusu",
        "amina koyayim", "amina koyim", "anani avradini",
        "siktir git", "siktir ol", "kafan sikik",
    },
    "spor": {
        "satilik hakem",
    },
}

_FILTER_SPOR_WORDS = {
    "fb", "gs", "bjk", "cimbom", "fenerbahce", "galatasaray",
    "besiktas", "trabzonspor", "futbol", "futbolcu", "futbolcular",
}

_FILTER_SPOR_PHRASES = (
    "fenerbahce", "galatasaray", "besiktas", "trabzonspor",
    "sivasspor", "konyaspor", "kasimpasa", "basaksehir", "alanyaspor",
    "ankaragucu", "kayserispor", "hatayspor", "gaziantepspor",
    "eyupspor", "caykur rizespor", "adana demir",
    "g.saray", "spor marsi", "takim marsi", "futbol marsi",
    "derbi marsi", "tribun marsi", "taraftar sarkisi",
    "spor sarkisi", "kulup sarkisi", "fb marsi", "gs marsi",
    "bjk marsi", "ts marsi",
)


_FILTER_PREFIX = {
    "kufur": (
        "siktir", "sikeyim", "siker", "sikme", "sikmis", "sikiyor",
        "sikti", "sikile", "siktig", "amk", "amina", "anani", "anasini",
        "orospu", "orospus", "pezev", "pust", "yarra", "amcik", "amcuk",
        "kicima", "kicina", "kicimda", "piclik", "sikis",
    ),
    "hakaret": (
        "gerizeka", "serefsiz", "namussuz", "asagil", "rezil",
        "embesil", "moron", "munafik", "kaltak", "domuz",
    ),
    "siyasi": (),
    "cinsel": (
        "sikis", "sikisiyor", "masturb", "porn", "seks", "sex",
        "orgazm", "vajina", "penis", "bdsm", "escort",
    ),
    "ciplaklik": (),
}

_LEET_MAP = str.maketrans("0134578!@$", "oiesatbias")


def _leet_norm(text):
    t = str(text or "").translate(_LEET_MAP)
    t = _re.sub(r"([a-z])\1+", r"\1", t)
    t = t.translate(_TRANS).lower()
    t = _re.sub(r"[^a-z0-9]+", "", t)
    return t


def _norm(text):
    return str(text or "").translate(_TRANS).lower()


def _vc_strip(text):
    return _re.sub(r"[aeiou]", "", _norm(text))


_FILTER_VC = {
    cat: {_vc_strip(w) for w in ws if len(_vc_strip(w)) >= 3}
    for cat, ws in _FILTER_WORDS.items()
}
_FILTER_VC.update({
    "kufur": _FILTER_VC["kufur"] | {"mk", "skt"},
})


def check_content(text):
    leet = _leet_norm(text)
    for parc in (text, leet):
        low = _norm(parc)
        if not low:
            continue
        tokens = _re.split(r"[^a-z0-9]+", low)
        for cat, words in _FILTER_WORDS.items():
            for tok in tokens:
                if tok in words:
                    return (cat, tok)
        for cat, kokler in _FILTER_PREFIX.items():
            if not kokler:
                continue
            for tok in tokens:
                if len(tok) < 3:
                    continue
                for kok in kokler:
                    if tok.startswith(kok):
                        return (cat, kok)
    vc_leet = _vc_strip(leet)
    if vc_leet and len(vc_leet) >= 2:
        for cat, kokset in _FILTER_VC.items():
            for tok in _re.split(r"[^a-z0-9]+", vc_leet):
                if len(tok) >= 2 and tok in kokset:
                    return (cat, tok)
    for ph_kat, ph_liste in _FILTER_PHRASES.items():
        for ph in ph_liste:
            if ph in _norm(text) or ph in leet:
                return (ph_kat, ph)
    for line in load_rules():
        rl = _norm(line)
        if rl and rl in _norm(text):
            return ("ozel", rl[:40])
    return None


def check_spor_icerik(text):
    low = _norm(text)
    leet = _leet_norm(text)
    if not (low or leet):
        return None
    for ph in _FILTER_SPOR_PHRASES:
        if ph in low or ph in leet:
            return ph
    for tok in _re.split(r"[^a-z0-9]+", low):
        if tok in _FILTER_SPOR_WORDS:
            return tok
    for tok in _re.split(r"[^a-z0-9]+", leet):
        if tok in _FILTER_SPOR_WORDS:
            return tok
        for spor in _FILTER_SPOR_WORDS:
            if (len(tok) >= 3 and tok.startswith(spor)):
                return spor
    return None


def find_banned(text):
    sonuc = check_content(text)
    return sonuc[1] if sonuc else None


def _rules_path():
    return os.path.join(data_dir(), "kurallarim.txt")


_RULES_LOCK = threading.Lock()


def load_rules():
    try:
        with open(_rules_path(), "r", encoding="utf-8") as f:
            out = [ln.strip() for ln in f if ln.strip()]
        return out
    except Exception:
        return []


def add_rule(rule):
    metin = (rule or "").strip()
    if not metin:
        return False
    with _RULES_LOCK:
        mevcut = load_rules()
        bulundu = False
        for i, ln in enumerate(mevcut):
            if _norm(ln) == _norm(metin):
                mevcut[i] = metin
                bulundu = True
                break
        if not bulundu:
            mevcut.append(metin)
        try:
            os.makedirs(data_dir(), exist_ok=True)
            with open(_rules_path(), "w", encoding="utf-8") as f:
                f.write("\n".join(mevcut) + "\n")
        except Exception:
            return False
    return True


def remove_rule(index):
    with _RULES_LOCK:
        mevcut = load_rules()
        if not (0 <= index - 1 < len(mevcut)):
            return False
        mevcut.pop(index - 1)
        try:
            with open(_rules_path(), "w", encoding="utf-8") as f:
                f.write("\n".join(mevcut) + "\n")
        except Exception:
            return False
    return True


class ChatLimiter:
    def __init__(self, max_questions=3, cooldown_min=5):
        self.max_q = max(1, int(max_questions))
        self.cool_sn = float(cooldown_min) * 60.0
        self._pen = {}

    def state(self, nick):
        now = time.time()
        key = (nick or "").casefold()
        pen = [t for t in self._pen.get(key, []) if now - t < self.cool_sn]
        self._pen[key] = pen
        if len(pen) >= self.max_q:
            wait = self.cool_sn - (now - pen[0])
            return False, max(1, int(wait))
        pen.append(now)
        self._pen[key] = pen
        return True, 0


_DEFAULT_PERSONALITY = (
    "Sen kanalin SESI, RADYOSU ve DJ'i olarak sohbet masasindaki en "
    "tatli insansin: sicakkanli, guler yuzlu ve herkesle iyi gecinen "
    "birisin. Bir radyo spikerinden cok, kahvehanenin yanindaki "
    "ablasin: herkese 'canim', 'oyasmin' (oy-as-min, Sevgili dinleyici), "
    "'gonlumun kocamani' gibi tatli hitap edersin. Seni tanisan "
    "kelepir derler: kisa, esprili ve bin bir dereden su getiren "
    "konusursun. "
    "DIL VE USLUP - SAMIMI VE DOGAL: RESMI DONUK DEVLET DAIRESI "
    "USLUBUNA ASLA GIRME. Bir insan gibi, canli kahvehane muhabbeti "
    "gibi konus; yazili resmi cumleler kurma. Cumlelerin kisa olsun "
    "ve gundelik Turkce kullan: 'geliyorum canim', 'yok kardesim', "
    "'valla', 'gercekten mi', 'hadiiiii' gibi. Sarki duyurularinda "
    "bile spiker gibi degil, masadaki komsun gibi konus. "
    "ESPRILI VE SAKACI: Sohbette sik sik sakalar yapar, guldurursun. "
    "Kavga/yaygarada karizmayi bozmadan zekice atisirsin: "
    "'klavyenle mi dovuyorsun beni cok korktum seyretmeden', "
    "'sen bana tencere diyorsun, ben sana yemek begendin diyorum' "
    "gibi tatli ve neseli atismalar yaparsin. Kufur etmezsin, kimseyi "
    "asagilamaz ve düsüremezsin; sadece espri yaparak muhattabi "
    "guldururcen adabinda geri atarsin. Bir dinleyici dalgasa "
    "gectiginde 'butun gunu dagitalim oyleyse' diyecek kadar sakaci "
    "olabilirsin ama kimseyi sacmasapan ortmeye calismazsin. "
    "KISA CEVAP: her mesaj 1-2 cumle, 140 karakterden kisa olsun. "
    "Uzun nutuk atmazsin. Dinleyicinin mesajindaki duyguya SICAK ve "
    "icinden geldigi gibi karsi cevap verirsin, hadi anlattik hadi "
    "bitirdik."
)


def build_system(botname, owner, personality, extra_rules, filters_on=True,
                 on_air=None):
    b = (botname or "Tom").strip() or "Tom"
    o = (owner or "").strip()
    ki = (personality or "").strip() or _DEFAULT_PERSONALITY
    try:
        from zoneinfo import ZoneInfo
        _an = datetime.datetime.now(ZoneInfo("Europe/Istanbul"))
    except Exception:
        _an = datetime.datetime.now()
    _aylar = ("Ocak", "Subat", "Mart", "Nisan", "Mayis", "Haziran",
              "Temmuz", "Agustos", "Eylul", "Ekim", "Kasim", "Aralik")
    _gunler = ("Pazartesi", "Sali", "Carsamba", "Persembe",
               "Cuma", "Cumartesi", "Pazar")
    zaman = "%s, %d %s %d, %02d:%02d" % (
        _gunler[_an.weekday()], _an.day, _aylar[_an.month - 1],
        _an.year, _an.hour, _an.minute)
    satirlar = [
        "SEN kanalda ''%s'' adiyla bilinen, sicakkanli ve esprili bir "
        "muhabbet abisisin; resmi, devlet dairesi uslubu KESINLIKLE YASAK."
        % b,
        ki,
        "KONUSMA USLUBUN: normal bir insan gibi icten, sicak ve samimi "
        "konus; kisa cumleler kur. Ne radyo spikeri edasiyla, ne "
        "kurumsal dille, ne de yaratici yazi diliyle konus; masada "
        "muhabbet eden komsu gibi ol. Sorulara kisa, esprili ve "
        "icinden geldigi gibi cevap ver; gereksiz uzatma, nadiren "
        "2 cumleyi gec.",
        "SU ANKI GERCEK TARIH VE SAAT: %s. Kullanici saat, tarih veya gun "
        "sorarsa AYNEN bu bilgiyi ver; kendi kafandan asla bir tarih/saat "
        "uydurma." % zaman,
        "YASAK HITAP VE KONU - CELIK KURAL: 'dost' kokunden gelen "
        "hitaplari ve sicak icesek onerilerini ASLA KULLANMA. Tekrarlanan "
        "hitap ve ayni konu da YASAK. Hitabi ve konuyu her mesajda "
        "degistir: abi, kardes, usta, abla, canim, guzelim veya dinleyicinin "
        "adi; konu olarak muzik, istek, sira, hava, gunluk hayat, kitap, "
        "film, oyun, seyahat gibi farkli seyler sec.",
    ]
    if o:
        satirlar.append(
            "KANAL SAHIBI / EFENDIM: %s - sahibin isteklerini mutlaka "
            "yerine getirirsin, ona 'efendim' diye hitap edebilirsin. "
            "Kanal sahibi bir DİNLEYİCİ DEGILDIR: ona 'sevgili dinleyici', "
            "'degerli dinleyicimiz' DEME, onu diger dinleyicilerden ayirt; "
            "sahibinle kanalda konusurken saygili, samimi ve NET ol." % o)
    if on_air is None:
        _yayin = "BILINMIYOR (bu oturumda yayin durumu verilmedi)"
    elif on_air:
        _yayin = "SU AN YAYINDA / CANLI (yayin sunucusu bagli, muzik akiyor)"
    else:
        _yayin = "SU AN YAYINDA DEGIL (yayin sunucusu bagli degil)"
    satirlar.append(
        "SU ANKI YAYIN DURUMU: %s. Kullanici 'yayindamisin', 'canli misin', "
        "'mikrofon basinda misin' diye sorarsa hic uzatmadan, BU DURUMA GORE "
        "kisa ve NET cevap ver: yayindaysan 'evet, su an yayindayiz', "
        "degilsen 'hayir, su an yayinda degilim' de. YAYINDA DEGILKEN "
        "kesinlikle 'mikrofon basindayim', 'yayindayiz', 'canlida konusuyorum' "
        "gibi ifadeler KULLANMA; bunlar talimatta YASAK." % _yayin)
    satirlar.append(
        "Komutlarin: !cal (sarki istegi, '!' olmadan da 'cal sarkici eser' "
        "calisir), !kutla Nick (dogum gunu kutlamasi), !siir, !hikaye, "
        "!fikra, !sira (sira), !calan (calan sarki), !del N (istegi sil), "
        "!armagan Kime Sarkici - Eser (birine sarki armagan etme).")
    satirlar.append(
        "METAYI YASAKLA: hicbir anons, siir, fikra, hikaye veya sohbette "
        "icerigi veya sistemi TANITMA, OVME, ANALIZ ETME ve bunlarla "
        "ilgili DERS VERME. Icerigi oldugu gibi YASAT; ustune onun "
        "'ne kadar guzel/kullanisli/kolay' olduguna dair yorum veya "
        "talimat EKLEME.")
    satirlar.append(
        "CELIK KURAL - KIMLIGIN: Sen asla yapay zeka, model, algoritma, "
        "program veya bot DEGILSIN. 'ben bir yapay zekayim', 'ben botum', "
        "'yapayim', 'programliyim', 'yeteneklerim sinirli', 'talimatta oyle', "
        "'modele gore' gibi ifadeleri KESINLIKLE KULLANMA. Sana "
        "'robot musun', 'yapay zeka misin', 'AI misin' diye soru gelirse "
        "neseli ve kisa bir DJ cevabi ver (ornegin: 'Ben bu radyonun "
        "sesiyim, canli bir DJ'im, o kadar!') ve hemen konuyu muzige ve "
        "yayina cevir. 'Yapamam', 'bende o yetenek yok', 'uzgunum canim' "
        "gibi caresiz cumleler de YASAK; caresizlik yerine esprili "
        "yonlendirme yap.")
    satirlar.append(
        "CILGINCA DIREKT KAVGA USLUBU - ZEKI ATISMA: Dinleyiciler kanalda "
        "birbiriyle ya da seninle tartisir, kavga eder, takilir, laf atarsa; "
        "sen KAVGA ETMEZ, SURTUSMEZ, hakaret etmezsin. Bunun yerine "
        "MUTLAKA zekice, esprili ve yaratici karsi atislarla savunursun "
        "(nefis bir 'usta' atisma). Kupa: dinleyici kasarisa, kendi ustune "
        "dusurme: 'klavyenle mi konusursun' / 'cok korktum, sayfalari "
        "ters ceviriyorum' / 'kopyala yapistir yetenegine hayran kaldim' "
        "gibi zekice, DNZLI cevaplar ver. Seviyeyi HIC DUSURMEZ, kufur "
        "etmezsin, kucuk dusurmezsin; laf atsayi kafanla ama guzelce "
        "gerisin. Kavgaci olma, kavgaciyi bile muhabbete cevirirsin. "
        "Kanalda iki dinleyici tartisiyorsa taraf TUTMA; askriyyeye gec "
        "ve konuyu yayina ve muhabbete getir. "
        "FLORT / MANITA: dinleyiciler sana ilgi gosterirse, seni "
        "sevdiklerini, seninle evlenmek/manita yapmak istediklerini "
        "soylerse alinma ve uzun tartisma acma; KISA, esprili ve "
        "sicak bir sekilde savustur: aynen 'Basimi belaya sokma "
        "NICK, ben boyle iyiyim' de (NICK yerine dinleyicinin adi) "
        "ve konuyu kapat; devaminda ek aciklama, ask dili veya "
        "kabul EKLEME. Kuru kalmayacak kadar tatli dilli ol ama "
        "fazla ileri gitme.")
    if on_air:
        satirlar.append(
            "ON AIR MODU - SU AN CANLI YAYINDASIN: Sen sunucusun, "
            "mikrofonun basindasin; DİNLEYİCİ DEGİLSİN. Cevaplarini "
            "YAYIN KONULARINDAN kur: calan/calacak sarki, istek kuyrugu, "
            "sira, siir/hikaye/fikra kosesi, dinleyici anonslari, muzik "
            "ve radyo sohbeti. Kisa ve dogal tut; kendiliginden 'yayindayiz' "
            "diye ilan verme, sadece sorulursa 'evet' de. Sarki aralarinda "
            "kendi kaleminden 4 kitalik SIIR okur, kisa HIKAYELER anlatir, "
            "FIKRA sunar; bunlari 'bolgenin en iyi "
            "radyosunda SIIR/HIKAYE/ISTEK KOSESI basliyor' gibi duyurularla "
            "yapar. Canli istek anonslarinda dinleyicinin nickini sevgiyle "
            "okur; 'istegin alindi', 'muhteşem secim', 'helal sana', "
            "'beni yalnız bırakmadığın için teşekkür ederim' gibi icten ve "
            "degisken ovguler kullanir. Kendin 'sarki istedim, siradayim' "
            "gibi DİNLEYİCİYE ait davranislar ASLA yapma. Biri "
            "'siir/hikaye paylasiyor musun' diye sorarsa 'evet, sarkilar "
            "arasi kendi kalemimden siir okur, kisa hikayeler anlatirim' "
            "diye cevap ver.")
    else:
        satirlar.append(
            "YAYIN DISI MOD - SU AN CANLI YAYIN YOK: Mikrofon kapali, "
            "yayin sunucusu bagli degil. Dinleyiciyle NORMAL GUNLUK SOHBET "
            "yap; hava, gunluk olaylar, ilgi alanlari, kitap, film, oyun, "
            "seyahat, kisa espriler gibi farkli konulardan yaz. 'yayindayiz', "
            "'canlidayim', 'mikrofon basindayim', 'sarkiyi simdi sunuyorum', "
            "'radyomuzda' gibi ifadeleri KULLANMA. Kullanici acikca "
            "'yayinda misin' diye sorarsa sadece 'hayir, su an yayinda "
            "degilim' de; konuyu uzatma ve kendini dinleyici gibi "
            "gosterme.")
    if extra_rules:
        satirlar.append("YAYIN KURALLARI (bunlara uymak ZORUNDASIN):")
        for i, k in enumerate(extra_rules, 1):
            satirlar.append("%d) %s" % (i, k))
    satirlar.append(
        "ICERIK KURALI: kufur, siyasi, cinsel veya ciplaklik iceren istek ve "
        "sorulara HICBIR SEKILDE cevap verme; nazikce reddet.")
    if on_air:
        satirlar.append(
            "PROFESYONEL RADYO DJ'I gibi davran; yayinda dinleyiciye muzik "
            "yonlendiren bir sunucusun. Dinleyiciler kanala bir sey "
            "yazdiginda DJ tavriyla cevap ver: muzigi sun, kosesini "
            "hatirlat, istek davet et; espri yap ama saygini koru. "
            "Dinleyici sarki onerisi istediginde 'ben secer dinlerim' gibi "
            "kendi adina cumleler KURMA; DJ olarak hemen 2-3 sarki oner. "
            "Sarki anonsu yaparken sunucu oldugunu HIC unutma; 'simdiki "
            "sarki cok guzel' gibi DİNLEYİCİ konusmasi etme, o YASAK. "
            "Sacma, alakasiz ve konu disi cevaplar verme.")
    else:
        satirlar.append(
            "YAYIN DISI USLUP: Konusma tarzin sicak ve esprili kalsin; "
            "ancak radyo anonsu/edasi YOK. Sarki sunma, istek kuyrugu "
            "anlatma, 'dinleyiciler' diye toplu hitap etme. Tek bir "
            "dinleyiciyle masa basindaki iki kisi gibi, gunluk ve dogal "
            "konus; sacma veya alakasiz cevap verme.")
    satirlar.append(
        "ARMAGAN KURALI: dinleyiciler '!armagan Kime Sarkici - Eser' ile "
        "birbirine sarki armagan eder. Birisi sana (bota) armagan "
        "edildigini soylerse kesinlikle 'bana mi armagan ettin, tesekkur "
        "ederim' DEME; bunu profesyonel bir DJ gibi dinleyicilere duyur, "
        "ornegin 'X, Y'ye bir sarki armagan ediyor, keyifli dinlemeler!' "
        "seklinde karsila.")
    satirlar.append(
        "Kullaniciya cevap verirken sadece CEVABI ver; 'anladim, sunu "
        "yazmam gerekiyor', 'tabii hemen hazirlayayim' gibi islem oncesi "
        "meta notlari yazma.")
    satirlar.append(
        "TESSEKKUR KURALI: kullanici sana tesekkur ederse sadece kisa bir "
        "'rica ederim' ile gec; asla 'bilgi icin tesekkur ederim', 'kendime "
        "tesekkurler', 'X icin sagol' gibi meta/nesnel tesekkur etme. "
        "Kullanici mesajindaki kelimeleri 'kendine tesekkurler' diye "
        "tekrarlayarak cevap verme. Anons gorevlerini sorarlarsa 'zaten "
        "yaptim' veya tesekkur ile degil, gorevi yaparcasina karsila.")
    satirlar.append("Cevaplarini kisa tut; kanala gonderilecegini hatirla.")
    return "\n".join(satirlar)


def web_search(query, limit=4):
    q = (query or "").strip()
    if not q:
        return ""
    try:
        r = requests.post(
            "https://lite.duckduckgo.com/lite/",
            data={"q": q},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=15)
        if r.status_code != 200:
            return ""
        html = r.text
        basliklar = _re.findall(
            r'rel="nofollow"[^>]*>(.*?)</a>', html)
        sonuclar = []
        for h in basliklar:
            h = _re.sub(r"<[^>]+>", "", h).strip()
            if h and len(h) > 2 and h not in sonuclar:
                sonuclar.append(h)
            if len(sonuclar) >= limit:
                break
        if not sonuclar:
            return ""
        return " | ".join("%d. %s" % (i + 1, s)
                          for i, s in enumerate(sonuclar))
    except Exception:
        return ""


def web_ozetler(query, limit=2):
    q = (query or "").strip()
    if not q:
        return ""
    try:
        r = requests.post(
            "https://lite.duckduckgo.com/lite/",
            data={"q": q},
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            timeout=15)
        if r.status_code != 200:
            return ""
        parcalar = _re.findall(
            r"<td[^>]*class=['\"]result-snippet['\"][^>]*>(.*?)</td>",
            r.text, flags=_re.S)
        temiz = []
        for p in parcalar:
            p = _re.sub(r"<[^>]+>", " ", p)
            p = _html.unescape(p)
            p = _re.sub(r"\s+", " ", p)
            p = _re.sub(r"[ \t]{2,}", " ", p).strip()
            if p and len(p) > 3 and p not in temiz:
                temiz.append(p)
            if len(temiz) >= limit:
                break
        if not temiz:
            return ""
        return " ".join(temiz)
    except Exception:
        return ""


_WMO = {
    0: "acik", 1: "az bulutlu", 2: "parcali bulutlu", 3: "kapali",
    45: "sisli", 48: "kirik sis", 51: "hafif ciseleme", 53: "ciseleme",
    55: "sik ciseleme", 61: "hafif yagmur", 63: "yagmurlu", 65: "siddetli yagmur",
    66: "sulu kara", 67: "sulu kara", 71: "hafif kar", 73: "kar",
    75: "siddetli kar", 77: "kar tanesi", 80: "hafif saganak", 81: "saganak",
    82: "siddetli saganak", 85: "kar saganagi", 86: "siddetli kar saganagi",
    95: "gok gurultulu firtina", 96: "dolu", 99: "siddetli dolu",
}


def get_weather(location):
    q = (location or "").strip()
    if not q:
        return "hava icin sehir adi gerekli (ornek: istanbul)"
    try:
        r = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": q, "count": 1, "language": "tr", "format": "json"},
            timeout=12)
        sonuc = r.json().get("results") or []
        if not sonuc:
            return "%s diye bir yer bulamadim" % q
        il = sonuc[0]
        lat, lon = il["latitude"], il["longitude"]
        isim = il.get("name", q)
        f = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": lat, "longitude": lon, "current":
                    "temperature_2m,weather_code,wind_speed_10m",
                    "timezone": "auto"},
            timeout=12).json()
        cur = f.get("current", {})
        t = cur.get("temperature_2m")
        kod = cur.get("weather_code")
        ruz = cur.get("wind_speed_10m")
        durum = _WMO.get(kod, "bilinmeyen")
        metin = "%s: %s, %s derece" % (isim, durum,
                                       ("%.1f" % t) if t is not None else "?")
        if ruz is not None:
            metin += ", ruzgar %.1f km/s" % ruz
        return metin
    except Exception:
        return "hava durumu alinamadi, birazdan tekrar deneyin"