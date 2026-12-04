#!/usr/bin/env python3
"""Varyant analizi + ağdan erişilebilir assert (uzaktan DoS) kapısı testleri (sahte model, geçici git deposu)."""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_ajan import SahteLLM, SahteKutu, cagri, ONAY        # noqa: E402
import test_ajan                                               # noqa: E402
from fivegent.ajan.araclar import AracKutusu                    # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator               # noqa: E402
from fivegent.ajan.varyant import madenci, VaryantAnalizi, duzeltilen_islevler  # noqa: E402

ESKI = ("int ie_a_parse(char *dst, const unsigned char *src, int len)\n{\n    memcpy(dst, src + 1, len);\n    return 0;\n}\n\n"
        "int ie_b_parse(char *dst, const unsigned char *src, int len)\n{\n    memcpy(dst, src + 1, len);\n    return 0;\n}\n")
YENI = ESKI.replace("int ie_a_parse(char *dst, const unsigned char *src, int len)\n{\n    memcpy",
                    "int ie_a_parse(char *dst, const unsigned char *src, int len)\n{\n    if (len < 1)\n        return -1;\n    memcpy")


def depo(d):
    os.makedirs(os.path.join(d, "lib", "nas"))
    g = lambda *a: subprocess.run(["git", "-C", d] + list(a), capture_output=True, text=True)
    g("init", "-q"); g("config", "user.email", "t@t"); g("config", "user.name", "t")
    open(os.path.join(d, "lib", "nas", "ie.c"), "w").write(ESKI); g("add", "-A"); g("commit", "-qm", "ilk")
    open(os.path.join(d, "lib", "nas", "ie.c"), "w").write(YENI); g("add", "-A"); g("commit", "-qm", "nas: check IE length before reading it")
    open(os.path.join(d, "lib", "nas", "README"), "w").write("x"); g("add", "-A"); g("commit", "-qm", "docs: typo")


def test_madenci():
    print("\n[V1] yama madencisi (modelsiz)")
    with tempfile.TemporaryDirectory() as d:
        depo(d)
        y = madenci(d, "2000-01-01", 10)
        ONAY(len(y) == 1 and "check IE length" in y[0]["konu"], "güvenlik yaması bulundu, ilgisiz commit elendi")
        ONAY(y[0]["yeni_kosul"] >= 1 and "ie_a_parse" in y[0]["duzeltilen"], "eklenen koşul ve düzeltilen işlev çıkarıldı")
    ONAY(duzeltilen_islevler("@@ -1,3 +1,5 @@ int foo_bar(int x)\n+ if (x)") == {"foo_bar"}, "hunk başlığından işlev adı")


def test_varyantci():
    print("\n[V2] varyantçı: düzeltilen yer elenir, alıntısız aday elenir, doğrulanan kardeş kanıta gider")
    with tempfile.TemporaryDirectory() as d:
        depo(d)
        y = madenci(d, "2000-01-01", 10)[0]
        A = lambda satir, metin: [{"dosya": "lib/nas/ie.c", "satir": satir, "metin": metin}]
        vy = SahteLLM([cagri("sonuc_bildir", {"desen": "IE uzunluğu okunmadan önce denetlenmiyor", "arama_desenleri": ["memcpy\\(dst, src \\+ 1"],
            "adaylar": [
                {"islev": "ie_a_parse", "dosya": "lib/nas/ie.c", "satir": 3, "benzerlik": "aynı", "guven": 0.9, "alintilar": A(5, "memcpy(dst, src + 1, len);")},
                {"islev": "ie_c_parse", "dosya": "lib/nas/ie.c", "satir": 20, "benzerlik": "uydurma", "guven": 0.8, "alintilar": A(20, "strcpy(a, b);")},
                {"islev": "ie_b_parse", "dosya": "lib/nas/ie.c", "satir": 10, "benzerlik": "aynı kopya, denetim yok", "guven": 0.7,
                 "alintilar": A(11, "memcpy(dst, src + 1, len);")}]})])
        kn = SahteLLM([cagri("sonuc_bildir", {"durum": "kanitlanamadi"})])
        k = AracKutusu(d, d, os.path.join(d, "cal"), profil={"okuma_dizinleri": ["lib"], "hedef_dizinler": ["lib/nas"]})
        o = Orkestrator({"varyantci": vy, "kanitci": kn}, k, os.path.join(d, "cal"))
        v = VaryantAnalizi(o)
        defter = v.calistir([y], kanit_sayisi=2, kayit=lambda m: None)
        adaylar = [a["islev"] for a in defter[0]["adaylar"]]
        elenen = dict(defter[0]["elenen"])
        ONAY(adaylar == ["ie_b_parse"], "yalnız doğrulanmış kardeş aday kaldı")
        ONAY("düzelttiği yer" in elenen.get("ie_a_parse", "") and "alıntı" in elenen.get("ie_c_parse", ""), "elenme nedenleri kayıtlı")
        gorev = [m for m in kn.gorulen[0] if m["role"] == "user"][0]["content"]
        ONAY("VARYANT" in gorev and "check IE length" in gorev and "if (len < 1)" in gorev, "kanıtçı varyant bağlamını ve kaynak farkı görüyor")
        ONAY(defter[0]["adaylar"][0]["kanit"]["sonuc"] == "kanitlanamadi", "kanıt sonucu deftere yazıldı")


def test_dos_kapisi():
    print("\n[V3] ağdan erişilebilir assert -> uzaktan DoS kapısı")
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, "lib"))
        k = AracKutusu(d, d, os.path.join(d, "cal"), profil={"giris_islevleri": [r"^ogs_nas_5gs_decode", r"^gmm_handle_"],
                                                             "hedef_dizinler": ["lib/nas"]})
        o = Orkestrator({}, k, os.path.join(d, "cal"))
        r = {"siniflandirma": {"kategori": "iddia-abort", "kaynak_konum": "../lib/nas/5gs/ies.c:210",
                               "cerceveler": ["ogs_nas_5gs_decode_dnn", "ogs_nas_5gs_decode", "LLVMFuzzerTestOneInput"]},
             "yapisal_dogrulama": {"etiket": "belirsiz"}}
        ok, ileti = o._k2_suclu(r)
        ONAY(ok and r["siniflandirma"]["kategori"] == "uzaktan-dos", "çözücü yığındaysa assert uzaktan DoS adayı")
        r2 = {"siniflandirma": {"kategori": "iddia-abort", "kaynak_konum": "../lib/core/ogs-conv.c:9",
                                "cerceveler": ["ogs_some_helper", "LLVMFuzzerTestOneInput"]}, "yapisal_dogrulama": {"etiket": "belirsiz"}}
        ok2, ileti2 = o._k2_suclu(r2)
        ONAY(not ok2 and "ağ giriş işlevi yok" in ileti2, "iç işlevi doğrudan çağıran harness'in assert'i reddedildi")


if __name__ == "__main__":
    test_madenci(); test_varyantci(); test_dos_kapisi()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (test_ajan._g, test_ajan._k))
    sys.exit(0 if test_ajan._k == 0 else 1)
