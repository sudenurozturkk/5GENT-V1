#!/usr/bin/env python3
"""Uçtan uca PROSEDÜR yürütücü: kayıt -> kimlik doğrulama -> güvenlik modu -> bağlam kurulumu -> PDU oturumu -> boşta ->
kayıt silme zincirinin her DURUMUNDA ve her GEÇİŞİNDE bozucu girdi dener (canlı AMF + SMF + sahte UPF).

`amf_tarama.py` geçerli akışın her adımındaki iletinin ALANLARINI bozar. Bu modül alanı değil SIRAYI ve ZAMANLAMAYI bozar:

  gecis-sira  : her durumda, o durumda beklenmeyen her ileti (biçimce geçerli) gönderilir; ardından akış sürdürülür.
                (durum x ileti matrisi; korumalı durumda aynı NAS iletisinin düz/korumasız hali de denenir)
  gecis-yaris : beklenen ileti gönderilir ve yanıt BEKLENMEDEN bir bozucu olay gelir (SCTP abort, NG Reset, bağlam bırakma,
                kayıt silme, aynı iletinin kopyası, aynı UE'nin ikinci gNB'den kaydı). AMF o sırada AUSF/UDM/PCF/SMF yanıtı
                beklemektedir; yanıt geldiğinde UE bağlamı artık yoktur ya da değişmiştir. Sonra aynı UE yeniden kaydolur.
  gecis-pfcp  : SMF'in N4 yüzeyi. PDU oturumunun kurma / değiştirme / silme geçişlerinde sahte UPF'in PFCP yanıtı bozulur
                ya da susturulur; yanıtsızlık sırasında UE tarafı bozucu olay gönderir; her durumda Session Report denenir.
  gecis-zaman : NAS zamanlayıcıları (T3560/T3550) kısaltılmış AMF'de UE susar; yeniden iletimler arasında ve son dolumdan
                sonra beklenen ileti / kopyası / bozucu olay gelir.
  gecis-gecikme: geçişte AMF'nin SBI ile konuştuğu NF dondurulur (SIGSTOP); AMF yanıt beklerken UE bağlamı bozulur; NF
                çözülünce geç yanıt, silinmiş/değişmiş bağlam için gelir (tarihsel olarak en kırılgan bölge).
  gecis-sbi   : çekirdek içi eş (komşu NF) rolünde AMF ve SMF'in SBI sunucularına, UE'nin her durumunda bildirim/istek
                gönderilir (dereg-notify, sm-context-status, sdm bildirimi, N1N2 aktarımı, sm-context modify/release...).
                TEHDİT MODELİ FARKLI: SBI ağına erişim gerekir (radyo/N2 tarafından ulaşılamaz); bulgular ayrı raporlanır.

Her dizi adında durum ve enjeksiyon yazılıdır: "gecis-sira|S3-gm-bekliyor:nas:kayit_tamam". Tarama döngüsü, kapılar ve
kanıt biçimi amf_tarama.py / amf_kapilar.py ile aynıdır. `gecis_haritasi()` iz kayıtlarından (durum, enjeksiyon) ->
gözlenen AMF yanıtı tablosunu çıkarır: hangi geçişin sınandığının ve AMF'nin ne yaptığının ölçüsü.
"""
import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from fivegent.lab import pfcp_up_katalog   # noqa: E402

NG = {"ileti": "ng_setup"}
IUE = {"ileti": "initial_ue", "nas": "kayit_istegi"}
KD = {"ileti": "ul_nas", "nas": "kd_yaniti"}
GM = {"ileti": "ul_nas", "nas": "gm_tamam"}
ICS = {"ileti": "ics_yanit"}
KT = {"ileti": "ul_nas", "nas": "kayit_tamam"}
PDU = {"ileti": "ul_nas", "nas": "ul_nas_pdu", "bekle": 3}
PDUY = {"ileti": "pdu_kurulum_yanit", "bekle": 1.5}
BBI = {"ileti": "baglam_birak_iste"}
BBT = {"ileti": "baglam_birak_tamam"}
KS = {"ileti": "ul_nas", "nas": "kayit_silme"}
HIZ = {"ileti": "initial_ue", "nas": "hizmet_istegi", "parametre": {"ran_ue_id": 1500}}
PBI = {"ileti": "ul_nas", "nas": "ul_nas_gsm", "parametre": {"gsm_tur": "birakma_istegi"}, "bekle": 2}
BEKLE = {"ileti": "bekle", "bekle": 1.0}

