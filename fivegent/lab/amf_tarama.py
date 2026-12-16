#!/usr/bin/env python3
"""Kural tabanlı DURUMLU NGAP/NAS-5GS taraması (modelsiz) — canlı Open5GS AMF.

Geçerli kayıt akışının (NG Setup -> Initial UE [Registration Request] -> Authentication Response -> Security Mode
Complete -> Initial Context Setup Response -> Registration Complete -> Deregistration -> UE Context Release Complete)
her adımında şu dizi sınıfları denenir:
  durum   : sıra dışı / eksik / yeniden oynatılmış iletiler, kimlik çakışması, dernek kopması, sıfırlama (elle adlı)
  ngap    : NGAP kap düzeyi IE mutasyonları (desenler.py'deki PFCP TLV sınıflarının NGAP karşılığı): IE sil, çoğalt,
            değer boş / yarım / uzatılmış / 0xff, uzunluk belirleyicisini boz, kritiklik, bilinmeyen IE ekle, sıra ters,
            IE sayısını boz, ileti kesme
  nas     : NAS IE mutasyonları (aynı sınıflar) + ileti türü bozma + kesme; korumalı iletide MAC bozulmuş metin
            üzerinden yeniden hesaplanır (bütünlük denetimini geçer, çözücüye ulaşır)
  ek-ie   : hedef sürümün lib/nas/5gs/message.h dosyasından okunan, şablonda OLMAYAN isteğe bağlı IE'ler (boş, 1 bayt,
            en büyük gövde) — desenler.py 'eksik-govde' sınıfının NAS karşılığı
Mutasyonlu adımı akışın geri kalanı izler (hatalar çoğu zaman sonraki işleyicide tetiklenir).

Çökme/kilitlenme olursa aynı dizi TAZE süreçte yeniden oynatılır (canlı K1); ayrıntılı kapılar `amf_kapilar.py`.
Her dizinin gönderilen/alınan iletileri `iz.jsonl`'a (protokol, ileti, IE'ler, UE kimliği, yön, zaman) yazılır.
Ham çökme girdisi depoya girmez; dizi tanımı (JSON) yeterlidir.
"""
import argparse
import copy
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import amf_lab, nas5g, ngap   # noqa: E402

YASAM = amf_lab.YASAM


def _al(*idx):
    return [copy.deepcopy(YASAM[i]) for i in idx]


