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
HABER_YOK_MESAJI = True           # False: saatlik "haber yok" mesajı gelmez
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
KURAL = {1: "Pay geri alımları", 2: "Bedelsiz/bedelli sermaye işlemleri", 3: "Temettüler",
         4: "Büyük anlaşma, sipariş, yatırım, ihale, satın alma", 5: "Şirket fırsatları, riskler, önemli gelişmeler",
         6: "Analist görüşleri ve hedef fiyatlar", 7: "Bebek fonlar ve büyük yatırımcı pozisyonları",
         8: "Bilanço", 9: "Faaliyet raporları ve gelecek planları", 10: "Küresel piyasalar, emtia, kripto, makro"}
SEC_MADDE = {"1.01": (4, "Önemli sözleşme"), "2.01": (4, "Satın alma/elden çıkarma"), "2.02": (8, "Finansal sonuç açıklaması"),
             "1.02": (5, "Sözleşme feshi"), "1.03": (5, "İflas/kayyum"), "1.05": (5, "Siber güvenlik olayı"),
             "2.04": (5, "Borç yükümlülüğünü hızlandıran olay"), "2.05": (5, "Yeniden yapılanma maliyeti"),
             "2.06": (5, "Değer düşüklüğü"), "3.01": (5, "Kotasyon uyarısı"), "4.02": (5, "Eski finansallara güvenilmez uyarısı"),
             "5.02": (5, "Yönetim değişikliği"), "8.01": (5, "Diğer önemli olay")}
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0 Safari/537.36"}
SINIR = 15          # günlük/haftalık raporda bir başlıkta en çok kaç haber
esc = html.escape
simdi = lambda: datetime.now(TSI)


# ---------- yardımcılar ----------
def istek(method, url, **k):
    k.setdefault("headers", UA)
    for i in range(3):
        try:
            r = requests.request(method, url, timeout=40, **k)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if i == 2:
                raise
            time.sleep(3 * (i + 1))


def gonder(metin):
    parca, parcalar = "", []
    for satir in metin.split("\n"):
        if len(parca) + len(satir) > 3800:
            parcalar.append(parca)
            parca = ""
        parca += satir + "\n"
    for p in parcalar + [parca]:
        if not p.strip():
            continue
        r = requests.post(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage", timeout=30,
                          json={"chat_id": TELEGRAM_CHAT_ID, "text": p, "parse_mode": "HTML",
                                "disable_web_page_preview": True})
        if r.status_code != 200:
            raise RuntimeError(f"Telegram hatası {r.status_code}: {r.text[:200]}")
        time.sleep(1.1)


def durum_oku():
    try:
        return json.loads(DURUM.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"gorulen": [], "son": None}


def durum_yaz(d):
    d["gorulen"] = d["gorulen"][-4000:]
    gecici = DURUM.with_suffix(".tmp")
    gecici.write_text(json.dumps(d), encoding="utf-8")
    gecici.replace(DURUM)


def sayi(s):                      # "1.234,56" -> 1234.56
    return float(s.replace(".", "").replace(",", "."))


def rakam(x):                     # 429.20 | 429,20 | 1.234,50 | 1,234.50
    if "," in x and "." in x:
        return float(x.replace(",", "")) if x.rfind(".") > x.rfind(",") else sayi(x)
    return float(x.replace(",", "."))


def para(x, usd):                 # 455.00 TL / 210.00 $
    return f"{x:.2f} {'$' if usd else 'TL'}"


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
        return 7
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
            y.append(f"{tk}: hak kullanım {g[1]} (hisse en geç bir önceki işlem günü alınmış olmalı), ödeme {g[2]}")
        else:
            y.append(f"{tk}: {', '.join(g)}")
    return " · ".join(y)


RISK = ("dava", "ceza", "soruşturma", "iflas", "konkordato", "temerrüt", "yangın", "durdur", "iptal", "fesih", "feshi", "haciz", "zarar", "grev")
FIRSAT = ("kapasite art", "yeni tesis", "yeni ürün", "ruhsat", "lisans", "patent", "üretime başla", "ihracat", "ihale kazan", "en iyi teklif", "imzalan")


def etiket(metin):                 # kelimeye bakar, yorum değildir
    m = metin.replace("İ", "i").replace("I", "ı").lower()
    r, f = [k for k in RISK if k in m], [k for k in FIRSAT if k in m]
    return "⚠️ Risk olabilir" if r and not f else "🟢 Fırsat olabilir" if f and not r else "🔎 Takip edilmeli" if r else ""