# (durum adı, o duruma getiren önek, o durumdan beklenen devam)
DURUMLAR = [
    ("S0-dernek-yok", [], [NG, IUE, KD, GM, ICS, KT, KS, BBT]),
    ("S1-ng-hazir", [NG], [IUE, KD, GM, ICS, KT, KS, BBT]),
    ("S2-kd-bekliyor", [NG, IUE], [KD, GM, ICS, KT, KS, BBT]),
    ("S3-gm-bekliyor", [NG, IUE, KD], [GM, ICS, KT, KS, BBT]),
    ("S4-ics-bekliyor", [NG, IUE, KD, GM], [ICS, KT, KS, BBT]),
    ("S5-kayit-tamam-bekliyor", [NG, IUE, KD, GM, ICS], [KT, KS, BBT]),
    ("S6-kayitli", [NG, IUE, KD, GM, ICS, KT], [PDU, PDUY, KS, BBT]),
    ("S7-pdu-n2-bekliyor", [NG, IUE, KD, GM, ICS, KT, PDU], [PDUY, KS, BBT]),
    ("S8-oturum-aktif", [NG, IUE, KD, GM, ICS, KT, PDU, PDUY], [PBI, KS, BBT]),
    ("S9-bosta", [NG, IUE, KD, GM, ICS, KT, PDU, PDUY, BBI, BBT], [HIZ, KS, BBT]),
    ("S10-kayit-siliniyor", [NG, IUE, KD, GM, ICS, KT, PDU, PDUY, KS], [BBT]),
]
DURUM_AD = [d[0] for d in DURUMLAR]
KORUMALI = {"S4-ics-bekliyor", "S5-kayit-tamam-bekliyor", "S6-kayitli", "S7-pdu-n2-bekliyor", "S8-oturum-aktif",
            "S9-bosta", "S10-kayit-siliniyor"}
PDU_DURUM = {"S7-pdu-n2-bekliyor", "S8-oturum-aktif", "S9-bosta", "S10-kayit-siliniyor"}


def _k(*adimlar):
    return [copy.deepcopy(a) for a in adimlar]


def _gsm(tur, **p):
    return {"ileti": "ul_nas", "nas": "ul_nas_gsm", "parametre": dict({"gsm_tur": tur}, **p), "bekle": 1.5}


# ---------------------------------------------------------------------------- gecis-sira: ileti kataloğu
NAS_KATALOG = [
    ("kayit_istegi", {"ileti": "ul_nas", "nas": "kayit_istegi"}),
    ("kayit_istegi_guti", {"ileti": "ul_nas", "nas": "kayit_istegi_guti"}),
    ("kayit_istegi_periyodik", {"ileti": "ul_nas", "nas": "kayit_istegi_guti", "parametre": {"kayit_turu": 3}}),
    ("kayit_istegi_acil", {"ileti": "ul_nas", "nas": "kayit_istegi", "parametre": {"kayit_turu": 4}}),
    ("kd_yaniti", KD), ("kd_yaniti_yanlis", {"ileti": "ul_nas", "nas": "kd_yaniti", "parametre": {"res_star": "00" * 16}}),
    ("kd_hatasi_esz", {"ileti": "ul_nas", "nas": "kd_hatasi", "parametre": {"neden": 21, "auts": "00" * 14}}),
    ("kd_hatasi_mac", {"ileti": "ul_nas", "nas": "kd_hatasi", "parametre": {"neden": 20}}),
    ("kd_hatasi_ngksi", {"ileti": "ul_nas", "nas": "kd_hatasi", "parametre": {"neden": 71}}),
    ("gm_tamam", GM), ("gm_tamam_kapsiz", {"ileti": "ul_nas", "nas": "gm_tamam", "parametre": {"kap": False}}),
    ("gm_red", {"ileti": "ul_nas", "nas": "gm_red"}),
    ("kayit_tamam", KT), ("kimlik_yaniti", {"ileti": "ul_nas", "nas": "kimlik_yaniti"}),
    ("kayit_silme", KS), ("kayit_silme_kapanis", {"ileti": "ul_nas", "nas": "kayit_silme", "parametre": {"kapanis": True}}),
    ("ue_kayitsil_kabul", {"ileti": "ul_nas", "nas": "ue_kayitsil_kabul"}),
    ("hizmet_istegi", {"ileti": "ul_nas", "nas": "hizmet_istegi"}),
    ("hizmet_istegi_veri", {"ileti": "ul_nas", "nas": "hizmet_istegi", "parametre": {"hizmet": 1}}),
    ("yap_tamam", {"ileti": "ul_nas", "nas": "yap_tamam"}), ("gmm_durum", {"ileti": "ul_nas", "nas": "gmm_durum"}),
    ("bildirim_yaniti", {"ileti": "ul_nas", "nas": "bildirim_yaniti"}),
    ("pdu_kurma", PDU),
    ("pdu_kurma_psi2", {"ileti": "ul_nas", "nas": "ul_nas_pdu", "parametre": {"psi": 2, "pti": 3}, "bekle": 3}),
    ("pdu_kurma_ayni_psi", {"ileti": "ul_nas", "nas": "ul_nas_pdu", "parametre": {"psi": 1, "pti": 9}, "bekle": 3}),
    ("pdu_kurma_mevcut", {"ileti": "ul_nas", "nas": "ul_nas_pdu", "parametre": {"istek_turu": 2}, "bekle": 3}),
    ("pdu_birakma", _gsm("birakma_istegi")), ("pdu_birakma_psi5", _gsm("birakma_istegi", psi=5)),
    ("pdu_degistirme", _gsm("degistirme_istegi")), ("pdu_birakma_tamam", _gsm("birakma_tamam")),
    ("pdu_degistirme_tamam", _gsm("degistirme_tamam")), ("pdu_degistirme_red", _gsm("degistirme_komutu_red")),
    ("pdu_kd_tamam", _gsm("kimlik_dogrulama_tamam")), ("gsm_durum", _gsm("gsm_durum")),
]
NGAP_KATALOG = [
    ("ng_setup", NG), ("initial_ue_kopya", IUE),
    ("initial_ue_yeni_ran_id", {"ileti": "initial_ue", "nas": "kayit_istegi", "parametre": {"ran_ue_id": 1700}}),
    ("initial_ue_hizmet", HIZ), ("ics_yanit", ICS), ("ics_hata", {"ileti": "ics_hata"}),
    ("baglam_birak_iste", BBI), ("baglam_birak_tamam", BBT), ("radyo_yetenek", {"ileti": "radyo_yetenek"}),
    ("baglam_degistir_yanit", {"ileti": "baglam_degistir_yanit"}), ("baglam_degistir_hata", {"ileti": "baglam_degistir_hata"}),
    ("ho_gerekli", {"ileti": "ho_gerekli"}), ("ho_iptal", {"ileti": "ho_iptal"}), ("ho_bildir", {"ileti": "ho_bildir"}),
    ("yol_degistir", {"ileti": "yol_degistir"}), ("pdu_kurulum_yanit", PDUY), ("pdu_birak_yanit", {"ileti": "pdu_birak_yanit"}),
    ("pdu_degistir_yanit", {"ileti": "pdu_degistir_yanit"}), ("konum_raporu", {"ileti": "konum_raporu"}),
    ("ng_reset", {"ileti": "ng_reset"}), ("ng_reset_kismi", {"ileti": "ng_reset", "parametre": {"kismi": True}}),
    ("hata_bildir", {"ileti": "hata_bildir"}), ("nas_iletilemedi", {"ileti": "nas_iletilemedi", "nas": "kayit_tamam"}),
    ("ran_yapilandirma", {"ileti": "ran_yapilandirma"}),
]
# korumalı durumda düz (korumasız) gönderilince ayrıca denenecek NAS iletileri (bütünlük denetimi atlatma yüzeyi)
DUZ_DENENECEK = ("kayit_istegi", "kd_yaniti", "gm_tamam", "kayit_silme", "hizmet_istegi", "pdu_kurma", "pdu_birakma",
                 "kimlik_yaniti", "gmm_durum", "kd_hatasi_esz")


