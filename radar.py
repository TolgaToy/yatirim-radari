# YATIRIM RADARI - Telegram botu (Claude kullanmaz)
# GitHub Actions her saat bir kez çalıştırır. Token ve e-posta GitHub "Secrets" bölümünden gelir, buraya yazma.
import html, json, os, re, statistics, sys, time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
import yfinance as yf

# ================== AYARLAR ==================
HABER_YOK_MESAJI = True           # False: saatlik "haber yok" mesajı gelmez
ESIK = {"Kripto": 5, "Emtia": 3, "Döviz": 1, "Endeks": 2}   # günlük % hareket eşiği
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
              "Doğal gaz": "NG=F", "Bakır": "HG=F", "Buğday": "ZW=F", "Mısır": "ZC=F"},
    "Döviz": {"USD/TRY": "TRY=X", "EUR/USD": "EURUSD=X", "USD/JPY": "JPY=X", "USD/CNY": "CNY=X"},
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


def tl(x):
    for b, ad in ((1e9, "milyar"), (1e6, "milyon")):
        if abs(x) >= b:
            return f"{x / b:,.2f} {ad} TL".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{x:,.0f} TL".replace(",", ".")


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
        oran = f"<b>%{100 * tutar * kur / ciro:.2f}</b>"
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
    if h["kural"] in (1, 2, 3, 4, 5):
        try:
            t = kap_metin(h["no"])
            if h["kural"] == 1:
                ek = geri_alim(t, h["kod"])
            elif h["kural"] == 3:
                ek = temettu(t, h["kod"]) + esc(aciklama(t))
            else:
                ek = esc(aciklama(t)) + (sozlesme(t, h["kod"], h["zaman"].date()) if h["kural"] == 4 else "")
        except Exception as e:
            print("Ayrıntı okunamadı:", h["id"], e)
        time.sleep(0.4)
    baslik = h["ozet"] if len(h["ozet"]) > 3 and h["ozet"] != h["konu"] else h["konu"]
    return (f"• <b>{h['kod']}</b> {esc(baslik)}\n  {h['zaman']:%d.%m.%Y %H:%M} · "
            f"<a href=\"{KAP}/tr/Bildirim/{h['no']}\">KAP</a>" + (f"\n  {ek}" if ek else ""))


# ---------- SEC ----------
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
            if form.startswith("8-K") and m:
                kural, ad = m[0][0], " + ".join(x[1] for x in m)
            elif form in ("10-Q", "10-K", "20-F"):
                kural, ad = (8, "Çeyreklik rapor") if form == "10-Q" else (9, "Yıllık rapor")
            elif form == "6-K":
                kural, ad = 5, "Yabancı şirket bildirimi"
            else:
                continue
            no = r["accessionNumber"][i]
            haberler.append({"id": "S" + no, "kural": kural, "kod": s, "zaman": z, "metin":
                             f"• <b>{s}</b> {ad} ({form})\n  {z:%d.%m.%Y %H:%M} · <a href=\"https://www.sec.gov/Archives/"
                             f"edgar/data/{cik}/{no.replace('-', '')}/{r['primaryDocument'][i]}\">SEC</a>"})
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
                        y.append((ad, f"• {'🟢' if p > 0 else '🔻'} <b>{esc(ad)}</b> %{p:+.1f} ({son.iloc[-1]:,.4g})"))
            except Exception as e:
                print("Fiyat alınamadı:", s, e)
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
        kar, fav, ciro = i.get("netIncomeToCommon"), i.get("ebitda"), i.get("totalRevenue")
        o["fk"] = pdeg / (kar * kur) if kar else None
        o["roe"] = kar / ozs if kar and ozs and ozs > 0 else None
        qg = t.quarterly_income_stmt
        o["kar_q"] = (al(qg, "Net Income", 0), al(qg, "Net Income", 4))
        o["bil"], o["ozs"] = qg.columns[0].date(), (ozs, al(qb, "Stockholders Equity", 1))
        if not o["fin"]:
            nb = (i.get("totalDebt") or 0) - (i.get("totalCash") or 0)
            fd = pdeg + nb * kur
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


