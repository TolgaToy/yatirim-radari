# YATIRIM RADARI - Telegram botu (Claude kullanmaz)
# GitHub Actions her saat bir kez çalıştırır. Token ve e-posta GitHub "Secrets" bölümünden gelir, buraya yazma.
import html, json, os, re, statistics, subprocess, sys, time
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
import yfinance as yf

# ================== AYARLAR ==================
HABER_YOK_MESAJI = False          # True: haber olmayan saatlerde de "haber yok" mesajı gelir
SADECE_ONEMLI = True              # False: önemsiz görünen bildirimler de gelir
GERI_ALIM_ALT_SINIR = 25e6        # bu tutarın (TL) altındaki günlük geri alımlar gelmez; PD/DD 1'in altındaysa sınır 5 milyon
CIRO_ALT_SINIR = 1                # cironun %1'inden küçük sözleşmeler gelmez
ESIK = {"Kripto": 5, "Emtia": 3, "Döviz": 1, "Endeks": 2, "Faiz": 3}   # günlük % hareket eşiği
# =============================================

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
SEC_EPOSTA = os.environ.get("SEC_EPOSTA", "").strip()      # SEC, istek atanın e-postasını istiyor
TSI = ZoneInfo("Europe/Istanbul")
DURUM = Path(__file__).with_name("radar_durum.json")
KAP = "https://www.kap.org.tr"
NASDAQ = """ADBE AMD ABNB GOOGL AMZN AEP AMGN ADI ANT AAPL AMAT APP ARM ASML ALAB ADSK ADP AXON BKR BKNG
AVGO CDNS CTAS CSCO CCEP CMCSA CEG CPRT COST CRWD CSX DDOG FANG DASH EXC FAST FER FTNT GEHC GM GILD HLT HONA
HON IDXX INTC INTU ISRG KDP KMB KLAC LRCX LIN LITE MAR MRVL MDLN MELI META MU MSFT MRNA MDLZ MPWR MNST NBIS
NFLX NVDA NXPI ORLY PCAR PLTR PANW PAYX PYPL PDD PEP QCOM REGN RKLB ROP ROST SNDK STX SHOP SPCX SBUX MSTR SNPS
TMUS TTWO TER TSLA TXN TRI VRTX WMT WDC WDAY XEL""".split()
VARLIK = {
    "Kripto": {"Bitcoin": "BTC-USD", "Ethereum": "ETH-USD", "Solana": "SOL-USD", "BNB": "BNB-USD", "XRP": "XRP-USD"},
    "Emtia": {"Altın": "GC=F", "Gümüş": "SI=F", "Platin": "PL=F", "Paladyum": "PA=F", "Brent": "BZ=F", "WTI": "CL=F",
              "Doğal gaz": "NG=F", "Bakır": "HG=F", "Buğday": "ZW=F", "Mısır": "ZC=F",
              "Alüminyum": "ALI=F", "Lityum (LIT fonu)": "LIT", "Soya": "ZS=F", "Kahve": "KC=F"},
    "Faiz": {"ABD 10 yıllık tahvil faizi": "^TNX"},
    "Döviz": {"USD/TRY": "TRY=X", "EUR/USD": "EURUSD=X", "USD/JPY": "JPY=X", "USD/CNY": "CNY=X", "Dolar endeksi": "DX-Y.NYB"},
    "Endeks": {"S&P 500": "^GSPC", "Nasdaq 100": "^NDX", "BIST 100": "XU100.IS", "DAX": "^GDAXI", "Nikkei": "^N225"}}
# Sektörler: "|" işaretinden sonrakiler endeks dışından, yalnız kıyas için okunan benzer şirketler
SEKTOR_BIST = """
Havacılık: THYAO PGSUS TAVHL | CLEBI
Savunma sanayi: ASELS ALTNY OTKAR KATMR | SDTTR ONRYT PAPIL PATEK
Banka: AKBNK GARAN ISCTR YKBNK VAKBN HALKB TSKB ALBRK | SKBNK QNBTR ICBCT
Sigorta ve emeklilik: ANSGR ANHYT TURSG | AKGRT AGESA RAYSG
Aracı kurum: ISMEN | INFO GEDIK OSMEN SKYMD A1CAP
Holding: KCHOL SAHOL AGHOL ALARK DOHOL ECZYT GLYHO BERA BINHO PAHOL BRYAT | GSDHO NTHOL POLHO
İnşaat ve taahhüt: ENKAI TKFEN GLRMK | ORGE
Gayrimenkul (GYO): EKGYO SNGYO TRGYO RGYAS | ISGYO HLGYO OZKGY AKFGY ZRGYO RYGYO
Çimento: AKCNS CIMSA OYAKC BTCIM LMKDC | NUHCM BUCIM AFYON GOLTS KONYA BSOKE
Demir çelik ve metal: EREGL ISDMR KRDMD BRSAN KCAER TCKRC SARKY | CEMTS IZMDC TUCLK
Otomotiv: FROTO TOASO TTRAK KARSN DOAS | ASUZU TMSN
Otomotiv yan sanayi: EGEEN KORDS | BRISA GOODY BFREN JANTS PARSN
Yapı malzemesi ve cam: SISE EUREN | EGSER QUAGR USAK
Elektrik üretimi: AKSEN ZOREN ODAS GWIND AKFYE CANTE ENTRA | AYDEM MAGEN BIOEN NATEN ESEN
Elektrik ve gaz dağıtımı: ENJSA AHGAZ ENERY | BASGZ
Elektrik ve güneş ekipmanı: ASTOR CWENE | EUPWR SMRTG ALFAS GESAN YEOTK KONTR
Petrol ve petrokimya: TUPRS PETKM AYGAZ | TRCAS
Kimya ve elyaf: SASA AKSA | ALKIM DYOBY
Gübre ve tarım: GUBRF HEKTS EGGUB | BAGFS TARKM
Madencilik: TRALT TRMET TRENJ CVKMD | PRKME
Telekom: TCELL TTKOM
Gıda ve içecek: CCOLA AEFES ULKER TUKAS OBAMS TABGD | PETUN TATGD PNSUT BIGCH
Perakende: BIMAS MGROS SOKM | CRFSA BIZIM GMTAS
Giyim: MAVI | VAKKO SUWEN KOTON
Dayanıklı tüketim: ARCLK VESTL | VESBE
Sağlık hizmeti: MPARK | LKMNH EGEPO
İlaç ve sağlık ürünleri: ECILC ORZAX | DEVA SELEC GENIL TRILC
Taşımacılık: RYSAS GRSEL | TLMAN HOROZ PASEU
Bilişim: ATATP ARDYZ | LOGO LINK FONET INDES ARENA KFEIN
Spor kulübü: FENER GSRAY | BJKAS TSPOR
"""
SEKTOR_NASDAQ = """
Yarı iletken: NVDA AMD AVGO QCOM TXN ADI INTC MRVL NXPI MPWR ARM ALAB | ON MCHP
Çip üretim ekipmanı: AMAT LRCX KLAC ASML TER
Bellek ve depolama: MU SNDK STX WDC | NTAP
Büyük teknoloji: AAPL MSFT GOOGL AMZN META
Ağ ve optik: CSCO LITE | ANET CIEN COHR
Yazılım: ADBE INTU ADSK WDAY ROP DDOG PLTR SNPS CDNS APP | CRM NOW ORCL
Siber güvenlik: CRWD PANW FTNT | ZS OKTA CHKP
Medya ve oyun: NFLX TTWO | EA DIS SPOT WBD
E-ticaret ve teslimat: MELI PDD SHOP DASH | EBAY UBER
Seyahat ve otel: ABNB BKNG MAR HLT | EXPE H
Ödeme: PYPL | V MA FISV GPN
İş hizmetleri: ADP PAYX CTAS TRI CPRT | VRSK
Perakende: COST WMT ROST ORLY | TGT TJX AZO
Restoran: SBUX | MCD CMG YUM
Gıda ve içecek: PEP KDP MDLZ MNST CCEP | KO KHC
Biyoteknoloji ve ilaç: AMGN GILD REGN VRTX MRNA | BIIB PFE MRK
Tıbbi cihaz ve tanı: ISRG IDXX GEHC MDLN | ABT MDT SYK
Elektrik: AEP XEL EXC CEG | DUK SO
Petrol ve gaz: FANG BKR | COP EOG SLB HAL
Sanayi: HON | MMM ETN ITW EMR
Uzay ve savunma: RKLB SPCX AXON HONA | LMT RTX NOC GD
Demiryolu: CSX | UNP NSC
Ağır taşıt: PCAR | CAT DE CMI
Sanayi dağıtımı: FAST | GWW URI
İnşaat ve altyapı: FER | J ACM PWR
Sanayi gazı ve kimya: LIN | APD ECL SHW
Otomobil: TSLA GM | F TM STLA
Telekom: TMUS CMCSA | VZ T CHTR
Bitcoin şirketi: MSTR | COIN MARA
Ev ve kişisel bakım: KMB | PG CL CHD
Bulut altyapısı: NBIS | CRWV DOCN
"""


def sektor_coz(metin):
    grup, ek = {}, []
    for satir in metin.strip().splitlines():
        ad, kodlar = satir.split(":", 1)
        endeks, _, dis = kodlar.partition("|")
        ek += dis.split()
        grup.update({k: ad for k in endeks.split() + dis.split()})
    return grup, ek


KURAL = {1: "Pay geri alımları", 2: "Bedelsiz/bedelli sermaye işlemleri", 3: "Temettüler",
         4: "Büyük anlaşma, sipariş, yatırım, ihale, satın alma", 5: "Şirket fırsatları, riskler, önemli gelişmeler",
         6: "Analist görüşleri ve hedef fiyatlar", 7: "Bebek fonlar ve büyük yatırımcı pozisyonları",
         8: "Bilanço", 9: "Faaliyet raporları ve gelecek planları", 10: "Küresel piyasalar, emtia, kripto, makro"}
NE_DEMEK = {1: "Şirket borsadan kendi hissesini alıyor. Çoğu zaman yönetimin hisseyi ucuz bulduğunu düşündürür.",
            2: "Bedelsiz: elindeki hisse sayısı artar, fiyat aynı oranda düşer. Bedelli: şirket ortaklarından para ister.",
            3: "Şirket kârının bir kısmını ortaklarına nakit dağıtıyor.",
            4: "Şirketin işini büyütebilecek anlaşma, sipariş, yatırım ya da satın alma.",
            5: "Şirketi olumlu ya da olumsuz etkileyebilecek gelişme. 🟢 fırsat, 🔴 risk olabilir.",
            6: "Aracı kurumların hisse için tahmin ettiği fiyat. Tahmindir, garanti değildir.",
            7: "Yöneticilerin, büyük yatırımcıların ve yeni kurulan fonların alımları.",
            8: "Şirketin kâr, satış ve borç rakamlarını açıkladığı rapor.",
            9: "Şirketin raporunda yazdığı rakamlar, hedefler ve gelecek planları.",
            10: "Endeks, altın, petrol, döviz, kripto ve merkez bankası haberleri."}
SEC_MADDE = {"1.01": (4, "Önemli sözleşme"), "2.01": (4, "Satın alma/elden çıkarma"), "2.02": (8, "Finansal sonuç açıklaması"),
             "1.02": (5, "Sözleşme feshi"), "1.03": (5, "İflas/kayyum"), "1.05": (5, "Siber güvenlik olayı"),
             "2.04": (5, "Borç yükümlülüğünü hızlandıran olay"), "2.05": (5, "Yeniden yapılanma maliyeti"),
             "2.06": (5, "Değer düşüklüğü"), "3.01": (5, "Kotasyon uyarısı"), "4.02": (5, "Eski finansallara güvenilmez uyarısı"),
             "5.02": (5, "Yönetim değişikliği"), "8.01": (5, "Diğer önemli olay")}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"}
