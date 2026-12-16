#!/usr/bin/env python3
"""Mantık kâhini testleri: olay biçimi, kural kümesi, her kural için olumlu/olumsuz sentetik dizi, PFCP adaptörü
(kaydedilmiş gerçek diziler), K1m kapısı, NAS JSON satırı arayüzü, canlı operasyon bağlantısı ve — UPF derlemesi
varsa — canlı koşum. Derleme yoksa ya da adresler meşgulse canlı kısım ATLANIR (atlandığı yazılır)."""
import copy
import json
import os
import socket
import sys
import tempfile

_KOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
sys.path.insert(0, _KOK)
from fivegent.kahin import Kahin, Olay, OlayHatasi, jsonl_oku, jsonl_yaz, kurallari_yukle  # noqa: E402
from fivegent.kahin import kapi, nas_ngap, pfcp_adaptor                                  # noqa: E402
from fivegent.kahin.kurallar import KuralHatasi, kural_sozlukten                          # noqa: E402

ORNEK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ornekler")
UPF = "/tmp/open5gs_fuzz_build/open5gs/build_ubsan/src/upf/open5gs-upfd"
UPF_ESKI = "/tmp/o5gs_4762/build_ubsan/src/upf/open5gs-upfd"     # 941e4cc^ (Issue #4762 düzeltmesi öncesi)
_g = _k = 0


def ONAY(kosul, ad):
    global _g, _k
    if kosul:
        _g += 1; print("  [GECTI]", ad)
    else:
        _k += 1; print("  [KALDI]", ad)


# ----------------------------------------------------------------------------- yardımcılar
def nas(mesaj, yon, ue="ue1", sonuc=None, **ie):
    return Olay(protokol="NAS-5GS", mesaj=mesaj, yon=yon, ue=ue, es="gnb1", ie=ie, sonuc=sonuc)


def ul(mesaj, sonuc="kabul", **ie):
    return nas(mesaj, "hedefe", sonuc=sonuc, **ie)


def dl(mesaj, **ie):
    return nas(mesaj, "hedeften", **ie)


def pf(mesaj, es, sonuc="kabul", **ie):
    return Olay(protokol="PFCP", mesaj=mesaj, yon="hedefe", es=es, ie=ie, sonuc=sonuc)


def kurallar_(kahin, olaylar):
    return [i.kural_id for i in kahin.degerlendir(copy.deepcopy(olaylar)).ihlaller]


# Geçerli (ihlalsiz) ilk kayıt akışı: SUCI ile Registration Request, kimlik doğrulama, NIA2/NEA2 SMC, Accept, Complete
GECERLI_KAYIT = [
    ul("Registration Request", guvenlik_basligi=0),
    dl("Authentication Request"),
    ul("Authentication Response", guvenlik_basligi=0),
    dl("Security Mode Command", nia="NIA2", nea="NEA2", ngksi=1),
    ul("Security Mode Complete", guvenlik_basligi=4, nas_count=0, ngksi=1),
    dl("Registration Accept"),
    ul("Registration Complete", guvenlik_basligi=2, nas_count=1, ngksi=1),
    ul("UL NAS Transport", guvenlik_basligi=2, nas_count=2, ngksi=1),
]


def test_olay_bicimi():
    print("\n[M1] olay biçimi (JSON satırı arayüzü)")
    satirlar = ['# yorum', '',
                '{"protokol":"NAS-5GS","mesaj":"Registration Accept","yon":"hedeften","ue":"u1","ie":{"x":1}}',
                '{"protokol":"PFCP","mesaj":"Session Deletion Request","yon":"hedefe","es":"127.0.0.8","sonuc":"red","zaman":3}']
    o = jsonl_oku(satirlar)
    ONAY(len(o) == 2 and o[0].ie == {"x": 1} and o[1].zaman == 3.0, "geçerli satırlar okunur; yorum/boş satır atlanır")
    ONAY(jsonl_oku(list(jsonl_yaz(o)))[1].sozluk() == o[1].sozluk(), "yaz -> oku gidiş-dönüşü kayıpsız")
    for kotu, neden in [('{"protokol":"PFCP","mesaj":"x"}', "zorunlu alan eksik"),
                        ('{"protokol":"PFCP","mesaj":"x","yon":"yukari"}', "geçersiz yön"),
                        ('{"protokol":"PFCP","mesaj":"x","yon":"hedefe","sonuc":"belki"}', "geçersiz sonuç"),
                        ('{"protokol":"PFCP","mesaj":"x","yon":"hedefe","fazla":1}', "bilinmeyen alan"),
                        ('{bozuk json', "bozuk JSON")]:
        try:
            jsonl_oku(["", kotu])
            ONAY(False, "hatalı satır reddedilmeli: %s" % neden)
        except OlayHatasi as e:
            ONAY("satır 2" in str(e), "hatalı satır satır numarasıyla reddedilir: %s" % neden)


def test_kural_kumesi():
    print("\n[M2] kural kümesi: en az 8 kural, her biri atıflı, bildirimsel")
    k = kurallari_yukle()
    ONAY(len(k) >= 8, "%d kural yüklendi" % len(k))
    ONAY(all(x.atiflar for x in k), "her kuralın en az bir 3GPP atfı var")
    belgeler = {a.belge for x in k for a in x.atiflar}
    ONAY({"3GPP TS 33.512", "3GPP TS 33.501", "3GPP TS 24.501", "3GPP TS 29.244"} <= belgeler,
         "dört kaynak belge de kullanılıyor: %s" % ", ".join(sorted(belgeler)))
    ONAY(all(a.dogrulama in ("dogrulandi", "dogrulanmadi", "beklenti") for x in k for a in x.atiflar),
         "her atıf doğrulama durumu taşır (dogrulandi/dogrulanmadi/beklenti)")
    ONAY(any(a.dogrulama == "dogrulanmadi" for x in k for a in x.atiflar) and
         any("[doğrulanmadı]" in a.metin() for x in k for a in x.atiflar), "doğrulanmamış atıf metinde işaretleniyor")
    try:
        kural_sozlukten({"id": "X", "ad": "x", "protokol": "PFCP", "tur": "sahiplik", "aciklama": "", "parametre": {},
                         "atiflar": [{"belge": "b", "madde": "1", "surum": "v", "dogrulama": "dogrulandi"}]})
        ONAY(False, "eksik parametreli kural reddedilmeli")
    except KuralHatasi:
        ONAY(True, "eksik parametreli kural yüklenirken reddedilir")
    try:
        kural_sozlukten({"id": "X", "ad": "x", "protokol": "PFCP", "tur": "sahiplik", "aciklama": "", "parametre": {},
                         "atiflar": []})
        ONAY(False, "atıfsız kural reddedilmeli")
    except KuralHatasi:
        ONAY(True, "atıfsız kural reddedilir")