def sira_dizileri():
    out = []
    for ad, onek, devam in DURUMLAR:
        beklenen = devam[0] if devam else None
        for kad, k in NAS_KATALOG:
            if ad == "S0-dernek-yok":
                continue            # dernek yokken UL NAS gönderilemez (NGAP kataloğundaki initial_ue yeter)
            if beklenen is not None and k == beklenen:
                continue            # bu durumda beklenen ileti: geçerli akışın kendisi
            out.append(("gecis-sira|%s:nas:%s" % (ad, kad), _k(*onek, k, *devam)))
            if ad in KORUMALI and kad in DUZ_DENENECEK:
                out.append(("gecis-sira|%s:nas-duz:%s" % (ad, kad), _k(*onek, dict(k, koruma="duz"), *devam)))
        for kad, k in NGAP_KATALOG:
            if beklenen is not None and k == beklenen:
                continue
            ek = [dict(NG, gnb=1)] if kad in ("ho_gerekli", "yol_degistir") and onek else []
            k2 = dict(k, gnb=1) if kad == "yol_degistir" and onek else k
            out.append(("gecis-sira|%s:ngap:%s" % (ad, kad), _k(*onek, *ek, k2, BEKLE, *devam)))
    return out


# ---------------------------------------------------------------------------- gecis-yaris
def _yeniden(ue=0):
    """Bozucu olaydan sonra: yeni dernek + aynı UE'nin baştan kaydı (eski bağlamın yeniden kullanımı)."""
    return _k({"ileti": "bekle", "bekle": 1.5}, NG, dict(IUE, ue=ue), KD, GM, ICS, KT, KS, BBT)


BOZUCULAR = [
    ("sctp-abort", [{"ileti": "sctp_abort"}]),
    ("sctp-kapat", [{"ileti": "sctp_kapat"}]),
    ("ng-reset", [dict({"ileti": "ng_reset"}, bekle=0)]),
    ("ng-reset-kismi", [{"ileti": "ng_reset", "parametre": {"kismi": True}, "bekle": 0}]),
    ("baglam-birak", [dict(BBI, bekle=0), dict(BBT, bekle=0)]),
    ("baglam-birak-tamam", [dict(BBT, bekle=0)]),
    ("kayit-silme", [dict(KS, bekle=0)]),
    ("kayit-silme-kapanis", [{"ileti": "ul_nas", "nas": "kayit_silme", "parametre": {"kapanis": True}, "bekle": 0}]),
    ("yeni-kayit-ayni-gnb", [{"ileti": "initial_ue", "nas": "kayit_istegi", "parametre": {"ran_ue_id": 1800}, "bekle": 0}]),
    ("yeni-kayit-baska-gnb", [dict(NG, gnb=1, bekle=0.3), dict(IUE, gnb=1, bekle=0)]),
    ("hata-bildir", [{"ileti": "hata_bildir", "bekle": 0}]),
    ("ics-hata", [{"ileti": "ics_hata", "bekle": 0}]),
]


