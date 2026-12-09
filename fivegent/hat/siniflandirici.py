#!/usr/bin/env python3
"""
siniflandirici.py — 5GENT hat bileşeni [4] (Çökme Sınıflandırıcı).

Bir AddressSanitizer çökme çıktısını yapılandırılmış bir bulguya çevirir:
hata sınıfı, erişim türü (READ/WRITE) + boyut, suçlu çerçeve (fonksiyon +
kaynak konumu), tahsis/serbest bırakma çerçeveleri (UAF için) ve dedup için
stack-hash. `classify.py` referans prototipinin kitaplık biçimidir; hat
tarafından import edilir ve ayrıca CLI olarak çalışır.

Tasarım notları:
- Suçlu çerçeve: sanitizer interceptor çerçeveleri (__asan_*, __sanitizer_*,
  memcpy...) elenir; ilk UYGULAMA çerçevesi suçlu sayılır (ClusterFuzz/Igor
  deseni). Bu, "gürültülü üst çerçeve" yanılgısını azaltır.
- "sömürülebilirlik_sezgisi" yalnızca KABA bir triaj sinyalidir, CVSS/şiddet
  DEĞİLDİR. Gerçek şiddet, bileşen [5] doğrulamasından ve bir güvenlik
  mühendisinin teyidinden sonra, bağlamla verilir. Burada otomatik skorlama
  iddiası yoktur.
"""
import sys, re, hashlib, json

# ASan interceptor / çalışma-zamanı / fuzzer altyapı çerçeveleri: suçlu olamaz.
# (abort/raise/libc/fuzzer:: çerçeveleri bir abort veya deadly-signal izinde
#  gürültüdür; ilk UYGULAMA çerçevesini bulmak için elenir.)
_INTERCEPTOR = re.compile(
    r"^(__asan|__hwasan|__tsan|__msan|__ubsan|__sanitizer|__interceptor|__lsan|"
    r"fuzzer::|abort\b|raise\b|__libc_|__GI_|"
    # 25 Kasım: proje/assert sarmalayıcıları da suçlu olamaz (ör. Open5GS
    # ogs_abort, glibc __assert_fail, pthread_kill) — gerçek yer bir üst çerçeve.
    r"ogs_abort\b|__assert_fail|__assert_perror_fail|pthread_kill|__pthread_kill|"
    r"operator new|operator delete|malloc|free|calloc|realloc|memcpy|memmove|memset|strcpy|strncpy|strcat)"
)
# Tek satıra sabitli: konumsuz bir gürültü çerçevesi (abort, fuzzer::...) bir
# sonraki çerçevenin konumunu YUTMASIN. Konum isteğe bağlı; satır sonunda biter.
_FRAME = re.compile(r"#\d+\s+0x[0-9a-f]+\s+in\s+(\S+)(?:[ \t]+([^\n]+))?$", re.M)

# ASan bellek-güvenliği hata sınıfları (kategori: bellek-guvenligi).
_BELLEK_SINIFLARI = (
    "buffer-overflow", "use-after-free", "use-after-return", "use-after-scope",
    "use-after-poison", "double-free", "bad-free", "alloc-dealloc-mismatch",
    "negative-size-param", "container-overflow",
)


