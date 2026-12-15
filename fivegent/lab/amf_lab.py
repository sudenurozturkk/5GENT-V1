"""Canlı AMF labı: ASan+UBSan'lı Open5GS AMF (ve kayıt akışı için gereken NRF/AUSF/UDM/UDR/PCF/NSSF + yerel MongoDB)
kum havuzunda çalıştırılır; saf Python gNB/UE istemcisi NGAP/NAS-5GS mesaj DİZİLERİ gönderir.

Kanıt: (a) AMF süreci ölür ve ASan/UBSan/ogs_assert raporu bırakır; (b) süreç yaşar ama yeni bir SCTP derneğinde
NG Setup'a yanıt vermez (kilitlenme/DoS). Altyapı NF'lerinden biri ölürse bu da kaydedilir (girdi AMF'den geçerek ulaşmıştır).

Dizi biçimi (JSON; model ya da kural tabanlı tarama üretir, depoya ham çökme girdisi değil bu tanım yazılır):
  {"gnb": 0, "ue": 0, "ileti": <ngap şablonu | sctp_kapat | sctp_abort | bekle | ham>, "nas": <nas iletisi>,
   "parametre": {...}, "mutasyon": [...NGAP kap işlemleri], "kes": n, "nas_mutasyon": [...], "nas_kes": n,
   "koruma": "oto" | "duz" | "mac_boz", "sayac": n, "sht": n, "tekrar": <önceki adım no>, "bekle": sn}

Kapsam: yalnız bu kum havuzunda, 127.0.0.x üzerinde kendi başlattığımız süreçler. Gerçek ağa dokunulmaz.
"""
import copy
import glob
import json
import os
import signal
import socket
import subprocess
import sys
import time

_BU = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(_BU, "..", "hat")))
sys.path.insert(0, os.path.join(_BU, "..", "guvenlik"))
import siniflandirici  # noqa: E402
import yalitim as _yalitim  # noqa: E402
from . import nas5g  # noqa: E402
from . import ngap  # noqa: E402
from . import sctp_udp  # noqa: E402

# Test aboneleri (kendi yazdığımız anahtarlar; UERANSIM örnek değerleriyle aynı biçim)
K = bytes.fromhex("465b5ce8b199b49faa5f0a2ee238a6bc")
OPC = bytes.fromhex("e8ed289deba952e4283b54e88e6183ca")
MCC, MNC = "001", "01"
ABONE_SAYISI = 4


def imsi(ue):
    return "%s%s%010d" % (MCC, MNC, ue + 1)


ADRES = {"nrf": "127.0.0.10", "ausf": "127.0.0.11", "udm": "127.0.0.12", "pcf": "127.0.0.13", "nssf": "127.0.0.14",
         "udr": "127.0.0.20", "amf": "127.0.0.5", "smf": "127.0.0.4", "upf": "127.0.0.7"}
NGAP_ADRES = "127.0.0.1"      # usrsctp bağlanacağı adresin arayüze atanmış olmasını ister; kum havuzunda lo'da yalnız .1 var

_LOG = "logger:\n  file:\n    path: {dizin}/{nf}.log\n  level: info\n"
_SBI = "  sbi:\n    server:\n      - address: {adres}\n        port: 7777\n"
_NRF_ISTEMCI = "    client:\n      nrf:\n        - uri: http://127.0.0.10:7777\n"
YAML = {
    "nrf": _LOG + "nrf:\n  serving:\n    - plmn_id: {{ mcc: 001, mnc: 01 }}\n" + _SBI,
    "udr": "db_uri: mongodb://127.0.0.1/open5gs\n" + _LOG + "udr:\n" + _SBI + _NRF_ISTEMCI,
    "udm": _LOG + "udm:\n" + _SBI + _NRF_ISTEMCI,
    "ausf": _LOG + "ausf:\n" + _SBI + _NRF_ISTEMCI,
    "pcf": "db_uri: mongodb://127.0.0.1/open5gs\n" + _LOG + "pcf:\n" + _SBI + _NRF_ISTEMCI,
    "nssf": _LOG + "nssf:\n" + _SBI + _NRF_ISTEMCI + "      nsi:\n        - uri: http://127.0.0.10:7777\n"
            "          s_nssai:\n            sst: 1\n",
    "amf": _LOG + "global:\n  max:\n    ue: 64\n    peer: 16\namf:\n" + _SBI + _NRF_ISTEMCI +
    "  ngap:\n    server:\n      - address: {ngap}\n"
    "  guami:\n    - plmn_id: {{ mcc: 001, mnc: 01 }}\n      amf_id: {{ region: 2, set: 1 }}\n"
    "  tai:\n    - plmn_id: {{ mcc: 001, mnc: 01 }}\n      tac: 1\n"
    "  plmn_support:\n    - plmn_id: {{ mcc: 001, mnc: 01 }}\n      s_nssai:\n        - sst: 1\n"
    "  security:\n    integrity_order: [ NIA2, NIA1, NIA0 ]\n    ciphering_order: [ NEA0, NEA1, NEA2 ]\n"
    "  network_name:\n    full: Open5GS\n  amf_name: open5gs-amf0\n"
    "  time:\n    t3512:\n      value: 540\n",
}
YAML["smf"] = (_LOG + "global:\n  max:\n    ue: 64\nsmf:\n" + _SBI + _NRF_ISTEMCI +
               "  pfcp:\n    server:\n      - address: {adres}\n    client:\n      upf:\n        - address: %s\n"
               "  gtpu:\n    server:\n      - address: {adres}\n"
               "  session:\n    - subnet: 10.45.0.0/16\n      gateway: 10.45.0.1\n"
               "  dns:\n    - 8.8.8.8\n  mtu: 1400\n" % ADRES["upf"])
ALTYAPI = ("nrf", "udr", "udm", "ausf", "pcf", "nssf")
YAML["upf"] = (_LOG + "global:\n  max:\n    ue: 64\nupf:\n  pfcp:\n    server:\n      - address: {adres}\n    client:\n"
               "  gtpu:\n    server:\n      - address: {adres}\n"
               "  session:\n    - subnet: 10.45.0.0/16\n      gateway: 10.45.0.1\n")
ALTYAPI_GERCEK_UPF = ALTYAPI + ("upf", "smf")   # sahte UPF yerine gerçek open5gs-upfd (ogstun gerekir; ağ ad alanında koşun)


class _BosUP:
    """Gerçek UPF kipinde sahte UPF'nin arayüzünü tutan boş nesne (bozma/susturma/gecikme ayarları etkisizdir)."""
    mutasyon = {}
    sessiz = {}
    gecikme = 0.0
    kurulus_sayisi = 0

    def baslat(self):
        pass

    def durdur(self):
        pass

    def sifirla(self, *a, **k):
        pass

    def rapor_gonder(self, *a, **k):
        return False


