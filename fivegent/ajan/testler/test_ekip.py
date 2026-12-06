#!/usr/bin/env python3
"""Kırmızı takım operasyonu birim testleri (sahte modellerle; ağ/derleme gerekmez)."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_ajan import SahteLLM, SahteKutu, cagri, kaynak_agaci, ONAY  # noqa: E402
import test_ajan                                                       # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator                       # noqa: E402
from fivegent.ajan.ekip import Operasyon, operasyon_raporu              # noqa: E402
from fivegent.ajan.roller import ROLLER                                 # noqa: E402


def bitir(arg):
    return cagri("sonuc_bildir", arg)


def test_operasyon():
    print("\n[E] kırmızı takım operasyonu: pano haberleşmesi ve turlar")
    with tempfile.TemporaryDirectory() as d:
        kaynak_agaci(d)
        k = SahteKutu(d)                         # kanıtçı hiçbir şey kanıtlayamayacak (temiz)
        senaryo = {"senaryolar": [{"baslik": "SGsAP VLR adı", "giris_noktasi": "src/k.c", "veri_yolu": "IE -> ayristir",
                                   "hedef_islevler": ["ayristir"], "bakis_acilari": ["protokol", "bellek", "gecersiz"]}]}
        H = lambda a, g: {"islev": "ayristir", "aciklama": a, "guven": g, "satir": 4}
        llm = {r: SahteLLM([]) for r in ROLLER}
        llm["lider"] = SahteLLM([cagri("kod_ara", {"desen": "ayristir"}), bitir(senaryo)])
        llm["uzman_protokol"] = SahteLLM([bitir({"hipotezler": [H("n saldırganca kontrol ediliyor", 0.6)]})])
        llm["uzman_bellek"] = SahteLLM([bitir({"hipotezler": [H("memcpy n > dst", 0.5)]})])
        # çapraz: protokol, bellek'in hipotezine (P3) itiraz eder + kendi hipotezine (P2) destek vermeye çalışır (yok sayılmalı)
        llm["uzman_protokol_capraz"] = SahteLLM([
            bitir({"tepkiler": [{"hedef": "P3", "tur": "itiraz", "gerekce": "çağıran 16 bayt veriyor"},
                                {"hedef": "P2", "tur": "destek", "gerekce": "kendi"}]}),
            bitir({"tepkiler": [], "yeni_hipotezler": [H("ikinci yol: n=0 iken", 0.4)]})])  # geri besleme turu
        llm["uzman_bellek_capraz"] = SahteLLM([
            bitir({"tepkiler": [{"hedef": "P2", "tur": "zincir", "gerekce": "P2 + uzunluk kesmesi"},
                                {"hedef": "P99", "tur": "destek", "gerekce": "yok"}]})])
        llm["lider_secim"] = SahteLLM([bitir({"secilenler": [{"hipotez": "P2", "gerekce": "zincir desteği"},
                                                             {"hipotez": "P1", "gerekce": "senaryo, hipotez değil"}]})])
        llm["kanitci"] = SahteLLM([bitir({"durum": "kanitlanamadi"}), bitir({"durum": "kanitlanamadi"})])
        o = Orkestrator(llm, k, os.path.join(d, "cal"))
        op = Operasyon(o, en_cok_senaryo=3, en_cok_kanit=2)
        sonuc = op.calistir("test kapsamı")
        p = op.pano
        ONAY(p.bul("P1")["tur"] == "senaryo" and p.bul("P1")["icerik"]["bakis_acilari"] == ["protokol", "bellek"],
             "senaryo panoya yazıldı; geçersiz bakış açısı ayıklandı")
        ONAY([h["yazar"] for h in p.hipotezler()][:2] == ["protokol", "bellek"], "iki uzman bağımsız hipotez yazdı")
        tep = [(i["yazar"], i["tur"], i["hedef"]) for i in p.iletiler if i["tur"] in ("itiraz", "destek", "zincir")]
        ONAY(("protokol", "itiraz", "P3") in tep and ("bellek", "zincir", "P2") in tep, "çapraz tepkiler hedefe bağlandı")
        ONAY(("protokol", "destek", "P2") not in tep, "uzmanın kendi hipotezine tepkisi yok sayıldı")
        ONAY(not any(t[2] == "P99" for t in tep), "var olmayan iletiye tepki yok sayıldı")
        ONAY(p.puan("P3") < 0.5 and p.puan("P2") > 0.6, "itiraz puanı düşürdü, zincir yükseltti")
        bellek_capraz_gorev = [m for m in llm["uzman_bellek_capraz"].gorulen[0] if m["role"] == "user"][0]["content"]
        ONAY("SENİN HİPOTEZİN" in bellek_capraz_gorev and "[P2] HİPOTEZ (protokol" in bellek_capraz_gorev,
             "uzman panoyu görüyor; kendi iletisi ayrı işaretli")
        ONAY(sonuc["secim"][0] == "P2" and "P1" not in sonuc["secim"], "lider seçimi alındı; hipotez olmayan seçim ayıklandı")
        kn_gorev = [m for m in llm["kanitci"].gorulen[0] if m["role"] == "user"][0]["content"]
        ONAY("Ekip tepkileri" in kn_gorev and "zincir" in kn_gorev, "kanıtçı ekip tepkilerini görüyor")
        ONAY(any(i["tur"] == "kanit" and i["hedef"] == "P2" for i in p.iletiler), "kanıt sonucu panoya döndü")
        gb = [h for h in p.hipotezler() if h["icerik"].get("_senaryo") == "geri-besleme"]
        ONAY(gb and any(b.get("pano_id") == gb[0]["id"] for b in sonuc["bulgular"]),
             "geri besleme turunda yeni hipotez doğdu ve kanıt hattına girdi")
        r = operasyon_raporu(op, {"sahte": {"istek": 1, "girdi": 1, "cikti": 1, "hata": 0, "sure_sn": 0}})
        ONAY("Haberleşme dökümü" in r and "ITIRAZ -> P3" in r, "rapor haberleşme dökümünü içeriyor")


class _Cokertici(SahteLLM):
    def sohbet(self, mesajlar, araclar=None):
        raise SystemExit("süreç öldürüldü (benzetim)")   # gerçek ölüm sıradan istisna gibi yakalanmaz


def test_devam():
    print("\n[E2] kalıcılık: çökme sonrası panodan kaldığı yerden devam")
    with tempfile.TemporaryDirectory() as d:
        kaynak_agaci(d)
        cal = os.path.join(d, "cal")
        senaryo = {"senaryolar": [{"baslik": "S", "hedef_islevler": ["ayristir"], "bakis_acilari": ["bellek", "protokol"]}]}
        H = {"hipotezler": [{"islev": "ayristir", "aciklama": "x", "guven": 0.7}]}
        llm = {r: SahteLLM([]) for r in ROLLER}
        llm["lider"] = SahteLLM([bitir(senaryo)])
        llm["uzman_bellek"] = SahteLLM([bitir(H)]); llm["uzman_protokol"] = SahteLLM([bitir(H)])
        llm["uzman_bellek_capraz"] = _Cokertici([])
        op = Operasyon(Orkestrator(llm, SahteKutu(d), cal), en_cok_senaryo=1, en_cok_kanit=1)
        try:
            op.calistir("kapsam")
            coktu = False
        except SystemExit:
            coktu = True
        ONAY(coktu, "operasyon çapraz turda çöktü (benzetim)")
        # yeni süreç: lider ve T1 uzmanları ÇAĞRILMAMALI
        llm2 = {r: SahteLLM([]) for r in ROLLER}
        llm2["uzman_bellek_capraz"] = SahteLLM([bitir({"tepkiler": [{"hedef": "P2", "tur": "destek", "gerekce": "g"}]})])
        llm2["uzman_protokol_capraz"] = SahteLLM([bitir({"tepkiler": []})])
        llm2["lider_secim"] = SahteLLM([bitir({"secilenler": [{"hipotez": "P2"}]})])
        llm2["kanitci"] = SahteLLM([bitir({"durum": "kanitlanamadi"})] * 3)
        op2 = Operasyon(Orkestrator(llm2, SahteKutu(d), cal), en_cok_senaryo=1, en_cok_kanit=1)
        sonuc = op2.calistir("kapsam", devam=True)
        ONAY(not llm2["lider"].gorulen and not llm2["uzman_bellek"].gorulen and not llm2["uzman_protokol"].gorulen,
             "devamda keşif ve hipotez turu yeniden yapılmadı")
        ONAY(llm2["uzman_bellek_capraz"].gorulen and sonuc["secim"] == ["P2"], "kalan turlar (çapraz, seçim) yapıldı")
        ONAY(any(b.get("pano_id") == "P2" for b in sonuc["bulgular"]), "seçilen hipotez kanıt hattına girdi")
        n = len([l for l in open(os.path.join(cal, "pano.jsonl"))])
        ONAY(n == len(op2.pano.iletiler), "pano dosyası ile bellek tutarlı (%d ileti)" % n)


def test_karma_secim():
    print("\n[E3] karma seçim: lider en yüksek puanlıyı eleyemez; işlev çeşitliliği")
    with tempfile.TemporaryDirectory() as d:
        kaynak_agaci(d)
        llm = {r: SahteLLM([]) for r in ROLLER}
        # lider yalnız düşük puanlı ve aynı işlevdeki iki hipotezi seçer, en yükseği "bütçem bitti" diye eler
        llm["lider_secim"] = SahteLLM([bitir({"secilenler": [{"hipotez": "P3"}, {"hipotez": "P4"}],
                                             "elenenler": [{"hipotez": "P1", "gerekce": "adım bütçem bitti"}]})])
        op = Operasyon(Orkestrator(llm, SahteKutu(d), os.path.join(d, "cal")), en_cok_kanit=3)
        for i, (f, g) in enumerate((("fqdn", 0.85), ("tlv", 0.80), ("compound", 0.30), ("compound", 0.25))):
            op.pano.ekle("u%d" % i, "hipotez", {"islev": f, "aciklama": "h", "guven": g})
        s = op.secim(3)
        ONAY(s[0] == "P1", "en yüksek puanlı hipotez (P1) taban olarak seçildi, lider eleyemedi")
        ONAY(s[:2] == ["P1", "P2"], "3 yerin 2'si pano tabanı (farklı işlevlerde en yüksek puanlılar)")
        ONAY("P3" in s and len(s) == 3, "liderin seçimi kalan yere girdi")
        ONAY(sum(1 for x in s if op.pano.bul(x)["icerik"]["islev"] == "compound") <= 2, "seçim 3 yerle sınırlı")
        # şemadan sapan model çıktısı: düz kimlik listesi + anlamsız öğe
        op.ork.llm_rol["lider_secim"] = SahteLLM([bitir({"secilenler": ["P3", 42, None, "P99"]})])
        op.pano.iletiler = [i for i in op.pano.iletiler if i["tur"] != "secim"]
        s2 = op.secim(3)
        ONAY("P3" in s2 and "P99" not in s2 and len(s2) == 3, "düz kimlik listesi kabul edildi, geçersizler atlandı")
        op.ork.kapsamda_mi = lambda islev: islev != "fqdn"          # fqdn kapsam dışı sayılsın
        op.ork.llm_rol["lider_secim"] = SahteLLM([bitir({"secilenler": ["P1"]})])
        op.pano.iletiler = [i for i in op.pano.iletiler if i["tur"] != "secim"]
        ONAY("P1" not in op.secim(3), "kapsam dışı işlevin hipotezi (lider seçse de) kanıta gitmedi")
        op._uzman_hipotezlerini_yaz("bellek", "x", {"hipotezler": "metin", "yeni_hipotezler": None})
        ONAY(True, "liste yerine metin/None dönen alan çökertmedi")


if __name__ == "__main__":
    test_operasyon(); test_devam(); test_karma_secim()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (test_ajan._g, test_ajan._k))
    sys.exit(0 if test_ajan._k == 0 else 1)