def durum_dizileri():
    ng, iue, kd, gm, ics, kt, ks, bt = range(8)
    A = _al
    tam = A(ng, iue, kd, gm, ics, kt)
    return [
        ("ngsetupsiz-initial-ue", A(iue, kd, gm)),
        ("cift-ng-setup", A(ng, ng, iue, kd, gm, ics, kt, ks, bt)),
        ("ran-yapilandirma-ngsetupsuz", [{"ileti": "ran_yapilandirma"}] + A(ng, iue)),
        ("kd-oncesi-gm-tamam", A(ng, iue, gm, kd)),
        ("kd-atla-kayit-tamam", A(ng, iue, kt, ks)),
        ("kd-yaniti-tekrar", A(ng, iue, kd) + [{"ileti": "ul_nas", "tekrar": 2}] + A(gm, ics, kt)),
        ("kd-yaniti-cift-uretim", A(ng, iue, kd, kd, gm)),
        ("gm-tamam-tekrar", A(ng, iue, kd, gm) + [{"ileti": "ul_nas", "tekrar": 3}] + A(ics, kt)),
        ("gm-tamam-iki-kez", A(ng, iue, kd, gm, gm, ics, kt)),
        ("ics-yanit-erken", A(ng, iue, ics, kd, gm)),
        ("ics-yanit-cift", A(ng, iue, kd, gm, ics, ics, kt)),
        ("ics-hata", A(ng, iue, kd, gm) + [{"ileti": "ics_hata"}] + A(kt, ks)),
        ("baglam-birak-tamam-erken", A(ng, iue, bt, kd, gm)),
        ("baglam-birak-tamam-cift", tam + A(ks, bt, bt)),
        ("baglam-birak-iste-kd-sirasinda", A(ng, iue) + [{"ileti": "baglam_birak_iste"}] + A(kd, gm, bt)),
        ("baglam-birak-iste-kayitli", tam + [{"ileti": "baglam_birak_iste"}] + A(bt) + [{"ileti": "ul_nas", "nas": "kayit_tamam"}]),
        ("bilinmeyen-amf-ue-id", A(ng, iue) + [dict(YASAM[kd], parametre={"amf_ue_id": 4242})] + A(gm)),
        ("amf-ue-id-en-buyuk", A(ng, iue) + [dict(YASAM[kd], parametre={"amf_ue_id": (1 << 40) - 1})] + A(gm)),
        ("ran-ue-id-cakisma", A(ng, iue) + [dict(YASAM[iue], ue=1, parametre={"ran_ue_id": 1000})] + A(kd, gm)),
        ("ran-ue-id-en-buyuk", A(ng) + [dict(YASAM[iue], parametre={"ran_ue_id": (1 << 32) - 1})] + A(kd, gm, ics, kt)),
        ("ayni-ue-iki-gnb", A(ng, iue, kd, gm) + [dict(YASAM[ng], gnb=1), dict(YASAM[iue], gnb=1)] + A(kd, gm, ics, kt)),
        ("ayni-ue-iki-gnb-ul", A(ng, iue, kd) + [dict(YASAM[ng], gnb=1), dict(YASAM[gm], gnb=1)] + A(ics, kt)),
        ("sctp-abort-kd-sonrasi", A(ng, iue, kd) + [{"ileti": "sctp_abort"}] + A(ng, gm, ics, kt)),
        ("sctp-kapat-kayitli", tam + [{"ileti": "sctp_kapat"}] + A(ng) + [{"ileti": "ul_nas", "nas": "kayit_silme"}]),
        ("sctp-abort-ics-beklerken", A(ng, iue, kd, gm) + [{"ileti": "sctp_abort"}, {"ileti": "bekle", "bekle": 1}] + A(ng, iue, kd)),
        ("ng-reset-kd-sirasinda", A(ng, iue) + [{"ileti": "ng_reset"}] + A(kd, gm)),
        ("ng-reset-kayitli", tam + [{"ileti": "ng_reset"}] + A(ks, bt)),
        ("ng-reset-kismi", A(ng, iue, kd) + [{"ileti": "ng_reset", "parametre": {"kismi": True}}] + A(gm, ics)),
        ("ng-reset-kismi-yanlis-id", A(ng, iue, kd) + [{"ileti": "ng_reset", "parametre": {"kismi": True, "amf_ue_id": 77,
                                                                                            "ran_ue_id": 1000}}] + A(gm)),
        ("hata-bildir-kd", A(ng, iue) + [{"ileti": "hata_bildir"}] + A(kd, gm)),
        ("hata-bildir-yalniz-ran", A(ng, iue, kd) + [{"ileti": "hata_bildir", "parametre": {"amf": False}}] + A(gm)),
        ("kayit-silme-kd-sirasinda", A(ng, iue, ks, kd)),
        ("kayit-silme-gm-oncesi", A(ng, iue, kd, ks, gm)),
        ("kayit-silme-cift", tam + A(ks, ks, bt)),
        ("kayit-silme-kapanis", tam + [dict(YASAM[ks], parametre={"kapanis": True})] + A(bt)),
        ("duz-nas-guvenlik-sonrasi", A(ng, iue, kd, gm, ics) + [dict(YASAM[kt], koruma="duz")] + A(ks)),
        ("mac-boz-gm-tamam", A(ng, iue, kd) + [dict(YASAM[gm], koruma="mac_boz")] + A(ics, kt)),
        ("mac-boz-kayit-tamam", A(ng, iue, kd, gm, ics) + [dict(YASAM[kt], koruma="mac_boz")] + A(ks)),
        ("sayac-tekrar", A(ng, iue, kd, gm, ics) + [dict(YASAM[kt], sayac=0)] + A(ks)),
        ("sayac-ileri", A(ng, iue, kd, gm, ics) + [dict(YASAM[kt], sayac=300)] + A(ks)),
        ("sht-yalniz-butunluk", A(ng, iue, kd, gm, ics) + [dict(YASAM[kt], sht=1)] + A(ks)),
        ("sht-gecersiz", A(ng, iue, kd, gm, ics) + [dict(YASAM[kt], sht=0xF)] + A(ks)),
        ("kd-hatasi-esz", A(ng, iue) + [{"ileti": "ul_nas", "nas": "kd_hatasi", "parametre": {"neden": 21, "auts": "00" * 14}}] + A(kd)),
        ("kd-hatasi-mac", A(ng, iue) + [{"ileti": "ul_nas", "nas": "kd_hatasi", "parametre": {"neden": 20}}] + A(kd)),
        ("kd-hatasi-auts-kisa", A(ng, iue) + [{"ileti": "ul_nas", "nas": "kd_hatasi", "parametre": {"neden": 21, "auts": "00"}}]),
        ("gm-red", A(ng, iue, kd) + [{"ileti": "ul_nas", "nas": "gm_red"}] + A(gm, ics)),
        ("pdu-oturum-smf-yok", tam + [{"ileti": "ul_nas", "nas": "ul_nas_pdu"}, {"ileti": "bekle", "bekle": 2}] + A(ks)),
        ("pdu-oturum-kayitsiz", A(ng, iue) + [{"ileti": "ul_nas", "nas": "ul_nas_pdu"}]),
        ("hizmet-istegi-kayitsiz", A(ng) + [{"ileti": "initial_ue", "nas": "hizmet_istegi"}]),
        ("hizmet-istegi-kayitli", tam + [{"ileti": "baglam_birak_iste"}] + A(bt) +
         [{"ileti": "initial_ue", "nas": "hizmet_istegi", "parametre": {"ran_ue_id": 1500}}]),
        ("guti-ile-kayit-bilinmeyen", A(ng) + [{"ileti": "initial_ue", "nas": "kayit_istegi_guti"}]),
        ("guti-ile-yeniden-kayit", tam + [{"ileti": "ul_nas", "nas": "kayit_istegi_guti", "parametre": {"kayit_turu": 3}}] + A(kt)),
        ("kayit-istegi-kd-sirasinda", A(ng, iue) + [{"ileti": "ul_nas", "nas": "kayit_istegi"}] + A(kd, gm)),
        ("ikinci-initial-ue-ayni-ue", A(ng, iue, kd) + [dict(YASAM[iue], parametre={"ran_ue_id": 1001})] + A(kd, gm)),
        ("nas-iletilemedi", A(ng, iue) + [{"ileti": "nas_iletilemedi", "nas": "kd_yaniti"}] + A(kd, gm)),
        ("radyo-yetenek-baglamsiz", A(ng) + [{"ileti": "radyo_yetenek", "ue": 0}] + A(iue)),
        ("radyo-yetenek-kayitli", tam + [{"ileti": "radyo_yetenek"}] + A(ks)),
        ("pdu-kurulum-yanit-istenmemis", tam + [{"ileti": "pdu_kurulum_yanit"}] + A(ks)),
        ("kimlik-yaniti-istenmemis", A(ng, iue) + [{"ileti": "ul_nas", "nas": "kimlik_yaniti"}] + A(kd)),
        ("ue-kayitsil-kabul-istenmemis", tam + [{"ileti": "ul_nas", "nas": "ue_kayitsil_kabul"}] + A(ks)),
        ("yap-tamam-erken", A(ng, iue) + [{"ileti": "ul_nas", "nas": "yap_tamam"}] + A(kd, gm)),
        ("gmm-durum-kd-sirasinda", A(ng, iue) + [{"ileti": "ul_nas", "nas": "gmm_durum"}] + A(kd, gm, ics, kt)),
        ("dort-ue-ic-ice", A(ng) + [dict(YASAM[iue], ue=u) for u in range(4)] + [dict(YASAM[kd], ue=u) for u in range(4)]
         + [dict(YASAM[gm], ue=u) for u in range(4)] + [dict(YASAM[ics], ue=u) for u in range(4)]),
        ("initial-ue-kayit-tamam", A(ng) + [{"ileti": "initial_ue", "nas": "kayit_tamam"}]),
        ("initial-ue-gm-tamam", A(ng) + [{"ileti": "initial_ue", "nas": "gm_tamam"}]),
        ("initial-ue-kayit-silme", A(ng) + [{"ileti": "initial_ue", "nas": "kayit_silme"}]),
        ("initial-ue-ul-nas-pdu", A(ng) + [{"ileti": "initial_ue", "nas": "ul_nas_pdu"}]),
        ("baglam-degistir-yanit-istenmemis", tam + [{"ileti": "baglam_degistir_yanit"}] + A(ks)),
        ("baglam-degistir-hata-istenmemis", tam + [{"ileti": "baglam_degistir_hata"}] + A(ks)),
        ("ho-gerekli-hedef-yok", tam + [{"ileti": "ho_gerekli"}, {"ileti": "bekle", "bekle": 1}] + A(ks)),
        ("ho-gerekli-hedef-var", tam + [dict(YASAM[ng], gnb=1), {"ileti": "ho_gerekli"}, {"ileti": "bekle", "bekle": 1}] + A(ks, bt)),
        ("ho-gerekli-sonra-iptal", tam + [dict(YASAM[ng], gnb=1), {"ileti": "ho_gerekli"}, {"ileti": "ho_iptal"}] + A(ks)),
        ("ho-gerekli-iki-kez", tam + [dict(YASAM[ng], gnb=1), {"ileti": "ho_gerekli"}, {"ileti": "ho_gerekli"}] + A(ks)),
        ("ho-gerekli-sctp-abort", tam + [dict(YASAM[ng], gnb=1), {"ileti": "ho_gerekli"}, {"ileti": "sctp_abort", "gnb": 1},
                                         {"ileti": "bekle", "bekle": 1}] + A(ks)),
        ("ho-iptal-hosuz", tam + [{"ileti": "ho_iptal"}] + A(ks)),
        ("ho-bildir-hosuz", tam + [{"ileti": "ho_bildir"}] + A(ks)),
        ("ho-bildir-hedef-gnb", tam + [dict(YASAM[ng], gnb=1), {"ileti": "ho_gerekli"}, {"ileti": "ho_bildir", "gnb": 1}] + A(ks)),
        ("ho-gerekli-kayitsiz", A(ng, iue) + [{"ileti": "ho_gerekli"}] + A(kd)),
        ("yol-degistir-kayitli", tam + [dict(YASAM[ng], gnb=1), {"ileti": "yol_degistir", "gnb": 1, "parametre": {"ran_ue_id": 2000}},
                                        {"ileti": "ul_nas", "gnb": 1, "nas": "kayit_silme", "parametre": {"ran_ue_id": 2000}}]),
        ("yol-degistir-bilinmeyen", A(ng) + [{"ileti": "yol_degistir", "parametre": {"amf_ue_id": 999, "ran_ue_id": 7}}]),
        ("yol-degistir-ayni-gnb", tam + [{"ileti": "yol_degistir", "parametre": {"ran_ue_id": 1000}}] + A(ks)),
        ("yol-degistir-kd-sirasinda", A(ng, iue) + [dict(YASAM[ng], gnb=1), {"ileti": "yol_degistir", "gnb": 1}] + A(kd)),
        ("pdu-birak-yanit-istenmemis", tam + [{"ileti": "pdu_birak_yanit"}] + A(ks)),
        ("pdu-degistir-yanit-istenmemis", tam + [{"ileti": "pdu_degistir_yanit"}] + A(ks)),
        ("konum-raporu", tam + [{"ileti": "konum_raporu"}] + A(ks)),
        ("konum-raporu-baglamsiz", A(ng) + [{"ileti": "konum_raporu", "parametre": {"amf_ue_id": 3, "ran_ue_id": 3}}]),
        ("amf-yapilandirma-onay-istenmemis", A(ng) + [{"ileti": "amf_yapilandirma_onay"}] + A(iue)),
        ("ran-yapilandirma-aktar", A(ng) + [{"ileti": "ran_yapilandirma_aktar"}] + A(iue)),
        ("ran-yapilandirma-guncelle", A(ng) + [{"ileti": "ran_yapilandirma"}] + A(iue, kd)),
    ]


