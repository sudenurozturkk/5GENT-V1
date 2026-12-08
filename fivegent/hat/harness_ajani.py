#!/usr/bin/env python3
"""
harness_ajani.py — 5GENT hat bileşeni [2] (Harness Üreten Ajan) iskeleti.

OSS-Fuzz-Gen deseninin EN BASİT çalışan hali. Dört alt adım:
  (A) Fonksiyon Çözümleyici (Function Analyzer): hedef C başlığından fuzz
      giriş fonksiyonunu ve imzasını çıkarır.
  (B) Harness Üretici (Fuzz Driver Generator): imzaya göre bir libFuzzer
      harness'i üretir.
  (C) Derle -> hata ayrıştır -> düzelt -> yeniden derle döngüsü (sınırlı tur).
  (D) (hat.py çağırır) binary'yi döndürür; fuzzing motoru [3] onu koşar.

DÜRÜST SINIR — bu bir ORKESTRASYON iskeletidir, üretim zekâsı değil:
  (B) adımındaki üretici ŞABLON tabanlıdır; LLM ÇAĞRISI YOKTUR. Gerçek
  sistemde `uret()` bir kod-yetenekli modele (ör. büyük bir dil modeli) gider ve statik/
  karmaşık imzalar için kısıt çıkarıp sarmalayıcı kod yazar. O yuva aşağıda
  `# >>> LLM YUVASI` ile işaretlidir. Döngü (C) gerçektir ve `tamir_kurallari`
  testlerle (`testler/test_harness_ajani.py`) doğrulanır.

Şablon üretici, `(const uint8_t*, size_t)` imzalı bir giriş fonksiyonunu
doğrudan sarar. Başka imzalar için LLM gereklidir (yuvada belirtilmiştir).
"""
import os, re, tempfile
import os as _os_y, sys as _sys_y
_sys_y.path.insert(0, _os_y.path.join(_os_y.path.dirname(_os_y.path.abspath(__file__)), "..", "guvenlik"))
import yalitim as _yalitim  # noqa: E402  (modelin ürettiği kod: temiz ortam + ağsız ad alanı)

# LLM yuvası seam'i: tanınmayan imzayı sağlayıcıya yönlendirmek için (opsiyonel).
try:
    from model_saglayici import ModelGerekli as _ModelGerekli
except ImportError:  # modül yoksa seam devre dışı; eski davranış korunur
    class _ModelGerekli(Exception):
        pass

MAKS_DERLEME_TURU = 4   # (C) döngüsü için üst sınır (OSS-Fuzz-Gen üç-atış benzeri)


# ------------------------------------------------------------------ (A)
# Tanınan imza ŞEKİLLERİ (tamamı şablonla deterministik sarılabilir; LLM yok).
# Gerçek 5G çekirdek ayrıştırıcıları çoğunlukla "dogrudan" DEĞİLDİR; bir çıktı
# yapısına yazar ya da NUL-sonlu dizge alır. OSS-Fuzz kapsamı dışı hedefleri
# (in-tree harness'i olmayan) saran ajan için bu şekiller gerekir.
SEKIL_DOGRUDAN = "dogrudan"            # fn(const uint8_t*, size_t)
SEKIL_CIKTI = "cikti_argumanli"       # fn(const uint8_t*, size_t, OUT*)
SEKIL_DIZGE = "c_dizge"               # fn(const char*)
SEKIL_BILINMIYOR = "bilinmiyor"       # -> LLM yuvası


# (C5) bayt-tamponu POINTER tipinin eşdeğer yazılışları: "const uint8_t*",
# "uint8_t const*", "const unsigned char*", "unsigned char const*", const'sız
# da (const olmayan bir fuzz girdisi de aynı şekilde sarılabilir).
_BAYT_PTR = (r"(?:const\s+)?(?:uint8_t|unsigned\s+char)\s*"
             r"(?:const\s+)?\*")
# Uzunluk parametresi tipinin eşdeğer yazılışları: "size_t" standart; bazı
# başlıklar "unsigned long"/"uint32_t"/"int" kullanır (LLM yuvası bunların
# DIŞINI karşılar; burada yalnız en yaygın iki eşdeğer eklendi).
_UZUNLUK_TIP = r"(?:size_t|unsigned\s+long|uint32_t)"