def rapor_ozeti(t, n=4):           # faaliyet raporundan rakam ve hedef içeren cümleler
    KELIME = ("hedef", "beklen", "planlan", "yatırım", "kapasite", "sipariş", "ihracat", "ar-ge", "pazar payı", "yeni ürün", "tesis", "risk")
    c = []
    for i, x in enumerate(re.split(r"(?<=[a-zçğıöşü%)])\. (?=[A-ZÇĞİÖŞÜ\d])", t)):
        k = sum(w in x.lower() for w in KELIME)
        if 60 <= len(x) <= 320 and k and re.search(r"\d", x) and re.search(r"20(2[6-9]|3\d)|milyon|milyar|%", x):
            c.append((-k, i, x.strip()))
    return "\n  ".join("– " + esc(x) for _, _, x in sorted(sorted(c)[:n], key=lambda v: v[1]))


def geri_alim(t, kod):
    d = t.split("Geri Alım İşlemlerinin Detayları")
    satir = re.findall(r"(\d\d\.\d\d\.\d{4}) ([\d.]+(?:,\d+)?) ([\d,]+) ([\d.]+(?:,\d+)?)(?= )", d[1]) if len(d) > 1 else []
    if not satir:
        return "Gerçekleşmiş alım tablosu okunamadı; program/karar bildirimi olabilir."
    gun = max(satir, key=lambda s: datetime.strptime(s[0], "%d.%m.%Y"))[0]
    bugun = [s for s in satir if s[0] == gun]
    adet = sum(sayi(s[1]) for s in bugun)
    tutar = sum(sayi(s[1]) * sayi(s[3]) for s in bugun)
    toplam = sum(sayi(s[1]) for s in satir)
    y = f"Son işlem {gun}: {lot(adet)} lot, ort. {tutar / adet:.2f} TL, {tl(tutar)}. "
    y += f"Tablodaki toplam: {lot(toplam)} lot (sermayenin %{sum(sayi(s[2]) for s in satir):.2f}'i)"
    m = re.search(r"Geri Alıma Konu (?:Azami )?Pay Miktarı \(Nominal TL\) ([\d.]+)", t)
    if m and sayi(m[1]) > 0:
        y += f", programın %{100 * toplam / sayi(m[1]):.1f}'i"
    pb = oranlar(kod + ".IS").get("pd")
    if pb and 0 < pb < 1:
        y += f" ⭐ PD/DD {pb:.2f} (&lt;1; muhasebe ve iş modelini ayrıca kontrol et)"
    return y


def sozlesme(t, kod, gun):
    if "Kişinin Niteliği Müşteri" not in t:
        return ""
    a = t[t.rfind(" Açıklamalar "):]
    bul = re.findall(r"(\d[\d.]*(?:,\d+)?)\s*(milyon|milyar)?\s*(TL|Türk Lirası|ABD Doları|Amerikan Doları|USD|Avro|Euro|EUR)", a, re.I)
    tutarlar = {(sayi(s) * {"milyon": 1e6, "milyar": 1e9}.get(k.lower(), 1), p) for s, k, p in bul}
    if len(tutarlar) != 1:
        return " | Tutar/12 aylık ciro: hesaplanamadı"
    tutar, para = tutarlar.pop()
    para = "TRY" if para.lower() in ("tl", "türk lirası") else "EUR" if para.lower() in ("avro", "euro", "eur") else "USD"
    kur, kg = (1, None) if para == "TRY" else tcmb(para, gun)
    i = info(kod + ".IS")
    try:
        ciro = i["totalRevenue"] * capraz(i.get("financialCurrency", "TRY"), "TRY")
        yuzde = 100 * tutar * kur / ciro
        oran = f"<b>%{yuzde:.2f}</b>" + (" 🔥 ciroya göre büyük" if yuzde >= 10 else "")
    except Exception:
        oran = "hesaplanamadı"
    kurnot = f", TCMB {para} {kur} ({kg:%d.%m.%Y})" if kg else ""
    return f" | Tutar/12 aylık ciro: {oran}" + (f" ({tl(tutar * kur)}{kurnot})" if kur else "")