BAYRAK = {"NASDAQ 100": "🇺🇸", "BIST 100": "🇹🇷"}
YONETICI_ALT_SINIR = 50000   # ABD yönetici alımlarında en düşük tutar ($)
FIRSAT_SAYISI = {"BIST 100": (7, 5, 3), "NASDAQ 100": (5, 3, 3)}   # her tür için en çok kaç şirket
FIRSAT_TURU = (("💎 UCUZ VE SAĞLAM", "Sektörüne göre ucuz, kâr ediyor, borcu yönetilebilir"),
               ("🔻 ÇOK UCUZLAMIŞ", "Kâr etmiyor olabilir; fiyatı ya da PD/DD'si çok düşmüş. Kazancı da riski de daha yüksek"),
               ("🚀 TOPARLANAN", "Kâra yeni geçmiş ya da hem satışı hem kârı hızla artıyor, üstelik sektöründen pahalı değil"))
SINIR = 15          # günlük/haftalık raporda bir başlıkta en çok kaç haber
esc = html.escape
simdi = lambda: datetime.now(TSI)


# ---------- yardımcılar ----------
def istek(method, url, **k):
    k.setdefault("headers", UA)
    hata = yavas = 0
    while True:
        try:
            r = requests.request(method, url, timeout=40, **k)
            if r.status_code == 429 and yavas < 6:     # site "yavaşla" diyor: bekle, yeniden dene
                yavas += 1
                bekle = r.headers.get("Retry-After", "")
                time.sleep(min(120, int(bekle)) + 1 if bekle.isdigit() else 20 * yavas)
                continue
            r.raise_for_status()
            return r
        except requests.RequestException:
            hata += 1
            if hata == 3 or yavas >= 6:
                raise
            time.sleep(3 * hata)


def kural_basligi(ust, k):         # her mesajın başında: nereden geldi, hangi kural, ne demek
    return f"{ust}\n📌 <b>KURAL {k}: {KURAL[k]}</b>\n💡 <i>{NE_DEMEK[k]}</i>\n🟢 olumlu  🟡 orta / dikkat  🔴 olumsuz\n━━━━━━━━━━━━━━"


def gonder(metin, baslik="", sessiz=False):   # baslik bölünen her parçada tekrarlanır; kartları (boş satırla ayrılmış blokları) ortadan bölmeden parçalar
    parcalar, simdiki = [], []
    baslik_mi = lambda b: len(b) < 170 and b.startswith(("📌", "━", "🏆", "🎯 <b>K", "⚖️ <b>A", "🚀 <b>P", "<b>", "🇹🇷", "🇺🇸")) and "haber yok" not in b
    for blok in metin.split("\n\n"):
        blok = blok.strip("\n")
        if not blok.strip():
            continue
        if len(blok) + len(baslik) > 3800:       # tek başına çok uzun blok: etiketleri atıp kısalt
            blok = esc(html.unescape(re.sub(r"<[^>]+>", "", blok)))[:3700 - len(baslik)].rsplit(" ", 1)[0] + "…"
        if simdiki and sum(len(b) + 2 for b in simdiki) + len(blok) + len(baslik) > 3800:
            kalan = []             # başlık mesajın sonunda yalnız kalmasın, sonrakine geçsin
            while len(simdiki) > 1 and baslik_mi(simdiki[-1]):
                kalan.insert(0, simdiki.pop())
            parcalar.append("\n\n".join(simdiki))
            simdiki = kalan
        simdiki.append(blok)
    for n, p in enumerate(parcalar + ["\n\n".join(simdiki)]):
        if not p:
            continue
        if baslik:
            p = baslik + ("\n<i>(devamı)</i>" if n else "") + "\n\n" + p
        for deneme in range(4):    # Telegram bağlantısı koparsa ya da "yavaşla" derse yeniden dene
            try:
                r = requests.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage", timeout=30,
                                  json={"chat_id": TELEGRAM_CHAT_ID, "text": p, "parse_mode": "HTML",
                                        "disable_web_page_preview": True, "disable_notification": sessiz or n > 0})
            except requests.RequestException as e:
                if deneme == 3:
                    raise RuntimeError(f"Telegram'a ulaşılamadı: {type(e).__name__}") from None
                time.sleep(5 * (deneme + 1))
                continue
            if r.status_code != 429:
                break
            time.sleep(min(60, r.json().get("parameters", {}).get("retry_after", 10)) + 1)
        if r.status_code != 200:
            raise RuntimeError(f"Telegram hatası {r.status_code}: {r.text[:200]}")
        time.sleep(1.1)


KARTLAR = {}                       # okunan bildirimler (önemsizse boş); raporlarda KAP'tan yeniden okunmaz


def durum_oku():
    try:
        return json.loads(DURUM.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"gorulen": [], "son": None}


def durum_yaz(d):
    d["gorulen"] = d["gorulen"][-4000:]
    d["kartlar"] = dict(list(KARTLAR.items())[-1200:])
    gecici = DURUM.with_suffix(".tmp")
    gecici.write_text(json.dumps(d), encoding="utf-8")
    gecici.replace(DURUM)


def sayi(s):                      # "1.234,56" -> 1234.56
    return float(s.replace(".", "").replace(",", "."))


def rakam(x):                     # 429.20 | 429,20 | 1.234,50 | 1,234.50
    if "," in x and "." in x:
        return float(x.replace(",", "")) if x.rfind(".") > x.rfind(",") else sayi(x)
    return float(x.replace(",", "."))


def tr(x, b=2):                    # 1126.78 -> 1.126,78
    return f"{x:,.{b}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def para(x, usd=False):            # 455,00 TL / 210,00 $
    return f"{tr(x)} {'$' if usd else 'TL'}"


def fiyat_satiri(o):
    return f"💰 Hisse fiyatı: <b>{para(o['fiyat'], o.get('usd'))}</b>" if o.get("fiyat") else ""


def yuzde(x):                      # %+33
    return f"%\u2060{x:+.0f}"     # görünmez birleştirici: satır sonunda % ile sayı ayrılmaz


def tl(x):
    for b, ad in ((1e9, "milyar"), (1e6, "milyon")):
        if abs(x) >= b:
            return f"{x / b:,.2f} {ad} TL".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{x:,.0f} TL".replace(",", ".")


def fiyat_yaz(x):                 # 98120 -> 98.120   3.456 -> 3,456
    return f"{x:,.0f}".replace(",", ".") if x >= 1000 else f"{x:.4g}".replace(".", ",")


def lot(x):
    return f"{x:,.0f}".replace(",", ".")


def info(sembol, _c={}):
    anahtar = (sembol, date.today())
    if anahtar not in _c:
        try:
            _c[anahtar] = yf.Ticker(sembol).info or {}
        except Exception:
            return {}
    return _c[anahtar]


def capraz(kaynak, hedef):
    if kaynak == hedef:
        return 1.0
    h = yf.Ticker(f"{kaynak}{hedef}=X").history(period="5d")["Close"].dropna()
    return float(h.iloc[-1])


def tcmb(kod, gun):               # (kur, tarih); tatilse önceki iş günü
    for i in range(10):
        g = gun - timedelta(days=i)
        try:
            r = requests.get(f"https://www.tcmb.gov.tr/kurlar/{g:%Y%m}/{g:%d%m%Y}.xml", headers=UA, timeout=20)
        except requests.RequestException:
            continue
        m = re.search(rf'Kod="{kod}".*?<ForexBuying>([\d.]+)', r.text, re.S) if r.status_code == 200 else None
        if m:
            return float(m[1]), g
    return None, None


# ---------- KAP ----------
def bist100(_c={}):
    if _c.get("gun") != date.today():
        t = istek("GET", KAP + "/tr/Endeksler").text.replace('\\"', '"')
        i = t.index('"code":"XU100"')
        liste = re.findall(r'"stockCode":"([^"]+)"', t[i:t.index('"explanation"', i)])
        if not 90 <= len(liste) <= 110:
            raise RuntimeError("KAP'tan BIST 100 listesi okunamadı")
        _c.update(gun=date.today(), liste=liste)
    return _c["liste"]


def kap_kural(b):
    k, oz = b["subject"] or "", (b.get("summary") or "").lower()
    if b["disclosureClass"] not in ("ODA", "FR", "DKB"):
        return None
    if k in ("Pay Alım Satım Bildirimi", "Fon Kurucusu Tarafından Yapılan Pay Alım Satım Bildirimi"):
        return 7 if b["disclosureClass"] == "ODA" else None
    if b["disclosureClass"] == "DKB" or k.startswith("Pay Dış"):
        return None
    if "Geri Al" in k:
        return 1
    if "Sermaye Art" in k or "Sermaye Azalt" in k or "Bölünme" in k:
        return 2
    if "Kar Payı" in k or "Kâr Payı" in k:
        return 3
    if any(x in k for x in ("Yeni İş İlişkisi", "İhale", "Duran Varlık", "Birleşme", "Pay Alım Teklifi")):
        return 4
    if k.startswith("Finansal Rapor"):
        return 8
    if k.startswith("Faaliyet Raporu"):
        return 9
    if k.startswith("Kredi Derece"):
        return 5
    if k == "Özel Durum Açıklaması":
        if any(x in oz for x in ("webinar", "komite", "kupon", "itfa", "sunum", "telekonferans")):
            return None
        if "geri alım" in oz:
            return 1
        if "temettü" in oz or "kar payı" in oz or "kâr payı" in oz:
            return 3
        if any(x in oz for x in ("sözleşme", "sipariş", "ihale", "yatırım", "satın al", "devral")):
            return 4
        return 5
    return None


def kap_metin(no):
    t = istek("GET", f"{KAP}/tr/api/notification/export/excel/{no}").text
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", t)
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
    return t.split("Yukarıdaki açıklamalarımızın")[0]


def aciklama(t, n=350):
    i = t.rfind(" Açıklamalar ")
    if i < 0:
        return ""
    a = re.split(r"İ[sş] ?bu açıklama|Eklenen Dökümanlar|Kamuoyuna", t[i + 13:])[0].strip()
    return a if len(a) <= n else a[:n].rsplit(" ", 1)[0] + "…"


def tarihler(t):                   # sermaye işlemi ve temettü bildirimindeki resmî tarihler
    ad = (r"Yönetim Kurulu Karar Tarihi|SPK Başvuru Tarihi|SPK Onay Tarihi|Karar Tarihi|Rüçhan Hakkı Kullanım Başlangıç Tarihi|"
          r"Rüçhan Hakkı Kullanım Bitiş Tarihi|Bedelsiz Pay Alma Hakkı Kullanım Başlangıç Tarihi|Bedelsiz Pay Dağıtım Tarihi|"
          r"Kayıt Tarihi|Ödeme Tarihi|Hak Kullanım Tarihi")
    y = []
    for a, d in re.findall(rf"({ad}) (\d\d\.\d\d\.\d{{4}})", t):
        if f"{a}: {d}" not in y:
            y.append(f"{a}: {d}")
    for tk, g in re.findall(r"(Peşin|\d+\. ?Taksit) ((?:\d\d\.\d\d\.\d{4} ?){1,4})", t):
        g = g.split()
        if len(g) == 4:            # teklif edilen, kesinleşen, ödeme, kayıt
            y.append(f"{tk}: hak kullanım {g[1]} (en geç bir önceki işlem günü almış ol), ödeme {g[2]}")
        else:
            y.append(f"{tk}: {', '.join(g)}")
    return "\n".join("📅 " + x for x in y)


RISK = ("dava", "ceza", "soruşturma", "iflas", "konkordato", "temerrüt", "yangın", "durdur", "iptal", "fesih", "feshi", "haciz", "zarar", "grev", "sel baskın", "deprem", "hasar")
FIRSAT = ("kapasite art", "yeni tesis", "yeni ürün", "ruhsat", "lisans", "patent", "üretime başla", "ihracat", "ihale kazan", "en iyi teklif", "imzalan")


def etiket(metin):                 # kelimeye bakar, yorum değildir
    m = metin.replace("İ", "i").replace("I", "ı").lower()
    r, f = [k for k in RISK if k in m], [k for k in FIRSAT if k in m]
    return "🔴 <b>RİSK OLABİLİR</b>" if r and not f else "🟢 <b>FIRSAT OLABİLİR</b>" if f and not r else "🟡 <b>TAKİP ET</b>" if r else ""