def yaris_dizileri():
    out = []
    for ad, onek, devam in DURUMLAR:
        if not devam or ad == "S0-dernek-yok":
            continue
        tetik = dict(devam[0], bekle=0)                 # beklenen ileti, yanıt beklenmeden
        for bad, b in BOZUCULAR:
            out.append(("gecis-yaris|%s:%s" % (ad, bad), _k(*onek, tetik, *b) + _yeniden()))
        # aynı iletinin art arda iki kopyası (yeniden üretilmiş) ve ham bayt tekrarı
        out.append(("gecis-yaris|%s:cift-uretim" % ad, _k(*onek, tetik, tetik) + _k(BEKLE, *devam[1:])))
        out.append(("gecis-yaris|%s:ham-tekrar" % ad,
                    _k(*onek, tetik, {"ileti": devam[0]["ileti"], "tekrar": len(onek), "bekle": 0}, BEKLE, *devam[1:])))
        # beklenen ileti ile sonraki beklenen ileti arada yanıt beklenmeden (ardışık geçişlerin çakışması)
        if len(devam) > 1:
            out.append(("gecis-yaris|%s:sonraki-de-beklemeden" % ad,
                        _k(*onek, tetik, dict(devam[1], bekle=0), BEKLE, *devam[2:])))
    # iki UE aynı anda aynı geçişte (iç içe), biri yarıda kopar
    iki = [NG] + [dict(a, ue=u) for a in (IUE, KD, GM, ICS, KT) for u in (0, 1)]
    out.append(("gecis-yaris|iki-ue:pdu-sirasinda-biri-silinir",
                _k(*iki, dict(PDU, ue=0, bekle=0), dict(PDU, ue=1, bekle=0), dict(KS, ue=0, bekle=0), {"ileti": "bekle", "bekle": 3},
                   dict(PDUY, ue=1), dict(KS, ue=1), dict(BBT, ue=1))))
    out.append(("gecis-yaris|iki-ue:ayni-supi-iki-ran-id",
                _k(NG, IUE, dict(IUE, ue=4, bekle=0), KD, dict(KD, ue=4), GM, dict(GM, ue=4), ICS, KT, KS, BBT)))
    return out


# ---------------------------------------------------------------------------- gecis-pfcp (SMF N4)
_KAYITLI = [NG, IUE, KD, GM, ICS, KT]


def pfcp_dizileri():
    out = []
    son = [KS, BBT, {"ileti": "bekle", "bekle": 1.0}]
    # hangi PFCP yanıtı hangi geçişte: kurma (S6->S7), değiştirme (S7->S8), silme (S8 -> bırakma / kayıt silme)
    gecis = {"sess_est_response": (_KAYITLI, [PDU, PDUY]),
             "sess_mod_response": (_KAYITLI + [PDU], [PDUY, {"ileti": "bekle", "bekle": 1}]),
             "sess_del_response": (_KAYITLI + [PDU, PDUY], [PBI, {"ileti": "pdu_birak_yanit"}, _gsm("birakma_tamam")])}
    for yanit, (onek, orta) in gecis.items():
        for sinif, et, m in pfcp_up_katalog.mutasyonlar(yanit):
            out.append(("gecis-pfcp|%s:%s:%s" % (yanit, sinif, et.replace(" ", "_")),
                        _k(*onek, {"ileti": "up_ayar", "mutasyon": {yanit: m}}, *orta, {"ileti": "up_ayar"}, *son)))
        # yanıtsız UPF + UE tarafı bozucu (SMF PFCP işlemi askıdayken AMF'den iptal/bırakma gelir)
        sus = {"ileti": "up_ayar", "sessiz": {yanit: True}}
        tetik = dict(orta[0], bekle=0.3)
        for bad, b in (("bekle", [{"ileti": "bekle", "bekle": 4}, {"ileti": "bekle", "bekle": 4}]),
                       ("kayit-silme", [dict(KS, bekle=0)]), ("sctp-abort", [{"ileti": "sctp_abort"}]),
                       ("baglam-birak", [dict(BBI, bekle=0), dict(BBT, bekle=0)]),
                       ("pdu-birakma", [dict(PBI, bekle=0)]), ("ayni-psi-yeniden", [dict(PDU, bekle=0)]),
                       ("ng-reset", [{"ileti": "ng_reset", "bekle": 0}])):
            out.append(("gecis-pfcp|%s:yanitsiz+%s" % (yanit, bad),
                        _k(*onek, sus, tetik, *b, {"ileti": "bekle", "bekle": 3}, {"ileti": "up_ayar"}) + _yeniden()))
    for sinif, et, m in pfcp_up_katalog.mutasyonlar("assoc_setup_response"):
        pass        # dernek kurulumu SMF başlangıcındadır; UE durumuna bağlı değil -> pgwc/pfcp_up kataloglarında
    # Session Report: her PDU durumunda ve oturum yokken
    for ad, onek, devam in DURUMLAR:
        if ad in PDU_DURUM or ad == "S6-kayitli":
            out.append(("gecis-pfcp|%s:rapor" % ad, _k(*onek, {"ileti": "up_rapor"}, BEKLE, *devam)))
    for sinif, et, m in pfcp_up_katalog.mutasyonlar("sess_report_request"):
        out.append(("gecis-pfcp|S8-oturum-aktif:rapor:%s:%s" % (sinif, et.replace(" ", "_")),
                    _k(*_KAYITLI, PDU, PDUY, {"ileti": "up_rapor", "mutasyon": m}, BEKLE, KS, BBT)))
    # boşta UE'ye aşağı yön veri raporu (paging yolu), sonra hizmet isteği / kayıt silme / hiçbir şey
    bosta = _KAYITLI + [PDU, PDUY, BBI, BBT]
    for bad, b in (("hizmet", [HIZ, KS, BBT]), ("kayit-silme", [dict(KS, ileti="initial_ue", parametre={"ran_ue_id": 1600}), BBT]),
                   ("iki-rapor", [{"ileti": "up_rapor"}, {"ileti": "bekle", "bekle": 2}]),
                   ("sctp-abort", [{"ileti": "sctp_abort"}, {"ileti": "bekle", "bekle": 2}])):
        out.append(("gecis-pfcp|S9-bosta:rapor+%s" % bad, _k(*bosta, {"ileti": "up_rapor", "bekle": 1.0}, *b)))
    return out


