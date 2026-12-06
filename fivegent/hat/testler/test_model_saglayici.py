#!/usr/bin/env python3
"""
test_model_saglayici.py — 5GENT LLM-yuvası sağlayıcı soyutlamasının birim testleri.

Koşum: python3 fivegent/hat/testler/test_model_saglayici.py
Tamamı SAF PYTHON'dur — clang/ASan/AĞ GEREKTİRMEZ. Harici HTTP sağlayıcı yalnız
yapılandırıldığında ağa çıkar; bu testler onu YAPILANDIRMAZ, dolayısıyla hiçbir
ağ çağrısı yapılmaz (yalnız yapılandırma + hata-yolu + biçim ayıklama test edilir).

Kapsam:
  (A) saglayici_sec: öntanımlı deterministik; http env ama UC yok -> deterministik;
      http env + UC -> harici-http (yapılandırılmış).
  (B) DeterministikSaglayici: harness_uret -> ModelGerekli; dogrulama_notu -> None.
  (C) [2] seam: tanınmayan imza + saglayici=None -> NotImplementedError (eski davranış);
      + deterministik -> NotImplementedError; + SahteSaglayici -> geçerli harness.
      Bilinen imza saglayici'yi yok sayar (şablon yolu değişmez).
  (D) [5] seam: saglayici yoksa model_notu yok (eski davranış); SahteSaglayici ile var.
  (E) _yanittan_kod_cikar: OpenAI/Anthropic yanıt şekilleri + ```c çit soyma (ağsız).
  (F) HariciHttpSaglayici yapılandırılmamışken harness_uret -> ModelGerekli (ağ denenmez).
"""
import os, sys, tempfile

BURASI = os.path.dirname(os.path.abspath(__file__))
HAT = os.path.dirname(BURASI)
sys.path.insert(0, HAT)
import model_saglayici as ms
import harness_ajani as ha
import dogrulayici as dg

_gecen = 0
_kalan = 0


def ONAY(kosul, ad):
    global _gecen, _kalan
    if kosul:
        _gecen += 1
        print("  [GECTI] " + ad)
    else:
        _kalan += 1
        print("  [KALDI] " + ad)


def _bilinmeyen_baslik():
    """Üç tanınan şeklin DIŞI bir imza üreten geçici başlık yolu döndürür."""
    d = tempfile.mkdtemp()
    p = os.path.join(d, "karmasik.h")
    open(p, "w").write(
        "#ifndef KARMASIK_H\n#define KARMASIK_H\n"
        "int parse_ctx(struct baglam *ctx, const unsigned char *d, "
        "unsigned long n, int flags);\n#endif\n")
    return p


def test_saglayici_sec():
    print("(A) saglayici_sec")
    ONAY(ms.saglayici_sec({}).ad == "deterministik", "bos env -> deterministik")
    ONAY(ms.saglayici_sec({"FIVEGENT_MODEL": "http"}).ad == "deterministik",
         "http ama UC yok -> deterministik (yedek)")
    s = ms.saglayici_sec({"FIVEGENT_MODEL": "http", "FIVEGENT_MODEL_UC": "https://x/v1"})
    ONAY(s.ad == "harici-http" and s.yapilandirilmis_mi(),
         "http + UC -> harici-http (yapilandirilmis)")


def test_deterministik():
    print("(B) DeterministikSaglayici")
    s = ms.DeterministikSaglayici()
    try:
        s.harness_uret({"imza": "bilinmiyor", "ad": "x"}, "x.h")
        ONAY(False, "harness_uret -> ModelGerekli")
    except ms.ModelGerekli:
        ONAY(True, "harness_uret -> ModelGerekli")
    ONAY(s.dogrulama_notu({"hata_sinifi": "x"}) is None, "dogrulama_notu -> None")