def test_nas_kurallari():
    print("\n[M3] NAS kuralları: her biri için olumlu (ihlal) ve olumsuz (temiz) sentetik dizi")
    kh = Kahin(protokoller=["NAS-5GS"])
    ONAY(kurallar_(kh, GECERLI_KAYIT) == [], "geçerli ilk kayıt akışı: hiçbir NAS kuralı ihlal vermiyor")

    # K-NAS-01: kimlik doğrulamasız Registration Accept
    d = [ul("Registration Request", guvenlik_basligi=0), dl("Registration Accept")]
    ONAY("K-NAS-01" in kurallar_(kh, d), "K-NAS-01 olumlu: Registration Request -> doğrudan Registration Accept")
    d = [ul("Registration Request", guvenlik_basligi=0), dl("Authentication Request"),
         ul("Authentication Response", sonuc="red", guvenlik_basligi=0), dl("Registration Accept")]
    ONAY("K-NAS-01" in kurallar_(kh, d), "K-NAS-01 olumlu: RES* reddedildi (sonuc=red) ama Registration Accept gönderildi")
    d = [ul("Registration Request", guvenlik_basligi=1, nas_count=5, ngksi=1, guvenlik_baglami="dogrulandi"),
         dl("Registration Accept")]
    ONAY("K-NAS-01" not in kurallar_(kh, d), "K-NAS-01 olumsuz: mevcut bağlamla doğrulanmış Registration Request (yeniden doğrulama gerekmez)")
    d = [ul("Registration Request", guvenlik_basligi=0, acil=True), dl("Registration Accept", acil=True)]
    ONAY("K-NAS-01" not in kurallar_(kh, d), "K-NAS-01 olumsuz: acil kayıt istisna")
    ONAY("K-NAS-01" not in kurallar_(kh, [ul("Authentication Response", ue="ue2"), dl("Registration Accept", ue="ue2")]) and
         "K-NAS-01" in kurallar_(kh, [ul("Authentication Response", ue="ue2"), dl("Registration Accept", ue="ue3")]),
         "K-NAS-01 bağlam: başka UE'nin kimlik doğrulaması bu UE'yi kurtarmaz")

    # K-NAS-02: SMC olmadan Registration Accept
    d = [ul("Registration Request", guvenlik_basligi=0), dl("Authentication Request"),
         ul("Authentication Response", guvenlik_basligi=0), dl("Registration Accept")]
    r = kurallar_(kh, d)
    ONAY("K-NAS-02" in r and "K-NAS-01" not in r, "K-NAS-02 olumlu: kimlik doğrulandı ama SMC yok -> yalnız K-NAS-02")
    ONAY("K-NAS-02" not in kurallar_(kh, GECERLI_KAYIT), "K-NAS-02 olumsuz: SMC tamamlandıktan sonra Accept")

    # K-NAS-03: NIA0
    d = copy.deepcopy(GECERLI_KAYIT)
    d[3] = dl("Security Mode Command", nia="NIA0", nea="NEA2", ngksi=1)
    ONAY("K-NAS-03" in kurallar_(kh, d), "K-NAS-03 olumlu: acil olmayan kayıtta SMC NIA0 seçiyor")
    ONAY("K-NAS-03" not in kurallar_(Kahin(protokoller=["NAS-5GS"], yapilandirma={"nia0_izinli": True}), d),
         "K-NAS-03 olumsuz: yapılandırma NIA0'a izin veriyor (kural atlanır)")
    s = Kahin(protokoller=["NAS-5GS"], yapilandirma={"nia0_izinli": True}).degerlendir(copy.deepcopy(d))
    ONAY("K-NAS-03" in s.atlanan, "yapılandırma izniyle atlanan kural raporda 'atlanan' olarak yazılır")
    d2 = copy.deepcopy(d)
    d2[3] = dl("Security Mode Command", nia="NIA0", nea="NEA0", ngksi=1, acil=True)
    ONAY("K-NAS-03" not in kurallar_(kh, d2), "K-NAS-03 olumsuz: acil kayıt istisna")

    # K-NAS-04: NEA0 (politika)
    d = copy.deepcopy(GECERLI_KAYIT)
    d[3] = dl("Security Mode Command", nia="NIA2", nea="NEA0", ngksi=1)
    ONAY("K-NAS-04" in kurallar_(kh, d), "K-NAS-04 olumlu: NEA0 seçildi, yapılandırma izin vermiyor")
    ONAY("K-NAS-04" not in kurallar_(Kahin(protokoller=["NAS-5GS"], yapilandirma={"nea0_izinli": True}), d),
         "K-NAS-04 olumsuz: yapılandırma NEA0'a izin veriyor")
    s = kh.degerlendir([dl("Security Mode Command", ngksi=1)])
    ONAY(s.degerlendirilemedi.get("K-NAS-04") == 1 and not s.ihlaller,
         "alan eksikse (nea yok) 'ihlal yok' değil 'değerlendirilemedi' sayılır")

    # K-NAS-05: korumasız kabul
    d = [ul("Registration Request", guvenlik_basligi=0), ul("UL NAS Transport", guvenlik_basligi=0)]
    ONAY("K-NAS-05" in kurallar_(kh, d), "K-NAS-05 olumlu: güvenli değişimden önce istisna dışı (UL NAS Transport) korumasız kabul")
    d = copy.deepcopy(GECERLI_KAYIT) + [ul("UL NAS Transport", guvenlik_basligi=0)]
    ONAY("K-NAS-05" in kurallar_(kh, d), "K-NAS-05 olumlu: SMC tamamlandıktan sonra korumasız UL NAS Transport kabul")
    d = copy.deepcopy(GECERLI_KAYIT) + [ul("Identity Response", guvenlik_basligi=0)]
    ONAY("K-NAS-05" in kurallar_(kh, d), "K-NAS-05 olumlu: güvenli değişimden sonra korumasız Identity Response (yalnız önce istisna)")
    d = copy.deepcopy(GECERLI_KAYIT) + [ul("UL NAS Transport", guvenlik_basligi=0, sonuc="yanitsiz")]
    ONAY("K-NAS-05" not in kurallar_(kh, d), "K-NAS-05 olumsuz: korumasız mesaj atıldı (yanitsiz)")
    ONAY("K-NAS-05" not in kurallar_(kh, GECERLI_KAYIT), "K-NAS-05 olumsuz: istisna listesindeki mesajlar güvenli değişimden önce")

    # K-NAS-06: NAS COUNT tekrarı
    d = copy.deepcopy(GECERLI_KAYIT) + [ul("UL NAS Transport", guvenlik_basligi=2, nas_count=2, ngksi=1)]
    ONAY("K-NAS-06" in kurallar_(kh, d), "K-NAS-06 olumlu: aynı NAS COUNT (2) ikinci kez kabul")
    d = copy.deepcopy(GECERLI_KAYIT) + [ul("UL NAS Transport", guvenlik_basligi=2, nas_count=2, ngksi=1, sonuc="yanitsiz")]
    ONAY("K-NAS-06" not in kurallar_(kh, d), "K-NAS-06 olumsuz: tekrarlanan COUNT atıldı")
    d = copy.deepcopy(GECERLI_KAYIT) + [dl("Security Mode Command", nia="NIA2", nea="NEA2", ngksi=2),
                                       ul("Security Mode Complete", guvenlik_basligi=4, nas_count=0, ngksi=2)]
    ONAY("K-NAS-06" not in kurallar_(kh, d), "K-NAS-06 olumsuz: yeni güvenlik bağlamında COUNT 0'dan başlar")
    d = copy.deepcopy(GECERLI_KAYIT)
    d[3] = dl("Security Mode Command", nia="NIA0", nea="NEA0", ngksi=1)
    d += [ul("UL NAS Transport", guvenlik_basligi=2, nas_count=2, ngksi=1)]
    ONAY("K-NAS-06" not in kurallar_(kh, d), "K-NAS-06 olumsuz: NIA0 bağlamında yeniden oynatma koruması uygulanmaz")

    # K-NAS-07: deregistration sonrası
    d = copy.deepcopy(GECERLI_KAYIT) + [ul("Deregistration Request", guvenlik_basligi=2, nas_count=3, ngksi=1),
                                       dl("Deregistration Accept"),
                                       ul("UL NAS Transport", guvenlik_basligi=2, nas_count=4, ngksi=1)]
    ONAY("K-NAS-07" in kurallar_(kh, d), "K-NAS-07 olumlu: deregistration sonrası UL NAS Transport kabul")
    d[-1] = ul("UL NAS Transport", guvenlik_basligi=2, nas_count=4, ngksi=1, sonuc="red")
    ONAY("K-NAS-07" not in kurallar_(kh, d), "K-NAS-07 olumsuz: deregistration sonrası mesaj reddedildi")
    d = copy.deepcopy(GECERLI_KAYIT) + [dl("Deregistration Accept"), ul("Registration Request", guvenlik_basligi=0),
                                       dl("Authentication Request"), ul("Authentication Response", guvenlik_basligi=0),
                                       dl("Security Mode Command", nia="NIA2", nea="NEA2", ngksi=2),
                                       ul("Security Mode Complete", guvenlik_basligi=4, nas_count=0, ngksi=2),
                                       dl("Registration Accept"), ul("UL NAS Transport", guvenlik_basligi=2, nas_count=1, ngksi=2)]
    ONAY(kurallar_(kh, d) == [], "K-NAS-07 olumsuz: yeniden kayıttan sonra bağlam yeniden geçerli (tüm kurallar temiz)")


