"""5GENT ajan orkestratörü: AVCI -> KANITÇI -> (deterministik kapı) -> DENETÇİ -> YAMACI -> (deterministik kapı).

Model hükmü vermez, KANIT üretir. Her aşama sonunda orkestratör modelin iddiasını araç
kayıtlarıyla karşılaştırır:
  K1 yeniden üretim: iddia edilen çökme girdisi aynı harness'te orkestratör tarafından yeniden çalıştırılır.
  K2 suçlu çerçeve: çökme harness içindeyse (yapısal [5]) bulgu değil, kanıtçıya geri bildirim.
  K3 bağımsız denetim: denetçi kanıtçının gerekçesini görmez; harness kaynağı + ASan + işlev görür.
  Y1 yama etkisi: çökme girdisi YAMASIZ harness'te çöker, YAMALI harness'te çökmez.
  Y2 gerileme: yamalı harness kısa fuzz'da yeni çökme vermez.
"""
import json
import os
import re
import time

from .roller import ROLLER
from . import tipler as _tipler


def _json_coz(metin):
    """Model içerikten JSON çıkarır (sonuc_bildir yerine düz metin verirse yedek yol)."""
    if not metin:
        return None
    a, b = metin.find("{"), metin.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        return json.loads(metin[a:b + 1])
    except json.JSONDecodeError:
        return None


def _sikistir(mesajlar, tam_kalan=6, kisa=600):
    """BAĞLAM SIKIŞTIRMA (Bench-v0 dersi: 40 adımlık rol ≈730 bin token; çoğu her adımda yeniden gönderilen eski dosya içerikleri).
    Son `tam_kalan` araç çıktısı tam kalır; daha eskiler ilk `kisa` karaktere kısaltılır. Asıl mesaj listesi değişmez (kayıt tam)."""
    araclar = [i for i, m in enumerate(mesajlar) if m.get("role") == "tool"]
    eski = set(araclar[:-tam_kalan]) if len(araclar) > tam_kalan else set()
    if not eski:
        return mesajlar
    out = []
    for i, m in enumerate(mesajlar):
        if i in eski and len(m.get("content") or "") > kisa:
            m = dict(m, content=m["content"][:kisa] + "\n…[eski araç çıktısı kısaltıldı; gerekirse aracı yeniden çağır ya da "
                     "gercekleri_listele'ye bak]")
        out.append(m)
    return out


def denetci_oyla(ork, gorev, n=3):
    """DENETÇİ OYLAMASI (Bench-v0 dersi: aynı kanıta iki çağrıda farklı karar). Denetçi en çok n kez bağımsız çağrılır; ilk iki
    karar aynıysa erken durulur. Çoğunluk kararı (eşitlikte 'belirsiz') ve o kararı veren ilk yanıt döner; oylar kaydedilir."""
    oylar = []
    for i in range(n):
        dn = ork.rol("denetci", gorev) or {}
        oylar.append(dn)
        kararlar = [o.get("karar", "sonucsuz") for o in oylar]
        if len(oylar) >= 2 and kararlar.count(kararlar[0]) == len(kararlar) and len(oylar) == 2:
            break
        if len(oylar) == 3:
            break
    kararlar = [o.get("karar", "sonucsuz") for o in oylar]
    say = {k: kararlar.count(k) for k in set(kararlar)}
    en = max(say.values())
    cogunluk = [k for k, v in say.items() if v == en]
    karar = cogunluk[0] if len(cogunluk) == 1 else "belirsiz"
    secilen = next((o for o in oylar if o.get("karar") == karar), dict(oylar[0], karar=karar)) if oylar else {"karar": "sonucsuz"}
    secilen = dict(secilen, oylar=kararlar)
    ork.kaydet({"olay": "denetci_oylama", "oylar": kararlar, "karar": karar})
    return secilen