def fonksiyon_cozumle(baslik_yolu: str) -> dict:
    """Hedef başlığından fuzz-uygun giriş fonksiyonunu çıkarır.

    Döndürür: {ad, imza, sekil, fuzz_uygun, cikti_tipi}.
    `fuzz_uygun` True ise imza şablonla doğrudan sarılabilir (LLM gerekmez);
    `sekil` hangi şablonun kullanılacağını söyler. `cikti_tipi` yalnız
    'cikti_argumanli' şeklinde doludur (çıktı argümanının C tipi).

    (C5) Pointer/uzunluk tipi EŞDEĞERLERİNİ de tanır (örn. `unsigned char*`,
    `uint8_t const*`, `unsigned long` uzunluk); tam biçim dışındaki her şey
    hâlâ LLM yuvasına (SEKIL_BILINMIYOR) düşer — kapsam genişletildi, tam
    genel ayrıştırma iddiası yok."""
    src = open(baslik_yolu).read()
    # (1) int ad(const uint8_t *x, size_t y);  -> doğrudan
    m = re.search(
        r"\b(\w+)\s*\(\s*%s\s*\w+\s*,\s*%s\s+\w+\s*\)\s*;"
        % (_BAYT_PTR, _UZUNLUK_TIP), src)
    if m:
        return {"ad": m.group(1), "imza": "(const uint8_t*, size_t)",
                "sekil": SEKIL_DOGRUDAN, "fuzz_uygun": True, "cikti_tipi": None}
    # (2) int ad(const uint8_t *x, size_t y, <tip> *out);  -> çıktı argümanlı
    m = re.search(
        r"\b(\w+)\s*\(\s*%s\s*\w+\s*,\s*%s\s+\w+\s*,"
        r"\s*((?:struct\s+)?\w+)\s*\*\s*\w+\s*\)\s*;"
        % (_BAYT_PTR, _UZUNLUK_TIP), src)
    if m:
        return {"ad": m.group(1),
                "imza": "(const uint8_t*, size_t, %s*)" % m.group(2),
                "sekil": SEKIL_CIKTI, "fuzz_uygun": True,
                "cikti_tipi": m.group(2).strip()}
    # (3) int ad(const char *s);  -> NUL-sonlu dizge
    m = re.search(r"\b(\w+)\s*\(\s*const\s+char\s*\*\s*\w+\s*\)\s*;", src)
    if m:
        return {"ad": m.group(1), "imza": "(const char*)",
                "sekil": SEKIL_DIZGE, "fuzz_uygun": True, "cikti_tipi": None}
    # Aksi halde en olası girdi işleyen fonksiyon bildirimi (LLM sarmalayıcısı gerekir).
    # Önceki sürüm ilk bildirimi alıyordu ve kurucu/ilklendirici (örn. ctx_olustur)
    # seçiliyordu; şimdi bayt/uzunluk parametresi olanlar öne alınır, kurucular geriye.
    ad = _en_olasi_giris_fonksiyonu(src)
    return {"ad": ad, "imza": "bilinmiyor", "sekil": SEKIL_BILINMIYOR,
            "fuzz_uygun": False, "cikti_tipi": None}


_KURUCU = re.compile(r"(init|olustur|create|new|free|destroy|release|cleanup|reset)", re.I)


def _en_olasi_giris_fonksiyonu(src: str):
    """Başlıktaki bildirimler arasından fuzz girişi olması en olası olanı seçer.
    Puan: bayt/dizge işaretçisi +2, uzunluk parametresi +2, kurucu/yıkıcı adı -5.
    Eşitlikte ilk bildirim kazanır. Heuristiktir; yanlış seçim LLM yuvası bağlamında
    başlığın tamamı modele de gittiği için sınırlı zarar verir."""
    en, ad = None, None
    for m in re.finditer(r"\b(\w+)\s*\(([^;{}]*)\)\s*;", src):
        isim, par = m.group(1), m.group(2)
        if isim in ("if", "while", "for", "sizeof", "return", "defined"):
            continue
        puan = 0
        if re.search(r"(uint8_t|unsigned char|char|void)\s*\*", par): puan += 2
        if re.search(r"\b(size_t|len|length|size|int)\b", par): puan += 2
        if _KURUCU.search(isim): puan -= 5
        if en is None or puan > en:
            en, ad = puan, isim
    return ad


