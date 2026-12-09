#!/usr/bin/env python3
"""5GENT ajan birim testleri (ağ ve model gerekmez; sahte LLM ile).
Sınanan: kum havuzu yol koruması, okuma araçları, rol döngüsü, deterministik kapılar
(kanıtsız iddia reddi, harness-içi çökme reddi + geri bildirim, denetçi reddi)."""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
from fivegent.ajan.araclar import AracKutusu        # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator   # noqa: E402

_g = _k = 0


def ONAY(kosul, ad):
    global _g, _k
    if kosul:
        _g += 1; print("  [GECTI]", ad)
    else:
        _k += 1; print("  [KALDI]", ad)


def cagri(ad, arg, i=[0]):
    i[0] += 1
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": "t%d" % i[0], "type": "function", "function": {"name": ad, "arguments": json.dumps(arg)}}]}


class SahteLLM:
    """Senaryo: sıradaki yanıtları döndürür; gelen mesajları saklar."""
    def __init__(self, yanitlar):
        self.yanitlar = list(yanitlar); self.gorulen = []
        self.model = "sahte"; self.kullanim = {"istek": 0, "girdi": 0, "cikti": 0, "hata": 0, "sure_sn": 0}

    def sohbet(self, mesajlar, araclar=None):
        self.gorulen.append([dict(m) for m in mesajlar])
        return self.yanitlar.pop(0) if self.yanitlar else {"role": "assistant", "content": "{}"}


def kaynak_agaci(d):
    os.makedirs(os.path.join(d, "lib", "proto")); os.makedirs(os.path.join(d, "src"))
    open(os.path.join(d, "lib", "proto", "t.c"), "w").write(
        "#include <string.h>\n"
        "int ayristir(char *dst, const char *src, int n)\n{\n    memcpy(dst, src, n);\n    return n;\n}\n")
    open(os.path.join(d, "src", "k.c"), "w").write(
        "void f(void)\n{\n    char b[16];\n    ayristir(b, x, 4);\n}\n")
    open(os.path.join(d, "gizli.txt"), "w").write("x")


def test_kum_havuzu():
    print("\n[1] kum havuzu ve okuma araçları")
    with tempfile.TemporaryDirectory() as d:
        kaynak_agaci(d); k = AracKutusu(d, d, os.path.join(d, "cal"))
        izin = ["dosya_oku", "islev_kaynagi", "cagiranlari_bul"]
        ONAY("HATA" in k.cagir("dosya_oku", {"yol": "../../etc/passwd"}, izin), "kök dışı yol reddedildi")
        ONAY("HATA" in k.cagir("dosya_oku", {"yol": "/etc/passwd"}, izin) or "dosya yok" in
             k.cagir("dosya_oku", {"yol": "/etc/passwd"}, izin), "mutlak yol kökün içine çözülür")
        ONAY("HATA" in k.cagir("yama_uygula", {"dosya": "lib/proto/t.c", "eski": "a", "yeni": "b"}, izin),
             "rolde izinsiz araç reddedildi")
        ONAY("memcpy(dst, src, n)" in k.cagir("islev_kaynagi", {"ad": "ayristir"}, izin), "işlev gövdesi bulundu")
        ONAY("src/k.c" in k.cagir("cagiranlari_bul", {"ad": "ayristir"}, izin), "çağıran bulundu")
        ONAY("HATA" in k.cagir("islev_kaynagi", {"ad": "a; rm -rf /"}, izin), "geçersiz işlev adı reddedildi")
        ONAY("boş yama" in k.cagir("yama_uygula", {"dosya": "lib/proto/t.c", "eski": "return n;", "yeni": "return n;"},
                                   ["yama_uygula"]), "boş (etkisiz) yama reddedildi")