def rapor_ozeti(t, n=4):           # faaliyet raporundan rakam ve hedef içeren cümleler
    KELIME = ("hedef", "beklen", "planlan", "yatırım", "kapasite", "sipariş", "ihracat", "ar-ge", "pazar payı", "yeni ürün", "tesis", "risk")
    c = []
    for i, x in enumerate(re.split(r"(?<=[a-zçğıöşü%)])\. (?=[A-ZÇĞİÖŞÜ\d])", t)):
        k = sum(w in x.lower() for w in KELIME)
        if 60 <= len(x) <= 320 and k and re.search(r"\d", x) and re.search(r"20(2[6-9]|3\d)|milyon|milyar|%", x):
            c.append((-k, i, x.strip()))
    return "\n".join("▫️ " + esc(x) for _, _, x in sorted(sorted(c)[:n], key=lambda v: v[1]))


def buyuk_tutar(a, kod):           # metindeki en büyük tutar piyasa değerinin %2'sini geçiyor mu
    en = 0
    for x, k, p in re.findall(r"(\d[\d.]*(?:,\d+)?)\s*(milyon|milyar)?\s*(TL|Türk Lirası|ABD Doları|Amerikan Doları|USD|Avro|Euro|EUR)", a, re.I):
        try:
            en = max(en, sayi(x) * {"milyon": 1e6, "milyar": 1e9}.get(k.lower(), 1) * (1 if p.lower() in ("tl", "türk lirası") else capraz("USD", "TRY")))
        except Exception:
            continue
    return en >= 0.02 * (info(kod + ".IS").get("marketCap") or 1e18)


def baslik_kucuk(h):
    return (h["ozet"] + " " + h["konu"]).replace("İ", "i").replace("I", "ı").lower()


def rutin(h):                      # başlığından belli olan rutin bildirimler, hiç okunmadan elenir
    b = baslik_kucuk(h)
    return h["kural"] in (4, 5) and not re.search("iptali|durdur|redd", b) and bool(re.search(r"kolaylaştırılmış|tescil|sorumluluk sigortası|ruhsat|lisans genişleme|derecelendirme iptal|genel müdür yardımcısı", b))


def onemli(h, ilk, ac):            # yatırım kararını etkilemeyecek rutin bildirimleri eler
    oz, k = baslik_kucuk(h), h["kural"]
    if k == 1:
        m = re.search(r"~(\d+)~", ilk)
        return not m or int(m[1]) >= (5e6 if "⭐" in ilk else GERI_ALIM_ALT_SINIR)
    if k == 2:
        return "tescil" not in oz
    if k == 3:
        m = re.search(r"Verim: <b>%([\d,.]+)", ilk)
        return bool(ilk) and "ödenmeyecek" not in ilk and (not m or sayi(m[1]) >= 1)
    if k == 4 and "Ciroya" in ilk.replace("ciroya", "Ciroya"):
        m = re.search(r"oranı: <b>%([\d,.]+)", ilk)
        return not m or sayi(m[1]) >= CIRO_ALT_SINIR
    if k in (4, 5):
        if "derece" in oz and not re.search(r"yükselt|düşür|indir", oz + ac.lower()):
            return False
        if re.search(r"sipariş|satın al|üretim tesis|yatırım süreci|satış süreci|franchise|genel müdür(?! yardımcı)|sel baskın|yangın|deprem|hasar", oz):
            return True
        return bool(etiket(h["ozet"] + " " + ac)) or buyuk_tutar(ac, h["kod"])
    if k == 9:
        return bool(ilk)
    return True


def geri_alim(t, kod):
    d = t.split("Geri Alım İşlemlerinin Detayları")
    satir = re.findall(r"(\d\d\.\d\d\.\d{4}) ([\d.]+(?:,\d+)?) ([\d,]+) ([\d.]+(?:,\d+)?)(?= )", d[1]) if len(d) > 1 else []
    if not satir:
        return "ℹ️ Gerçekleşmiş alım tablosu yok; program ya da karar bildirimi olabilir."
    gun = max(satir, key=lambda s: datetime.strptime(s[0], "%d.%m.%Y"))[0]
    bugun = [s for s in satir if s[0] == gun]
    adet = sum(sayi(s[1]) for s in bugun)
    tutar = sum(sayi(s[1]) * sayi(s[3]) for s in bugun)
    toplam = sum(sayi(s[1]) for s in satir)
    y = [f"🛒 <b>Son alım: {lot(adet)} lot</b> ({gun})", f"💵 Fiyat: {tr(tutar / adet)} TL", f"💰 Tutar: <b>{tl(tutar)}</b>",
         f"📦 Toplam alınan: {lot(toplam)} lot", f"📈 Sermayeye oranı: %{tr(sum(sayi(s[2]) for s in satir))}"]
    m = re.search(r"Geri Alıma Konu (?:Azami )?Pay Miktarı \(Nominal TL\) ([\d.]+)", t)
    if m and sayi(m[1]) > 0:
        y.append(f"🎯 Programın %{tr(100 * toplam / sayi(m[1]), 1)}'i kullanıldı")
    pb = oranlar(kod + ".IS").get("pd")
    if pb and 0 < pb < 1:
        y.append(f"⭐ <b>GERİ ALIM + PD/DD 1'İN ALTINDA ({tr(pb)})</b>")
    return f"~{int(tutar)}~" + "\n".join(y)


def sozlesme(t, kod, gun):
    if "Kişinin Niteliği Müşteri" not in t:
        return ""
    a = t[t.rfind(" Açıklamalar "):]
    bul = re.findall(r"(\d[\d.]*(?:,\d+)?)\s*(milyon|milyar)?\s*(TL|Türk Lirası|ABD Doları|Amerikan Doları|USD|Avro|Euro|EUR)", a, re.I)
    tutarlar = {(sayi(s) * {"milyon": 1e6, "milyar": 1e9}.get(k.lower(), 1), p) for s, k, p in bul}
    if len(tutarlar) != 1:
        return "📐 Ciroya oranı: hesaplanamadı"
    tutar, brm = tutarlar.pop()
    brm = "TRY" if brm.lower() in ("tl", "türk lirası") else "EUR" if brm.lower() in ("avro", "euro", "eur") else "USD"
    kur, kg = (1, None) if brm == "TRY" else tcmb(brm, gun)
    y = [f"💰 Tutar: <b>{tl(tutar * kur)}</b>"] if kur else []
    if kg:
        y.append(f"💱 TCMB {brm} kuru: {tr(kur, 4)} ({kg:%d.%m.%Y})")
    i = info(kod + ".IS")
    try:
        o = 100 * tutar * kur / (i["totalRevenue"] * capraz(i.get("financialCurrency", "TRY"), "TRY"))
        y.append(f"{'🔥' if o >= 10 else '📐'} 12 aylık ciroya oranı: <b>%{tr(o)}</b>" + (" <b>BÜYÜK ANLAŞMA</b>" if o >= 10 else ""))
    except Exception:
        y.append("📐 Ciroya oranı: hesaplanamadı")
    return "\n".join(y)


def temettu(t, kod):
    bas = t.split("Pay Olarak Kar Payı")[0]
    m = re.search(r"[A-Z]{2}[A-Z0-9]{9}\d ([\d.,]+) ([\d.,]+) ([\d.,]+) ([\d.,]+) ([\d.,]+)", bas)
    if "Ödenmeyecek" in bas or not m:
        return "ℹ️ Nakit temettü ödenmeyecek" if "Ödenmeyecek" in bas else ""
    net, f = sayi(m[4]), info(kod + ".IS").get("currentPrice")
    y = f"💵 Hisse başı net: <b>{tr(net, 4)} TL</b>"
    if f:
        v = 100 * net / f
        y += f"\n{'🔥' if v >= 5 else '📈'} Verim: <b>%{tr(v)}</b> (fiyat {tr(f)} TL)"
    return y


def kap_haber(bas, bit):
    liste, haberler, g = set(bist100()), [], bas
    while g <= bit:                # KAP sorgu başına en çok 2000 kayıt verir, gün gün çekiyoruz
        govde = {"fromDate": str(g), "toDate": str(g), "disclosureClass": "", "subjectList": [], "mkkMemberOidList": [],
                 "inactiveMkkMemberOidList": [], "bdkMemberOidList": [], "fromSrc": False, "disclosureIndexList": []}
        for b in istek("POST", KAP + "/tr/api/disclosure/members/byCriteria", json=govde).json():
            k = kap_kural(b)
            kodlar = lambda a: [c for c in re.split(r"[,\s;]+", b.get(a) or "") if c in liste]
            kod = kodlar("stockCodes") or (kodlar("relatedStocks") if k in (4, 5, 7) else [])
            if k and kod:
                haberler.append({"id": f"K{b['disclosureIndex']}", "no": b["disclosureIndex"], "kural": k, "kod": kod[0],
                                 "zaman": datetime.strptime(b["publishDate"], "%d.%m.%Y %H:%M:%S").replace(tzinfo=TSI),
                                 "konu": b["subject"], "ozet": (b.get("summary") or "").strip()})
        g += timedelta(days=1)
        time.sleep(0.5)
    return haberler


def kap_yaz(h):
    y = []
    if h["kural"] in (1, 2, 3, 4, 5, 7, 9):
        try:
            t = kap_metin(h["no"])
            ac = aciklama(t)
            alinti = f"<blockquote expandable>{esc(ac)}</blockquote>" if ac else ""
            if h["kural"] == 1:
                y = [geri_alim(t, h["kod"])]
            elif h["kural"] == 3:
                y = [temettu(t, h["kod"]), tarihler(t), alinti]
            elif h["kural"] == 9:
                y = [rapor_ozeti(t)]
            elif h["kural"] == 4:
                y = [sozlesme(t, h["kod"], h["zaman"].date()), etiket(h["ozet"] + " " + ac), alinti]
            else:
                y = [tarihler(t) if h["kural"] == 2 else "", etiket(h["ozet"] + " " + ac) if h["kural"] == 5 else "", alinti]
            if SADECE_ONEMLI and not onemli(h, y[0], ac):
                time.sleep(3)
                return ""
            y[0] = re.sub(r"^~\d+~", "", y[0])
        except Exception as e:
            print("Ayrıntı okunamadı:", h["id"], e)
            h["hata"] = True
        time.sleep(3)            # KAP hız sınırı
    baslik = h["ozet"] if len(h["ozet"]) > 3 and h["ozet"] != h["konu"] else h["konu"]
    return "\n".join([f"🏢 <b>{h['kod']}</b>", f"📰 <b>{esc(baslik)}</b>",
                      f"🕐 {h['zaman']:%d.%m.%Y %H:%M} · <a href=\"{KAP}/tr/Bildirim/{h['no']}\">KAP</a>"] + [x for x in y if x])


def oran_metni(o):                 # her oran ayrı satırda; 🟢 iyi 🟡 orta 🔴 zayıf
    usd, p, f = o.get("usd"), [], o.get("fiyat")
    if o.get("grup"):
        n = max(o.get("fk_n") or 0, o.get("pd_n") or 0)
        p.append(f"🏷️ Sektör: <b>{o['grup']}</b> ({n} şirketle kıyaslandı)" if n >= 2 else f"🏷️ Sektör: <b>{o['grup']}</b> (kıyas için yeterli şirket yok)")
    for ad, et, b in (("fk", "F/K", 1), ("pd", "PD/DD", 2)):
        x, m = o.get(ad), o.get(ad + "_m")
        if x is not None:
            renk = "🔴" if x <= 0 else "⚪" if not m else "🟢" if x < 0.95 * m else "🟡" if x <= 1.05 * m else "🔴"
            p.append(f"{renk} {et}: <b>{tr(x, b) if x > 0 else 'negatif'}</b>" + (f" (sektör {tr(m, b)})" if m else ""))
    if o.get("pio") is not None:
        p.append(f"{'🟢' if o['pio'] >= 7 else '🟡' if o['pio'] >= 4 else '🔴'} Piotroski: <b>{o['pio']}/9</b>")
    if o.get("hdf"):
        ort, _, _, n, y = o["hdf"][:5]
        p.append(f"{'🟢' if y >= 30 and n >= 3 else '🔴' if y < 0 else '🟡'} Kurum hedefi: <b>{para(ort, usd)} ({yuzde(y)})</b> · {n} kurum")
    if o.get("adil") and o["adil"][1] <= 1.5 * o["adil"][0]:     # geniş aralık yanıltır, gösterme
        a, b = o["adil"][:2]
        renk = "⚪" if not f else "🟢" if f < a else "🔴" if f > b else "🟡"
        p.append(f"{renk} Adil değer: {tr(a)} - {para(b, usd)}")
    return "\n".join(p)