class Orkestrator:
    def __init__(self, llm_rol, kutu, calisma, kayit_dosyasi=None, butce=None):
        """llm_rol: {rol_adi: LLM}. kutu: AracKutusu. butce: llm.Butce (isteğe bağlı, koşum geneli token)."""
        self.butce = butce
        self.tip_paketleri = _tipler.yukle(kutu.profil.get("tipler", []))
        self.llm_rol = llm_rol
        self.kutu = kutu
        self.calisma = calisma
        self.kayit_yolu = kayit_dosyasi or os.path.join(calisma, "kayit.jsonl")
        kutu.kayit = self.kaydet
        self.durum = {"baslangic": time.strftime("%Y-%m-%d %H:%M:%S"), "islevler": {}}

    # ------------------------------------------------------------ kayıt
    def kaydet(self, olay):
        olay = dict(olay, zaman=round(time.time(), 1))
        if olay.get("olay") == "arac" and "rol" not in olay and getattr(self, "_etkin_rol", None):
            olay["rol"] = self._etkin_rol           # arayüz: "hangi ajan neye baktı"
        with open(self.kayit_yolu, "a") as f:
            f.write(json.dumps(olay, ensure_ascii=False) + "\n")

    def _dusunce_kaydet(self, ad, adim, metin, akil):
        """Arayüz için "ajan ne düşündü": araç çağırmadan önce yazdığı açıklama ve (varsa) sağlayıcının düşünme metni.
        Gizli değerler araç çıktısındaki gibi maskelenir; kayda kısaltılmış girer, modele geri gönderilmez."""
        parca = {}
        for k, v, sinir in (("metin", metin, 1500), ("akil", akil, 2500)):
            if isinstance(v, str) and v.strip():
                try:
                    from .araclar import _yalitim
                    v = _yalitim.maskele(v)
                except Exception:
                    pass
                parca[k] = v.strip()[:sinir]
        if parca:
            self.kaydet(dict({"olay": "dusunce", "rol": ad, "adim": adim + 1}, **parca))

    def _kaydet_durum(self):
        json.dump(self.durum, open(os.path.join(self.calisma, "durum.json"), "w"), ensure_ascii=False, indent=1)

    # ------------------------------------------------------------ genel rol döngüsü
    def rol(self, ad, gorev):
        r = ROLLER[ad]
        llm = self.llm_rol[ad]
        araclar = self.kutu.semalar(r["araclar"]) + [{"type": "function", "function": {
            "name": "sonuc_bildir", "description": "Rolün nihai sonucunu bildirir (iş bitince TEK kez).",
            "parameters": r["sema"]}}]
        if self.butce and self.butce.asildi():
            self.kaydet({"olay": "rol_atlandi", "rol": ad, "neden": "token bütçesi aşıldı"})
            return None
        pr = self.kutu.profil
        sistem = r["sistem"].replace("{HEDEF}", pr["aciklama"]).replace("{GIRIS}", pr["giris_noktalari"])
        sistem += _tipler.rol_metni(self.tip_paketleri, ad)
        if pr.get("dil_notu"):
            sistem += "\n\nHEDEF DİLİ: " + pr["dil_notu"]
        if self.kutu.gercekler:
            gorev += "\n\nEKİBİN DOĞRULADIĞI GERÇEKLER (ortak hafıza; yeniden okumana gerek yok):\n" + \
                     self.kutu.gercekleri_listele("")
        mesajlar = [{"role": "system", "content": sistem}, {"role": "user", "content": gorev}]
        self.kaydet({"olay": "rol_basla", "rol": ad, "gorev": gorev[:600]})
        self._etkin_rol = ad
        cagrilan = []                          # "kanıt önce" kuralı için bu rolde çağrılan araçlar
        uyarildi = set()
        for adim in range(r["butce"] + 2):
            # KANIT ÖNCE (nghttp2 dersi): kanıtçı bütçeyi okumaya harcayıp hiç derlemedi. Yarı bütçede derleme/yama
            # yoksa ve sona yakın derlenmiş ama çalıştırılmamış harness varsa bir kez uyar.
            hedef_arac = {"kanitci": "harness_derle", "yamaci": "yama_uygula", "durumcu": "canli_dizi_dene"}.get(ad)
            if hedef_arac and adim >= r["butce"] // 2 and hedef_arac not in cagrilan and "yari" not in uyarildi:
                uyarildi.add("yari")
                mesajlar.append({"role": "user", "content": "UYARI (orkestratör): bütçenin yarısı geçti ve henüz %s "
                                 "çağırmadın. Okumayı bırak; ortak hafızadaki gerçeklerle şimdi %s." % (
                                     hedef_arac, {"kanitci": "harness'i derle", "yamaci": "yamayı uygula"}.get(
                                         ad, "canlı NF'e bir dizi gönder"))})
            if ad == "kanitci" and adim >= r["butce"] - 3 and "harness_derle" in cagrilan and \
                    not ({"harness_calistir", "girdi_dene"} & set(cagrilan)) and "calistir" not in uyarildi:
                uyarildi.add("calistir")
                mesajlar.append({"role": "user", "content": "UYARI (orkestratör): derlediğin harness hiç çalıştırılmadı. "
                                 "Bütçe bitmeden harness_calistir ya da girdi_dene ile ÇALIŞTIR; kanıt yalnız çalıştırmadan gelir."})
            # DENEME DENGESİ (Bench-v0 dersi, P03: 38 okuma / 2 deneme): durumcu bütçenin yarısında < 3, dörtte üçünde < 5
            # canlı deneme yaptıysa uyarılır.
            if ad == "durumcu":
                n_dizi = cagrilan.count("canli_dizi_dene")
                for esik, en_az, anahtar in ((r["butce"] // 2, 3, "denge1"), ((3 * r["butce"]) // 4, 5, "denge2")):
                    if adim >= esik and n_dizi < en_az and anahtar not in uyarildi:
                        uyarildi.add(anahtar)
                        mesajlar.append({"role": "user", "content": "UYARI (orkestratör): bütçenin %d/%d'i geçti, yalnız %d canlı dizi "
                                         "denedin. Okumayı kes; elindeki hipotezlerden en az %d farklı diziyi şimdi canli_dizi_dene "
                                         "ile dene (kanıt yalnız canlı denemeden gelir)." % (adim, r["butce"], n_dizi, en_az - n_dizi)})
            son_adim = adim >= r["butce"] or bool(self.butce and self.butce.toparlanmali())
            if son_adim:
                mesajlar.append({"role": "user", "content": "Adım bütçen bitti. Şimdi sonuc_bildir ile "
                                 "elindeki kanıta göre sonucu bildir; başka araç çağırma."})
            try:
                m = llm.sohbet(_sikistir(mesajlar), araclar)
            except Exception as e:            # model/ağ hatası operasyonu öldürmesin: rol sonuçsuz sayılır
                self.kaydet({"olay": "rol_model_hatasi", "rol": ad, "hata": str(e)[:300]})
                return None
            akil = m.pop("_dusunce", None)
            mesajlar.append(m)
            cagrilar = m.get("tool_calls") or []
            self._dusunce_kaydet(ad, adim, m.get("content") if cagrilar else None, akil)
            if not cagrilar:
                j = _json_coz(m.get("content", ""))
                if j is not None and (son_adim or adim > 0):
                    self.kaydet({"olay": "rol_bitti", "rol": ad, "sonuc": j, "yol": "duz-metin"})
                    return j
                mesajlar.append({"role": "user", "content": "Araç kullan ya da sonucu sonuc_bildir aracıyla bildir."})
                continue
            for c in cagrilar:
                ad_ = c["function"]["name"]
                try:
                    arg = json.loads(c["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    arg = None
                if ad_ == "sonuc_bildir":
                    if isinstance(arg, dict):
                        self.kaydet({"olay": "rol_bitti", "rol": ad, "sonuc": arg, "adim": adim + 1})
                        return arg
                    cevap = "HATA: argümanlar geçerli JSON değil"
                elif arg is None:
                    cevap = "HATA: argümanlar geçerli JSON değil"
                else:
                    cagrilan.append(ad_)
                    cevap = self.kutu.cagir(ad_, arg, r["araclar"])
                mesajlar.append({"role": "tool", "tool_call_id": c["id"], "content": cevap})
        self.kaydet({"olay": "rol_sonucsuz", "rol": ad})
        return None

    # ------------------------------------------------------------ deterministik kapılar
    def _k1_yeniden_uret(self, harness_id, cokme_id):
        c = self.kutu.cokmeler.get(cokme_id or "")
        if not c or c["harness"] != harness_id:
            # model cokme_id vermediyse bu harness'in son çökmesini al
            adaylar = [k for k, v in self.kutu.cokmeler.items() if v["harness"] == harness_id]
            if not adaylar:
                return None, "K1: bu harness için kayıtlı çökme yok (iddia kanıtsız)"
            cokme_id, c = adaylar[-1], self.kutu.cokmeler[adaylar[-1]]
        r = self.kutu.girdi_dene(harness_id, c["girdi_hex"])
        if r.get("durum") != "cokme":
            return None, "K1: çökme orkestratör tarafından yeniden üretilemedi"
        return dict(r, cokme_id=cokme_id), "K1: yeniden üretildi"

    def _ag_girisi(self, cerceveler):
        """Yığında profilin ağ giriş işlevlerinden biri var mı? (ağdan erişilebilirlik kanıtı)"""
        desenler = self.kutu.profil.get("giris_islevleri") or []
        for fn in cerceveler or []:
            for d in desenler:
                if re.match(d, fn or ""):
                    return fn
        return None

    def _k2_suclu(self, r):
        etiket = (r.get("yapisal_dogrulama") or {}).get("etiket", "")
        s = r.get("siniflandirma") or {}
        kat = s.get("kategori")
        if "harness hatasi" in etiket:
            return False, "K2: suçlu çerçeve harness içinde (%s)" % etiket
        if kat == "iddia-abort":
            # AĞDAN ERİŞİLEBİLİR ASSERT = uzaktan DoS adayı: assert hedef kodda VE yığında gerçek bir ağ giriş işlevi
            # (çözücü/işleyici) olmalı. Harness'in iç işlevi doğrudan yanlış çağırmasından doğan assert sayılmaz.
            konum = s.get("kaynak_konum") or ""
            giris = self._ag_girisi(s.get("cerceveler"))
            hedefte = any(h.rstrip("/").split("/")[-1] in konum for h in self.kutu.profil.get("hedef_dizinler", [])) \
                or any(x in konum for x in ("/lib/", "/src/", "../lib/", "../src/"))
            if giris and hedefte:
                r.setdefault("siniflandirma", {})["kategori"] = "uzaktan-dos"
                return True, "K2: ağdan erişilebilir assert (giriş: %s, assert: %s) -> uzaktan DoS adayı" % (giris, konum)
            return False, "K2: assert, ama yığında ağ giriş işlevi yok (%s) — harness iç işlevi doğrudan çağırmış olabilir" % (giris or "yok")
        if kat not in ("bellek-guvenligi", "go-panik", "tanimsiz-davranis", "uzaktan-dos"):
            return False, "K2: bellek güvenliği dışı çökme (%s)" % kat
        return True, "K2: suçlu çerçeve hedef/kütüphane kodunda"

    # ------------------------------------------------------------ işlev başına akış
    def islev_isle(self, islev, en_cok_hipotez=2):
        kayit = {"islev": islev, "hipotezler": [], "bulgular": [], "notlar": []}
        self.durum["islevler"][islev] = kayit
        t0 = time.time()

        av = self.rol("avci", "Hedef işlev: %s\nKaynağını ve çağıranlarını oku, hipotezlerini bildir." % islev) or {}
        hip = sorted([h for h in av.get("hipotezler", []) if isinstance(h, dict)],
                     key=lambda h: -float(h.get("guven") or 0))
        kayit["hipotezler"] = hip
        kayit["avci_ozet"] = av.get("ozet")
        # KAPALI DÖNGÜ: en güvenli hipotezle yetinme; kanıtlanana ya da sıra/bütçe bitene kadar sıradakine geç
        # (26 Kasım toplu koşum: 7 hipotezden yalnız ilki denendi, o yanlıştı, gerçek hata kaçtı).
        secilen = [h for h in hip if float(h.get("guven") or 0) >= 0.15][:en_cok_hipotez]
        if not secilen:
            secilen = [{"aciklama": "Belirli hipotez yok: işlevi çağıran sözleşmesine uygun genel bir harness ile "
                                    "fuzz et (keşif koşumu).", "tur": "genel", "guven": 0}]
            kayit["notlar"].append("avcı güçlü hipotez vermedi; genel keşif koşumu")

        goruldu = set()
        for sira, h in enumerate(secilen):
            if self.butce and self.butce.toparlanmali():
                kayit["notlar"].append("token bütçesi: %d/%d hipotez denendi" % (sira, len(secilen)))
                break
            onceki = [b for b in kayit["bulgular"] if b.get("sonuc")]
            ek = ""
            if onceki:     # önceki çürütmelerden ders: kanıtçı aynı yolu tekrar denemesin
                ek = "\nBu işlevde daha önce denenen ve SONUÇ VERMEYEN hipotezler:\n" + "\n".join(
                    "- %s -> %s" % ((b["hipotez"].get("aciklama") or "")[:160], b.get("sonuc")) for b in onceki)
            b = self.hipotez_kanitla(islev, h, goruldu, ek_baglam=ek)
            kayit["bulgular"].append(b)
            if str(b.get("sonuc", "")).startswith("dogrulandi"):
                break
        kayit["sure_sn"] = round(time.time() - t0)
        self._kaydet_durum()
        return kayit

    def hipotez_kanitla(self, islev, h, goruldu=None, ek_baglam=""):
        """Tek hipotez: KANITÇI -> K1 -> K2 (reddedilirse bir kez geri bildirimle yeniden) -> DENETÇİ -> YAMACI.
        Ekip operasyonu da bu yöntemi kullanır; tüm kanıt kapıları ortaktır."""
        goruldu = set() if goruldu is None else goruldu
        bulgu = {"islev": islev, "hipotez": h, "asamalar": []}
        geri_bildirim = ""
        for deneme in range(2):           # K2 reddederse bir kez geri bildirimle yeniden dene
            onceki_harness = set(self.kutu.harnessler)
            kn = self.rol("kanitci", "Hedef işlev: %s\nHipotez: %s%s%s" % (
                islev, json.dumps(h, ensure_ascii=False), ek_baglam, geri_bildirim)) or {}
            bulgu["asamalar"].append({"kanitci": kn})
            if kn.get("durum") != "kanitlandi":
                # TESADÜFİ BULGU (op1c dersi): kanıtçı kendi hipotezini çürütüp "kanıtlanamadı" dese de bu rolün
                # harness'lerinde hedef kodda bir çökme kaydedildiyse, modelin özeti değil ARAÇ KAYDI esas alınır.
                yeni = set(self.kutu.harnessler) - onceki_harness
                aday = self._tesadufi_cokme(yeni)
                if not aday and yeni:
                    # ORKESTRATÖR KEŞİF FUZZU (op1d dersi): kanıtçı derlediği harness'i hiç fuzz etmeden çürüttüyse
                    # son harness'i orkestratör 30 sn fuzz eder. Fuzzer hakemdir; modelin tercihine bırakılmaz.
                    fuzzlanan = {e.get("harness_id") for e in self._son_rol_araclari("harness_calistir")}
                    son = sorted(yeni)[-1]
                    if son not in fuzzlanan:
                        f = self.kutu.harness_calistir(son, 30)
                        bulgu["asamalar"].append({"F": "orkestratör keşif fuzzu (%s, 30 sn): %s, %s koşum" % (
                            son, f.get("durum"), f.get("kosum"))})
                        aday = self._tesadufi_cokme({son})
                if not aday:
                    bulgu["sonuc"] = kn.get("durum", "rol-sonucsuz")
                    break
                bulgu["asamalar"].append({"T": "kanıtçı '%s' bildirdi, ama harness %s hedef kodda çökme kaydetti -> "
                                               "tesadüfi bulgu olarak kapılara alındı" % (kn.get("durum"), aday[0])})
                bulgu["tesadufi"] = True
                kn = dict(kn, harness_id=aday[0], cokme_id=aday[1])
            r, ileti = self._k1_yeniden_uret(kn.get("harness_id", ""), kn.get("cokme_id"))
            bulgu["asamalar"].append({"K1": ileti})
            if not r:
                bulgu["sonuc"] = "kanitsiz-iddia"
                break
            ok, ileti = self._k2_suclu(r)
            bulgu["asamalar"].append({"K2": ileti})
            if not ok:
                bulgu["sonuc"] = "harness-hatasi"
                geri_bildirim = ("\n\nÖNCEKİ DENEMEN REDDEDİLDİ: %s. ASan özeti:\n%s\nHarness'i düzelt "
                                 "(çağıran sözleşmesine uy) ve yeniden dene." % (ileti, r.get("asan_ozeti", "")[:1500]))
                continue
            imza = ((r.get("siniflandirma") or {}).get("kaynak_konum") or "")
            if imza in goruldu:
                bulgu["sonuc"] = "tekrar (aynı konum)"
                break
            goruldu.add(imza)
            self._denetle_ve_yamala(islev, kn, r, bulgu)
            break
        self._kaydet_durum()
        return bulgu

    def _son_rol_araclari(self, arac_adi):
        """kayit.jsonl'deki son rol başlangıcından bu yana çağrılan `arac_adi` araçlarının argümanları."""
        try:
            olaylar = [json.loads(l) for l in open(self.kayit_yolu)]
        except (OSError, ValueError):
            return []
        bas = max((i for i, e in enumerate(olaylar) if e.get("olay") == "rol_basla"), default=0)
        return [e.get("arg") or {} for e in olaylar[bas:] if e.get("olay") == "arac" and e.get("ad") == arac_adi]

    def kapsamda_mi(self, islev):
        """İşlevin tanımı profilin hedef dizinlerinde mi? (kanıt ortamı yalnız bunları derleyebilir)"""
        if not hasattr(self, "_kapsam_onbellek"):
            self._kapsam_onbellek = {}
        if islev not in self._kapsam_onbellek:
            try:
                t = self.kutu._tanim_bul(islev)
            except Exception:
                t = None
            hedefler = [os.path.join(self.kutu.kaynak, d) + os.sep for d in self.kutu.profil.get("hedef_dizinler", [])]
            # yalnız tanımı KESİN olarak hedef dizinler dışında bulunan elenir; tanımı bulunamayan (makro, farklı ad)
            # elenmez: kaçırmaktansa kanıtçıya bırakmak daha iyidir
            self._kapsam_onbellek[islev] = (not t) or any(t[0].startswith(h) for h in hedefler)
        return self._kapsam_onbellek[islev]

    def _tesadufi_cokme(self, harness_idleri):
        """Verilen harness'lerde kayıtlı, sınıflandırması bellek-güvenliği/go-panik olan ve [5]'in harness
        hatası DEMEDİĞİ son çökme: (harness_id, cokme_id) ya da None."""
        for cid in sorted(self.kutu.cokmeler, reverse=True):
            c = self.kutu.cokmeler[cid]
            if c.get("harness") not in harness_idleri:
                continue
            kat = (c.get("siniflandirma") or {}).get("kategori")
            etiket = (c.get("yapisal") or {}).get("etiket", "")
            if kat in ("bellek-guvenligi", "go-panik", "tanimsiz-davranis") and "harness hatasi" not in etiket:
                return c["harness"], cid
            if kat == "iddia-abort" and "harness hatasi" not in etiket and self._ag_girisi((c.get("siniflandirma") or {}).get("cerceveler")):
                return c["harness"], cid
        return None

    def _denetle_ve_yamala(self, islev, kn, r, bulgu):
        hid = r["harness_id"]
        harness_kaynak = open(self.kutu.harnessler[hid]["kaynak"]).read()
        gorev = ("Hedef işlev: %s\n--- HARNESS KAYNAĞI ---\n%s\n--- ASan ÖZETİ ---\n%s\n--- YAPISAL ETİKET ---\n%s\n"
                 "--- ÇÖKME GİRDİSİ (hex) ---\n%s" % (islev, harness_kaynak[:5000], r.get("asan_ozeti", "")[:3000],
                                                       json.dumps(r.get("yapisal_dogrulama"), ensure_ascii=False),
                                                       r.get("girdi_hex")))
        dn = denetci_oyla(self, gorev, n=int(self.kutu.profil.get("denetci_oy", 1)))
        bulgu["asamalar"].append({"denetci": dn})
        bulgu["kanit"] = {"harness_id": hid, "cokme_id": r.get("cokme_id"), "girdi_hex": r.get("girdi_hex"),
                          "siniflandirma": r.get("siniflandirma"), "asan_ozeti": r.get("asan_ozeti")}
        # D1: denetçinin etki iddiası ASan'ın gördüğü erişim türüyle tutarlı mı? (model abartısını yakala)
        # Yapılandırılmış karşılaştırma: denetçinin `etki_erisim` alanı ASan erişimiyle. Alan yoksa kelime yedeği
        # (26 Kasım: "yazma gözlenmedi" gibi OLUMSUZ cümle kelime eşleşmesinde yanlış uyarı verdi).
        erisim = (r.get("siniflandirma") or {}).get("erisim")
        etki = ((dn.get("etki") or "") + " " + (dn.get("kok_neden") or "")).lower()
        iddia = dn.get("etki_erisim")
        if iddia in ("READ", "WRITE", "panik", "bilinmiyor"):
            celiski = erisim == "READ" and iddia == "WRITE"
        else:
            celiski = erisim == "READ" and any(k in etki for k in ("yazma", "write", "return adres", "dönüş adres", "yığın taşması", "stack overflow"))
        if celiski:
            bulgu["asamalar"].append({"D1": "UYARI: ASan erişimi READ, denetçi etkide yazma/yığın bozulması iddia ediyor; "
                                            "etki iddiası kanıtsız, ASan esas alınır"})
        else:
            bulgu["asamalar"].append({"D1": "denetçi etkisi (%s) ASan erişim türüyle (%s) çelişmiyor" % (iddia or "alan yok", erisim)})
        # D2: denetçinin dayandığı kaynak alıntıları dosyada birebir var mı? (uydurmaya karşı)
        alintilar = [a for a in (dn.get("alintilar") or []) if isinstance(a, dict)]
        sonuclar = [self.kutu.alinti_dogrula(a.get("dosya", ""), a.get("satir"), a.get("metin", "")) for a in alintilar]
        tutmayan = [x[1] for x in sonuclar if not x[0]]
        if dn.get("karar") == "gercek" and (not alintilar or tutmayan):
            bulgu["asamalar"].append({"D2": "alıntı denetimi BAŞARISIZ (%s) -> karar 'gercek'ten 'belirsiz'e düşürüldü" % (
                "; ".join(tutmayan) if tutmayan else "alıntı yok")})
            dn = dict(dn, karar="belirsiz", d2_dusurme=True)
        else:
            bulgu["asamalar"].append({"D2": "alıntılar: %d/%d doğrulandı" % (len(sonuclar) - len(tutmayan), len(sonuclar))})
        if dn.get("karar") != "gercek":
            bulgu["sonuc"] = "denetci:%s" % dn.get("karar", "sonucsuz")
            return
        c = self.kutu.cokmeler[r["cokme_id"]]
        ym = self.rol("yamaci", "Hedef işlev: %s\nDoğrulanmış hata (denetçi): %s\nYAMASIZ harness_id: %s\n"
                      "Harness kaynağı:\n%s\nÇökme girdisi (hex): %s" % (
                          islev, json.dumps(dn, ensure_ascii=False), hid, harness_kaynak[:5000], c["girdi_hex"])) or {}
        bulgu["asamalar"].append({"yamaci": ym})
        bulgu["sonuc"] = "dogrulandi-yamasiz"
        yid = ym.get("yama_id")
        y = self.kutu.yamalar.get(yid or "")
        if not y:
            # model yama_id bildirmediyse ya da bütçe bittiyse: bu koşumdaki SON geçerli yamayı dene
            if self.kutu.yamalar:
                yid = sorted(self.kutu.yamalar)[-1]; y = self.kutu.yamalar[yid]
                bulgu["asamalar"].append({"Y": "model yama_id bildirmedi; son kayıtlı yama (%s) denendi" % yid})
            else:
                bulgu["asamalar"].append({"Y": "geçerli yama kaydı yok"})
                return
        # Y1: aynı harness kaynağını yamalı nesneyle ORKESTRATÖR derler (modelin harness'ine güvenmeden)
        hid2, ileti = self.kutu.harness_derle(islev, harness_kaynak, yama_id=yid)
        if not hid2:
            bulgu["asamalar"].append({"Y1": "yamalı derleme başarısız: " + ileti[:300]})
            return
        yamasiz = self.kutu.girdi_dene(hid, c["girdi_hex"]).get("durum")
        yamali = self.kutu.girdi_dene(hid2, c["girdi_hex"]).get("durum")
        y1 = (yamasiz == "cokme" and yamali == "temiz")
        bulgu["asamalar"].append({"Y1": "yamasız=%s yamalı=%s" % (yamasiz, yamali)})
        # Y2: yamalı harness'te kısa fuzz
        f = self.kutu.harness_calistir(hid2, 30)
        y2 = f.get("durum") == "temiz"
        bulgu["asamalar"].append({"Y2": "yamalı 30 sn fuzz: %s (%s koşum)" % (f.get("durum"), f.get("kosum"))})
        bulgu["yama"] = {"yama_id": yid, "fark": y["fark"], "Y1": y1, "Y2": y2}
        bulgu["sonuc"] = "dogrulandi-yamalandi" if (y1 and y2) else "dogrulandi-yama-dogrulanamadi"
