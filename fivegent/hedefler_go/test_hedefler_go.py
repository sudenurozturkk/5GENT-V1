#!/usr/bin/env python3
"""Go hedefleri (free5GC) ölçüm hattı testleri.

Hafif: harness sarıcı (bilinen imza süzgeci) kaynak dönüşümü, sınıf düzeltme, erişilebilirlik ön denetimi.
Ağır: gerçek Go araç zinciri + bubblewrap ile küçük bir modülde süzgecin iki ayrı paniği sırayla bulup imzasını hedef
dosyada göstermesi; free5GC kaynağı varsa (kaynak_cek.sh) düz harness'lerin yalıtım içinde derlenmesi. Araç ya da kaynak
yoksa "[ATLANDI]" yazar.
"""
import os
import shutil
import sys
import tempfile

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BURASI, "..", ".."))
sys.path.insert(0, os.path.join(BURASI, "..", "guvenlik"))
from fivegent.hedefler_go import olcum                      # noqa: E402
from fivegent.hedefler_go.free5gc import erisim             # noqa: E402

_g = _k = 0


def ONAY(kosul, ad):
    global _g, _k
    if kosul:
        _g += 1; print("  [GECTI]", ad)
    else:
        _k += 1; print("  [KALDI]", ad)


def test_sarici():
    print("\n[HG1] harness sarıcı ve sınıf düzeltme")
    kod = "package ie\n\nfunc FuzzX(f *testing.F) {\n\tf.Add([]byte{1})\n\tf.Fuzz(func(t *testing.T, d []byte) {})\n}\n"
    yeni, n = olcum.kaynak_sar(kod)
    ONAY(n == 1 and "fivegentFuzz(f, func(t *testing.T" in yeni and "f.Add(" in yeni, "f.Fuzz( sarıldı, f.Add dokunulmadı")
    yeni2, n2 = olcum.kaynak_sar(kod.replace("f *testing.F", "ff *testing.F").replace("f.Fuzz", "ff.Fuzz"))
    ONAY(n2 == 1 and "fivegentFuzz(ff, " in yeni2, "farklı alıcı adı da sarıldı")
    ONAY(olcum.paket_adi("// yorum\npackage message_test\n") == "message_test", "paket adı")
    nas_cikti = ("panic: FIVEGENT_GERI_KAZANILMIS_PANIK ParseGSM(): panic: goroutine 9 [running]:\nruntime/debug.Stack()\n"
                 "panic({0x1, 0x2})\n\t/x/src/runtime/panic.go:860\nruntime.goPanicIndex(0x0, 0x0)\n")
    ONAY(olcum.sinif_duzelt(nas_cikti, "go-panic") == "go-index-out-of-range", "recover'lı panikte sınıf yığından çıkarıldı")
    ONAY(olcum.sinif_duzelt("x", "go-nil-pointer-dereference") == "go-nil-pointer-dereference", "bilinen sınıf korunur")
    ONAY("FIVEGENT_IMZA" in olcum.SUZGEC_GO and "%s" in olcum.SUZGEC_GO.split("\n")[1], "süzgeç şablonu paket adı alır")


def test_erisim():
    print("\n[HG2] erişilebilirlik ön denetimi (modelsiz)")
    with tempfile.TemporaryDirectory() as d:
        y = os.path.join(d, "a.go")
        open(y, "w").write("package ie\n\nfunc (i *IE) FTEID() (int, error) {\n\treturn int(i.Payload[0]), nil\n}\n\n"
                           "func Parse(b []byte) error {\n\treturn nil\n}\n")
        ONAY(erisim.kapsayan_islev(y, 4) == "IE.FTEID" and erisim.kapsayan_islev(y, 8) == "Parse", "kapsayan işlev bulundu")
        nf = os.path.join(d, "nf"); os.makedirs(nf)
        open(os.path.join(nf, "h.go"), "w").write("package nf\nfunc h(m *M) { _, _ = m.CreatePDR[0].FTEID() }\n")
        open(os.path.join(nf, "h_test.go"), "w").write("package nf\nfunc t() { x.SubsequentTimeQuota() }\n")
        adlar = erisim.nf_cagrilari(nf)
        ONAY("FTEID" in adlar and "SubsequentTimeQuota" not in adlar, "NF çağrıları test dosyaları hariç toplandı")
    cikti = ("panic: runtime error: slice bounds out of range [:4] with capacity 0\n"
             "github.com/wmnsk/go-pfcp/ie.(*IE).FTEID(0xc0)\n\t/k/ie/f-teid.go:23 +0x12c\n"
             "github.com/wmnsk/go-pfcp/message.(*SessionEstablishmentRequest).UnmarshalBinary(0x1)\n\t/k/message/x.go:9\n"
             "github.com/wmnsk/go-pfcp/message_test.FuzzDuzPFCP.func1(0x0)\n\t/k/message/zz_duz_pfcp_test.go:70\n")
    yigin = erisim.yigin_islevleri(cikti, "github.com/wmnsk/go-pfcp")
    ONAY(yigin[:2] == ["IE.FTEID", "SessionEstablishmentRequest.UnmarshalBinary"] and not any("Fuzz" in a for a in yigin),
         "yığın işlevleri (harness hariç): %s" % yigin)
    r = erisim.degerlendir("upf", "pfcp", yigin, {"FTEID", "Parse"})
    ONAY(r["etiket"] == "nf-cikisi" and r["eslesen"], "UPF erişimci paniği -> NF çıkışı adayı")
    r2 = erisim.degerlendir("smf", "pfcp", ["IE.SubsequentTimeQuota"], {"FTEID"})
    ONAY(r2["etiket"] == "erisilmez-aday", "NF'nin çağırmadığı erişimci -> erişilmez aday")
    r3 = erisim.degerlendir("amf", "nas", ["IntegrityProtectionMaxDataRate.UnmarshalBinary", "ParseGSM"], {"ParseGSM"})
    ONAY(r3["etiket"] == "hata-donusu", "NAS Parse içi panik -> kütüphane hataya çevirir")