def indirim(o):                    # kendi sektörüne göre ucuzluk: 0,60 = sektörün %40 altında; kıyas yoksa None
    r = [o[a] / o[a + "_m"] for a in ("fk", "pd") if (o.get(a) or 0) > 0 and o.get(a + "_m")]
    if len(r) == 2:
        return (r[0] * r[1]) ** 0.5
    return r[0] * 1.15 if r else None      # tek ölçüt varsa daha temkinli


def saglam(o):                     # ucuz ama bozuk şirketleri eler
    a, b = o.get("kar_q", (None, None))
    if (o.get("fk") or 0) < 2 or o.get("supheli") or (a is not None and a <= 0):
        return False               # zarar ediyor ya da kâr verisi şüpheli
    if not o["fin"] and ((o.get("kald") or 0) > 70 or (o.get("nbf") or 0) > 4):
        return False               # borcu yüksek
    if o.get("pio") is not None:
        return o["pio"] >= 6
    return bool(a and b and a > b) or o["puan"] >= 0.6


def firsat_puani(o):
    h = o.get("hdf") or [0, 0, 0, 0, 0]
    hedef = h[4] if h[3] >= 3 else None
    if indirim(o) is None or indirim(o) > 0.8 or not saglam(o) or (hedef is not None and hedef < 15):
        return None
    return (45 * (1 - indirim(o)) + 20 * (o["pio"] / 9 if o.get("pio") is not None else 0.6)
            + 20 * min(hedef or 0, 100) / 100 + 15 * o["puan"])


def dip_puani(o):                  # kâr şartı yok: defter değerine göre çok ucuz ya da sert düşmüş
    if (o.get("pd") or 0) <= 0 or not o.get("pd_m"):
        return None                # özkaynağı eksiye düşmüş şirket ucuz sayılmaz
    r, d = o["pd"] / o["pd_m"], o.get("dusus") or 0
    d = 0 if d > 85 else d         # bu kadar düşüş çoğunlukla bölünme kaynaklı veri hatasıdır
    if not (r <= 0.55 or (d >= 45 and r < 0.9)):
        return None
    return 60 * (1 - r) + 0.6 * d


def toparlanma_puani(o):           # tek başına kâr dönüşü ya da hızlı büyüme
    (a, b), (s0, s1) = o.get("kar_q", (None, None)), o.get("satis", (None, None))
    if a is None or b is None or a <= 0 or indirim(o) is None or indirim(o) > 1 or o.get("supheli"):
        return None
    buyume = 100 * (s0 / s1 - 1) if s0 and s1 and s1 > 0 else None
    if b < 0:
        puan = 60
    elif b > 0 and a / b >= 1.5 and (o["fin"] or (buyume or 0) >= (40 if not o["usd"] else 15)):
        puan = min(50, 20 * (a / b - 1))
    else:
        return None
    return puan + min(max(buyume or 0, 0), 100) / 4 + 30 * (1 - indirim(o))


def firsat_yorumu(o, tur):         # rakamlardan kurallarla üretilen kısa yorum; yapay zekâ çağrısı yok
    a, b = o.get("kar_q", (None, None))
    artis = a / b if a and b and b > 0 else None
    borclu = not o["fin"] and ((o.get("kald") or 0) > 70 or (o.get("nbf") or 0) > 4)
    if tur == 0:
        if artis and artis > 4:
            m = "Ucuz görünmesinin sebebi kârın bir anda sıçraması olabilir. Kâr bu seviyede kalmazsa ucuzluk da kalmaz."
        elif artis and artis < 0.9:
            m = "Hisse ucuz ama kârı düşüyor. Ucuzluğun sebebi bu olabilir; düşüş geçiciyse fırsat, kalıcıysa tuzaktır."
        elif artis and artis > 1.2:
            m = "Hem ucuz hem kârı büyüyor. Listedeki en dengeli görünümlerden biri."
        else:
            m = "Ucuzluğunu kârı ve mali yapısı destekliyor, ama kârda belirgin bir hızlanma görünmüyor."
    elif tur == 1:
        zararda = (o.get("fk") or 0) < 0 or (a is not None and a < 0)
        if zararda and borclu:
            m = "Hem zararda hem borçlu. Dönerse çok kazandırabilir ama bu grubun en risklisi; sermaye artırımı ihtimali de var."
        elif zararda and a is not None and a > 0:
            m = "Yıl zararda ama son çeyrek kârda. Toparlanma başlamış olabilir, sonraki bilanço bunu gösterir."
        elif zararda and a and b and b < 0 and a > b:
            m = "Hâlâ zararda ama zarar küçülüyor. Dönüşün ilk işareti olabilir, henüz kesin değil."
        elif zararda:
            m = "Çok ucuzlamış ama toparlanma işareti henüz yok. Zarar sürerse daha da ucuzlayabilir."
        elif 0 < (o.get("fk") or 0) < 2 or o.get("supheli"):
            m = "Kârı tek seferlik bir gelirden geliyor olabilir. O gelir çıkarılınca hâlâ ucuz mu, ona bakmak gerekir."
        elif borclu:
            m = "Kâr ediyor ama borcu yüksek. Ucuz kalmasının sebebi büyük ihtimalle borç."
        else:
            m = "Kâr ettiği hâlde çok ucuz kalmış. Piyasanın neyden çekindiğini bulmak gerekir."
    else:
        m = ("Kâra dönüş çok yeni. Tek çeyrek yetmez, sonraki bilanço da kârlı gelirse dönüş kalıcı sayılır." if b is not None and b < 0
             else "Satış ve kâr birlikte büyüyor, fiyat ise sektörüne göre hâlâ pahalı değil. Büyüme sürerse ilgi çekebilir.")
    yakin = [g for g, ne in o.get("takvim", []) if g and ne == "bilanço" and 0 <= (g - simdi().date()).days <= 14]
    return m + (f" Bilançosu yakın ({yakin[0]:%d.%m}), sert hareket edebilir." if yakin else "")


def haber_rengi(k, govde):         # 🟢 olumlu, 🟡 orta ya da belirsiz, 🔴 olumsuz; ölçülen satırlar da boyanır
    def boya(desen, iyi, orta):
        nonlocal govde, renk
        m = re.search(r"(?m)^\S+ (" + desen + r"%([\d,.]+))", govde)
        if m:
            renk = "🟢" if sayi(m[2]) >= iyi else "🟡" if sayi(m[2]) >= orta else "🔴"
            govde = govde[:m.start()] + renk + " " + m[1] + govde[m.end():]
    kucuk, renk = re.sub(r"<[^>]+>", "", govde).replace("İ", "i").replace("I", "ı").lower(), "🟡"
    if k == 1:
        boya("Sermayeye oranı: ", 1, 0)
        if "⭐" in govde:
            renk = "🟢"
    elif k == 2:
        renk = "🟢" if "bedelsiz" in kucuk and "bedelli" not in kucuk else "🔴" if "bedelli" in kucuk and "bedelsiz" not in kucuk else "🟡"
    elif k == 3:
        boya("Verim: <b>", 5, 0)
    elif k == 4:
        boya("12 aylık ciroya oranı: <b>", 3, 0)
        if "ciroya oranı: <b>" not in govde and "FIRSAT OLAB" in govde:
            renk = "🟢"
    elif k == 7:
        renk = "🟢" if re.search(r"yönetici kendi hissesini aldı|alış|pay alım", kucuk) else "🔴" if re.search(r"satış|pay satım", kucuk) else "🟡"
    if "RİSK OLAB" in govde:
        renk = "🔴"
    elif k == 5 and "FIRSAT OLAB" in govde:
        renk = "🟢"
    return govde.replace("🏢", renk + " 🏢", 1) if "🏢" in govde else f"{renk} {govde}"


def haber_yorumu(k, govde, o):     # haberin büyüklüğü + şirketin durumu
    oku = lambda d: (lambda m: sayi(m[1]) if m else None)(re.search(d, govde))
    y = []
    if k == 1:
        x = oku(r"Sermayeye oranı: %([\d,.]+)")
        if x is not None:
            y.append("Toplam alım şirketin boyutuna göre ciddi, hisseye destek olabilir." if x >= 1 else "Toplam alım henüz küçük, fiyata etkisi sınırlı kalabilir.")
    elif k == 3:
        x = oku(r"Verim: <b>%([\d,.]+)")
        if x is not None:
            y.append("Temettü verimi yüksek." if x >= 5 else "Temettü verimi düşük, tek başına alım sebebi olmaz." if x < 2 else "Temettü verimi orta düzeyde.")
    elif k == 4:
        x = oku(r"ciroya oranı: <b>%([\d,.]+)")
        if x is not None:
            y.append("Şirketin boyutuna göre büyük iş; kâra katkısı sonraki bilançolarda görülür." if x >= 10
                     else "Şirkete orta düzeyde katkı sağlayabilir." if x >= 3 else "Olumlu ama şirketin boyutuna göre küçük.")
        elif "Ciroya oranı" in govde:
            y.append("Tutar belli olmadığı için etkisi ölçülemedi.")
    elif k == 5 and "RİSK" in govde:
        y.append("Kısa vadede baskı yaratabilir; tutarı ve sonucu önemli.")
    elif k == 7 and "YÖNETİCİ" in govde:
        y.append("Şirketi içeriden bilen biri kendi parasını koymuş; olumlu işaret, ama kesinlik değil.")
    x, fk = indirim(o), o.get("fk")
    durum = "" if x is None else "sektörüne göre ucuz" if x <= 0.8 else "sektörüne göre pahalı" if x >= 1.25 else "sektörüyle benzer fiyatta"
    if fk is not None and fk < 0:
        y.append(f"Hisse {durum} ama şirket zarar ediyor." if "ucuz" in durum else "Şirket şu an zarar ediyor" + (f", üstelik hisse {durum}." if "pahalı" in durum else "."))
    elif durum:
        pio = o.get("pio")
        ek = ("" if pio is None else ", mali yapısı da sağlam" if pio >= 7 else ", ama mali yapısı zayıf" if pio <= 4 else "") if "ucuz" in durum else ""
        y.append(f"Hisse {durum}{ek}.")
    return "🧠 <b>Yorum:</b> " + " ".join(y) if y else ""