def _kategori_ve_sinif(asan_sinif, text):
    """Çökme çıktısını kaba bir KATEGORİye yerleştirir ve (ASan SUMMARY yoksa)
    bir hata_sinifi önerir. Amaç: bellek-güvenliği çökmelerini, güvenlik
    triaj'ında çoğunlukla YANLIŞ-ALARM olan sınıflardan (iddia/abort, OOM,
    zaman aşımı) ayırmak — 5GENT'ın yanlış-alarm ayıklama tezinin yapısal
    ilk katmanı. Kesin hüküm değil; [5] doğrulayıcı ve mühendis teyidi gelir.

    Döndürür: (kategori | None, onerilen_sinif | None).
    """
    low = text.lower()
    # 1) ASan bellek-güvenliği sınıfı (SUMMARY'den gelmişse) — en güçlü sinyal.
    if asan_sinif and any(k in asan_sinif for k in _BELLEK_SINIFLARI):
        return "bellek-guvenligi", None
    if (asan_sinif == "SEGV" or "segv on unknown address" in low
            or "addresssanitizer: segv" in low):
        return "bellek-guvenligi", (asan_sinif or "SEGV")
    # 2) Bellek sızıntısı (LeakSanitizer) — güvenlik açığı değil; kaynak derdi.
    if "leaksanitizer: detected memory leaks" in low or "error: leaksanitizer" in low:
        return "bellek-sizintisi", "memory-leak"
    # 3) Tanımsız davranış (UBSan) — bağlama göre; otomatik gerçek-açık sayılmaz.
    if "undefinedbehaviorsanitizer" in low or "runtime error:" in low:
        return "tanimsiz-davranis", (asan_sinif or "undefined-behavior")
    # 4) Bellek tükenmesi (OOM) — çoğunlukla harness/kaynak sınırı.
    if ("libfuzzer: out-of-memory" in low or "rss_limit_mb" in low
            or "allocation-size-too-big" in low):
        return "kaynak-oom", "out-of-memory"
    # 5) Zaman aşımı — çoğunlukla harness/kaynak sınırı.
    if "libfuzzer: timeout" in low or "timeout after" in low:
        return "kaynak-timeout", "timeout"
    # 5b) Harness kurulum hatası: Open5GS protokol kütüphanesinin günlük alanı kurulmamış (ogs_log_install_domain
    #     yapılmadan lib/pfcp, lib/gtp... işlevi çağrıldı). Hedefte hata değildir; assert'e benzediği için ayrı tutulur.
    if "no logdomain[id:" in low:
        return "harness-kurulum", "log-alani-kurulmamis"
    # 6) İddia/abort (ogs_assert vb.) — bellek bozulması DEĞİL; en fazla DoS.
    if ("ogs_assert" in low or "assertion" in low
            or re.search(r"\babort\b", low) or "sigabrt" in low):
        return "iddia-abort", "iddia-abort"
    # 7) Genel deadly signal (abort/assert yoksa muhtemelen SEGV benzeri erişim).
    if "libfuzzer: deadly signal" in low or "deadly signal" in low:
        return "bellek-guvenligi", "deadly-signal-SEGV"
    # 8) ASan sınıfı var ama yukarıda eşleşmedi (nadir sınıf) -> bellek varsay.
    if asan_sinif:
        return "bellek-guvenligi", None
    return None, None


def _is_kaynak_konum(loc: str) -> bool:
    """loc gerçek bir kaynak konumu mu (dosya:satir), yoksa (bin+0x..) mı?"""
    if not loc:
        return False
    src = loc.split()[0]
    return ("/" in src) and ("BuildId" not in loc) and src.startswith("/")


# UBSan ileti türleri (27 Kasım: UBSan desteği). Dizi indeksi sınır dışı ve NULL işaretçi gerçek bellek
# hatasıdır (ASan yapı içi sabit dizi taşmasını göremeyebilir) -> bellek-guvenligi; diğerleri tanimsiz-davranis.
_UB_SINIFLARI = (
    (r"shift exponent|left shift of|shift of negative", "ub-shift"),
    (r"signed integer overflow", "ub-signed-integer-overflow"),
    (r"division by zero", "ub-divide-by-zero"),
    (r"out of bounds for type|index -?\d+ out of bounds", "ub-index-out-of-bounds"),
    # İşaretçi aritmetiği önce: "applying zero offset to null pointer" (NULL+0) bellek erişimi DEĞİLDİR; "null pointer"
    # kalıbına düşüp bellek-guvenligi sayılıyordu (9 Aralık, AMF labı asn1c aper_opentype.c:43).
    (r"pointer index expression|applying (non-)?zero offset|applying (non-zero )?offset|pointer overflow", "ub-pointer-overflow"),
    (r"null pointer", "ub-null-pointer"),
    (r"is not a valid value for type", "ub-invalid-value"),
    (r"implicit conversion", "ub-implicit-conversion"),
    (r"unreachable", "ub-unreachable"),
    (r"variable length array", "ub-vla-bound"),
)
_UB_BELLEK = ("ub-index-out-of-bounds", "ub-null-pointer")


