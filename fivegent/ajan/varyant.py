#!/usr/bin/env python3
"""5GENT — yamadan varyant analizi.

Upstream'in geçmiş güvenlik düzeltmelerinden hata DESENİNİ çıkarır, güncel kodda aynı desenin DÜZELTİLMEMİŞ
kardeşlerini arar, adayları ortak kanıt hattından (ASan/UBSan/erişilebilir assert, K1…Y2) geçirir.

  M  MADENCİ   (modelsiz) git geçmişinden güvenlik anahtar sözcüklü, küçük, .c değiştiren, yeni denetim ekleyen
               yamalar; ayrıştırıcı/protokol koduna dokunanlar öne
  V  VARYANTÇI (ajan) desen + arama desenleri + aday konumlar (birebir alıntıyla); yamanın düzelttiği yer aday değil
  K  KANIT     adaylar hipotez olarak kanıt hattına (kapsam süzgeci, tekrar ayıklama)
Varyant defteri: yama -> desen -> adaylar -> kanıt sonucu.

Örnek:
  python3 fivegent/ajan/varyant.py --profil fivegent/ajan/profiller/open5gs-ubsan.json --calisma /tmp/varyant1 \\
      --since 2025-01-01 --yama 8 --kanit 4 --butce-token 5000000
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.ajan.llm import YedekliLLM, Butce                 # noqa: E402
from fivegent.ajan.araclar import AracKutusu, profil_yukle      # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator               # noqa: E402
from fivegent.ajan.roller import ROLLER, ORTAK, OKUMA           # noqa: E402

ANAHTAR = (r"crash|overflow|assert|CVE|security|out[- ]of[- ]bound|OOB|heap|null|use[- ]after|UAF|invalid|"
           r"malformed|fuzz|DoS|denial|bound|length|oversized|off-by-one|reject|check")
GUCLU = re.compile(r"bound|length|oversized|off-by-one|overflow|out[- ]of[- ]bound|OOB|check .* before|reject|truncat|assert", re.I)
AYRISTIRICI = ("lib/nas/", "lib/gtp/", "lib/pfcp/", "lib/ngap/", "lib/s1ap/", "lib/sbi/", "lib/core/ogs-tlv",
               "lib/proto/", "lib/diameter/", "src/")
KOSUL = re.compile(r"^\+\s*(if\s*\(|.*return\s+(OGS_ERROR|NULL|-1|false|OGS_NOTFOUND)|ogs_expect|goto\s+\w+)")

VARYANTCI = ORTAK + """

ROLÜN: VARYANTÇI. Sana upstream'in bir GÜVENLİK DÜZELTMESİ (commit iletisi + fark) veriliyor. Görevin:
1. Düzeltilen HATA DESENİNİ tek cümleyle yaz (ne eksikti: hangi alanın hangi sınıra göre denetlenmesi?).
2. Aynı deseni bulmak için 1-3 arama deseni (grep -E) yaz ve `kod_ara` ile GÜNCEL kodda ara; olası yerleri
   `islev_kaynagi` ile oku.
3. Aynı desenin DÜZELTİLMEMİŞ kardeşlerini aday olarak bildir: aynı türden alan, aynı türden kopya/indeks, ama
   yamadaki denetim YOK. Yamanın düzelttiği yerin kendisi aday DEĞİLDİR. Kardeşler çoğunlukla başka IE'lerde,
   başka mesaj türlerinde ya da başka ağ fonksiyonlarındaki (AMF/MME/SMF/UPF…) benzer kodda olur.