def firsat_karti(o, sira, yeni, tur=0):
    usd, arti, eksi = o["usd"], [], []
    for a, et, b in (("fk", "F/K", 1), ("pd", "PD/DD", 2)):
        x, m = o.get(a), o.get(a + "_m")
        if x and m and x > 0:
            fark = 100 * (x / m - 1)
            (arti if fark < 0 else eksi).append(("🔴 " if fark > 25 else "🟡 " if fark > -20 else "") + f"{et} <b>{tr(x, b)}</b>, sektörü {tr(m, b)} (%{abs(fark):.0f} {'ucuz' if fark < 0 else 'pahalı'})")
    if o.get("pio") is not None:
        (arti if o["pio"] >= 5 else eksi).append(("🟢" if o["pio"] >= 7 else "🟡" if o["pio"] >= 5 else "🔴") + f" Piotroski <b>{o['pio']}/9</b>" + ("" if o["pio"] >= 5 else " (zayıf)"))
    if 20 <= (o.get("dusus") or 0) <= 85:
        arti.append(f"Son 1 yılın zirvesinden <b>%{o['dusus']:.0f} aşağıda</b>")
    if (o.get("fk") or 0) < 0:
        eksi.append("🔴 <b>Son 12 ayda zarar etti</b>")
    elif 0 < (o.get("fk") or 0) < 2 or o.get("supheli"):
        eksi.append("Kârı olağandışı yüksek görünüyor, tek seferlik gelir olabilir")
    if not o["fin"] and (o.get("kald") or 0) > 70:
        eksi.append(f"🔴 Borcu yüksek: varlıklarının %{o['kald']:.0f}'i borç")
    a, b = o.get("kar_q", (None, None))
    if a and b and a > 0 and b > 0:
        fark = 100 * (a / b - 1)
        (arti if fark > 0 else eksi).append(("🔴 " if fark < -20 else "🟡 " if fark < 10 else "") + f"Son çeyrek kârı geçen yıla göre <b>{yuzde(fark)}</b>" + ("" if usd else " (enflasyon düşülmedi)"))
        if fark > 300:
            eksi.append("Kâr olağanüstü sıçramış, geçici olabilir; F/K bu yüzden düşük görünebilir")
    elif a and b and a > 0 > b:
        arti.append("Geçen yılın aynı çeyreğinde zarardaydı, <b>kâra geçti</b>")
    elif a and b and a < 0 < b:
        eksi.append("🔴 Geçen yılın aynı çeyreğinde kârdaydı, <b>zarara geçti</b>")
    if a and b and a < 0 and b < 0:
        (arti if a > b else eksi).append(("🟡" if a > b else "🔴") + " Son çeyrek zararı geçen yıla göre " + ("azaldı" if a > b else "arttı"))
    h = o.get("hdf")
    if h:
        (arti if h[4] > 0 else eksi).append(("🔴 " if h[4] <= 0 else "🟡 " if h[4] < 30 else "") + f"{h[3]} kurumun ortalama hedefi <b>{para(h[0], usd)} ({yuzde(h[4])})</b>")
        if h[3] < 3:
            eksi.append("Hedef veren kurum az")
    else:
        eksi.append("Hedef fiyat veren kurum bulunamadı")
    if o.get("pot") and o["pot"] > o["fiyat"]:
        arti.append(f"Excel potansiyeli <b>{para(o['pot'])} ({yuzde(100 * (o['pot'] / o['fiyat'] - 1))})</b>")
    if (o.get("nbf") or 0) < 0:
        arti.append("Kasasındaki nakit borcundan fazla")
    elif (o.get("nbf") or 0) > 2.5:
        eksi.append(("🔴 " if o["nbf"] > 4 else "") + f"Net borç/FAVÖK {tr(o['nbf'], 1)}")
    v = o.get("satis", (None, None))
    if (simdi().date() - o["bil"].date() if hasattr(o["bil"], "date") else simdi().date() - o["bil"]).days > 150:
        eksi.append(f"Bulunan son bilanço {o['bil']:%m/%Y}, yenisi henüz kaynakta yok")
    if None not in v and v[0] < v[1]:
        eksi.append("Son çeyrek satışları geçen yılın altında")
    arti = [x if x[0] in "🟢🟡" else "🟢 " + x for x in arti]
    eksi = sorted((x if x[0] in "🟡🔴" else "🟡 " + x for x in eksi), key=lambda x: x[0] != "🔴")
    kirmizi = sum(x[0] == "🔴" for x in eksi)
    genel = "🟢" if not kirmizi else "🟡" if kirmizi < 3 else "🔴"
    return (f"{sira}. {genel} <b>{o['kod']}</b> · {o['grup']}{' 🆕' if yeni else ''}\n{fiyat_satiri(o)}\n✅ <b>Neden öne çıkıyor?</b>\n" + "\n".join(arti)
            + ("\n⚠️ <b>Dikkat</b>\n" + "\n".join(eksi) if eksi else "") + f"\n🧠 <b>Yorum:</b> {firsat_yorumu(o, tur)}\n📅 Bilanço: {o['bil']:%m/%Y}")


def haber_yaz(h):                  # haberin altına güncel fiyatı ve son bilanço taramasındaki oranları ekler
    govde = h.get("metin")
    if not govde:
        govde = KARTLAR[h["id"]] if h["id"] in KARTLAR else "" if SADECE_ONEMLI and rutin(h) else kap_yaz(h)
        if not h.get("hata"):
            KARTLAR[h["id"]] = govde
    if not govde:                  # önemsiz bildirim
        return ""
    kayit = durum_oku().get("oran") or {}
    o = dict(kayit.get("sirket", {}).get(h["kod"]) or {})
    usd = h["kod"] in NASDAQ
    i, eski = info(h["kod"] + ("" if usd else ".IS")), o.get("fiyat")
    yeni, canli_mi = i.get("currentPrice"), False
    if yeni:
        o.update(fiyat=yeni, usd=usd)
        canli_mi = True
        if o.get("hdf") and eski and 0.5 < yeni / eski < 2:    # hedef farkını güncel fiyata göre yenile
            o["hdf"] = [*o["hdf"][:4], round(100 * (o["hdf"][0] / yeni - 1), 1)]
    ust, oran = fiyat_satiri(o), oran_metni(o)
    yildiz = "⭐ <b>FIRSAT LİSTENDEKİ ŞİRKET</b>\n" if h["kod"] in (durum_oku().get("firsat") or {}) else ""
    yorum = haber_yorumu(h["kural"], govde, o)
    govde = haber_rengi(h["kural"], govde)
    return (yildiz + govde + (f"\n{ust}" + ("" if canli_mi else f" ({kayit.get('tarih')})") if ust else "") + (f"\n{yorum}" if yorum else "")
            + (f"\n<blockquote expandable><b>📊 Şirket karnesi</b> ({kayit['tarih']})\n{oran}</blockquote>" if oran and kayit.get("tarih") else ""))


# ---------- SEC ----------
AYLAR = dict(zip("January February March April May June July August September October November December".split(),
                 "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()))


def sec_oku(t):                    # 8-K metninden geri alım, temettü, bölünme -> (kural, Türkçe açıklama)
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style|ix:header).*?</\1>", " ", t))))
    gun = lambda ad: next((f"{int(m[2])} {AYLAR[m[1]]} {m[3]}" for m in [re.search(ad + r"[^.]{0,60}?(" + "|".join(AYLAR) + r") (\d{1,2}), (\d{4})", t)] if m), None)
    m = re.search(r"(\w+)-for-(\w+)[^.]{0,60}(?:stock|share) split", t, re.I)
    if m:
        return 2, f"Hisse bölünmesi ({esc(m[1])}-for-{esc(m[2])})"
    m = re.search(r"dividend[^.]{0,120}?\$ ?(\d*\.\d+) per (?:common )?share|\$ ?(\d*\.\d+) per (?:common )?share[^.]{0,80}dividend", t, re.I)
    if m:
        y = f"Temettü: hisse başı {m[1] or m[2]} $ (brüt)"
        for ad, et in (("payable", "ödeme"), ("of record", "kayıt tarihi")):
            y += f", {et} {gun(ad)}" if gun(ad) else ""
        return 3, y
    m = (re.search(r"authoriz(?:[^.]|\.\d){0,200}?(?:repurchase|buyback)(?:[^.]|\.\d){0,200}", t, re.I)
         or re.search(r"(?:share|stock) (?:repurchase|buyback)(?:[^.]|\.\d){0,150}?authoriz(?:[^.]|\.\d){0,150}", t, re.I))
    if m and re.search(r"share|common stock", m[0], re.I):
        d = re.search(r"\$ ?([\d.,]+) (billion|million)", m[0])
        return 1, "Geri alım programı kararı (gerçekleşmiş alım değil)" + (f": {d[1]} {'milyar' if d[2] == 'billion' else 'milyon'} $" if d else "")
    return None


def yonetici_alimi(x, cik):        # Form 4: yöneticinin kendi parasıyla borsadan yaptığı alım (işlem kodu P)
    al_ = lambda e, t: html.unescape((re.search(rf"(?s)<{e}>\s*(?:<value>)?\s*([^<]*)", t) or ["", ""])[1]).strip()
    if int(al_("issuerCik", x) or 0) != cik:       # şirketin başka bir şirkette yaptığı işlem
        return None
    adet = tutar = 0
    for t in re.findall(r"(?s)<nonDerivativeTransaction>.*?</nonDerivativeTransaction>", x):
        try:
            if al_("transactionCode", t) == "P" and al_("transactionAcquiredDisposedCode", t) == "A":
                a, f = float(al_("transactionShares", t)), float(al_("transactionPricePerShare", t))
                adet, tutar = adet + a, tutar + a * f
        except ValueError:
            continue
    if tutar < YONETICI_ALT_SINIR:
        return None
    evet = lambda e: al_(e, x).lower() in ("1", "true")
    un = al_("officerTitle", x)
    un = ("CEO (genel müdür)" if re.search(r"chief executive|\bCEO\b", un, re.I) else "CFO (mali işler başkanı)" if re.search(r"chief financial|\bCFO\b", un, re.I)
          else un if evet("isOfficer") and un else "Yönetim kurulu üyesi" if evet("isDirector") else "%10 üzeri ortak" if evet("isTenPercentOwner") else "Yönetici")
    return (f"{'🔥' if tutar >= 1e6 else '🟢'} <b>YÖNETİCİ KENDİ HİSSESİNİ ALDI</b>\n👤 {esc(al_('rptOwnerName', x).title())} · {esc(un)}\n"
            f"💵 Tutar: <b>{tr(tutar / 1e6) + ' milyon $' if tutar >= 1e6 else lot(tutar) + ' $'}</b>\n📦 {lot(adet)} hisse, ortalama {para(tutar / adet, True)}"
            + ("\nℹ️ Önceden planlanmış işlem (10b5-1)" if evet("aff10b5One") else ""))


def sec_haber(bas, bit, _c={}):
    H = {"User-Agent": f"YatirimRadari {SEC_EPOSTA}"}
    if not _c:
        _c.update({v["ticker"]: v["cik_str"] for v in
                   istek("GET", "https://www.sec.gov/files/company_tickers.json", headers=H).json().values()})
    haberler, eksik = [], []
    for s in NASDAQ:
        try:
            cik = _c[s]
            r = istek("GET", f"https://data.sec.gov/submissions/CIK{cik:010d}.json", headers=H).json()["filings"]["recent"]
        except Exception:
            eksik.append(s)
            continue
        for i, form in enumerate(r["form"]):
            z = datetime.fromisoformat(r["acceptanceDateTime"][i].replace("Z", "+00:00")).astimezone(TSI)
            if z.date() < bas:
                break
            if z.date() > bit:
                continue
            m = [SEC_MADDE[x] for x in r["items"][i].split(",") if x in SEC_MADDE]
            no, ic = r["accessionNumber"][i], None
            belge = f"https://www.sec.gov/Archives/edgar/data/{cik}/{no.replace('-', '')}/{r['primaryDocument'][i]}"
            if form.startswith("8-K") and re.search(r"[78]\.01", r["items"][i]):
                try:
                    ic = sec_oku(istek("GET", belge, headers=H).text)
                except Exception as e:
                    print("8-K okunamadı:", s, e)
            if form == "4":
                try:
                    alim = yonetici_alimi(istek("GET", re.sub(r"/xsl[^/]+/", "/", belge), headers=H).text, cik)
                    time.sleep(0.12)
                except Exception as e:
                    print("Form 4 okunamadı:", s, e)
                    alim = None
                if alim:
                    haberler.append({"id": "S" + no, "kural": 7, "kod": s, "zaman": z, "metin":
                                     f"🏢 <b>{s}</b>\n{alim}\n🕐 {z:%d.%m.%Y %H:%M} · <a href=\"{belge}\">SEC</a>"})
                continue
            if SADECE_ONEMLI and not ic:
                maddeler = {x for x in r["items"][i].split(",") if x in SEC_MADDE} - {"8.01"}
                if form == "10-Q" or (form.startswith("8-K") and not maddeler):
                    continue       # 10-Q'nun haberi sonuç açıklamasında zaten gelir; 8.01 tek başına belirsiz
                if maddeler == {"5.02"} or form == "6-K":
                    try:
                        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", istek("GET", belge, headers=H).text)))
                    except Exception:
                        t = None
                    ust_duzey = r"Chief (?:Executive|Financial) Officer"
                    olay = r"(?:appoint|resign|retire|step(?:s|ped)? down|succe|terminat|depart)"
                    if t is not None and form == "6-K":
                        if not re.search(r"(?:quarter|half[- ]year|annual|financial) results", t, re.I):
                            continue
                        ic = (8, "Finansal sonuç açıklaması")
                    elif t is not None and not re.search(rf"{olay}[^.]{{0,150}}{ust_duzey}|{ust_duzey}[^.]{{0,150}}{olay}", t, re.I):
                        continue   # CEO ya da CFO değişmiyorsa rutin
                    elif t is not None:
                        ic = (5, "CEO ya da CFO değişikliği")
            if ic:
                kural, ad = ic
            elif form.startswith("8-K") and m:
                kural, ad = m[0][0], " + ".join(x[1] for x in m)
            elif form in ("10-Q", "10-K", "20-F"):
                kural, ad = (8, "Çeyreklik rapor") if form == "10-Q" else (9, "Yıllık rapor")
            elif form == "6-K":
                kural, ad = 5, "Yabancı şirket bildirimi"
            else:
                continue
            haberler.append({"id": "S" + no, "kural": kural, "kod": s, "zaman": z, "metin":
                             f"🏢 <b>{s}</b>\n📰 <b>{ad}</b> ({form})\n🕐 {z:%d.%m.%Y %H:%M} · <a href=\"{belge}\">SEC</a>"})
        time.sleep(0.15)
    return haberler, eksik


def analist(bas, bit):             # yalnız not değişimi veya hedefte %10+ değişim
    y = []
    for s in NASDAQ:
        try:
            df = yf.Ticker(s).upgrades_downgrades
            df = df[(df.index.date >= bas) & (df.index.date <= bit)]
        except Exception:
            continue
        for g, r in df.iterrows():
            yeni, eski = r.get("currentPriceTarget") or 0, r.get("priorPriceTarget") or 0
            if r["Action"] in ("up", "down") or (yeni and eski and abs(yeni / eski - 1) >= (0.20 if SADECE_ONEMLI else 0.10)):
                renk = "🟢" if r["Action"] == "up" or (r["Action"] != "down" and yeni > eski) else "🔴"
                nt = f"{r['FromGrade']} → {r['ToGrade']}" if r["FromGrade"] != r["ToGrade"] else r["ToGrade"]
                y.append(f"{renk} <b>{s}</b> · {esc(str(r['Firm']))}\n📝 Tavsiye: <b>{esc(str(nt))}</b>"
                         + (f"\n🎯 Hedef: {tr(eski)} → <b>{para(yeni, True)}</b>" if yeni and eski else "") + f"\n🕐 {g:%d.%m.%Y}")
    return y


# ---------- BIST kurum hedefleri (hedeffiyat.com.tr) ----------
TR_AY = {a: i + 1 for i, a in enumerate(AYLAR.values())}
TAVSIYE = r"Güçlü Al|Endeks Üstü Get\w*\.?|End\w*\.? Paralel\w*(?: Get\w*\.?)?|Endeks Altı Get\w*\.?|Nötr|Güçlü Sat|Al|Tut|Sat"


def kurum_kartlari(t, kod):        # [(kurum, tarih, tavsiye, hedef)], yeniden eskiye
    t = re.sub(r"(?s)<!--.*?-->|<(script|style).*?</\1>", " ", t)
    t = re.sub(r'<img[^>]*?alt="([^"]*)"[^>]*>', r" §\1§ ", t)
    t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t)))
    y = []
    for m in re.finditer(r"Hedef Fiyat ([\d.,]+) ₺", t):
        ad = [a.strip() for a in re.findall(r"§([^§]+)§", t[max(0, m.start() - 400):m.start()]) if a.strip() and kod not in a.upper()]
        son = t[m.end():m.end() + 300]
        g = re.search(r"(\d{1,2}) (" + "|".join(TR_AY) + r") (\d{4})", son)
        if ad and g:
            v = re.search(rf"(?<!\w)({TAVSIYE})(?!\w)", son[:g.start()])
            y.append((ad[-1], date(int(g[3]), TR_AY[g[2]], int(g[1])), v[1] if v else "tavsiye yok", rakam(m[1])))
    return y