ALTYAPI_PDU = ALTYAPI + ("smf",)   # PDU oturumu için SMF; PFCP eşi olarak sahte UPF (pfcp_up.SahteUP)
# UBSan bastırmaları (yalnız kurtarılabilir derlenmiş denetimlerde etkilidir; bkz. amf_derle.sh). Bulgu kaydı:
# vendored asn1c aper_opentype.c:43 — sıfır uzunluklu açık türde NULL+0 işaretçi aritmetiği (bellek erişimi yok).
UBSAN_BASTIR = ("pointer-overflow:aper_opentype.c",)


def mongo_komutu(ikili, dizin):
    """MongoDB uyumlu veritabanı başlatma komutu. ikili adı 'ferretdb' içeriyorsa FerretDB (SQLite arka ucu) kullanılır:
    resmi MongoDB indirme sunucusuna erişilemeyen kum havuzlarında açık kaynak bir yedek."""
    os.makedirs(os.path.join(dizin, "db"), exist_ok=True)
    if "ferretdb" in os.path.basename(ikili).lower():
        return [ikili, "--handler=sqlite", "--sqlite-url=file:" + os.path.join(dizin, "db") + "/",
                "--listen-addr=127.0.0.1:27017", "--state-dir=" + dizin, "--telemetry=disable", "--log-level=WARN"]
    return [ikili, "--dbpath", os.path.join(dizin, "db"), "--bind_ip", "127.0.0.1", "--port", "27017", "--quiet"]


def abone_belgesi(i):
    return {"schema_version": 1, "imsi": imsi(i), "msisdn": [], "imeisv": [], "mme_host": [], "mm_realm": [],
            "purge_flag": [],
            "slice": [{"sst": 1, "default_indicator": True, "session": [{
                "name": "internet", "type": 3, "qos": {"index": 9, "arp": {"priority_level": 8, "pre_emption_capability": 1,
                                                                          "pre_emption_vulnerability": 2}},
                "ambr": {"downlink": {"value": 1000000000, "unit": 0}, "uplink": {"value": 1000000000, "unit": 0}},
                "pcc_rule": []}]}],
            "security": {"k": K.hex(), "op": None, "opc": OPC.hex(), "amf": "8000", "sqn": 64},
            "ambr": {"downlink": {"value": 1000000000, "unit": 0}, "uplink": {"value": 1000000000, "unit": 0}},
            "access_restriction_data": 32, "network_access_mode": 0, "subscriber_status": 0,
            "operator_determined_barring": 0, "subscribed_rau_tau_timer": 12, "__v": 0}


def _port_acik(adres, port, zaman=0.3):
    s = socket.socket()
    s.settimeout(zaman)
    try:
        s.connect((adres, port))
        return True
    except OSError:
        return False
    finally:
        s.close()


# ====================================================================== mutasyon uygulayıcıları
def ngap_mutasyon(kap, islemler):
    """kap üzerinde (ngap.kap_coz çıktısı) yerinde değişiklik. Desteklenen işlemler belgede."""
    for m in islemler or []:
        isl = m.get("islem")
        iid = ngap.ID.get(m.get("id"), m.get("id"))
        hedefler = [x for x in kap["ies"] if x["id"] == iid]
        if isl == "ie_sil":
            kap["ies"] = [x for x in kap["ies"] if x["id"] != iid]
        elif isl == "cogalt" and hedefler:
            i = kap["ies"].index(hedefler[0])
            kap["ies"].insert(i + 1, copy.deepcopy(hedefler[0]))
        elif isl == "ie_deger" and hedefler:
            hedefler[0]["deger"] = bytes.fromhex(m.get("hex", ""))
            hedefler[0].pop("uzunluk", None)
        elif isl == "ie_bayt" and hedefler:
            d = bytearray(hedefler[0]["deger"])
            k = int(m.get("konum", 0))
            if 0 <= k < len(d):
                d[k] = int(m.get("deger", 0xFF)) & 0xFF
            hedefler[0]["deger"] = bytes(d)
        elif isl == "uzunluk_boz" and hedefler:
            hedefler[0]["uzunluk"] = int(m["uzunluk"])
        elif isl == "kritiklik" and hedefler:
            hedefler[0]["kritiklik"] = int(m.get("deger", 0))
        elif isl == "ie_ekle":
            kap["ies"].append({"id": int(iid), "kritiklik": int(m.get("kritiklik", 0)), "deger": bytes.fromhex(m.get("hex", "00"))})
        elif isl == "sira_ters":
            kap["ies"].reverse()
        elif isl == "sayi_boz":
            kap["sayi"] = int(m["sayi"])
        elif isl == "govde_uzunluk":
            kap["govde_uzunluk"] = int(m["uzunluk"])
        elif isl == "kod_boz":
            kap["kod"] = int(m["kod"])
        elif isl == "secim_boz":
            kap["secim"] = int(m["secim"])
        elif isl == "ek_bit":
            kap["ek_bit"] = 1
    return kap


def nas_mutasyon(ileti, islemler):
    for m in islemler or []:
        isl = m.get("islem")
        hedefler = [x for x in ileti["ies"] if x["ad"] == m.get("ad")]
        if isl == "ie_sil":
            ileti["ies"] = [x for x in ileti["ies"] if x["ad"] != m.get("ad")]
        elif isl == "cogalt" and hedefler:
            i = ileti["ies"].index(hedefler[0])
            ileti["ies"].insert(i + 1, copy.deepcopy(hedefler[0]))
        elif isl == "ie_deger" and hedefler:
            hedefler[0]["deger"] = bytes.fromhex(m.get("hex", ""))
        elif isl == "uzunluk_boz" and hedefler:
            hedefler[0]["uzunluk"] = int(m["uzunluk"])
        elif isl == "ie_ekle":
            ileti["ies"].append(nas5g.ie("ek", m.get("bicim", "TLV"), bytes.fromhex(m.get("hex", "")), int(m.get("iei", 0x7F))))
        elif isl == "tur_boz":
            ileti["tur"] = int(m["tur"])
        elif isl == "sira_ters":
            ileti["ies"].reverse()
    return ileti


# ====================================================================== gNB/UE istemcisi
class UE:
    def __init__(self, no):
        self.no = no
        self.supi = imsi(no)
        self.ran_ue_id = 1000 + no
        self.amf_ue_id = None
        self.aka = None
        self.guv = None
        self.guti = None
        self.ngksi = 7
        self.son_dl = []