def _go_var():
    return shutil.which("go") and shutil.which("bwrap")


def test_suzgec_uctan_uca():
    print("\n[HG3] bilinen imza süzgeci: gerçek Go + bubblewrap ile uçtan uca")
    if not _go_var():
        print("  [ATLANDI] go ya da bwrap yok"); return
    import yalitim
    try:
        yalitim.politika_denetle(yalitim.kullanilabilir_seviye())
    except Exception as x:   # noqa: BLE001
        print("  [ATLANDI] yalıtım yok: %s" % x); return
    with tempfile.TemporaryDirectory() as d:
        kaynak = os.path.join(d, "mod"); os.makedirs(os.path.join(kaynak, "ie"))
        open(os.path.join(kaynak, "go.mod"), "w").write("module ornek.test/iki\n\ngo 1.21\n")
        open(os.path.join(kaynak, "ie", "coz.go"), "w").write(
            "package ie\n\n// Coz: iki ayrı hata: b[0]==1 ise dizi sınırı, b[0]==2 ise nil işaretçi.\n"
            "func Coz(b []byte) int {\n\tif len(b) == 0 {\n\t\treturn 0\n\t}\n\tif b[0] == 1 {\n\t\treturn int(b[5])\n\t}\n"
            "\tif b[0] == 2 {\n\t\tvar p *int\n\t\treturn *p\n\t}\n\treturn 0\n}\n")
        harness = os.path.join(d, "h_test.go")
        open(harness, "w").write('package ie\n\nimport "testing"\n\nfunc FuzzIki(f *testing.F) {\n\tf.Add([]byte{0})\n'
                                 '\tf.Fuzz(func(t *testing.T, d []byte) { _ = Coz(d) })\n}\n')
        olcum.HEDEFLER["deneme"] = {"kaynak": kaynak, "modul": "ornek.test/iki", "upstream": [], "duz": ("ie", "FuzzIki", harness)}
        eski = dict(olcum.GO_ENV)
        olcum.GO_ENV.update({"GOTOOLCHAIN": "local"})
        try:
            cal = os.path.join(d, "cal")
            os.makedirs(cal)
            yal = olcum._yalitim(cal, [kaynak, os.path.expanduser("~/go/pkg/mod")])
            kopya = olcum.kopya_hazirla("deneme", cal, [("ie", harness)])
            r = olcum.fuzz_dongu(yal, kopya, "ie", "FuzzIki", 40, cal, parallel=2)
            imzalar = r["benzersiz_imza"]
            ONAY(len(imzalar) == 2 and all(i.startswith("ie/coz.go:") for i in imzalar),
                 "iki ayrı panik sırayla bulundu, imzalar hedefte: %s" % imzalar)
            siniflar = {c["sinif"] for c in r["cokmeler"]}
            ONAY({"go-index-out-of-range", "go-nil-pointer-dereference"} <= siniflar, "sınıflar: %s" % siniflar)
            ONAY(not os.path.exists(os.path.join(kaynak, "ie", "testdata")) and len(os.listdir(os.path.join(kaynak, "ie"))) == 1,
                 "asıl kaynak ağacı değişmedi")
            k = olcum.kapsam(yal, kopya, "deneme", [("ie", "FuzzIki")], cal, imzalar)
            ONAY(k.get("deyim", 0) > 0 and 0 < k.get("yuzde", 0) <= 100, "kapsam yeniden oynatıldı: %s" % k)
        finally:
            olcum.GO_ENV.clear(); olcum.GO_ENV.update(eski)
            olcum.HEDEFLER.pop("deneme", None)


def test_free5gc_duz_derleme():
    print("\n[HG4] free5GC düz harness'leri yalıtım içinde derlenir (kaynak varsa)")
    if not _go_var():
        print("  [ATLANDI] go ya da bwrap yok"); return
    eksik = [h for h, v in olcum.HEDEFLER.items() if h in ("nas", "ngap", "pfcp") and not os.path.isdir(v["kaynak"])]
    if eksik:
        print("  [ATLANDI] free5GC kaynağı yok (%s); bkz. fivegent/hedefler_go/free5gc/kaynak_cek.sh" % ", ".join(eksik)); return
    with tempfile.TemporaryDirectory() as d:
        for hedef in ("nas", "ngap", "pfcp"):
            h = olcum.HEDEFLER[hedef]
            pdir, ad, dosya = h["duz"]
            cal = os.path.join(d, hedef); os.makedirs(cal)
            yal = olcum._yalitim(cal, [h["kaynak"], os.path.expanduser("~/go/pkg/mod")])
            kopya = olcum.kopya_hazirla(hedef, cal, [(pdir, os.path.join(olcum.HARNESS, dosya))])
            rc, out = olcum.go(yal, ["vet", "./" + pdir], kopya, 600)
            ONAY(rc == 0, "%s: go vet temiz%s" % (hedef, "" if rc == 0 else " -> " + out[-300:]))


if __name__ == "__main__":
    test_sarici(); test_erisim(); test_suzgec_uctan_uca(); test_free5gc_duz_derleme()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (_g, _k))
    sys.exit(1 if _k else 0)
