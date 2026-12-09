#!/usr/bin/env python3
"""Go kanıt arka ucu testleri: panik sınıflandırma (çıktı örnekleriyle) + gerçek Go araç zinciriyle
küçük bir modülde uçtan uca (derle -> girdiyle panik -> yama -> yamalıda panik yok -> asıl ağaç değişmedi)."""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_ajan import ONAY                                         # noqa: E402
import test_ajan                                                   # noqa: E402
from fivegent.ajan.go_arka import panik_siniflandir, go_literal, go_korpus_coz  # noqa: E402
from fivegent.ajan.araclar import AracKutusu                         # noqa: E402

HEDEF_PANIK = """--- FAIL: FuzzFivegent (0.12s)
    --- FAIL: FuzzFivegent (0.00s)
        testing.go:1591: panic: runtime error: index out of range [3] with length 3
            goroutine 21 [running]:
            runtime/debug.Stack()
            	/usr/local/go/src/runtime/debug/stack.go:26 +0x5e
            github.com/x/nas/ie.(*TAIList).UnmarshalBinary(0xc000, {0xc0001, 0x3, 0x3})
            	/tmp/k/go_kopya/ie/tai_list.go:88 +0x1a5
            github.com/x/nas/ie.FuzzFivegent.func1(...)
            	/tmp/k/go_kopya/ie/zz_fivegent_h01_test.go:9 +0x45
    Failing input written to testdata/fuzz/FuzzFivegent/abc
"""


def test_siniflandirma():
    print("\n[GO1] panik sınıflandırma")
    b = panik_siniflandir(HEDEF_PANIK, "/tmp/k/go_kopya", "zz_fivegent_h01_test.go")
    ONAY(b["hata_sinifi"] == "go-index-out-of-range" and b["kategori"] == "go-panik", "dizi sınırı paniği sınıflandı")
    ONAY(b["kaynak_konum"].endswith("ie/tai_list.go:88") and "UnmarshalBinary" in b["suclu_cerceve"],
         "suçlu çerçeve runtime/testing atlanarak hedefte bulundu")
    ONAY(panik_siniflandir("panic: runtime error: invalid memory address or nil pointer dereference\n", "", "")["hata_sinifi"]
         == "go-nil-pointer-dereference", "nil işaretçi")
    ONAY(panik_siniflandir("--- FAIL: FuzzFivegent\n    x_test.go:5: beklenmeyen\n", "", "")["kategori"] == "iddia-abort",
         "t.Fatal paniği değil iddia sayıldı")
    ONAY(not panik_siniflandir("PASS\nok  x 1.0s\n", "", "")["cokme_var"], "temiz çıktı çökme değil")
    RECOVER = ("panic: ParseGMM(): panic: goroutine 8 [running]:\nruntime/debug.Stack()\n\t/go/src/runtime/debug/stack.go:26 +0x5e\n"
               "github.com/free5gc/nas/message.ParseGMM.func1()\n\t/k/go_kopya/message/message.go:497 +0x2f\n"
               "panic({0x7, 0x8})\n\t/go/src/runtime/panic.go:860 +0x13a\n"
               "github.com/free5gc/nas/ie.(*RejectedNssai).UnmarshalBinary(0x1)\n\t/k/go_kopya/ie/rejected_nssai.go:39 +0x4ef\n")
    r = panik_siniflandir(RECOVER, "/k/go_kopya", "zz_fivegent_h01_test.go")
    ONAY(r["kaynak_konum"].endswith("ie/rejected_nssai.go:39") and "RejectedNssai" in r["suclu_cerceve"],
         "recover kapanışı atlandı, suçlu panic( sonrasındaki hedef çerçeve (%s)" % r["kaynak_konum"])
    g = bytes([0, 1, 0x41, 0xff, 0x22, 0x5c])
    ONAY(go_korpus_coz(go_literal(g)) == g, "Go korpus biçimi gidiş-dönüş")


def test_uctan_uca():
    print("\n[GO2] gerçek Go araç zinciriyle uçtan uca")
    if not shutil.which("go"):
        print("  [ATLANDI] go yok"); return
    with tempfile.TemporaryDirectory() as d:
        kaynak = os.path.join(d, "mod"); os.makedirs(os.path.join(kaynak, "ie"))
        open(os.path.join(kaynak, "go.mod"), "w").write("module ornek.test/nas\n\ngo 1.21\n")
        kod = ("package ie\n\n// Coz: ilk bayt eleman sayısı; her eleman 1 bayt.\n"
               "func Coz(b []byte) int {\n\tif len(b) == 0 {\n\t\treturn 0\n\t}\n\tn := int(b[0])\n\ttoplam := 0\n"
               "\tfor i := 0; i < n; i++ {\n\t\ttoplam += int(b[1+i])\n\t}\n\treturn toplam\n}\n")
        open(os.path.join(kaynak, "ie", "coz.go"), "w").write(kod)
        profil = {"dil": "go", "go_modul_koku": ".", "go_paketler": ["ie"], "okuma_dizinleri": ["ie"], "hedef_dizinler": ["ie"],
                  "go_env": {"GOTOOLCHAIN": "local", "GOFLAGS": "-mod=mod"}, "aciklama": "örnek", "giris_noktalari": "-"}
        k = AracKutusu(kaynak, kaynak, os.path.join(d, "cal"), profil=profil)
        harness = ('package ie\n\nimport "testing"\n\nfunc FuzzFivegent(f *testing.F) {\n\tf.Add([]byte{1, 5})\n'
                   '\tf.Fuzz(func(t *testing.T, d []byte) {\n\t\t_ = Coz(d)\n\t})\n}\n')
        hid, ileti = k.harness_derle("Coz", harness)
        ONAY(hid is not None, "harness derlendi (%s)" % ileti[:60])
        r = k.girdi_dene(hid, "0301")                       # 3 eleman dendi, 1 eleman var -> dizi sınırı
        ONAY(r.get("durum") == "cokme" and r["siniflandirma"]["hata_sinifi"] == "go-index-out-of-range",
             "girdiyle panik yeniden üretildi")
        ONAY("coz.go" in (r["siniflandirma"]["kaynak_konum"] or "") and "harness" not in r["yapisal_dogrulama"]["etiket"],
             "suçlu hedefte; [5] harness hatası demedi (%s)" % r["yapisal_dogrulama"]["etiket"])
        y = k.yama_uygula("ie/coz.go", "\tfor i := 0; i < n; i++ {", "\tfor i := 0; i < n && 1+i < len(b); i++ {")
        ONAY("yama_id" in y, "Go yaması derlendi")
        hid2, _ = k.harness_derle("Coz", harness, yama_id=y.get("yama_id"))
        r2 = k.girdi_dene(hid2, "0301")
        ONAY(r2.get("durum") == "temiz", "yamalı sürümde aynı girdi panik vermiyor")
        ONAY(open(os.path.join(kaynak, "ie", "coz.go")).read() == kod and not any("fivegent" in f for f in os.listdir(os.path.join(kaynak, "ie")))
             and not os.path.exists(os.path.join(kaynak, "ie", "testdata")), "asıl kaynak ağacı değişmedi")
        f = k.harness_calistir(hid, 8)
        ONAY(f.get("durum") == "cokme", "fuzz motoru hatayı kendisi buldu (%s)" % f.get("durum"))


if __name__ == "__main__":
    test_siniflandirma(); test_uctan_uca()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (test_ajan._g, test_ajan._k))
    sys.exit(0 if test_ajan._k == 0 else 1)
