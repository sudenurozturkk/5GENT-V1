#!/usr/bin/env python3
"""
dogrulayici.py — 5GENT hat bileşeni [5] (Doğrulama / Yanlış-Alarm Ayıklama) iskeleti.

Literatürün 1 numaralı derdi (QuartetFuzz: bakımcı güveni; OSS-Fuzz-Gen Crash
Validation): otomatik araçlar "sanitizer izi meşru görünen ama kök nedeni
HARNESS hatası olan" yanlış pozitif seli üretir. Bu bileşen, sınıflandırılmış
bir bulguyu alıp SEZGİSEL olarak "gerçek açık adayı" mı yoksa "olası harness
hatası / yanlış alarm" mı diye etiketler.

DÜRÜST SINIR: Bu SEZGİSEL bir filtredir, kesin hüküm DEĞİLDİR. Nihai karar bir
güvenlik mühendisine aittir (sorumlu ifşadan önce). Gerçek sistemde buradaki
bağlam analizini bir LLM derinleştirir (hedef fonksiyonun erişilebilirliği,
kısıtların ihlali vb. — `# >>> LLM YUVASI`). İskelet, yapısal sinyallerle
çalışır: suçlu çerçeve hedef çeviri biriminde mi, yoksa harness/stub içinde mi?
"""