class Istemci:
    """Bir dizinin yürütüldüğü durum: gNB dernekleri, UE bağlamları, gönderilen baytlar (yeniden oynatma için)."""

    def __init__(self, lab, kayit=None):
        self.lab = lab
        self.gnbler = {}
        self.ueler = {}
        self.gonderilen = {}
        self.kayit = kayit          # kâhin için JSON satır yazıcı (sözlük alır)
        self.dondurulan = set()
        self.t0 = time.time()

    def gnb(self, i):
        g = self.gnbler.get(i)
        if g is None or not g.acik:
            if g is not None:
                try:
                    g.kapat(abort=True)
                except OSError:
                    pass
            g = sctp_udp.tasiyici(self.lab.tasiyici, "127.0.0.%d" % (50 + int(i) % 50), self.lab.ngap_adres)
            if not g.baglan(2.0):
                g.kapat(abort=True)
                raise ConnectionError("SCTP derneği kurulamadı (gNB %s)" % i)
            self.gnbler[i] = g
        return g

    def ue(self, i):
        if i not in self.ueler:
            self.ueler[i] = UE(int(i) % ABONE_SAYISI)
            self.ueler[i].ran_ue_id = 1000 + int(i)
        return self.ueler[i]

    def kapat(self):
        for nf in list(self.dondurulan):        # dondurulmuş NF dizi sonunda mutlaka çözülür
            p = self.lab.surecler.get(nf)
            if p is not None and p.poll() is None:
                os.kill(p.pid, signal.SIGCONT)
        self.dondurulan.clear()
        for g in self.gnbler.values():
            try:
                g.kapat(abort=False)
            except OSError:
                pass
        self.gnbler = {}

    # ------------------------------------------------------------ NAS üretimi
    def nas_uret(self, u, ad, p):
        kimlik = nas5g.suci(MCC, MNC, u.supi[5:])
        if ad == "kayit_istegi":
            return nas5g.registration_request(bytes.fromhex(p["kimlik"]) if p.get("kimlik") else kimlik,
                                              ngksi=p.get("ngksi", 7), kayit_turu=p.get("kayit_turu", 1),
                                              ea=p.get("ea", 0xE0), ia=p.get("ia", 0x60))
        if ad == "kayit_istegi_guti":
            return nas5g.registration_request(u.guti or kimlik, ngksi=u.ngksi if u.guv else 7, kayit_turu=p.get("kayit_turu", 3))
        if ad == "kd_yaniti":
            rs = u.aka["res_star"] if u.aka else b"\x00" * 16
            return nas5g.authentication_response(bytes.fromhex(p["res_star"]) if p.get("res_star") else rs)
        if ad == "kd_hatasi":
            return nas5g.authentication_failure(p.get("neden", 21), bytes.fromhex(p["auts"]) if p.get("auts") else None)
        if ad == "gm_tamam":
            kap = nas5g.kodla(nas5g.registration_request(kimlik)) if p.get("kap", True) else None
            return nas5g.security_mode_complete(kap=kap)
        if ad == "gm_red":
            return nas5g.security_mode_reject(p.get("neden", 23))
        if ad == "kayit_tamam":
            return nas5g.registration_complete()
        if ad == "kimlik_yaniti":
            return nas5g.identity_response(kimlik)
        if ad == "kayit_silme":
            return nas5g.deregistration_request(u.guti or kimlik, ngksi=u.ngksi if u.guv else 7, kapanis=p.get("kapanis", False))
        if ad == "ue_kayitsil_kabul":
            return nas5g.deregistration_accept_ue_term()
        if ad == "hizmet_istegi":
            s = u.guti[-7:] if u.guti and len(u.guti) >= 11 else b"\x00\x40\x01\x00\x00\x00\x01"
            return nas5g.service_request(bytes([0xF4]) + s[-6:], ngksi=u.ngksi, hizmet=p.get("hizmet", 1))
        if ad == "yap_tamam":
            return nas5g.configuration_update_complete()
        if ad == "gmm_durum":
            return nas5g.gmm_status(p.get("neden", 111))
        if ad == "ul_nas_pdu":
            gsm = nas5g.pdu_session_establishment_request(p.get("gsm_psi", p.get("psi", 1)), p.get("pti", 1))
            gsm = nas_mutasyon(gsm, p.get("gsm_mutasyon"))      # iç 5GSM iletisine IE mutasyonu (pdu sınıfı)
            yuk = bytes.fromhex(p["gsm_hex"]) if p.get("gsm_hex") is not None else nas5g.kodla(gsm)
            if p.get("gsm_kes"):
                yuk = yuk[:p["gsm_kes"]]
            return nas5g.ul_nas_transport(yuk, psi=p.get("psi", 1), istek_turu=p.get("istek_turu", 1),
                                          dnn=p.get("dnn", "internet"), sst=p.get("sst", 1), kap_turu=p.get("kap_turu", 1))
        if ad == "ul_nas_gsm":      # var olan oturum üzerindeki 5GSM iletisi (bırakma, değiştirme, durum...)
            gsm = nas5g.gsm_ileti(p.get("gsm_tur", "birakma_istegi"), p.get("gsm_psi", p.get("psi", 1)), p.get("pti", 2),
                                  p.get("neden"), p.get("gsm_ies"))
            return nas5g.ul_nas_transport(nas5g.kodla(gsm), psi=p.get("psi", 1), istek_turu=p.get("istek_turu"),
                                          dnn=p.get("dnn"), sst=p.get("sst"), kap_turu=p.get("kap_turu", 1))
        if ad == "bildirim_yaniti":
            return nas5g.notification_response()
        raise ValueError("bilinmeyen NAS iletisi: %s" % ad)

    def nas_bayt(self, u, adim):
        p = adim.get("parametre") or {}
        if adim.get("nas_hex") is not None:
            return bytes.fromhex(adim["nas_hex"]), {"ad": "ham"}
        ileti = self.nas_uret(u, adim["nas"], p)
        ileti = nas_mutasyon(ileti, adim.get("nas_mutasyon"))
        duz = nas5g.kodla(ileti)
        if adim.get("nas_kes") is not None:
            duz = duz[:int(adim["nas_kes"])]
        ozet = {"ad": adim["nas"], "ieler": [x["ad"] for x in ileti["ies"]],
                "nas_ie": {"guvenlik_basligi": 0, "ngksi": u.ngksi if u.guv else 7}}
        koruma = adim.get("koruma", "oto")
        if u.guv is not None and koruma != "duz":
            sht = adim.get("sht", 4 if adim["nas"] == "gm_tamam" else 2)
            sayac = u.guv.ul_sayac if adim.get("sayac") is None else int(adim["sayac"])
            veri = u.guv.koru(duz, sht=sht, sayac=adim.get("sayac"), mac_boz=(koruma == "mac_boz"))
            ozet["korumali"] = sht
            ozet["nas_ie"].update(guvenlik_basligi=sht, nas_count=sayac & 0xFFFFFF)
            return veri, ozet
        return duz, ozet

    # ------------------------------------------------------------ NGAP üretimi
    def ngap_bayt(self, adim, u, nas):
        ad, p = adim["ileti"], adim.get("parametre") or {}
        ngap.LISTE_KOPYA = int(p.get("liste_kopya", 0))      # PDU oturum listesi öğelerini yinele
        amf = p.get("amf_ue_id", u.amf_ue_id if u and u.amf_ue_id is not None else 0x7FFFFF)
        ran = p.get("ran_ue_id", u.ran_ue_id if u else 1)
        if ad == "ng_setup":
            return ngap.ng_setup_request(gnb_id=p.get("gnb_id", 1 + int(adim.get("gnb", 0))))
        if ad == "initial_ue":
            return ngap.initial_ue_message(ran, nas, neden=p.get("neden", "mo-Signalling"))
        if ad == "ul_nas":
            return ngap.uplink_nas_transport(amf, ran, nas)
        if ad == "nas_iletilemedi":
            return ngap.nas_non_delivery_indication(amf, ran, nas)
        if ad in ngap.UE_SABLONLARI:
            return ngap.SABLONLAR[ad](amf, ran)
        if ad in ("amf_yapilandirma_onay", "ran_yapilandirma_aktar"):
            return ngap.SABLONLAR[ad]()
        if ad == "baglam_birak_iste":
            return ngap.ue_context_release_request(amf, ran)
        if ad == "pdu_kurulum_yanit":
            aktarim = (bytes.fromhex(p["aktarim_hex"]) if p.get("aktarim_hex") is not None
                       else ngap.kurulum_yanit_aktarimi(p.get("gnb_ip", "127.0.0.50"), p.get("teid", 1), p.get("qfi", 1)))
            return ngap.pdu_session_resource_setup_response(amf, ran, p.get("psi", 1), aktarim)
        if ad == "ng_reset":
            if p.get("kismi"):
                return ngap.ng_reset(False, amf_ue_id=amf, ran_ue_id=ran)
            return ngap.ng_reset(True)
        if ad == "hata_bildir":
            return ngap.error_indication(amf if p.get("amf", True) else None, ran if p.get("ran", True) else None)
        if ad == "ran_yapilandirma":
            return ngap.ran_configuration_update()
        raise ValueError("bilinmeyen NGAP iletisi: %s" % ad)

    # ------------------------------------------------------------ DL işleme
    def _dl_isle(self, gi, ileti):
        o = ngap.coz(ileti)
        ozet = {"islem": o.get("ad") or o.get("islem"), "gnb": gi}
        nas = o.get("NAS-PDU")
        hedef = None
        ran = o.get("RAN-UE-NGAP-ID")
        ids = o.get("UE-NGAP-IDs")
        if ran is None and isinstance(ids, tuple) and ids[0] == "uE-NGAP-ID-pair":
            ran = ids[1].get("rAN-UE-NGAP-ID")
        for u in self.ueler.values():
            if ran is not None and u.ran_ue_id == ran:
                hedef = u
        if hedef is not None and o.get("AMF-UE-NGAP-ID") is not None:
            hedef.amf_ue_id = o["AMF-UE-NGAP-ID"]
        if "Cause" in o:
            ozet["neden"] = str(o["Cause"])
        nas_ie = None
        if nas is not None and hedef is not None:
            n = nas5g.coz(nas)
            nas_ie = {"guvenlik_basligi": n.get("sht", 0)}
            if n.get("sht"):
                ic = n.get("ic") or {}
                if hedef.guv is not None and n["sht"] in (2, 4):
                    try:
                        ic = nas5g.coz(hedef.guv.ac(nas))
                    except Exception:                 # şifre çözme hatası: özet yeter
                        pass
                n = ic
            ozet["nas"] = n.get("ad")
            if n.get("neden") is not None:
                ozet["nas_neden"] = n["neden"]
                nas_ie["neden"] = n["neden"]
            if n.get("ad") == "security_mode_command":
                nas_ie.update(nia="NIA%d" % n["butunluk"], nea="NEA%d" % n["sifreleme"], ngksi=n.get("ngksi"))
            elif n.get("ngksi") is not None:
                nas_ie["ngksi"] = n["ngksi"]
            self._nas_durum(hedef, n)
        self._kaydet("dl", gi, hedef, o, ozet.get("nas"), nas_ie)
        return ozet

    def _nas_durum(self, u, n):
        ad = n.get("ad")
        if ad == "authentication_request" and n.get("rand") and n.get("autn") and nas5g.KRIPTO:
            u.aka = nas5g.aka(K, OPC, n["rand"], n["autn"], u.supi, nas5g.sn_adi(MCC, MNC))
            u.ngksi = n.get("ngksi", 0)
            u.aka["abba"] = n.get("abba") or b"\x00\x00"
        elif ad == "security_mode_command" and u.aka:
            kamf = nas5g.kamf(u.aka["kseaf"], u.supi, u.aka.get("abba", b"\x00\x00"))
            kenc, kint = nas5g.nas_anahtarlari(kamf, n["sifreleme"], n["butunluk"])
            u.guv = nas5g.Guvenlik(kenc, kint, n["sifreleme"], n["butunluk"])
            u.guv.dl_sayac = 1           # SMC, DL sayaç 0 ile geldi
        elif ad == "registration_accept" and n.get("guti"):
            u.guti = n["guti"]

    def _kaydet(self, yon, gi, u, o, nas_ad, nas_ie=None):
        if not self.kayit:
            return
        z = round(time.time() - self.t0, 4)
        ue_k = {"ran_ue_ngap_id": u.ran_ue_id, "amf_ue_ngap_id": u.amf_ue_id, "supi": u.supi} if u else None
        ies = {}
        for k in ("AMF-UE-NGAP-ID", "RAN-UE-NGAP-ID", "Cause"):
            if k in o:
                ies[k] = str(o[k]) if k == "Cause" else o[k]
        self.kayit({"protokol": "NGAP", "yon": yon, "mesaj": o.get("ad") or o.get("islem"), "ie_idler": o.get("ie_idler"),
                    "ieler": ies, "ue": ue_k, "gnb": gi, "zaman": z})
        if nas_ad:
            self.kayit({"protokol": "NAS-5GS", "yon": yon, "mesaj": nas_ad, "ue": ue_k, "gnb": gi, "zaman": z,
                        "nas_ie": nas_ie or {}})

    def al(self, gi, zaman, en_az=1):
        g = self.gnbler.get(gi)
        if g is None:
            return []
        out = []
        for _, _, ileti in g.al(zaman, en_az=en_az):
            out.append(self._dl_isle(gi, ileti))
        return out

    # ------------------------------------------------------------ adım
    def adim(self, i, adim):
        gi = adim.get("gnb", 0)
        ad = adim.get("ileti")
        if ad == "bekle":
            time.sleep(min(30.0, float(adim.get("bekle", 1.0))))
            return {"adim": i, "ileti": ad, "yanit": [y for k in list(self.gnbler) for y in self.al(k, 0.05, 99)]}
        if ad in ("sctp_kapat", "sctp_abort"):
            g = self.gnbler.pop(gi, None)
            if g is not None:
                g.kapat(abort=(ad == "sctp_abort"))
            return {"adim": i, "ileti": ad}
        if ad == "up_ayar":         # sahte UPF'in sonraki PFCP yanıtlarını boz / sustur (SMF'in N4 yüzeyi)
            if self.lab.up is None:
                return {"adim": i, "hata": "up_ayar: sahte UPF yok (AmfLab(pdu=True) gerekir)"}
            self.lab.up.mutasyon = dict(adim.get("mutasyon") or {})
            self.lab.up.sessiz = dict(adim.get("sessiz") or {})
            self.lab.up.gecikme = float(adim.get("gecikme_ms", 0)) / 1000.0     # oturum yanıtlarına sabit gecikme
            return {"adim": i, "ileti": ad}
        if ad == "vekil_ayar":      # gecikme vekilinin "yanıt gelmeden kes" süresi (AmfLab.vekil ile vekil kurulmuş NF için)
            v = getattr(self.lab, "_vekiller", {}).get(adim.get("nf"))
            if v is None:
                return {"adim": i, "hata": "vekil_ayar: %s için vekil yok" % adim.get("nf")}
            v.kes = float(adim.get("kes_ms", 0)) / 1000.0
            return {"adim": i, "ileti": ad, "kesilen": v.kesilen}
        if ad == "up_yeniden_basla":    # sahte UPF yeniden başlamış gibi: yeni Recovery Time Stamp'li Heartbeat Request
            if self.lab.up is None:
                return {"adim": i, "hata": "up_yeniden_basla: sahte UPF yok"}
            ok = self.lab.up.yeniden_basla()
            time.sleep(float(adim.get("bekle", 0.5)))
            return {"adim": i, "ileti": ad, "gonderildi": ok}
        if ad == "up_rapor":        # sahte UPF'ten SMF'e Session Report Request
            if self.lab.up is None:
                return {"adim": i, "hata": "up_rapor: sahte UPF yok"}
            ok = self.lab.up.rapor_gonder(mutasyon=adim.get("mutasyon") or ())
            time.sleep(float(adim.get("bekle", 0.3)))
            return {"adim": i, "ileti": ad, "gonderildi": ok}
        if ad in ("nf_dondur", "nf_coz"):   # altyapı NF'sini SIGSTOP/SIGCONT ile geciktir (NF'ler arası geç yanıt)
            p = self.lab.surecler.get(adim.get("nf"))
            if p is None or p.poll() is not None or adim.get("nf") == "amf":
                return {"adim": i, "hata": "%s: NF yok ya da izinli değil: %s" % (ad, adim.get("nf"))}
            os.kill(p.pid, signal.SIGSTOP if ad == "nf_dondur" else signal.SIGCONT)
            (self.dondurulan.add if ad == "nf_dondur" else self.dondurulan.discard)(adim["nf"])
            time.sleep(float(adim.get("bekle", 0.0)))
            return {"adim": i, "ileti": ad, "nf": adim["nf"],
                    "yanit": [y for k in list(self.gnbler) for y in self.al(k, 0.05, 99)]}
        if ad == "sbi":             # çekirdek içi eş (komşu NF) rolünde SBI isteği; tehdit modeli: SBI ağına erişim
            return self._sbi(i, adim)
        g = self.gnb(gi)
        u = self.ue(adim.get("ue", 0)) if ad not in ("ng_setup", "ng_reset", "ran_yapilandirma", "amf_yapilandirma_onay",
                                                     "ran_yapilandirma_aktar") or adim.get("ue") is not None else None
        if adim.get("tekrar") is not None:
            veri = self.gonderilen.get(int(adim["tekrar"]))
            if veri is None:
                return {"adim": i, "hata": "tekrar: adım %s gönderilmemiş" % adim["tekrar"]}
            nas_ozet = {"ad": "tekrar"}
        elif ad == "ham":
            veri, nas_ozet = bytes.fromhex(adim.get("hex", "")), None
        else:
            nas, nas_ozet = (None, None)
            if adim.get("nas") or adim.get("nas_hex") is not None:
                nas, nas_ozet = self.nas_bayt(u, adim)
            veri = self.ngap_bayt(adim, u, nas)
            if adim.get("mutasyon"):
                veri = ngap.kap_kodla(ngap_mutasyon(ngap.kap_coz(veri), adim["mutasyon"]))
        if adim.get("kes") is not None:
            veri = veri[:int(adim["kes"])]
        self.gonderilen[i] = veri
        o = ngap.coz(veri) if adim.get("mutasyon") is None and adim.get("kes") is None else {"islem": ad}
        self._kaydet("ul", gi, u, dict(o, ad=o.get("ad") or ad), (nas_ozet or {}).get("ad"), (nas_ozet or {}).get("nas_ie"))
        g.gonder(veri)
        yanit = self.al(gi, float(adim.get("bekle", self.lab.yanit_zaman)))
        # yanıt bekleyen akışlarda geç gelen ikinci iletiler (ör. ICS isteğinden sonra Configuration Update)
        r = {"adim": i, "ileti": ad, "nas": (nas_ozet or {}).get("ad"), "bayt": len(veri), "yanit": yanit}
        if not g.acik:
            r["sctp"] = g.kapanis
        return r


    def _sbi(self, i, adim):
        """{"ileti": "sbi", "nf": "amf"|"smf"|..., "yontem": "POST", "yol": "/namf-callback/v1/{supi}/dereg-notify",
        "govde": {...}|"ham dizge", "icerik": "application/json"}. Yol/gövdede {supi} {psi} {amf_ue_id} {guti} doldurulur.
        curl ile HTTP/2 (prior knowledge) düz metin; yalnız lab'ın 127.0.0.x adreslerine."""
        u = self.ue(adim.get("ue", 0))
        nf = adim.get("nf", "amf")
        if nf not in ADRES:
            return {"adim": i, "hata": "sbi: bilinmeyen NF %s" % nf}
        deg = {"supi": "imsi-" + u.supi, "psi": str((adim.get("parametre") or {}).get("psi", 1)),
               "amf_ue_id": str(u.amf_ue_id or 0), "guti": "5g-guti-" + (u.guti.hex() if u.guti else "00f110020040c0000001")}

        def doldur(m):
            for k, v in deg.items():
                m = m.replace("{" + k + "}", v)
            return m
        govde = adim.get("govde")
        if isinstance(govde, (dict, list)):
            govde = json.dumps(govde)
        govde = doldur(govde or "")
        # {oturum}: SMF'in güncel oturum dizini (sm-policy-notify başvurusu). Sahte UPF'in saydığı kuruluş sayısından
        # tahmin edilir; 404 gelirse komşu değerler denenir (var olmayan başvuruya istek SMF'te yalnız uyarı üretir).
        n = getattr(getattr(self.lab, "up", None), "kurulus_sayisi", 0) or 1
        if "{oturum}" in adim.get("yol", "") + govde:
            k = getattr(self.lab, "_oturum_kayma", 0)          # sayaç ile gerçek dizin arasında son görülen fark
            adaylar = [n + k] + [n + k + d for d in range(1, 13)] + [n + k - d for d in range(1, 6)]
            # SMF çöküp yeniden başladıysa dizin 1'e döner ama sayaç dönmez: yakın adaylar tutmazsa tüm aralık denenir
            adaylar += [x for x in range(1, 65) if x not in adaylar]
        else:
            adaylar = [n]
        kod = "000"
        for aday in adaylar:
            if aday < 1:
                continue
            url = "http://%s:7777%s" % (ADRES[nf], doldur(adim.get("yol", "/")).replace("{oturum}", str(aday)))
            komut = ["curl", "-s", "--http2-prior-knowledge", "-m", str(adim.get("zaman", 3)), "-o", "/dev/null", "-w", "%{http_code}",
                     "-X", adim.get("yontem", "POST"), url]
            if adim.get("parcalar"):
                # çok parçalı (multipart/related): JSON gövde + ikili parçalar [{"kimlik": "5gsm", "tur": "application/vnd.3gpp.5gnas",
                # "hex": "..."}]; gerçek N1/N2 yükleriyle SBI eşi konumundan istek. İkili gövde dosyadan verilir.
                sinir = "5gent-sinir"
                ham = ("--%s\r\nContent-Type: application/json\r\n\r\n%s\r\n" % (sinir, govde.replace("{oturum}", str(aday)))).encode()
                for pr in adim["parcalar"]:
                    ham += ("--%s\r\nContent-Type: %s\r\nContent-Id: %s\r\n\r\n" % (sinir, pr.get("tur", "application/vnd.3gpp.ngap"),
                                                                                   pr["kimlik"])).encode()
                    ham += bytes.fromhex(pr.get("hex", "")) + b"\r\n"
                ham += ("--%s--\r\n" % sinir).encode()
                dosya = os.path.join(self.lab.calisma, "sbi-govde.bin")
                with open(dosya, "wb") as f:
                    f.write(ham)
                komut += ["-H", "content-type: multipart/related; boundary=" + sinir, "--data-binary", "@" + dosya]
            elif govde or adim.get("yontem", "POST") in ("POST", "PUT", "PATCH"):
                komut += ["-H", "content-type: " + adim.get("icerik", "application/json"),
                          "--data-binary", govde.replace("{oturum}", str(aday))]
            try:
                r = subprocess.run(komut, capture_output=True, text=True, timeout=6, env={"PATH": "/usr/bin:/bin"})
                kod = r.stdout.strip() or "000"
            except subprocess.TimeoutExpired:
                kod = "zaman-asimi"
            if kod != "404":
                if len(adaylar) > 1:
                    self.lab._oturum_kayma = aday - n
                break
        if self.kayit:
            self.kayit({"protokol": "SBI", "yon": "ic", "mesaj": adim.get("ad") or adim.get("yol"), "hedef": nf, "durum": kod,
                        "zaman": round(time.time() - self.t0, 4)})
        time.sleep(float(adim.get("bekle", 0.2)))
        yanit = [y for k in list(self.gnbler) for y in self.al(k, 0.05, 99)]
        return {"adim": i, "ileti": "sbi", "hedef": nf, "http": kod, "yanit": yanit}