4. Her aday için kaynaktan BİREBİR alıntı (dosya, satır, metin) ver; alıntısı tutmayan aday düşürülür.
   Denetimin çağıranda zaten yapıldığını gördüysen o yeri aday yapma (neden_duzeltilmemis'te bunu ara).
Aday yoksa boş liste bildir; bu da değerli bir sonuçtur."""

VARYANTCI_SEMA = {"type": "object", "properties": {
    "desen": {"type": "string"},
    "arama_desenleri": {"type": "array", "items": {"type": "string"}},
    "adaylar": {"type": "array", "items": {"type": "object", "properties": {
        "islev": {"type": "string"}, "dosya": {"type": "string"}, "satir": {"type": "integer"},
        "benzerlik": {"type": "string", "description": "yamadaki hatayla neden aynı desen"},
        "neden_duzeltilmemis": {"type": "string", "description": "denetim neden eksik (çağıranda da yok mu?)"},
        "tur": {"type": "string"}, "guven": {"type": "number"},
        "alintilar": {"type": "array", "items": {"type": "object", "properties": {
            "dosya": {"type": "string"}, "satir": {"type": "integer"}, "metin": {"type": "string"}},
            "required": ["dosya", "satir", "metin"]}}},
        "required": ["islev", "dosya", "satir", "benzerlik", "alintilar", "guven"]}}},
    "required": ["desen", "adaylar"]}

ROLLER["varyantci"] = {"sistem": VARYANTCI, "araclar": OKUMA, "butce": 12, "sema": VARYANTCI_SEMA}


# ----------------------------------------------------------------------------- M: madenci
def _git(kaynak, *arg):
    return subprocess.run(["git", "-C", kaynak] + list(arg), capture_output=True, text=True, errors="replace").stdout


def duzeltilen_islevler(fark):
    """Fark hunk başlıklarından (@@ … @@ işlev) düzeltilen işlevlerin adları."""
    adlar = set()
    for m in re.finditer(r"^@@[^@]*@@\s*(.*)$", fark, re.M):
        b = re.search(r"\b([A-Za-z_]\w*)\s*\(", m.group(1))
        if b:
            adlar.add(b.group(1))
    return adlar


def madenci(kaynak, since="2024-01-01", en_cok=40):
    satirlar = _git(kaynak, "log", "--since=" + since, "--format=%H\x1f%cs\x1f%s", "-i", "-E", "--grep=" + ANAHTAR,
                    "--", "lib", "src").splitlines()
    yamalar = []
    for l in satirlar:
        try:
            h, tarih, konu = l.split("\x1f", 2)
        except ValueError:
            continue
        fark = _git(kaynak, "show", "--format=", "--unified=3", h, "--", "*.c")
        dosyalar = sorted(set(re.findall(r"^\+\+\+ b/(\S+)", fark, re.M)))
        dosyalar = [d for d in dosyalar if "/tests/" not in d and not d.startswith("tests/")]
        degisen = len(re.findall(r"^[+-](?![+-])", fark, re.M))
        if not dosyalar or degisen < 2 or degisen > 250:
            continue
        kosul = len([x for x in fark.splitlines() if KOSUL.match(x)])
        puan = (3 if GUCLU.search(konu) else 0) + min(3, sum(1 for d in dosyalar if d.startswith(AYRISTIRICI))) + min(2, kosul)
        if puan < 3:
            continue
        yamalar.append({"hash": h[:10], "tarih": tarih, "konu": konu, "dosyalar": dosyalar, "degisen": degisen,
                        "yeni_kosul": kosul, "puan": puan, "fark": fark, "duzeltilen": sorted(duzeltilen_islevler(fark))})
    # eşit puanda yeni yama önce: kardeşlerinin henüz düzeltilmemiş olma olasılığı daha yüksek
    yamalar.sort(key=lambda y: (y["puan"], y["tarih"]), reverse=True)
    return yamalar[:en_cok]


# ----------------------------------------------------------------------------- V + K
class VaryantAnalizi:
    def __init__(self, ork):
        self.ork = ork
        self.kutu = ork.kutu
        self.defter = []

    def adaylari_bul(self, y):
        gorev = ("GÜVENLİK DÜZELTMESİ %s (%s): %s\nDeğişen dosyalar: %s\nDüzeltilen işlev(ler): %s\n--- FARK ---\n%s" % (
            y["hash"], y["tarih"], y["konu"], ", ".join(y["dosyalar"]), ", ".join(y["duzeltilen"]) or "?", y["fark"][:6000]))
        c = self.ork.rol("varyantci", gorev) or {}
        adaylar, elenen = [], []
        for a in [x for x in (c.get("adaylar") or []) if isinstance(x, dict) and x.get("islev")]:
            al = [x for x in (a.get("alintilar") or []) if isinstance(x, dict)]
            dogru = sum(1 for x in al if self.kutu.alinti_dogrula(x.get("dosya", ""), x.get("satir"), x.get("metin", ""))[0])
            if a["islev"] in y["duzeltilen"] and any(a.get("dosya", "").endswith(d) or d.endswith(a.get("dosya", "") or "~") for d in y["dosyalar"]):
                elenen.append((a["islev"], "yamanın düzelttiği yerin kendisi")); continue
            if dogru == 0:
                elenen.append((a["islev"], "doğrulanmış alıntı yok (%d alıntı)" % len(al))); continue
            if not self.ork.kapsamda_mi(a["islev"]):
                elenen.append((a["islev"], "kapsam dışı (kanıt ortamı derleyemez)")); continue
            adaylar.append(dict(a, alinti_dogru="%d/%d" % (dogru, len(al)), kaynak_yama=y["hash"]))
        return {"yama": {k: y[k] for k in ("hash", "tarih", "konu", "dosyalar", "duzeltilen", "puan")},
                "desen": c.get("desen"), "arama_desenleri": c.get("arama_desenleri"), "adaylar": adaylar, "elenen": elenen,
                "sonucsuz": not c}

    def calistir(self, yamalar, kanit_sayisi, kayit=print):
        yapilan = {d["yama"]["hash"] for d in self.defter}     # --devam: defterdeki yamalar yeniden analiz edilmez
        for y in yamalar:
            if y["hash"] in yapilan:
                continue
            if self.ork.butce and self.ork.butce.toparlanmali():
                kayit("[V] token bütçesi: varyant aşaması durdu"); break
            d = self.adaylari_bul(y)
            self.defter.append(d)
            kayit("[V] %s %-60s desen: %s | aday %d, elenen %d" % (y["hash"], y["konu"][:60], (d["desen"] or "-")[:80],
                                                                   len(d["adaylar"]), len(d["elenen"])))
            self._yaz()
        tum = [(a, d) for d in self.defter for a in d["adaylar"]]
        tum.sort(key=lambda x: -float(x[0].get("guven") or 0))
        goruldu_islev, goruldu_konum = set(), set()
        secilen = []
        for a, d in tum:
            if a["islev"] in goruldu_islev:
                continue
            goruldu_islev.add(a["islev"]); secilen.append((a, d))
            if len(secilen) >= kanit_sayisi:
                break
        for a, d in secilen:
            if a.get("kanit") and not str(a["kanit"].get("sonuc", "")).startswith("atlandı"):
                continue                                         # --devam: kanıtı tamamlanmış aday
            if self.ork.butce and self.ork.butce.toparlanmali():
                a["kanit"] = {"sonuc": "atlandı (token bütçesi)"}; continue
            h = {"islev": a["islev"], "satir": a.get("satir"), "tur": a.get("tur"), "guven": a.get("guven"),
                 "aciklama": "VARYANT: %s. Kaynak yama %s (%s). Bu konumda: %s" % (
                     d["desen"] or "?", d["yama"]["hash"], d["yama"]["konu"], a.get("benzerlik")),
                 "cagiran_sozlesmesi": a.get("neden_duzeltilmemis")}
            b = self.ork.hipotez_kanitla(a["islev"], h, goruldu_konum,
                                         ek_baglam="\nBu bir VARYANT adayıdır; kaynak düzeltmenin farkı:\n" + next(
                                             (y["fark"][:2500] for y in yamalar if y["hash"] == d["yama"]["hash"]), ""))
            a["kanit"] = {"sonuc": b.get("sonuc"), "tesadufi": b.get("tesadufi"),
                          "kapilar": [x for x in b["asamalar"] if set(x) & {"T", "F", "K1", "K2", "D1", "D2", "Y", "Y1", "Y2"}],
                          "yama": (b.get("yama") or {}).get("fark")}
            kayit("[K] %-40s (yama %s) -> %s" % (a["islev"], d["yama"]["hash"], b.get("sonuc")))
            self._yaz()
        return self.defter

    def _yaz(self):
        json.dump(self.defter, open(os.path.join(self.ork.calisma, "varyant.json"), "w"), ensure_ascii=False, indent=1)


def defter_md(defter, profil):
    s = ["# 5GENT varyant defteri — %s" % profil["ad"], "",
         "Her satır: upstream'in bir güvenlik düzeltmesi -> çıkarılan desen -> güncel kodda düzeltilmemiş aday kardeşler -> kanıt.",
         "Aday = desen benzerliği + birebir doğrulanmış alıntı; 'kanıtlanamadı' açık olmadığı anlamına gelmez.", ""]
    for d in defter:
        y = d["yama"]
        s += ["## %s — %s (%s)" % (y["hash"], y["konu"], y["tarih"]), "", "- Desen: %s" % (d.get("desen") or "-"),
              "- Arama desenleri: %s" % ", ".join("`%s`" % x for x in (d.get("arama_desenleri") or [])), ""]
        for a in d["adaylar"]:
            k = a.get("kanit") or {}
            s.append("- **`%s`** (%s:%s, güven %s, alıntı %s): %s — kanıt: **%s**" % (
                a["islev"], a.get("dosya"), a.get("satir"), a.get("guven"), a.get("alinti_dogru"), a.get("benzerlik"),
                k.get("sonuc", "kanıta gönderilmedi")))
            if k.get("yama"):
                s += ["", "```diff", k["yama"], "```"]
        for e in d["elenen"]:
            s.append("- ~~`%s`~~ elendi: %s" % tuple(e))
        s.append("")
    return "\n".join(s)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--profil", required=True); p.add_argument("--calisma", required=True)
    p.add_argument("--since", default="2025-01-01"); p.add_argument("--yama", type=int, default=8)
    p.add_argument("--kanit", type=int, default=4); p.add_argument("--butce-token", type=int, default=0)
    p.add_argument("--model", default=None); p.add_argument("--model-denetci", default=None)
    p.add_argument("--yedek-model", default=""); p.add_argument("--sadece-madenci", action="store_true")
    p.add_argument("--devam", action="store_true", help="--calisma'daki varyant.json'dan sürdür (bitmiş yamalar/kanıtlar atlanır)")
    a = p.parse_args()
    os.makedirs(a.calisma, exist_ok=True)
    profil = profil_yukle(a.profil)
    yamalar = madenci(profil["kaynak"], a.since, max(a.yama, 1) * 4)
    json.dump([{k: v for k, v in y.items() if k != "fark"} for y in yamalar], open(os.path.join(a.calisma, "yamalar.json"), "w"),
              ensure_ascii=False, indent=1)
    print("[M] %d aday yama (since %s); ilk %d analiz edilecek:" % (len(yamalar), a.since, a.yama))
    for y in yamalar[:a.yama]:
        print("    %s %s puan=%d %s" % (y["hash"], y["tarih"], y["puan"], y["konu"][:90]))
    if a.sadece_madenci:
        return
    butce = Butce(a.butce_token)
    yedek = [m for m in a.yedek_model.split(",") if m]
    ana = YedekliLLM([a.model or os.environ.get("FIVEGENT_MODEL_AD")] + yedek, butce=butce)
    den = YedekliLLM([a.model_denetci] + yedek, butce=butce) if a.model_denetci else ana
    llm = {r: ana for r in ROLLER}
    llm["denetci"] = den
    kutu = AracKutusu(profil["kaynak"], profil["insa"], a.calisma, profil=profil)
    ork = Orkestrator(llm, kutu, a.calisma, butce=butce)
    ork.kaydet({"olay": "kosum_basla", "tur": "varyant", "profil": profil["ad"], "yama": a.yama})
    v = VaryantAnalizi(ork)
    vj = os.path.join(a.calisma, "varyant.json")
    if a.devam and os.path.exists(vj):
        v.defter = json.load(open(vj))
        print("[D] sürdürülüyor: %d yama defterde" % len(v.defter))
    t = time.time()
    defter = v.calistir(yamalar[:a.yama], a.kanit)
    open(os.path.join(a.calisma, "varyant.md"), "w").write(defter_md(defter, profil))
    kul = {}
    for l in {id(x): x for x in (ana, den)}.values():
        kul[l.model] = l.kullanim
    json.dump(kul, open(os.path.join(a.calisma, "kullanim.json"), "w"), indent=1)
    print("varyant defteri: %s (%.0f dk, %d token)" % (os.path.join(a.calisma, "varyant.md"), (time.time() - t) / 60, butce.harcanan))


if __name__ == "__main__":
    main()