def test_rol_dongusu():
    print("\n[2] rol döngüsü: araç çağrısı -> sonuc_bildir")
    with tempfile.TemporaryDirectory() as d:
        kaynak_agaci(d); k = AracKutusu(d, d, os.path.join(d, "cal"))
        ilk = cagri("islev_kaynagi", {"ad": "ayristir"})
        ilk["content"] = "Önce işlevin kaynağını okuyup memcpy uzunluğuna bakacağım."
        ilk["_dusunce"] = "n saldırgandan geliyor olabilir; dst boyutu denetleniyor mu?"
        avci = SahteLLM([ilk,
                         cagri("sonuc_bildir", {"hipotezler": [], "ozet": "temiz"})])
        o = Orkestrator({"avci": avci}, k, os.path.join(d, "cal"))
        s = o.rol("avci", "Hedef işlev: ayristir")
        ONAY(s == {"hipotezler": [], "ozet": "temiz"}, "sonuç şemadan döndü")
        arac_ciktisi = [m for m in avci.gorulen[-1] if m["role"] == "tool"]
        ONAY(arac_ciktisi and "memcpy" in arac_ciktisi[0]["content"], "araç çıktısı modele iletildi")
        kayit = open(os.path.join(d, "cal", "kayit.jsonl")).read()
        ONAY('"olay": "arac"' in kayit and '"rol_bitti"' in kayit, "denetim izi yazıldı")
        olaylar = [json.loads(x) for x in kayit.splitlines()]
        du = [x for x in olaylar if x["olay"] == "dusunce"]
        ONAY(du and du[0]["rol"] == "avci" and "memcpy" in du[0]["metin"] and "dst" in du[0]["akil"],
             "ajanın açıklaması ve düşünme metni kayda yazıldı (arayüz: ne düşündü)")
        ONAY(all(x.get("rol") == "avci" for x in olaylar if x["olay"] == "arac"), "araç olayı hangi ajanın çağırdığını taşıyor")
        ONAY(all("_dusunce" not in m for m in avci.gorulen[-1]), "düşünme metni modele geri gönderilmedi")


class SahteKutu(AracKutusu):
    """Derleme yerine kayıtları elle dolduran kutu (kapı mantığını sınamak için)."""
    def __init__(self, d, cokme=None):
        super().__init__(d, d, os.path.join(d, "cal")); self._cokme = cokme
        self.harnessler["h1"] = {"islev": "ayristir", "kaynak": os.path.join(d, "h1.c"), "ikili": "", "yama": None}
        open(os.path.join(d, "h1.c"), "w").write("int LLVMFuzzerTestOneInput(){return 0;}")

    def girdi_dene(self, harness_id, girdi_hex):
        return dict(self._cokme or {"durum": "temiz"}, harness_id=harness_id)