def temettu(t, kod):
    bas = t.split("Pay Olarak Kar Payı")[0]
    m = re.search(r"[A-Z]{2}[A-Z0-9]{9}\d ([\d.,]+) ([\d.,]+) ([\d.,]+) ([\d.,]+) ([\d.,]+)", bas)
    if "Ödenmeyecek" in bas or not m:
        return "Nakit temettü ödenmeyecek. " if "Ödenmeyecek" in bas else ""
    net, f = sayi(m[4]), info(kod + ".IS").get("currentPrice")
    return f"Hisse başı net {net:.4f} TL" + (f", güncel fiyata ({f} TL) göre verim %{100 * net / f:.2f}" if f else "") + ". "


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
    ek = ""
    if h["kural"] in (1, 2, 3, 4, 5, 7, 9):
        try:
            t = kap_metin(h["no"])
            if h["kural"] == 1:
                ek = geri_alim(t, h["kod"])
            elif h["kural"] == 3:
                ek = temettu(t, h["kod"]) + esc(aciklama(t)) + (f"\n  📅 {tarihler(t)}" if tarihler(t) else "")
            elif h["kural"] == 9:
                ek = rapor_ozeti(t) or "Önemli kısımlar otomatik çıkarılamadı; rapor bağlantıda."
            else:
                ek = esc(aciklama(t)) + (sozlesme(t, h["kod"], h["zaman"].date()) if h["kural"] == 4 else "")
                if h["kural"] == 2 and tarihler(t):
                    ek += f"\n  📅 {tarihler(t)}"
                if h["kural"] in (4, 5) and etiket(h["ozet"] + " " + aciklama(t)):
                    ek += f"\n  {etiket(h['ozet'] + ' ' + aciklama(t))} (otomatik etiket)"
        except Exception as e:
            print("Ayrıntı okunamadı:", h["id"], e)
        time.sleep(0.4)
    baslik = h["ozet"] if len(h["ozet"]) > 3 and h["ozet"] != h["konu"] else h["konu"]
    return (f"• <b>{h['kod']}</b> {esc(baslik)}\n  {h['zaman']:%d.%m.%Y %H:%M} · "
            f"<a href=\"{KAP}/tr/Bildirim/{h['no']}\">KAP</a>" + (f"\n  {ek}" if ek else ""))


def oran_metni(o):
    """F/K 8.2 (sektör 11.5) · PD/DD 1.40 (sektör 2.10) · Piotroski 7"""
    p = []
    for ad, et, b in (("fk", "F/K", 1), ("pd", "PD/DD", 2)):
        if o.get(ad) is not None:
            deger = f"{o[ad]:.{b}f}" if o[ad] > 0 else "negatif"
            m = o.get(ad + "_m")
            p.append(f"{et} {deger}" + (f" ({o.get(ad + '_t', 'sektör')} {m:.{b}f})" if m else ""))
    if o.get("pio") is not None:
        p.append(f"Piotroski {o['pio']}")
    if o.get("hdf"):
        ort, _, _, n, f = o["hdf"][:5]
        p.append(f"Kurum hedefi ort. {para(ort, o.get('usd'))} (%{f:+.0f}, {n} kurum)")
    if o.get("adil"):
        p.append(f"Adil değer {o['adil'][0]:.2f}-{para(o['adil'][1], o.get('usd'))}")
    return " · ".join(p)