def _cerceveler(text: str):
    """Tüm (fonksiyon, kaynak_konum|None) çerçevelerini sırayla döndürür."""
    out = []
    for fn, loc in _FRAME.findall(text):
        src = loc.split()[0] if loc else ""
        out.append((fn, src if _is_kaynak_konum(loc) else None))
    return out


def _uygulama_cerceveleri(cerceveler):
    """Interceptor çerçevelerini ele; uygulama çerçevelerini bırak."""
    return [(fn, loc) for fn, loc in cerceveler if not _INTERCEPTOR.search(fn)]


def _somurulebilirlik_sezgisi(sinif, erisim):
    """Kaba triaj sinyali (şiddet DEĞİL). Literatür §2.3'teki katmanlama."""
    s = (sinif or "")
    if "heap-buffer-overflow" in s and erisim == "WRITE":
        return "yuksek-triaj (heap OOB write)"
    if "stack-buffer-overflow" in s and erisim == "WRITE":
        return "orta+-triaj (stack OOB write, yigin duzenine bagli)"
    if "use-after-free" in s:
        return "orta-triaj (UAF; READ ise bilgi sizintisi, WRITE ise daha agir)"
    if "global-buffer-overflow" in s:
        return "orta-triaj (global OOB)"
    if s:
        return "triaj-gerekli"
    return None