def test_harness_seam():
    print("(C) [2] harness seam")
    hb = _bilinmeyen_baslik()
    cozum = ha.fonksiyon_cozumle(hb)
    ONAY(not cozum["fuzz_uygun"] and cozum["sekil"] == ha.SEKIL_BILINMIYOR,
         "karmasik imza -> bilinmiyor (sablon disi)")
    # saglayici=None -> eski davranış
    try:
        ha.uret(cozum, hb)
        ONAY(False, "saglayici yok -> NotImplementedError")
    except NotImplementedError:
        ONAY(True, "saglayici yok -> NotImplementedError (eski davranis)")
    # deterministik -> yine NotImplementedError
    try:
        ha.uret(cozum, hb, saglayici=ms.DeterministikSaglayici())
        ONAY(False, "deterministik -> NotImplementedError")
    except NotImplementedError:
        ONAY(True, "deterministik saglayici -> NotImplementedError")
    # sahte sağlayıcı -> geçerli harness (ağsız seam kanıtı)
    kaynak = ha.uret(cozum, hb, saglayici=ms.SahteSaglayici())
    ONAY("LLVMFuzzerTestOneInput" in kaynak and "parse_ctx" in kaynak,
         "SahteSaglayici -> gecerli harness (seam calisir)")
    # bilinen imza saglayici'yi yok sayar (şablon yolu)
    d = tempfile.mkdtemp()
    bh = os.path.join(d, "dogrudan.h")
    open(bh, "w").write("int ayikla(const uint8_t *d, size_t n);\n")
    bc = ha.fonksiyon_cozumle(bh)
    k2 = ha.uret(bc, bh, saglayici=ms.SahteSaglayici())
    ONAY("ayikla(data, size)" in k2 and "SAHTE" not in k2,
         "bilinen imza -> sablon yolu (saglayici yok sayilir)")


def test_dogrula_seam():
    print("(D) [5] dogrula seam")
    bulgu = {"cokme_var": True, "kategori": "bellek-guvenligi",
             "hata_sinifi": "heap-buffer-overflow", "erisim": "WRITE",
             "kaynak_konum": "sbi_parca_hedef.c:71", "suclu_cerceve": "parse_tlv"}
    r0 = dg.dogrula(bulgu, hedef_isaretleri=["sbi_parca_hedef"], minimize_edildi=True)
    ONAY("model_notu" not in r0 and r0["etiket"] == "gercek-acik-adayi",
         "saglayici yok -> model_notu yok (eski davranis)")
    r1 = dg.dogrula(bulgu, hedef_isaretleri=["sbi_parca_hedef"],
                    minimize_edildi=True, saglayici=ms.SahteSaglayici())
    ONAY(r1.get("model_notu", {}).get("kaynak") == "sahte-model",
         "SahteSaglayici -> model_notu eklendi")
    # çökme-yok yolunda da not eklenir
    r2 = dg.dogrula({"cokme_var": False}, saglayici=ms.SahteSaglayici())
    ONAY(r2["etiket"] == "cokme-yok" and "model_notu" in r2,
         "cokme-yok + saglayici -> not eklenir, etiket korunur")
    # deterministik -> not yok
    r3 = dg.dogrula(bulgu, hedef_isaretleri=["sbi_parca_hedef"],
                    saglayici=ms.DeterministikSaglayici())
    ONAY("model_notu" not in r3, "deterministik -> model_notu yok")


def test_kod_cikar():
    print("(E) _yanittan_kod_cikar (agsiz)")
    acik = ms._yanittan_kod_cikar(
        {"choices": [{"message": {"content": "int LLVMFuzzerTestOneInput(){return 0;}"}}]})
    ONAY("LLVMFuzzerTestOneInput" in acik, "OpenAI-sekli choices ayiklandi")
    antro = ms._yanittan_kod_cikar(
        {"content": [{"type": "text", "text": "```c\nint LLVMFuzzerTestOneInput(){}\n```"}]})
    ONAY(antro.startswith("int LLVMFuzzerTestOneInput") and "```" not in antro,
         "Anthropic-sekli content + ```c cit soyuldu")
    ONAY(ms._yanittan_kod_cikar({"beklenmeyen": 1}) == "", "taninmayan sekil -> bos")


def test_http_yapilandirilmamis():
    print("(F) HariciHttpSaglayici yapilandirilmamis")
    s = ms.HariciHttpSaglayici({})  # UC yok
    ONAY(not s.yapilandirilmis_mi(), "UC yok -> yapilandirilmamis")
    try:
        s.harness_uret({"ad": "x", "imza": "?"}, "x.h")
        ONAY(False, "yapilandirilmamis -> ModelGerekli")
    except ms.ModelGerekli:
        ONAY(True, "yapilandirilmamis -> ModelGerekli (ag denenmez)")


def main():
    test_saglayici_sec()
    test_deterministik()
    test_harness_seam()
    test_dogrula_seam()
    test_kod_cikar()
    test_http_yapilandirilmamis()
    print("\n==== SONUC: %d gecti, %d kaldi ====" % (_gecen, _kalan))
    sys.exit(0 if _kalan == 0 else 1)


if __name__ == "__main__":
    main()