def test_pfcp_kurallari():
    print("\n[M4] PFCP kuralları: her biri için olumlu ve olumsuz sentetik dizi")
    kh = Kahin(protokoller=["PFCP"])
    A, B = "127.0.0.8", "127.0.0.49"
    temel = [pf("Association Setup Request", A), pf("Session Establishment Request", A, seid=0, ue_ip="10.45.0.9", yanit_up_seid=100)]
    ONAY(kurallar_(kh, temel + [pf("Session Modification Request", A, seid=100),
                                pf("Session Deletion Request", A, seid=100, ue_ip="10.45.0.9")]) == [],
         "geçerli yaşam döngüsü: hiçbir PFCP kuralı ihlal vermiyor")
    bB = [pf("Association Setup Request", B)]
    # K-PFCP-01
    ONAY("K-PFCP-01" in kurallar_(kh, temel + bB + [pf("Session Modification Request", B, seid=100)]),
         "K-PFCP-01 olumlu: ikinci eşin Modification'ı birincinin SEID'inde kabul")
    ONAY("K-PFCP-01" not in kurallar_(kh, temel + bB + [pf("Session Deletion Request", B, sonuc="red", seid=100)]),
         "K-PFCP-01 olumsuz: ikinci eşin isteği Cause 65 ile reddedildi")
    # K-PFCP-02
    ONAY("K-PFCP-02" in kurallar_(kh, [pf("Session Establishment Request", B, seid=0, yanit_up_seid=7)]),
         "K-PFCP-02 olumlu: dernek kurmamış eşin oturum kurulumu kabul")
    ONAY("K-PFCP-02" not in kurallar_(kh, [pf("Session Establishment Request", B, sonuc="yanitsiz", seid=0)]),
         "K-PFCP-02 olumsuz: derneksiz istek yanıtsız düşürüldü")
    ONAY("K-PFCP-02" in kurallar_(kh, [pf("Association Setup Request", A), pf("Session Establishment Request", B, seid=0, yanit_up_seid=7)]),
         "K-PFCP-02 bağlam: başka eşin derneği bu eşi kurtarmaz")
    # K-PFCP-03
    sil = temel + [pf("Session Deletion Request", A, seid=100)]
    ONAY("K-PFCP-03" in kurallar_(kh, sil + [pf("Session Modification Request", A, seid=100)]),
         "K-PFCP-03 olumlu: silinmiş oturuma Modification kabul")
    ONAY("K-PFCP-03" not in kurallar_(kh, sil + [pf("Session Modification Request", A, sonuc="red", seid=100)]),
         "K-PFCP-03 olumsuz: silinmiş oturuma istek Cause 65")
    ONAY("K-PFCP-03" not in kurallar_(kh, sil + [pf("Session Establishment Request", A, seid=0, yanit_up_seid=100),
                                                 pf("Session Modification Request", A, seid=100)]),
         "K-PFCP-03 olumsuz: SEID yeni kurulumda yeniden verildi (geri dönüşüm meşru)")
    # K-PFCP-04
    dev = temel + bB + [pf("Session Establishment Request", B, seid=0, cp_seid=7, f_seid_ip=A, yanit_up_seid=100)]
    ONAY("K-PFCP-04" in kurallar_(kh, dev), "K-PFCP-04 olumlu: ikinci eşin kurulumu birincinin UP SEID'ini döndürdü")
    ONAY("K-PFCP-04" not in kurallar_(kh, temel + [pf("Session Establishment Request", A, seid=0, yanit_up_seid=100)]),
         "K-PFCP-04 olumsuz: aynı eşin aynı CP F-SEID ile tekrarı (kendi oturumu)")
    ONAY("K-PFCP-04" not in kurallar_(kh, temel + bB + [pf("Session Establishment Request", B, sonuc="red", seid=0, yanit_cause=69)]),
         "K-PFCP-04 olumsuz: devralma denemesi Cause 69 ile reddedildi")
    # K-PFCP-05
    ONAY("K-PFCP-05" in kurallar_(kh, temel + bB + [pf("Session Establishment Request", B, seid=0, ue_ip="10.45.0.9", yanit_up_seid=200)]),
         "K-PFCP-05 olumlu: ikinci eş birincinin UE IP'siyle oturum kurdu (kabul)")
    ONAY("K-PFCP-05" not in kurallar_(kh, temel + [pf("Session Deletion Request", A, seid=100, ue_ip="10.45.0.9")] + bB +
                                       [pf("Session Establishment Request", B, seid=0, ue_ip="10.45.0.9", yanit_up_seid=200)]),
         "K-PFCP-05 olumsuz: adres sahibi oturumu silindikten sonra başka eşe verildi")
    # K-PFCP-06
    ONAY("K-PFCP-06" in kurallar_(kh, [pf("Association Setup Request", A), pf("Session Modification Request", A, seid=55)]),
         "K-PFCP-06 olumlu: hiç kurulmamış SEID'e Modification kabul")
    ONAY("K-PFCP-06" in kurallar_(kh, [pf("Association Setup Request", A),
                                       pf("Session Establishment Request", A, sonuc="red", seid=0, yanit_up_seid=55),
                                       pf("Session Modification Request", A, seid=55)]),
         "K-PFCP-06 olumlu: reddedilen kurulumun SEID'ine Modification kabul")
    ONAY("K-PFCP-06" not in kurallar_(kh, [pf("Association Setup Request", A), pf("Session Modification Request", A, sonuc="red", seid=55)]),
         "K-PFCP-06 olumsuz: kurulmamış SEID'e istek reddedildi")
    # K-PFCP-07
    b = "127.0.0.8/7"
    est = pf("Session Establishment Request", A, seid=0, cp_seid=7, cp_baglam=b, yanit_up_seid=100)
    mod = pf("Session Modification Request", A, seid=100, cp_baglam=b, govde_ozeti="g1")
    kotu = pf("Session Establishment Request", A, sonuc="red", seid=0, cp_seid=7, cp_baglam=b, yanit_cause=66)
    modr = pf("Session Modification Request", A, sonuc="red", seid=100, cp_baglam=b, govde_ozeti="g1", yanit_cause=69)
    ONAY("K-PFCP-07" in kurallar_(kh, [est, mod, kotu, modr]),
         "K-PFCP-07 olumlu: kabul edilen Modification, reddedilen tekrar kurulumdan sonra reddediliyor")
    ONAY("K-PFCP-07" not in kurallar_(kh, [est, mod, kotu, mod]), "K-PFCP-07 olumsuz: reddedilen kurulum oturumu değiştirmedi")
    ONAY("K-PFCP-07" not in kurallar_(kh, [est, mod, kotu, pf("Session Modification Request", A, seid=100, cp_baglam=b,
                                                               govde_ozeti="g2"), modr]),
         "K-PFCP-07 olumsuz: arada kabul edilmiş başka bir istek (meşru durum değişikliği) var")
    ONAY("K-PFCP-07" not in kurallar_(kh, [est, mod, modr]), "K-PFCP-07 olumsuz: arada reddedilen kurulum yok")
    # K-PFCP-08
    e8 = pf("Session Establishment Request", A, seid=0, olusturulan_pdr=[1, 2], yanit_up_seid=100)
    ONAY("K-PFCP-08" in kurallar_(kh, [pf("Association Setup Request", A),
                                       pf("Session Establishment Request", A, seid=0, olusturulan_pdr=[1, 1], yanit_up_seid=100)]),
         "K-PFCP-08 olumlu: aynı kurulumda iki kez PDR ID 1, kabul")
    ONAY("K-PFCP-08" in kurallar_(kh, [e8, pf("Session Modification Request", A, seid=100, olusturulan_pdr=[2])]),
         "K-PFCP-08 olumlu: oturumda var olan PDR ID ile Create PDR, kabul")
    ONAY("K-PFCP-08" not in kurallar_(kh, [e8, pf("Session Modification Request", A, sonuc="red", seid=100, olusturulan_pdr=[2])]),
         "K-PFCP-08 olumsuz: yinelenen kimlik reddedildi")
    ONAY("K-PFCP-08" not in kurallar_(kh, [e8, pf("Session Modification Request", A, seid=100, olusturulan_pdr=[3])]),
         "K-PFCP-08 olumsuz: yeni ve benzersiz PDR ID")
    ONAY("K-PFCP-08" not in kurallar_(kh, [e8, pf("Session Modification Request", A, seid=100, kaldirilan_pdr=[2],
                                                  olusturulan_pdr=[2])]),
         "K-PFCP-08 olumsuz: aynı istekte önce kaldırılıp yeniden oluşturulan kimlik")
    ONAY("K-PFCP-08" not in kurallar_(kh, [e8, pf("Session Deletion Request", A, seid=100),
                                           pf("Session Establishment Request", A, seid=0, olusturulan_pdr=[1, 2], yanit_up_seid=100)]),
         "K-PFCP-08 olumsuz: silinen oturumun SEID'i yeni kurulumda yeniden verildi (yeni bağlam)")
    ONAY("K-PFCP-08" not in kurallar_(kh, [pf("Session Modification Request", A, seid=55, olusturulan_pdr=[1])]) and
         kh.degerlendir([pf("Session Modification Request", A, seid=55, olusturulan_pdr=[1])]).degerlendirilemedi["K-PFCP-08"] == 1,
         "K-PFCP-08: kurulumu görülmemiş oturum 'değerlendirilemedi' sayılır, ihlal sayılmaz")