def kurum_raporlari(kodlar, bas, bit):   # dönemde yayımlanan BIST raporları, her kurum ayrı satır
    y = []
    for k, h in kurum_hedefleri(kodlar).items():
        for i, (ad, g, v, x) in enumerate(h[4]):
            if bas <= g <= bit:
                eski = next((e[3] for e in h[4][i + 1:] if e[0] == ad), None)
                f = info(k + ".IS").get("currentPrice")
                fark = 100 * (x / f - 1) if f else None
                renk = "⚪" if fark is None else "🟢" if fark >= 30 else "🟡" if fark >= 0 else "🔴"
                if SADECE_ONEMLI and (fark is None or fark < 30 or (eski and eski >= x)):
                    continue       # yalnız yeni ya da yükseltilen, fiyatın en az %30 üstündeki hedefler
                y.append((k, fark if fark is not None else -999, f"{renk} <b>{k}</b> · {esc(ad)}\n📝 Tavsiye: <b>{esc(v)}</b>\n🎯 Hedef: {tr(eski) + ' → ' if eski and eski != x else ''}<b>{para(x)}</b>"
                             + (f" ({yuzde(fark)})\n💰 Fiyat: {para(f)}" if f else "") + f"\n🕐 {g:%d.%m.%Y}"))
    liste = durum_oku().get("firsat") or {}
    return [("⭐ <b>FIRSAT LİSTENDE</b>\n" if k in liste else "") + m for k, _, m in sorted(y, key=lambda v: (v[0] in liste, v[1]), reverse=True)]


def kurum_hedefleri(kodlar):       # {kod: (ortalama, en düşük, en yüksek, kurum sayısı, kartlar)}
    H, y = {**UA, "Accept-Language": "tr-TR,tr;q=0.9"}, {}
    site = "https://www.hedeffiyat.com.tr"
    liste = requests.get(site + "/senetler", headers=H, timeout=30).text
    yol = {m[1].upper(): m[0] for m in re.findall(r'value="(/senet/([a-z0-9]+)-[^"]+)"', liste, re.I)}
    for k in kodlar:
        if k not in yol:
            continue
        try:
            t = requests.get(site + yol[k], headers=H, timeout=30).text
            al_ = lambda ad: rakam(re.search(ad + r"</div>\s*<div[^>]*>\s*([\d.,]+)\s*₺", t, re.I)[1])
            n = int(re.search(r"Kurum\s*Sayısı.*?<strong[^>]*>\s*(\d+)\s*</strong>", t, re.I | re.S)[1])
            h = (al_(r"Ortalama\s*Fiyat\s*Tahmini"), al_(r"En\s*Düşük\s*Tahmin"), al_(r"En\s*Yüksek\s*Tahmin"), n)
            if n and 0 < h[1] <= h[0] <= h[2]:
                y[k] = (*h, kurum_kartlari(t, k))
        except (TypeError, ValueError, requests.RequestException):
            pass                   # hedefi olmayan ya da okunamayan şirket
        time.sleep(1)
    return y


# ---------- bebek fonlar (TEFAS) ----------
def tefas(gun):                    # gun ya da önceki ilk iş gününün bütün yatırım fonları
    for i in range(7):
        g = f"{gun - timedelta(days=i):%Y%m%d}"
        govde = {"fonTipi": "YAT", "fonKodu": None, "aramaMetni": None, "fonTurKod": None, "fonGrubu": None,
                 "sfonTurKod": None, "fonTurAciklama": None, "kurucuKod": None, "basTarih": g, "bitTarih": g,
                 "basSira": 1, "bitSira": 100000, "dil": "TR", "sFonTurKod": "", "fonKod": "", "fonGrup": "", "fonUnvanTip": ""}
        r = istek("POST", "https://www.tefas.gov.tr/api/funds/fonGnlBlgSiraliGetir", json=govde,
                  headers={**UA, "Referer": "https://www.tefas.gov.tr/tr/fon-verileri"})
        time.sleep(11)             # TEFAS sınırı: dakikada 6 istek
        f = {x["fonKodu"]: x for x in (r.json().get("resultList") or [])}
        if len(f) > 100:
            return f
    raise RuntimeError("TEFAS verisi boş")


def bebek_fonlar(bit):             # ilk 12 ayındaki fonlarda haftalık, performanstan arındırılmış para girişi
    yeni, once, yil = tefas(bit), tefas(bit - timedelta(days=7)), tefas(bit - timedelta(days=365))
    aday = []
    for k in set(yeni) - set(yil):
        a, b = yeni[k], once.get(k)
        fiyat, pay = a.get("fiyat") or 0, a.get("tedPaySayisi") or 0
        if not b or not fiyat or not b.get("tedPaySayisi") or not b.get("fiyat"):
            continue
        giris = (pay - b["tedPaySayisi"]) * fiyat
        aday.append((100 * giris / (b["tedPaySayisi"] * b["fiyat"]), giris, k, a, b))
    if not aday:
        return []
    ort = statistics.median(x[0] for x in aday)
    sec = sorted((x for x in aday if x[1] >= 20e6 and x[0] >= max(10, 2 * ort)), key=lambda x: -x[0])[:10]
    return [f"🍼 <b>{k}</b>\n📰 {esc(a.get('fonUnvan') or '')}\n🟢 Haftalık para girişi: <b>{tl(g)} ({yuzde(o)})</b>\n"
            f"📐 Yeni fonların ortancası: %{tr(ort, 1)}\n👥 Yatırımcı: {lot(b.get('kisiSayisi') or 0)} → <b>{lot(a.get('kisiSayisi') or 0)}</b>" for o, g, k, a, b in sec]


# ---------- diğer varlıklar ----------
def piyasa(bas, bit, kat=1):       # bas öncesi son kapanışa göre bit'teki değişim
    y = []
    for grup, d in VARLIK.items():
        for ad, s in d.items():
            try:
                c = yf.Ticker(s).history(period="1mo")["Close"].dropna()
                once, son = c[c.index.date < bas], c[(c.index.date >= bas) & (c.index.date <= bit)]
                if len(once) and len(son):
                    p = 100 * (son.iloc[-1] / once.iloc[-1] - 1)
                    if abs(p) >= ESIK[grup] * kat:
                        y.append((ad, f"{'🟢' if p > 0 else '🔴'} <b>{esc(ad)}: %{p:+.1f}</b> ({fiyat_yaz(son.iloc[-1])})"))
            except Exception as e:
                print("Fiyat alınamadı:", s, e)
    return y


def makro(bas, bit):               # Fed ve ECB'nin resmî duyuruları, Türkçe başlıkla
    KAYNAK = (("Fed", "https://www.federalreserve.gov/feeds/press_monetary.xml", (
                   (r"issues FOMC statement", "Fed faiz kararı açıklandı"), (r"^Minutes of the Federal Open Market", "Fed toplantı tutanakları yayımlandı"),
                   (r"economic projections", "Fed ekonomik tahminleri yayımlandı"))),
              ("ECB", "https://www.ecb.europa.eu/rss/press.html", (
                   (r"^Monetary policy decisions", "Avrupa Merkez Bankası faiz kararı açıklandı"),
                   (r"[Mm]onetary policy statement", "Avrupa Merkez Bankası basın toplantısı metni"),
                   (r"account of the monetary policy|[Mm]eeting of .* account", "Avrupa Merkez Bankası toplantı tutanakları"))))
    y = []
    for ad, url, kalip in KAYNAK:
        try:
            t = istek("GET", url).text
        except Exception as e:
            print("Makro:", ad, e)
            continue
        for x in re.findall(r"(?s)<item.*?</item>", t):
            al_ = lambda e: html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", (re.search(rf"(?s)<{e}>(.*?)</{e}>", x) or ["", ""])[1])).strip()
            try:
                z = parsedate_to_datetime(al_("pubDate")).astimezone(TSI)
            except (TypeError, ValueError):
                continue
            tr_ad = next((v for k, v in kalip if re.search(k, al_("title"))), None)
            if tr_ad and bas <= z.date() <= bit:
                y.append(("M" + al_("link"), f"🟡 🏦 <b>{tr_ad}</b> ({z:%d.%m.%Y %H:%M}) · <a href=\"{esc(al_('link'))}\">{ad}</a>"))
    return y