def test_kapilar():
    print("\n[3] deterministik kapılar")
    with tempfile.TemporaryDirectory() as d:
        kaynak_agaci(d)
        # (a) Kanıtsız iddia: model "kanitlandi" der ama kayıtlı çökme yok -> reddedilir
        k = SahteKutu(d)
        avci = SahteLLM([cagri("sonuc_bildir", {"hipotezler": [{"aciklama": "taşma", "guven": 0.9}], "ozet": ""})])
        kn = SahteLLM([cagri("sonuc_bildir", {"durum": "kanitlandi", "harness_id": "h1", "cokme_id": "c99"})])
        o = Orkestrator({"avci": avci, "kanitci": kn}, k, os.path.join(d, "cal"))
        r = o.islev_isle("ayristir", 1)
        ONAY(r["bulgular"][0]["sonuc"] == "kanitsiz-iddia", "kanıtsız 'kanıtladım' iddiası reddedildi (K1)")

        # (b) Harness içi çökme: K2 reddeder, kanıtçıya geri bildirimle ikinci deneme yapılır
        harness_cokmesi = {"durum": "cokme", "siniflandirma": {"kategori": "bellek-guvenligi", "kaynak_konum": "h1.c:3"},
                           "yapisal_dogrulama": {"etiket": "olasi-yanlis-alarm (harness hatasi)"}, "asan_ozeti": "bad-free"}
        k = SahteKutu(d, harness_cokmesi)
        k.cokmeler["c1"] = {"harness": "h1", "girdi_hex": "00"}
        avci = SahteLLM([cagri("sonuc_bildir", {"hipotezler": [{"aciklama": "x", "guven": 0.9}], "ozet": ""})])
        kn = SahteLLM([cagri("sonuc_bildir", {"durum": "kanitlandi", "harness_id": "h1", "cokme_id": "c1"}),
                       cagri("sonuc_bildir", {"durum": "kanitlanamadi"})])
        o = Orkestrator({"avci": avci, "kanitci": kn}, k, os.path.join(d, "cal"))
        r = o.islev_isle("ayristir", 1)
        ikinci_gorev = [m for m in kn.gorulen[-1] if m["role"] == "user"][0]["content"]
        ONAY("REDDEDİLDİ" in ikinci_gorev and "bad-free" in ikinci_gorev, "K2 reddi kanıtçıya geri bildirim oldu")
        ONAY(r["bulgular"][0]["sonuc"] == "kanitlanamadi", "ikinci deneme sonucu kaydedildi")

        # (c) Gerçek çökme ama denetçi yanlış alarm der -> yamaya geçilmez
        hedef_cokmesi = {"durum": "cokme", "siniflandirma": {"kategori": "bellek-guvenligi", "kaynak_konum": "lib/proto/t.c:4"},
                         "yapisal_dogrulama": {"etiket": "belirsiz"}, "asan_ozeti": "heap-buffer-overflow", "girdi_hex": "00"}
        k = SahteKutu(d, hedef_cokmesi)
        k.cokmeler["c1"] = {"harness": "h1", "girdi_hex": "00"}
        avci = SahteLLM([cagri("sonuc_bildir", {"hipotezler": [{"aciklama": "x", "guven": 0.9}], "ozet": ""})])
        kn = SahteLLM([cagri("sonuc_bildir", {"durum": "kanitlandi", "harness_id": "h1", "cokme_id": "c1"})])
        dn = SahteLLM([cagri("sonuc_bildir", {"karar": "yanlis-alarm", "neden": "çıktı tamponu küçük",
                                              "harness_sozlesmeye_uygun": False})])
        ym = SahteLLM([])
        o = Orkestrator({"avci": avci, "kanitci": kn, "denetci": dn, "yamaci": ym}, k, os.path.join(d, "cal"))
        r = o.islev_isle("ayristir", 1)
        ONAY(r["bulgular"][0]["sonuc"] == "denetci:yanlis-alarm", "denetçi reddi kaydedildi")
        # (d) D1: READ çökmesine 'yazma' etkisi iddiası uyarı alır
        hedef_cokmesi["siniflandirma"]["erisim"] = "READ"
        k = SahteKutu(d, hedef_cokmesi); k.cokmeler["c1"] = {"harness": "h1", "girdi_hex": "00"}
        avci = SahteLLM([cagri("sonuc_bildir", {"hipotezler": [{"aciklama": "x", "guven": 0.9}], "ozet": ""})])
        kn = SahteLLM([cagri("sonuc_bildir", {"durum": "kanitlandi", "harness_id": "h1", "cokme_id": "c1"})])
        dn = SahteLLM([cagri("sonuc_bildir", {"karar": "belirsiz", "neden": "-", "harness_sozlesmeye_uygun": True,
                                              "etki": "yığın taşması ile return adresi bozulur"})])
        o = Orkestrator({"avci": avci, "kanitci": kn, "denetci": dn, "yamaci": SahteLLM([])}, k, os.path.join(d, "cal"))
        r = o.islev_isle("ayristir", 1)
        d1 = [a["D1"] for a in r["bulgular"][0]["asamalar"] if "D1" in a]
        ONAY(d1 and d1[0].startswith("UYARI"), "D1: READ'e yazma etkisi iddiası uyarı aldı (alan yok, kelime yedeği)")
        # (e) yapılandırılmış alan: olumsuz cümle ("yazma gözlenmedi") + etki_erisim=READ -> uyarı YOK
        k = SahteKutu(d, hedef_cokmesi); k.cokmeler["c1"] = {"harness": "h1", "girdi_hex": "00"}
        avci = SahteLLM([cagri("sonuc_bildir", {"hipotezler": [{"aciklama": "x", "guven": 0.9}], "ozet": ""})])
        kn = SahteLLM([cagri("sonuc_bildir", {"durum": "kanitlandi", "harness_id": "h1", "cokme_id": "c1"})])
        dn = SahteLLM([cagri("sonuc_bildir", {"karar": "belirsiz", "neden": "-", "harness_sozlesmeye_uygun": True,
                                              "etki": "1 baytlık okuma; yazma taşması gözlenmedi", "etki_erisim": "READ"})])
        o = Orkestrator({"avci": avci, "kanitci": kn, "denetci": dn, "yamaci": SahteLLM([])}, k, os.path.join(d, "cal"))
        r = o.islev_isle("ayristir", 1)
        d1 = [a["D1"] for a in r["bulgular"][0]["asamalar"] if "D1" in a]
        ONAY(d1 and not d1[0].startswith("UYARI"), "D1: olumsuz cümle + etki_erisim=READ yanlış uyarı vermedi")
        ONAY(not ym.gorulen, "denetçi reddinde yamacı çağrılmadı")
        dgorev = [m for m in dn.gorulen[0] if m["role"] == "user"][0]["content"]
        ONAY("HARNESS KAYNAĞI" in dgorev and "sozlesme_gerekcesi" not in dgorev,
             "denetçi kanıtı görüyor, kanıtçının gerekçesini görmüyor")


