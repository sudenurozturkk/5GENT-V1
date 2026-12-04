#!/usr/bin/env python3
"""Huni (envanter -> triaj -> derin) ve tip paketleri testleri (sahte model; derleme yok)."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_ajan import SahteLLM, cagri, ONAY                    # noqa: E402
import test_ajan                                               # noqa: E402
from fivegent.ajan.araclar import AracKutusu                    # noqa: E402
from fivegent.ajan.orkestrator import Orkestrator               # noqa: E402
from fivegent.ajan.tarama import envanter, Tarama, defter_md    # noqa: E402
from fivegent.ajan import tipler                                # noqa: E402


def agac(d):
    os.makedirs(os.path.join(d, "lib", "proto")); os.makedirs(os.path.join(d, "lib", "nas"))
    open(os.path.join(d, "lib", "proto", "p.c"), "w").write(
        "int ie_parse(char *dst, const uint8_t *src, int length)\n{\n    memcpy(dst, src, length);\n    return 0;\n}\n\n"
        "static int ic_yardimci(const uint8_t *buf, size_t len)\n{\n    return buf[len];\n}\n\n"
        "void sayac_artir(int *x)\n{\n    (*x)++;\n}\n")
    open(os.path.join(d, "lib", "nas", "n.c"), "w").write("void h(void)\n{\n    ie_parse(a, b, 4);\n}\n")


def test_envanter():
    print("\n[H1] envanter (modelsiz)")
    with tempfile.TemporaryDirectory() as d:
        agac(d)
        k = AracKutusu(d, d, os.path.join(d, "cal"), profil={"okuma_dizinleri": ["lib"], "hedef_dizinler": ["lib/proto"],
                                                             "giris_dizinleri": ["lib/nas"], "tipler": ["tlv-ikili"]})
        e = envanter(k, tipler.yukle(["tlv-ikili"]))
        adlar = [a["islev"] for a in e]
        ONAY(adlar[0] == "ie_parse", "tampon+uzunluk + ayrıştırıcı adı + ağ girişi en üstte")
        ONAY("ağ giriş dizininden çağrılıyor" in e[0]["ozellikler"], "ağ giriş dizini erişimi işaretlendi")
        st = [a for a in e if a["islev"] == "ic_yardimci"]
        ONAY(st and st[0]["statik"] and "static" in " ".join(st[0]["ozellikler"]), "static işlev işaretlendi")
        ONAY("sayac_artir" not in adlar, "tampon almayan işlev envantere girmedi")


def test_triaj_ve_huni():
    print("\n[H2] triaj T-kapısı, eşik, kapsam defteri")
    with tempfile.TemporaryDirectory() as d:
        agac(d)
        k = AracKutusu(d, d, os.path.join(d, "cal"), profil={"okuma_dizinleri": ["lib"], "hedef_dizinler": ["lib/proto"],
                                                             "giris_dizinleri": ["lib/nas"]})
        e = envanter(k, [])
        tri = SahteLLM([
            cagri("sonuc_bildir", {"risk": 0.9, "gerekce": "uzunluk denetimsiz", "derin_inceleme": True,
                                   "alintilar": [{"dosya": "lib/proto/p.c", "satir": 3, "metin": "memcpy(dst, src, length);"}]}),
            cagri("sonuc_bildir", {"risk": 0.8, "gerekce": "uydurma", "derin_inceleme": True,
                                   "alintilar": [{"dosya": "lib/proto/p.c", "satir": 9, "metin": "strcpy(buf, x);"}]})])
        avci = SahteLLM([cagri("sonuc_bildir", {"hipotezler": [], "ozet": "yok"})])
        kn = SahteLLM([cagri("sonuc_bildir", {"durum": "kanitlanamadi"})])
        o = Orkestrator({"avci": avci, "kanitci": kn}, k, os.path.join(d, "cal"))
        t = Tarama(o, tri)
        ozet = t.calistir(e, triaj_sayisi=2, derin_sayisi=1, hipotez=1)
        ie, ic = t.defter["ie_parse"], t.defter["ic_yardimci"]
        ONAY(ie["triaj"]["risk"] == 0.9 and ie["triaj"]["alinti"] == "1/1", "doğrulanmış alıntılı yüksek risk korundu")
        ONAY(ic["triaj"]["risk"] == 0.4 and "T-kapısı" in ic["triaj"]["not"], "uydurma alıntılı risk yarıya indi")
        ONAY(ozet["derin"] == ["ie_parse"], "derine yalnız en riskli işlev gitti (sınır 1)")
        ONAY("bulamadık ≠ yok" in ie["asama"], "derin temiz sonuç 'bulamadık ≠ yok' olarak yazıldı")
        md = defter_md(t.defter, ozet, {"ad": "test"})
        ONAY("Aşama dağılımı" in md and "| `ie_parse`" in md, "kapsam defteri yazıldı")


def test_derin_en_az():
    print("\n[H4] triaj yanlış negatif güvencesi (derin_en_az)")
    with tempfile.TemporaryDirectory() as d:
        agac(d)
        k = AracKutusu(d, d, os.path.join(d, "cal"), profil={"okuma_dizinleri": ["lib"], "hedef_dizinler": ["lib/proto"]})
        e = envanter(k, [])
        A = [{"dosya": "lib/proto/p.c", "satir": 3, "metin": "memcpy(dst, src, length);"}]
        tri = SahteLLM([cagri("sonuc_bildir", {"risk": 0.2, "gerekce": "düşük", "derin_inceleme": False, "alintilar": A}),
                        cagri("sonuc_bildir", {"risk": 0.1, "gerekce": "düşük", "derin_inceleme": False, "alintilar": A})])
        o = Orkestrator({"avci": SahteLLM([cagri("sonuc_bildir", {"hipotezler": [], "ozet": ""})]),
                         "kanitci": SahteLLM([cagri("sonuc_bildir", {"durum": "kanitlanamadi"})])}, k, os.path.join(d, "cal"))
        oz = Tarama(o, tri).calistir(e, 2, 3, 1, derin_esik=0.4, derin_en_az=1)
        ONAY(oz["derin"] == ["ie_parse"], "eşiği geçen yokken en riskli 1 işlev yine derine indi")


def test_tip_metni():
    print("\n[H3] tip paketleri rollere özelleşiyor")
    p = tipler.yukle(["tlv-ikili", "http2-sba", "yok-boyle-tip"])
    ONAY(len(p) == 2, "var olmayan tip sessizce atlandı")
    u = tipler.rol_metni(p, "uzman_bellek")
    ONAY("ogs_fqdn_parse" in u and "Bu tipte senin bakışın için" in u, "uzman oyun kitabı + bakış eki aldı")
    ONAY("Harness:" not in u and "Harness:" in tipler.rol_metni(p, "kanitci"), "harness ipucu yalnız kanıtçı/yamacıya")
    ONAY("parse" in tipler.ad_ipuclari(p), "ad ipuçları envantere aktarılıyor")


if __name__ == "__main__":
    test_envanter(); test_triaj_ve_huni(); test_derin_en_az(); test_tip_metni()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (test_ajan._g, test_ajan._k))
    sys.exit(0 if test_ajan._k == 0 else 1)