# ---------------------------------------------------------------------------- gecis-sbi (komşu NF tehdit modeli)
def _sbi(ad, nf, yol, govde=None, **ek):
    return ad, dict({"ileti": "sbi", "ad": ad, "nf": nf, "yol": yol, "govde": govde if govde is not None else {}}, **ek)


SBI_KATALOG = [
    _sbi("amf:dereg-notify", "amf", "/namf-callback/v1/{supi}/dereg-notify",
         {"deregReason": "SUBSCRIPTION_WITHDRAWN", "accessType": "3GPP_ACCESS"}),
    _sbi("amf:dereg-notify-yeniden", "amf", "/namf-callback/v1/{supi}/dereg-notify",
         {"deregReason": "UE_REGISTRATION_AREA_CHANGE", "accessType": "3GPP_ACCESS"}),
    _sbi("amf:dereg-notify-bos", "amf", "/namf-callback/v1/{supi}/dereg-notify", {}),
    _sbi("amf:dereg-notify-non3gpp", "amf", "/namf-callback/v1/{supi}/dereg-notify",
         {"deregReason": "SUBSCRIPTION_WITHDRAWN", "accessType": "NON_3GPP_ACCESS"}),
    _sbi("amf:sm-context-status", "amf", "/namf-callback/v1/{supi}/sm-context-status/{psi}",
         {"statusInfo": {"resourceStatus": "RELEASED", "cause": "REL_DUE_TO_REACTIVATION"}}),
    _sbi("amf:sm-context-status-psi-yok", "amf", "/namf-callback/v1/{supi}/sm-context-status/9",
         {"statusInfo": {"resourceStatus": "RELEASED"}}),
    _sbi("amf:sm-context-status-psi-sayi-degil", "amf", "/namf-callback/v1/{supi}/sm-context-status/abc",
         {"statusInfo": {"resourceStatus": "RELEASED"}}),
    _sbi("amf:sm-context-status-bos", "amf", "/namf-callback/v1/{supi}/sm-context-status/{psi}", {}),
    _sbi("amf:sm-context-status-guncellendi", "amf", "/namf-callback/v1/{supi}/sm-context-status/{psi}",
         {"statusInfo": {"resourceStatus": "UPDATED"}}),
    _sbi("amf:sdm-bildirim", "amf", "/namf-callback/v1/{supi}/sdmsubscription-notify",
         {"notifyItems": [{"resourceId": "{supi}/am-data", "changes": [
             {"op": "REPLACE", "path": "/subscribedUeAmbr", "newValue": {"uplink": "1 Kbps", "downlink": "1 Kbps"}}]}]}),
    _sbi("amf:sdm-bildirim-bos-liste", "amf", "/namf-callback/v1/{supi}/sdmsubscription-notify", {"notifyItems": []}),
    _sbi("amf:sdm-bildirim-bos", "amf", "/namf-callback/v1/{supi}/sdmsubscription-notify", {}),
    _sbi("amf:sdm-bildirim-nssai", "amf", "/namf-callback/v1/{supi}/sdmsubscription-notify",
         {"notifyItems": [{"resourceId": "{supi}/nssai", "changes": [{"op": "REMOVE", "path": "/defaultSingleNssais"}]}]}),
    _sbi("amf:n1n2-yalniz-json", "amf", "/namf-comm/v1/ue-contexts/{supi}/n1-n2-messages", {"pduSessionId": 1}),
    _sbi("amf:n1n2-n2-parcasiz", "amf", "/namf-comm/v1/ue-contexts/{supi}/n1-n2-messages",
         {"pduSessionId": 1, "n2InfoContainer": {"n2InformationClass": "SM", "smInfo": {
             "pduSessionId": 1, "n2InfoContent": {"ngapIeType": "PDU_RES_SETUP_REQ", "ngapData": {"contentId": "yok"}}}}}),
    _sbi("amf:n1n2-n1-parcasiz", "amf", "/namf-comm/v1/ue-contexts/{supi}/n1-n2-messages",
         {"pduSessionId": 1, "n1MessageContainer": {"n1MessageClass": "SM", "n1MessageContent": {"contentId": "yok"}}}),
    _sbi("amf:n1n2-psi-yok", "amf", "/namf-comm/v1/ue-contexts/{supi}/n1-n2-messages",
         {"pduSessionId": 7, "n2InfoContainer": {"n2InformationClass": "SM", "smInfo": {"pduSessionId": 7}}}),
    _sbi("amf:n1n2-bos", "amf", "/namf-comm/v1/ue-contexts/{supi}/n1-n2-messages", {}),
    _sbi("amf:baglam-aktar", "amf", "/namf-comm/v1/ue-contexts/{guti}/transfer",
         {"reason": "MOBI_REG", "accessType": "3GPP_ACCESS"}),
    _sbi("amf:baglam-aktar-bos", "amf", "/namf-comm/v1/ue-contexts/{guti}/transfer", {}),
    _sbi("amf:aktar-guncelle", "amf", "/namf-comm/v1/ue-contexts/{guti}/transfer-update",
         {"transferStatus": "TRANSFERRED"}),
    _sbi("amf:aktar-guncelle-bos", "amf", "/namf-comm/v1/ue-contexts/{guti}/transfer-update", {}),
    _sbi("amf:nf-durum-bildirimi", "amf", "/nnrf-nfm/v1/nf-status-notify",
         {"event": "NF_DEREGISTERED", "nfInstanceUri": "http://127.0.0.10:7777/nnrf-nfm/v1/nf-instances/"
                                                        "00000000-0000-4000-8000-000000000000"}),
    _sbi("smf:sm-context-modify-bos", "smf", "/nsmf-pdusession/v1/sm-contexts/1/modify", {}),
    _sbi("smf:sm-context-modify-devre-disi", "smf", "/nsmf-pdusession/v1/sm-contexts/1/modify", {"upCnxState": "DEACTIVATED"}),
    _sbi("smf:sm-context-modify-etkin", "smf", "/nsmf-pdusession/v1/sm-contexts/1/modify", {"upCnxState": "ACTIVATING"}),
    _sbi("smf:sm-context-modify-n2-parcasiz", "smf", "/nsmf-pdusession/v1/sm-contexts/1/modify",
         {"n2SmInfo": {"contentId": "yok"}, "n2SmInfoType": "PDU_RES_SETUP_RSP"}),
    _sbi("smf:sm-context-modify-n1-parcasiz", "smf", "/nsmf-pdusession/v1/sm-contexts/1/modify", {"n1SmMsg": {"contentId": "yok"}}),
    _sbi("smf:sm-context-modify-ho", "smf", "/nsmf-pdusession/v1/sm-contexts/1/modify", {"hoState": "PREPARING"}),
    _sbi("smf:sm-context-modify-ho-tamam", "smf", "/nsmf-pdusession/v1/sm-contexts/1/modify", {"hoState": "COMPLETED"}),
    _sbi("smf:sm-context-modify-ho-iptal", "smf", "/nsmf-pdusession/v1/sm-contexts/1/modify", {"hoState": "CANCELLED"}),
    _sbi("smf:sm-context-modify-birak", "smf", "/nsmf-pdusession/v1/sm-contexts/1/modify", {"release": True}),
    _sbi("smf:sm-context-release", "smf", "/nsmf-pdusession/v1/sm-contexts/1/release", {}),
    _sbi("smf:sm-context-release-neden", "smf", "/nsmf-pdusession/v1/sm-contexts/1/release",
         {"ngApCause": {"group": 1, "value": 0}, "5gMmCauseValue": 0, "cause": "REL_DUE_TO_HO"}),
    _sbi("smf:sm-context-release-yok", "smf", "/nsmf-pdusession/v1/sm-contexts/999/release", {}),
    _sbi("smf:sm-context-ref-sayi-degil", "smf", "/nsmf-pdusession/v1/sm-contexts/abc/modify", {"upCnxState": "DEACTIVATED"}),
    _sbi("smf:sm-context-olustur-parcasiz", "smf", "/nsmf-pdusession/v1/sm-contexts",
         {"supi": "{supi}", "pduSessionId": 1, "dnn": "internet", "sNssai": {"sst": 1}, "servingNfId":
          "00000000-0000-4000-8000-000000000001", "anType": "3GPP_ACCESS", "n1SmMsg": {"contentId": "yok"},
          "smContextStatusUri": "http://127.0.0.5:7777/namf-callback/v1/{supi}/sm-context-status/1"}),
    _sbi("smf:sm-context-olustur-bos", "smf", "/nsmf-pdusession/v1/sm-contexts", {}),
    _sbi("smf:politika-guncelle", "smf", "/nsmf-callback/v1/sm-policy-notify/1/update", {"smPolicyDecision": {}}),
    _sbi("smf:politika-guncelle-bos", "smf", "/nsmf-callback/v1/sm-policy-notify/1/update", {}),
    _sbi("smf:politika-sonlandir", "smf", "/nsmf-callback/v1/sm-policy-notify/1/terminate", {"cause": "UNSPECIFIED"}),
    _sbi("smf:n1n2-hata-bildirimi", "smf", "/nsmf-callback/v1/n1-n2-failure-notify/1",
         {"cause": "UE_NOT_RESPONDING", "n1n2MsgDataUri": "http://127.0.0.5:7777/x"}),
    _sbi("smf:nf-durum-bildirimi", "smf", "/nnrf-nfm/v1/nf-status-notify",
         {"event": "NF_DEREGISTERED", "nfInstanceUri": "http://127.0.0.10:7777/nnrf-nfm/v1/nf-instances/"
                                                        "00000000-0000-4000-8000-000000000000"}),
]
_SMF_DURUM = {"S6-kayitli", "S7-pdu-n2-bekliyor", "S8-oturum-aktif", "S9-bosta", "S10-kayit-siliniyor"}