def haber_yaz(h):                  # haberin altına son bilanço taramasındaki oranları ekler
    kayit = durum_oku().get("oran") or {}
    o = kayit.get("sirket", {}).get(h["kod"])
    ek = oran_metni(o) if o else ""
    return (h.get("metin") or kap_yaz(h)) + (f"\n  📐 {ek} [{kayit['tarih']}]" if ek else "")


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
                             f"• <b>{s}</b> {ad} ({form})\n  {z:%d.%m.%Y %H:%M} · <a href=\"{belge}\">SEC</a>"})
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
            if r["Action"] in ("up", "down") or (yeni and eski and abs(yeni / eski - 1) >= 0.10):
                hedef = f", hedef {eski:g} → {yeni:g} $" if yeni and eski else ""
                nt = f"{r['FromGrade']} → {r['ToGrade']}" if r["FromGrade"] != r["ToGrade"] else r["ToGrade"]
                y.append(f"• <b>{s}</b> {esc(str(r['Firm']))}: {esc(str(nt))}{hedef} ({g:%d.%m.%Y})")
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
                y.append((g, f"• <b>{k}</b> {esc(ad)}: {esc(v)}, hedef {f'{eski:.2f} → ' if eski and eski != x else ''}{x:.2f} TL"
                             + (f" (güncel {f:.2f} TL'ye göre %{100 * (x / f - 1):+.0f})" if f else "") + f" · {g:%d.%m.%Y}"))
    return [m for _, m in sorted(y, key=lambda v: v[0], reverse=True)]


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
    return [f"• 🍼 <b>{k}</b> {esc(a.get('fonUnvan') or '')}\n  Haftalık net giriş {tl(g)} (%{o:+.0f}, yeni fonların ortancası %{ort:+.1f}) · "
            f"yatırımcı {lot(b.get('kisiSayisi') or 0)} → {lot(a.get('kisiSayisi') or 0)}" for o, g, k, a, b in sec]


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
                        y.append((ad, f"• {'🟢' if p > 0 else '🔻'} <b>{esc(ad)}</b> %{p:+.1f} ({fiyat_yaz(son.iloc[-1])})"))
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
            tr = next((v for k, v in kalip if re.search(k, al_("title"))), None)
            if tr and bas <= z.date() <= bit:
                y.append(("M" + al_("link"), f"• 🏦 <b>{tr}</b> ({z:%d.%m.%Y %H:%M}) · <a href=\"{esc(al_('link'))}\">{ad}</a>"))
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
             "sektor": i.get("sector", "?"), "fin": i.get("sector") == "Financial Services"}
        o["pd"] = pdeg / (ozs * kur) if ozs else None
        if not tam:
            return o
        if i.get("targetMeanPrice") and i.get("numberOfAnalystOpinions") and not sembol.endswith(".IS"):
            h = i["targetMeanPrice"]
            o["hdf"] = [h, i.get("targetLowPrice") or h, i.get("targetHighPrice") or h, int(i["numberOfAnalystOpinions"]),
                        round(100 * (h / o["fiyat"] - 1), 1)]
        gunu = lambda ad: datetime.fromtimestamp(i[ad], TSI).date() if i.get(ad) else None
        o["takvim"] = [(gunu("earningsTimestampStart") or gunu("earningsTimestamp"), "bilanço"), (gunu("exDividendDate"), "temettü hak kullanımı")]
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
        if (o.get(ad) or 0) > 0 and med(o, ad):
            d.append(o["fiyat"] * med(o, ad) / o[ad])
    m = med(o, "fdf")
    if o.get("fdf") and m and o.get("fd"):
        x = (o["fd"] / o["fdf"] * m - (o["fd"] - o["pdeg"])) / (o["pdeg"] / o["fiyat"])
        if x > 0:
            d.append(x)
    return [round(min(d), 2), round(max(d), 2), len(d)] if len(d) >= 2 else None


def puanla(sirketler, bist):
    grup = {}
    for o in sirketler:
        grup.setdefault(o["sektor"], []).append(o)

    def med(o, ad):
        akran = [x[ad] for x in grup[o["sektor"]] if (x.get(ad) or 0) > 0]
        o[ad + "_t"] = "sektör"
        if len(akran) < 3:         # sektörde az şirket varsa endeks medyanı
            akran = [x[ad] for x in sirketler if (x.get(ad) or 0) > 0]
            o[ad + "_t"] = "endeks"
        return statistics.median(akran) if akran else None

    for o in sirketler:
        k = {}
        fk, m = o.get("fk"), med(o, "fk")
        if fk and m:
            sek = [x["fk"] for x in grup[o["sektor"]] if (x.get("fk") or 0) > 0]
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
        if bist and kum and (fk or 0) > 0 and (o.get("pd") or 0) > 0 and m and med(o, "pd"):
            o["pot"] = potansiyel(kum[0], o["fiyat"], o["pdeg"] / o["fiyat"], kum[1], fk, o["pd"], m, med(o, "pd"))
    return sirketler