# ---------- bilanço ve potansiyel değer ----------
def potansiyel(ceyrek, fiyat, sermaye, kar, fk, pd, sfk, spd):
    """Excel'deki formüller, sayfa sayfa aynen."""
    yil = {1: kar * 4, 2: kar * 2, 3: kar + kar / 3, 4: kar}[ceyrek]
    ozs = fiyat * sermaye / pd
    hbk = yil / sermaye
    y = [fiyat / fk * sfk, fiyat / pd * spd, hbk * (10.02 if ceyrek == 2 else 10),
         (yil * 7 + ozs * 0.5) / sermaye, yil / ozs * 10 / pd * fiyat]
    if ceyrek != 4:
        y.append(fiyat / (fiyat / hbk) * sfk)
    return sum(y) / len(y)


def al(df, ad, i=0):
    try:
        v = float(df.loc[ad].iloc[i])
        return v if v == v else None
    except Exception:
        return None


def piotroski(g, b, n):
    try:
        v = lambda d, ad, i: float(al(d, ad, i))
        A = lambda i: v(b, "Total Assets", i)
        roa = lambda i: v(g, "Net Income", i) / A(i)
        cfo = v(n, "Operating Cash Flow", 0)
        borc = lambda i: v(b, "Long Term Debt", i) / A(i)
        cari = lambda i: v(b, "Current Assets", i) / v(b, "Current Liabilities", i)
        marj = lambda i: v(g, "Gross Profit", i) / v(g, "Total Revenue", i)
        devir = lambda i: v(g, "Total Revenue", i) / A(i)
        return sum([roa(0) > 0, cfo > 0, roa(0) > roa(1), cfo / A(0) > roa(0), borc(0) < borc(1), cari(0) > cari(1),
                    v(b, "Ordinary Shares Number", 0) <= v(b, "Ordinary Shares Number", 1), marj(0) > marj(1), devir(0) > devir(1)])
    except (TypeError, ZeroDivisionError):
        return None                # 9 kriterin tamamı yoksa puan yok


def oranlar(sembol, tam=False):
    i, o = info(sembol), {}
    try:
        t = yf.Ticker(sembol)
        qb = t.quarterly_balance_sheet
        kur = capraz(i.get("financialCurrency") or i["currency"], i["currency"])
        pdeg, ozs = i["marketCap"], al(qb, "Stockholders Equity")
        o = {"kod": sembol.replace(".IS", ""), "fiyat": i["currentPrice"], "pdeg": pdeg, "kur": kur,
             "alt": i.get("industry") or "?", "ad": i.get("shortName") or "", "fin": i.get("sector") == "Financial Services"}
        o["pd"] = pdeg / (ozs * kur) if ozs else None
        if not tam:
            return o
        if i.get("targetMeanPrice") and i.get("numberOfAnalystOpinions") and not sembol.endswith(".IS"):
            h = i["targetMeanPrice"]
            o["hdf"] = [h, i.get("targetLowPrice") or h, i.get("targetHighPrice") or h, int(i["numberOfAnalystOpinions"]),
                        round(100 * (h / o["fiyat"] - 1), 1)]
        gunu = lambda ad: datetime.fromtimestamp(i[ad], TSI).date() if i.get(ad) else None
        o["takvim"] = [(gunu("earningsTimestampStart") or gunu("earningsTimestamp"), "bilanço"), (gunu("exDividendDate"), "temettü hak kullanımı")]
        zirve = i.get("fiftyTwoWeekHigh")
        o["dusus"] = 100 * (1 - o["fiyat"] / zirve) if zirve else None    # 52 haftanın zirvesine uzaklık
        if sembol.endswith(".IS") and (o["dusus"] or 0) > 20:
            try:                   # günlük sınırı aşan düşüş bölünmedir (bedelsiz/bedelli); sahte ucuzlamayı sayma
                if t.history(period="1y", auto_adjust=True)["Close"].dropna().pct_change().min() < -0.2:
                    print("Bölünme izi:", sembol, round(o["dusus"]))
                    o["dusus"] = None
            except Exception:
                o["dusus"] = None
        kar, fav, ciro = i.get("netIncomeToCommon"), i.get("ebitda"), i.get("totalRevenue")
        o["fk"] = pdeg / (kar * kur) if kar else None
        o["roe"] = kar / ozs if kar and ozs and ozs > 0 else None
        qg = t.quarterly_income_stmt
        o["kar_q"] = (al(qg, "Net Income", 0), al(qg, "Net Income", 4))
        o["bil"], o["ozs"] = qg.columns[0].date(), (ozs, al(qb, "Stockholders Equity", 1))
        if not o["fin"]:
            nb = (i.get("totalDebt") or 0) - (i.get("totalCash") or 0)
            fd = pdeg + nb * kur
            o["fd"] = fd
            o["fdf"] = fd / (fav * kur) if fav and fav > 0 else None
            o["fds"] = fd / (ciro * kur) if ciro else None
            o["nbf"] = nb / fav if fav and fav > 0 else None
            o["peg"] = i.get("trailingPegRatio")
            for ad, kalem in (("satis", "Total Revenue"), ("brut", "Gross Profit"), ("favok", "EBITDA")):
                o[ad] = (al(qg, kalem, 0), al(qg, kalem, 4))
            kv = al(qb, "Current Liabilities")
            dv, nk = al(qb, "Current Assets"), al(qb, "Cash And Cash Equivalents")
            if kv and dv and nk:
                o["likit"] = (dv / kv, (dv - (al(qb, "Inventory") or 0)) / kv, nk / kv)
            yk, va = al(qb, "Total Liabilities Net Minority Interest"), al(qb, "Total Assets")
            o["kald"] = 100 * yk / va if yk and va else None
            o["kaynak"] = ozs > yk if ozs and yk else None
            o["pio"] = piotroski(t.income_stmt, t.balance_sheet, t.cashflow)
        # Excel için yıl başından bu yana net kâr (yalnız takvim yılı kullanan şirketler)
        d = qg.columns[0]
        q = d.month // 3
        if d.month % 3 == 0 and sembol.endswith(".IS"):
            if q == 4:
                yk4 = t.income_stmt
                o["kum"] = (4, al(yk4, "Net Income") * kur) if yk4.columns[0].year == d.year else None
            else:
                p = [al(qg, "Net Income", k) for k in range(q)]
                if None not in p and all(c.year == d.year for c in qg.columns[:q]):
                    o["kum"] = (q, sum(p) * kur)
    except Exception as e:
        print("Veri eksik:", sembol, type(e).__name__, e)
    return o


def statistics_say(x):             # en sık geçenden aza
    return sorted(((v, x.count(v)) for v in set(x)), key=lambda t: (-t[1], t[0]))


def adil_deger(o, med):            # emsal çarpanlarıyla aralık; Excel potansiyelinden bağımsız
    d = []
    for ad in ("fk", "pd"):
        if not o.get("supheli") and (o.get(ad) or 0) > 0 and med(o, ad):
            d.append(o["fiyat"] * med(o, ad) / o[ad])
    m = med(o, "fdf")
    if o.get("fdf") and m and o.get("fd"):
        x = (o["fd"] / o["fdf"] * m - (o["fd"] - o["pdeg"])) / (o["pdeg"] / o["fiyat"])
        if x > 0:
            d.append(x)
    return [round(min(d), 2), round(max(d), 2), len(d)] if len(d) >= 2 else None


def puanla(sirketler, bist):
    tablo, grup, alt = sektor_coz(SEKTOR_BIST if bist else SEKTOR_NASDAQ)[0], {}, {}
    for o in sirketler:            # endekse yeni giren şirketi, aynı işi yapanların sektörüne koy
        if o["kod"] in tablo and o["alt"] != "?":
            alt.setdefault(o["alt"], []).append(tablo[o["kod"]])
    for o in sirketler:
        if 0 < (o.get("fk") or 0) < 1:     # kâr ile piyasa değeri farklı para biriminde olabilir (ör. TAVHL)
            o["supheli"], o["fk"], o["kum"] = True, None, None
        o["grup"] = tablo.get(o["kod"]) or (statistics.mode(alt[o["alt"]]) if o["alt"] in alt else None)
        if o["grup"]:
            grup.setdefault(o["grup"], []).append(o)

    def med(o, ad):                # kendi sektöründeki DİĞER şirketlerin ortancası; en az 2 şirket yoksa kıyas yok
        akran = [x[ad] for x in grup.get(o["grup"], []) if x is not o and (x.get(ad) or 0) > 0]
        o[ad + "_n"] = len(akran)
        return statistics.median(akran) if len(akran) >= 2 else None

    def med_endeks(ad):
        akran = [x[ad] for x in sirketler if not x.get("ek") and (x.get(ad) or 0) > 0]
        return statistics.median(akran) if akran else None

    for o in sirketler:
        k = {}
        fk, m = o.get("fk"), med(o, "fk")
        if fk and not m and bist:
            k["F/K"] = 0 < fk < 10
        if fk and m:
            sek = [x["fk"] for x in grup[o["grup"]] if (x.get("fk") or 0) > 0]
            en_dusuk = len(sek) >= 3 and fk == min(sek)
            # F/K 10'un üstünde olsa bile sektörün en düşüğüyse olumlu
            k["F/K"] = fk > 0 and (en_dusuk or (fk < m and (fk < 10 or not bist)))
            o["fknot"] = " (sektörün en düşüğü)" if en_dusuk else ""
        for ad, et in (("fdf", "FD/FAVÖK"), ("pd", "PD/DD"), ("peg", "PEG"), ("fds", "FD/Satış")):
            if o.get(ad) and med(o, ad):
                k[et] = 0 < o[ad] < med(o, ad)
        if o.get("roe") is not None and med(o, "roe"):
            k["Özkaynak kârlılığı"] = o["roe"] > med(o, "roe")
        a, b = o.get("ozs", (None, None))
        if a and b:
            k["Özkaynak artışı"] = a > b
        a, b = o.get("kar_q", (None, None))
        if a is not None and b is not None:
            k["Net kâr artışı"] = a > b
        s = o.get("satis", (None, None))
        for ad, et in (("satis", "Satış artışı"), ("favok", "FAVÖK artışı")):
            v = o.get(ad, (None, None))
            if None not in v:
                k[et] = v[0] > v[1]
        for ad, et in (("brut", "Brüt marj"), ("favok", "FAVÖK marjı"), ("kar_q", "Net marj")):
            v = o.get(ad, (None, None))
            if None not in v and s[0] and s[1]:
                k[et] = v[0] / s[0] > v[1] / s[1]
        if (o.get("nbf") or 0) < 0:        # negatifse artı puan; pozitifse eleme yok, sadece gösterilir
            k["Net nakit"] = True
        if o.get("likit"):
            k["Cari/likidite/nakit"] = min(o["likit"]) > 1
        if o.get("kald") is not None:
            k["Kaldıraç"] = o["kald"] < 50
        if o.get("kaynak") is not None:
            k["Kaynak dağılımı"] = o["kaynak"]
        if o.get("pio") is not None:
            k["Piotroski"] = o["pio"] >= 7
        o["fk_m"], o["pd_m"], o["usd"], o["adil"] = med(o, "fk"), med(o, "pd"), not bist, adil_deger(o, med)
        o["k"], o["puan"] = k, (sum(k.values()) / len(k) if len(k) >= 4 else 0)
        kum = o.get("kum")
        if bist and kum and kum[1] > 0 and (fk or 0) >= 2 and (o.get("pd") or 0) > 0:
            o["potnot"] = not (m and med(o, "pd"))     # sektörde yeterli şirket yoksa endeks ortancası
            o["pot"] = potansiyel(kum[0], o["fiyat"], o["pdeg"] / o["fiyat"], kum[1], fk, o["pd"],
                                  m or med_endeks("fk"), med(o, "pd") or med_endeks("pd"))
    return sirketler