def sbi_dizileri():
    out = []
    for ad, onek, devam in DURUMLAR:
        if ad == "S0-dernek-yok":
            continue
        for sad, s in SBI_KATALOG:
            if s["nf"] == "smf" and ad not in _SMF_DURUM:
                continue            # SMF'te oturum bağlamı yokken yalnız "bağlam yok" yolu sınanır; S6 bunu kapsar
            out.append(("gecis-sbi|%s:%s" % (ad, sad), _k(*onek, s, BEKLE, *devam)))
    # SBI bildirimi ile UE iletisinin çakışması: beklenen ileti yanıt beklenmeden + bildirim
    for ad, onek, devam in DURUMLAR[2:]:
        for sad in ("amf:dereg-notify", "amf:sm-context-status", "smf:sm-context-release"):
            s = dict(SBI_KATALOG)[sad]
            if s["nf"] == "smf" and ad not in _SMF_DURUM:
                continue
            out.append(("gecis-sbi|%s:yaris:%s" % (ad, sad), _k(*onek, dict(devam[0], bekle=0), s, BEKLE, *devam[1:])))
    return out


# ---------------------------------------------------------------------------- gecis-zaman (NAS zamanlayıcı dolumu)
ZAMANLAYICI_SN = 1          # bu sınıf AmfLab.zamanlayici = 1 ile koşulur (T3550/T3555/T3560/T3570: 1 sn x 4 yeniden iletim)