# ====================================================================== lab yöneticisi
class AmfLab:
    def __init__(self, insa, calisma, mongod=None, tasiyici="udp", ngap_adres=NGAP_ADRES, pdu=False, gercek_upf=False):
        self.insa = os.path.abspath(insa)
        self.pdu = pdu
        self.gercek_upf = bool(pdu and gercek_upf)
        self.altyapi = (ALTYAPI_GERCEK_UPF if self.gercek_upf else ALTYAPI_PDU) if pdu else ALTYAPI
        self.up = _BosUP() if self.gercek_upf else None
        self.calisma = os.path.abspath(calisma)
        self.mongod = mongod
        self.tasiyici = tasiyici
        self.ngap_adres = ngap_adres
        self.yanit_zaman = 1.5
        self.asan_ek = None             # ek ASAN_OPTIONS (ör. "quarantine_size_mb=16": bellek ölçümünde karantina payını küçültür)
        self.zamanlayici = None         # sn; verilirse AMF NAS zamanlayıcıları bu değere kısaltılır
        self.vekil = {}                 # {nf: ms}: NF'nin SBI bağlantısına yön başına sabit gecikme (gecikme_vekili)
        self._vekiller = {}
        self.ileti_suresi_ms = None     # ms; verilirse AMF'nin SBI istemci bekleme süresi
        self.kapsam_dizini = None
        self.surecler = {}
        self.ciktilar = {}
        self.ubsan_bastir = UBSAN_BASTIR
        os.makedirs(self.calisma, exist_ok=True)

    def ikili(self, nf):
        return os.path.join(self.insa, "src", nf, "open5gs-%sd" % nf)

    def hazir_mi(self):
        return all(os.path.exists(self.ikili(nf)) for nf in self.altyapi + ("amf",))

    # ------------------------------------------------------------ süreçler
    def _nf_baslat(self, nf, bekle=15.0):
        self._nf_durdur(nf)
        d = os.path.join(self.calisma, nf)
        os.makedirs(d, exist_ok=True)
        for f in glob.glob(os.path.join(d, "asan.*")):
            os.remove(f)
        yaml = os.path.join(d, "nf.yaml")
        metin = YAML[nf].format(dizin=d, nf=nf, adres=ADRES[nf], ngap=self.ngap_adres)
        if nf == "amf":             # YAML["amf"] "  time:" bölümüyle biter; kısaltılmış süreler oraya eklenir
            if self.zamanlayici:    # NAS zamanlayıcıları (varsayılan 6 sn x 4 yeniden iletim) -> süre dolumu yolları sınanabilir
                for t in ("t3513", "t3522", "t3550", "t3555", "t3560", "t3570"):
                    metin += "    %s:\n      value: %d\n" % (t, int(self.zamanlayici))
            if self.ileti_suresi_ms:    # SBI istemci bekleme süresi (varsayılan 10 sn): geç/gelmeyen NF yanıtı yolları
                metin += "    message:\n      duration: %d\n" % int(self.ileti_suresi_ms)
        if self.vekil.get(nf) and nf not in ("amf", "nrf"):
            # NF gerçek adreste (127.0.1.x) dinler, NRF'ye lab adresini duyurur; lab adresinde gecikme vekili durur
            gercek = ADRES[nf].replace("127.0.0.", "127.0.1.")
            metin = metin.replace("      - address: %s\n        port: 7777\n" % ADRES[nf],
                                  "      - address: %s\n        advertise: %s\n        port: 7777\n" % (gercek, ADRES[nf]), 1)
            if nf not in self._vekiller:
                from .gecikme_vekili import GecikmeVekili
                v = GecikmeVekili((ADRES[nf], 7777), (gercek, 7777), float(self.vekil[nf]))
                v.baslat()
                self._vekiller[nf] = v
        open(yaml, "w").write(metin)
        profil = (os.path.join(self.kapsam_dizini, "%p-%m.profraw") if (nf == "amf" and self.kapsam_dizini)
                  else os.path.join(d, "profil-%p-%m.profraw"))
        ubsan = "print_stacktrace=1:halt_on_error=1"
        if self.ubsan_bastir:
            bf = os.path.join(d, "ubsan.bastir")
            open(bf, "w").write("\n".join(self.ubsan_bastir) + "\n")
            ubsan += ":suppressions=" + bf
        asan = "detect_leaks=0:handle_abort=1:abort_on_error=0:log_path=%s/asan" % d
        if self.asan_ek:
            asan += ":" + self.asan_ek
        env = _yalitim.temiz_ortam({"ASAN_OPTIONS": asan, "UBSAN_OPTIONS": ubsan, "LLVM_PROFILE_FILE": profil})
        out = open(os.path.join(d, "nf.out"), "w")
        self.ciktilar[nf] = out
        p = subprocess.Popen([self.ikili(nf), "-c", yaml], stdout=out, stderr=subprocess.STDOUT, env=env,
                             start_new_session=True, cwd=d)
        self.surecler[nf] = p
        t = time.time()
        while time.time() - t < bekle:
            if p.poll() is not None:
                return False
            try:
                if "initialize...done" in open(os.path.join(d, "nf.out"), errors="replace").read():
                    return True
            except OSError:
                pass
            time.sleep(0.2)
        return False

    def _nf_durdur(self, nf, zaman=8):
        p = self.surecler.pop(nf, None)
        if p and p.poll() is None:
            try:
                os.killpg(os.getpgid(p.pid), signal.SIGTERM)
                p.wait(zaman)
            except Exception:
                try:
                    os.killpg(os.getpgid(p.pid), signal.SIGKILL)
                    p.wait(2)
                except Exception:
                    pass
        o = self.ciktilar.pop(nf, None)
        if o:
            o.close()

    def mongo_baslat(self):
        if _port_acik("127.0.0.1", 27017):
            self._abone_yaz()
            return True
        if not self.mongod:
            raise RuntimeError("MongoDB yok: --mongod ile mongod ikilisinin yolunu verin")
        d = os.path.join(self.calisma, "mongo")
        os.makedirs(os.path.join(d, "db"), exist_ok=True)
        out = open(os.path.join(d, "mongod.out"), "w")
        self.surecler["mongo"] = subprocess.Popen(
            mongo_komutu(self.mongod, d), cwd=d, stdout=out, stderr=subprocess.STDOUT, start_new_session=True)
        t = time.time()
        while time.time() - t < 30:
            if _port_acik("127.0.0.1", 27017):
                self._abone_yaz()
                return True
            time.sleep(0.5)
        return False

    def _abone_yaz(self):
        import pymongo
        c = pymongo.MongoClient("mongodb://127.0.0.1:27017/", serverSelectionTimeoutMS=5000)
        sub = c["open5gs"]["subscribers"]
        for i in range(ABONE_SAYISI):
            sub.replace_one({"imsi": imsi(i)}, abone_belgesi(i), upsert=True)
        c.close()

    def altyapi_baslat(self):
        if not self.mongo_baslat():
            raise RuntimeError("mongod başlamadı")
        if self.gercek_upf and not os.path.exists("/sys/class/net/ogstun"):
            # UPF oturum alt ağı için TUN aygıtı; yalnız yalıtılmış ağ ad alanında (unshare -n) kurun
            subprocess.run("ip tuntap add name ogstun mode tun && ip addr add 10.45.0.1/16 dev ogstun && ip link set ogstun up",
                           shell=True, check=False, capture_output=True)
        if self.gercek_upf and self.up is None:
            self.up = _BosUP()
        if self.pdu and self.up is None:
            from . import pfcp_up
            self.up = pfcp_up.SahteUP(ADRES["upf"])
            self.up.baslat()
        for nf in self.altyapi:
            if not self._nf_baslat(nf):
                raise RuntimeError("%s başlamadı: %s" % (nf, self._son(nf)))
            if nf == "nrf":
                time.sleep(0.5)
        time.sleep(1.0)

    def altyapi_yasiyor(self):
        return {nf: (self.surecler.get(nf) is not None and self.surecler[nf].poll() is None) for nf in self.altyapi}

    def _son(self, nf, n=1500):
        try:
            return open(os.path.join(self.calisma, nf, "nf.out"), errors="replace").read()[-n:]
        except OSError:
            return ""

    def baslat(self, bekle=20.0):
        """Taze AMF. Ölü altyapı NF'si varsa onu da yeniden başlatır."""
        for nf, y in self.altyapi_yasiyor().items():
            if not y:
                if not self._nf_baslat(nf):
                    return False
        if not self._nf_baslat("amf", bekle):
            return False
        t = time.time()
        while time.time() - t < bekle:
            if self.saglik(1.5):
                return True
            time.sleep(0.3)
        return False

    def yasiyor(self):
        p = self.surecler.get("amf")
        return p is not None and p.poll() is None

    def durdur(self, hepsi=False):
        self._nf_durdur("amf")
        if hepsi:
            for nf in reversed(self.altyapi):
                self._nf_durdur(nf)
            self._nf_durdur("mongo")
            if self.up:
                self.up.durdur()
                self.up = None

    def saglik(self, zaman=2.0):
        """Yeni SCTP derneği + NG Setup -> NGSetupResponse."""
        try:
            g = sctp_udp.tasiyici(self.tasiyici, "127.0.0.49", self.ngap_adres)
        except OSError:
            return False
        try:
            if not g.baglan(zaman):
                return False
            g.gonder(ngap.ng_setup_request(gnb_id=0xFFFF, ad="saglik"))
            for _, _, d in g.al(zaman):
                if ngap.coz(d).get("ad") == "NGSetupResponse":
                    return True
            return False
        except (OSError, ConnectionError):
            return False
        finally:
            try:
                g.kapat()
            except OSError:
                pass

    def rapor(self, nf="amf"):
        d = os.path.join(self.calisma, nf)
        metin = ""
        for f in sorted(glob.glob(os.path.join(d, "asan.*"))):
            metin += open(f, errors="replace").read()
        metin += "\n" + self._son(nf, 20000)
        return siniflandirici.siniflandir(metin), metin

    # ------------------------------------------------------------ dizi
    def bellek_mb(self, nf="amf"):
        """NF sürecinin yerleşik belleği (VmRSS, MB); süreç yoksa None. Kaynak tüketimi kâhini bunu dizi başına izler."""
        p = self.surecler.get(nf)
        if p is None or p.poll() is not None:
            return None
        try:
            for satir in open("/proc/%d/status" % p.pid):
                if satir.startswith("VmRSS:"):
                    return int(satir.split()[1]) // 1024
        except OSError:
            pass
        return None

    def _olum(self, adimlar):
        """AMF öldü: sanitizer/iddia izi yoksa ve süreç SIGKILL ile gittiyse bu hedefin hatası değil, ortamın (bellek sınırı)
        öldürmesidir -> bulgu sayılmaz."""
        b, metin = self.rapor("amf")
        p = self.surecler.get("amf")
        rc = p.poll() if p is not None else None
        if rc == -signal.SIGKILL and not b.get("kaynak_konum") and not b.get("hata_sinifi"):
            return {"durum": "ortam_oldurme", "nf": "amf", "adimlar": adimlar, "ozet": "SIGKILL (bellek sınırı?), sanitizer izi yok"}
        return {"durum": "cokme", "nf": "amf", "adimlar": adimlar, "siniflandirma": _sec(b), "ozet": _ozet(metin), "cikis": rc}

    def dizi_calistir(self, dizi, taze=True, kayit=None):
        """dizi: adım listesi. Sonuç: {durum: temiz|cokme|kilitlenme|altyapi_cokme|baslatilamadi, adimlar, ...}"""
        if taze or not self.yasiyor():
            if not self.baslat():
                return {"durum": "baslatilamadi", "nf_cikti": self._son("amf")}
        if self.up is not None:
            self.up.sifirla()           # önceki dizinin PFCP bozma/susturma ayarı taşmasın
        ist = Istemci(self, kayit)
        adimlar = []
        for i, adim in enumerate(dizi[:40]):
            try:
                adimlar.append(ist.adim(i, adim))
            except (ValueError, KeyError, TypeError, IndexError) as e:
                adimlar.append({"adim": i, "hata": "kodlama: %s: %s" % (type(e).__name__, e)})
            except (ConnectionError, OSError) as e:
                adimlar.append({"adim": i, "hata": "taşıma: %s" % e})
            if not self.yasiyor():
                break
        # geç gelen iletiler
        for gi in list(ist.gnbler):
            if ist.gnbler[gi].acik:
                gec = ist.al(gi, 0.2, 99)
                if gec and adimlar:
                    adimlar[-1].setdefault("gec_yanit", []).extend(gec)
        ist.kapat()
        time.sleep(0.5)
        olu = [nf for nf, y in self.altyapi_yasiyor().items() if not y]
        if not self.yasiyor():
            return self._olum(adimlar)
        if olu:
            b, metin = self.rapor(olu[0])
            return {"durum": "altyapi_cokme", "nf": olu[0], "adimlar": adimlar, "siniflandirma": _sec(b), "ozet": _ozet(metin)}
        if not self.saglik(3.0):
            if not self.yasiyor():
                return self._olum(adimlar)
            return {"durum": "kilitlenme", "adimlar": adimlar, "ozet": "süreç yaşıyor ama yeni dernekte NG Setup'a yanıt yok"}
        return {"durum": "temiz", "adimlar": adimlar, "bellek_mb": self.bellek_mb()}