def _ornek(ad):
    return json.load(open(os.path.join(ORNEK, ad)))


def test_pfcp_adaptor():
    print("\n[M5] PFCP adaptörü: kaydedilmiş GERÇEK canlı lab dizileri (bulut Linux kum havuzu, 8 Aralık 2026)")
    kh = Kahin(protokoller=["PFCP"])
    yeni = _ornek("pfcp_fseid_devralma_57a8050.json")
    ol, bilgi = pfcp_adaptor.olaylar(yeni["dizi"], yeni["sonuc"], "ornek")
    ONAY([o.mesaj for o in ol] == ["Association Setup Request", "Session Establishment Request", "Association Setup Request",
                                   "Session Establishment Request", "Session Modification Request"], "adım -> olay: mesaj adları")
    ONAY([o.es for o in ol] == ["127.0.0.8", "127.0.0.8", "127.0.0.49", "127.0.0.49", "127.0.0.8"], "eş = gönderen CP adresi")
    ONAY([o.sonuc for o in ol] == ["kabul", "kabul", "kabul", "red", "kabul"], "sonuç Cause'tan (güncel: devralma Cause 69 ile red)")
    ONAY(ol[3].ie.get("cp_seid") == 7 and ol[3].ie.get("f_seid_ip") == "127.0.0.8",
         "istekteki taklit F-SEID çözüldü (CP SEID 7, birincil eşin adresi)")
    ONAY(ol[4].ie.get("seid") == ol[1].ie.get("yanit_up_seid") and ol[4].ie.get("ue_ip") == "10.45.0.9",
         "Modification başlık SEID'i = kurulumun UP SEID'i; UE IP kurulumdan zenginleştirildi")
    ONAY(kh.degerlendir(ol).ihlaller == [], "güncel Open5GS kaydı: ihlal yok")
    eski = _ornek("pfcp_fseid_devralma_9b2a3e3.json")
    s = kh.degerlendir(pfcp_adaptor.olaylar(eski["dizi"], eski["sonuc"], "ornek")[0])
    ONAY([(i.kural_id, i.olay_sira) for i in s.ihlaller] == [("K-PFCP-04", 3)],
         "düzeltme öncesi (9b2a3e3) kaydı: K-PFCP-04 olay 3'te (ikinci eş birincinin oturumunu devraldı)")
    # eski kayıt biçimi: 'istek' alanı yoksa adaptör istekleri yeniden kodlar; sonuç aynı olmalı
    for ad in ("pfcp_fseid_devralma_57a8050.json", "pfcp_fseid_devralma_9b2a3e3.json", "pfcp_es_arasi_silme_57a8050.json"):
        k = _ornek(ad)
        r2 = copy.deepcopy(k["sonuc"])
        for a in r2["adimlar"]:
            a.pop("istek", None)
        o1 = pfcp_adaptor.olaylar(k["dizi"], k["sonuc"], "x")[0]
        o2 = pfcp_adaptor.olaylar(k["dizi"], r2, "x")[0]
        # PDR kimlik alanları (K-PFCP-08) kayıtlardan sonra eklendi: kayıttaki 'istek' özetinde yoklar, yeniden kodlamada var
        yeni_alan = ("olusturulan_pdr", "kaldirilan_pdr")
        d1 = [o.sozluk() for o in o1]
        d2 = [dict(x, ie={k2: v for k2, v in x.get("ie", {}).items() if k2 not in yeni_alan}) for x in (o.sozluk() for o in o2)]
        ONAY(d1 == d2, "istek alanı olmayan kayıt yeniden kodlanır, aynı olaylar: %s" % ad)
    silme = _ornek("pfcp_es_arasi_silme_57a8050.json")
    ol = pfcp_adaptor.olaylar(silme["dizi"], silme["sonuc"], "x")[0]
    ONAY(ol[3].es == "127.0.0.49" and ol[3].sonuc == "red" and ol[3].ie.get("seid") == ol[1].ie.get("yanit_up_seid"),
         "eşler arası silme: ikinci eş birincinin SEID'ini ('es:' başvurusu) gönderdi, Cause 65")
    ONAY(kh.degerlendir(ol).ihlaller == [], "eşler arası silme kaydı (güncel): ihlal yok")
    # sentetik adım kaydı: aynı Modification aynı gövde özetini, tekrar kurulum aynı CP bağlamını taşımalı
    from fivegent.lab import pfcp as _pfcp
    dz = [{"sablon": "assoc_setup"}, {"sablon": "sess_est", "parametre": {"cp_seid": 7}},
          {"sablon": "sess_mod", "parametre": {"guncelle_pdr": [1]}}, {"sablon": "sess_est", "parametre": {"cp_seid": 7}},
          {"sablon": "sess_mod", "parametre": {"guncelle_pdr": [1]}}]
    yan = [{"tip": 6, "cause": 1}, {"tip": 51, "cause": 1, "up_seid": 77}, {"tip": 53, "cause": 1}, {"tip": 51, "cause": 66},
           {"tip": 53, "cause": 1}]
    st = {}
    adm = []
    for i, (x, y) in enumerate(zip(dz, yan)):
        v = _pfcp.adim_kodla(x, i + 1, st, "127.0.0.8")
        if y.get("up_seid"):
            st["up_seid"] = y["up_seid"]
        adm.append({"adim": i, "cp": "127.0.0.8", "yanit": y, "istek": pfcp_adaptor.istek_ozet(v)})
    ol = pfcp_adaptor.olaylar(dz, {"durum": "temiz", "adimlar": adm}, "s")[0]
    ONAY(ol[2].ie.get("govde_ozeti") == ol[4].ie.get("govde_ozeti") and ol[3].ie.get("cp_baglam") == ol[4].ie.get("cp_baglam")
         and "govde_ozeti" not in ol[0].ie,
         "aynı Modification aynı gövde özetini taşır; tekrar kurulum aynı CP bağlamına bağlanır; dernek mesajında özet yok")
    # GTP-U ve kodlanamayan adımlar olay üretmez, sayılır
    r = {"durum": "temiz", "adimlar": [{"adim": 0, "hata": "kodlama: x"}, {"adim": 1, "sablon": "gtpu", "yanit": {}},
                                       {"adim": 2, "sablon": "heartbeat", "cp": "127.0.0.8", "yanit": {"yanit": "yok"},
                                        "istek": {"tip": 1}}]}
    ol, bilgi = pfcp_adaptor.olaylar([{}, {"sablon": "gtpu"}, {"sablon": "heartbeat"}], r)
    ONAY(len(ol) == 1 and ol[0].sonuc == "yanitsiz" and bilgi["atlanan"] == {"gtpu": 1, "gonderilmedi": 1, "cozulemedi": 0},
         "GTP-U ve gönderilmeyen adım atlanır ve sayılır; yanıtsız istek 'yanitsiz'")
    v = _pfcp.adim_kodla({"sablon": "sess_est", "parametre": {"cp_seid": 7, "pdr_idler": [1, 1]}}, 1, {}, "127.0.0.8")
    v2 = _pfcp.adim_kodla({"sablon": "sess_mod", "parametre": {"kaldir_pdr": [3], "yeni_pdr": [4, 5]}}, 2, {"up_seid": 9}, "127.0.0.8")
    ONAY(pfcp_adaptor.istek_ozet(v).get("olusturulan_pdr") == [1, 1] and
         pfcp_adaptor.istek_ozet(v2).get("olusturulan_pdr") == [4, 5] and pfcp_adaptor.istek_ozet(v2).get("kaldirilan_pdr") == [3],
         "Create PDR / Remove PDR kimlikleri istekten okunur (pdr_idler şablon parametresi dahil)")
    ONAY(pfcp_adaptor.cozumle_seid({"sablon": "sess_mod", "seid": "es:127.0.0.8"}, {"127.0.0.8": {"up_seid": 42}})["seid"] == 42 and
         pfcp_adaptor.cozumle_seid({"sablon": "sess_mod", "seid": "es:127.0.0.9"}, {})["seid"] == 0,
         "'seid': 'es:<adres>' o eşin son UP SEID'ine çözülür (yoksa 0)")