def zaman_dizileri():
    """AMF bir yanıt beklerken (T3560: kimlik doğrulama / güvenlik modu, T3550: kayıt kabul) UE susar; yeniden iletimlerin
    arasında ve son dolumdan SONRA beklenen ileti, kopyası ya da bozucu olay gelir."""
    out = []
    bekleyen = [d for d in DURUMLAR if d[0] in ("S2-kd-bekliyor", "S3-gm-bekliyor", "S5-kayit-tamam-bekliyor",
                                                "S7-pdu-n2-bekliyor")]
    for ad, onek, devam in bekleyen:
        for sure_ad, sure in (("1-yeniden-iletim", [1.4]), ("3-yeniden-iletim", [3.5]), ("dolum-sonrasi", [4.0, 2.2])):
            bek = [{"ileti": "bekle", "bekle": s} for s in sure]
            for ead, e in (("beklenen", _k(*devam)), ("beklenen-iki-kez", _k(dict(devam[0], bekle=0), *devam)),
                           ("kayit-silme", _k(KS, BBT)), ("baglam-birak", _k(BBI, BBT)),
                           ("yeni-kayit", _k({"ileti": "initial_ue", "nas": "kayit_istegi", "parametre": {"ran_ue_id": 1900}},
                                             KD, GM, ICS, KT, KS, BBT)),
                           ("sctp-abort-yeniden", [{"ileti": "sctp_abort"}] + _yeniden()),
                           ("hicbir-sey", _k({"ileti": "bekle", "bekle": 3}))):
                out.append(("gecis-zaman|%s:%s:%s" % (ad, sure_ad, ead), _k(*onek, *bek) + e))
    return out


# ---------------------------------------------------------------------------- gecis-gecikme (NF'ler arası geç yanıt)
# geçiş -> o geçişte AMF'nin (ya da SMF'in) SBI ile konuştuğu NF'ler
_GECIKME = [
    ("S1-ng-hazir", ("ausf", "udm", "udr")),                 # Registration Request -> AUSF/UDM kimlik doğrulama vektörü
    ("S2-kd-bekliyor", ("ausf", "udm")),                     # Authentication Response -> AUSF doğrulama
    ("S3-gm-bekliyor", ("udm", "udr", "pcf", "nssf")),       # Security Mode Complete -> UECM, SDM, AM politika
    ("S6-kayitli", ("smf", "udm", "pcf", "nssf", "nrf")),    # PDU kurma -> SMF seçimi, SM bağlam, SM politika
    ("S7-pdu-n2-bekliyor", ("smf",)),                        # N2 kurulum yanıtı -> SM bağlam güncelleme
    ("S8-oturum-aktif", ("smf", "pcf")),                     # PDU bırakma
    ("S9-bosta", ("smf",)),                                  # hizmet isteği -> UP etkinleştirme
    ("S10-kayit-siliniyor", ("smf", "pcf", "udm")),          # (S8'den) kayıt silme -> SM bırakma, politika, UECM
]


def gecikme_dizileri():
    """Geçişi tetikleyen iletiden ÖNCE ilgili NF dondurulur (SIGSTOP); AMF yanıt beklerken UE tarafı bozucu olay gönderir;
    NF çözülür (SIGCONT) ve geç yanıt, bağlamı değişmiş/silinmiş UE için gelir. Sonra aynı UE yeniden kaydolur.
    'zaman-asimi' varyantında NF, AMF'nin SBI bekleme süresi dolana kadar donuk kalır (AmfLab.ileti_suresi_ms ile kısaltılır)."""
    out = []
    durum = {d[0]: d for d in DURUMLAR}
    for ad, nfler in _GECIKME:
        if ad == "S10-kayit-siliniyor":
            onek, tetik = durum["S8-oturum-aktif"][1], KS
        else:
            onek, tetik = durum[ad][1], durum[ad][2][0]
        for nf in nfler:
            don, coz = {"ileti": "nf_dondur", "nf": nf}, {"ileti": "nf_coz", "nf": nf, "bekle": 2.0}
            t = dict(tetik, bekle=0.4)
            for bad, b in (("yalniz-gecikme", [{"ileti": "bekle", "bekle": 1.0}]), ("sctp-abort", [{"ileti": "sctp_abort"}]),
                           ("baglam-birak", [dict(BBI, bekle=0), dict(BBT, bekle=0)]), ("kayit-silme", [dict(KS, bekle=0)]),
                           ("ng-reset", [{"ileti": "ng_reset", "bekle": 0}]),
                           ("yeni-kayit", [{"ileti": "initial_ue", "nas": "kayit_istegi", "parametre": {"ran_ue_id": 1950},
                                            "bekle": 0}]),
                           ("ayni-ileti-tekrar", [dict(tetik, bekle=0)])):
                out.append(("gecis-gecikme|%s:%s-donuk:%s" % (ad, nf, bad),
                            _k(*onek, don, t, *b, {"ileti": "bekle", "bekle": 0.5}, coz) + _yeniden()))
            out.append(("gecis-gecikme|%s:%s-donuk:zaman-asimi" % (ad, nf),
                        _k(*onek, don, t, {"ileti": "bekle", "bekle": 4.5}, coz) + _yeniden()))
            out.append(("gecis-gecikme|%s:%s-donuk:zaman-asimi+sctp-abort" % (ad, nf),
                        _k(*onek, don, t, {"ileti": "sctp_abort"}, {"ileti": "bekle", "bekle": 4.5}, coz) + _yeniden()))
    return out


