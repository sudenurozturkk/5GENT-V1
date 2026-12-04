"""Kırmızı takım operasyonu: ortak pano (blackboard) üzerinden haberleşen çok-bakışlı ajan ekibi.

Turlar:
  T0 KEŞİF       lider giriş noktalarını çıkarır, farklı senaryolar yazar, bakış açılarına dağıtır
  T1 HİPOTEZ     her senaryo atanan uzmanlarca bağımsız incelenir; hipotezler panoya yazılır
  T2 ÇAPRAZ      her uzman diğerlerinin hipotezlerine itiraz/destek/zincir ile tepki verir
  T3 SEÇİM       pano puanı (deterministik) + liderin gerekçeli seçimi
  T4 KANIT       seçilenler ortak kanıt hattından geçer (kanıtçı, K1, K2, denetçi, D1, yamacı, Y1, Y2)
  T5 GERİ BESLEME kanıt sonuçları panoya döner; çürüyen senaryoların uzmanları yeni hipotez önerir,
                 en güçlüsü bir kez daha kanıt hattına girer
Panoya yalnız orkestratör yazar; uzmanlar panoyu görevlerinde okur, yapılandırılmış çıktıyla yazar.
"""
import json
import os
import time

from .ekip_roller import BAKIS, kaydet_roller

kaydet_roller()


class Pano:
    def __init__(self, yol):
        self.yol = yol
        self.iletiler = []

    ISARET = ("tur_bitti", "inceleme_bitti", "capraz_bitti")   # iç kontrol noktaları: ajanlar bunlara atıf yapmaz

    def ekle(self, yazar, tur, icerik, hedef=None):
        if tur in self.ISARET:
            pid = "M%d" % (sum(1 for i in self.iletiler if i["tur"] in self.ISARET) + 1)
        else:
            pid = "P%d" % (sum(1 for i in self.iletiler if i["tur"] not in self.ISARET) + 1)
        ileti = {"id": pid, "yazar": yazar, "tur": tur, "hedef": hedef, "icerik": icerik,
                 "zaman": round(time.time(), 1)}
        self.iletiler.append(ileti)
        with open(self.yol, "a") as f:
            f.write(json.dumps(ileti, ensure_ascii=False) + "\n")
        return pid

    def yukle(self):
        """Kalıcılık: önceki koşumun panosunu yükler (kaldığı yerden devam için)."""
        if os.path.exists(self.yol):
            self.iletiler = [json.loads(l) for l in open(self.yol) if l.strip()]
        return len(self.iletiler)

    def var_mi(self, ileti_turu, **alan):
        return any(i["tur"] == ileti_turu and all(i["icerik"].get(k) == v for k, v in alan.items()) for i in self.iletiler)

    def bul(self, pid):
        return next((i for i in self.iletiler if i["id"] == pid), None)

    def hipotezler(self):
        return [i for i in self.iletiler if i["tur"] == "hipotez"]

    def tepkiler(self, pid):
        return [i for i in self.iletiler if i["hedef"] == pid and i["tur"] in ("itiraz", "destek", "zincir")]

    def puan(self, pid):
        """Deterministik pano puanı: uzman güveni + çapraz tepkiler. Liderin seçimine girdi olur."""
        h = self.bul(pid)
        p = float(h["icerik"].get("guven") or 0)
        for t in self.tepkiler(pid):
            p += {"destek": 0.15, "zincir": 0.10, "itiraz": -0.25}[t["tur"]]
        return round(p, 2)

    def ozet(self, haric_yazar=None, sinir=9000):
        """Panonun okunur özeti (uzman görevlerine eklenir)."""
        s = []
        for i in self.iletiler:
            c = i["icerik"]
            if i["tur"] == "senaryo":
                s.append("[%s] SENARYO (%s): %s | giriş: %s | işlevler: %s" % (
                    i["id"], i["yazar"], c.get("baslik"), c.get("giris_noktasi"), ", ".join(c.get("hedef_islevler", []))))
            elif i["tur"] == "hipotez":
                if haric_yazar and i["yazar"] == haric_yazar:
                    etiket = "SENİN HİPOTEZİN"
                else:
                    etiket = "HİPOTEZ"
                s.append("[%s] %s (%s, senaryo %s) %s:%s [%s, güven %.2f, pano puanı %.2f]\n      %s\n      saldırgan yolu: %s\n      tetikleyici: %s" % (
                    i["id"], etiket, i["yazar"], c.get("_senaryo"), c.get("islev"), c.get("satir"), c.get("tur"),
                    float(c.get("guven") or 0), self.puan(i["id"]), c.get("aciklama"), c.get("saldirgan_yolu"),
                    c.get("tetikleyici")))
            elif i["tur"] in ("itiraz", "destek", "zincir"):
                s.append("[%s] %s -> %s (%s): %s" % (i["id"], i["tur"].upper(), i["hedef"], i["yazar"], c.get("gerekce")))
            elif i["tur"] == "kanit":
                s.append("[%s] KANIT SONUCU -> %s: %s" % (i["id"], i["hedef"], c.get("sonuc")))
        metin = "\n".join(s)
        return metin if len(metin) <= sinir else "...(eski iletiler kısaltıldı)...\n" + metin[-sinir:]