def test_kapi():
    print("\n[M6] mantık kapısı K1m (taze süreçte 2/2)")
    kh = Kahin(protokoller=["PFCP"])
    eski, yeni = _ornek("pfcp_fseid_devralma_9b2a3e3.json"), _ornek("pfcp_fseid_devralma_57a8050.json")
    sayac = {"n": 0}

    def hep_eski(d):
        sayac["n"] += 1
        return copy.deepcopy(eski["sonuc"])
    k = kapi.mantik_kapisi(hep_eski, eski["dizi"], kh, dizi_id="t1")
    ONAY(k["karar"] == "bulundu" and sayac["n"] == 3 and k["ihlaller"][0]["kural"] == "K-PFCP-04",
         "her koşumda aynı ihlal: 'bulundu' (ilk + 2 taze koşum)")
    sirali = iter([copy.deepcopy(eski["sonuc"]), copy.deepcopy(yeni["sonuc"])])
    k = kapi.mantik_kapisi(lambda d: next(sirali), eski["dizi"], kh, ilk=copy.deepcopy(eski["sonuc"]))
    ONAY(k["karar"] == "elendi:K1m" and k["ihlaller"] == [], "ikinci koşumda tekrarlanmayan ihlal: 'elendi:K1m'")
    k = kapi.mantik_kapisi(lambda d: copy.deepcopy(yeni["sonuc"]), yeni["dizi"], kh)
    ONAY(k["karar"] == "ihlal-yok" and "tekrarlar" not in k, "ihlal yoksa yeniden oynatma yapılmaz: 'ihlal-yok'")
    k = kapi.mantik_kapisi(lambda d: copy.deepcopy(eski["sonuc"]), eski["dizi"], kh, ilk={"durum": "baslatilamadi"})
    ONAY(k["karar"] == "ihlal-yok", "başlatılamayan süreçte olay yok: ihlal yok (sessizce 'bulundu' denmez)")