def bilanco_raporu():
    y, kayit = [f"📊 <b>BİLANÇO TARAMASI</b> {simdi():%d.%m.%Y}"], {}
    for ad, liste, bist in (("NASDAQ 100", NASDAQ, False), ("BIST 100", [k + ".IS" for k in bist100()], True)):
        veri = []
        for s in liste:
            o = oranlar(s, tam=True)
            if o.get("bil"):
                veri.append(o)
            time.sleep(0.5)
        puanla(veri, bist)
        if bist:
            try:
                hedef = kurum_hedefleri([o["kod"] for o in veri])
            except Exception as e:
                print("Kurum hedefleri:", e)
                hedef = {}
            for o in veri:
                if o["kod"] in hedef and 0.2 < hedef[o["kod"]][0] / o["fiyat"] < 10:   # bölünme sonrası bayat hedefleri ele
                    h = hedef[o["kod"]]
                    o["hdf"] = [*h[:4], round(100 * (h[0] / o["fiyat"] - 1), 1)]
                    son = {}
                    for ad, g, v, _ in h[4]:
                        son.setdefault(ad, v)
                    o["tavsiye"] = ", ".join(f"{v} {n}" for v, n in statistics_say(list(son.values())[:h[3]]))
        for o in veri:
            kayit[o["kod"]] = {a: round(o[a], 2) if isinstance(o[a], float) else o[a]
                               for a in ("fk", "fk_m", "fk_t", "pd", "pd_m", "pd_t", "pio", "hdf", "adil", "usd") if o.get(a) is not None}
        y.append(f"\n<b>{ad}</b> ({len(veri)}/{len(liste)} şirket okunabildi)\n<b>Tabloya en çok uyan 10 şirket</b>")
        for o in sorted(veri, key=lambda o: -o["puan"])[:10]:
            ek = [oran_metni(o) + (" · sektörün en düşük F/K'sı" if o.get("fknot") else ""),
                  f"Net borç/FAVÖK {o['nbf']:.1f}" if o.get("nbf") is not None else "",
                  "⚠️ kaldıraç %70 üstü" if (o.get("kald") or 0) > 70 else "", "banka/finans" if o["fin"] else ""]
            y.append(f"• <b>{o['kod']}</b> {sum(o['k'].values())}/{len(o['k'])} kriter · {', '.join(e for e in ek if e)} · dönem {o['bil']:%m/%Y}")
        h15 = sorted((o for o in veri if o.get("hdf") and o["hdf"][3] >= 3), key=lambda o: -o["hdf"][4])[:15]
        y.append("\n<b>Kurum hedefleri: ortalama hedefi fiyatına göre en yüksek 15 şirket (en az 3 kurum)</b>")
        for o in h15:
            ort, dus, yuk, n, f = o["hdf"]
            y.append(f"• <b>{o['kod']}</b> {o['fiyat']:.2f} → ort. {para(ort, o['usd'])} (%{f:+.0f}) · en düşük {dus:.2f}, en yüksek {yuk:.2f} · {n} kurum"
                     + (f" · {esc(o['tavsiye'])}" if o.get("tavsiye") else ""))
        y.append(f"Kaynak: {'hedeffiyat.com.tr' if bist else 'Yahoo Finance'}. Hedef fiyat garanti değildir." if h15 else "Kurum hedefleri okunamadı.")
        ucuz = sorted((o for o in veri if o.get("adil") and o["adil"][0] > o["fiyat"]), key=lambda o: -o["adil"][0] / o["fiyat"])[:15]
        y.append("\n<b>Adil değer aralığının altında işlem görenler (emsal çarpan yöntemi, en çok 15)</b>")
        for o in ucuz:
            y.append(f"• <b>{o['kod']}</b> {o['fiyat']:.2f} → {o['adil'][0]:.2f}-{para(o['adil'][1], o['usd'])} · Neden: "
                     f"{o['adil'][2]} çarpanın hepsi sektörün altında · Güven: {'orta' if o['adil'][1] < 1.5 * o['adil'][0] else 'düşük'}")
        y.append("Sektör ortancasına göre kaba hesaptır; DCF değildir." if ucuz else "Yok.")
        g0 = simdi().date()
        yakin = sorted((g, o["kod"], ad) for o in veri for g, ad in o.get("takvim", []) if g and g0 <= g <= g0 + timedelta(days=14))[:30]
        if yakin:
            y.append("\n<b>Önümüzdeki 14 gün</b>")
            y += [f"• {g:%d.%m} <b>{k}</b> {ad}" for g, k, ad in yakin]
        if bist:
            y.append("\n<b>Potansiyel değer (Excel formülü), güncel fiyatın üstünde olanlar</b>")
            p = sorted((o for o in veri if o.get("pot") and o["pot"] > o["fiyat"]), key=lambda o: -o["pot"] / o["fiyat"])
            for o in p:
                f = 100 * (o["pot"] / o["fiyat"] - 1)
                sinif = "Az fırsat" if f <= 10 else "Orta fırsat" if f <= 25 else "Yüksek fırsat" if f <= 50 else "Çok büyük fırsat"
                y.append(f"• <b>{o['kod']}</b> {o['fiyat']:.2f} → {o['pot']:.2f} TL (%{f:+.0f}) {sinif} · {o['kum'][0]}Ç\n  {oran_metni(o)}")
            if not p:
                y.append("Yok.")
            y.append(f"Hesaplanabilen: {sum(1 for o in veri if o.get('pot'))}/{len(liste)} şirket")
    d = durum_oku()                # haberlerin altında göstermek için sakla
    if kayit:
        d["oran"] = {"tarih": f"{simdi():%d.%m.%Y}", "sirket": kayit}
        durum_yaz(d)
    gonder("\n".join(y))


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
    gor, y = set(d["gorulen"]), []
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
        if hs:
            y.append(f"\n<b>{p}</b>")
            for h in sorted(hs, key=lambda h: (h["kural"], h["zaman"])):
                y.append(f"<i>{h['kural']}) {KURAL[h['kural']]}</i>\n" + (haber_yaz(h)))
    if fiyat:
        y.append("\n<b>DİĞER VARLIKLAR</b>\n" + "\n".join(m for _, m in fiyat))
    if y:
        gonder(f"🔴 CANLI / ANLIK GELİŞME\nKontrol: {z:%d.%m.%Y %H:%M}\n" + "\n".join(y) + ("\n\n⚠️ " + "; ".join(eksik) if eksik else ""))
    elif any("taranamadı" in e for e in eksik):
        gonder(f"⚠️ {z:%H:%M} taraması eksik: " + "; ".join(eksik))
    elif HABER_YOK_MESAJI:
        gonder("Saatlik tarama sonucu: Önemli yeni haber yok. (KAP, SEC, kripto, emtia, döviz, endeksler)")
    durum_yaz(d)                   # Telegram hata verirse buraya gelinmez, haber sonraki saatte tekrar denenir