def puanla(sirketler, bist):
    grup = {}
    for o in sirketler:
        grup.setdefault(o["sektor"], []).append(o)

    def med(o, ad):
        akran = [x[ad] for x in grup[o["sektor"]] if (x.get(ad) or 0) > 0]
        if len(akran) < 3:         # sektörde az şirket varsa endeks medyanı
            akran = [x[ad] for x in sirketler if (x.get(ad) or 0) > 0]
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
        o["k"], o["puan"] = k, (sum(k.values()) / len(k) if len(k) >= 4 else 0)
        kum = o.get("kum")
        if bist and kum and (fk or 0) > 0 and (o.get("pd") or 0) > 0 and m and med(o, "pd"):
            o["pot"] = potansiyel(kum[0], o["fiyat"], o["pdeg"] / o["fiyat"], kum[1], fk, o["pd"], m, med(o, "pd"))
    return sirketler


def bilanco_raporu():
    y = [f"📊 <b>BİLANÇO TARAMASI</b> {simdi():%d.%m.%Y}"]
    for ad, liste, bist in (("NASDAQ 100", NASDAQ, False), ("BIST 100", [k + ".IS" for k in bist100()], True)):
        veri = []
        for s in liste:
            o = oranlar(s, tam=True)
            if o.get("bil"):
                veri.append(o)
            time.sleep(0.5)
        puanla(veri, bist)
        y.append(f"\n<b>{ad}</b> ({len(veri)}/{len(liste)} şirket okunabildi)\n<b>Tabloya en çok uyan 10 şirket</b>")
        for o in sorted(veri, key=lambda o: -o["puan"])[:10]:
            ek = [f"F/K {o['fk']:.1f}{o.get('fknot', '')}" if o.get("fk") else "", f"PD/DD {o['pd']:.2f}" if o.get("pd") else "",
                  f"Net borç/FAVÖK {o['nbf']:.1f}" if o.get("nbf") is not None else "",
                  f"Piotroski {o['pio']}" if o.get("pio") is not None else "",
                  "⚠️ kaldıraç %70 üstü" if (o.get("kald") or 0) > 70 else "", "banka/finans" if o["fin"] else ""]
            y.append(f"• <b>{o['kod']}</b> {sum(o['k'].values())}/{len(o['k'])} kriter · {', '.join(e for e in ek if e)} · dönem {o['bil']:%m/%Y}")
        if bist:
            y.append("\n<b>Potansiyel değer (Excel formülü), güncel fiyatın üstünde olanlar</b>")
            p = sorted((o for o in veri if o.get("pot") and o["pot"] > o["fiyat"]), key=lambda o: -o["pot"] / o["fiyat"])
            for o in p:
                f = 100 * (o["pot"] / o["fiyat"] - 1)
                sinif = "Az fırsat" if f <= 10 else "Orta fırsat" if f <= 25 else "Yüksek fırsat" if f <= 50 else "Çok büyük fırsat"
                y.append(f"• <b>{o['kod']}</b> {o['fiyat']:.2f} → {o['pot']:.2f} TL (%{f:+.0f}) {sinif} · {o['kum'][0]}Ç")
            if not p:
                y.append("Yok.")
            y.append(f"Hesaplanabilen: {sum(1 for o in veri if o.get('pot'))}/{len(liste)} şirket")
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
    fiyat = [(f"F{z.date()}{ad}", m) for ad, m in piyasa(z.date(), z.date())]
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
                y.append(f"<i>{h['kural']}) {KURAL[h['kural']]}</i>\n" + (h.get("metin") or kap_yaz(h)))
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
            satir = [h.get("metin") or kap_yaz(h) for h in grup[:SINIR]]
            if len(grup) > SINIR:
                satir.append(f"…ve {len(grup) - SINIR} bildirim daha")
            if k == 6:
                satir = analist(bas, bit)[:25] if p == "NASDAQ 100" else ["Bu alan taranmıyor (ücretsiz kaynak yok)."]
            if k in (1, 2, 3, 7) and p == "NASDAQ 100" and not satir:
                satir = ["Ayrı taranmıyor; varsa 5. başlıktaki SEC bildirimlerinde."]
            bozuk = any(("SEC taranamadı" if p == "NASDAQ 100" else "KAP taranamadı") in e for e in eksik)
            y += satir or ["Taranamadı." if bozuk else "Önemli haber yok."]
    y.append(f"\n━━━ <b>DİĞER VARLIKLAR</b> ━━━\n\n<b>10) {KURAL[10]}</b>")
    y += [m for _, m in piyasa(bas, bit, kat)] or ["Önemli haber yok."]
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
    komut = sys.argv[1] if len(sys.argv) > 1 else "saatlik"
    dun = simdi().date() - timedelta(days=1)
    {"saatlik": saatlik, "bilanco": bilanco_raporu,
     "test": lambda: rapor("🧪 DENEME RAPORU", dun, dun, 1)}[komut]()


if __name__ == "__main__":
    main()