def siniflandir(text: str) -> dict:
    out = {
        "arac": "AddressSanitizer",
        "hata_sinifi": None,
        "kategori": None,           # bellek-guvenligi | iddia-abort | kaynak-oom
                                    # | kaynak-timeout | tanimsiz-davranis | bellek-sizintisi
        "erisim": None,
        "eri_boyut_bayt": None,
        "suclu_cerceve": None,
        "kaynak_konum": None,
        "tahsis_cerceve": None,     # UAF/heap: "allocated by"
        "serbest_cerceve": None,    # UAF: "freed by"
        "stack_hash": None,
        "somurulebilirlik_sezgisi": None,
        "ham_ilk_satir": None,
        "cokme_var": False,
    }

    m = re.search(r"SUMMARY:\s*AddressSanitizer:\s*([\w-]+)", text)
    # LeakSanitizer özeti "SUMMARY: AddressSanitizer: 103 byte(s) leaked ..." biçiminde: ilk sözcük
    # bir SAYI; sınıf sanılıp "103" olarak kaydediliyordu (26 Kasım düzeltmesi). Sayıysa sınıfı
    # _kategori_ve_sinif'in "memory-leak" önerisine bırak.
    if m and not m.group(1).isdigit():
        out["hata_sinifi"] = m.group(1)

    # Kategori + (ASan SUMMARY yoksa) non-ASan çökme türü tespiti.
    kategori, onerilen = _kategori_ve_sinif(out["hata_sinifi"], text)
    out["kategori"] = kategori
    if out["hata_sinifi"] is None and onerilen:
        out["hata_sinifi"] = onerilen

    a = re.search(r"\b(READ|WRITE)\s+of\s+size\s+(\d+)", text)
    if a:
        out["erisim"] = a.group(1)
        out["eri_boyut_bayt"] = int(a.group(2))

    h = re.search(r"ERROR:\s*AddressSanitizer:.*", text)
    if h:
        out["ham_ilk_satir"] = h.group(0).strip()

    tum = _cerceveler(text)
    app = _uygulama_cerceveleri(tum)

    # Suçlu = kaynak konumu olan ilk uygulama çerçevesi; yoksa ilk uygulama çerçevesi.
    culprit = next((f for f in app if f[1]), app[0] if app else None)
    if culprit:
        out["suclu_cerceve"] = culprit[0]
        out["kaynak_konum"] = culprit[1]

    # 25 Kasım: iddia/abort'ta yığın çerçevesi çoğu zaman satır numarasız gelir
    # (inline/optimize). Projenin kendi assert satırı en kesin konumdur:
    #   Open5GS: "FATAL: <fn>: Assertion `<kosul>' failed. (<dosya:satir>)"
    #   glibc:   "<prog>: <dosya>:<satir>: <fn>: Assertion `<kosul>' failed."
    if out["kategori"] == "iddia-abort":
        temiz = re.sub(r"\x1b\[[0-9;]*m", "", text)
        a1 = re.search(r"FATAL:\s*([A-Za-z_]\w*):\s*Assertion `(.*?)' failed\.\s*\(([^)]+)\)", temiz)
        a2 = re.search(r":\s*([^\s:]+:\d+):\s*([A-Za-z_]\w*):\s*Assertion `(.*?)' failed\.", temiz)
        if a1:
            out["suclu_cerceve"], out["iddia_kosulu"], out["kaynak_konum"] = a1.group(1), a1.group(2), a1.group(3)
        elif a2:
            out["kaynak_konum"], out["suclu_cerceve"], out["iddia_kosulu"] = a2.group(1), a2.group(2), a2.group(3)

    # UBSan: "<dosya>:<satır>:<sütun>: runtime error: <ileti>". ASan bellek hatası varsa öncelik ASan'dadır.
    temiz_ub = re.sub(r"\x1b\[[0-9;]*m", "", text)
    ub = re.search(r"^(\S+?\.(?:c|cc|cpp|h)):(\d+):(\d+): runtime error: (.+)$", temiz_ub, re.M)
    if ub and not (m and out["kategori"] == "bellek-guvenligi"):
        ileti = ub.group(4).strip()
        sinif = next((s_ for d, s_ in _UB_SINIFLARI if re.search(d, ileti)), "ub-diger")
        out["arac"] = "UndefinedBehaviorSanitizer"
        out["hata_sinifi"] = sinif
        out["ub_iletisi"] = ileti[:240]
        out["kategori"] = "bellek-guvenligi" if sinif in _UB_BELLEK else "tanimsiz-davranis"
        out["kaynak_konum"] = "%s:%s:%s" % (ub.group(1), ub.group(2), ub.group(3))
        if not out["suclu_cerceve"] and app:
            out["suclu_cerceve"] = app[0][0]
        out["ham_ilk_satir"] = ub.group(0)[:240]

    # UAF/heap: "allocated by" ve "freed by" bloklarının ilk uygulama çerçevesi.
    for etiket, anahtar in (("tahsis_cerceve", "allocated by"),
                            ("serbest_cerceve", "freed by")):
        mb = re.search(re.escape(anahtar) + r".*?(#\d+.*?)(?=\n\n|\Z)", text, re.S)
        if mb:
            blok_app = _uygulama_cerceveleri(_cerceveler(mb.group(1)))
            blok = next((f for f in blok_app if f[1]), blok_app[0] if blok_app else None)
            if blok:
                out[etiket] = {"fonksiyon": blok[0], "konum": blok[1]}

    # Tüm uygulama çerçeveleri (erişilebilirlik kapısı için: ağ giriş işlevi yığında mı?)
    out["cerceveler"] = [fn for fn, _ in app][:30]

    # stack-hash: ilk 3 uygulama çerçevesinin fonksiyon adlarından (konum gürültüsü hariç).
    if app:
        top = "|".join(fn for fn, _ in app[:3])
        out["stack_hash"] = hashlib.sha1(top.encode(), usedforsecurity=False).hexdigest()[:12]

    out["somurulebilirlik_sezgisi"] = _somurulebilirlik_sezgisi(
        out["hata_sinifi"], out["erisim"])
    out["cokme_var"] = out["hata_sinifi"] is not None
    return out


def _main():
    text = open(sys.argv[1]).read() if len(sys.argv) > 1 else sys.stdin.read()
    bulgu = siniflandir(text)
    print(json.dumps(bulgu, ensure_ascii=False, indent=2))
    if bulgu["cokme_var"]:
        print("\n[4 sinifladi] {sinif} [{kat}] ({erisim}, {boyut} bayt) @ {konum}  "
              "dedup={h}  triaj={t}".format(
                  sinif=bulgu["hata_sinifi"], kat=bulgu["kategori"],
                  erisim=bulgu["erisim"], boyut=bulgu["eri_boyut_bayt"],
                  konum=bulgu["kaynak_konum"], h=bulgu["stack_hash"],
                  t=bulgu["somurulebilirlik_sezgisi"]))
        sys.exit(0)
    print("[4 sinifladi] ASan cokme imzasi bulunamadi (temiz cikti).")
    sys.exit(2)


if __name__ == "__main__":
    _main()