def _sec(b):
    return {k: b.get(k) for k in ("hata_sinifi", "kategori", "erisim", "suclu_cerceve", "kaynak_konum", "iddia_kosulu", "cerceveler")}


def _ozet(metin):
    return "\n".join(satir for satir in metin.splitlines() if "ERROR" in satir or "SUMMARY" in satir or "FATAL" in satir
                     or " #" in satir or "Assertion" in satir or "runtime error" in satir)[:3000]


# ====================================================================== geçerli kayıt akışı
YASAM = [
    {"ileti": "ng_setup"},
    {"ileti": "initial_ue", "nas": "kayit_istegi"},
    {"ileti": "ul_nas", "nas": "kd_yaniti"},
    {"ileti": "ul_nas", "nas": "gm_tamam"},
    {"ileti": "ics_yanit"},
    {"ileti": "ul_nas", "nas": "kayit_tamam"},
    {"ileti": "ul_nas", "nas": "kayit_silme"},
    {"ileti": "baglam_birak_tamam"},
]

# Kayıt + PDU oturum kurma (5GSM, SMF ve sahte UPF ile) + kayıt silme. AmfLab(pdu=True) ister.
YASAM_PDU = YASAM[:6] + [
    {"ileti": "ul_nas", "nas": "ul_nas_pdu", "bekle": 4},
    {"ileti": "pdu_kurulum_yanit", "bekle": 2},
] + YASAM[6:]


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Canlı AMF labı: geçerli kayıt akışını bir kez koşar")
    ap.add_argument("--insa", required=True, help="Open5GS derleme dizini (build-lab)")
    ap.add_argument("--calisma", default="/tmp/amf-lab")
    ap.add_argument("--mongod", default=None, help="mongod ya da ferretdb ikilisi")
    ap.add_argument("--dizi", default=None, help="JSON dizi dosyası (yoksa geçerli kayıt akışı)")
    ap.add_argument("--pdu", action="store_true", help="SMF + sahte UPF ile PDU oturum kurma adımını da koş")
    a = ap.parse_args()
    lab = AmfLab(a.insa, a.calisma, a.mongod, pdu=a.pdu)
    lab.altyapi_baslat()
    dizi = json.load(open(a.dizi)) if a.dizi else (YASAM_PDU if a.pdu else YASAM)
    kf = open(os.path.join(a.calisma, "iz.jsonl"), "w")
    r = lab.dizi_calistir(dizi, taze=True, kayit=lambda o: kf.write(json.dumps(o, ensure_ascii=False) + "\n"))
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
    lab.durdur(hepsi=True)


if __name__ == "__main__":
    main()