def test_nas_arayuzu():
    print("\n[M7] NGAP/NAS adaptör arayüzü (AMF labı ayrı dalda; burada sözleşme sınanır)")
    kh = Kahin(protokoller=["NAS-5GS"])
    with tempfile.TemporaryDirectory() as d:
        yol = os.path.join(d, "amf.jsonl")
        kotu = [ul("Registration Request", guvenlik_basligi=0), dl("Registration Accept")]
        open(yol, "w").write("\n".join(jsonl_yaz(kotu)) + "\n")
        s = nas_ngap.nas_jsonl_degerlendir(kh, yol)
        ONAY({i.kural_id for i in s.ihlaller} == {"K-NAS-01", "K-NAS-02"}, "JSON satırı kaydı okunup değerlendirildi")

    class SahteAMF:
        def __init__(self, cevaplar):
            self.c = iter(cevaplar)

        def senaryo_kos(self, senaryo):
            return copy.deepcopy(next(self.c))
    k = nas_ngap.nas_mantik_kapisi(SahteAMF([kotu, kotu, kotu]), "s1", kh)
    ONAY(k["karar"] == "bulundu" and len(k["ihlaller"]) == 2, "NAS kapısı: 2/2 tekrarlanan ihlal 'bulundu'")
    k = nas_ngap.nas_mantik_kapisi(SahteAMF([kotu, GECERLI_KAYIT, kotu]), "s1", kh)
    ONAY(k["karar"] == "elendi:K1m", "NAS kapısı: tekrarlanmayan ihlal elenir")
    ONAY(set(nas_ngap.NAS_ALANLARI) >= {"guvenlik_basligi", "nas_count", "ngksi", "nia", "nea"},
         "sözleşmedeki NAS alan adları kuralların baktığı alanları kapsıyor")
    alanlar = set()
    for k_ in kurallari_yukle():
        if k_.protokol == "NAS-5GS":
            p = json.dumps(k_.parametre)
            alanlar |= {a for a in nas_ngap.NAS_ALANLARI if a in p}
    ONAY(alanlar == set(nas_ngap.NAS_ALANLARI), "kurallar sözleşmedeki her NAS alanını kullanıyor (ölü alan yok)")