URETICILER = {"gecis-sira": sira_dizileri, "gecis-yaris": yaris_dizileri, "gecis-pfcp": pfcp_dizileri,
              "gecis-sbi": sbi_dizileri, "gecis-zaman": zaman_dizileri, "gecis-gecikme": gecikme_dizileri}
SINIFLAR = tuple(URETICILER)


def diziler(siniflar=SINIFLAR):
    out = []
    for s in siniflar:
        if s in URETICILER:
            out += URETICILER[s]()
    return out


# ---------------------------------------------------------------------------- geçiş haritası (ölçüm)
def _ayir(dizi_adi):
    sinif, _, kalan = dizi_adi.partition("|")
    durum, _, enjeksiyon = kalan.partition(":")
    return sinif, durum, enjeksiyon


def gecis_haritasi(kayit_yolu):
    """kayit.jsonl -> {sinif: {durum: {"dizi": n, "cokme": n, "yanit_turleri": {...}}}} + düz satır listesi.
    Yanıt özeti: dizinin tüm adımlarında AMF'den gelen NAS/NGAP ileti adlarının sıralı kümesi."""
    harita, satirlar = {}, []
    for satir in open(kayit_yolu, errors="replace"):
        try:
            o = json.loads(satir)
        except ValueError:
            continue
        sinif, durum, enj = _ayir(o.get("ad", ""))
        if sinif not in URETICILER:
            continue
        yanit = sorted({str(y) for a in (o.get("yanitlar") or []) if isinstance(a, list) for y in a if y})
        h = harita.setdefault(sinif, {}).setdefault(durum, {"dizi": 0, "temiz": 0, "bulgu": 0, "yanit_turleri": {}})
        h["dizi"] += 1
        h["temiz" if o.get("durum") == "temiz" else "bulgu"] += 1
        for y in yanit:
            h["yanit_turleri"][y] = h["yanit_turleri"].get(y, 0) + 1
        satirlar.append({"sinif": sinif, "durum": durum, "enjeksiyon": enj, "sonuc": o.get("durum"), "yanit": yanit,
                         "konum": o.get("konum")})
    return harita, satirlar


def harita_tablosu(harita):
    s = ["| Sınıf | Durum | Dizi | Temiz | Bulgu | Gözlenen yanıt türü |", "|---|---|---|---|---|---|"]
    for sinif in SINIFLAR:
        for durum in sorted(harita.get(sinif, {}), key=lambda d: (DURUM_AD.index(d) if d in DURUM_AD else 99, d)):
            h = harita[sinif][durum]
            s.append("| %s | %s | %d | %d | %d | %d |" % (sinif, durum, h["dizi"], h["temiz"], h["bulgu"], len(h["yanit_turleri"])))
    return "\n".join(s)


def main():
    import argparse
    from collections import Counter
    ap = argparse.ArgumentParser(description="Prosedür geçiş dizileri: listele ya da kayıttan geçiş haritası çıkar")
    ap.add_argument("--siniflar", default=",".join(SINIFLAR))
    ap.add_argument("--harita", default=None, help="kayit.jsonl yolu (birden çok ise virgüllü)")
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    if a.harita:
        toplam, satirlar = {}, []
        for yol in a.harita.split(","):
            h, s = gecis_haritasi(yol)
            satirlar += s
            for sinif, d in h.items():
                for durum, v in d.items():
                    t = toplam.setdefault(sinif, {}).setdefault(durum, {"dizi": 0, "temiz": 0, "bulgu": 0, "yanit_turleri": {}})
                    for k in ("dizi", "temiz", "bulgu"):
                        t[k] += v[k]
                    for y, n in v["yanit_turleri"].items():
                        t["yanit_turleri"][y] = t["yanit_turleri"].get(y, 0) + n
        print(harita_tablosu(toplam))
        if a.json:
            json.dump({"harita": toplam, "satirlar": satirlar}, open(a.json, "w"), ensure_ascii=False, indent=1)
        return
    liste = diziler(tuple(a.siniflar.split(",")))
    print(len(liste), dict(Counter(ad.split("|")[0] for ad, _ in liste)))
    print("en uzun dizi: %d adım" % max(len(d) for _, d in liste))


if __name__ == "__main__":
    main()