# ---------------------------------------------------------------------------- NGAP kap mutasyonları
def ngap_mutasyonlari(kap):
    out = []
    for x in kap["ies"]:
        iid, d = x["id"], x["deger"]
        ad = ngap.ID_AD.get(iid, str(iid))
        out += [("ie_sil", ad, [{"islem": "ie_sil", "id": iid}]),
                ("cogalt", ad, [{"islem": "cogalt", "id": iid}]),
                ("ie_deger=0B", ad, [{"islem": "ie_deger", "id": iid, "hex": ""}]),
                ("ie_deger=ff", ad, [{"islem": "ie_deger", "id": iid, "hex": "ff" * max(1, len(d))}]),
                ("ie_deger+8", ad, [{"islem": "ie_deger", "id": iid, "hex": (d + b"\xff" * 8).hex()}]),
                ("uzunluk+1", ad, [{"islem": "uzunluk_boz", "id": iid, "uzunluk": len(d) + 1}]),
                ("uzunluk=0", ad, [{"islem": "uzunluk_boz", "id": iid, "uzunluk": 0}]),
                ("kritiklik=3", ad, [{"islem": "kritiklik", "id": iid, "deger": 3}]),
                ("ilk-bayt=ff", ad, [{"islem": "ie_bayt", "id": iid, "konum": 0, "deger": 0xFF}])]
        if len(d) > 1:
            out.append(("ie_deger=yarim", ad, [{"islem": "ie_deger", "id": iid, "hex": d[:len(d) // 2].hex()}]))
            out.append(("son-bayt=ff", ad, [{"islem": "ie_bayt", "id": iid, "konum": len(d) - 1, "deger": 0xFF}]))
    out += [("sira_ters", "*", [{"islem": "sira_ters"}]),
            ("sayi+1", "*", [{"islem": "sayi_boz", "sayi": len(kap["ies"]) + 1}]),
            ("sayi=0", "*", [{"islem": "sayi_boz", "sayi": 0}]),
            ("ek-bit", "*", [{"islem": "ek_bit"}]),
            ("bilinmeyen-ie-reject", "*", [{"islem": "ie_ekle", "id": 0xFFFF, "kritiklik": 0, "hex": "00"}]),
            ("ue-ngap-ids-ekle", "*", [{"islem": "ie_ekle", "id": 114, "kritiklik": 0, "hex": "ffff"}]),
            ("govde-uzunluk-1", "*", [{"islem": "govde_uzunluk", "uzunluk": max(0, len(ngap.kap_kodla(kap)) - 5)}]),
            ("secim=3", "*", [{"islem": "secim_boz", "secim": 3}])]
    return out


# ---------------------------------------------------------------------------- NAS mutasyonları
def nas_mutasyonlari(ileti):
    out = []
    for x in ileti["ies"]:
        d, ad = x["deger"], x["ad"]
        out += [("ie_sil", ad, [{"islem": "ie_sil", "ad": ad}]),
                ("cogalt", ad, [{"islem": "cogalt", "ad": ad}]),
                ("ie_deger=ff", ad, [{"islem": "ie_deger", "ad": ad, "hex": "ff" * max(1, len(d))}])]
        if x["bicim"] in ("LV", "LV-E", "TLV", "TLV-E"):
            out += [("ie_deger=0B", ad, [{"islem": "ie_deger", "ad": ad, "hex": ""}]),
                    ("ie_deger+8", ad, [{"islem": "ie_deger", "ad": ad, "hex": (d + b"\xff" * 8).hex()}]),
                    ("uzunluk+1", ad, [{"islem": "uzunluk_boz", "ad": ad, "uzunluk": len(d) + 1}]),
                    ("uzunluk=0", ad, [{"islem": "uzunluk_boz", "ad": ad, "uzunluk": 0}]),
                    ("uzunluk=enbuyuk", ad, [{"islem": "uzunluk_boz", "ad": ad,
                                               "uzunluk": 0xFFFF if x["bicim"].endswith("-E") else 0xFF}])]
            buyuk = 1200 if x["bicim"].endswith("-E") else 255
            out.append(("ie_deger=%dB" % buyuk, ad, [{"islem": "ie_deger", "ad": ad, "hex": "a5" * buyuk}]))
            if len(d) > 1:
                out.append(("ie_deger=yarim", ad, [{"islem": "ie_deger", "ad": ad, "hex": d[:len(d) // 2].hex()}]))
    out += [("tur=ff", "*", [{"islem": "tur_boz", "tur": 0xFF}]),
            ("tur=5gsm", "*", [{"islem": "tur_boz", "tur": 0xC1}]),
            ("sira_ters", "*", [{"islem": "sira_ters"}]),
            ("bilinmeyen-tlv", "*", [{"islem": "ie_ekle", "iei": 0x7F, "bicim": "TLV-E", "hex": "00" * 4}])]
    return out


# ---------------------------------------------------------------------------- hedef sürümden isteğe bağlı NAS IE'leri
_NAS_ILETI = {"kayit_istegi": "REGISTRATION_REQUEST", "gm_tamam": "SECURITY_MODE_COMPLETE",
              "kayit_silme": "DEREGISTRATION_REQUEST_FROM_UE", "kd_yaniti": "AUTHENTICATION_RESPONSE",
              "kayit_tamam": "REGISTRATION_COMPLETE"}


def ek_ie_tablosu(kaynak):
    """lib/nas/5gs/message.h -> {OPEN5GS_ILETI: [(ad, iei)]}: hedef sürümün çözücüsünün tanıdığı isteğe bağlı IE'ler."""
    metin = open(os.path.join(kaynak, "lib", "nas", "5gs", "message.h"), errors="replace").read()
    out = {}
    for ileti in _NAS_ILETI.values():
        for ad, iei in re.findall(r"#define OGS_NAS_5GS_%s_(\w+)_TYPE\s+0x([0-9A-Fa-f]{2})" % ileti, metin):
            out.setdefault(ileti, []).append((ad.lower(), int(iei, 16)))
    return out


def ek_ie_mutasyonlari(iei_listesi, mevcut):
    out = []
    for ad, iei in iei_listesi:
        if iei in mevcut:
            continue
        if iei >= 0x80 and iei & 0x0F == 0:          # yarım baytlık TV1
            for v in (0x0, 0x7, 0xF):
                out.append(("ek-ie", ad, [{"islem": "ie_ekle", "bicim": "TV1", "iei": iei >> 4, "hex": "%02x" % v}]))
            continue
        bicim = "TLV-E" if 0x70 <= iei <= 0x7F else "TLV"
        en = 1500 if bicim == "TLV-E" else 255
        for g in ("", "00", "ff" * en):
            out.append(("ek-ie=%dB" % (len(g) // 2), ad, [{"islem": "ie_ekle", "bicim": bicim, "iei": iei, "hex": g}]))
    return out


def _nas_ileti_ornegi(adim):
    ist = amf_lab.Istemci.__new__(amf_lab.Istemci)
    u = amf_lab.UE(0)
    u.aka = {"res_star": b"\x00" * 16}
    return amf_lab.Istemci.nas_uret(ist, u, adim["nas"], adim.get("parametre") or {})


EK_ILETILER = ("radyo_yetenek", "baglam_degistir_yanit", "baglam_degistir_hata", "ho_gerekli", "ho_iptal", "ho_bildir",
               "yol_degistir", "pdu_birak_yanit", "pdu_degistir_yanit", "konum_raporu", "pdu_kurulum_yanit", "baglam_birak_iste",
               "ran_yapilandirma", "ng_reset", "hata_bildir")
_EK_OPS = ("ie_sil", "cogalt", "ie_deger=0B", "ie_deger=ff", "uzunluk+1", "ie_deger=yarim")


def ngap_ek_dizileri():
    """Kayıtlı UE bağlamında, geçerli akışta OLMAYAN NGAP iletilerine IE mutasyonları (handover, bağlam değiştirme...)."""
    out = []
    ist = amf_lab.Istemci.__new__(amf_lab.Istemci)
    u = amf_lab.UE(0)
    u.amf_ue_id = 1
    on = [copy.deepcopy(YASAM[i]) for i in range(6)]
    for ad in EK_ILETILER:
        on2 = on + ([dict(YASAM[0], gnb=1)] if ad in ("ho_gerekli", "yol_degistir") else [])
        kap = ngap.kap_coz(amf_lab.Istemci.ngap_bayt(ist, {"ileti": ad}, u, None))
        for tur, ie_ad, mut in ngap_mutasyonlari(kap):
            if tur not in _EK_OPS and ie_ad != "*":
                continue
            out.append(("ngap-ek|%s:%s:%s" % (ad, ie_ad, tur), on2 + [{"ileti": ad, "mutasyon": mut}, {"ileti": "bekle", "bekle": 0.5},
                                                                       copy.deepcopy(YASAM[6])]))
    return out


YASAM_PDU = amf_lab.YASAM_PDU
_PDU_ISTEK, _PDU_YANIT = 6, 7          # YASAM_PDU içindeki adım sıraları


_BILESEN = {"hepsi": (0x01, b""), "ipv4-uzak": (0x10, b"\x0a\x00\x00\x01\xff\xff\xff\x00"),
            "ipv4-yerel": (0x11, b"\x0a\x2d\x00\x02\xff\xff\xff\xff"),
            "ipv6-uzak": (0x21, bytes(16) + b"\x40"), "ipv6-yerel": (0x23, bytes(16) + b"\x40"),
            "protokol": (0x30, b"\x11"), "yerel-port": (0x40, b"\x00\x35"), "yerel-port-aralik": (0x41, b"\x00\x01\xff\xff"),
            "uzak-port": (0x50, b"\x01\xbb"), "uzak-port-aralik": (0x51, b"\xff\xff\x00\x01"),
            "spi": (0x60, b"\x00\x00\x00\x01"), "tos": (0x70, b"\x10\xfc"), "akis-etiketi": (0x80, b"\x0f\xff\xff"),
            "hedef-mac": (0x81, b"\x00\x11\x22\x33\x44\x55"), "ctag": (0x83, b"\x0f\xff"), "ethertype": (0x85, b"\x08\x00"),
            "bilinmeyen": (0xFF, b"\x00")}


def qos_dizileri(on_k, son_k):
    """UE'nin PDU Session Modification Request'i ile SMF'nin QoS kuralı (TS 24.501 9.11.4.13) ve QoS akış tanımı
    (9.11.4.12) çözücüleri. Geçerli taban: yeni kural, tek 'hepsi eşleşir' filtresi, QFI 1 (varsayılan akış)."""
    K, A = nas5g.qos_kurali, nas5g.qos_akis_tanimi

    def deg(kural=None, akis=None, pti=3):
        p = {"gsm": "degistirme_istegi", "pti": pti}
        if kural is not None:
            p["qos_kural_hex"] = kural.hex()
        if akis is not None:
            p["qos_akis_hex"] = akis.hex()
        return {"ileti": "ul_nas", "nas": "ul_nas_gsm", "parametre": p, "bekle": 2}

    yanit = {"ileti": "pdu_degistir_yanit", "bekle": 1}
    out = []

    def ekle(ad, adimlar):
        out.append(("pdu|qos:" + ad, copy.deepcopy(on_k + adimlar + son_k)))

    def kural(ad, k):
        ekle("kural:" + ad, [deg(kural=k), yanit])

    def akis(ad, a, k=None):
        ekle("akis:" + ad, [deg(kural=k, akis=a), yanit])

    for op in range(8):
        kural("islem-%d" % op, K(qri=2, islem=op))
    kural("filtre-sayisi-15-bir-filtre", K(qri=2, filtre_sayisi=15))
    kural("filtre-sayisi-0-olustur", K(qri=2, filtreler=()))
    kural("filtre-16", K(qri=2, filtreler=tuple((3, i & 0xF, b"\x01") for i in range(16)), filtre_sayisi=0))
    kural("filtre-15-ayni-kimlik", K(qri=2, filtreler=tuple((3, 1, b"\x01") for _ in range(15))))
    kural("uzunluk-0", K(qri=2, uzunluk=0))
    kural("uzunluk-1", K(qri=2, uzunluk=1))
    kural("uzunluk-eksik", K(qri=2, uzunluk=4))
    kural("uzunluk-ffff", K(qri=2, uzunluk=0xFFFF))
    kural("filtre-icerik-0", K(qri=2, filtreler=((3, 1, b""),)))
    kural("filtre-icerik-uzunlugu-fazla", K(qri=2)[:5] + b"\x31\xff\x01" + b"\x20\x01")
    for ad, (tur, deger) in _BILESEN.items():
        kural("bilesen-" + ad, K(qri=2, qfi=1, filtreler=((3, 1, bytes([tur]) + deger),)))
        if deger:
            kural("bilesen-kisa-" + ad, K(qri=2, filtreler=((3, 1, bytes([tur]) + deger[:1]),)))
    # Varsayılan kural (QRI 1 = QFI 1) üzerinde filtre değiştirme: işleyiciyi geçip paket filtresi yeniden kurulumuna ve
    # PFCP güncellemesine ulaşır (QRI 2 kuralları 'QoS akışı yok' diye erken reddedilir).
    for op in (1, 3, 4, 5):
        for ad, (tur, deger) in _BILESEN.items():
            kural("varsayilan-%d-%s" % (op, ad), K(qri=1, islem=op, filtreler=((3 if op != 5 else 0, 2, bytes([tur]) + deger),)))
    kural("varsayilan-4-filtre-15", K(qri=1, islem=4, filtreler=tuple((i % 4, i, b"\x30\x11") for i in range(15))))
    kural("varsayilan-3-filtre-15-iki-kez", K(qri=1, islem=3, filtreler=tuple((3, i, b"\x01") for i in range(15))) * 2)
    kural("bilesen-hepsi-zinciri", K(qri=2, filtreler=((3, 1, b"".join(bytes([t]) + d for t, d in _BILESEN.values()
                                                                        if t != 0xFF)),)))
    kural("bilesen-200-tekrar", K(qri=2, filtreler=((3, 1, b"\x01" * 200),)))
    kural("bilesen-yarim-zincir", K(qri=2, filtreler=((3, 1, b"\x30\x11\x10\x0a"),)))
    kural("qri-0", K(qri=0))
    kural("qri-255", K(qri=255))
    kural("qfi-0", K(qri=2, qfi=0))
    kural("qfi-63", K(qri=2, qfi=63))
    kural("dqr-1", K(qri=2, dqr=1))
    kural("varsayilan-kurali-sil", K(qri=1, islem=2, filtreler=()))
    kural("sil-filtreli", K(qri=1, islem=2))
    kural("filtre-sil-olmayan", K(qri=1, islem=5, filtreler=((0, 9, b""),)))
    kural("filtre-ekle-varsayilan", K(qri=1, islem=3))
    kural("iki-kural-ayni-qri", K(qri=2) + K(qri=2))
    kural("40-kural", b"".join(K(qri=i) for i in range(2, 42)))
    kural("kural-sonunda-artik", K(qri=2) + b"\x05")
    for op in range(8):
        akis("islem-%d" % op, A(qfi=1, islem=op))
    akis("e0-parametreli", A(qfi=1, e=0))
    akis("parametre-sayisi-63", A(qfi=1, sayi=63))
    akis("parametre-uzunlugu-fazla", A(qfi=1)[:3] + b"\x01\xff\x09")
    for pid in range(1, 9):
        for icerik in (b"", b"\x01", b"\xff" * 3, b"\xff" * 255):
            akis("param-%d-uzunluk-%d" % (pid, len(icerik)), A(qfi=1, parametreler=((pid, icerik),)))
    for birim in (0, 1, 6, 11, 21, 25, 26, 0xFF):
        akis("gbr-birim-%d" % birim, A(qfi=2, parametreler=((1, b"\x01"), (2, bytes([birim, 0xFF, 0xFF])),
                                                            (3, bytes([birim, 0xFF, 0xFF])), (4, bytes([birim, 0xFF, 0xFF])),
                                                            (5, bytes([birim, 0xFF, 0xFF])))), K(qri=2, qfi=2))
    akis("varsayilan-akisi-sil", A(qfi=1, islem=2, parametreler=(), e=0))
    akis("qfi-0", A(qfi=0))
    akis("qfi-63", A(qfi=63), K(qri=2, qfi=63))
    akis("iki-akis-ayni-qfi", A(qfi=2) + A(qfi=2), K(qri=2, qfi=2))
    akis("akis-sonunda-artik", A(qfi=1) + b"\x01")
    # durum: art arda yeni akış + kural (havuz tükenmesi), değiştirme yanıtı gelmeden ikinci istek, aynı PTI
    ekle("durum:28-yeni-akis", [deg(kural=K(qri=q, qfi=q), akis=A(qfi=q), pti=3 + q % 200) for q in range(2, 30)] + [yanit])
    ekle("durum:yanitsiz-ikinci-istek", [deg(kural=K(qri=2, qfi=1)), deg(kural=K(qri=3, qfi=1), pti=4), yanit])
    ekle("durum:ayni-pti-iki-istek", [deg(kural=K(qri=2)), deg(kural=K(qri=3)), yanit, yanit])
    ekle("durum:olustur-sonra-sil-sonra-sil", [deg(kural=K(qri=2)), yanit, deg(kural=K(qri=2, islem=2, filtreler=()), pti=4),
                                               yanit, deg(kural=K(qri=2, islem=2, filtreler=()), pti=5), yanit])
    ekle("durum:degistir-sonra-birak", [deg(kural=K(qri=2)), {"ileti": "ul_nas", "nas": "ul_nas_gsm",
                                                              "parametre": {"gsm": "birakma_istegi", "pti": 9}, "bekle": 2}])
    return out


def pdu_dizileri():
    """PDU oturum kurma yüzeyi (AmfLab(pdu=True) ister: SMF + sahte UPF). Kayıttan SONRA:
    iç 5GSM iletisine IE mutasyonları + kesme, UL NAS Transport sarmalayıcısına PDU'ya özgü değerler,
    PDUSessionResourceSetupResponse'a NGAP IE mutasyonları ve bozuk aktarım kabı, sıra/tekrar durumları."""
    out = []
    taban = YASAM_PDU

    def kopya(i, **ek):
        d = copy.deepcopy(taban)
        d[i].update(ek)
        return d

    def param(**p):
        d = copy.deepcopy(taban)
        d[_PDU_ISTEK]["parametre"] = dict(d[_PDU_ISTEK].get("parametre") or {}, **p)
        return d

    gsm = nas5g.pdu_session_establishment_request(1, 1)
    for tur, ie_ad, mut in nas_mutasyonlari(gsm):
        out.append(("pdu|5gsm:%s:%s" % (ie_ad, tur), param(gsm_mutasyon=mut)))
    duz = nas5g.kodla(gsm)
    for k in sorted({1, 2, 3, 4, len(duz) // 2, len(duz) - 1}):
        if 0 < k < len(duz):
            out.append(("pdu|5gsm:kes@%d" % k, param(gsm_kes=k)))
    for ad, p in (("psi-0", {"psi": 0}), ("psi-15", {"psi": 15}), ("psi-16", {"psi": 16}), ("psi-255", {"psi": 255}),
                  ("psi-ic-dis-farkli", {"psi": 1, "gsm_psi": 5}), ("pti-0", {"pti": 0}), ("pti-255", {"pti": 255}),
                  ("istek-turu-0", {"istek_turu": 0}), ("istek-turu-7", {"istek_turu": 7}),
                  ("istek-turu-mevcut-oturum", {"istek_turu": 2}), ("istek-turu-acil", {"istek_turu": 3}),
                  ("dnn-bilinmeyen", {"dnn": "yok.dnn"}), ("dnn-bos", {"dnn": ""}), ("dnn-uzun", {"dnn": "a" * 100}),
                  ("dnn-yok", {"dnn": None}), ("snssai-yok", {"sst": None}), ("snssai-desteklenmeyen", {"sst": 200}),
                  ("kap-turu-0", {"kap_turu": 0}), ("kap-turu-sms", {"kap_turu": 2}), ("kap-turu-15", {"kap_turu": 15}),
                  ("gsm-bos", {"gsm_hex": ""}), ("gsm-yalniz-epd", {"gsm_hex": "2e"}),
                  ("gsm-yanlis-epd", {"gsm_hex": "7e0101c1ffff91"}), ("gsm-bilinmeyen-tur", {"gsm_hex": "2e0101ffffff91"})):
        out.append(("pdu|deger:" + ad, param(**p)))
    ist = amf_lab.Istemci.__new__(amf_lab.Istemci)
    u = amf_lab.UE(0)
    u.amf_ue_id = 1
    kap = ngap.kap_coz(amf_lab.Istemci.ngap_bayt(ist, taban[_PDU_YANIT], u, None))
    for tur, ie_ad, mut in ngap_mutasyonlari(kap):
        out.append(("pdu|kurulum-yanit:%s:%s" % (ie_ad, tur), kopya(_PDU_YANIT, mutasyon=mut)))
    for ad, p in (("aktarim-bos", {"aktarim_hex": ""}), ("aktarim-tek-bayt", {"aktarim_hex": "00"}),
                  ("aktarim-ff", {"aktarim_hex": "ff" * 16}), ("teid-0", {"teid": 0}), ("qfi-63", {"qfi": 63}),
                  ("qfi-baska", {"qfi": 9}), ("psi-baska", {"psi": 7}), ("gnb-ip-0", {"gnb_ip": "0.0.0.0"})):
        out.append(("pdu|kurulum-aktarim:" + ad, kopya(_PDU_YANIT, parametre=p)))
    I, Y = taban[_PDU_ISTEK], taban[_PDU_YANIT]
    on, son = taban[:_PDU_ISTEK], taban[_PDU_YANIT + 1:]
    for ad, orta in (("istek-iki-kez", [I, I, Y]), ("yanit-iki-kez", [I, Y, Y]), ("yanit-istek-oncesi", [Y, I, Y]),
                     ("yanitsiz-kayit-silme", [I]), ("istek-tekrar-yanit-sonrasi", [I, Y, I]),
                     ("yanit-sonra-baglam-birak", [I, Y, {"ileti": "baglam_birak_iste"}]),
                     ("istek-sonra-sctp-abort", [I, {"ileti": "sctp_abort"}, {"ileti": "bekle", "bekle": 1}])):
        out.append(("pdu|durum:" + ad, copy.deepcopy(on + orta + son)))
    # Kurulmuş oturum üzerindeki 5GSM iletileri (YASAM_PDU_BIRAK): SMF'nin oturum bağlamı varken çözücü ve durum makinesi.
    tb = amf_lab.YASAM_PDU_BIRAK
    BI, BY, BT = 8, 9, 10                     # bırakma isteği, NGAP bırakma yanıtı, bırakma tamam
    on_k, son_k = tb[:BI], tb[BT + 1:]

    def gsm_adim(gsm, **p):
        return {"ileti": "ul_nas", "nas": "ul_nas_gsm", "parametre": dict({"gsm": gsm, "pti": 2}, **p), "bekle": 3}

    for gad in ("birakma_istegi", "degistirme_istegi", "gsm_durum"):
        for tur, ie_ad, mut in nas_mutasyonlari(nas5g.gsm_iletisi(gad, 1, 2, 36 if gad != "gsm_durum" else None)):
            out.append(("pdu|kurulu:%s:%s:%s" % (gad, ie_ad, tur), copy.deepcopy(on_k + [gsm_adim(gad, gsm_mutasyon=mut)] + son_k)))
    for ad, orta in (
            ("birakma-iki-kez", [tb[BI], tb[BI], tb[BY], tb[BT]]),
            ("birakma-tamam-komutsuz", [tb[BT]]),
            ("birakma-yanit-istenmemis", [tb[BY]]),
            ("birakma-yanit-iki-kez", [tb[BI], tb[BY], tb[BY], tb[BT]]),
            ("birakma-tamam-iki-kez", [tb[BI], tb[BY], tb[BT], tb[BT]]),
            ("birakma-bilinmeyen-psi", [gsm_adim("birakma_istegi", psi=9)]),
            ("birakma-psi-ic-dis-farkli", [gsm_adim("birakma_istegi", psi=1, gsm_psi=9)]),
            ("birakma-pti-0", [gsm_adim("birakma_istegi", pti=0)]),
            ("birakma-tamam-yanlis-pti", [tb[BI], tb[BY], gsm_adim("birakma_tamam", pti=7)]),
            ("birakma-sonra-yeniden-kur", [tb[BI], tb[BY], tb[BT]] + copy.deepcopy(tb[6:8])),
            ("birakma-ardindan-kayit-silme", [tb[BI]]),
            ("degistirme-istegi-bos", [gsm_adim("degistirme_istegi")]),
            ("degistirme-tamam-istenmemis", [gsm_adim("degistirme_tamam")]),
            ("gsm-durum-her-neden", [gsm_adim("gsm_durum", neden=n) for n in (0, 81, 97, 98, 111, 255)]),
            ("pdu-degistir-yanit-istenmemis", [{"ileti": "pdu_degistir_yanit"}]),
            ("birakma-istek-sonra-sctp-abort", [tb[BI], {"ileti": "sctp_abort"}, {"ileti": "bekle", "bekle": 1}]),
            ("kurulum-yaniti-oncesi-birakma", None)):
        if orta is None:
            d = copy.deepcopy(tb[:7] + [tb[BI], tb[7], tb[BY], tb[BT]] + son_k)
        else:
            d = copy.deepcopy(on_k + orta + son_k)
        out.append(("pdu|kurulu-durum:" + ad, d))
    # Prosedürler arası geçişler: kayıt / kimlik doğrulama / güvenlik / bağlam / hizmet isteği adımları kurulmuş ya da
    # kurulmakta olan PDU oturumuyla iç içe (durumlu uçtan uca).
    I, Y = taban[_PDU_ISTEK], taban[_PDU_YANIT]
    ng, iue, kd, gm, ics, kt, ks, bt = (copy.deepcopy(YASAM[i]) for i in range(8))
    gsm_b = {"ileti": "ul_nas", "nas": "ul_nas_gsm", "parametre": {"gsm": "birakma_istegi", "pti": 2}, "bekle": 2}
    bosta = [{"ileti": "baglam_birak_iste"}, bt]
    hizmet = {"ileti": "initial_ue", "nas": "hizmet_istegi", "parametre": {"ran_ue_id": 1500}, "bekle": 3}
    for ad, d in (
            ("pdu-istegi-kd-sirasinda", [ng, iue, I, kd, gm, ics, kt]),
            ("pdu-istegi-gm-oncesi", [ng, iue, kd, I, gm, ics, kt]),
            ("pdu-istegi-ics-oncesi", [ng, iue, kd, gm, I, ics, kt]),
            ("pdu-sirasinda-yeniden-kayit", taban[:7] + [dict(iue, parametre={"ran_ue_id": 1001}), kd, gm, ics, Y]),
            ("kurulu-oturumda-yeniden-kayit", taban[:8] + [dict(iue, parametre={"ran_ue_id": 1001}), kd, gm, ics, kt, gsm_b]),
            ("kurulu-oturumda-guti-kayit", taban[:8] + [{"ileti": "ul_nas", "nas": "kayit_istegi_guti",
                                                         "parametre": {"kayit_turu": 3}, "bekle": 3}]),
            ("pdu-sirasinda-baglam-birak", taban[:7] + bosta + [Y]),
            ("bosta-hizmet-istegi", taban[:8] + bosta + [hizmet]),
            ("bosta-hizmet-sonra-birak", taban[:8] + bosta + [hizmet, gsm_b]),
            ("bosta-hizmet-iki-kez", taban[:8] + bosta + [hizmet, dict(hizmet, parametre={"ran_ue_id": 1501})]),
            ("kurulu-oturumda-kd-yaniti-tekrar", taban[:8] + [{"ileti": "ul_nas", "tekrar": 2}, gsm_b]),
            ("kurulu-oturumda-gm-tamam-tekrar", taban[:8] + [{"ileti": "ul_nas", "tekrar": 3}, gsm_b]),
            ("kurulu-oturumda-ics-yanit-tekrar", taban[:8] + [ics, gsm_b]),
            ("kurulu-oturumda-ng-reset", taban[:8] + [{"ileti": "ng_reset"}, {"ileti": "bekle", "bekle": 2}, gsm_b]),
            ("kurulu-oturumda-sctp-abort-sonra-ng", taban[:8] + [{"ileti": "sctp_abort"}, {"ileti": "bekle", "bekle": 1}, ng,
                                                                  hizmet]),
            ("kurulu-oturumda-ikinci-gnb-kayit", taban[:8] + [dict(ng, gnb=1), dict(iue, gnb=1), dict(kd, gnb=1),
                                                               dict(gm, gnb=1)]),
            ("kayit-silme-sonra-pdu", taban[:8] + [ks, I]),
            ("kayit-silme-sonra-kurulum-yaniti", taban[:7] + [ks, Y]),
            ("kd-hatasi-kurulu-oturumda", taban[:8] + [{"ileti": "ul_nas", "nas": "kd_hatasi", "parametre": {"neden": 21,
                                                                                                       "auts": "00" * 14}}]),
            ("iki-ue-ayni-psi", taban[:6] + [dict(iue, ue=1), dict(kd, ue=1), dict(gm, ue=1), dict(ics, ue=1), dict(kt, ue=1),
                                             I, dict(I, ue=1), Y, dict(Y, ue=1)]),
            ("pdu-iki-psi", taban[:8] + [dict(I, parametre={"psi": 2}), dict(Y, parametre={"psi": 2}), gsm_b]),
            ("pdu-15-psi", taban[:6] + [dict(I, parametre={"psi": p}, bekle=1) for p in range(1, 16)] + [{"ileti": "bekle", "bekle": 3}])):
        out.append(("pdu|gecis:" + ad, copy.deepcopy(list(d) + son)))

    # UE'nin istediği QoS değiştirmesi: SMF'nin QoS kuralı / paket filtresi / QoS akış tanımı çözücüsü (UE denetiminde).
    out += qos_dizileri(on_k, son_k)

    # N4 (sahte UPF -> SMF): 5GC kipindeki SMF'ye UP yanıt mutasyonları ve Session Report Request (iFinder sınıfları;
    # pfcp_up_katalog ile aynı mutasyon üreticisi). Rapor, UE AN bağlamı bırakılmışken (CM-IDLE) de gönderilir.
    from . import pfcp_up_katalog as puk
    kur = copy.deepcopy(taban[:_PDU_YANIT + 1])
    for yanit, ad_k in (("sess_est_response", "kurma"), ("sess_mod_response", "degistirme")):
        for sinif, et, m in puk.mutasyonlar(yanit):
            out.append(("pdu|n4-%s:%s:%s" % (ad_k, sinif, et), copy.deepcopy(
                taban[:_PDU_ISTEK] + [{"ileti": "upf_ayar", "mutasyon": {yanit: m}}] + taban[_PDU_ISTEK:])))
    for sinif, et, m in puk.mutasyonlar("sess_report_request"):
        out.append(("pdu|n4-rapor:%s:%s" % (sinif, et), kur + [{"ileti": "upf_rapor", "pfcp_mutasyon": m, "bekle": 1.5}] + son))
    bosta = [{"ileti": "baglam_birak_iste"}, copy.deepcopy(YASAM[7])]
    for ad, orta in (("rapor-bagli", [{"ileti": "upf_rapor"}]),
                     ("rapor-bosta", bosta + [{"ileti": "upf_rapor", "bekle": 2}]),
                     ("rapor-bosta-iki-kez", bosta + [{"ileti": "upf_rapor"}, {"ileti": "upf_rapor", "bekle": 2}]),
                     ("rapor-bosta-20-kez", bosta + [{"ileti": "upf_rapor", "bekle": 0.05}] * 20 + [{"ileti": "bekle", "bekle": 2}]),
                     ("kurma-yaniti-yok", None)):
        if orta is None:
            d = copy.deepcopy(taban[:_PDU_ISTEK] + [{"ileti": "upf_ayar", "sessiz": {"sess_est_response": True}},
                                                     dict(taban[_PDU_ISTEK], bekle=8)] + son)
        else:
            d = copy.deepcopy(kur + orta + son)
        out.append(("pdu|n4-durum:" + ad, d))
    return out


def diziler(kaynak=None, adimlar=range(8), siniflar=("durum", "ngap", "nas", "ek-ie", "kes", "ngap-ek")):
    out = []
    if "pdu" in siniflar:
        out += pdu_dizileri()
    if "ngap-ek" in siniflar:
        out += ngap_ek_dizileri()
    if "durum" in siniflar:
        out += [("durum|" + ad, d) for ad, d in durum_dizileri()]
    tablo = ek_ie_tablosu(kaynak) if (kaynak and "ek-ie" in siniflar) else {}
    for i in adimlar:
        adim = YASAM[i]
        ist = amf_lab.Istemci.__new__(amf_lab.Istemci)
        u = amf_lab.UE(0)
        u.amf_ue_id = 1
        nas_b = nas5g.kodla(_nas_ileti_ornegi(adim)) if adim.get("nas") else None
        kap = ngap.kap_coz(amf_lab.Istemci.ngap_bayt(ist, adim, u, nas_b))
        if "ngap" in siniflar:
            for tur, ie_ad, mut in ngap_mutasyonlari(kap):
                d = copy.deepcopy(YASAM)
                d[i]["mutasyon"] = mut
                out.append(("ngap|%s:%s:%s" % (adim["ileti"] + ("/" + adim["nas"] if adim.get("nas") else ""), ie_ad, tur), d))
        if "kes" in siniflar:
            uz = len(ngap.kap_kodla(kap))
            for k in sorted({3, 5, 8, 12, uz // 2, uz - 1}):
                if 0 < k < uz:
                    d = copy.deepcopy(YASAM)
                    d[i]["kes"] = k
                    out.append(("kes|%d:%s@%d" % (i, adim["ileti"], k), d))
        if adim.get("nas"):
            ileti = _nas_ileti_ornegi(adim)
            if "nas" in siniflar:
                for tur, ie_ad, mut in nas_mutasyonlari(ileti):
                    d = copy.deepcopy(YASAM)
                    d[i]["nas_mutasyon"] = mut
                    out.append(("nas|%s:%s:%s" % (adim["nas"], ie_ad, tur), d))
                duz = nas5g.kodla(ileti)
                for k in sorted({1, 2, 3, 4, len(duz) // 2, len(duz) - 1}):
                    if 0 < k < len(duz):
                        d = copy.deepcopy(YASAM)
                        d[i]["nas_kes"] = k
                        out.append(("nas|%s:kes@%d" % (adim["nas"], k), d))
            if tablo:
                mevcut = {x["iei"] for x in ileti["ies"] if x.get("iei") is not None}
                for tur, ie_ad, mut in ek_ie_mutasyonlari(tablo.get(_NAS_ILETI.get(adim["nas"]), []), mevcut):
                    d = copy.deepcopy(YASAM)
                    d[i]["nas_mutasyon"] = mut
                    out.append(("ek-ie|%s:%s:%s" % (adim["nas"], ie_ad, tur), d))
    return out


# ---------------------------------------------------------------------------- tarama döngüsü
def tara(lab, liste, kayit, iz=None, en_cok=None, yenile=None, baslangic=0):
    bulgular, n, onceki = [], 0, None
    for ad, dizi in liste[baslangic:en_cok]:
        n += 1
        if yenile and n % yenile == 0:
            lab.baslat()
        izk = (lambda o, _ad=ad, _n=n: iz(dict(o, dizi=_ad, n=_n))) if iz else None
        t = time.time()
        r = lab.dizi_calistir(dizi, taze=False, kayit=izk)
        olay = {"n": n, "ad": ad, "durum": r["durum"], "sure": round(time.time() - t, 2),
                "yanitlar": [[y.get("nas") or y.get("islem") for y in (a.get("yanit") or [])] or a.get("hata")
                             for a in r.get("adimlar", [])]}
        if r["durum"] in ("cokme", "kilitlenme", "altyapi_cokme"):
            olay.update(nf=r.get("nf"), siniflandirma=r.get("siniflandirma"), ozet=(r.get("ozet") or "")[:2000], dizi=dizi)
            r2 = lab.dizi_calistir(dizi, taze=True)
            s1, s2 = (r.get("siniflandirma") or {}), (r2.get("siniflandirma") or {})
            olay["k1"] = r2["durum"] == r["durum"] and s1.get("kaynak_konum") == s2.get("kaynak_konum")
            if not olay["k1"] and onceki:
                r3 = lab.dizi_calistir(onceki[1], taze=True)
                s3 = r3.get("siniflandirma") or {}
                if r3["durum"] == r["durum"] and s3.get("kaynak_konum") == s1.get("kaynak_konum"):
                    olay.update(ad=onceki[0], dizi=onceki[1], k1=True, atif="onceki-dizi", gorulen_dizi=ad)
            olay["konum"] = s1.get("kaynak_konum")
            bulgular.append(olay)
            lab.baslat()
            onceki = None
        elif r["durum"] == "baslatilamadi":
            olay["nf_cikti"] = r.get("nf_cikti", "")[-800:]
            lab.durdur(hepsi=True)
            lab.altyapi_baslat()
            lab.baslat()
            onceki = None
        else:
            onceki = (ad, dizi)
        kayit(olay)
    return bulgular, n


def main():
    ap = argparse.ArgumentParser(description="Canlı AMF üzerinde kural tabanlı durumlu NGAP/NAS taraması")
    ap.add_argument("--insa", required=True, help="Open5GS derleme dizini (amf_derle.sh: open5gs/build-lab)")
    ap.add_argument("--kaynak", default=None, help="aynı sürümün kaynak ağacı (ek-ie sınıfı message.h'den okur)")
    ap.add_argument("--mongod", default=None)
    ap.add_argument("--calisma", default="/tmp/amf-tarama")
    ap.add_argument("--siniflar", default="durum,ngap,nas,ek-ie,kes,ngap-ek",
                    help="virgüllü; 'pdu' SMF + sahte UPF ile PDU oturum yüzeyini ekler")
    ap.add_argument("--adim", default="0,1,2,3,4,5,6,7")
    ap.add_argument("--en-cok", type=int, default=None)
    ap.add_argument("--baslangic", type=int, default=0)
    ap.add_argument("--suzgec", default=None, help="yalnız adında bu alt dizge geçen diziler")
    ap.add_argument("--yanit-zaman", type=float, default=0.8)
    ap.add_argument("--kapsam-dizini", default=None)
    ap.add_argument("--yenile", type=int, default=None, help="her N dizide AMF temiz yeniden başlatılır (kapsam profili)")
    ap.add_argument("--listele", action="store_true")
    a = ap.parse_args()
    liste = diziler(a.kaynak, tuple(int(x) for x in a.adim.split(",")), tuple(a.siniflar.split(",")))
    if a.suzgec:
        liste = [x for x in liste if a.suzgec in x[0]]
    if a.listele:
        from collections import Counter
        print(len(liste), dict(Counter(ad.split("|")[0] for ad, _ in liste)))
        return
    os.makedirs(a.calisma, exist_ok=True)
    lab = amf_lab.AmfLab(a.insa, a.calisma, a.mongod, pdu="pdu" in a.siniflar.split(","))
    lab.yanit_zaman = a.yanit_zaman
    if a.kapsam_dizini:
        os.makedirs(a.kapsam_dizini, exist_ok=True)
        lab.kapsam_dizini = a.kapsam_dizini
    print("[L] %d dizi (ikili: %s)" % (len(liste), lab.ikili("amf")), flush=True)
    lab.altyapi_baslat()
    if not lab.baslat():
        print("AMF başlamadı:\n" + lab._son("amf"))
        return
    kf = open(os.path.join(a.calisma, "kayit.jsonl"), "a")
    izf = open(os.path.join(a.calisma, "iz.jsonl"), "a")

    def kayit(o):
        kf.write(json.dumps(o, ensure_ascii=False, default=str) + "\n"); kf.flush()
        if o["durum"] != "temiz" or o["n"] % 25 == 0:
            print("  #%d %-70s %s %s" % (o["n"], o["ad"][:70], o["durum"], o.get("konum") or ""), flush=True)

    def iz(o):
        izf.write(json.dumps(o, ensure_ascii=False, default=str) + "\n")

    t = time.time()
    bulgular, n = tara(lab, liste, kayit, iz, a.en_cok, yenile=a.yenile, baslangic=a.baslangic)
    lab.durdur(hepsi=True)
    ozet = {"dizi": n, "sure_sn": round(time.time() - t), "bulgu": len(bulgular),
            "bulgular": [{k: b.get(k) for k in ("ad", "durum", "nf", "konum", "k1")} for b in bulgular]}
    json.dump({"ozet": ozet, "bulgular": bulgular}, open(os.path.join(a.calisma, "sonuc.json"), "w"),
              ensure_ascii=False, indent=1, default=str)
    print(json.dumps(ozet, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