# ------------------------------------------------------------------ (B)
def _govde_dogrudan(ad):
    return "    %s(data, size);\n" % ad


def _govde_cikti(cozum):
    # Çıktı yapısı yığında sıfırlanır; ayrıştırıcı ona yazar. Yığın-taşması
    # hata sınıfı bu yolda ASan tarafından yakalanır.
    return ("    %s cikti;\n"
            "    memset(&cikti, 0, sizeof(cikti));\n"
            "    %s(data, size, &cikti);\n"
            % (cozum["cikti_tipi"], cozum["ad"]))


def _govde_dizge(ad):
    # Fuzz baytları NUL-sonlu bir yığın tamponuna kopyalanır (dizge API'si için).
    return ("    char *s = (char*)malloc(size + 1);\n"
            "    if (!s) return 0;\n"
            "    memcpy(s, data, size);\n"
            "    s[size] = '\\0';\n"
            "    %s(s);\n"
            "    free(s);\n" % ad)


def uret(cozum: dict, hedef_baslik: str, dahil_et_baslik: bool = True,
         saglayici=None) -> str:
    """libFuzzer harness kaynağı üretir (imza şekline göre şablon seçer).

    `dahil_et_baslik=False` yalnızca (C) tamir döngüsünü GÖSTERMEK için
    kullanılır: başlık include'u kasıtlı eksik bırakılır, derleyici hatası
    çıkar, `tamir_kurallari` onu ekler. Öntanımlı True'da harness ilk atışta
    derlenir.

    `saglayici`: model_saglayici.ModelSaglayici (opsiyonel). Tanınmayan/karmaşık
    imzada (üç şablon şeklinin DIŞI) bu sağlayıcının `harness_uret`'i çağrılır —
    LLM yuvasının gerçek takılabilir seam'i. None (öntanımlı) veya deterministik
    sağlayıcı ise eski davranış korunur: NotImplementedError."""
    if not cozum["fuzz_uygun"]:
        # >>> LLM YUVASI: tanınmayan/karmaşık imza için sarmalayıcıyı model
        # yazar (ör. çok-argümanlı, geri-çağrımlı, bağlam-kurulumlu imzalar).
        # Üç yaygın şekil (doğrudan/çıktı-argümanlı/dizge) şablonla karşılanır;
        # bunların DIŞI, takılı bir kod-yetenekli modele (saglayici) gider.
        if saglayici is not None:
            try:
                kaynak = saglayici.harness_uret(cozum, hedef_baslik)
            except _ModelGerekli as e:
                raise NotImplementedError(
                    "fuzz-uygun olmayan imza: saglayici karsilayamadi (%s): %s"
                    % (getattr(saglayici, "ad", "?"), e))
            if kaynak and "LLVMFuzzerTestOneInput" in kaynak:
                return kaynak
            raise NotImplementedError(
                "saglayici (%s) gecerli bir harness dondurmedi"
                % getattr(saglayici, "ad", "?"))
        raise NotImplementedError(
            "fuzz-uygun olmayan imza: LLM üreticisi gerekli (iskelette yok): "
            + str(cozum["imza"]))
    include = '#include "%s"\n' % os.path.basename(hedef_baslik) if dahil_et_baslik else ""
    if cozum["sekil"] == SEKIL_DOGRUDAN:
        govde = _govde_dogrudan(cozum["ad"])
    elif cozum["sekil"] == SEKIL_CIKTI:
        govde = _govde_cikti(cozum)
    elif cozum["sekil"] == SEKIL_DIZGE:
        govde = _govde_dizge(cozum["ad"])
    else:  # kapıyı güvende tut
        raise NotImplementedError("bilinmeyen sekil: " + str(cozum.get("sekil")))
    return (
        "#include <stdint.h>\n"
        "#include <stddef.h>\n"
        "#include <stdlib.h>\n"
        "#include <string.h>\n"
        + include +
        "\n"
        "int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) {\n"
        + govde +
        "    return 0;\n"
        "}\n")