class Operasyon:
    def __init__(self, ork, en_cok_senaryo=3, en_cok_kanit=3):
        self.ork = ork
        self.pano = Pano(os.path.join(ork.calisma, "pano.jsonl"))
        self.en_cok_senaryo = en_cok_senaryo
        self.en_cok_kanit = en_cok_kanit
        self.sonuc = {"senaryolar": [], "secim": None, "bulgular": [], "turlar": {}}

    def _uzman_hipotezlerini_yaz(self, bakis, senaryo_id, cikti):
        yazilan = []
        c = cikti if isinstance(cikti, dict) else {}
        liste = lambda v: v if isinstance(v, list) else []   # model alanı liste yerine metin döndürebilir (op1b)
        for h in liste(c.get("hipotezler")) + liste(c.get("yeni_hipotezler")):
            if isinstance(h, dict) and h.get("islev") and h.get("aciklama"):
                h = dict(h, _senaryo=senaryo_id)
                yazilan.append(self.pano.ekle(bakis, "hipotez", h))
        return yazilan

    # ------------------------------------------------------------ T0
    def kesif(self, kapsam):
        onceki = [i["id"] for i in self.pano.iletiler if i["tur"] == "senaryo"]
        if onceki:                                   # devam: keşif zaten yapılmış
            self.sonuc["senaryolar"] = onceki
            self.sonuc["turlar"]["T0"] = "devam: %d senaryo panodan" % len(onceki)
            return
        t = time.time()
        c = self.ork.rol("lider", "KAPSAM: %s\nGiriş noktalarını çıkar ve en çok %d farklı senaryo yaz." % (
            kapsam, self.en_cok_senaryo)) or {}
        for s in c.get("senaryolar", [])[: self.en_cok_senaryo]:
            if not isinstance(s, dict) or not s.get("hedef_islevler"):
                continue
            s["bakis_acilari"] = [b for b in s.get("bakis_acilari", []) if b in BAKIS][:2] or ["bellek"]
            self.sonuc["senaryolar"].append(self.pano.ekle("lider", "senaryo", s))
        self.pano.ekle("orkestrator", "tur_bitti", {"tur": "T0"})
        self.sonuc["turlar"]["T0"] = round(time.time() - t)

    # ------------------------------------------------------------ T1
    def _tur_bitti_mi(self, tur):
        if self.pano.var_mi("tur_bitti", tur=tur):
            return True
        # işaretsiz eski panolar için yedek kural: sonraki turun izi varsa bu tur bitmiştir
        sonraki = {"T1": ("itiraz", "destek", "zincir", "secim", "kanit"), "T2": ("secim", "kanit")}.get(tur, ())
        return any(i["tur"] in sonraki for i in self.pano.iletiler)

    def hipotez_turu(self):
        if self._tur_bitti_mi("T1"):
            self.sonuc["turlar"]["T1"] = "devam: panoda tamamlanmış"
            return
        t = time.time()
        for sid in self.sonuc["senaryolar"]:
            s = self.pano.bul(sid)["icerik"]
            for b in s["bakis_acilari"]:
                if self.pano.var_mi("inceleme_bitti", senaryo=sid, bakis=b):
                    continue
                gorev = ("SENARYO %s: %s\nGiriş noktası: %s\nVeri yolu: %s\nHedef işlevler: %s\nLider gerekçesi: %s\n"
                         "Bu senaryoyu KENDİ bakış açınla incele ve hipotezlerini bildir." % (
                             sid, s.get("baslik"), s.get("giris_noktasi"), s.get("veri_yolu"),
                             ", ".join(s["hedef_islevler"]), s.get("gerekce")))
                self._uzman_hipotezlerini_yaz(b, sid, self.ork.rol("uzman_" + b, gorev))
                self.pano.ekle("orkestrator", "inceleme_bitti", {"senaryo": sid, "bakis": b})
        self.pano.ekle("orkestrator", "tur_bitti", {"tur": "T1"})
        self.sonuc["turlar"]["T1"] = round(time.time() - t)

    # ------------------------------------------------------------ T2
    def capraz_tur(self):
        if self._tur_bitti_mi("T2"):
            self.sonuc["turlar"]["T2"] = "devam: panoda tamamlanmış"
            return
        t = time.time()
        katilanlar = sorted({h["yazar"] for h in self.pano.hipotezler()})
        if len(katilanlar) < 2 and len(self.pano.hipotezler()) < 2:
            self.sonuc["turlar"]["T2"] = "atlandı (incelenecek hipotez yok)"
            return
        bakislar = sorted({b for sid in self.sonuc["senaryolar"] for b in self.pano.bul(sid)["icerik"]["bakis_acilari"]})
        isaretsiz = not any(i["tur"] in Pano.ISARET for i in self.pano.iletiler)
        for b in bakislar:
            if self.pano.var_mi("capraz_bitti", bakis=b):
                continue
            if isaretsiz and any(i["yazar"] == b and i["tur"] in ("itiraz", "destek", "zincir") for i in self.pano.iletiler):
                continue           # işaretsiz eski pano: tepki yazmış uzmanın çapraz turu bitmiş sayılır (çift tepki olmasın)
            gorev = "ORTAK PANO:\n%s\n\nSen '%s' uzmanısın. Diğerlerinin hipotezlerine tepki ver." % (
                self.pano.ozet(haric_yazar=b), b)
            c = self.ork.rol("uzman_" + b + "_capraz", gorev) or {}
            for tp in [x for x in (c.get("tepkiler") or []) if isinstance(x, dict)]:
                h = self.pano.bul(tp.get("hedef", ""))
                if not h or h["tur"] != "hipotez" or h["yazar"] == b or tp.get("tur") not in ("itiraz", "destek", "zincir"):
                    continue                     # geçersiz hedef ya da kendi hipotezine tepki: yok sayılır
                self.pano.ekle(b, tp["tur"], {"gerekce": tp.get("gerekce", "")}, hedef=h["id"])
            self._uzman_hipotezlerini_yaz(b, "capraz", {"yeni_hipotezler": c.get("yeni_hipotezler", [])})
            self.pano.ekle("orkestrator", "capraz_bitti", {"bakis": b})
        self.pano.ekle("orkestrator", "tur_bitti", {"tur": "T2"})
        self.sonuc["turlar"]["T2"] = round(time.time() - t)

    # ------------------------------------------------------------ T3
    def _kapsamda(self, h):
        f = getattr(self.ork, "kapsamda_mi", None)
        return True if f is None else f(h["icerik"].get("islev", ""))

    def secim(self, adet):
        onceki = [i for i in self.pano.iletiler if i["tur"] == "secim"]
        if onceki:
            return onceki[-1]["icerik"]["secilenler"][:adet]
        # kapsam süzgeci: tanımı hedef dizinlerinde olmayan işlev kanıt ortamında derlenemez (op1d: src/mme)
        hip = sorted([h for h in self.pano.hipotezler() if self._kapsamda(h)], key=lambda h: -self.pano.puan(h["id"]))
        if not hip:
            return []
        tablo = "\n".join("%s puan=%.2f %s" % (h["id"], self.pano.puan(h["id"]), h["icerik"].get("islev")) for h in hip)
        c = self.ork.rol("lider_secim", "ORTAK PANO:\n%s\n\nPUAN TABLOSU:\n%s\n\nKanıt hattına en çok %d hipotez seç." % (
            self.pano.ozet(), tablo, adet)) or {}
        # KARMA SEÇİM (26 Kasım operasyonundan ders): lider en yüksek puanlı hipotezleri "kendi adım bütçem
        # bitti" diye eledi ve gerçek hatayı (ogs_fqdn_parse) kanıt hattından düşürdü. Artık:
        #  (1) yerlerin yarısı (en az 1) PANO PUANI TABANI: en yüksek puanlı, farklı işlevlerdeki hipotezler; lider eleyemez
        #  (2) kalan yerler liderin gerekçeli seçimi; (3) boş kalırsa puan sırasıyla, işlev çeşitliliği gözetilerek doldurulur.
        # Taban oranı 1/2 -> 2/3 (op1 ve op1b: iki koşumda da lider en yüksek puanlıları kanıta göndermedi;
        # gerçek hata panoda 2. sıradaydı ve 1 yerlik tabana sığmadı). n=2 gözlem: ayar, kanıt değil.
        taban_sayi = max(1, -(-2 * adet // 3))
        taban, islevler = [], set()
        for h in hip:
            if len(taban) >= taban_sayi:
                break
            if h["icerik"].get("islev") not in islevler:
                taban.append(h["id"]); islevler.add(h["icerik"].get("islev"))
        secilen = list(taban)
        for s in c.get("secilenler", []) or []:
            # model şemadan sapabilir: {"hipotez": "P7"} yerine düz "P7" döndürebilir (26 Kasım op1b)
            pid = s.get("hipotez", "") if isinstance(s, dict) else (s if isinstance(s, str) else "")
            h = self.pano.bul(pid)
            if h and h["tur"] == "hipotez" and h["id"] not in secilen and len(secilen) < adet and self._kapsamda(h):
                secilen.append(h["id"]); islevler.add(h["icerik"].get("islev"))
        for h in hip:                          # doldurma: önce yeni işlevler, sonra kalanlar
            if len(secilen) >= adet:
                break
            if h["id"] not in secilen and h["icerik"].get("islev") not in islevler:
                secilen.append(h["id"]); islevler.add(h["icerik"].get("islev"))
        for h in hip:
            if len(secilen) >= adet:
                break
            if h["id"] not in secilen:
                secilen.append(h["id"])
        secilen = secilen[:adet]
        c = dict(c, taban=taban)
        self.pano.ekle("lider", "secim", {"secilenler": secilen, "lider": c})
        return secilen

    # ------------------------------------------------------------ T4
    def kanit_turu(self, secilenler, goruldu):
        for pid in secilenler:
            if any(i["tur"] == "kanit" and i["hedef"] == pid for i in self.pano.iletiler):
                continue                              # devam: bu hipotez zaten kanıt hattından geçti
            h = self.pano.bul(pid)["icerik"]
            tepkiler = self.pano.tepkiler(pid)
            ek = ""
            if tepkiler:
                ek = "\nEkip tepkileri (itirazlar dahil; harness'i bunlara göre kur):\n" + "\n".join(
                    "- %s (%s): %s" % (t["tur"], t["yazar"], t["icerik"].get("gerekce")) for t in tepkiler)
            b = self.ork.hipotez_kanitla(h["islev"], {k: v for k, v in h.items() if not k.startswith("_")},
                                         goruldu, ek_baglam=ek)
            b["pano_id"] = pid
            self.sonuc["bulgular"].append(b)
            json.dump(self.sonuc, open(os.path.join(self.ork.calisma, "operasyon.json"), "w"), ensure_ascii=False, indent=1)
            self.pano.ekle("orkestrator", "kanit", {"sonuc": b.get("sonuc"),
                                                     "kapilar": [a for a in b["asamalar"] if set(a) & {"T", "F", "K1", "K2", "D1", "D2", "Y1", "Y2"}]},
                           hedef=pid)

    # ------------------------------------------------------------ T5
    def geri_besleme(self, goruldu):
        curuyen = [b for b in self.sonuc["bulgular"] if not str(b.get("sonuc", "")).startswith("dogrulandi")]
        if not curuyen:
            self.sonuc["turlar"]["T5"] = "atlandı (çürüyen hipotez yok)"
            return
        t = time.time()
        once = len(self.pano.hipotezler())
        for b in sorted({self.pano.bul(x["pano_id"])["yazar"] for x in curuyen if x.get("pano_id")}):
            if b not in BAKIS:
                continue
            gorev = ("ORTAK PANO (kanıt sonuçları dahil):\n%s\n\nHipotezlerinden bazıları kanıtlanamadı ya da "
                     "reddedildi. Kanıt sonuçlarından ders çıkar: aynı şeyi tekrar etme; ya itiraz/destek ver ya da "
                     "FARKLI bir saldırgan yolu/işlev öner." % self.pano.ozet(haric_yazar=b))
            c = self.ork.rol("uzman_" + b + "_capraz", gorev) or {}
            for tp in [x for x in (c.get("tepkiler") or []) if isinstance(x, dict)]:
                h = self.pano.bul(tp.get("hedef", ""))
                if h and h["tur"] == "hipotez" and h["yazar"] != b and tp.get("tur") in ("itiraz", "destek", "zincir"):
                    self.pano.ekle(b, tp["tur"], {"gerekce": tp.get("gerekce", "")}, hedef=h["id"])
            self._uzman_hipotezlerini_yaz(b, "geri-besleme", {"yeni_hipotezler": c.get("yeni_hipotezler", [])})
        yeni = [h for h in self.pano.hipotezler()[once:] if self._kapsamda(h)]
        if yeni:
            en_iyi = max(yeni, key=lambda h: self.pano.puan(h["id"]))
            self.kanit_turu([en_iyi["id"]], goruldu)
        self.sonuc["turlar"]["T5"] = round(time.time() - t)

    def calistir(self, kapsam, devam=False):
        goruldu = set()
        if devam:
            n = self.pano.yukle()
            self.ork.kaydet({"olay": "operasyon_devam", "pano_ileti": n})
        self.ork.kaydet({"olay": "operasyon_basla", "kapsam": kapsam})
        self.kesif(kapsam)
        if not self.sonuc["senaryolar"]:
            self.ork.kaydet({"olay": "operasyon_bitti", "neden": "senaryo yok"})
            return self.sonuc
        self.hipotez_turu()
        if not self._butce_var("T2"):
            return self._bitir()
        self.capraz_tur()
        t = time.time()
        secilen = self.secim(self.en_cok_kanit)
        self.sonuc["secim"] = secilen
        self.kanit_turu(secilen, goruldu)
        self.sonuc["turlar"]["T3+T4"] = round(time.time() - t)
        if self._butce_var("T5"):
            self.geri_besleme(goruldu)
        return self._bitir()

    def _butce_var(self, tur):
        b = self.ork.butce
        if b and b.toparlanmali():
            self.sonuc["turlar"][tur] = "atlandı (token bütçesi: %d/%d)" % (b.harcanan, b.sinir)
            return False
        return True

    def _bitir(self):
        json.dump(self.sonuc, open(os.path.join(self.ork.calisma, "operasyon.json"), "w"), ensure_ascii=False, indent=1)
        self.ork.kaydet({"olay": "operasyon_bitti"})
        return self.sonuc


def operasyon_raporu(op, kullanim):
    p = op.pano
    s = ["# 5GENT kırmızı takım operasyonu", ""]
    s.append("Tur süreleri (sn): " + ", ".join("%s=%s" % kv for kv in op.sonuc["turlar"].items()))
    s.append("Model kullanımı: " + ", ".join("%s %d istek/%d+%d token" % (r, u["istek"], u["girdi"], u["cikti"])
                                             for r, u in kullanim.items() if u["istek"]))
    s += ["", "## Senaryolar"]
    for sid in op.sonuc["senaryolar"]:
        c = p.bul(sid)["icerik"]
        s.append("- **%s** %s — giriş: %s; işlevler: %s; bakışlar: %s" % (
            sid, c.get("baslik"), c.get("giris_noktasi"), ", ".join(c["hedef_islevler"]), ", ".join(c["bakis_acilari"])))
    s += ["", "## Hipotezler ve ekip tepkileri", "", "| Pano | Yazar | İşlev | Tür | Güven | Destek/Zincir/İtiraz | Pano puanı |", "|---|---|---|---|---|---|---|"]
    for h in p.hipotezler():
        t = p.tepkiler(h["id"])
        say = lambda k: sum(1 for x in t if x["tur"] == k)
        c = h["icerik"]
        s.append("| %s | %s | `%s` | %s | %.2f | %d/%d/%d | %.2f |" % (h["id"], h["yazar"], c.get("islev"), c.get("tur"),
                 float(c.get("guven") or 0), say("destek"), say("zincir"), say("itiraz"), p.puan(h["id"])))
    s += ["", "## Haberleşme dökümü (pano)", "", "```", p.ozet(sinir=20000), "```", "", "## Kanıt hattı sonuçları", ""]
    for b in op.sonuc["bulgular"]:
        s.append("- **%s** `%s`: **%s**" % (b.get("pano_id"), b.get("islev"), b.get("sonuc")))
        for a in b["asamalar"]:
            for k, v in a.items():
                if k in ("T", "F", "K1", "K2", "D1", "D2", "Y", "Y1", "Y2"):
                    s.append("  - %s: %s" % (k, v))
                elif k == "denetci":
                    s.append("  - denetçi: %s — %s" % (v.get("karar"), (v.get("neden") or "")[:300]))
        if b.get("yama"):
            s += ["", "```diff", b["yama"]["fark"], "```"]
    return "\n".join(s)