def dogrula(bulgu: dict, hedef_isaretleri=None, harness_isaretleri=None,
            minimize_edildi=False, saglayici=None, kapsam_metni=None) -> dict:
    """bulgu: siniflandirici.siniflandir() çıktısı.
    hedef_isaretleri: hedef kaynağı tanıyan yol/ad parçaları (ör. ['sbi_parca_hedef']).
    harness_isaretleri: harness dosyasını tanıyan parçalar (ör. ['harness.c',
                        'LLVMFuzzerTestOneInput']).
    saglayici: model_saglayici.ModelSaglayici (opsiyonel). Verildiyse yapısal
    karara `model_notu` eklenir (LLM yuvasının takılabilir seam'i). None/deterministik
    sağlayıcıda sonuç değişmez.
    kapsam_metni: (B2, QuartetFuzz "Adversarial Probing") opsiyonel bir kapsam/
    iz metni (örn. sembolize edilmiş coverage raporu veya hedef fonksiyonun
    girişine konan bir prob işareti). Yalnız ÇÖKME OLMADIĞINDA kullanılır:
    hedef_isaretleri verildiyse ve bu metinde GÖRÜNMÜYORSA, "temiz koşum"un
    harness'in hedefe hiç ULAŞAMAMIŞ (reach-miss) olabileceği ayrı etiketlenir.
    DÜRÜST SINIR: bu basit bir alt-dizge arama sezgiselidir, gerçek kod kapsamı
    (coverage) ÖLÇÜMÜ DEĞİLDİR; çağıran yer gerçek bir iz/kapsam metni vermezse
    (kapsam_metni=None, varsayılan) davranış ÖNCEKİYLE AYNI kalır — bu projede
    hat.py henüz böyle bir metin SAĞLAMIYOR (açık iş; yanlış/anlamsız sinyal
    vermemek için şimdilik bağlanmadı, bkz. docs/KOD-INCELEME-2026-11-20.md B2).
    Döndürür: {etiket, guven, gerekceler[, model_notu]}."""
    hedef_isaretleri = hedef_isaretleri or []
    harness_isaretleri = harness_isaretleri or ["harness.c", "LLVMFuzzerTestOneInput"]
    gerekceler = []

    def _son(d):
        # Sağlayıcı notunu bulgunun kendisiyle ekle (sonuç sözlüğüyle değil).
        if saglayici is not None:
            try:
                notu = saglayici.dogrulama_notu(bulgu)
            except Exception:
                notu = None
            if notu:
                d["model_notu"] = notu
        return d

    if not bulgu.get("cokme_var"):
        # (B2) reach probe: yalnız gerçek bir iz/kapsam metni VE hedef
        # işaretleri verildiyse anlamlı; aksi halde eski davranış (geriye-uyumlu).
        if kapsam_metni is not None and hedef_isaretleri:
            eristi = any(s in kapsam_metni for s in hedef_isaretleri)
            if not eristi:
                return _son({
                    "etiket": "cokme-yok (erisim DOGRULANAMADI - reach-miss adayi)",
                    "guven": "orta",
                    "gerekceler": [
                        "ASan imzasi yok",
                        "hedef_isaretleri verilen kapsam/iz metninde bulunmadi",
                        "QuartetFuzz Adversarial Probing: harness hedefe hic "
                        "ulasmamis olabilir; kapsam olcumu/prob ile dogrulanmali"]})
            return _son({"etiket": "cokme-yok (hedefe erisildi)", "guven": "yuksek",
                         "gerekceler": ["ASan imzasi yok",
                                       "hedef_isaretleri verilen kapsam/iz metninde bulundu"]})
        return _son({"etiket": "cokme-yok", "guven": "yuksek",
                     "gerekceler": ["ASan imzasi yok"]})

    # Kategori kapısı: bellek-güvenliği DIŞI çökme sınıfları, güvenlik triaj'ında
    # çoğunlukla yanlış-alarmdır (iddia/abort, OOM, zaman aşımı). Yapısal puanlama
    # yapmadan önce bunları ayıkla — 5GENT'ın yanlış-alarm ayıklama tezinin
    # somut uygulaması (gece-2 ogs_assert/abort gözlemi).
    kategori = bulgu.get("kategori")
    _DIS_KATEGORI = {
        "iddia-abort": "iddia/abort (ogs_assert vb.) -> bellek bozulmasi DEGIL; "
                       "en fazla DoS adayi, ayri degerlendir",
        "kaynak-oom": "bellek tukenmesi (OOM) -> cogunlukla harness/kaynak siniri, "
                      "bellek-guvenligi bulgusu degil",
        "bellek-sizintisi": "bellek sizintisi (LeakSanitizer) -> guvenlik acigi degil, kaynak "
                            "derdi; cogunlukla harness'in dondurulen bellegi serbest birakmamasi "
                            "(ornek: ogs_amf_id_to_string talloc bellegi doner)",
        "kaynak-timeout": "zaman asimi -> cogunlukla harness/kaynak siniri, "
                          "bellek-guvenligi bulgusu degil",
    }
    if kategori in _DIS_KATEGORI:
        return _son({"etiket": "olasi-yanlis-alarm (bellek-guvenligi disi: %s)" % kategori,
                     "guven": "orta",
                     "gerekceler": [_DIS_KATEGORI[kategori],
                                    "nihai hukum muhendise ait"]})

    konum = (bulgu.get("kaynak_konum") or "") + " " + (bulgu.get("suclu_cerceve") or "")

    harness_icinde = any(s in konum for s in harness_isaretleri)
    hedef_icinde = any(s in konum for s in hedef_isaretleri) if hedef_isaretleri else None

    puan = 0  # + gerçek yönünde, - yanlış-alarm yönünde

    # QuartetFuzz 4-yollu triaj (§8.4): çökme hedef/harness/kütüphane ayrımı.
    kutuphane = (hedef_icinde is False) and (not harness_icinde)

    if harness_icinde:
        puan -= 2
        gerekceler.append("suclu cerceve HARNESS icinde -> olasi harness hatasi")
    if hedef_icinde is True:
        puan += 2
        gerekceler.append("suclu cerceve HEDEF ceviri biriminde -> gercek aday lehine")
    elif kutuphane:
        gerekceler.append("suclu cerceve ne hedefte ne harness'te -> bagimli "
                          "kutuphana hatasi adayi (upstream bildirilmeli)")

    if bulgu.get("erisim") == "WRITE":
        puan += 1
        gerekceler.append("WRITE erisimi -> daha agir, gercek aday lehine")
    if minimize_edildi:
        puan += 1
        gerekceler.append("minimize edilmis girdi ile tekrar uretildi -> saglamlik")

    # >>> LLM YUVASI: burada model, hedef fonksiyonun gerçekten saldırgan
    # kontrollü girişten erişilebilir olup olmadığını ve hangi kısıtın ihlal
    # edildiğini bağlamla değerlendirir. İskelette yapısal puanlama kullanılır.

    # 26 Kasım: çökmeye yol açan tamponu HARNESS ayırdıysa (allocated by -> harness), model
    # harness'i işlevin boyut sözleşmesini (çağıranın tampon boyutu) ihlal etmiş olabilir. Örnek:
    # ogs_extract_digit_from_string boyut almaz, çağıran OGS_MAX_IMSI_BCD_LEN+1 ayırır; model
    # 2 baytlık tampon verdi -> ASan WRITE taşması, ama gerçek açık DEĞİL. Bu durumda
    # "gercek-acik-adayi" denmez; sözleşme kaynaktan doğrulanmalı.
    tahsis = bulgu.get("tahsis_cerceve") or {}
    tahsis_metni = (tahsis.get("fonksiyon") or "") + " " + (tahsis.get("konum") or "")
    tampon_harnestan = (bool(tahsis) and any(s in tahsis_metni for s in harness_isaretleri)
                        and bulgu.get("kategori") == "bellek-guvenligi")

    if harness_icinde:
        etiket = "olasi-yanlis-alarm (harness hatasi)"
        guven = "orta"
    elif tampon_harnestan:
        etiket = "belirsiz (tampon harness'te tahsisli: cagiran sozlesmesi kaynaktan dogrulanmali)"
        guven = "dusuk"
        gerekceler.append("cokmeye yol acan tamponu harness ayirdi -> islevin boyut sozlesmesi "
                          "(cagiranin tampon boyutu / uzunluk parametresi) kaynaktan okunmadan "
                          "gercek-aday ya da yanlis-alarm denmez")
    elif hedef_icinde is True and puan >= 2:
        etiket = "gercek-acik-adayi"
        guven = "orta"  # sezgisel; mühendis teyidi şart
    elif kutuphane:
        # QuartetFuzz triaj sınıf 3: hedefte değil, bağımlı kütüphanede →
        # hedef bulgusu sayılmaz, upstream (yukarı) bildirilir.
        etiket = "kutuphana-hatasi-adayi (yukari bildir)"
        guven = "orta"
    elif puan >= 2:
        # B3: hedef işareti verilmedi → suçlu çerçevenin hedef biriminde
        # olduğu TEYİT EDİLEMEDİ; "gercek-acik-adayi" denmez.
        etiket = "belirsiz (hedef teyitsiz; elle inceleme)"
        guven = "dusuk"
        gerekceler.append("hedef_isaretleri verilmedi -> suclu cerceve hedefte "
                          "teyit edilemedi; yapisal puan yuksek olsa da gercek-aday denmez")
    else:
        etiket = "belirsiz (elle inceleme)"
        guven = "dusuk"

    gerekceler.append("yapisal puan=%d (sezgisel; nihai hukum muhendise ait)" % puan)
    return _son({"etiket": etiket, "guven": guven, "gerekceler": gerekceler})