# ------------------------------------------------------------------ (C)
def tamir_kurallari(kaynak: str, derleyici_hatasi: str, hedef_baslik: str):
    """Derleyici hatasına göre harness kaynağını onarır. Döndürür:
    (yeni_kaynak, uygulanan_kural) ya da (kaynak, None) (kural yoksa).
    OSS-Fuzz-Gen'in 'derleme hatası minimizasyonu' adımının dar bir örneği."""
    hb = os.path.basename(hedef_baslik)
    inc = '#include "%s"' % hb
    # Eksik bildirim / tip: hedef başlığını ekle.
    if (("implicit declaration of function" in derleyici_hatasi
            or "unknown type name" in derleyici_hatasi
            or ("undeclared" in derleyici_hatasi))
            and inc not in kaynak):
        yeni = re.sub(r"(#include <stddef.h>\n)", r"\1" + inc + "\n", kaynak, count=1)
        if yeni == kaynak:
            yeni = inc + "\n" + kaynak
        return yeni, "hedef-baslik-eklendi"
    # Başlık bulunamadı: include yolu eksik (çağıran -I ile çözer; kuralı imler).
    if "file not found" in derleyici_hatasi and hb in derleyici_hatasi:
        return kaynak, "include-yolu-gerekli (-I <hedef dizini>)"
    return kaynak, None


def _derle(kaynak_yolu, hedef_c, hedef_dizin, cikti, tanimlar=()):
    """clang -fsanitize=address,fuzzer ile derler. (rc, stderr) döndürür.
    tanimlar: ek önişlemci tanımları (ör. ("FIVEGENT_YAMALI",)), yamalı sürümü aynı harness'le derlemek için."""
    cmd = ["clang", "-g", "-O1", "-fsanitize=address,fuzzer"] + ["-D" + t for t in tanimlar] + [
           "-I", hedef_dizin, kaynak_yolu, hedef_c, "-o", cikti]
    p = _yalitim.kismi_run(cmd, capture_output=True, text=True)
    return p.returncode, p.stderr


def harness_uret_ve_derle(hedef_c, hedef_baslik, calisma_dizin,
                          ilk_atis_eksik=False, log=None, saglayici=None):
    """(A)->(B)->(C) tam akışı. Döndürür:
    {ok, binary, turlar, uygulanan_kurallar, cozum, son_hata}."""
    def _log(m):
        if log is not None:
            log.append(m)
    cozum = fonksiyon_cozumle(hedef_baslik)                         # (A)
    _log("[2A] cozumleyici: ad=%s imza=%s fuzz_uygun=%s"
         % (cozum["ad"], cozum["imza"], cozum["fuzz_uygun"]))
    hedef_dizin = os.path.dirname(os.path.abspath(hedef_baslik))
    kaynak = uret(cozum, hedef_baslik, dahil_et_baslik=not ilk_atis_eksik,
                  saglayici=saglayici)                               # (B)
    harness_yolu = os.path.join(calisma_dizin, "harness.c")
    cikti = os.path.join(calisma_dizin, "fuzz_binary")
    uygulanan = []
    son_hata = ""
    for tur in range(1, MAKS_DERLEME_TURU + 1):                     # (C)
        open(harness_yolu, "w").write(kaynak)
        rc, err = _derle(harness_yolu, hedef_c, hedef_dizin, cikti)
        if rc == 0:
            _log("[2C] derleme tur %d: BASARILI" % tur)
            return {"ok": True, "binary": cikti, "turlar": tur,
                    "uygulanan_kurallar": uygulanan, "cozum": cozum, "son_hata": ""}
        son_hata = err.strip().splitlines()[-1] if err.strip() else "bilinmeyen hata"
        _log("[2C] derleme tur %d: HATA -> %s" % (tur, son_hata))
        yeni, kural = tamir_kurallari(kaynak, err, hedef_baslik)
        if kural is None or yeni == kaynak:
            _log("[2C] uygulanabilir tamir kurali yok; durduruldu.")
            break
        uygulanan.append(kural)
        _log("[2C] tamir uygulandi: %s" % kural)
        kaynak = yeni
    return {"ok": False, "binary": None, "turlar": tur,
            "uygulanan_kurallar": uygulanan, "cozum": cozum, "son_hata": son_hata}


if __name__ == "__main__":
    import sys, json
    if len(sys.argv) < 3:
        print("kullanim: harness_ajani.py <hedef.c> <hedef.h>")
        sys.exit(1)
    with tempfile.TemporaryDirectory() as d:
        log = []
        r = harness_uret_ve_derle(sys.argv[1], sys.argv[2], d, log=log)
        print("\n".join(log))
        r.pop("binary", None)
        print(json.dumps(r, ensure_ascii=False, indent=2))