def test_tesadufi():
    print("\n[4] tesadüfi bulgu: kanıtçı 'kanıtlanamadı' der ama hedefte çökme kaydı var")
    with tempfile.TemporaryDirectory() as d:
        kaynak_agaci(d)
        cokme = {"durum": "cokme", "siniflandirma": {"kategori": "bellek-guvenligi", "kaynak_konum": "lib/proto/t.c:4", "erisim": "READ"},
                 "yapisal_dogrulama": {"etiket": "belirsiz"}, "asan_ozeti": "heap-buffer-overflow READ", "girdi_hex": "0001"}

        class Kutu(SahteKutu):
            def harness_derle(self, islev, c_kodu, yama_id=None):
                self.harnessler["h2"] = {"islev": islev, "kaynak": os.path.join(d, "h1.c"), "ikili": "", "yama": yama_id}
                self.cokmeler["c5"] = {"harness": "h2", "girdi_hex": "0001",
                                       "siniflandirma": cokme["siniflandirma"], "yapisal": {"etiket": "belirsiz"}}
                return "h2", "derlendi"
        k = Kutu(d, cokme)
        kn = SahteLLM([cagri("harness_derle", {"islev": "ayristir", "c_kodu": "int LLVMFuzzerTestOneInput(){}"}),
                       cagri("sonuc_bildir", {"durum": "kanitlanamadi", "not": "hipotez çürütüldü"})])
        dn = SahteLLM([cagri("sonuc_bildir", {"karar": "yanlis-alarm", "neden": "-", "harness_sozlesmeye_uygun": True,
                                              "alintilar": [], "etki_erisim": "READ"})])
        o = Orkestrator({"kanitci": kn, "denetci": dn, "yamaci": SahteLLM([])}, k, os.path.join(d, "cal"))
        b = o.hipotez_kanitla("ayristir", {"aciklama": "yazma taşması (yanlış mekanizma)"})
        T = [a["T"] for a in b["asamalar"] if "T" in a]
        ONAY(T and b.get("tesadufi"), "hipotez dışı çökme tesadüfi bulgu olarak kapılara alındı")
        ONAY(any("K1" in a for a in b["asamalar"]) and dn.gorulen, "K1 ve bağımsız denetçi çalıştı")
        k2 = SahteKutu(d)
        kn2 = SahteLLM([cagri("sonuc_bildir", {"durum": "kanitlanamadi"})])
        b2 = Orkestrator({"kanitci": kn2}, k2, os.path.join(d, "cal")).hipotez_kanitla("ayristir", {"aciklama": "x"})
        ONAY(b2["sonuc"] == "kanitlanamadi" and not b2.get("tesadufi"), "çökme kaydı yoksa sonuç değişmedi")
        # orkestratör keşif fuzzu: harness derlendi, kanıtçı fuzz etmedi -> orkestratör 30 sn fuzz eder, çökme T kapısına
        class Kutu3(SahteKutu):
            def harness_derle(self, islev, c_kodu, yama_id=None):
                self.harnessler["h3"] = {"islev": islev, "kaynak": os.path.join(d, "h1.c"), "ikili": "", "yama": None}
                return "h3", "derlendi"
            def harness_calistir(self, hid, saniye=30):
                self.fuzzlandi = (hid, saniye)
                self.cokmeler["c9"] = {"harness": hid, "girdi_hex": "0001", "siniflandirma": cokme["siniflandirma"],
                                       "yapisal": {"etiket": "belirsiz"}}
                return {"durum": "cokme", "kosum": 3000, "cokme_id": "c9"}
        k3 = Kutu3(d, cokme)
        kn3 = SahteLLM([cagri("harness_derle", {"islev": "ayristir", "c_kodu": "int LLVMFuzzerTestOneInput(){}"}),
                        cagri("sonuc_bildir", {"durum": "kanitlanamadi"})])
        dn3 = SahteLLM([cagri("sonuc_bildir", {"karar": "yanlis-alarm", "neden": "-", "harness_sozlesmeye_uygun": True,
                                               "alintilar": [], "etki_erisim": "READ"})])
        b3 = Orkestrator({"kanitci": kn3, "denetci": dn3, "yamaci": SahteLLM([])}, k3, os.path.join(d, "cal")).hipotez_kanitla("ayristir", {"aciklama": "x"})
        ONAY(getattr(k3, "fuzzlandi", None) == ("h3", 30) and any("F" in a for a in b3["asamalar"]) and b3.get("tesadufi"),
             "fuzz edilmemiş harness'i orkestratör 30 sn fuzz etti, çökme tesadüfi bulgu oldu")


if __name__ == "__main__":
    test_kum_havuzu(); test_rol_dongusu(); test_kapilar(); test_tesadufi()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (_g, _k))
    sys.exit(0 if _k == 0 else 1)