def test_canli_operasyon_baglantisi():
    print("\n[M8] canlı operasyon bağlantısı: LabKutusu mantık özeti + K1m kapısı + defter (sahte NF)")
    from fivegent.lab.canli_operasyon import CanliOperasyon, LabKutusu, defter_md
    eski = _ornek("pfcp_fseid_devralma_9b2a3e3.json")

    class SahteNF:
        cp_adres = "127.0.0.8"
        n = 0

        def dizi_calistir(self, dizi, taze=True):
            self.n += 1
            return copy.deepcopy(eski["sonuc"])

    class SahteOrk:
        def __init__(self):
            self.olaylar = []

        def kaydet(self, o):
            self.olaylar.append(o)

    with tempfile.TemporaryDirectory() as d:
        nf = SahteNF()
        kutu = LabKutusu(d, d, d, profil={}, nf=nf, kahin=Kahin(protokoller=["PFCP"]))
        oz = kutu.canli_dizi_dene(copy.deepcopy(eski["dizi"]))
        ONAY("K-PFCP-04" in oz.get("mantik", ""), "canli_dizi_dene özeti mantık kâhini sonucunu içeriyor")
        ork = SahteOrk()
        ork.kutu = kutu
        op = CanliOperasyon.__new__(CanliOperasyon)
        op.ork, op.kutu, op.nf = ork, kutu, nf
        op.defter = {"odaklar": {}, "bulgular": [], "denenen_dizi": 0, "mantik_bulgular": []}
        op._mantik_gorulen = []
        op._mantik_kapilari(list(kutu.diziler), "sira")
        b = op.defter["mantik_bulgular"]
        ONAY(len(b) == 1 and b[0]["karar"] == "bulundu" and nf.n == 3, "ihlalli dizi K1m kapısından geçti: bulundu (1 + 2 koşum)")
        op._mantik_kapilari(list(kutu.diziler), "sira")
        ONAY(len(op.defter["mantik_bulgular"]) == 1, "aynı kural kümesi ikinci kez kapıya girmiyor")
        md = defter_md(op.defter)
        ONAY("Mantık kâhini" in md and "K-PFCP-04" in md and "TS 29.244" in md, "defter (canli.md) mantık bölümü ve atıflar")
        ONAY(any(o.get("olay") == "mantik_bulgu" for o in ork.olaylar), "bulgu koşum kaydına yazıldı")
        kutu2 = LabKutusu(d, d, d, profil={}, nf=nf)
        ONAY("mantik" not in kutu2.canli_dizi_dene(copy.deepcopy(eski["dizi"])), "kâhin kapalıyken özet değişmiyor (geriye uyum)")


def _bos(adres, port=8805):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind((adres, port)); return True
    except OSError:
        return False
    finally:
        s.close()


def test_canli():
    print("\n[M9] canlı UPF (ASan+UBSan) — güncel ve, varsa, #4762 düzeltmesi öncesi sürüm")
    from fivegent.kahin.pfcp_canli import sondaj_dizileri
    if not os.path.exists(UPF):
        print("  [ATLANDI] UPF ikilisi yok (%s); derleme: fivegent/hat/hedefler/open5gs_nf_asan/derle.sh" % UPF); return
    adres, a, b = "127.0.0.57", "127.0.0.58", "127.0.0.59"
    if not all(_bos(x) for x in (adres, a, b)):
        print("  [ATLANDI] 127.0.0.57-59:8805 meşgul"); return
    from fivegent.lab.nf import CanliNF
    kh = Kahin(protokoller=["PFCP"])
    sec = {"kontrol-yasam-dongusu", "es-arasi-degisiklik", "fseid-devralma", "ue-ip-devralma", "silme-sonrasi-erisim",
           "kontrol-ayni-guncelleme-iki-kez"}
    diziler = [(ad, dz) for ad, _, dz in sondaj_dizileri(a, b) if ad in sec]
    for ikili, etiket, beklenen in ((UPF, "güncel", {}), (UPF_ESKI, "941e4cc^", {"fseid-devralma": "K-PFCP-04",
                                                                                     "ue-ip-devralma": "K-PFCP-05"})):
        if not os.path.exists(ikili):
            print("  [ATLANDI] %s ikilisi yok (%s)" % (etiket, ikili)); continue
        with tempfile.TemporaryDirectory() as d:
            nf = CanliNF(ikili, d, adres=adres, cp_adres=a, metrik=19190, tun="ogstun57")
            nf.zaman = 1000000000          # eski sürüm 2^31 üstü Recovery Time Stamp'te UBSan ile durur
            try:
                for ad, dz in diziler:
                    r = nf.dizi_calistir(dz, taze=True)
                    if r["durum"] == "baslatilamadi":
                        print("  [ATLANDI] %s UPF başlatılamadı" % etiket); break
                    k = kapi.mantik_kapisi(lambda x: nf.dizi_calistir(x, taze=True), dz, kh, ilk=r, dizi_id=ad, varsayilan_cp=a)
                    kurallar = sorted({i["kural"] for i in k.get("ihlaller") or []})
                    if ad in beklenen:
                        ONAY(k["karar"] == "bulundu" and kurallar == [beklenen[ad]],
                             "%s / %s: %s taze süreçte 2/2 (%s)" % (etiket, ad, beklenen[ad], k["karar"]))
                    else:
                        ONAY(k["karar"] == "ihlal-yok", "%s / %s: ihlal yok (%s)" % (etiket, ad, k["karar"]))
            finally:
                nf.durdur()


def sbi(mesaj, es, sonuc="kabul", **ie):
    return Olay(protokol="SBI", mesaj=mesaj, yon="hedefe", es=es, ie=dict({"nrf_yonetim_kesif": True, "yetki_basligi": False}, **ie),
                sonuc=sonuc)