def rapor(baslik, bas, bit, kat):
    haber, eksik = topla(bas, bit)
    y = [f"<b>{baslik}</b>\nDönem: {bas:%d.%m.%Y}" + (f" - {bit:%d.%m.%Y}" if bit != bas else "")]
    for p, hs in haber.items():
        y.append(f"\n━━━ <b>{p}</b> ━━━")
        for k in range(1, 10):
            y.append(f"\n<b>{k}) {KURAL[k]}</b>")
            grup = sorted((h for h in hs if h["kural"] == k), key=lambda h: h["zaman"], reverse=True)
            if k == 1:             # aynı şirketin günlük geri alımlarında yalnız sonuncu
                grup = list({h["kod"]: h for h in reversed(grup)}.values())
            satir = [haber_yaz(h) for h in grup[:SINIR]]
            if len(grup) > SINIR:
                satir.append(f"…ve {len(grup) - SINIR} bildirim daha")
            if k == 6:             # BIST'te en çok 40 rapor satırı
                try:
                    satir = analist(bas, bit)[:25] if p == "NASDAQ 100" else kurum_raporlari(bist100(), bas, bit)[:40]
                except Exception as e:
                    print("Kurum raporları:", e)
                    satir = ["Kurum raporları okunamadı."]
            if k == 7 and p == "NASDAQ 100":
                satir = ["Bu kural BIST için takip ediliyor."]
            if k == 7 and p == "BIST 100" and bit > bas:
                try:
                    satir += bebek_fonlar(bit)
                except Exception as e:
                    print("TEFAS:", e)
                    satir.append("Bebek fonlar taranamadı (TEFAS).")
            bozuk = any(("SEC taranamadı" if p == "NASDAQ 100" else "KAP taranamadı") in e for e in eksik)
            y += satir or ["Taranamadı." if bozuk else "Önemli haber yok."]
    y.append(f"\n━━━ <b>DİĞER VARLIKLAR</b> ━━━\n\n<b>10) {KURAL[10]}</b>")
    y += [m for _, m in makro(bas, bit) + piyasa(bas, bit, kat)] or ["Önemli haber yok."]
    if eksik:
        y.append("\n⚠️ " + "; ".join(eksik))
    gonder("\n".join(y))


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
    komut = sys.argv[1] if len(sys.argv) > 1 else "saatlik"
    dun = simdi().date() - timedelta(days=1)
    {"saatlik": saatlik, "bilanco": bilanco_raporu,
     "test": lambda: rapor("🧪 DENEME RAPORU", dun, dun, 1)}[komut]()


if __name__ == "__main__":
    main()