def bilanco_raporu():
    bolum, y, kayit = [], [f"💎 <b>FIRSAT LİSTESİ</b>\n📅 {simdi():%d.%m.%Y}\n\nÜç ayrı fırsat türü; bir şirketin hepsine birden uyması gerekmez"], {}
    eski_liste, firsat, tumu, takvim = durum_oku().get("firsat") or {}, {}, set(), []
    for baslik, bayrak, liste, bist in (("NASDAQ 100", "🇺🇸", NASDAQ, False), ("BIST 100", "🇹🇷", [k + ".IS" for k in bist100()], True)):
        veri = []
        for s in liste:
            o = oranlar(s, tam=True)
            if o.get("bil"):
                veri.append(o)
            time.sleep(0.5)
        ekler = []
        for k in sektor_coz(SEKTOR_BIST if bist else SEKTOR_NASDAQ)[1]:    # endeks dışı benzer şirketler
            s = k + (".IS" if bist else "")
            if s not in liste:
                o = oranlar(s, tam=True)
                if o.get("pdeg"):
                    ekler.append({**o, "ek": True})
                time.sleep(0.5)
        puanla(veri + ekler, bist)
        if bist:
            try:
                hedef = kurum_hedefleri([o["kod"] for o in veri])
            except Exception as e:
                print("Kurum hedefleri:", e)
                hedef = {}
            for o in veri:
                h = hedef.get(o["kod"])
                if h and 0.2 < h[0] / o["fiyat"] < 10:     # bölünme sonrası bayat hedefleri ele
                    o["hdf"] = [*h[:4], round(100 * (h[0] / o["fiyat"] - 1), 1)]
                    son = {}
                    for kurum, _, v, _ in h[4]:
                        son.setdefault(kurum, v)
                    o["tavsiye"] = [f"{v}: {n}" for v, n in statistics_say(list(son.values())[:h[3]]) if v != "tavsiye yok"]
        for o in veri:
            kayit[o["kod"]] = {a: round(o[a], 2) if isinstance(o[a], float) else o[a]
                               for a in ("fiyat", "fk", "fk_m", "fk_n", "pd", "pd_m", "pd_n", "grup", "pio", "hdf", "adil", "usd") if o.get(a) is not None}
        aday = []
        for tur, ((ad, acik), puan, n) in enumerate(zip(FIRSAT_TURU, (firsat_puani, dip_puani, toparlanma_puani), FIRSAT_SAYISI[baslik])):
            sec = sorted((o for o in veri if o not in aday and puan(o) is not None), key=puan, reverse=True)[:n]
            if sec:                # bir şirket yalnız ilk uyduğu türde yazılır
                bolum.append(("\n\n".join(firsat_karti(o, k, bool(eski_liste) and o["kod"] not in eski_liste, tur) for k, o in enumerate(sec, 1)),
                              f"{bayrak} <b>{baslik} · FIRSAT LİSTESİ</b>\n<b>{ad}</b>\n💡 <i>{acik}</i>\n🟢 iyi  🟡 orta / dikkat  🔴 zayıf\n━━━━━━━━━━━━━━"))
                aday += sec
        y.append(f"{bayrak} <b>{baslik}</b>\n{len(veri)} şirket içinden {len(aday)} aday: " + ", ".join(o["kod"] for o in aday))
        firsat.update({o["kod"]: o["fiyat"] for o in aday})
        tumu |= {o["kod"] for o in veri}
        g0 = simdi().date()
        takvim += sorted((g, o["kod"], ne) for o in aday for g, ne in o.get("takvim", []) if g and g0 <= g <= g0 + timedelta(days=14))
    cikan = [k for k in eski_liste if k in tumu and k not in firsat]
    if cikan:
        y.append("↩️ <b>Listeden çıkanlar:</b> " + ", ".join(cikan))
    if takvim:
        y.append("📅 <b>Adayların önümüzdeki 14 günü</b>\n" + "\n".join(f"🟡 {g:%d.%m} · <b>{k}</b> · {ne}" for g, k, ne in takvim))
    y.append("ℹ️ Rakamlara göre ön elemedir, al tavsiyesi değildir. Almadan önce neden ucuz kaldığını araştır.")
    d = durum_oku()                # haberlerin altında göstermek için sakla
    if kayit:
        d["firsat"] = firsat
        d["oran"] = {"tarih": f"{simdi():%d.%m.%Y}", "sirket": kayit}
        durum_yaz(d)
    gonder("\n\n".join(y))
    for govde, bas_yazi in bolum:
        gonder(govde, bas_yazi, sessiz=True)


# ---------- raporlar ----------
def topla(bas, bit):
    haber, eksik = {"NASDAQ 100": [], "BIST 100": []}, []
    try:
        haber["NASDAQ 100"], e = sec_haber(bas, bit)
        if e:
            eksik.append("SEC'te okunamayan: " + ", ".join(e))
    except Exception as e:
        print("SEC:", e)
        eksik.append("SEC taranamadı")
    try:
        haber["BIST 100"] = kap_haber(bas, bit)
    except Exception as e:
        print("KAP:", e)
        eksik.append("KAP taranamadı")
    return haber, eksik


def canli():
    d, z = durum_oku(), simdi()
    ilk = d["son"] is None
    bas = z.date() if ilk else max(date.fromisoformat(d["son"]), z.date() - timedelta(days=7))
    haber, eksik = topla(bas, z.date())
    gor, y = set(d["gorulen"]), {}
    yeni = {p: [h for h in hs if h["id"] not in gor] for p, hs in haber.items()}
    d["gorulen"] += [h["id"] for hs in yeni.values() for h in hs]
    fiyat = [(f"F{z.date()}{ad}", m) for ad, m in piyasa(z.date(), z.date())] + makro(bas, z.date())
    fiyat = [(i, m) for i, m in fiyat if i not in gor]
    d["gorulen"] += [i for i, _ in fiyat]
    if not any("taranamadı" in e for e in eksik):   # kaynak eksikse sonraki saat aynı günü yeniden tara
        d["son"] = str(z.date())
    if ilk:                        # ilk açılışta günün eski haberleri yağmasın
        gonder("✅ Yatırım Radarı çalışıyor. Bundan sonraki yeni haberler gelecek." + ("\n⚠️ " + "; ".join(eksik) if eksik else ""))
        d["gunluk"] = d["haftalik"] = str(z.date())
        return durum_yaz(d)
    for p, hs in yeni.items():
        for h in sorted(hs, key=lambda h: (h["kural"], h["zaman"])):
            m = haber_yaz(h)
            if not m:
                continue
            y.setdefault((p, h["kural"]), []).append(m)
    if fiyat:
        y[("DİĞER VARLIKLAR", 10)] = ["\n".join(m for _, m in fiyat)]
    if y:                          # her kural ayrı mesaj
        for (p, k), kartlar in y.items():
            gonder("\n\n".join(kartlar), kural_basligi(f"🔔 <b>YENİ HABER</b> · {z:%d.%m.%Y %H:%M}\n{BAYRAK.get(p, '🌍')} <b>{p}</b>", k))
        if eksik:
            gonder("⚠️ " + "; ".join(eksik), sessiz=True)
    elif any("taranamadı" in e for e in eksik):
        gonder(f"⚠️ {z:%H:%M} taraması eksik: " + "; ".join(eksik))
    elif HABER_YOK_MESAJI:
        gonder("Saatlik tarama sonucu: Önemli yeni haber yok. (KAP, SEC, kripto, emtia, döviz, endeksler)")
    durum_yaz(d)                   # Telegram hata verirse buraya gelinmez, haber sonraki saatte tekrar denenir


def rapor(baslik, bas, bit, kat):
    haber, eksik = topla(bas, bit)
    donem = f"{bas:%d.%m.%Y}" + (f" - {bit:%d.%m.%Y}" if bit != bas else "")
    ozet, y = [f"<b>{baslik}</b>\n📅 Dönem: {donem}\nHer kural aşağıda ayrı mesaj olarak geliyor."], []
    for p, hs in haber.items():
        icerik = []
        for k in range(1, 10):
            grup = sorted((h for h in hs if h["kural"] == k), key=lambda h: h["zaman"], reverse=True)
            if k == 1:             # aynı şirketin günlük geri alımlarında yalnız sonuncu
                grup = list({h["kod"]: h for h in reversed(grup)}.values())
            satir = [m for m in map(haber_yaz, grup[:60]) if m]
            # ayrıntı saatlik mesajda geldi: günlükte karne, haftalıkta alıntı da yazılmaz
            satir = [re.sub(r"(?s)\n<blockquote expandable>" + ("" if kat == 2 else "<b>📊") + r".*?</blockquote>", "", m) for m in satir]
            if len(satir) > SINIR:
                satir = satir[:SINIR] + [f"…ve {len(satir) - SINIR} bildirim daha"]
            if k == 6:             # en çok 10 rapor
                try:
                    satir = analist(bas, bit)[:10] if p == "NASDAQ 100" else kurum_raporlari(bist100(), bas, bit)[:10]
                except Exception as e:
                    print("Kurum raporları:", e)
                    satir = ["Kurum raporları okunamadı."]
            if k == 7 and p == "BIST 100" and bit > bas:
                try:
                    satir += bebek_fonlar(bit)
                except Exception as e:
                    print("TEFAS:", e)
                    satir.append("Bebek fonlar taranamadı (TEFAS).")
            if not satir:
                continue
            y.append(("\n\n".join(satir), kural_basligi(f"{baslik} · {donem}\n{BAYRAK[p]} <b>{p}</b>", k)))
            ilk = [next((c for c in m if c in "🟢🟡🔴"), "") for m in satir]
            icerik.append(f"📌 Kural {k}: {KURAL[k]}" + "".join(f"  {c}{ilk.count(c)}" for c in "🟢🟡🔴" if c in ilk))
        bozuk = any(("SEC taranamadı" if p == "NASDAQ 100" else "KAP taranamadı") in e for e in eksik)
        ozet.append(f"{BAYRAK[p]} <b>{p}</b>\n" + ("\n".join(icerik) or ("Taranamadı." if bozuk else "Önemli haber yok.")))
    diger = "\n".join(m for _, m in makro(bas, bit) + piyasa(bas, bit, kat))
    ozet.append("🌍 <b>DİĞER VARLIKLAR</b>\n" + (f"📌 Kural 10: {KURAL[10]}" if diger else "Önemli haber yok."))
    if diger:
        y.append((diger, kural_basligi(f"{baslik} · {donem}\n🌍 <b>DİĞER VARLIKLAR</b>", 10)))
    if eksik:
        ozet.append("⚠️ " + "; ".join(eksik))
    gonder("\n\n".join(ozet))
    for govde, bas_yazi in y:
        gonder(govde, bas_yazi, sessiz=True)     # telefon yalnız ilk mesajda öter


def saatlik():
    """GitHub gecikebilir; bu yüzden saate değil 'bugün gönderildi mi' kaydına bakar."""
    d, z = durum_oku(), simdi()
    bugun = z.date()
    if d["son"] is None:
        return canli()
    if z.weekday() == 6 and z.hour >= 18 and d.get("haftalik") != str(bugun):
        rapor("🗓 HAFTALIK RAPOR", bugun - timedelta(days=6), bugun - timedelta(days=2), 2)
        d["haftalik"] = str(bugun)
        durum_yaz(d)
        return bilanco_raporu()
    if z.hour >= 9 and d.get("gunluk") != str(bugun):
        dun = bugun - timedelta(days=1)
        rapor("📅 GÜNLÜK RAPOR", dun, dun, 1)
        d["gunluk"] = str(bugun)
        return durum_yaz(d)
    canli()


def main():
    if not (TELEGRAM_TOKEN and TELEGRAM_CHAT_ID and SEC_EPOSTA):
        sys.exit("GitHub Secrets eksik: TELEGRAM_TOKEN, TELEGRAM_CHAT_ID, SEC_EPOSTA")
    if os.environ.get("GITHUB_ACTIONS"):   # sırada beklerken önceki çalışmanın kaydettiği durumu al, yoksa kayıtlar çakışır
        subprocess.run(["git", "pull", "-q", "--ff-only"], check=False, timeout=120)
    KARTLAR.update(durum_oku().get("kartlar") or {})
    komut = sys.argv[1] if len(sys.argv) > 1 else "saatlik"
    dun = simdi().date() - timedelta(days=1)
    {"saatlik": saatlik, "bilanco": bilanco_raporu,
     "test": lambda: rapor("🧪 DENEME RAPORU", dun, dun, 1)}[komut]()


if __name__ == "__main__":
    main()