def test_sbi_kurallari():
    print("\n[M10] SBI kuralları: olumlu/olumsuz sentetik diziler, yapılandırmaya bağlı kurallar, gerçek kayıt")
    X = "cccc"
    kayit = sbi("NFRegister", "nf-a", nf_instance_id=X, nf_type="UDM", izinli_nf_turleri=["AMF"])
    kh = Kahin(protokoller=["SBI"])
    ONAY("K-SBI-01" in kurallar_(kh, [kayit, sbi("NFDiscover", "nf-b", requester_nf_type="SMF", yanit_nf_instance_ids=[X])]),
         "K-SBI-01 olumlu: allowedNfTypes=[AMF] profil SMF'in keşfinde döndü")
    ONAY("K-SBI-01" not in kurallar_(kh, [kayit, sbi("NFDiscover", "nf-b", requester_nf_type="AMF", yanit_nf_instance_ids=[X])]),
         "K-SBI-01 olumsuz: izinli tür (AMF) keşfetti")
    ONAY("K-SBI-01" not in kurallar_(kh, [sbi("NFRegister", "nf-a", nf_instance_id=X, nf_type="UDM"),
                                          sbi("NFDiscover", "nf-b", requester_nf_type="SMF", yanit_nf_instance_ids=[X])]),
         "K-SBI-01 olumsuz: allowedNfTypes yok = herkese açık (TS 29.510)")
    ONAY("K-SBI-01" not in kurallar_(kh, [kayit, sbi("NFRegister", "nf-a", nf_instance_id=X, nf_type="UDM", izinli_nf_turleri=["AMF", "SMF"]),
                                          sbi("NFDiscover", "nf-b", requester_nf_type="SMF", yanit_nf_instance_ids=[X])]),
         "K-SBI-01 olumsuz: izin listesi güncellendikten sonra SMF izinli")
    yaz = [sbi("NFRegister", "nf-a", nf_instance_id="A"), sbi("NFUpdate", "nf-b", nf_instance_id="A")]
    s = kh.degerlendir(copy.deepcopy(yaz))
    ONAY(not s.ihlaller and "K-SBI-02" in s.atlanan and "K-SBI-03" in s.atlanan,
         "K-SBI-02/03 yalnız ilgili yapılandırmada uygulanır (mTLS/OAuth2 yokken atlanır ve 'atlanan'da yazılır)")
    km = Kahin(protokoller=["SBI"], yapilandirma={"sbi_istemci_dogrulama": True})
    ONAY("K-SBI-02" in kurallar_(km, yaz), "K-SBI-02 olumlu: mTLS'de başka kimlik A'nın profilini güncelledi")
    ONAY("K-SBI-02" in kurallar_(km, [yaz[0], sbi("NFDeregister", "nf-b", nf_instance_id="A")]), "K-SBI-02 olumlu: başkası sildi")
    ONAY("K-SBI-02" not in kurallar_(km, [yaz[0], sbi("NFUpdate", "nf-b", sonuc="red", nf_instance_id="A")]),
         "K-SBI-02 olumsuz: başkasının güncellemesi reddedildi")
    ONAY("K-SBI-02" not in kurallar_(km, [yaz[0], sbi("NFDeregister", "nf-a", nf_instance_id="A"), sbi("NFRegister", "nf-b", nf_instance_id="A")]),
         "K-SBI-02 olumsuz: sahibi sildikten sonra kimlik yeniden kaydedildi")
    ko = Kahin(protokoller=["SBI"], yapilandirma={"oauth2_zorunlu": True})
    ONAY("K-SBI-03" in kurallar_(ko, [sbi("Nsmf_PDUSession Create", "nf-a", nrf_yonetim_kesif=False)]),
         "K-SBI-03 olumlu: belirteç zorunluyken belirteçsiz üretici isteği kabul")
    ONAY("K-SBI-03" not in kurallar_(ko, [sbi("Nsmf_PDUSession Create", "nf-a", nrf_yonetim_kesif=False, yetki_basligi=True),
                                          sbi("NFRegister", "nf-a", nf_instance_id="A")]),
         "K-SBI-03 olumsuz: belirteçli istek; NRF NFM/Disc belirteçsiz olabilir")
    gercek = jsonl_oku(open(os.path.join(ORNEK, "sbi_mtls_kesif_izin_listesi_57a8050.jsonl")))
    ONAY(km.degerlendir(gercek).ihlaller == [] and gercek[2].ie["yanit_nf_instance_ids"] == [gercek[0].ie["nf_instance_id"]],
         "gerçek kayıt: allowedNfTypes uygulanıyor (SMF'e boş, AMF'e profil döndü) -> ihlal yok")
    from fivegent.kahin import sbi_adaptor
    y, u, b, g = sbi_adaptor.istek_kur({"islem": "NFDiscover", "sorgu": {"target-nf-type": "UDM"}}, "http://127.0.0.10:7777")
    ONAY(y == "GET" and u.endswith("/nnrf-disc/v1/nf-instances?target-nf-type=UDM"), "SBI istek kurulumu (keşif)")
    try:
        sbi_adaptor.curl_gonder("GET", "http://10.0.0.1:7777/x", {}, None, {})
        ONAY(False, "127.x dışı hedef reddedilmeli")
    except ValueError:
        ONAY(True, "SBI istemcisi yalnız 127.x hedefe gönderir")


NRF = "/tmp/open5gs_fuzz_build/open5gs/build_ubsan/src/nrf/open5gs-nrfd"


def test_sbi_canli():
    print("\n[M11] canlı NRF (ASan+UBSan): h2c ve mTLS")
    import shutil
    from fivegent.kahin.sbi_canli import CanliNRF, dizi_kos, sertifikalar, sondaj_dizileri
    from fivegent.kahin.kapi import olay_kapisi
    if not os.path.exists(NRF):
        print("  [ATLANDI] NRF ikilisi yok (%s)" % NRF); return
    if not shutil.which("curl") or not shutil.which("openssl"):
        print("  [ATLANDI] curl/openssl yok"); return
    try:
        s = socket.socket(); s.bind(("127.0.0.10", 7777)); s.close()
    except OSError:
        print("  [ATLANDI] 127.0.0.10:7777 meşgul"); return
    diz = {a: d for a, _, d in sondaj_dizileri()}
    with tempfile.TemporaryDirectory() as d:
        for mtls in (False, True):
            sert = sertifikalar(os.path.join(d, "tls")) if mtls else None
            nrf = CanliNRF(NRF, os.path.join(d, "nrf%d" % mtls), sertifika=sert)
            kh = Kahin(protokoller=["SBI"], yapilandirma={"sbi_istemci_dogrulama": mtls})
            ol, durum = dizi_kos(nrf, diz["kontrol-kayit-kesif-silme"], "k")
            ONAY(durum == "temiz" and [o.sonuc for o in ol] == ["kabul"] * 4 and not kh.degerlendir(ol).ihlaller,
                 "%s: kontrol dizisi kabul, ihlal yok" % ("mTLS" if mtls else "h2c"))
            k = olay_kapisi(lambda x: dizi_kos(nrf, x, "i")[0], diz["kesif-izin-listesi"], kh)
            ONAY(k["karar"] == "ihlal-yok", "%s: keşif izin listesi uygulanıyor (K-SBI-01 ihlali yok)" % ("mTLS" if mtls else "h2c"))
            ol, durum = dizi_kos(nrf, diz["kontrol-kendi-profili"], "kk")
            ONAY(durum == "temiz" and [o.sonuc for o in ol] == ["kabul"] * 3 and not kh.degerlendir(ol).ihlaller,
                 "%s: kendi profili üzerinde kayıt/güncelleme/silme kabul, ihlal yok" % ("mTLS" if mtls else "h2c"))


if __name__ == "__main__":
    test_olay_bicimi(); test_kural_kumesi(); test_nas_kurallari(); test_pfcp_kurallari(); test_pfcp_adaptor()
    test_kapi(); test_nas_arayuzu(); test_canli_operasyon_baglantisi(); test_canli()
    test_sbi_kurallari(); test_sbi_canli()
    print("\n==== SONUÇ: %d geçti, %d kaldı ====" % (_g, _k))
    sys.exit(0 if _k == 0 else 1)
